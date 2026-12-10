"""Echtlauf: zwei Agenten mit unterschiedlichen Fähigkeiten über A2A.

Startet beide Peers auf echten Ports, liest die Karten, stellt je eine Frage und
protokolliert einen Streaming-Lauf. Der Prozess endet nach dem Lauf selbst.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import replace
from pathlib import Path

import httpx
import uvicorn

from skillagent.a2a_client import A2AClient
from skillagent.a2a_server import A2AApp
from skillagent.a2a_tasks import TaskStore
from skillagent.config import load_config
from skillagent.loop import Answer

MEMORY = Path("/home/speedy/.hermes/cache/scratch/two_agents")


class Peer:
    """Ein Peer mit einer festen Fähigkeit."""

    def __init__(self, faehigkeit: str, antwort: str) -> None:
        self.faehigkeit = faehigkeit
        self.antwort = antwort
        self.fragen: list[str] = []

    def ask(self, frage: str) -> Answer:
        """Antworte aus der eigenen Fähigkeit."""
        self.fragen.append(frage)
        return Answer(text=f"[{self.faehigkeit}] {self.antwort}", stop_reason="stop")


def start(cfg: object, peer: Peer, port: int) -> uvicorn.Server:
    """Starte einen Peer im Hintergrundfaden."""
    cfg = replace(cfg, a2a_port=port)  # type: ignore[arg-type]
    app = A2AApp(
        cfg,
        store=TaskStore(cfg.memory_dir / peer.faehigkeit),
        agent_factory=lambda ctx: peer,
        skills=[
            {
                "id": peer.faehigkeit,
                "name": peer.faehigkeit,
                "description": "spezialisierter Peer",
                "tags": [peer.faehigkeit],
            }
        ],
        streaming=True,
    ).app()
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=srv.run, daemon=True).start()
    time.sleep(1.2)
    return srv


def main() -> None:
    """Führe den Zwei-Agenten-Lauf aus."""
    cfg = load_config(env={"SKILLAGENT_MEMORY_DIR": str(MEMORY)})
    api = Peer("api-design-rest", "Pfade als Nomen, Fehler als RFC 7807.")
    db = Peer("db-migration", "Vor jeder Migration sichern.")
    erster = start(cfg, api, 8801)
    zweiter = start(cfg, db, 8802)

    for port in (8801, 8802):
        karte = A2AClient(f"http://127.0.0.1:{port}", peers=()).card()
        print(
            f"Peer {port}: {karte['name']} | Skills: {[s['id'] for s in karte['skills']]} "
            f"| streaming: {karte['capabilities']['streaming']}"
        )

    for port, frage in ((8801, "Wie entwerfe ich Pfade?"), (8802, "Wie migriere ich?")):
        ergebnis = A2AClient(f"http://127.0.0.1:{port}", peers=()).send(frage)
        print(f"-> {port}: {ergebnis.state} | {ergebnis.text}")

    antwort = httpx.post(
        "http://127.0.0.1:8802/rpc",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "SendStreamingMessage",
            "params": {"message": {"role": "ROLE_USER", "parts": [{"text": "Wie migriere ich?"}]}},
        },
        headers={"A2A-Version": "1.0", "Accept": "text/event-stream"},
        timeout=20.0,
    )
    ereignisse = [json.loads(z[5:]) for z in antwort.text.splitlines() if z.startswith("data:")]
    print("Stream-Ereignisse:", [list(e["result"].keys())[0] for e in ereignisse])
    print("Endzustand:", ereignisse[-1]["result"]["statusUpdate"]["status"]["state"])
    print("Fragen an api:", api.fragen)
    print("Fragen an db:", db.fragen)

    erster.should_exit = True
    zweiter.should_exit = True
    time.sleep(0.5)


if __name__ == "__main__":
    main()
