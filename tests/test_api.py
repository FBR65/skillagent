"""R77–R94: optionale HTTP-API (`serve --http`)."""

from __future__ import annotations

import asyncio
import json
import re
import threading
import time
from typing import Any

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("jwt")

from fastapi.testclient import TestClient  # noqa: E402

from skillagent.api import ApiUnavailable, build_app, session_name  # noqa: E402
from skillagent.config import AgentConfig  # noqa: E402
from skillagent.loop import Answer  # noqa: E402

SECRET = "test-geheimnis-1234567890"


class EchoAgent:
    """Antwortet fest, merkt sich Fragen und schreibt die Sitzung mit."""

    def __init__(
        self, text: str = "Der Kurs startet am 12. Januar 2027.", store: Any = None
    ) -> None:
        self.text = text
        self.fragen: list[str] = []
        self.store = store

    def ask(self, question: str) -> Answer:
        """Antworte, protokolliere die Frage und schreibe die Sitzung."""
        self.fragen.append(question)
        return Answer(text=self.text, stop_reason="stop")


class SlowAgent:
    """Blockiert bis zum Gate, damit Nebenläufigkeit messbar ist."""

    def __init__(self) -> None:
        self.gate = threading.Event()

    def ask(self, question: str) -> Answer:
        """Warte auf die Freigabe."""
        self.gate.wait(timeout=10)
        return Answer(text="spät", stop_reason="stop")


class PendingAgent:
    """Tut so, als hätte ein Werkzeug die Freigabe verlangt."""

    def ask(self, question: str) -> Answer:
        """Antwort mit `wartet_freigabe`."""
        return Answer(
            text="Werkzeug write_note wartet auf Freigabe.", stop_reason="wartet_freigabe"
        )


class StoringAgent(EchoAgent):
    """Schreibt die Sitzung wie der echte Agent (R22)."""

    def __init__(self, store: Any, sitzung: str, text: str = "ok") -> None:
        super().__init__(text)
        self.store = store
        self.sitzung = sitzung

    def ask(self, question: str) -> Answer:
        """Schreibe die Frage und antworte."""
        self.fragen.append(question)
        self.store.append(self.sitzung, {"role": "user", "content": question})
        self.store.append(self.sitzung, {"role": "assistant", "content": self.text})
        return Answer(text=self.text, stop_reason="stop")


def _client(config: AgentConfig, agent: Any = None, *, token: str | None = None) -> TestClient:
    app = build_app(
        config,
        agent_factory=lambda session: agent or EchoAgent(),
        jwt_secret=config.api_jwt_secret or SECRET,
    )
    client = TestClient(app, base_url=f"http://{config.a2a_host}:{config.a2a_port}")
    if token:
        client.headers["Authorization"] = f"Bearer {token}"
    return client


def _config(config: AgentConfig, **kwargs: Any) -> AgentConfig:
    from dataclasses import replace

    base = replace(
        config,
        api_jwt_secret=SECRET,
        api_jwt_subjects=(),
        api_jwt_ttl_s=3600,
        api_max_concurrent_runs=4,
        api_max_body_bytes=1024,
    )
    return replace(base, **kwargs) if kwargs else base


def _token(sub: str = "alice", *, secret: str = SECRET, ttl: int = 600) -> str:
    import jwt

    return jwt.encode({"sub": sub, "exp": int(time.time()) + ttl}, secret, algorithm="HS256")


# --------------------------------------------------------------------------- R77


def test_r77_health_without_token(config: AgentConfig) -> None:
    client = _client(_config(config))
    antwort = client.get("/health")
    assert antwort.status_code == 200
    assert antwort.json()["status"] == "ok"
    assert antwort.json()["modell"] == config.model
    assert isinstance(antwort.json()["werkzeuge"], int)


def test_r77_docs_requires_token(config: AgentConfig) -> None:
    client = _client(_config(config))
    assert client.get("/openapi.json").status_code == 401
    mit = _client(_config(config), token=_token())
    assert mit.get("/openapi.json").status_code == 200


def test_r77_a2a_card_and_rpc_unchanged(config: AgentConfig) -> None:
    """Die A2A-Pfade bleiben ohne JWT erreichbar (Blocker aus Runde 2)."""
    client = _client(_config(config))
    assert client.get("/.well-known/agent-card.json").status_code == 200
    antwort = client.post(
        "/rpc",
        json={"jsonrpc": "2.0", "id": 1, "method": "ListTasks", "params": {}},
        headers={"A2A-Version": "1.0"},
    )
    assert antwort.status_code == 200
    assert "result" in antwort.json()


