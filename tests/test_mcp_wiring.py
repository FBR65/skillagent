"""R04, R40, R41: MCP through the configuration, the CLI and the loop."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from skillagent import cli
from skillagent.config import AgentConfig, ConfigError, load_config
from skillagent.llm import LLMResponse
from skillagent.mcp_client import McpServerConfig
from skillagent.tools import Registry

from .conftest import ScriptedClient, call
from .support.fake_mcp_server import FakeMcpServer

SUPPORT = Path(__file__).parent / "support"


def test_r04_toml_mcp_servers_are_validated(tmp_path: Path) -> None:
    toml = tmp_path / "c.toml"
    toml.write_text(
        '[[mcp.servers]]\nname = "zeit"\ncommand = "uvx"\nargs = ["mcp-server-time"]\n',
        encoding="utf-8",
    )
    cfg = load_config(toml_path=toml, env={})
    assert cfg.mcp_servers[0]["name"] == "zeit"
    assert cfg.mcp_servers[0]["command"] == "uvx"
    assert cfg.mcp_servers[0]["args"] == ["mcp-server-time"]


@pytest.mark.parametrize(
    "eintrag",
    [
        '[[mcp.servers]]\nname = "ohne"\n',
        '[[mcp.servers]]\nname = "beides"\ncommand = "x"\nurl = "http://127.0.0.1:1/mcp"\n',
        '[[mcp.servers]]\ncommand = "x"\n',
        '[[mcp.servers]]\nname = "ftp"\nurl = "ftp://example.org/x"\n',
    ],
)
def test_r04_bad_mcp_entries_are_refused(tmp_path: Path, eintrag: str) -> None:
    toml = tmp_path / "c.toml"
    toml.write_text(eintrag, encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(toml_path=toml, env={})


def test_r04_mcp_section_without_servers(tmp_path: Path) -> None:
    toml = tmp_path / "c.toml"
    toml.write_text("[mcp]\nandere = 1\n", encoding="utf-8")
    with pytest.raises(ConfigError) as err:
        load_config(toml_path=toml, env={})
    assert "mcp.servers" in str(err.value)


def test_r40_cli_tools_lists_mcp_reason(
    config: AgentConfig, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    with FakeMcpServer(fail=True) as server:
        from dataclasses import replace

        cfg = replace(
            config,
            mcp_servers=(
                {
                    "name": "kaputt",
                    "url": server.url,
                    "command": None,
                    "args": [],
                    "env": {},
                    "timeout": 5.0,
                },
            ),
        )
        monkeypatch.setattr(cli, "load_config", lambda **kwargs: cfg)
        assert cli.main(["tools"]) == 0
    aus = capsys.readouterr()
    assert "list_notes" in aus.out  # der Agent läuft weiter
    assert "MCP:" in aus.err and "kaputt" in aus.err


def test_mcp_tool_is_callable_through_the_loop(config: AgentConfig) -> None:
    with FakeMcpServer() as server:
        from dataclasses import replace

        cfg = replace(
            config,
            mcp_servers=(
                {
                    "name": "fake",
                    "url": server.url,
                    "command": None,
                    "args": [],
                    "env": {},
                    "timeout": 5.0,
                },
            ),
        )
        agent = cli.build_agent(cfg, "mcp-loop")
        assert "mcp_fake_ping_tool" in agent.registry.names()
        agent.client = ScriptedClient(
            [
                LLMResponse(
                    tool_calls=[call("mcp_fake_ping_tool", "{}")], finish_reason="tool_calls"
                ),
                LLMResponse(content="pong erhalten", finish_reason="stop"),
            ]
        )  # type: ignore[assignment]
        antwort = agent.ask("nutze das Werkzeug")
        assert antwort.text == "pong erhalten"
        client = agent.client
        assert isinstance(client, ScriptedClient)
        rolle = [m for m in client.requests[1]["messages"] if m.get("role") == "tool"]
        assert rolle and "pong:ping_tool" in rolle[0]["content"]
        for mcp_client in agent.mcp_clients:
            mcp_client.close()


@pytest.mark.integration
def test_r41_real_server_answers_through_the_loop(config: AgentConfig) -> None:
    """R41: the real `mcp-server-time` is reachable and its answer reaches the model."""
    from dataclasses import replace

    cfg = replace(
        config,
        mcp_servers=(
            {
                "name": "time",
                "url": None,
                "command": "uvx",
                "args": ["mcp-server-time"],
                "env": {},
                "timeout": 120.0,
            },
        ),
    )
    agent = cli.build_agent(cfg, "mcp-real")
    namen = agent.registry.names()
    ziel = next((n for n in namen if "mcp_time_" in n), None)
    assert ziel is not None, namen
    agent.client = ScriptedClient(
        [
            LLMResponse(tool_calls=[call(ziel, "{}")], finish_reason="tool_calls"),
            LLMResponse(content="Zeit erhalten", finish_reason="stop"),
        ]
    )  # type: ignore[assignment]
    agent.ask("Wie spät ist es?")
    client = agent.client
    assert isinstance(client, ScriptedClient)
    tool_nachricht = [m for m in client.requests[1]["messages"] if m.get("role") == "tool"]
    assert ":" in tool_nachricht[0]["content"]
    for mcp_client in agent.mcp_clients:
        mcp_client.close()


def test_mcp_tools_are_registered_in_the_registry_directly() -> None:
    with FakeMcpServer() as server:
        from skillagent.mcp_client import McpClient, mcp_tools

        client = McpClient(McpServerConfig(name="fake", url=server.url))
        client.discover()
        client.list_tools()
        reg = Registry()
        reg.add_all(mcp_tools([client]))
        assert reg.names() == ["mcp_fake_ping_tool"]
        assert sys.executable  # sanity: interpreter available
        client.close()
