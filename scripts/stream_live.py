"""Echtlauf ST8: Strom aus einem echten Modell durch beide Wege (R95–R107)."""

import json
import sys
import time

import httpx

from skillagent.config import load_config


def zeilen(text: str) -> list[str]:
    """Alle `data:`-Zeilen."""
    return [z for z in text.splitlines() if z.startswith("data:")]


def main() -> int:
    """Startet den Server, misst beide Ströme und zeigt die ersten Bytes."""
    cfg = load_config()
    modell = cfg.model
    print(f"Modell: {modell} über {cfg.base_url}")

    import jwt
    from fastapi.testclient import TestClient

    from skillagent.api import build_app
    from skillagent.cli import build_agent

    cfg = load_config(cli={"api_jwt_secret": "echtlauf-schluessel-mit-32-zeichen-laenge"})
    app = build_app(cfg, agent_factory=lambda session: build_agent(cfg, session))
    client = TestClient(app, base_url=f"http://{cfg.a2a_host}:{cfg.a2a_port}")
    token = jwt.encode(
        {"sub": "frank", "exp": int(time.time()) + 600}, cfg.api_jwt_secret, algorithm="HS256"
    )
    client.headers["Authorization"] = f"Bearer {token}"

    start = time.perf_counter()
    with client.stream(
        "POST", "/chat", json={"frage": "Welche Notizen gibt es?", "stream": True}
    ) as antwort:
        roh = "".join(antwort.iter_text())
    dauer = time.perf_counter() - start
    ereignisse = []
    for zeile in zeilen(roh):
        rumpf = zeile[len("data:") :].strip()
        if rumpf == "[DONE]":
            ereignisse.append("[DONE]")
            continue
        ereignisse.append(json.loads(rumpf))
    arten = [e["typ"] if isinstance(e, dict) else e for e in ereignisse]
    text = "".join(e["text"] for e in ereignisse if isinstance(e, dict) and e["typ"] == "token")
    print(f"/chat: {len(arten)} Ereignisse in {dauer:.1f}s")
    print(f"  Reihenfolge: {arten[:4]} … {arten[-3:]}")
    print(f"  Text: {text[:120]!r}")
    print(f"  Pings: {roh.count(': ping')}")

    start = time.perf_counter()
    with client.stream(
        "POST",
        "/v1/chat/completions",
        json={
            "messages": [{"role": "user", "content": "Sag in einem Satz, was du kannst."}],
            "stream": True,
        },
    ) as antwort:
        roh2 = "".join(antwort.iter_text())
    dauer2 = time.perf_counter() - start
    teile = []
    for zeile in zeilen(roh2):
        rumpf = zeile[len("data:") :].strip()
        if rumpf == "[DONE]":
            teile.append("[DONE]")
            continue
        teile.append(json.loads(rumpf))
    inhalt = "".join(
        t["choices"][0]["delta"].get("content", "") for t in teile if isinstance(t, dict)
    )
    letzte = [t for t in teile if isinstance(t, dict)][-1]
    print(f"Fassade: {len(teile)} Rahmen in {dauer2:.1f}s")
    print(f"  Text: {inhalt[:120]!r}")
    print(f"  finish_reason: {letzte['choices'][0]['finish_reason']}")
    form_ok = all(
        t["object"] == "chat.completion.chunk" for t in teile if isinstance(t, dict)
    )
    print(f"  object aller Rahmen korrekt: {form_ok}")

    offen = httpx.get(f"{cfg.base_url}/models", timeout=10)
    print(f"Gegenprobe Modellliste: HTTP {offen.status_code}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
