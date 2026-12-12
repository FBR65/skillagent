"""R04, R35–R41: MCP 2.0 client."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from skillagent.config import ConfigError
from skillagent.mcp_client import (
    PROTOCOL_VERSION,
    McpClient,
    McpError,
    McpServerConfig,
    mcp_tools,
    start_servers,
)
from skillagent.tools import Registry

from .support.fake_mcp_server import FakeMcpServer

SUPPORT = Path(__file__).parent / "support"


def test_r04_config_rejects_a_server_without_command_and_url() -> None:
    from skillagent.mcp_client import servers_from_config

    with pytest.raises(ConfigError) as err:
        servers_from_config([{"name": "kaputt"}])
    assert "kaputt" in str(err.value)


def _validate(configs: list[dict[str, object]]) -> None:
    from skillagent.mcp_client import servers_from_config

    servers_from_config(configs)


def test_r35_discover_sends_the_required_headers() -> None:
    with FakeMcpServer() as server:
        client = McpClient(McpServerConfig(name="fake", url=server.url))
        info = client.discover()
        client.close()
    assert info["serverInfo"]["name"] == "fake"
    assert info["supportedVersions"] == [PROTOCOL_VERSION]
    kopf = server.requests[0]["headers"]
    assert kopf["mcp-protocol-version"] == PROTOCOL_VERSION
    assert kopf["mcp-method"] == "server/discover"
    assert "text/event-stream" in kopf["accept"]
    meta = server.requests[0]["body"]["params"]["_meta"]
    assert meta["io.modelcontextprotocol/protocolVersion"] == PROTOCOL_VERSION
    assert "io.modelcontextprotocol/clientCapabilities" in meta


def test_r35_server_without_the_revision_is_refused() -> None:
    """Seit R130 gilt: eine bekannte ältere Revision wird angenommen und gemerkt."""
    with FakeMcpServer(version="2025-11-25") as server:
        client = McpClient(McpServerConfig(name="alt", url=server.url))
        client.discover()
        assert client.negotiated_version == "2025-11-25"
        client.close()


def test_r35_unknown_revision_is_refused() -> None:
    """Eine Revision, die der Client nicht kennt, endet mit den gemeldeten Werten (R130)."""
    with FakeMcpServer(version="1999-01-01") as server:
        client = McpClient(McpServerConfig(name="alt", url=server.url))
        with pytest.raises(McpError) as err:
            client.discover()
        client.close()
    text = str(err.value)
    assert "1999-01-01" in text
    assert PROTOCOL_VERSION in text


def test_r36_list_tools_registers_prefixed_names() -> None:
    with FakeMcpServer() as server:
        client = McpClient(McpServerConfig(name="fake-srv", url=server.url))
        client.discover()
        remote = client.list_tools()
        tools = mcp_tools([client])
        client.close()
    assert [t["name"] for t in remote] == ["ping_tool"]
    assert [t.name for t in tools] == ["mcp_fake_srv_ping_tool"]
    assert tools[0].parameters == remote[0]["inputSchema"]
    reg = Registry()
    reg.add_all(tools)
    assert reg.names() == ["mcp_fake_srv_ping_tool"]


def test_r37_call_tool_sends_method_and_name_headers() -> None:
    with FakeMcpServer() as server:
        client = McpClient(McpServerConfig(name="fake", url=server.url))
        client.discover()
        client.list_tools()
        antwort = client.call_tool("ping_tool", {})
        client.close()
    assert antwort == "pong:ping_tool"
    aufruf = server.requests[-1]
    assert aufruf["headers"]["mcp-method"] == "tools/call"
    assert aufruf["headers"]["mcp-name"] == "ping_tool"
    assert aufruf["body"]["params"]["_meta"]["io.modelcontextprotocol/protocolVersion"] == (
        PROTOCOL_VERSION
    )
    assert aufruf["body"]["params"]["name"] == "ping_tool"


def test_r38_input_required_is_an_error_not_a_success() -> None:
    with FakeMcpServer() as server:
        client = McpClient(McpServerConfig(name="fake", url=server.url))
        client.discover()
        with pytest.raises(McpError) as err:
            client.call_tool("input_tool", {})
        client.close()
    assert "input_required" in str(err.value)


def test_r39_missing_result_type_is_complete() -> None:
    with FakeMcpServer() as server:
        client = McpClient(McpServerConfig(name="fake", url=server.url))
        client.discover()
        assert client.call_tool("old_tool", {}) == "alt aber ok"
        client.close()


def test_r40_failing_server_becomes_a_warning() -> None:
    with FakeMcpServer(fail=True) as server:
        clients, warnings = start_servers([McpServerConfig(name="kaputt", url=server.url)])
    assert clients == []
    assert warnings and "kaputt" in warnings[0]


def test_r40_unknown_tool_name_on_the_server_is_reported() -> None:
    with FakeMcpServer() as server:
        client = McpClient(McpServerConfig(name="fake", url=server.url))
        client.discover()
        with pytest.raises(McpError) as err:
            client.call_tool("gibtsnicht", {})
        client.close()
    assert "gibtsnicht" in str(err.value) or "-32601" in str(err.value)


def test_stdio_transport_works() -> None:
    client = McpClient(
        McpServerConfig(
            name="stdio",
            command=sys.executable,
            args=[str(SUPPORT / "fake_stdio_mcp.py")],
        )
    )
    info = client.discover()
    assert info["serverInfo"]["name"] == "fake-stdio"
    tools = client.list_tools()
    assert [t["name"] for t in tools] == ["echo_tool"]
    assert client.call_tool("echo_tool", {"text": "hallo"}) == "echo:hallo"
    client.close()


def test_timeout_is_reported() -> None:
    client = McpClient(McpServerConfig(name="tot", url="http://127.0.0.1:1/mcp", timeout=0.3))
    with pytest.raises(McpError) as err:
        client.discover()
    client.close()
    assert "tot" in str(err.value) or "erreichbar" in str(err.value)


@pytest.mark.integration
def test_r41_real_mcp_server_over_stdio() -> None:
    """R41: mcp-server-time via uvx answers a tool call through the loop."""
    client = McpClient(
        McpServerConfig(
            name="time",
            command="uvx",
            args=["mcp-server-time"],
            timeout=120.0,
        )
    )
    client.discover()
    tools = client.list_tools()
    namen = [t["name"] for t in tools]
    assert any("time" in name for name in namen), namen
    ziel = next(name for name in namen if "time" in name)
    antwort = client.call_tool(ziel, {"timezone": "Europe/Berlin"})
    client.close()
    assert ":" in antwort