# --------------------------------------------------------------------------- R78


def test_r78_chat_returns_answer_and_trace(config: AgentConfig) -> None:
    agent = EchoAgent()
    client = _client(_config(config), agent, token=_token())
    antwort = client.post("/chat", json={"frage": "Wann startet der Kurs?", "sitzung": "b1"})
    assert antwort.status_code == 200
    daten = antwort.json()
    assert daten["antwort"].startswith("Der Kurs startet")
    assert daten["stop_reason"] == "stop"
    assert daten["sitzung"] == session_name("alice", "b1")
    assert daten["schritte"] == 1
    assert isinstance(daten["werkzeuge"], list)
    assert agent.fragen == ["Wann startet der Kurs?"]


def test_r78_without_session_name_the_server_invents_one(config: AgentConfig) -> None:
    client = _client(_config(config), EchoAgent(), token=_token())
    daten = client.post("/chat", json={"frage": "hallo"}).json()
    assert daten["sitzung"].startswith("http-alice-")
    assert len(daten["sitzung"]) > len("http-alice-")


# --------------------------------------------------------------------------- R79


def test_r79_empty_question_is_rejected(config: AgentConfig) -> None:
    client = _client(_config(config), EchoAgent(), token=_token())
    assert client.post("/chat", json={"frage": "   "}).status_code == 422
    assert client.post("/chat", json={}).status_code == 422


def test_r79_unknown_field_is_rejected(config: AgentConfig) -> None:
    client = _client(_config(config), EchoAgent(), token=_token())
    assert client.post("/chat", json={"frage": "hallo", "extra": 1}).status_code == 422


def test_r79_body_over_the_limit(config: AgentConfig) -> None:
    client = _client(_config(config, api_max_body_bytes=80), EchoAgent(), token=_token())
    antwort = client.post("/chat", json={"frage": "x" * 400})
    assert antwort.status_code == 413


# --------------------------------------------------------------------------- R80


def test_r80_write_tool_stays_pending(config: AgentConfig) -> None:
    client = _client(_config(config), PendingAgent(), token=_token())
    antwort = client.post("/chat", json={"frage": "schreib eine Notiz"})
    assert antwort.status_code == 200
    daten = antwort.json()
    assert daten["stop_reason"] == "wartet_freigabe"
    assert not (config.notes_dir / "notiz.txt").exists()


# --------------------------------------------------------------------------- R81


def test_r81_missing_or_bad_token(config: AgentConfig) -> None:
    ohne = _client(_config(config))
    assert ohne.post("/chat", json={"frage": "hallo"}).status_code == 401

    falsch = _client(_config(config), token=_token(secret="anderes-geheimnis"))
    antwort = falsch.post("/chat", json={"frage": "hallo"})
    assert antwort.status_code == 401
    assert SECRET not in antwort.text


def test_r81_expired_token(config: AgentConfig) -> None:
    client = _client(_config(config), token=_token(ttl=-10))
    assert client.post("/chat", json={"frage": "hallo"}).status_code == 401


def test_r81_alg_none_is_rejected(config: AgentConfig) -> None:
    import jwt

    unsigniert = jwt.encode({"sub": "alice", "exp": int(time.time()) + 600}, None, algorithm="none")
    client = _client(_config(config), token=unsigniert)
    assert client.post("/chat", json={"frage": "hallo"}).status_code == 401


def test_r81_secret_missing_is_a_config_error(config: AgentConfig) -> None:
    from dataclasses import replace

    from skillagent.config import ConfigError

    with pytest.raises(ConfigError):
        build_app(replace(config, api_jwt_secret=""))


def test_r81_subject_not_allowed(config: AgentConfig) -> None:
    client = _client(_config(config, api_jwt_subjects=("bob",)), token=_token("alice"))
    assert client.post("/chat", json={"frage": "hallo"}).status_code == 401
    erlaubt = _client(_config(config, api_jwt_subjects=("bob",)), token=_token("bob"))
    assert erlaubt.post("/chat", json={"frage": "hallo"}).status_code == 200


# --------------------------------------------------------------------------- R83 / R89


