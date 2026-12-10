"""Zwei Agenten über A2A: spezialisierter Peer als Werkzeug des zweiten Agenten.

Kein Fremd-Binär, kein Netz: zwei echte Instanzen auf echten Ports, echtes HTTP.
"""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

from skillagent import cli
from skillagent.a2a_client import A2AClient
from skillagent.a2a_server import A2AApp
from skillagent.a2a_tasks import TaskStore
from skillagent.config import AgentConfig, load_config
from skillagent.llm import LLMResponse
from skillagent.loop import Answer
from skillagent.skills import SkillLibrary

from .conftest import ScriptedClient, call
from .support.a2a_runner import RunningApp
from .test_skills import SCHEMA_SKILL, _write


class SkillAgent:
    """Ein Peer mit einer festen Fähigkeit; antwortet aus seinem eigenen Korpus."""

    def __init__(self, faehigkeit: str, antwort: str) -> None:
        self.faehigkeit = faehigkeit
        self.antwort = antwort
        self.fragen: list[str] = []

    def ask(self, question: str) -> Answer:
        """Antworte mit der eigenen Fähigkeit."""
        self.fragen.append(question)
        return Answer(text=f"[{self.faehigkeit}] {self.antwort}", stop_reason="stop")


def _peer_app(config: AgentConfig, agent: SkillAgent) -> Any:
    """A2A-App eines Peers, die ihren eigenen Port in die Card schreibt."""

    def build(port: int) -> Any:
        cfg = replace(config, a2a_port=port)
        return A2AApp(
            cfg,
            store=TaskStore(config.memory_dir / f"peer-{agent.faehigkeit}"),
            agent_factory=lambda ctx: agent,
            skills=[
                {
                    "id": agent.faehigkeit,
                    "name": agent.faehigkeit,
                    "description": f"Fähigkeit {agent.faehigkeit}",
                    "tags": [agent.faehigkeit],
                }
            ],
            streaming=True,
        ).app()

    return build


def test_two_agents_with_different_skills(config: AgentConfig) -> None:
    """Agent B fragt Agent A über das Werkzeug a2a_send und bekommt dessen Antwort."""
    api_peer = SkillAgent("api-design-rest", "Pfade als Nomen, Fehler als RFC 7807.")
    db_peer = SkillAgent("db-migration", "Vor jeder Migration sichern.")

    with (
        RunningApp(factory=_peer_app(config, api_peer)) as api_laufend,
        RunningApp(factory=_peer_app(config, db_peer)) as db_laufend,
    ):
        # Beide Karten nennen ihre eigene Fähigkeit
        karte_api = A2AClient(api_laufend.base_url, peers=()).card()
        karte_db = A2AClient(db_laufend.base_url, peers=()).card()
        assert [s["id"] for s in karte_api["skills"]] == ["api-design-rest"]
        assert [s["id"] for s in karte_db["skills"]] == ["db-migration"]
        assert karte_api["capabilities"]["streaming"] is True

        # Agent B ist ein eigener Agent mit dem Werkzeug a2a_send
        cfg_b = replace(
            config,
            a2a_peers=(api_laufend.base_url, db_laufend.base_url),
            memory_dir=config.memory_dir / "b",
        )
        agent_b = cli.build_agent(cfg_b, "b")
        agent_b.client = ScriptedClient(
            [
                LLMResponse(
                    tool_calls=[
                        call(
                            "a2a_send",
                            json.dumps(
                                {"url": api_laufend.base_url, "text": "Wie entwerfe ich Pfade?"}
                            ),
                            "call_a",
                        ),
                        call(
                            "a2a_send",
                            json.dumps({"url": db_laufend.base_url, "text": "Wie migriere ich?"}),
                            "call_b",
                        ),
                    ],
                    finish_reason="tool_calls",
                ),
                LLMResponse(content="Beide Peers haben geantwortet.", finish_reason="stop"),
            ]
        )  # type: ignore[assignment]

        antwort = agent_b.ask("Frage beide Spezialisten.")

    assert antwort.text == "Beide Peers haben geantwortet."
    client = agent_b.client
    assert isinstance(client, ScriptedClient)
    tool_antworten = [
        m["content"] for m in client.requests[1]["messages"] if m.get("role") == "tool"
    ]
    assert len(tool_antworten) == 2
    assert "RFC 7807" in tool_antworten[0]
    assert "sichern" in tool_antworten[1]
    assert api_peer.fragen == ["Wie entwerfe ich Pfade?"]
    assert db_peer.fragen == ["Wie migriere ich?"]


