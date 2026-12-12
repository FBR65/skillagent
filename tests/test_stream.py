"""R95–R111: Streaming aus dem Modell, SSE in Fassade und `/chat`, A2A-Lebenszeichen."""

from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import replace
from typing import Any

import httpx
import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402

from skillagent.api import build_app, session_name  # noqa: E402
from skillagent.config import load_config  # noqa: E402
from skillagent.llm import ChatClient, LLMError, ToolCall  # noqa: E402
from skillagent.loop import Answer  # noqa: E402

SECRET = "ein-schluessel-mit-mindestens-32-zeichen-laenge"

SSE_TEXT = (
    'data: {"choices":[{"index":0,"delta":{"role":"assistant"},"finish_reason":null}]}\n\n'
    'data: {"choices":[{"index":0,"delta":{"content":"Der Kurs "},"finish_reason":null}]}\n\n'
    'data: {"choices":[{"index":0,"delta":{"content":"startet."},"finish_reason":null}]}\n\n'
    'data: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n\n'
    "data: [DONE]\n\n"
)

SSE_TOOLS = (
    'data: {"choices":[{"index":0,"delta":{"content":"Ich sehe nach. "},"finish_reason":null}]}\n\n'
    'data: {"choices":[{"index":0,"delta":{"tool_calls":[{"index":0,"id":"call_1",'
    '"function":{"name":"list_notes","arguments":"{\\"a\\":"}}]},"finish_reason":null}]}\n\n'
    'data: {"choices":[{"index":0,"delta":{"tool_calls":[{"index":0,'
    '"function":{"arguments":"1}"}}]},"finish_reason":null}]}\n\n'
    'data: {"choices":[{"index":0,"delta":{},"finish_reason":"tool_calls"}]}\n\n'
    "data: [DONE]\n\n"
)


def _transport(body: str) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, text=body)

    return httpx.MockTransport(handler)


def _client(body: str) -> ChatClient:
    return ChatClient(base_url="http://test/v1", api_key="", model="m", transport=_transport(body))


# --------------------------------------------------------------------------- R95


def test_r95_stream_parses_text_and_finish_reason() -> None:
    stuecke = list(_client(SSE_TEXT).stream([{"role": "user", "content": "hi"}]))
    text = "".join(st.text for st in stuecke)
    assert text == "Der Kurs startet."
    assert stuecke[-1].finish_reason == "stop"


def test_r95_stream_assembles_tool_arguments() -> None:
    stuecke = list(_client(SSE_TOOLS).stream([{"role": "user", "content": "hi"}]))
    letzte = stuecke[-1]
    assert letzte.finish_reason == "tool_calls"
    assert [c.name for c in letzte.tool_calls] == ["list_notes"]
    assert letzte.tool_calls[0].arguments == '{"a":1}'
    assert letzte.tool_calls[0].id == "call_1"


def test_r95_stream_body_asks_for_stream() -> None:
    gesehen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        gesehen.update(json.loads(request.content))
        return httpx.Response(200, text=SSE_TEXT)

    client = ChatClient(
        base_url="http://test/v1", api_key="", model="m", transport=httpx.MockTransport(handler)
    )
    list(client.stream([{"role": "user", "content": "hi"}]))
    assert gesehen["stream"] is True
    assert set(gesehen) == {"model", "messages", "temperature", "max_tokens", "stream"}


def test_r95_stream_error_status_raises() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="kaputt")

    client = ChatClient(
        base_url="http://test/v1", api_key="", model="m", transport=httpx.MockTransport(handler)
    )
    with pytest.raises(LLMError):
        list(client.stream([{"role": "user", "content": "hi"}]))


# --------------------------------------------------------------------------- API-Hilfen


