"""Probe: does the reference SDK speak 2026-07-28 and stamp the required headers?

Starts a recording HTTP endpoint, connects with the MCP client SDK and prints every
header the client sent. Not part of the test suite.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

RECORDED: list[dict[str, Any]] = []

TOOLS = [
    {
        "name": "ping_tool",
        "description": "Antwortet mit pong.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    }
]


async def endpoint(request: Request) -> JSONResponse:
    body = await request.json()
    RECORDED.append({"headers": dict(request.headers), "body": body})
    method = body.get("method")
    if method in {"server/discover", "initialize"}:
        result: dict[str, Any] = {
            "supportedVersions": ["2026-07-28"],
            "protocolVersion": "2026-07-28",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "probe", "version": "1.0.0"},
            "resultType": "complete",
        }
    elif method == "tools/list":
        result = {"tools": TOOLS, "ttlMs": 0, "cacheScope": "private", "resultType": "complete"}
    elif method == "tools/call":
        name = (body.get("params") or {}).get("name")
        result = {
            "content": [{"type": "text", "text": f"pong:{name}"}],
            "isError": False,
            "resultType": "complete",
        }
    else:
        return JSONResponse(
            {"jsonrpc": "2.0", "id": body.get("id"), "error": {"code": -32601, "message": method}}
        )
    return JSONResponse({"jsonrpc": "2.0", "id": body.get("id"), "result": result})


app = Starlette(routes=[Route("/mcp", endpoint, methods=["POST"])])


async def main() -> None:
    config = uvicorn.Config(app, host="127.0.0.1", port=8799, log_level="error")
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    await asyncio.sleep(0.8)
    try:
        from mcp.client.session import ClientSession
        from mcp.client.streamable_http import streamable_http_client

        async with streamable_http_client("http://127.0.0.1:8799/mcp") as streams:
            read, write = streams[0], streams[1]
            async with ClientSession(read, write) as session:
                init = await session.initialize()
                print(
                    "initialize ok:",
                    init.protocolVersion if hasattr(init, "protocolVersion") else init,
                )
                tools = await session.list_tools()
                print("tools:", [t.name for t in tools.tools])
                call = await session.call_tool("ping_tool", {})
                print("call:", call.content[0].text if call.content else call)
    except Exception as exc:  # noqa: BLE001 - probe
        print(f"FEHLER: {type(exc).__name__}: {exc}")
    finally:
        server.should_exit = True
        await task

    for entry in RECORDED:
        print("---", entry["body"].get("method"))
        for key in ("mcp-protocol-version", "mcp-method", "mcp-name", "content-type", "accept"):
            if key in entry["headers"]:
                print(f"    {key}: {entry['headers'][key]}")
        meta = (entry["body"].get("params") or {}).get("_meta")
        print("    _meta:", json.dumps(meta)[:200] if meta else None)


if __name__ == "__main__":
    asyncio.run(main())
