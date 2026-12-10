"""R42–R44, R59: the MCP server offers skills and wiki memory."""

from __future__ import annotations

import json
from pathlib import Path

import httpx

from skillagent.config import AgentConfig
from skillagent.mcp_client import McpClient, McpServerConfig
from skillagent.mcp_server import build_app, build_server
from skillagent.skills import SkillLibrary
from skillagent.wiki import Wiki

from .support.a2a_runner import RunningApp
from .test_skills import SCHEMA_SKILL, _write


def _prepare(config: AgentConfig) -> None:
    _write(config.skills_dir / "api" / "SKILL.md", SCHEMA_SKILL)
    wiki = Wiki(config.memory_dir / "wiki")
    wiki.write("start", "Der Kurs startet im Januar", links=[])


def _client(base: str) -> McpClient:
    return McpClient(McpServerConfig(name="skillagent", url=f"{base}/mcp", timeout=10.0))


def test_r42_discover_and_tool_list(config: AgentConfig) -> None:
    _prepare(config)
    with RunningApp(build_app(config)) as laufend:
        client = _client(laufend.base_url)
        info = client.discover()
        tools = [t["name"] for t in client.list_tools()]
        client.close()
    server_info = info["_meta"]["io.modelcontextprotocol/serverInfo"]
    assert server_info["name"] == "skillagent"
    assert "2026-07-28" in info["supportedVersions"]
    assert info["resultType"] == "complete"
    assert {"skill_list", "skill_load", "memory_search", "memory_read"} <= set(tools)


def test_r42_tools_answer_through_the_client(config: AgentConfig) -> None:
    _prepare(config)
    with RunningApp(build_app(config)) as laufend:
        client = _client(laufend.base_url)
        client.discover()
        client.list_tools()
        katalog = client.call_tool("skill_list", {})
        skill = client.call_tool("skill_load", {"name": "api-design-rest"})
        treffer = client.call_tool("memory_search", {"query": "kurs"})
        seite = client.call_tool("memory_read", {"page": "start"})
        client.close()
    assert "api-design-rest" in katalog
    assert "REST-API entwerfen" in skill
    assert "start:" in treffer
    assert "Januar" in seite


def test_r42_unknown_skill_is_an_error(config: AgentConfig) -> None:
    _prepare(config)
    with RunningApp(build_app(config)) as laufend:
        client = _client(laufend.base_url)
        client.discover()
        antwort = client.call_tool("skill_load", {"name": "gibtsnicht"})
        client.close()
    assert "Unbekannter Skill" in antwort
    assert "gibtsnicht" in antwort


def test_r43_list_answers_carry_cache_hints(config: AgentConfig) -> None:
    _prepare(config)
    with RunningApp(build_app(config)) as laufend:
        antwort = httpx.post(
            f"{laufend.base_url}/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/list",
                "params": {
                    "_meta": {
                        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
                        "io.modelcontextprotocol/clientCapabilities": {},
                    }
                },
            },
            headers={
                "MCP-Protocol-Version": "2026-07-28",
                "Mcp-Method": "tools/list",
                "Accept": "application/json, text/event-stream",
            },
            timeout=10.0,
        )
    result = antwort.json()["result"]
    assert "ttlMs" in result
    assert result["cacheScope"] == "private"
    assert result["resultType"] == "complete"


def test_r44_mismatched_mcp_name_is_rejected(config: AgentConfig) -> None:
    _prepare(config)
    with RunningApp(build_app(config)) as laufend:
        antwort = httpx.post(
            f"{laufend.base_url}/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "skill_list",
                    "arguments": {},
                    "_meta": {
                        "io.modelcontextprotocol/protocolVersion": "2026-07-28",
                        "io.modelcontextprotocol/clientCapabilities": {},
                    },
                },
            },
            headers={
                "MCP-Protocol-Version": "2026-07-28",
                "Mcp-Method": "tools/call",
                "Mcp-Name": "falsch",
                "Accept": "application/json, text/event-stream",
            },
            timeout=10.0,
        )
    assert antwort.status_code == 400
    assert antwort.json()["error"]["code"] == -32020


def test_r59_memory_write_stays_pending_over_mcp(config: AgentConfig) -> None:
    _prepare(config)
    with RunningApp(build_app(config)) as laufend:
        client = _client(laufend.base_url)
        client.discover()
        antwort = client.call_tool("memory_write", {"page": "neu", "text": "Inhalt"})
        seiten = Wiki(config.memory_dir / "wiki").pages()
        client.close()
    assert "wartet_freigabe" in antwort
    assert "neu" not in seiten


def test_server_exposes_the_read_tools_only_once(config: AgentConfig) -> None:
    server = build_server(config)
    import asyncio

    namen = [t.name for t in asyncio.run(server.list_tools())]
    assert namen.count("skill_list") == 1
    assert set(namen) == {
        "skill_list",
        "skill_load",
        "memory_search",
        "memory_read",
        "memory_write",
    }


def test_library_is_loaded_lazily(config: AgentConfig) -> None:
    _write(config.skills_dir / "api" / "SKILL.md", SCHEMA_SKILL)
    library = SkillLibrary(config.skills_dir)  # nicht geladen
    server = build_server(config, library=library)
    assert server.name == "skillagent"
    assert library.names() == []  # der Aufrufer bleibt zuständig
    assert Path(config.skills_dir).exists()
    assert json.dumps({"ok": True})
