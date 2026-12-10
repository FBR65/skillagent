"""Remaining streaming branches: bad input, agent failure, subscribe on finished task."""

from __future__ import annotations

import json
import threading
from typing import Any

import httpx
import pytest

from skillagent.a2a_server import A2AApp
from skillagent.a2a_tasks import TASK_STATE_FAILED, TASK_STATE_WORKING, TaskStore
from skillagent.config import AgentConfig
from skillagent.loop import Answer

from .support.a2a_runner import RunningApp


class BoomAgent:
    """Fails on every question."""

    def ask(self, question: str) -> Answer:
        """Raise."""
        raise RuntimeError("Modell weg")


class EchoAgent:
    """Answers immediately."""

    def ask(self, question: str) -> Answer:
        """Answer."""
        return Answer(text="ok", stop_reason="stop")


def _app(config: AgentConfig, agent: Any, *, streaming: bool = True) -> A2AApp:
    return A2AApp(
        config,
        store=TaskStore(config.memory_dir),
        agent_factory=lambda ctx: agent,
        skills=[],
        streaming=streaming,
    )


def _post(base: str, method: str, params: dict[str, Any]) -> httpx.Response:
    return httpx.post(
        f"{base}/rpc",
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        headers={"A2A-Version": "1.0"},
        timeout=15.0,
    )


def test_stream_without_a_message_is_rejected(config: AgentConfig) -> None:
    with RunningApp(_app(config, EchoAgent()).app()) as laufend:
        antwort = _post(laufend.base_url, "SendStreamingMessage", {})
    assert antwort.json()["error"]["code"] == -32602


def test_stream_without_text_is_rejected(config: AgentConfig) -> None:
    with RunningApp(_app(config, EchoAgent()).app()) as laufend:
        antwort = _post(
            laufend.base_url,
            "SendStreamingMessage",
            {"message": {"role": "ROLE_USER", "parts": [{"text": " "}]}},
        )
    assert antwort.json()["error"]["code"] == -32602


def test_failing_agent_ends_the_stream_with_a_status(config: AgentConfig) -> None:
    with RunningApp(_app(config, BoomAgent()).app()) as laufend:
        antwort = _post(
            laufend.base_url,
            "SendStreamingMessage",
            {"message": {"role": "ROLE_USER", "parts": [{"text": "hallo"}]}},
        )
    ereignisse = [
        json.loads(line[len("data:") :].strip())
        for line in antwort.text.splitlines()
        if line.startswith("data:")
    ]
    letzter = ereignisse[-1]["result"]["statusUpdate"]
    assert letzter["status"]["state"] == TASK_STATE_FAILED
    assert "Modell weg" in letzter["status"]["message"]["parts"][0]["text"]


def test_subscribe_without_streaming_is_refused(config: AgentConfig) -> None:
    store = TaskStore(config.memory_dir / "ohne")
    offen = store.create("ctx-1", {"role": "ROLE_USER", "parts": [{"text": "a"}]})
    app = A2AApp(
        config, store=store, agent_factory=lambda ctx: EchoAgent(), skills=[], streaming=False
    )
    with RunningApp(app.app()) as laufend:
        antwort = _post(laufend.base_url, "SubscribeToTask", {"id": offen.id})
    assert antwort.json()["error"]["code"] == -32004


def test_subscribe_times_out_with_a_message(
    config: AgentConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    import skillagent.a2a_server as modul

    monkeypatch.setattr(modul, "STREAM_TIMEOUT_S", 0.2)
    store = TaskStore(config.memory_dir / "frist")
    offen = store.create("ctx-2", {"role": "ROLE_USER", "parts": [{"text": "a"}]})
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
                "params": {"id": offen.id},
            },
            headers={"A2A-Version": "1.0", "Accept": "text/event-stream"},
            timeout=15.0,
        ) as strom,
    ):
        rahmen = [line for line in strom.iter_lines() if line.startswith("data:")]
    letzter = json.loads(rahmen[-1][len("data:") :].strip())
    status = letzter["result"]["statusUpdate"]["status"]
    assert status["state"] == TASK_STATE_WORKING
    assert (
        "30 s" in status["message"]["parts"][0]["text"]
        or "Strom endet" in (status["message"]["parts"][0]["text"])
    )


def test_stream_reports_working_until_the_agent_finishes(config: AgentConfig) -> None:
    """Mehrere statusUpdate-Ereignisse, solange der Agent noch rechnet."""

    class SlowAgent:
        def __init__(self) -> None:
            self.gate = threading.Event()

        def ask(self, question: str) -> Answer:
            self.gate.wait(timeout=5)
            return Answer(text="spät", stop_reason="stop")

    agent = SlowAgent()
    app = A2AApp(
        config,
        store=TaskStore(config.memory_dir / "langsam"),
        agent_factory=lambda ctx: agent,
        skills=[],
        streaming=True,
    )
    with (
        RunningApp(app.app()) as laufend,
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
        gesehen = 0
        for line in strom.iter_lines():
            if line.startswith("data:"):
                gesehen += 1
                if gesehen == 3:
                    agent.gate.set()
    assert gesehen >= 3