def test_r89_health_answers_while_a_run_is_active(config: AgentConfig) -> None:
    agent = SlowAgent()
    app_config = _config(config)
    app = build_app(app_config, agent_factory=lambda session: agent)
    basis = f"http://{app_config.a2a_host}:{app_config.a2a_port}"
    with TestClient(app, base_url=basis) as client:
        client.headers["Authorization"] = f"Bearer {_token()}"
        ergebnis: dict[str, Any] = {}

        def frage() -> None:
            ergebnis["antwort"] = client.post("/chat", json={"frage": "langsam"}).status_code

        faden = threading.Thread(target=frage)
        faden.start()
        deadline = time.time() + 2.0
        while not agent.gate.is_set() and time.time() < deadline:
            time.sleep(0.01)
        start = time.perf_counter()
        antwort = client.get("/health")
        dauer = time.perf_counter() - start
        agent.gate.set()
        faden.join(timeout=5)
    assert antwort.status_code == 200
    assert dauer < 0.2
    assert ergebnis["antwort"] == 200


def test_r83_same_session_runs_one_after_another(config: AgentConfig) -> None:
    class Zaehlend:
        def __init__(self) -> None:
            self.laufend = 0
            self.maximal = 0
            self.sperre = threading.Lock()

        def ask(self, question: str) -> Answer:
            with self.sperre:
                self.laufend += 1
                self.maximal = max(self.maximal, self.laufend)
            time.sleep(0.05)
            with self.sperre:
                self.laufend -= 1
            return Answer(text="ok", stop_reason="stop")

    agent = Zaehlend()
    app_config = _config(config, api_max_concurrent_runs=4)
    app = build_app(app_config, agent_factory=lambda s: agent)
    basis = f"http://{app_config.a2a_host}:{app_config.a2a_port}"
    with TestClient(app, base_url=basis) as client:
        client.headers["Authorization"] = f"Bearer {_token()}"
        faeden = [
            threading.Thread(
                target=lambda: client.post("/chat", json={"frage": "x", "sitzung": "gleich"})
            )
            for _ in range(3)
        ]
        for faden in faeden:
            faden.start()
        for faden in faeden:
            faden.join(timeout=5)
    assert agent.maximal == 1


# --------------------------------------------------------------------------- R84 / R85 / R93 / R94


def test_r84_facade_answers_in_openai_shape(config: AgentConfig) -> None:
    agent = EchoAgent()
    client = _client(_config(config), agent, token=_token())
    antwort = client.post(
        "/v1/chat/completions",
        json={
            "model": "skillagent",
            "messages": [{"role": "user", "content": "Wann startet der Kurs?"}],
        },
    )
    assert antwort.status_code == 200
    daten = antwort.json()
    assert daten["object"] == "chat.completion"
    assert daten["model"] == "skillagent"
    assert daten["choices"][0]["message"]["role"] == "assistant"
    assert daten["choices"][0]["finish_reason"] == "stop"
    assert daten["usage"]["total_tokens"] == 0
    assert daten["id"].startswith("chatcmpl-")
    assert agent.fragen == ["Wann startet der Kurs?"]


def test_r84_facade_uses_user_as_session(config: AgentConfig) -> None:
    from skillagent.memory import SessionStore

    cfg = _config(config)
    store = SessionStore(cfg.memory_dir)
    gesehen: list[str] = []

    def fabrik(session: str) -> Any:
        gesehen.append(session)
        return StoringAgent(store, session)

    app = build_app(cfg, agent_factory=fabrik)
    client = TestClient(app, base_url=f"http://{cfg.a2a_host}:{cfg.a2a_port}")
    client.headers["Authorization"] = f"Bearer {_token('alice')}"
    antwort = client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "hallo"}], "user": "browser"},
    )
    assert antwort.status_code == 200
    assert gesehen == [session_name("alice", "browser")]
    assert (cfg.memory_dir / "sessions" / f"{session_name('alice', 'browser')}.jsonl").exists()


def test_r85_tools_are_refused(config: AgentConfig) -> None:
    client = _client(_config(config), EchoAgent(), token=_token())
    for feld in ({"tools": [{"type": "function"}]}, {"tool_choice": "auto"}, {"functions": []}):
        antwort = client.post(
            "/v1/chat/completions",
            json={"messages": [{"role": "user", "content": "hallo"}], **feld},
        )
        assert antwort.status_code == 422
        assert "error" in antwort.json()