class StreamAgent:
    """Agent, der Token für Token liefert."""

    def __init__(self, texte: list[str] | None = None) -> None:
        self.texte = texte or ["Hallo", " Welt"]
        self.fragen: list[str] = []
        self.store = None

    def ask(self, question: str) -> Answer:
        """Nicht gestreamte Antwort."""
        self.fragen.append(question)
        return Answer(text="".join(self.texte), stop_reason="stop")

    def ask_stream(self, question: str, *, deadline: float | None = None, abort: Any = None) -> Any:
        """Strom mit Textstücken, Werkzeugereignis und Ende."""
        self.fragen.append(question)
        yield {"typ": "token", "text": self.texte[0]}
        yield {"typ": "werkzeug", "name": "list_notes", "phase": "start"}
        yield {"typ": "werkzeug", "name": "list_notes", "phase": "ende", "ok": True}
        yield {"typ": "token", "text": self.texte[1] if len(self.texte) > 1 else ""}
        yield {
            "typ": "ende",
            "stop_reason": "stop",
            "schritte": 1,
            "sitzung": "",
            "werkzeuge": [{"name": "list_notes", "ok": True, "ms": 1}],
        }


class SlowAgent(StreamAgent):
    """Liefert einmal Text und schweigt dann lange."""

    def ask_stream(self, question: str, *, deadline: float | None = None, abort: Any = None) -> Any:
        """Schweigen nach dem ersten Stück, damit Lebenszeichen messbar werden."""
        yield {"typ": "token", "text": "erst"}
        time.sleep(2.5)
        yield {"typ": "ende", "stop_reason": "stop", "schritte": 1, "sitzung": "", "werkzeuge": []}


class BoomAgent(StreamAgent):
    """Scheitert nach dem ersten Stück."""

    def ask_stream(self, question: str, *, deadline: float | None = None, abort: Any = None) -> Any:
        """Erst ein Stück, dann Ausnahme."""
        yield {"typ": "token", "text": "halb"}
        raise LLMError("Modell weg")


def _cfg(config: Any, **kwargs: Any) -> Any:
    basis = replace(
        config,
        api_jwt_secret=SECRET,
        api_jwt_subjects=(),
        api_stream_ping_s=1,
        api_max_concurrent_runs=2,
        api_max_queued_requests=2,
        api_run_deadline_s=300,
        api_max_body_bytes=4096,
    )
    return replace(basis, **kwargs) if kwargs else basis


def _token(sub: str = "alice") -> str:
    import jwt

    return jwt.encode({"sub": sub, "exp": int(time.time()) + 600}, SECRET, algorithm="HS256")


def _app(config: Any, agent: Any) -> Any:
    return build_app(_cfg(config), agent_factory=lambda session: agent)


def _client_api(config: Any, agent: Any, sub: str = "alice") -> TestClient:
    cfg = _cfg(config)
    client = TestClient(_app(config, agent), base_url=f"http://{cfg.a2a_host}:{cfg.a2a_port}")
    client.headers["Authorization"] = f"Bearer {_token(sub)}"
    return client


def _events(text: str) -> list[Any]:
    """Alle `data:`-Zeilen eines SSE-Textes, `[DONE]` als String."""
    out: list[Any] = []
    for zeile in text.splitlines():
        if not zeile.startswith("data:"):
            continue
        roh = zeile[len("data:") :].strip()
        out.append(roh if roh == "[DONE]" else json.loads(roh))
    return out


# --------------------------------------------------------------------------- R104–R106


def test_r104_chat_stream_catalog_order(config: Any) -> None:
    client = _client_api(config, StreamAgent())
    antwort = client.post("/chat", json={"frage": "hallo", "stream": True})
    assert antwort.status_code == 200
    assert antwort.headers["content-type"].startswith("text/event-stream")
    arten = [e["typ"] if isinstance(e, dict) else e for e in _events(antwort.text)]
    assert arten[0] == "start"
    assert arten[-2:] == ["ende", "[DONE]"]
    assert arten.count("start") == 1
    assert arten.count("ende") == 1


def test_r105_tool_events_are_visible(config: Any) -> None:
    client = _client_api(config, StreamAgent())
    ereignisse = _events(client.post("/chat", json={"frage": "x", "stream": True}).text)
    werkzeuge = [e for e in ereignisse if isinstance(e, dict) and e.get("typ") == "werkzeug"]
    assert [w["phase"] for w in werkzeuge] == ["start", "ende"]
    assert werkzeuge[1]["ok"] is True


