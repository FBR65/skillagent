"""R66 Teil (b) und Client-Fehlerpfade: echter Port, echter HTTP-Verkehr."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest

from skillagent.a2a_client import A2AClient, A2AError, a2a_tool
from skillagent.a2a_server import A2AApp
from skillagent.a2a_tasks import TASK_STATE_COMPLETED, TaskStore
from skillagent.config import AgentConfig
from skillagent.loop import Answer
from skillagent.tools import Registry

from .support.a2a_runner import RunningApp


class EchoAgent:
    """Answers with a fixed text."""

    def __init__(self, text: str = "Antwort vom Partner") -> None:
        self.text = text
        self.fragen: list[str] = []

    def ask(self, question: str) -> Answer:
        """Record and answer."""
        self.fragen.append(question)
        return Answer(text=self.text)


def _factory(config: AgentConfig, store_name: str, agent: EchoAgent) -> object:
    """Build the app for the port the server really uses."""

    def build(port: int) -> object:
        cfg = replace(config, a2a_port=port)
        return A2AApp(
            cfg,
            store=TaskStore(config.memory_dir / store_name),
            agent_factory=lambda ctx: agent,
            skills=[],
        ).app()

    return build


def test_r66_part_b_own_client_against_own_instance(config: AgentConfig) -> None:
    agent = EchoAgent()
    with RunningApp(factory=_factory(config, "peer", agent)) as laufend:
        client = A2AClient(laufend.base_url, peers=())
        card = client.card()
        assert card["supportedInterfaces"][0]["protocolVersion"] == "1.0"
        ergebnis = client.send("Wie spät ist es?")
        client.close()
    assert ergebnis.text == "Antwort vom Partner"
    assert ergebnis.state == TASK_STATE_COMPLETED
    assert ergebnis.task_id
    assert agent.fragen == ["Wie spät ist es?"]


def test_a2a_client_refuses_an_old_protocol_version(config: AgentConfig) -> None:
    class OldApp(A2AApp):
        def card(self) -> dict[str, object]:
            karte = super().card()
            karte["supportedInterfaces"][0]["protocolVersion"] = "0.3"  # type: ignore[index]
            return karte

    def build(port: int) -> object:
        cfg = replace(config, a2a_port=port)
        return OldApp(
            cfg,
            store=TaskStore(config.memory_dir / "alt"),
            agent_factory=lambda ctx: EchoAgent(),
            skills=[],
        ).app()

    with RunningApp(factory=build) as laufend:
        client = A2AClient(laufend.base_url, peers=())
        with pytest.raises(A2AError) as err:
            client.card()
        client.close()
    assert "0.3" in str(err.value)


def test_a2a_client_reports_unreachable_peer() -> None:
    client = A2AClient("http://127.0.0.1:1", timeout=0.5)
    with pytest.raises(A2AError) as err:
        client.card()
    client.close()
    assert "erreichbar" in str(err.value)


def test_a2a_tool_sends_to_a_local_peer(config: AgentConfig) -> None:
    reg = Registry()
    reg.register(a2a_tool(()))
    with RunningApp(factory=_factory(config, "tool", EchoAgent("Partnerantwort"))) as laufend:
        ergebnis = reg.dispatch("a2a_send", json.dumps({"url": laufend.base_url, "text": "hallo"}))
    assert ergebnis.is_error is False
    assert "Partnerantwort" in ergebnis.text
    assert "TASK_STATE_COMPLETED" in ergebnis.text


def test_a2a_tool_refuses_a_foreign_url() -> None:
    reg = Registry()
    reg.register(a2a_tool(()))
    ergebnis = reg.dispatch(
        "a2a_send", json.dumps({"url": "http://evil.example.org", "text": "hallo"})
    )
    assert ergebnis.is_error is True
    assert "a2a.peers" in ergebnis.text


def test_a2a_tool_respects_a_configured_peer_list(config: AgentConfig) -> None:
    reg = Registry()
    reg.register(a2a_tool(("https://peer.example.org",)))
    ergebnis = reg.dispatch(
        "a2a_send", json.dumps({"url": "http://127.0.0.1:8787", "text": "hallo"})
    )
    assert ergebnis.is_error is True
    assert "peer.example.org" in ergebnis.text
