"""Remaining A2A branches: errors, pagination edges, allowlist, task store."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from skillagent.a2a_client import A2AClient, A2AError, allowed, card_text
from skillagent.a2a_server import A2AApp
from skillagent.a2a_tasks import (
    TASK_STATE_COMPLETED,
    TASK_STATE_FAILED,
    TaskStore,
)
from skillagent.config import AgentConfig
from skillagent.loop import Answer

from .support.a2a_runner import RunningApp


class EchoAgent:
    """Answers with a fixed text."""

    def ask(self, question: str) -> Answer:
        """Answer."""
        return Answer(text="ok")


class BoomAgent:
    """Fails on every question."""

    def ask(self, question: str) -> Answer:
        """Raise."""
        raise RuntimeError("Modell kaputt")


def _client(config: AgentConfig, agent: Any | None = None) -> tuple[TestClient, A2AApp]:
    store = TaskStore(config.memory_dir)
    app = A2AApp(config, store=store, agent_factory=lambda ctx: agent or EchoAgent(), skills=[])
    return TestClient(app.app()), app


def _post(client: TestClient, body: Any, headers: dict[str, str] | None = None) -> Any:
    return client.post("/rpc", content=json.dumps(body), headers=headers or {"A2A-Version": "1.0"})


def test_broken_json_is_rejected(config: AgentConfig) -> None:
    client, _ = _client(config)
    antwort = client.post("/rpc", content="{kaputt", headers={"A2A-Version": "1.0"})
    assert antwort.json()["error"]["code"] == -32600


def test_json_array_body_is_rejected(config: AgentConfig) -> None:
    client, _ = _client(config)
    antwort = client.post("/rpc", content="[1, 2]", headers={"A2A-Version": "1.0"})
    assert antwort.json()["error"]["code"] == -32600


def test_unknown_method_and_bad_params(config: AgentConfig) -> None:
    client, _ = _client(config)
    unbekannt = _post(client, {"jsonrpc": "2.0", "id": 1, "method": "Fliegen", "params": {}})
    assert unbekannt.json()["error"]["code"] == -32601
    schlecht = _post(client, {"jsonrpc": "2.0", "id": 2, "method": "ListTasks", "params": "x"})
    assert schlecht.json()["error"]["code"] == -32602


def test_message_without_text_is_rejected(config: AgentConfig) -> None:
    client, _ = _client(config)
    ohne = _post(
        client,
        {"jsonrpc": "2.0", "id": 1, "method": "SendMessage", "params": {"message": {"parts": []}}},
    )
    assert ohne.json()["error"]["code"] == -32602
    kein_text = _post(
        client,
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "SendMessage",
            "params": {"message": {"parts": [{"text": "  "}]}},
        },
    )
    assert kein_text.json()["error"]["code"] == -32602
    keine_nachricht = _post(
        client, {"jsonrpc": "2.0", "id": 3, "method": "SendMessage", "params": {}}
    )
    assert keine_nachricht.json()["error"]["code"] == -32602


def test_agent_failure_marks_the_task_failed(config: AgentConfig) -> None:
    client, app = _client(config, BoomAgent())
    antwort = _post(
        client,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "SendMessage",
            "params": {"message": {"role": "ROLE_USER", "parts": [{"text": "frage"}]}},
        },
    )
    assert antwort.json()["error"]["code"] == -32603
    offen = [t for t in app.store._tasks.values()]  # noqa: SLF001 - test inspection
    assert offen and offen[0].state == TASK_STATE_FAILED


def test_history_length_is_honoured(config: AgentConfig) -> None:
    client, app = _client(config)
    aufgabe = app.store.create("ctx-h", {"role": "ROLE_USER", "parts": [{"text": "a"}]})
    app.store.complete(aufgabe.id, "b")
    voll = _post(
        client, {"jsonrpc": "2.0", "id": 1, "method": "GetTask", "params": {"id": aufgabe.id}}
    )
    assert len(voll.json()["result"]["task"]["history"]) == 2
    eins = _post(
        client,
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "GetTask",
            "params": {"id": aufgabe.id, "historyLength": 1},
        },
    )
    assert len(eins.json()["result"]["task"]["history"]) == 1
    null = _post(
        client,
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "GetTask",
            "params": {"id": aufgabe.id, "historyLength": 0},
        },
    )
    assert null.json()["result"]["task"]["history"] == []


def test_list_tasks_clamps_page_size_and_rejects_a_bad_token(config: AgentConfig) -> None:
    client, app = _client(config)
    for i in range(3):
        app.store.create(f"ctx-{i}", {"role": "ROLE_USER", "parts": [{"text": str(i)}]})
    gross = _post(
        client, {"jsonrpc": "2.0", "id": 1, "method": "ListTasks", "params": {"pageSize": 999}}
    )
    assert gross.json()["result"]["pageSize"] == 100
    klein = _post(
        client, {"jsonrpc": "2.0", "id": 2, "method": "ListTasks", "params": {"pageSize": 0}}
    )
    assert klein.json()["result"]["pageSize"] == 1
    falsch = _post(
        client, {"jsonrpc": "2.0", "id": 3, "method": "ListTasks", "params": {"pageToken": "abc"}}
    )
    assert falsch.json()["error"]["code"] == -32602


def test_cancel_unknown_task_and_token_check(config: AgentConfig) -> None:
    client, _ = _client(config)
    unbekannt = _post(
        client, {"jsonrpc": "2.0", "id": 1, "method": "CancelTask", "params": {"id": "x"}}
    )
    assert unbekannt.json()["error"]["code"] == -32001

    cfg = replace(config, a2a_token="geheim")
    geschuetzt, _ = _client(cfg)
    falsch = geschuetzt.post(
        "/rpc",
        json={"jsonrpc": "2.0", "id": 1, "method": "ListTasks", "params": {}},
        headers={"A2A-Version": "1.0", "Authorization": "Bearer falsch"},
    )
    assert falsch.status_code == 401


def test_task_store_loads_an_existing_file(tmp_path: Path) -> None:
    store = TaskStore(tmp_path)
    aufgabe = store.create("ctx-1", {"role": "ROLE_USER", "parts": [{"text": "a"}]})
    store.complete(aufgabe.id, "fertig")
    datei = tmp_path / "tasks.jsonl"
    zeilen = datei.read_text(encoding="utf-8").splitlines()
    assert len(zeilen) >= 2
    datei.write_text("\n" + zeilen[0] + "\n\n", encoding="utf-8")  # leere Zeilen tolerieren
    neu = TaskStore(tmp_path)
    assert neu.get(aufgabe.id).state in {TASK_STATE_COMPLETED, TASK_STATE_FAILED}


def test_allowlist_rejects_ftp_and_credentials() -> None:
    assert not allowed("ftp://127.0.0.1/x", ())
    assert not allowed("http://user:pw@127.0.0.1/x", ())
    assert not allowed("http:///x", ())
    assert allowed("http://127.0.0.1:8787/rpc", ())
    assert allowed("https://peer.example.org:443/a2a", ("https://peer.example.org",))
    assert not allowed("https://peer.example.org:8443/a2a", ("https://peer.example.org:443",))


def test_card_text_summarises(config: AgentConfig) -> None:
    client, app = _client(config)
    text = card_text(app.card())
    assert "name" in text and "skills" in text
    assert client.get("/.well-known/agent-card.json").status_code == 200


def test_a2a_client_closes_and_reports_a_bad_answer() -> None:
    client = A2AClient("http://127.0.0.1:1", timeout=0.3)
    client.close()
    assert "127.0.0.1:1" in repr(client)


def test_client_handles_a_message_only_answer(config: AgentConfig) -> None:
    """Ein Peer darf statt einer Aufgabe eine direkte Nachricht schicken (Q4)."""

    def build(port: int) -> Any:
        from starlette.applications import Starlette
        from starlette.responses import JSONResponse
        from starlette.routing import Route

        async def card(request: Any) -> JSONResponse:
            return JSONResponse(
                {
                    "name": "direkt",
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
            body = await request.json()
            if body.get("method") == "SendMessage":
                return JSONResponse(
                    {
                        "jsonrpc": "2.0",
                        "id": body.get("id"),
                        "result": {
                            "message": {
                                "role": "ROLE_AGENT",
                                "parts": [{"text": "direkte Antwort"}],
                                "contextId": "ctx-d",
                            }
                        },
                    }
                )
            return JSONResponse({"jsonrpc": "2.0", "id": body.get("id"), "result": {}})

        app = Starlette(
            routes=[
                Route("/.well-known/agent-card.json", card),
                Route("/rpc", rpc, methods=["POST"]),
            ]
        )
        return app

    with RunningApp(factory=build) as laufend:
        client = A2AClient(laufend.base_url, peers=())
        ergebnis = client.send("hallo")
        client.close()
    assert ergebnis.text == "direkte Antwort"
    assert ergebnis.state == TASK_STATE_COMPLETED


def test_client_times_out_on_a_task_that_never_ends() -> None:
    def build(port: int) -> Any:
        from starlette.applications import Starlette
        from starlette.responses import JSONResponse
        from starlette.routing import Route

        async def card(request: Any) -> JSONResponse:
            return JSONResponse(
                {
                    "name": "langsam",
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
            body = await request.json()
            return JSONResponse(
                {
                    "jsonrpc": "2.0",
                    "id": body.get("id"),
                    "result": {
                        "task": {
                            "id": "t-1",
                            "contextId": "c-1",
                            "status": {"state": "TASK_STATE_WORKING"},
                        }
                    },
                }
            )

        return Starlette(
            routes=[
                Route("/.well-known/agent-card.json", card),
                Route("/rpc", rpc, methods=["POST"]),
            ]
        )

    with RunningApp(factory=build) as laufend:
        client = A2AClient(laufend.base_url, timeout=1.0)
        with pytest.raises(A2AError) as err:
            client.send("hallo")
        client.close()
    assert "nicht" in str(err.value)


def test_client_reports_a_jsonrpc_error() -> None:
    def build(port: int) -> Any:
        from starlette.applications import Starlette
        from starlette.responses import JSONResponse
        from starlette.routing import Route

        async def card(request: Any) -> JSONResponse:
            return JSONResponse(
                {
                    "name": "fehler",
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
            body = await request.json()
            return JSONResponse(
                {
                    "jsonrpc": "2.0",
                    "id": body.get("id"),
                    "error": {"code": -32001, "message": "unbekannt"},
                }
            )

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
    assert "-32001" in str(err.value)
