"""A2A 1.0 client."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx

from skillagent.a2a_tasks import TERMINAL_STATES

A2A_VERSION = "1.0"
TERMINAL = TERMINAL_STATES


class A2AError(Exception):
    """The peer refused or answered wrongly."""


@dataclass
class PeerResult:
    """One answered task."""

    task_id: str
    context_id: str
    state: str
    text: str


def allowed(url: str, peers: tuple[str, ...]) -> bool:
    """Check the partner allowlist (R74)."""
    teile = urlsplit(url)
    if teile.scheme not in {"http", "https"}:
        return False
    if "@" in teile.netloc:  # http://user@host tricks
        return False
    host = (teile.hostname or "").lower()
    if not host:
        return False
    if not peers:
        return host in {"127.0.0.1", "localhost", "::1"}
    for partner in peers:
        p = urlsplit(partner)
        if p.scheme not in {"http", "https"}:
            continue
        if (
            p.scheme == teile.scheme
            and (p.hostname or "").lower() == host
            and (not p.port or p.port == teile.port)
        ):
            return True
    return False


class A2AClient:
    """Talks to one peer by its base URL."""

    def __init__(
        self, base_url: str, *, peers: tuple[str, ...] = (), timeout: float = 30.0
    ) -> None:
        """Remember the peer; refuse a URL outside the allowlist."""
        if not allowed(base_url, peers):
            raise A2AError(
                f"Partner {base_url!r} steht nicht auf der Liste. Erlaubt: "
                f"{', '.join(peers) if peers else '127.0.0.1, localhost'}"
            )
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._http = httpx.Client(timeout=timeout, follow_redirects=False)

    def __repr__(self) -> str:
        """Peer URL only."""
        return f"A2AClient(base_url={self.base_url!r})"

    def close(self) -> None:
        """Close the HTTP client."""
        self._http.close()

    def _rpc_url(self, card: dict[str, Any]) -> str:
        """Return the JSON-RPC endpoint; `card()` checked that one exists (R53)."""
        schnittstellen = [
            s
            for s in card.get("supportedInterfaces") or []
            if str(s.get("protocolBinding", "")).upper() == "JSONRPC"
        ]
        return str(schnittstellen[0].get("url") or self.base_url)

    def card(self) -> dict[str, Any]:
        """Read `/.well-known/agent-card.json` (R53, R54)."""
        url = f"{self.base_url}/.well-known/agent-card.json"
        try:
            antwort = self._http.get(url)
        except httpx.HTTPError as exc:
            raise A2AError(f"Partner {self.base_url!r} ist nicht erreichbar: {exc}") from exc
        if antwort.status_code != 200:
            raise A2AError(
                f"Partner {self.base_url!r} liefert die Card nicht (HTTP {antwort.status_code})"
            )
        card = dict(antwort.json())
        versionen = {
            str(s.get("protocolVersion", ""))
            for s in card.get("supportedInterfaces") or []
            if str(s.get("protocolBinding", "")).upper() == "JSONRPC"
        }
        if A2A_VERSION not in versionen:
            gefunden = ", ".join(sorted(v for v in versionen if v)) or "keine Angabe"
            raise A2AError(
                f"Partner {self.base_url!r} spricht A2A {gefunden}, dieser Client nur {A2A_VERSION}"
            )
        return card

    def _call(self, url: str, method: str, params: dict[str, Any]) -> dict[str, Any]:
        """One JSON-RPC call with `A2A-Version: 1.0`."""
        try:
            antwort = self._http.post(
                url,
                json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                headers={"A2A-Version": A2A_VERSION, "Content-Type": "application/json"},
            )
        except httpx.HTTPError as exc:
            raise A2AError(f"Partner {self.base_url!r} ist nicht erreichbar: {exc}") from exc
        if antwort.status_code >= 400:
            raise A2AError(
                f"Partner {self.base_url!r} antwortet mit HTTP {antwort.status_code}: "
                f"{antwort.text[:200]}"
            )
        payload = dict(antwort.json())
        if "error" in payload:
            fehler = payload["error"]
            raise A2AError(
                f"Partner {self.base_url!r} meldet Fehler {fehler.get('code')}: "
                f"{fehler.get('message')}"
            )
        return dict(payload.get("result") or {})

    def send(self, text: str, *, context_id: str | None = None) -> PeerResult:
        """`SendMessage`, then poll `GetTask` until a terminal state (R53)."""
        card = self.card()
        url = self._rpc_url(card)
        nachricht: dict[str, Any] = {
            "role": "ROLE_USER",
            "parts": [{"text": text}],
            "messageId": f"m{int(time.time() * 1000)}",
        }
        if context_id:
            nachricht["contextId"] = context_id
        result = self._call(url, "SendMessage", {"message": nachricht})

        if "message" in result and "task" not in result:
            antwort = result["message"]
            return PeerResult(
                task_id="",
                context_id=str(antwort.get("contextId") or ""),
                state="TASK_STATE_COMPLETED",
                text=_parts_text(antwort),
            )

        aufgabe = result["task"]
        aufgabe = self._poll(url, aufgabe)
        return PeerResult(
            task_id=str(aufgabe.get("id")),
            context_id=str(aufgabe.get("contextId")),
            state=str((aufgabe.get("status") or {}).get("state")),
            text="\n".join(_parts_text(a) for a in aufgabe.get("artifacts") or []),
        )

    def _poll(self, url: str, task: dict[str, Any], *, interval: float = 0.5) -> dict[str, Any]:
        """Ask `GetTask` until the task reaches a terminal state."""
        ende = time.time() + self.timeout
        aktuell = task
        while True:
            zustand = str((aktuell.get("status") or {}).get("state", ""))
            if zustand in TERMINAL or not aktuell.get("id"):
                return aktuell
            if time.time() > ende:
                raise A2AError(
                    f"Partner {self.base_url!r} hat die Aufgabe {aktuell.get('id')} nicht "
                    f"innerhalb von {self.timeout} s beendet (Zustand {zustand})"
                )
            time.sleep(interval)
            ergebnis = self._call(url, "GetTask", {"id": aktuell.get("id")})
            aktuell = dict(ergebnis.get("task") or aktuell)


def _parts_text(block: dict[str, Any]) -> str:
    """Text of one message or artifact."""
    return "\n".join(
        str(teil.get("text", ""))
        for teil in (block.get("parts") or [])
        if isinstance(teil, dict) and "text" in teil
    )


def a2a_tool(peers: tuple[str, ...]) -> Any:
    """Build the `a2a_send` tool (R53, R74)."""
    from skillagent.tools import tool

    def a2a_send(url: str, text: str) -> str:
        """Send a question to another A2A agent and return its answer."""
        if not allowed(url, peers):
            raise ValueError(
                f"Partner {url!r} steht nicht auf der Liste a2a.peers. Erlaubt: "
                f"{', '.join(peers) if peers else '127.0.0.1, localhost'}"
            )
        client = A2AClient(url, peers=peers)
        try:
            ergebnis = client.send(text)
        finally:
            client.close()
        return f"{ergebnis.text}\n(Aufgabe {ergebnis.task_id}, Zustand {ergebnis.state})"

    return tool()(a2a_send)


def card_text(card: dict[str, Any]) -> str:
    """Short readable summary of a peer card, for logs and tests."""
    return json.dumps(
        {
            "name": card.get("name"),
            "version": card.get("version"),
            "skills": [s.get("id") for s in card.get("skills") or []],
        },
        ensure_ascii=False,
    )
