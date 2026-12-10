"""Probe: does RunningApp serve the A2A app?"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "tests"))

import httpx

from skillagent.a2a_server import A2AApp
from skillagent.a2a_tasks import TaskStore
from skillagent.config import load_config
from skillagent.loop import Answer
from support.a2a_runner import RunningApp


class Agent:
    """Echo agent."""

    def ask(self, question: str) -> Answer:
        """Answer with a fixed text."""
        return Answer(text="ok")


def main() -> None:
    """Start through RunningApp and read the card."""
    cfg = load_config(env={})
    store = TaskStore(Path("/tmp/probe_a2a2"))
    app = A2AApp(cfg, store=store, agent_factory=lambda ctx: Agent(), skills=[])
    with RunningApp(app.app()) as laufend:
        print("Port:", laufend.port)
        try:
            antwort = httpx.get(f"{laufend.base_url}/.well-known/agent-card.json", timeout=5)
            print("Card:", antwort.status_code)
        except Exception as exc:  # noqa: BLE001 - probe
            print("GET fehlgeschlagen:", type(exc).__name__, exc)


if __name__ == "__main__":
    main()