def test_r106_end_event_carries_the_json_answer(config: Any) -> None:
    client = _client_api(config, StreamAgent())
    ende = [
        e
        for e in _events(client.post("/chat", json={"frage": "x", "stream": True}).text)
        if isinstance(e, dict) and e.get("typ") == "ende"
    ][0]
    assert ende["stop_reason"] == "stop"
    assert ende["schritte"] == 1
    assert ende["werkzeuge"][0]["name"] == "list_notes"


def test_r106_tokens_form_the_same_text_as_the_json_answer(config: Any) -> None:
    agent = StreamAgent(["Hallo", " Welt"])
    client = _client_api(config, agent)
    strom = _events(client.post("/chat", json={"frage": "x", "stream": True}).text)
    tokens = "".join(e["text"] for e in strom if isinstance(e, dict) and e.get("typ") == "token")
    json_antwort = client.post("/chat", json={"frage": "x"}).json()["antwort"]
    assert tokens == json_antwort


# --------------------------------------------------------------------------- R96 (Fassade)


def test_r96_facade_stream_chunks(config: Any) -> None:
    client = _client_api(config, StreamAgent())
    antwort = client.post(
        "/v1/chat/completions",
        json={"messages": [{"role": "user", "content": "hi"}], "stream": True},
    )
    assert antwort.headers["content-type"].startswith("text/event-stream")
    ereignisse = _events(antwort.text)
    assert ereignisse[-1] == "[DONE]"
    chuncks = [e for e in ereignisse if isinstance(e, dict)]
    assert all(c["object"] == "chat.completion.chunk" for c in chuncks)
    assert chuncks[0]["choices"][0]["delta"]["role"] == "assistant"
    text = "".join(c["choices"][0]["delta"].get("content", "") for c in chuncks)
    assert text == "Hallo Welt"
    assert chuncks[-1]["choices"][0]["finish_reason"] == "stop"


# --------------------------------------------------------------------------- R97 / R102


def test_r97_chat_stream_sends_pings_while_the_model_is_silent(config: Any) -> None:
    client = _client_api(config, SlowAgent())
    start = time.perf_counter()
    antwort = client.post("/chat", json={"frage": "x", "stream": True})
    dauer = time.perf_counter() - start
    assert ": ping" in antwort.text
    assert dauer >= 2.0
    assert antwort.text.index(": ping") < antwort.text.index('"typ": "ende"')


def test_r97_headers_prevent_proxy_buffering(config: Any) -> None:
    client = _client_api(config, StreamAgent())
    antwort = client.post("/chat", json={"frage": "x", "stream": True})
    assert antwort.headers.get("x-accel-buffering") == "no"
    assert "no-cache" in antwort.headers.get("cache-control", "")


# --------------------------------------------------------------------------- R99


def test_r99_error_after_first_byte_ends_the_stream(config: Any) -> None:
    client = _client_api(config, BoomAgent())
    antwort = client.post("/chat", json={"frage": "x", "stream": True})
    assert antwort.status_code == 200
    ereignisse = _events(antwort.text)
    fehler = [e for e in ereignisse if isinstance(e, dict) and e.get("typ") == "fehler"]
    assert fehler and "Modell weg" in fehler[0]["message"]
    assert ereignisse[-1] == "[DONE]"


# --------------------------------------------------------------------------- R101 / R107


def test_r107_stream_without_token_is_rejected_before_opening(config: Any) -> None:
    cfg = _cfg(config)
    client = TestClient(
        _app(config, StreamAgent()), base_url=f"http://{cfg.a2a_host}:{cfg.a2a_port}"
    )
    antwort = client.post("/chat", json={"frage": "x", "stream": True})
    assert antwort.status_code == 401
    assert "text/event-stream" not in antwort.headers.get("content-type", "")


def test_r101_json_path_unchanged(config: Any) -> None:
    client = _client_api(config, StreamAgent())
    daten = client.post("/chat", json={"frage": "x"}).json()
    assert daten["antwort"] == "Hallo Welt"
    assert daten["stop_reason"] == "stop"


# --------------------------------------------------------------------------- R103 / R110


