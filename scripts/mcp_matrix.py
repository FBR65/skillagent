"""Konformitätsmatrix gegen echte MCP-Server (R132).

Jede Zelle entsteht durch einen echten Aufruf. Was nicht lief, ist kein Haken: der Lauf
schreibt `übersprungen` oder `fehler` mit Grund. Ergebnis nach `evidence/ST10.md`.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from skillagent.mcp_client import McpClient, McpError, McpServerConfig


@dataclass(frozen=True)
class Server:
    """Ein Eintrag der Matrix."""

    name: str
    transport: str
    command: str = ""
    args: tuple[str, ...] = ()
    url: str = ""
    auth: str = "none"
    tool: str = ""
    arguments: dict[str, Any] = field(default_factory=dict)


# Vier Pflichtserver: zwei stdio, zwei HTTP (R132).
SERVER: tuple[Server, ...] = (
    Server(
        name="mcp-server-time",
        transport="stdio",
        command="uvx",
        args=("mcp-server-time",),
        tool="get_current_time",
        arguments={"timezone": "Europe/Berlin"},
    ),
    Server(
        name="context7-stdio",
        transport="stdio",
        command="npx",
        args=("-y", "@upstash/context7-mcp"),
        tool="resolve-library-id",
        arguments={"libraryName": "fastapi", "query": "routing"},
    ),
    Server(
        name="context7-http",
        transport="http",
        url="https://mcp.context7.com/mcp",
        tool="resolve-library-id",
        arguments={"libraryName": "fastapi", "query": "routing"},
    ),
    Server(
        name="deepwiki-http",
        transport="http",
        url="https://mcp.deepwiki.com/mcp",
        tool="read_wiki_structure",
        arguments={"repoName": "modelcontextprotocol/servers"},
    ),
)


def pruefe(server: Server) -> dict[str, Any]:
    """Fährt einen Server durch die Achsen und liefert eine Zeile der Matrix."""
    zeile: dict[str, Any] = {
        "server": server.name,
        "transport": server.transport,
        "auth": server.auth,
    }
    config = McpServerConfig(
        name=server.name,
        transport=server.transport,
        command=server.command or None,
        args=list(server.args),
        url=server.url or None,
        auth=server.auth,
    )
    client = McpClient(config)
    try:
        client.discover()
        zeile["version"] = client.negotiated_version
        zeile["capabilities"] = sorted(client.capabilities())
        werkzeuge = [w["name"] for w in client.list_tools()]
        zeile["tools"] = len(werkzeuge)
        if server.tool and server.tool in werkzeuge:
            text = client.call_tool(server.tool, dict(server.arguments))
            zeile["call"] = "ok" if text.strip() else "leer"
            zeile["beispiel"] = " ".join(text.split())[:80]
        else:
            zeile["call"] = f"übersprungen ({server.tool} nicht angeboten)"
    except McpError as exc:
        zeile["call"] = "fehler"
        zeile["grund"] = " ".join(str(exc).split())[:160]
    finally:
        client.close()
    return zeile


def main(argv: list[str] | None = None) -> int:
    """Fährt alle Server und schreibt die Matrix als JSON und Markdown."""
    ausgabe = Path("evidence/ST10-matrix.json")
    if argv and argv[0] == "--out":
        ausgabe = Path(argv[1])
    zeilen = []
    for server in SERVER:
        print(f"… {server.name} ({server.transport})", file=sys.stderr)
        zeilen.append(pruefe(server))
    ausgabe.parent.mkdir(parents=True, exist_ok=True)
    ausgabe.write_text(json.dumps(zeilen, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("| Server | Transport | Version | Fähigkeiten | Werkzeuge | Aufruf |")
    print("|---|---|---|---|---|---|")
    for zeile in zeilen:
        print(
            f"| {zeile['server']} | {zeile['transport']} | {zeile.get('version', '—')} | "
            f"{', '.join(zeile.get('capabilities', [])) or '—'} | {zeile.get('tools', '—')} | "
            f"{zeile.get('call', '—')} |"
        )
    return 0 if all(z.get("call") in {"ok", "leer"} for z in zeilen) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
