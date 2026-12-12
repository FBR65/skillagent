"""R70–R73: A2A streaming (`SendStreamingMessage`, `SubscribeToTask`)."""

from __future__ import annotations

import json
import threading
from typing import Any

import httpx

from skillagent.a2a_server import A2AApp
from skillagent.a2a_tasks import (
    TASK_STATE_COMPLETED,
    TASK_STATE_WORKING,
    TaskStore,
)
from skillagent.config import AgentConfig
from skillagent.loop import Answer

from .support.a2a_runner import RunningApp


class EchoAgent:
    """Answers with a fixed text."""

    def ask(self, question: str) -> Answer:
        """Answer."""
        return Answer(text="gestreamte Antwort", stop_reason="stop")


class GateAgent:
    """Waits for a gate before answering, so the stream has time to be observed."""

    def __init__(self) -> None:
        self.gate = threading.Event()
        self.started = threading.Event()

    def ask(self, question: str) -> Answer:
        """Block until released."""
        self.started.set()
        self.gate.wait(timeout=10)
        return Answer(text="nach der Freigabe", stop_reason="stop")


def _app(config: AgentConfig, agent: Any, *, streaming: bool = True) -> Any:
    store = TaskStore(config.memory_dir)
    return A2AApp(
        config, store=store, agent_factory=lambda ctx: agent, skills=[], streaming=streaming
    )


def _sse_events(text: str) -> list[dict[str, Any]]:
    """Parse the `data:` lines of an SSE answer."""
    return [
        json.loads(line[len("data:") :].strip())
        for line in text.splitlines()
        if line.startswith("data:")
    ]


def _stream(base: str, method: str, params: dict[str, Any]) -> httpx.Response:
    return httpx.post(
        f"{base}/rpc",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"A2A-Version": "1.0", "Accept": "text/event-stream"},
        timeout=15.0,
    )


def test_r70_stream_has_the_required_event_order(config: AgentConfig) -> None:
    with RunningApp(_app(config, EchoAgent()).app()) as laufend:
        antwort = _stream(
            laufend.base_url,
            "SendStreamingMessage",
            {"message": {"role": "ROLE_USER", "parts": [{"text": "hallo"}]}},
        )
    assert antwort.status_code == 200
    assert "text/event-stream" in antwort.headers["content-type"]
    ereignisse = _sse_events(antwort.text)
    assert len(ereignisse) >= 3
    assert all(event["jsonrpc"] == "2.0" for event in ereignisse)

    erster = ereignisse[0]["result"]["task"]
    assert erster["status"]["state"] == TASK_STATE_WORKING

    arten = [list(event["result"].keys()) for event in ereignisse[1:]]
    assert any("artifactUpdate" in art for art in arten)
    letzter = ereignisse[-1]["result"]
    assert "statusUpdate" in letzter
    assert letzter["statusUpdate"]["status"]["state"] == TASK_STATE_COMPLETED


def test_r70_stream_reports_artifacts_after_the_answer(config: AgentConfig) -> None:
    with RunningApp(_app(config, EchoAgent()).app()) as laufend:
        antwort = _stream(
            laufend.base_url,
            "SendStreamingMessage",
            {"message": {"role": "ROLE_USER", "parts": [{"text": "hallo"}]}},
        )
    ereignisse = _sse_events(antwort.text)
    artefakte = [
        event["result"]["artifactUpdate"]["artifact"]
        for event in ereignisse
        if "artifactUpdate" in event["result"]
    ]
    assert artefakte
    assert artefakte[0]["parts"][0]["text"] == "gestreamte Antwort"


def test_r70_stream_shows_working_while_the_agent_runs(config: AgentConfig) -> None:
    agent = GateAgent()
    with (
        RunningApp(_app(config, agent).app()) as laufend,
        httpx.stream(
            "POST",
            f"{laufend.base_url}/rpc",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "SendStreamingMessage",
                "params": {"message": {"role": "ROLE_USER", "parts": [{"text": "hallo"}]}},
            },
            headers={"A2A-Version": "1.0", "Accept": "text/event-stream"},
            timeout=15.0,
        ) as strom,
    ):
        zeilen: list[str] = []
        for line in strom.iter_lines():
            if line.startswith("data:"):
                zeilen.append(line)
            if len(zeilen) == 1:
                break
        agent.gate.set()
    assert zeilen
    erstes = json.loads(zeilen[0][len("data:") :].strip())
    assert erstes["result"]["task"]["status"]["state"] == TASK_STATE_WORKING