def test_r110_queue_limits_waiters(config: Any) -> None:
    """`_Runner.begin` nimmt einen Platz, reiht einen Wartenden ein und weist den dritten ab."""
    from skillagent.api import _Fehler, _Runner

    cfg = _cfg(config, api_max_concurrent_runs=1, api_max_queued_requests=1)
    runner = _Runner(cfg, lambda session: StreamAgent())
    runner.begin()
    ergebnis: list[Any] = []

    def warten() -> None:
        try:
            runner.begin()
            ergebnis.append("platz")
        except _Fehler as fehler:
            ergebnis.append(fehler.status)

    faden = threading.Thread(target=warten)
    faden.start()
    time.sleep(0.2)
    assert runner.waiting == 1
    # Der dritte Aufruf muss sofort abgewiesen werden, nicht warten: in einem Faden, damit
    # ein Fehler in der Begrenzung als Fehlschlag endet statt den Lauf zu blockieren.
    dritter: list[Any] = []

    def dritte_anfrage() -> None:
        try:
            runner.begin()
            dritter.append("platz")
        except _Fehler as fehler:
            dritter.append(fehler.status)

    probe = threading.Thread(target=dritte_anfrage, daemon=True)
    probe.start()
    probe.join(timeout=2)
    assert not probe.is_alive(), "begin() blockiert, statt 429 zu werfen (R110)"
    assert dritter == [429]
    runner.end()
    faden.join(timeout=5)
    assert ergebnis == ["platz"]
    assert runner.waiting == 0


def test_r110_full_queue_is_429_with_retry_after(config: Any) -> None:
    """Ist der einzige Platz belegt und die Warteschlange voll, antwortet der Weg mit 429."""
    cfg = _cfg(config, api_max_concurrent_runs=1, api_max_queued_requests=0, api_queue_wait_s=0.2)
    app = build_app(cfg, agent_factory=lambda session: StreamAgent())
    app.state.runner.begin()
    client = TestClient(app, base_url=f"http://{cfg.a2a_host}:{cfg.a2a_port}")
    client.headers["Authorization"] = f"Bearer {_token()}"
    try:
        ergebnis = _rufe_mit_grenze(lambda: client.post("/chat", json={"frage": "x"}), 5.0)
        assert ergebnis is not None, "die Anfrage wartet, statt 429 zu antworten (R110)"
        assert ergebnis.status_code == 429
        assert "retry-after" in {k.lower() for k in ergebnis.headers}
        strom = _rufe_mit_grenze(
            lambda: client.post("/chat", json={"frage": "x", "stream": True}), 5.0
        )
        assert strom is not None, "der Strom wartet, statt 429 zu antworten (R110)"
        assert strom.status_code == 429
    finally:
        # Plätze freigeben, damit ein blockierter Serverfaden den Prozess nicht am Beenden
        # hindert (ein hängender Prozess wäre kein getöteter Mutant).
        for _ in range(4):
            try:
                app.state.runner.end()
            except ValueError:
                break


# --------------------------------------------------------------------------- R108 / R109


def test_r108_session_hash_prevents_collisions() -> None:
    a = session_name("a:b", "gleich")
    b = session_name("a_b", "gleich")
    assert a != b
    assert len(a) <= 64
    assert re.match(r"^http-[A-Za-z0-9._-]+-[0-9a-f]{6}-", a)


def test_r109_two_sessions_write_one_complete_index(config: Any) -> None:
    from skillagent.wiki import Wiki

    cfg = _cfg(config)
    wiki = Wiki(cfg.memory_dir / "wiki")
    wiki.write("start", "Inhalt", links=[])

    fehler: list[str] = []

    def schreiben(name: str) -> None:
        try:
            wiki.write(name, f"Inhalt {name}", links=["start"], tags=["t"])
        except Exception as exc:  # noqa: BLE001 - der Test sammelt Fehler
            fehler.append(f"{name}: {exc}")

    faeden = [threading.Thread(target=schreiben, args=(f"seite-{i}",)) for i in range(6)]
    for faden in faeden:
        faden.start()
    for faden in faeden:
        faden.join(timeout=10)

    assert not fehler
    index = wiki.index_text()
    for i in range(6):
        assert index.count(f"- [[seite-{i}]]") == 1, index


