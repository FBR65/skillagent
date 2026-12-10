"""Last A2A branches: allowlist details, card fallbacks, task continuation."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

import pytest
from starlette.testclient import TestClient

from skillagent.a2a_client import A2AClient, A2AError, allowed
from skillagent.a2a_server import A2AApp
from skillagent.a2a_tasks import TaskStore
from skillagent.config import AgentConfig
from skillagent.loop import Answer

from .support.a2a_runner import RunningApp


class EchoAgent:
    """Answers with a fixed text."""

    ask_count = 0

    def ask(self, question: str) -> Answer:
        """Answer."""
        EchoAgent.ask_count += 1
        return Answer(text=f"antwort {EchoAgent.ask_count}")


def test_allowlist_skips_invalid_entries() -> None:
    assert allowed("http://peer.example.org", ("ftp://other", "http://peer.example.org"))
    assert not allowed("http://peer.example.org", ("ftp://other",))


def test_client_refuses_a_foreign_url_in_the_constructor() -> None:
    with pytest.raises(A2AError) as err:
        A2AClient("http://evil.example.org", peers=())
    assert "nicht auf der Liste" in str(err.value)


def test_card_without_a_jsonrpc_interface_falls_back_to_the_base_url() -> None:
    def build(port: int) -> Any:
        from starlette.applications import Starlette
        from starlette.responses import JSONResponse
        from starlette.routing import Route

        async def card(request: Any) -> JSONResponse:
            return JSONResponse(
                {
                    "name": "ohne-schnittstelle",
                    "version": "1.0.0",
                    "supportedInterfaces": [],
                    "skills": [],
                }
            )

        return Starlette(routes=[Route("/.well-known/agent-card.json", card)])

    with RunningApp(factory=build) as laufend:
        client = A2AClient(laufend.base_url)
        with pytest.raises(A2AError) as err:
            client.card()
        client.close()
    assert "keine Angabe" in str(err.value)


def test_peer_with_http_500_is_reported() -> None:
    def build(port: int) -> Any:
        from starlette.applications import Starlette
        from starlette.responses import JSONResponse
        from starlette.routing import Route

        async def card(request: Any) -> JSONResponse:
            return JSONResponse(
                {
                    "name": "kaputt",
                    "version": "1.0.0",
                    "supportedInterfaces": [
                        {
                            "url": f"http://127.0.0.1:{port}/rpc",
                            "protocolBinding": "JSONRPC",
                            "protocolVersion": "1.0",
                        }
                    ],
                    "skills": [],
                }
            )

        async def rpc(request: Any) -> JSONResponse:
            return JSONResponse({"error": "kaputt"}, status_code=500)

        return Starlette(
            routes=[
                Route("/.well-known/agent-card.json", card),
                Route("/rpc", rpc, methods=["POST"]),
            ]
        )

    with RunningApp(factory=build) as laufend:
        client = A2AClient(laufend.base_url)
        with pytest.raises(A2AError) as err:
            client.send("hallo")
        client.close()
    assert "HTTP 500" in str(err.value)


def test_send_with_context_and_continued_task(config: AgentConfig) -> None:
    store = TaskStore(config.memory_dir)
    app = A2AApp(config, store=store, agent_factory=lambda ctx: EchoAgent(), skills=[])
    client = TestClient(app.app())

    offen = store.create("ctx-offen", {"role": "ROLE_USER", "parts": [{"text": "start"}]})
    antwort = client.post(
        "/rpc",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "SendMessage",
            "params": {
                "message": {"role": "ROLE_USER", "parts": [{"text": "weiter"}], "taskId": offen.id}
            },
        },
        headers={"A2A-Version": "1.0"},
    )
    assert "result" in antwort.json()
    assert antwort.json()["result"]["task"]["contextId"] == "ctx-offen"

    unbekannt = client.post(
        "/rpc",
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "SendMessage",
            "params": {
                "message": {"role": "ROLE_USER", "parts": [{"text": "x"}], "taskId": "gibtsnicht"}
            },
        },
        headers={"A2A-Version": "1.0"},
    )
    assert unbekannt.json()["error"]["code"] == -32001


def test_page_size_must_be_a_number(config: AgentConfig) -> None:
    store = TaskStore(config.memory_dir / "ps")
    app = A2AApp(config, store=store, agent_factory=lambda ctx: EchoAgent(), skills=[])
    client = TestClient(app.app())
    antwort = client.post(
        "/rpc",
        json={"jsonrpc": "2.0", "id": 1, "method": "ListTasks", "params": {"pageSize": "viele"}},
        headers={"A2A-Version": "1.0"},
    )
    assert antwort.json()["error"]["code"] == -32602


def test_client_send_uses_a_given_context(config: AgentConfig) -> None:
    def build(port: int) -> Any:
        cfg = replace(config, a2a_port=port)
        return A2AApp(
            cfg,
            store=TaskStore(config.memory_dir / "ctx"),
            agent_factory=lambda ctx: EchoAgent(),
            skills=[],
        ).app()

    with RunningApp(factory=build) as laufend:
        client = A2AClient(laufend.base_url)
        ergebnis = client.send("hallo", context_id="ctx-gesetzt")
        client.close()
    assert ergebnis.context_id == "ctx-gesetzt"


def test_peer_connection_error_is_reported() -> None:
    client = A2AClient("http://127.0.0.1:1", timeout=0.3)
    with pytest.raises(A2AError) as err:
        client.send("hallo")
    client.close()
    assert "erreichbar" in str(err.value)


def test_a2a_tool_error_text_is_json_safe() -> None:
    from skillagent.a2a_client import a2a_tool
    from skillagent.tools import Registry

    reg = Registry()
    reg.register(a2a_tool(()))
    ergebnis = reg.dispatch("a2a_send", json.dumps({"url": "ftp://x", "text": "y"}))
    assert ergebnis.is_error is True
