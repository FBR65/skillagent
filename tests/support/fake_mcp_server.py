"""A fake MCP 2.0 server for tests: records headers and answers JSON-RPC."""

from __future__ import annotations

import contextlib
import json
import socket
import threading
import time
from collections.abc import Iterator
from typing import Any

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

TOOL = {
    "name": "ping_tool",
    "description": "Antwortet mit pong.",
    "inputSchema": {"type": "object", "properties": {}, "required": []},
}


class FakeMcpServer:
    """Start a recording MCP endpoint on a free local port."""

    def __init__(self, *, version: str = "2026-07-28", fail: bool = False) -> None:
        self.version = version
        self.fail = fail
        self.requests: list[dict[str, Any]] = []
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None
        self.port = _free_port()
        self.url = f"http://127.0.0.1:{self.port}/mcp"

    # ------------------------------------------------------------------ server

    async def _endpoint(self, request: Request) -> Response:
        if self.fail:
            return JSONResponse({"error": "kaputt"}, status_code=500)
        body = await request.json()
        self.requests.append({"headers": dict(request.headers), "body": body})
        method = body.get("method")
        if method in {"server/discover", "initialize"}:
            result: dict[str, Any] = {
                "supportedVersions": [self.version],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "fake", "version": "1.0.0"},
                "resultType": "complete",
            }
        elif method == "tools/list":
            result = {
                "tools": [TOOL],
                "ttlMs": 0,
                "cacheScope": "private",
                "resultType": "complete",
            }
        elif method == "tools/call":
            params = body.get("params") or {}
            if params.get("name") == "input_tool":
                result = {
                    "inputRequests": {"freigabe": {"type": "text"}},
                    "requestState": "abc",
                    "resultType": "input_required",
                }
            elif params.get("name") == "old_tool":
                result = {"content": [{"type": "text", "text": "alt aber ok"}], "isError": False}
            elif params.get("name") != "ping_tool":
                return JSONResponse(
                    {
                        "jsonrpc": "2.0",
                        "id": body.get("id"),
                        "error": {
                            "code": -32602,
                            "message": f"unbekanntes Werkzeug: {params.get('name')}",
                        },
                    }
                )
            else:
                result = {
                    "content": [{"type": "text", "text": f"pong:{params.get('name')}"}],
                    "isError": False,
                    "resultType": "complete",
                }
        else:
            return JSONResponse(
                {
                    "jsonrpc": "2.0",
                    "id": body.get("id"),
                    "error": {"code": -32601, "message": f"unbekannt: {method}"},
                }
            )
        return JSONResponse({"jsonrpc": "2.0", "id": body.get("id"), "result": result})

    def _build(self) -> Starlette:
        return Starlette(routes=[Route("/mcp", self._endpoint, methods=["POST"])])

    # ------------------------------------------------------------------ control

    def __enter__(self) -> FakeMcpServer:
        config = uvicorn.Config(self._build(), host="127.0.0.1", port=self.port, log_level="error")
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self._thread.start()
        _wait_for_port(self.port)
        return self

    def __exit__(self, *exc: object) -> None:
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=5)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_port(port: int, timeout: float = 5.0) -> None:
    ende = time.time() + timeout
    while time.time() < ende:
        with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", port), 0.2):
            return
        time.sleep(0.05)
    raise RuntimeError(f"Server auf Port {port} wurde nicht erreichbar")


def json_lines(text: str) -> list[dict[str, Any]]:
    """Parse newline-delimited JSON, for the stdio tests."""
    return [json.loads(line) for line in text.splitlines() if line.strip()]


@contextlib.contextmanager
def running(server: FakeMcpServer) -> Iterator[FakeMcpServer]:
    """Context manager alias."""
    with server as aktiv:
        yield aktiv