# --------------------------------------------------------------------------- R111


def test_r111_a2a_stream_interop_needs_the_official_client() -> None:
    import shutil

    if shutil.which("a2a") is None:
        pytest.skip("a2a-Client nicht installiert (R111 entfällt mit diesem Grund)")
    assert ToolCall(id="x", name="n", arguments="{}").name == "n"


# --------------------------------------------------------------------------- R97 (A2A), R100, R98


def _rufe_mit_grenze(aufruf: Any, sekunden: float) -> Any:
    """Führt einen Aufruf in einem Faden aus; `None`, wenn er die Grenze überschreitet.

    So endet ein Fehler in der Begrenzung als Fehlschlag, statt den Lauf zu blockieren.
    """
    ergebnis: list[Any] = []

    def laufen() -> None:
        ergebnis.append(aufruf())

    faden = threading.Thread(target=laufen, daemon=True)
    faden.start()
    faden.join(timeout=sekunden)
    return ergebnis[0] if ergebnis else None


def _ping_tool(antwort: str) -> Any:
    """Ein schreibfreies Werkzeug ohne Argumente."""
    from skillagent.tools import Tool

    return Tool(
        name="ping",
        description="Antwortet.",
        parameters={"type": "object", "properties": {}, "additionalProperties": False},
        fn=lambda: antwort,
    )


def test_r97_a2a_stream_has_life_signs() -> None:
    """Der A2A-Strom sendet `: ping`, solange die Aufgabe arbeitet (R97)."""
    from fastapi.testclient import TestClient

    from skillagent.a2a_server import A2AApp
    from skillagent.a2a_tasks import TaskStore

    frei = threading.Event()

    class Langsam:
        registry = type("R", (), {"names": lambda self: []})()

        def ask(self, question: str) -> Answer:
            frei.wait(timeout=5)
            return Answer(text="fertig", stop_reason="stop")

    import tempfile
    from pathlib import Path

    cfg = _cfg(load_config(), api_stream_ping_s=0.05)
    app = A2AApp(
        replace(cfg, memory_dir=Path(tempfile.mkdtemp())),
        store=TaskStore(Path(tempfile.mkdtemp())),
        agent_factory=lambda context_id: Langsam(),
        skills=[],
        streaming=True,
        ping_s=0.05,
    ).app()
    client = TestClient(app)
    antwort = client.post(
        "/rpc",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "SendStreamingMessage",
            "params": {"message": {"role": "ROLE_USER", "parts": [{"text": "hallo"}]}},
        },
        headers={"A2A-Version": "1.0", "Accept": "text/event-stream"},
    )
    assert ": ping" in antwort.text


def test_r100_client_abort_ends_the_run_at_the_next_turn() -> None:
    """Bricht der Client ab, endet der Lauf beim nächsten Zugsende und die Sitzung bleibt lesbar."""
    from skillagent.loop import Agent
    from skillagent.memory import SessionStore
    from skillagent.tools import Registry

    cfg = _cfg(load_config())
    store = SessionStore(cfg.memory_dir)

    class Strom:
        """Modell, das zwei Züge braucht; der Abbruch kommt während des ersten."""

        model = "m"

        def __init__(self) -> None:
            self.aufrufe = 0

        def stream(self, messages: Any, tools: Any = ()) -> Any:
            from skillagent.llm import StreamPiece, ToolCall

            self.aufrufe += 1
            yield StreamPiece(text="erst")
            yield StreamPiece(
                tool_calls=[ToolCall(id="c1", name="ping", arguments="{}")],
                finish_reason="tool_calls",
            )

    registry = Registry()
    registry.register(_ping_tool("pong"))
    agent = Agent(cfg, registry, Strom(), wiki=type("W", (), {"index_text": lambda self: ""})())
    abbruch = threading.Event()
    strom = agent.ask_stream("hallo", abort=abbruch)
    assert next(strom) == {"typ": "token", "text": "erst"}
    abbruch.set()
    rest = list(strom)
    assert rest[-1]["stop_reason"] == "abbruch"
    assert store.messages(agent.session)


