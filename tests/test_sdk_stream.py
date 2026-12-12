"""R144: der Fassaden-Strom mit dem offiziellen openai-SDK (Integration)."""

from __future__ import annotations

import socket
import threading
import time

import pytest

pytest.importorskip("openai")

pytestmark = pytest.mark.integration


def _warten(port: int) -> None:
    """Wartet, bis der Server Verbindungen annimmt."""
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            return
        except OSError:
            time.sleep(0.1)


def test_r144_official_sdk_reads_the_stream() -> None:
    """Das SDK liest alle Rahmen bis `[DONE]` und liefert `finish_reason` (R144)."""
    from dataclasses import replace

    import jwt
    import uvicorn
    from openai import OpenAI

    from skillagent.api import build_app
    from skillagent.cli import build_agent
    from skillagent.config import load_config

    cfg = replace(
        load_config(cli={"profile": "local"}),
        api_jwt_secret="r144-schluessel-mit-32-zeichen-laenge",
        a2a_port=8799,
        api_allowed_hosts=("127.0.0.1:*", "localhost:*"),
    )
    app = build_app(cfg, agent_factory=lambda session: build_agent(cfg, session))
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8799, log_level="error"))
    threading.Thread(target=server.run, daemon=True).start()
    _warten(8799)
    token = jwt.encode(
        {"sub": "frank", "exp": int(time.time()) + 600}, cfg.api_jwt_secret, algorithm="HS256"
    )
    sdk = OpenAI(base_url="http://127.0.0.1:8799/v1", api_key=token)
    try:
        stuecke: list[str] = []
        gruende: list[str] = []
        with sdk.chat.completions.create(
            model="skillagent",
            messages=[{"role": "user", "content": "Sag in drei Worten, was du bist."}],
            stream=True,
        ) as strom:
            for stueck in strom:
                if not stueck.choices:
                    continue
                if stueck.choices[0].delta.content:
                    stuecke.append(stueck.choices[0].delta.content)
                if stueck.choices[0].finish_reason:
                    gruende.append(stueck.choices[0].finish_reason)
        assert "".join(stuecke).strip(), "der Strom war leer"
        assert gruende[-1] == "stop", gruende
    finally:
        server.should_exit = True