def test_a_specialist_uses_its_own_skill_corpus(tmp_path: Any) -> None:
    """Ein Peer mit echtem Korpus beantwortet über A2A aus seinen eigenen Skills."""
    _write(tmp_path / "skills" / "api" / "SKILL.md", SCHEMA_SKILL)
    config = load_config(
        env={
            "SKILLAGENT_SKILLS_DIR": str(tmp_path / "skills"),
            "SKILLAGENT_MEMORY_DIR": str(tmp_path / "mem"),
            "SKILLAGENT_NOTES_DIR": str(tmp_path / "notes"),
        }
    )
    (tmp_path / "notes").mkdir(parents=True, exist_ok=True)
    (tmp_path / "notes" / "kurs.txt").write_text("Kursstart im Januar", encoding="utf-8")

    library = SkillLibrary(config.skills_dir)
    library.load()
    assert library.names() == ["api-design-rest"]

    def build(port: int) -> Any:
        cfg = replace(config, a2a_port=port)
        return A2AApp(
            cfg,
            store=TaskStore(cfg.memory_dir / "spezialist"),
            agent_factory=lambda ctx: SkillPeer(config, library, ctx),
            skills=[
                {"id": s.name, "name": s.name, "description": s.description, "tags": s.tags}
                for s in (library.get(n) for n in library.names())
            ],
            streaming=True,
        ).app()

    with RunningApp(factory=build) as laufend:
        ergebnis = A2AClient(laufend.base_url, peers=()).send("Entwirf mir eine REST-API.")
    assert ergebnis.state == "TASK_STATE_COMPLETED"
    assert "REST" in ergebnis.text or "Pfade" in ergebnis.text


class SkillPeer:
    """Peer, der ohne Modell antwortet: der Skill-Text ist die Antwort."""

    def __init__(self, config: AgentConfig, library: SkillLibrary, session: str) -> None:
        self.config = config
        self.library = library
        self.session = session

    def ask(self, question: str) -> Answer:
        """Nimm den passenden Skill und antworte mit seinem Text."""
        treffer = self.library.hint(question)
        if not treffer:
            return Answer(text="Kein Skill passt.", stop_reason="stop")
        return Answer(text=self.library.load_text(treffer[0]), stop_reason="stop")


def test_peer_without_matching_skill_says_so(config: AgentConfig) -> None:
    kein_skill = SkillPeer(config, SkillLibrary(config.skills_dir), "leer")
    with RunningApp(factory=_peer_app(config, SkillAgent("leer", "nichts"))) as laufend:
        ergebnis = A2AClient(laufend.base_url, peers=()).send("Wetter?")
    assert ergebnis.state == "TASK_STATE_COMPLETED"
    assert ergebnis.text
    assert kein_skill.library.names() == []


def test_one_dead_peer_does_not_stop_the_other(config: AgentConfig) -> None:
    """Agent B fragt zwei Peers; der tote liefert einen Fehler, der lebende antwortet."""
    lebend = SkillAgent("api-design-rest", "Pfade als Nomen.")

    with RunningApp(factory=_peer_app(config, lebend)) as laufend:
        cfg_b = replace(
            config,
            a2a_peers=(laufend.base_url, "http://127.0.0.1:1"),
            memory_dir=config.memory_dir / "b2",
        )
        agent_b = cli.build_agent(cfg_b, "b2")
        agent_b.client = ScriptedClient(
            [
                LLMResponse(
                    tool_calls=[
                        call(
                            "a2a_send",
                            json.dumps({"url": "http://127.0.0.1:1", "text": "hallo"}),
                            "call_tot",
                        ),
                        call(
                            "a2a_send",
                            json.dumps({"url": laufend.base_url, "text": "hallo"}),
                            "call_lebt",
                        ),
                    ],
                    finish_reason="tool_calls",
                ),
                LLMResponse(content="Ein Peer fehlt, einer antwortet.", finish_reason="stop"),
            ]
        )  # type: ignore[assignment]
        antwort = agent_b.ask("Frage beide.")
        log = agent_b.tool_logger.lines()

    assert antwort.text == "Ein Peer fehlt, einer antwortet."
    assert [eintrag["ok"] for eintrag in log] == [False, True]
    client = agent_b.client
    assert isinstance(client, ScriptedClient)
    tool_antworten = [
        m["content"] for m in client.requests[1]["messages"] if m.get("role") == "tool"
    ]
    assert "erreichbar" in tool_antworten[0] or "a2a.peers" in tool_antworten[0]
    assert "Nomen" in tool_antworten[1]
