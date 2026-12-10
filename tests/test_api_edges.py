"""Reste der HTTP-API: Randzweige und Verdrahtung."""

from __future__ import annotations

import time
from typing import Any

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402

from skillagent.api import build_app, is_pending  # noqa: E402
from skillagent.config import AgentConfig  # noqa: E402
from skillagent.loop import Answer  # noqa: E402

SECRET = "ein-schluessel-mit-mindestens-32-zeichen-laenge"


class Echo:
    """Antwortet fest."""

    def ask(self, question: str) -> Answer:
        """Antworte."""
        return Answer(text="ok", stop_reason="stop")


class OhneSub:
    """Fake ohne store/registry, für die Standardwerte."""

    def ask(self, question: str) -> Answer:
        """Antworte."""
        return Answer(text="ok", stop_reason="stop")


def _cfg(config: AgentConfig) -> AgentConfig:
    from dataclasses import replace

    return replace(config, api_jwt_secret=SECRET, api_max_body_bytes=200)


def _token(sub: str = "alice", ttl: int = 600) -> str:
    import jwt

    return jwt.encode({"sub": sub, "exp": int(time.time()) + ttl}, SECRET, algorithm="HS256")


def _client(config: AgentConfig, agent: Any = None) -> TestClient:
    app = build_app(_cfg(config), agent_factory=lambda session: agent or Echo())
    client = TestClient(app, base_url=f"http://{config.a2a_host}:{config.a2a_port}")
    client.headers["Authorization"] = f"Bearer {_token()}"
    return client


def test_token_without_sub_is_rejected(config: AgentConfig) -> None:
    import jwt

    ohne = jwt.encode({"exp": int(time.time()) + 600}, SECRET, algorithm="HS256")
    app = build_app(_cfg(config), agent_factory=lambda session: Echo())
    client = TestClient(app, base_url=f"http://{config.a2a_host}:{config.a2a_port}")
    antwort = client.post(
        "/chat", json={"frage": "hallo"}, headers={"Authorization": f"Bearer {ohne}"}
    )
    assert antwort.status_code == 401
    assert antwort.json()["fehler"].startswith("Dem Token fehlt")


def test_docs_with_bad_token_is_rejected(config: AgentConfig) -> None:
    import jwt

    falsch = jwt.encode({"sub": "bob", "exp": int(time.time()) + 60}, "x" * 40, algorithm="HS256")
    app = build_app(_cfg(config), agent_factory=lambda session: Echo())
    client = TestClient(app, base_url=f"http://{config.a2a_host}:{config.a2a_port}")
    assert client.get("/docs", headers={"Authorization": f"Bearer {falsch}"}).status_code == 401


def test_default_factory_uses_build_agent(
    monkeypatch: pytest.MonkeyPatch, config: AgentConfig
) -> None:
    """Ohne `agent_factory` baut die API den echten Agenten (R77)."""
    import skillagent.cli as cli

    gebaut: list[str] = []

    class Echt:
        def __init__(self, session: str) -> None:
            self.session = session
            self.session_name = session

        def ask(self, question: str) -> Answer:
            gebaut.append(self.session)
            return Answer(text="echt", stop_reason="stop")

        @property
        def registry(self) -> Any:
            class R:
                def names(self) -> list[str]:
                    return ["a", "b", "c"]

            return R()

    monkeypatch.setattr(cli, "build_agent", lambda cfg, session: Echt(session))
    app = build_app(_cfg(config))
    client = TestClient(app, base_url=f"http://{config.a2a_host}:{config.a2a_port}")
    client.headers["Authorization"] = f"Bearer {_token()}"
    assert client.get("/health").json()["werkzeuge"] == 3
    assert client.post("/chat", json={"frage": "hallo"}).json()["antwort"] == "echt"
    assert gebaut and gebaut[0].startswith("http-alice-")


def test_body_through_content_length_is_refused(config: AgentConfig) -> None:
    client = _client(config)
    antwort = client.post(
        "/chat",
        content=b"x" * 400,
        headers={"Content-Type": "application/json", "Content-Length": "400"},
    )
    assert antwort.status_code == 413


def test_invalid_json_and_non_object_body(config: AgentConfig) -> None:
    client = _client(config)
    kaputt = client.post(
        "/chat", content=b"kein json", headers={"Content-Type": "application/json"}
    )
    assert kaputt.status_code == 422
    liste = client.post("/chat", json=["a"], headers={"Content-Type": "application/json"})
    assert liste.status_code == 422


def test_facade_without_messages(config: AgentConfig) -> None:
    client = _client(config)
    assert client.post("/v1/chat/completions", json={"model": "x"}).status_code == 422


def test_facade_with_bad_user_field(config: AgentConfig) -> None:
    client = _client(config)
    antwort = client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "hi"}], "user": "../x"},
    )
    assert antwort.status_code == 422
    assert "error" in antwort.json()


def test_chat_with_bad_session_field(config: AgentConfig) -> None:
    client = _client(config)
    antwort = client.post("/chat", json={"frage": "hi", "sitzung": "a/b"})
    assert antwort.status_code == 422
    assert "Sitzungsname" in antwort.json()["fehler"]


def test_facade_keeps_stop_reason(config: AgentConfig) -> None:
    class Pending:
        def ask(self, question: str) -> Answer:
            return Answer(text="wartet", stop_reason="wartet_freigabe")

    client = _client(config, Pending())
    daten = client.post(
        "/v1/chat/completions", json={"messages": [{"role": "user", "content": "hi"}]}
    ).json()
    assert daten["choices"][0]["finish_reason"] == "wartet_freigabe"


def test_is_pending_helper() -> None:
    assert is_pending("wartet_freigabe: write_note") is True
    assert is_pending("ok") is False


def test_unknown_tool_count_without_registry(config: AgentConfig) -> None:
    client = _client(config, OhneSub())
    assert client.get("/health").json()["werkzeuge"] == 0
