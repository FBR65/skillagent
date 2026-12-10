"""A minimal MCP server over stdio, for the client tests."""

from __future__ import annotations

import json
import sys


def main() -> None:
    """Answer newline-delimited JSON-RPC on stdin."""
    for line in sys.stdin:
        if not line.strip():
            continue
        request = json.loads(line)
        method = request.get("method")
        if method in {"server/discover", "initialize"}:
            result = {
                "supportedVersions": ["2026-07-28"],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "fake-stdio", "version": "1.0.0"},
                "resultType": "complete",
            }
        elif method == "tools/list":
            result = {
                "tools": [
                    {
                        "name": "echo_tool",
                        "description": "Gibt den Text zurück.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {"text": {"type": "string"}},
                            "required": ["text"],
                        },
                    }
                ],
                "ttlMs": 0,
                "cacheScope": "private",
                "resultType": "complete",
            }
        elif method == "tools/call":
            params = request.get("params") or {}
            argumente = params.get("arguments") or {}
            result = {
                "content": [{"type": "text", "text": f"echo:{argumente.get('text')}"}],
                "isError": False,
                "resultType": "complete",
            }
        else:
            response = {
                "jsonrpc": "2.0",
                "id": request.get("id"),
                "error": {"code": -32601, "message": f"unbekannt: {method}"},
            }
            print(json.dumps(response), flush=True)
            continue
        print(json.dumps({"jsonrpc": "2.0", "id": request.get("id"), "result": result}), flush=True)


if __name__ == "__main__":
    main()
