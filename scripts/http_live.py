"""Echtlauf der HTTP-API: eigener Weg, OpenAI-Fassade, Vorgeschichte (R78, R84, §1.1)."""

import os
import sys
import threading
import time
from pathlib import Path

import httpx
import uvicorn

from skillagent.api import build_app
from skillagent.config import load_config

SECRET = "echtlauf-geheimnis-mit-mindestens-32-zeichen"
PORT = 8791


def main() -> int:
    """Start the API, ask twice in one session, then ask through the OpenAI SDK."""
    os.environ["SKILLAGENT_API_JWT_SECRET"] = SECRET
    env = {
        "SKILLAGENT_NOTES_DIR": str(Path("examples/notes").resolve()),
        "SKILLAGENT_SKILLS_DIR": str(Path("examples/skills").resolve()),
        "SKILLAGENT_MEMORY_DIR": "/home/speedy/.hermes/cache/scratch/http-live",
        "SKILLAGENT_A2A_PORT": str(PORT),
        "SKILLAGENT_API_JWT_SECRET": SECRET,
    }
    from dataclasses import replace

    cfg = replace(load_config(env=env), a2a_port=PORT)
    app = build_app(cfg)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    time.sleep(1.5)

    import jwt

    token = jwt.encode({"sub": "frank", "exp": int(time.time()) + 600}, SECRET, algorithm="HS256")
    kopf = {"Authorization": f"Bearer {token}"}

    print("health:", httpx.get(f"http://127.0.0.1:{PORT}/health", timeout=10).json())

    eins = httpx.post(
        f"http://127.0.0.1:{PORT}/chat",
        json={"frage": "Wann startet der Kurs?", "sitzung": "echtlauf"},
        headers=kopf,
        timeout=180,
    ).json()
    print("1. antwort:", " ".join(eins["antwort"].split())[:160])
    print("   sitzung:", eins["sitzung"], "| schritte:", eins["schritte"])
    print("   werkzeuge:", [w["name"] for w in eins["werkzeuge"]])

    zwei = httpx.post(
        f"http://127.0.0.1:{PORT}/chat",
        json={"frage": "Und an welchem Ort?", "sitzung": "echtlauf"},
        headers=kopf,
        timeout=180,
    ).json()
    print("2. antwort:", " ".join(zwei["antwort"].split())[:160])

    from openai import OpenAI

    fremd = OpenAI(base_url=f"http://127.0.0.1:{PORT}/v1", api_key=token, timeout=180)
    modelle = [m.id for m in fremd.models.list().data]
    antwort = fremd.chat.completions.create(
        model="skillagent",
        messages=[{"role": "user", "content": "Wann startet der Kurs? Antworte in einem Satz."}],
    )
    print("modelle:", modelle)
    print("fassade:", " ".join((antwort.choices[0].message.content or "").split())[:160])
    print("finish_reason:", antwort.choices[0].finish_reason)

    dateien = sorted(p.name for p in (cfg.memory_dir / "sessions").glob("*.jsonl"))
    print("sitzungsdateien:", dateien)
    server.should_exit = True
    time.sleep(0.5)
    return 0


if __name__ == "__main__":
    sys.exit(main())