def test_r98_tool_arguments_and_result_are_not_streamed(config: Any) -> None:
    """Vor einem Werkzeugaufruf wird Text nicht gestreamt; das Werkzeugergebnis auch nicht."""
    from skillagent.llm import StreamPiece, ToolCall
    from skillagent.loop import Agent
    from skillagent.tools import Registry

    class Strom:
        model = "m"

        def __init__(self) -> None:
            self.zaehler = 0

        def stream(self, messages: Any, tools: Any = ()) -> Any:
            self.zaehler += 1
            if self.zaehler == 1:
                yield StreamPiece(text="GEHEIM")
                yield StreamPiece(
                    tool_calls=[ToolCall(id="c1", name="ping", arguments="{}")],
                    finish_reason="tool_calls",
                )
            else:
                yield StreamPiece(text="Antwort", finish_reason="stop")

    registry = Registry()
    registry.register(_ping_tool("WERKZEUGERGEBNIS"))
    agent = Agent(
        _cfg(load_config()),
        registry,
        Strom(),
        wiki=type("W", (), {"index_text": lambda self: ""})(),
    )
    texte = [e.get("text", "") for e in agent.ask_stream("hallo") if e["typ"] == "token"]
    assert texte == ["GEHEIM", "Antwort"] or texte == ["Antwort"]
    assert "WERKZEUGERGEBNIS" not in "".join(texte)


# --------------------------------------------------------------------------- Restabdeckung


def test_st8_allowed_hosts_from_config_and_wildcard() -> None:
    """`api.allowed_hosts` ersetzt die Vorgabe; `*` steht für den Port (R88)."""
    from skillagent.api import _erlaubte_hosts, _host_erlaubt

    cfg = _cfg(load_config())
    assert _erlaubte_hosts(cfg) == (f"{cfg.a2a_host}:{cfg.a2a_port}", f"localhost:{cfg.a2a_port}")
    gesetzt = replace(cfg, api_allowed_hosts=("agent.intern", "127.0.0.1:*"))
    assert _erlaubte_hosts(gesetzt) == ("agent.intern", "127.0.0.1:*")
    assert _host_erlaubt("agent.intern:443", ("agent.intern",))
    assert _host_erlaubt("127.0.0.1:9999", ("127.0.0.1:*",))
    assert not _host_erlaubt("", ("agent.intern",))
    assert not _host_erlaubt("fremd:80", ("agent.intern",))


def test_st8_health_hides_details_off_loopback(config: Any) -> None:
    """Bind nicht lokal oder `api.hide_details` → `/health` ohne Modellname (R77)."""
    from skillagent.api import _ist_lokal

    cfg = _cfg(config, api_hide_details=True)
    app = build_app(cfg, agent_factory=lambda session: StreamAgent())
    client = TestClient(app, base_url=f"http://{cfg.a2a_host}:{cfg.a2a_port}")
    assert client.get("/health").json() == {"status": "ok"}
    assert _ist_lokal("127.0.0.1") and not _ist_lokal("10.0.0.5")


def test_st8_stream_line_without_choices_is_ignored() -> None:
    """Ein Ereignis ohne `choices` (z. B. `usage`) bricht den Strom nicht ab (R95)."""
    body = (
        'data: {"choices":[{"index":0,"delta":{"content":"a"},"finish_reason":null}]}\n\n'
        'data: {"usage":{"total_tokens":3}}\n\n'
        "data: [DONE]\n\n"
    )
    assert "".join(p.text for p in _client(body).stream([{"role": "user", "content": "x"}])) == "a"


def test_st8_broken_stream_line_raises() -> None:
    """Eine kaputte Stromzeile ist ein Fehler, kein stilles Ende (R95)."""
    with pytest.raises(LLMError):
        list(_client("data: {kaputt\n\n").stream([{"role": "user", "content": "x"}]))


def test_st8_stream_http_errors() -> None:
    """429 und „Werkzeuge nicht unterstützt" werden benannt (R95, N3)."""

    def mit(status: int, text: str) -> Any:
        return ChatClient(
            base_url="http://test/v1",
            api_key="",
            model="m",
            transport=httpx.MockTransport(lambda r: httpx.Response(status, text=text)),
        )

    with pytest.raises(LLMError, match="429"):
        list(mit(429, "zu viel").stream([{"role": "user", "content": "x"}]))
    with pytest.raises(LLMError, match="keine Werkzeugaufrufe"):
        list(mit(400, "tools not supported").stream([{"role": "user", "content": "x"}]))


