"""Probe: why does the A2A app not serve in a thread?"""

from __future__ import annotations

import threading
import time
from pathlib import Path

import uvicorn

from skillagent.a2a_server import A2AApp
from skillagent.a2a_tasks import TaskStore
from skillagent.config import load_config
from skillagent.loop import Answer


def main() -> None:
    """Start the app in a thread and report what happens."""
    cfg = load_config(env={}, cli={"profile": "local"})
    cfg = cfg.__class__(**{**cfg.__dict__, "memory_dir": Path("/tmp/probe_a2a")})
    store = TaskStore(cfg.memory_dir)

    class Agent:
        def ask(self, question: str) -> Answer:
            return Answer(text="ok")

    app = A2AApp(cfg, store=store, agent_factory=lambda ctx: Agent(), skills=[]).app()
    fehler: list[str] = []

    def serve() -> None:
        try:
            uvicorn.Server(
                uvicorn.Config(app, host="127.0.0.1", port=8791, log_level="debug")
            ).run()
        except BaseException as exc:  # noqa: BLE001 - probe
            fehler.append(f"{type(exc).__name__}: {exc}")

    faden = threading.Thread(target=serve, daemon=True)
    faden.start()
    time.sleep(3)
    print("Thread lebt:", faden.is_alive(), "Fehler:", fehler)

    import httpx

    try:
        antwort = httpx.get("http://127.0.0.1:8791/.well-known/agent-card.json", timeout=5)
        print("Card:", antwort.status_code, antwort.text[:120])
    except Exception as exc:  # noqa: BLE001 - probe
        print("GET fehlgeschlagen:", type(exc).__name__, exc)


if __name__ == "__main__":
    main()
