"""MCP 2.0 client (stateless JSON-RPC, revision 2026-07-28).

The reference SDK's client does not stamp the per-request headers this revision requires,
so the wire format is implemented here (SPEC §4, E7).
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from types import TracebackType
from typing import Any

import httpx

from skillagent.config import ConfigError
from skillagent.tools import Tool

PROTOCOL_VERSION = "2026-07-28"
CLIENT_CAPABILITIES: dict[str, Any] = {
    "io.modelcontextprotocol/tasks": {},
}
META_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"


class McpError(Exception):
    """The MCP server refused or answered wrongly."""


@dataclass
class McpServerConfig:
    """One configured MCP server."""

    name: str
    url: str | None = None
    command: str | None = None
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    timeout: float = 30.0


class McpClient:
    """One connection to one MCP server."""

    def __init__(self, config: McpServerConfig) -> None:
        """Keep the server configuration; nothing is sent yet."""
        self.config = config
        self._id = 0
        self._http: httpx.Client | None = None
        self._proc: subprocess.Popen[str] | None = None
        self._stdio_tools: list[dict[str, Any]] = []
        self._tools: list[dict[str, Any]] = []

    # ------------------------------------------------------------------ transport

    def _next_id(self) -> int:
        """One JSON-RPC id per request."""
        self._id += 1
        return self._id

    def _envelope(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Build a request with the mandatory `_meta` block (R35, R37)."""
        payload = dict(params or {})
        payload["_meta"] = {
            META_VERSION: PROTOCOL_VERSION,
            META_CAPABILITIES: dict(CLIENT_CAPABILITIES),
        }
        return {"jsonrpc": "2.0", "id": self._next_id(), "method": method, "params": payload}

    def _send(self, envelope: dict[str, Any], *, name: str | None = None) -> dict[str, Any]:
        """Send one request and return `result` (R38, R39)."""
        method = str(envelope["method"])
        try:
            if self.config.url is not None:
                result = self._send_http(envelope, method=method, name=name)
            else:
                result = self._send_stdio(envelope)
        except (httpx.HTTPError, OSError) as exc:
            raise McpError(f"MCP-Server {self.config.name!r} ist nicht erreichbar: {exc}") from exc
        return result

    def _send_http(
        self, envelope: dict[str, Any], *, method: str, name: str | None
    ) -> dict[str, Any]:
        """POST the request with the per-request headers of revision 2026-07-28."""
        if self._http is None:
            self._http = httpx.Client(timeout=self.config.timeout)
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": PROTOCOL_VERSION,
            "Mcp-Method": method,
        }
        if name is not None:
            headers["Mcp-Name"] = name
        response = self._http.post(
            str(self.config.url), json=envelope, headers=headers, timeout=self.config.timeout
        )
        if response.status_code == 400:
            raise McpError(
                f"MCP-Server {self.config.name!r} hat die Anfrage abgelehnt (HTTP 400): "
                f"{_excerpt(response.text)}"
            )
        if response.status_code >= 400:
            raise McpError(
                f"MCP-Server {self.config.name!r}: HTTP {response.status_code} "
                f"{_excerpt(response.text)}"
            )
        payload = _decode(response)
        return _result(payload, self.config.name)

    def _send_stdio(self, envelope: dict[str, Any]) -> dict[str, Any]:
        """Write one line to the child process and read one line back."""
        if self._proc is None:
            if self.config.command is None:
                raise McpError(f"MCP-Server {self.config.name!r} hat keinen Startbefehl")
            self._proc = subprocess.Popen(  # noqa: S603 - fixed argument list, no shell
                [self.config.command, *self.config.args],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                env={**self.config.env} or None,
            )
        assert self._proc.stdin is not None  # noqa: S101 - checked by Popen pipes
        assert self._proc.stdout is not None  # noqa: S101
        self._proc.stdin.write(json.dumps(envelope) + "\n")
        self._proc.stdin.flush()
        zeile = self._proc.stdout.readline()
        if not zeile:
            raise McpError(
                f"MCP-Server {self.config.name!r} hat die Verbindung geschlossen "
                f"(Befehl: {self.config.command})"
            )
        return _result(json.loads(zeile), self.config.name)

    # ------------------------------------------------------------------ protocol

    def discover(self) -> dict[str, Any]:
        """Send `server/discover` and check the protocol revision (R35)."""
        result = self._send(self._envelope("server/discover"))
        versionen = [str(v) for v in result.get("supportedVersions", [])]
        if PROTOCOL_VERSION not in versionen:
            gefunden = ", ".join(versionen) or "keine Angabe"
            raise McpError(
                f"MCP-Server {self.config.name!r} spricht die Revision {PROTOCOL_VERSION} "
                f"nicht (gemeldet: {gefunden}). Der Client spricht nur diese Revision."
            )
        return result

    def list_tools(self) -> list[dict[str, Any]]:
        """Send `tools/list` (R36)."""
        result = self._send(self._envelope("tools/list"))
        self._tools = [dict(entry) for entry in result.get("tools", [])]
        return self._tools

    def remote_tools(self) -> list[dict[str, Any]]:
        """Return the tools found by the last `list_tools`."""
        return list(self._tools)

    def call_tool(self, name: str, arguments: dict[str, Any]) -> str:
        """Send `tools/call` and return the text of the answer (R37–R39)."""
        envelope = self._envelope("tools/call", {"name": name, "arguments": arguments})
        result = self._send(envelope, name=name)
        art = result.get("resultType", "complete")
        if art == "input_required":
            gefordert = ", ".join((result.get("inputRequests") or {}).keys()) or "Eingabe"
            raise McpError(
                f"MCP-Server {self.config.name!r} braucht eine Eingabe ({gefordert}) für "
                f"{name!r} (resultType: input_required); der Aufruf ist nicht abgeschlossen."
            )
        if art == "task":
            raise McpError(
                f"MCP-Server {self.config.name!r} hat für {name!r} eine Aufgabe angelegt "
                f"({result.get('taskId')}); Aufgaben werden nicht unterstützt."
            )
        if result.get("isError"):
            raise McpError(f"MCP-Werkzeug {name!r} meldet einen Fehler: {_text(result)}")
        return _text(result)

    def close(self) -> None:
        """Close the transport (stops a stdio child process)."""
        if self._http is not None:
            self._http.close()
            self._http = None
        if self._proc is not None:
            with_end = self._proc
            with_end.terminate()
            try:
                with_end.wait(timeout=5)
            except subprocess.TimeoutExpired:  # pragma: no cover - defensive
                with_end.kill()
            self._proc = None

    def __enter__(self) -> McpClient:
        """Context manager entry."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        """Close on leaving the context."""
        self.close()

    def __repr__(self) -> str:
        """Name and target, never credentials."""
        ziel = self.config.url or self.config.command
        return f"McpClient(name={self.config.name!r}, target={ziel!r})"


def _excerpt(text: str, limit: int = 200) -> str:
    """Shorten a body for an error message."""
    return " ".join(text.split())[:limit]


def _decode(response: httpx.Response) -> dict[str, Any]:
    """Read a JSON answer, or the last `data:` line of an SSE answer."""
    art = response.headers.get("content-type", "")
    if "text/event-stream" in art:
        daten = [
            line[len("data:") :].strip()
            for line in response.text.splitlines()
            if line.startswith("data:")
        ]
        if not daten:
            raise McpError("SSE-Antwort ohne data-Zeile")
        return dict(json.loads(daten[-1]))
    return dict(response.json())


def _result(payload: dict[str, Any], name: str) -> dict[str, Any]:
    """Unwrap the JSON-RPC envelope."""
    if "error" in payload:
        fehler = payload["error"]
        code = fehler.get("code") if isinstance(fehler, dict) else "?"
        text = fehler.get("message") if isinstance(fehler, dict) else str(fehler)
        raise McpError(f"MCP-Server {name!r} antwortet mit Fehler {code}: {text}")
    if "result" not in payload:
        raise McpError(f"MCP-Server {name!r} antwortet ohne result: {_excerpt(str(payload))}")
    return dict(payload["result"])


def _text(result: dict[str, Any]) -> str:
    """Join the text parts of a tool result."""
    teile: list[str] = []
    for block in result.get("content") or []:
        if isinstance(block, dict) and block.get("type") == "text":
            teile.append(str(block.get("text", "")))
    return "\n".join(teile) if teile else json.dumps(result, ensure_ascii=False)


def _tool_name(server: str, remote: str) -> str:
    """`mcp_<server>_<tool>` with LLM-safe characters (R36)."""
    sauber = "".join(c if c.isalnum() else "_" for c in f"mcp_{server}_{remote}".lower())
    return sauber


def mcp_tools(clients: list[McpClient]) -> list[Tool]:
    """Wrap every remote tool as `mcp_<server>_<tool>` (R36, R40)."""
    tools: list[Tool] = []
    for client in clients:
        for remote in client.remote_tools():
            remote_name = str(remote.get("name"))
            local_name = _tool_name(client.config.name, remote_name)
            tools.append(
                Tool(
                    name=local_name,
                    description=str(remote.get("description") or ""),
                    parameters=dict(remote.get("inputSchema") or {"type": "object"}),
                    fn=_make_caller(client, remote_name),
                )
            )
    return tools


def _make_caller(client: McpClient, remote_name: str) -> Any:
    """Build the callable behind one remote tool."""

    def call(**kwargs: Any) -> str:
        """Call the remote tool (description comes from the server)."""
        return client.call_tool(remote_name, kwargs)

    call.__name__ = _tool_name(client.config.name, remote_name)
    return call


def start_servers(
    configs: list[McpServerConfig],
) -> tuple[list[McpClient], list[str]]:
    """Connect every configured server; failures become warnings (R40)."""
    clients: list[McpClient] = []
    warnings: list[str] = []
    for config in configs:
        client = McpClient(config)
        try:
            client.discover()
            client.list_tools()
        except McpError as exc:
            warnings.append(f"MCP-Server {config.name!r} nicht verbunden: {exc}")
            client.close()
            continue
        clients.append(client)
    return clients, warnings


def servers_from_config(configs: list[dict[str, Any]]) -> list[McpServerConfig]:
    """Validate the TOML entries and build the server configs (R04)."""
    gebaut: list[McpServerConfig] = []
    for eintrag in configs:
        name = str(eintrag.get("name") or "").strip()
        if not name:
            raise ConfigError("Ein MCP-Server braucht einen Namen")
        url = eintrag.get("url")
        command = eintrag.get("command")
        if not url and not command:
            raise ConfigError(
                f"MCP-Server {name!r} hat weder 'command' noch 'url'. "
                f"Setze eines von beiden (stdio oder HTTP)."
            )
        if url and command:
            raise ConfigError(
                f"MCP-Server {name!r} hat 'command' und 'url'. Erlaubt ist genau eines."
            )
        gebaut.append(
            McpServerConfig(
                name=name,
                url=str(url) if url else None,
                command=str(command) if command else None,
                args=[str(a) for a in eintrag.get("args", [])],
                env={str(k): str(v) for k, v in (eintrag.get("env") or {}).items()},
                timeout=float(eintrag.get("timeout", 30.0)),
            )
        )
    return gebaut