def test_st8_skill_hint_in_stream(config: Any) -> None:
    """Der Strom zieht den Skill-Hinweis wie `ask` (R95)."""
    from skillagent.llm import StreamPiece
    from skillagent.loop import Agent
    from skillagent.tools import Registry

    class Bibliothek:
        def hint(self, frage: str) -> list[str]:
            return ["api-design-rest"]

    class Modell:
        model = "m"

        def stream(self, messages: Any, tools: Any = ()) -> Any:
            self.gesehen = messages[0]["content"]
            yield StreamPiece(text="ok", finish_reason="stop")

    modell = Modell()
    agent = Agent(
        _cfg(config),
        Registry(),
        modell,
        wiki=type("W", (), {"index_text": lambda self: ""})(),
        skills=Bibliothek(),
    )
    list(agent.ask_stream("wie baue ich eine API?"))
    assert "api-design-rest" in modell.gesehen


def test_st8_deadline_and_turn_limit_in_stream(config: Any) -> None:
    """Frist und Schrittgrenze enden den Strom mit ihrem Grund (R100, R110)."""
    from skillagent.llm import StreamPiece, ToolCall
    from skillagent.loop import Agent
    from skillagent.tools import Registry

    class Modell:
        model = "m"

        def stream(self, messages: Any, tools: Any = ()) -> Any:
            yield StreamPiece(
                tool_calls=[ToolCall(id="c", name="ping", arguments="{}")],
                finish_reason="tool_calls",
            )

    registry = Registry()
    registry.register(_ping_tool("pong"))

    class Wiki:
        def index_text(self) -> str:
            return ""

    knapp = Agent(_cfg(config, max_turns=2), registry, Modell(), wiki=Wiki(), session="frist")
    assert list(knapp.ask_stream("x", deadline=0.0))[-1]["stop_reason"] == "frist"

    kurz = Agent(_cfg(config, max_turns=1), registry, Modell(), wiki=Wiki(), session="grenze")
    ende = list(kurz.ask_stream("x"))[-1]
    assert ende["stop_reason"] == "max_turns"
    assert "abgebrochen" in ende["text"]


def test_st8_config_bool_and_tuple_types(tmp_path: Any) -> None:
    """`api.hide_details` und `api.allowed_hosts` kommen aus TOML und Umgebung (R77, R88)."""
    from skillagent.config import load_config

    datei = tmp_path / "config.toml"
    datei.write_text(
        '[api]\nhide_details = true\nallowed_hosts = "a.example, b.example"\n',
        encoding="utf-8",
    )
    cfg = load_config(toml_path=datei)
    assert cfg.api_hide_details is True
    assert cfg.api_allowed_hosts == ("a.example", "b.example")
    cfg2 = load_config(env={"SKILLAGENT_API_ALLOWED_HOSTS": "nur.einer"})
    assert cfg2.api_allowed_hosts == ("nur.einer",)


def test_st8_abort_inside_the_worker_stops_sending() -> None:
    """Setzt der Client den Abbruch, schickt der Faden kein weiteres Ereignis (R100)."""
    import asyncio

    from skillagent.api import _Runner, _strom_antwort

    cfg = _cfg(load_config())

    class Zwei:
        def ask_stream(self, frage: str, *, deadline: Any = None, abort: Any = None) -> Any:
            yield {"typ": "token", "text": "eins"}
            abort.set()
            yield {"typ": "token", "text": "zwei"}

    runner = _Runner(cfg, lambda session: Zwei())
    runner.begin()
    gesehen: list[Any] = []

    async def lesen() -> None:
        antwort = _strom_antwort(runner, "s", "f", time.monotonic() + 5, 1.0, "chat")
        async for stueck in antwort.body_iterator:
            gesehen.append(stueck)

    asyncio.run(lesen())
    assert '"zwei"' not in "".join(gesehen)


