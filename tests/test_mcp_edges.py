"""Remaining MCP client branches: errors, SSE, tasks, config edge cases."""

from __future__ import annotations

import httpx
import pytest

from skillagent.config import ConfigError
from skillagent.mcp_client import (
    McpClient,
    McpError,
    McpServerConfig,
    servers_from_config,
)


def _client_with(handler: httpx.MockTransport) -> McpClient:
    client = McpClient(McpServerConfig(name="t", url="http://127.0.0.1:9/mcp", timeout=2.0))
    client._http = httpx.Client(transport=handler)  # noqa: SLF001 - test seam
    return client


def test_http_400_is_reported_with_the_body() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, text="-32020 Mcp-Name stimmt nicht")

    client = _client_with(httpx.MockTransport(handler))
    with pytest.raises(McpError) as err:
        client.discover()
    assert "400" in str(err.value)
    assert "Mcp-Name" in str(err.value)
    client.close()


def test_http_500_is_reported_as_status() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="kaputt")

    client = _client_with(httpx.MockTransport(handler))
    with pytest.raises(McpError) as err:
        client.discover()
    assert "HTTP 500" in str(err.value)
    client.close()


def test_sse_answer_is_decoded() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/event-stream"},
            text='data: {"jsonrpc": "2.0", "id": 1, "result": {"supportedVersions": '
            '["2026-07-28"], "serverInfo": {"name": "sse"}, "resultType": "complete"}}\n\n',
        )

    client = _client_with(httpx.MockTransport(handler))
    info = client.discover()
    assert info["serverInfo"]["name"] == "sse"
    client.close()


def test_sse_without_data_line_is_an_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, text=": hi\n")

    client = _client_with(httpx.MockTransport(handler))
    with pytest.raises(McpError) as err:
        client.discover()
    assert "data" in str(err.value)
    client.close()


def test_task_result_type_is_refused() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "result": {"resultType": "task", "taskId": "t-1", "status": "working"},
            },
        )

    client = _client_with(httpx.MockTransport(handler))
    with pytest.raises(McpError) as err:
        client.call_tool("lang", {})
    assert "t-1" in str(err.value)
    client.close()


def test_tool_error_flag_is_reported() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "result": {
                    "isError": True,
                    "content": [{"type": "text", "text": "Platte voll"}],
                    "resultType": "complete",
                },
            },
        )

    client = _client_with(httpx.MockTransport(handler))
    with pytest.raises(McpError) as err:
        client.call_tool("schreib", {})
    assert "Platte voll" in str(err.value)
    client.close()


def test_repr_has_no_secrets_and_context_manager_closes() -> None:
    client = McpClient(McpServerConfig(name="t", url="http://127.0.0.1:9/mcp"))
    assert "t" in repr(client)
    with client:
        assert client._http is None  # noqa: SLF001 - nothing opened yet
    assert client._http is None  # noqa: SLF001


def test_stdio_without_command_is_rejected() -> None:
    client = McpClient(McpServerConfig(name="leer"))
    with pytest.raises(McpError) as err:
        client.discover()
    assert "Startbefehl" in str(err.value)


def test_stdio_child_that_dies_is_reported() -> None:
    client = McpClient(McpServerConfig(name="tot", command="/bin/false", timeout=5.0))
    with pytest.raises(McpError) as err:
        client.discover()
    assert "tot" in str(err.value)
    client.close()


def test_result_without_content_falls_back_to_json() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "result": {"structuredContent": {"a": 1}, "resultType": "complete"},
            },
        )

    client = _client_with(httpx.MockTransport(handler))
    assert "structuredContent" in client.call_tool("x", {})
    client.close()


def test_answer_without_result_is_an_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1})

    client = _client_with(httpx.MockTransport(handler))
    with pytest.raises(McpError) as err:
        client.discover()
    assert "result" in str(err.value)
    client.close()


def test_servers_from_config_errors() -> None:
    with pytest.raises(ConfigError) as err:
        servers_from_config([{"url": "http://x"}])
    assert "Namen" in str(err.value)
    with pytest.raises(ConfigError) as err2:
        servers_from_config([{"name": "a", "command": "x", "url": "http://x"}])
    assert "genau eines" in str(err2.value)
    gebaut = servers_from_config(
        [{"name": "a", "command": "uvx", "args": ["p"], "env": {"A": 1}, "timeout": 2}]
    )
    assert gebaut[0].env == {"A": "1"}
    assert gebaut[0].timeout == 2.0


def test_tool_name_is_llm_safe() -> None:
    from skillagent.mcp_client import _tool_name

    assert _tool_name("Mein Server", "do.it") == "mcp_mein_server_do_it"
    assert _tool_name("a", "b") == "mcp_a_b"
