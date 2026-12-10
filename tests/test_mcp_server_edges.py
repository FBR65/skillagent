"""MCP server: remaining branches, CLI `serve --mcp`."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from skillagent import cli
from skillagent.config import AgentConfig
from skillagent.mcp_server import build_server, run, workspace_root
from skillagent.skills import SkillLibrary
from skillagent.wiki import Wiki


def _call(config: AgentConfig, name: str, args: dict[str, Any]) -> str:
    server = build_server(config)
    tools = {t.name: t for t in asyncio.run(server.list_tools())}
    fn = server._tool_manager._tools[name].fn  # noqa: SLF001 - direct call, no HTTP
    del tools
    return str(fn(**args))


def test_memory_search_without_hit(config: AgentConfig) -> None:
    Wiki(config.memory_dir / "wiki").write("start", "Inhalt", links=[])
    antwort = _call(config, "memory_search", {"query": "nichtsda"})
    assert "Kein Treffer" in antwort
    assert "start" in antwort


def test_memory_read_unknown_page_is_reported(config: AgentConfig) -> None:
    Wiki(config.memory_dir / "wiki").write("start", "Inhalt", links=[])
    antwort = _call(config, "memory_read", {"page": "fehlt"})
    assert "Keine Seite namens fehlt" in antwort
    assert "memory_search" in antwort


def test_skill_list_on_empty_corpus(config: AgentConfig) -> None:
    antwort = _call(config, "skill_list", {})
    assert antwort == "Keine Skills im Korpus."


def test_run_delegates_to_uvicorn(monkeypatch: pytest.MonkeyPatch, config: AgentConfig) -> None:
    import uvicorn

    gesehen: dict[str, Any] = {}

    def fake_run(app: Any, **kw: Any) -> None:
        gesehen["app"] = app
        gesehen.update(kw)

    monkeypatch.setattr(uvicorn, "run", fake_run)
    run(config, port=9999)
    assert gesehen["port"] == 9999
    assert gesehen["host"] == "127.0.0.1"
    assert gesehen["app"] is not None


def test_workspace_root_is_the_served_wiki(config: AgentConfig) -> None:
    assert workspace_root(config) == Path(config.memory_dir) / "wiki"


def test_cli_serve_with_mcp_flag(
    config: AgentConfig, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    gesehen: dict[str, Any] = {}

    def fake_run(app: Any, host: str, port: int) -> None:
        gesehen.update({"app": app, "host": host, "port": port})

    monkeypatch.setattr(cli, "load_config", lambda **kwargs: config)
    monkeypatch.setattr(cli, "_uvicorn_run", fake_run)
    assert cli.main(["serve", "--mcp", "--mcp-port", "8899"]) == 0
    aus = capsys.readouterr().out
    assert "MCP-Server" in aus and "8899" in aus
    assert gesehen["port"] == 8899


def test_server_uses_a_given_library(config: AgentConfig) -> None:
    from .test_skills import SCHEMA_SKILL, _write

    _write(config.skills_dir / "api" / "SKILL.md", SCHEMA_SKILL)
    library = SkillLibrary(config.skills_dir)
    library.load()
    server = build_server(config, library=library)
    assert server.name == "skillagent"
    assert library.names() == ["api-design-rest"]