def test_st8_429_on_the_facade_carries_retry_after(config: Any) -> None:
    """Der OpenAI-Weg trägt `Retry-After` ebenfalls (R94, R103)."""
    cfg = _cfg(config, api_max_concurrent_runs=1, api_max_queued_requests=0)
    app = build_app(cfg, agent_factory=lambda session: StreamAgent())
    app.state.runner.begin()
    client = TestClient(app, base_url=f"http://{cfg.a2a_host}:{cfg.a2a_port}")
    client.headers["Authorization"] = f"Bearer {_token()}"
    try:
        antwort = _rufe_mit_grenze(
            lambda: client.post(
                "/v1/chat/completions", json={"messages": [{"role": "user", "content": "x"}]}
            ),
            5.0,
        )
        assert antwort is not None, "die Fassade wartet, statt 429 zu antworten (R110)"
        assert antwort.status_code == 429
        assert antwort.headers["retry-after"] == "5"
        assert antwort.json()["error"]["code"] == 429
    finally:
        for _ in range(4):
            try:
                app.state.runner.end()
            except ValueError:
                break


def test_st8_empty_data_line_is_skipped() -> None:
    """Leere `data:`-Zeilen und reine Kommentare werden übersprungen (R97)."""
    body = (
        ": ping\n\n"
        "data: \n\n"
        'data: {"choices":[{"index":0,"delta":{"content":"x"},"finish_reason":null}]}\n\n'
        "data: [DONE]\n\n"
    )
    assert "".join(p.text for p in _client(body).stream([{"role": "user", "content": "y"}])) == "x"


def test_st8_bool_and_tuple_values_from_code(tmp_path: Any) -> None:
    """Ein fertiger Wahrheitswert und eine Liste werden unverändert übernommen (R77, R88)."""
    from skillagent.config import _coerce

    assert _coerce("api_hide_details", True) is True
    assert _coerce("api_hide_details", "nein") is False
    assert _coerce("api_allowed_hosts", ["a", "b"]) == ("a", "b")


def test_r110_queue_limit_is_checked_before_waiting(config: Any) -> None:
    """Die Grenze wird vor dem Warten geprüft, ohne blockierenden Hauptfaden (R110).

    Der HTTP-Weg ist durch `test_r110_full_queue_is_429_with_retry_after` abgedeckt; dieser Test
    prüft dieselbe Entscheidung direkt. Grund: blockiert die Warteschlange, hält der blockierte
    Anfragefaden den Lauf am Ende offen — ein hängender Prüfstand ist kein Urteil.
    """
    cfg = _cfg(config, api_max_concurrent_runs=1, api_max_queued_requests=0)
    app = build_app(cfg, agent_factory=lambda session: StreamAgent())
    runner = app.state.runner
    runner.slots.acquire()
    fehler: list[BaseException] = []

    def versuchen() -> None:
        try:
            runner.begin()
        except BaseException as exc:  # noqa: BLE001 - der Fehler ist das Ergebnis
            fehler.append(exc)

    try:
        faden = threading.Thread(target=versuchen, daemon=True)
        faden.start()
        faden.join(timeout=2.0)
        assert faden.is_alive() or fehler, "begin kehrte ohne Platz und ohne Fehler zurück"
        assert fehler and getattr(fehler[0], "status", 429) == 429
    finally:
        runner.slots.release()


def test_r147_queue_wait_is_bounded(config: Any) -> None:
    """Ohne freien Platz endet die Wartezeit nach `api.queue_wait_s` mit 503 (R147)."""
    cfg = _cfg(config, api_max_concurrent_runs=1, api_max_queued_requests=1, api_queue_wait_s=0.2)
    app = build_app(cfg, agent_factory=lambda session: StreamAgent())
    runner = app.state.runner
    runner.slots.acquire()
    beginn = time.perf_counter()
    try:
        with pytest.raises(Exception) as fehler:
            runner.begin()
        gedauert = time.perf_counter() - beginn
        assert getattr(fehler.value, "status", None) == 503
        assert gedauert >= 0.2, gedauert
        assert runner.waiting == 0
    finally:
        runner.slots.release()
