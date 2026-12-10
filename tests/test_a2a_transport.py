"""Final client branches: card 404, non-JSONRPC interface, transport error."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from skillagent.a2a_client import A2AClient, A2AError

from .support.a2a_runner import RunningApp


def test_card_not_served_is_reported() -> None:
    def build(port: int) -> Any:
        from starlette.applications import Starlette
        from starlette.responses import PlainTextResponse
        from starlette.routing import Route

        async def fehlt(request: Any) -> PlainTextResponse:
            return PlainTextResponse("nein", status_code=404)

        return Starlette(routes=[Route("/{pfad:path}", fehlt)])

    with RunningApp(factory=build) as laufend:
        client = A2AClient(laufend.base_url)
        with pytest.raises(A2AError) as err:
            client.card()
        client.close()
    assert "HTTP 404" in str(err.value)


def test_card_without_jsonrpc_binding_is_refused() -> None:
    def build(port: int) -> Any:
        from starlette.applications import Starlette
        from starlette.responses import JSONResponse
        from starlette.routing import Route

        async def card(request: Any) -> JSONResponse:
            return JSONResponse(
                {
                    "name": "grpc-einzeln",
                    "version": "1.0.0",
                    "supportedInterfaces": [
                        {
                            "url": f"http://127.0.0.1:{port}/anders",
                            "protocolBinding": "GRPC",
                            "protocolVersion": "1.0",
                        }
                    ],
                    "skills": [],
                }
            )

        async def fehlt(request: Any) -> JSONResponse:
            return JSONResponse({"error": "nein"}, status_code=404)

        return Starlette(
            routes=[
                Route("/.well-known/agent-card.json", card),
                Route("/{pfad:path}", fehlt, methods=["POST"]),
            ]
        )

    with RunningApp(factory=build) as laufend:
        client = A2AClient(laufend.base_url)
        with pytest.raises(A2AError) as err:
            client.send("hallo")
        client.close()
    assert "keine Angabe" in str(err.value) or "JSON-RPC" in str(err.value)


def test_transport_error_during_a_call_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    client = A2AClient("http://127.0.0.1:8787")
    karte = {
        "name": "x",
        "version": "1.0.0",
        "supportedInterfaces": [
            {
                "url": "http://127.0.0.1:8787/rpc",
                "protocolBinding": "JSONRPC",
                "protocolVersion": "1.0",
            }
        ],
        "skills": [],
    }
    monkeypatch.setattr(client, "card", lambda: karte)

    def kaputt(*args: Any, **kwargs: Any) -> Any:
        raise httpx.ConnectError("weg", request=httpx.Request("POST", "http://127.0.0.1:8787/rpc"))

    monkeypatch.setattr(client._http, "post", kaputt)  # noqa: SLF001 - test seam
    with pytest.raises(A2AError) as err:
        client.send("hallo")
    client.close()
    assert "erreichbar" in str(err.value)
