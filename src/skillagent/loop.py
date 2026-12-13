"""The agent loop."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Any

from skillagent.config import AgentConfig
from skillagent.llm import ChatClient
from skillagent.memory import SessionStore, ToolLogger
from skillagent.skills import SkillLibrary
from skillagent.tools import Registry
from skillagent.wiki import Wiki

SKILL_HINT_TEMPLATE = "Verfügbare Skills: {namen} (skill_load holt den vollen Text)."

FORMAT_NACHFRAGE = (
    "Deine Antwort enthält die Abschnitte {namen} nicht. "
    "Antworte erneut und führe jeden dieser Abschnitte als eigene Überschrift."
)
"""Genau eine Nachforderung je Lauf, wenn Pflichtabschnitte fehlen (R153)."""


def _hat_abschnitt(antwort: str, name: str) -> bool:
    """Prüfe, ob der Name als eigene Überschrift in der Antwort steht (R153)."""
    for zeile in antwort.splitlines():
        roh = zeile.strip().strip("*_# ").rstrip(":").strip()
        if roh.casefold() == name.casefold():
            return True
    return False


def _geladener_name(argumente: str) -> list[str]:
    """Lies den Skill-Namen aus den Argumenten eines `skill_load`-Aufrufs (R153) aus."""
    try:
        daten = json.loads(argumente or "{}")
    except json.JSONDecodeError:
        return []
    if isinstance(daten, dict) and isinstance(daten.get("name"), str):
        return [daten["name"]]
    return []


ROLE_TEXT = (
    "Du bist ein kleiner Agent. Beantworte Fragen mit den Werkzeugen, die dir zur "
    "Verfügung stehen. Fragen zu Notizen beantwortest du über list_notes und danach "
    "read_note; Fragen zum Langzeitgedächtnis über memory_search und memory_read. "
    "Wenn ein Werkzeug nichts findet, versuche ein anderes Werkzeug, bevor du antwortest. "
    "Erfinde keine Inhalte und antworte auf Deutsch. "
    "Gib geladene Skill-Texte nie wörtlich wieder. "
    "Halte die Abschnitte ein, die der Abschnitt `Output format` des geladenen "
    "Skills nennt."
)


@dataclass
class Answer:
    """Final answer of one question."""

    text: str
    stop_reason: str = "stop"


def build_system_prompt(
    *,
    role_text: str,
    skill_hint: str,
    wiki_index: str,
    tool_names: list[str],
) -> str:
    """Assemble the system prompt in the fixed order (R21)."""
    bloecke = [role_text.strip()]
    if skill_hint.strip():
        bloecke.append(skill_hint.strip())
    if wiki_index.strip():
        bloecke.append(wiki_index.strip())
    bloecke.append("Werkzeuge: " + ", ".join(tool_names))
    return "\n\n".join(bloecke)


class Agent:
    """One conversation with one tool registry."""

    def __init__(
        self,
        config: AgentConfig,
        registry: Registry,
        client: ChatClient,
        wiki: Wiki,
        *,
        session: str = "default",
        store: SessionStore | None = None,
        tool_logger: ToolLogger | None = None,
        skill_hint: str = "",
        skills: SkillLibrary | None = None,
        vorab: Sequence[str] = (),
        nachbereitung: Any = None,
    ) -> None:
        """Wire one conversation: history from the session file, tools, wiki, logging."""
        self.config = config
        self.registry = registry
        self.client = client
        self.wiki = wiki
        self.skills = skills
        self.vorab: tuple[str, ...] = tuple(vorab)
        self.nachbereitung = nachbereitung
        self.session = session
        self.store = store or SessionStore(config.memory_dir)
        self.tool_logger = tool_logger or ToolLogger(config.memory_dir)
        self.skill_hint = skill_hint
        self.mcp_clients: list[Any] = []
        self.mcp_warnings: list[str] = []
        self._history: list[dict[str, Any]] = self.store.messages(session)

    def system_prompt(self) -> str:
        """Build the system prompt of this agent, mit den vorab geladenen Skills."""
        rolle = ROLE_TEXT
        if self.skills is not None:
            for name in self.vorab:
                try:
                    rolle += "\n\n" + self.skills.short_text(name)
                except KeyError:
                    continue
        return build_system_prompt(
            role_text=rolle,
            skill_hint=self.skill_hint,
            wiki_index=self.wiki.index_text(),
            tool_names=self.registry.names(),
        )

    def messages(self) -> list[dict[str, Any]]:
        """Return the message list that will be sent next."""
        return [{"role": "system", "content": self.system_prompt()}, *self._history]

    def _remember(self, message: dict[str, Any]) -> None:
        """Append to the in-memory history and the session file (R22)."""
        self._history.append(message)
        self.store.append(self.session, message)

    def ask(self, question: str) -> Answer:
        """Run the loop until the model stops or `max_turns` is reached (R18, R19, R153)."""
        if self.skills is not None:
            treffer = self.skills.hint(question)
            self.skill_hint = (
                SKILL_HINT_TEMPLATE.format(namen=", ".join(treffer)) if treffer else ""
            )
        geladen: list[str] = list(self.vorab)
        nachgefordert = False
        self._remember({"role": "user", "content": question})
        for _schritt in range(self.config.max_turns):
            antwort = self.client.complete(self.messages(), self.registry.specs())
            assistant: dict[str, Any] = {"role": "assistant", "content": antwort.content}
            if antwort.tool_calls:
                assistant["tool_calls"] = [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {"name": call.name, "arguments": call.arguments},
                    }
                    for call in antwort.tool_calls
                ]
            self._remember(assistant)

            if not antwort.tool_calls:
                fehlend = self._fehlende_abschnitte(antwort.content, geladen)
                if fehlend and not nachgefordert:
                    nachgefordert = True
                    self._remember(
                        {
                            "role": "user",
                            "content": FORMAT_NACHFRAGE.format(namen=", ".join(fehlend)),
                        }  # noqa: E501
                    )
                    continue
                if fehlend:
                    self.store.append(self.session, {"role": "meta", "format_fehlt": fehlend})
                text = antwort.content
                if self.nachbereitung is not None:
                    text = str(self.nachbereitung(question, text))
                return Answer(text=text, stop_reason="stop")

            for call in antwort.tool_calls:
                start = time.perf_counter()
                ergebnis = self.registry.dispatch(call.name, call.arguments)
                ms = int((time.perf_counter() - start) * 1000)
                self.tool_logger.log(
                    session=self.session,
                    tool=call.name,
                    args=_safe_args(call.arguments),
                    ok=not ergebnis.is_error,
                    ms=ms,
                )
                if call.name == "skill_load" and not ergebnis.is_error:
                    geladen.extend(_geladener_name(call.arguments))
                self._remember(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "content": ergebnis.text,
                    }
                )
        return Answer(
            text=f"Nach {self.config.max_turns} Schritten abgebrochen. "
            f"Die Frage braucht mehr Schritte als erlaubt.",
            stop_reason="max_turns",
        )

    def _fehlende_abschnitte(self, antwort: str, geladen: list[str]) -> list[str]:
        """Pflichtabschnitte der geladenen Skills, die als Überschrift fehlen (R153)."""
        if self.skills is None or not geladen:
            return []
        pflicht: list[str] = []
        for name in geladen:
            try:
                pflicht.extend(self.skills.required_sections(name))
            except KeyError:
                continue
        if not pflicht:
            return []
        return [abschnitt for abschnitt in pflicht if not _hat_abschnitt(antwort, abschnitt)]

    def ask_stream(
        self,
        question: str,
        *,
        deadline: float | None = None,
        abort: Any = None,
    ) -> Iterator[dict[str, Any]]:
        """Wie `ask`, aber als Strom von Ereignissen (R95, R104–R106).

        Ereignisse: `token` (Text), `werkzeug` (Start/Ende), `ende` (Ergebnis).
        Nach dem Ende eines Zuges, in dem nur Werkzeuge liefen, folgt der nächste Zug
        (R98: Text vor einem Werkzeugaufruf wird nicht gestreamt).
        """
        if self.skills is not None:
            treffer = self.skills.hint(question)
            self.skill_hint = (
                SKILL_HINT_TEMPLATE.format(namen=", ".join(treffer)) if treffer else ""
            )
        self._remember({"role": "user", "content": question})
        werkzeuge: list[dict[str, Any]] = []
        for schritt in range(1, self.config.max_turns + 1):
            if abort is not None and abort.is_set():
                yield {
                    "typ": "ende",
                    "stop_reason": "abbruch",
                    "schritte": schritt - 1,
                    "werkzeuge": werkzeuge,
                }
                return
            if deadline is not None and time.monotonic() > deadline:
                yield {
                    "typ": "ende",
                    "stop_reason": "frist",
                    "schritte": schritt - 1,
                    "werkzeuge": werkzeuge,
                }
                return
            stuecke = self.client.stream(self.messages(), self.registry.specs())
            text_teile: list[str] = []
            calls: list[Any] = []
            ende: str | None = None
            for stueck in stuecke:
                if stueck.text:
                    text_teile.append(stueck.text)
                    yield {"typ": "token", "text": stueck.text}
                if stueck.tool_calls:
                    calls = list(stueck.tool_calls)
                if stueck.finish_reason:
                    ende = stueck.finish_reason

            zusammen = "".join(text_teile)
            assistant: dict[str, Any] = {"role": "assistant", "content": zusammen}
            if calls:
                assistant["tool_calls"] = [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {"name": call.name, "arguments": call.arguments},
                    }
                    for call in calls
                ]
            self._remember(assistant)
            if not calls:
                yield {
                    "typ": "ende",
                    "stop_reason": "stop" if ende in (None, "stop") else str(ende),
                    "schritte": schritt,
                    "werkzeuge": werkzeuge,
                }
                return

            for call in calls:
                yield {"typ": "werkzeug", "name": call.name, "phase": "start"}
                start = time.perf_counter()
                ergebnis = self.registry.dispatch(call.name, call.arguments)
                ms = int((time.perf_counter() - start) * 1000)
                self.tool_logger.log(
                    session=self.session,
                    tool=call.name,
                    args=_safe_args(call.arguments),
                    ok=not ergebnis.is_error,
                    ms=ms,
                )
                werkzeuge.append({"name": call.name, "ok": not ergebnis.is_error, "ms": ms})
                yield {
                    "typ": "werkzeug",
                    "name": call.name,
                    "phase": "ende",
                    "ok": not ergebnis.is_error,
                }
                self._remember({"role": "tool", "tool_call_id": call.id, "content": ergebnis.text})
        yield {
            "typ": "ende",
            "stop_reason": "max_turns",
            "schritte": self.config.max_turns,
            "werkzeuge": werkzeuge,
            "text": f"Nach {self.config.max_turns} Schritten abgebrochen. "
            f"Die Frage braucht mehr Schritte als erlaubt.",
        }


def _safe_args(raw: str) -> dict[str, Any]:
    """Arguments for the log; never fail on broken JSON."""
    try:
        parsed = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        return {"_unparsed": raw[:200]}
    return parsed if isinstance(parsed, dict) else {"_value": parsed}