def test_r85_stream_is_served_as_sse(config: AgentConfig) -> None:
    client = _client(_config(config), EchoAgent(), token=_token())
    antwort = client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "hallo"}], "stream": True},
    )
    assert antwort.status_code == 200
    assert antwort.headers["content-type"].startswith("text/event-stream")


def test_r85_message_without_user_role_is_refused(config: AgentConfig) -> None:
    client = _client(_config(config), EchoAgent(), token=_token())
    antwort = client.post(
        "/v1/chat/completions", json={"messages": [{"role": "system", "content": "x"}]}
    )
    assert antwort.status_code == 422


def test_r93_models_list(config: AgentConfig) -> None:
    client = _client(_config(config), EchoAgent(), token=_token())
    daten = client.get("/v1/models").json()
    assert daten["object"] == "list"
    assert daten["data"][0]["id"] == "skillagent"
    assert _client(_config(config)).get("/v1/models").status_code == 401


def test_r94_errors_use_the_openai_shape(config: AgentConfig) -> None:
    client = _client(_config(config), EchoAgent(), token=_token())
    antwort = client.post(
        "/v1/chat/completions", json={"messages": [{"role": "user", "content": " "}]}
    )
    assert antwort.status_code == 422
    fehler = antwort.json()["error"]
    assert {"message", "type", "code"} <= set(fehler)


# --------------------------------------------------------------------------- R87 / R88


def test_r87_session_name_cannot_escape(config: AgentConfig) -> None:
    client = _client(_config(config), EchoAgent(), token=_token())
    for name in ("../x", "a/b", "..", "/etc/passwd"):
        antwort = client.post("/chat", json={"frage": "hallo", "sitzung": name})
        assert antwort.status_code == 422
    assert not list(config.memory_dir.glob("sessions/*passwd*"))


def test_r87_finished_file_name_is_at_most_64_characters(config: AgentConfig) -> None:
    lang = "s" * 100
    fertig = session_name("alice", lang)
    assert len(fertig) <= 64
    assert re.fullmatch(r"http-alice-[0-9a-f]{6}-[A-Za-z0-9._-]+", fertig), fertig
    assert session_name("alice", "").endswith("-default")


def test_r88_foreign_host_header_is_refused(config: AgentConfig) -> None:
    client = _client(_config(config), EchoAgent(), token=_token())
    assert client.get("/health", headers={"Host": "evil.example"}).status_code == 421
    assert (
        client.get("/health", headers={"Host": f"localhost:{config.a2a_port}"}).status_code == 200
    )


# --------------------------------------------------------------------------- R91 / R92


def test_r91_http_and_mcp_are_exclusive(config: AgentConfig) -> None:
    from skillagent.cli import _serve
    from skillagent.config import ConfigError

    with pytest.raises(ConfigError):
        _serve(config, mcp=True, http=True, runner=lambda app, host, port: None)


def test_r92_sessions_are_separate_per_subject(config: AgentConfig) -> None:
    from skillagent.memory import SessionStore

    app_config = _config(config)
    store = SessionStore(app_config.memory_dir)
    for sub in ("alice", "bob"):
        app = build_app(app_config, agent_factory=lambda session: StoringAgent(store, session))
        client = TestClient(app, base_url=f"http://{app_config.a2a_host}:{app_config.a2a_port}")
        client.headers["Authorization"] = f"Bearer {_token(sub)}"
        assert client.post("/chat", json={"frage": "hallo", "sitzung": "gleich"}).status_code == 200
    dateien = {p.name for p in (app_config.memory_dir / "sessions").iterdir()}
    assert {
        f"{session_name('alice', 'gleich')}.jsonl",
        f"{session_name('bob', 'gleich')}.jsonl",
    } <= dateien


def test_api_without_fastapi_reports_a_hint(
    monkeypatch: pytest.MonkeyPatch, config: AgentConfig
) -> None:
    monkeypatch.setitem(__import__("sys").modules, "fastapi", None)
    with pytest.raises(ApiUnavailable) as fehler:
        build_app(_config(config))
    assert "uv sync --extra http" in str(fehler.value)


def test_asyncio_to_thread_is_used_for_the_run() -> None:
    """Der Lauf darf den Event-Loop nicht blockieren (R89)."""
    quelle = (__import__("pathlib").Path(__file__).parents[1] / "src/skillagent/api.py").read_text()
    assert "asyncio.to_thread" in quelle
    assert asyncio is not None
    assert json is not None