def test_r71_subscribe_is_refused_for_a_finished_task(config: AgentConfig) -> None:
    app = _app(config, EchoAgent())
    with RunningApp(app.app()) as laufend:
        antwort = _stream(laufend.base_url, "SubscribeToTask", {"id": "gibtsnicht"})
    assert antwort.json()["error"]["code"] == -32001

    store = TaskStore(config.memory_dir / "fertig")
    fertig = store.create("ctx-1", {"role": "ROLE_USER", "parts": [{"text": "a"}]})
    store.complete(fertig.id, "erledigt")
    app2 = A2AApp(
        config, store=store, agent_factory=lambda ctx: EchoAgent(), skills=[], streaming=True
    )
    with RunningApp(app2.app()) as laufend:
        antwort2 = _stream(laufend.base_url, "SubscribeToTask", {"id": fertig.id})
    assert antwort2.json()["error"]["code"] == -32004


def test_r71_subscribe_to_a_running_task_starts_with_its_state(config: AgentConfig) -> None:
    store = TaskStore(config.memory_dir / "laufend")
    laufend_task = store.create("ctx-2", {"role": "ROLE_USER", "parts": [{"text": "a"}]})
    app = A2AApp(
        config, store=store, agent_factory=lambda ctx: EchoAgent(), skills=[], streaming=True
    )
    with (
        RunningApp(app.app()) as laufend,
        httpx.stream(
            "POST",
            f"{laufend.base_url}/rpc",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "SubscribeToTask",
                "params": {"id": laufend_task.id},
            },
            headers={"A2A-Version": "1.0", "Accept": "text/event-stream"},
            timeout=15.0,
        ) as strom,
    ):
        erste = ""
        for line in strom.iter_lines():
            if line.startswith("data:"):
                erste = line
                break
        assert "text/event-stream" in strom.headers["content-type"]
    ereignis = json.loads(erste[len("data:") :].strip())
    assert ereignis["result"]["task"]["id"] == laufend_task.id
    assert ereignis["result"]["task"]["status"]["state"] == TASK_STATE_WORKING


def test_r72_card_reports_streaming_only_when_built(config: AgentConfig) -> None:
    mit = _app(config, EchoAgent(), streaming=True)
    ohne = _app(config, EchoAgent(), streaming=False)
    assert mit.card()["capabilities"]["streaming"] is True
    assert ohne.card()["capabilities"]["streaming"] is False


def test_r73_client_disconnect_does_not_lose_the_task(config: AgentConfig) -> None:
    agent = GateAgent()
    app = _app(config, agent)
    with RunningApp(app.app()) as laufend:
        with httpx.stream(
            "POST",
            f"{laufend.base_url}/rpc",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "SendStreamingMessage",
                "params": {"message": {"role": "ROLE_USER", "parts": [{"text": "hallo"}]}},
            },
            headers={"A2A-Version": "1.0", "Accept": "text/event-stream"},
            timeout=15.0,
        ) as strom:
            for line in strom.iter_lines():
                if line.startswith("data:"):
                    break  # Client bricht ab
            agent.gate.set()
        # Aufgabe muss trotzdem fertig werden
        for _ in range(50):
            aufgaben = list(app.store._tasks.values())  # noqa: SLF001 - test inspection
            if aufgaben and aufgaben[0].state == TASK_STATE_COMPLETED:
                break
            threading.Event().wait(0.05)
        get = httpx.post(
            f"{laufend.base_url}/rpc",
            json={"jsonrpc": "2.0", "id": 2, "method": "GetTask", "params": {"id": aufgaben[0].id}},
            headers={"A2A-Version": "1.0"},
            timeout=10.0,
        )
    assert get.json()["result"]["task"]["status"]["state"] == TASK_STATE_COMPLETED


def test_streaming_without_the_flag_is_refused(config: AgentConfig) -> None:
    app = _app(config, EchoAgent(), streaming=False)
    with RunningApp(app.app()) as laufend:
        antwort = _stream(
            laufend.base_url,
            "SendStreamingMessage",
            {"message": {"role": "ROLE_USER", "parts": [{"text": "hallo"}]}},
        )
    assert antwort.json()["error"]["code"] == -32004


def test_r145_task_deadline_ends_with_failed() -> None:
    """Läuft die Aufgabenfrist ab, endet der Strom mit TASK_STATE_FAILED und „frist\" (R145)."""
    import time as _time
    from pathlib import Path as _Path
    from tempfile import mkdtemp

    from fastapi.testclient import TestClient

    from skillagent.a2a_server import A2AApp
    from skillagent.a2a_tasks import TaskStore
    from skillagent.config import load_config

    class Langsam:
        def ask(self, frage: str) -> object:
            _time.sleep(3)
            return type("A", (), {"text": "zu spät"})()

    cfg = load_config(env={"SKILLAGENT_PROFILE": "local"})
    app = A2AApp(
        cfg,
        store=TaskStore(_Path(mkdtemp())),
        agent_factory=lambda context_id: Langsam(),
        skills=[],
        streaming=True,
        ping_s=5.0,
        task_deadline_s=0.2,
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
    assert "TASK_STATE_FAILED" in antwort.text
    assert '"frist"' in antwort.text or '"text": "frist"' in antwort.text
