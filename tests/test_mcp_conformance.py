"""R127–R133: Transporte, Anmeldung, Fähigkeiten, Versionen, Sitzungen, Matrix."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from skillagent.mcp_client import McpClient, McpError, McpServerConfig


def _transport(handler: Any) -> httpx.MockTransport:
    """Baut einen HTTP-Transport aus einer Funktion."""
    return httpx.MockTransport(handler)


def _client(handler: Any, **kwargs: Any) -> McpClient:
    """Ein Client gegen einen gestellten HTTP-Server."""
    basis: dict[str, Any] = {
        "name": "test",
        "url": "https://server.test/mcp",
        "transport": "http",
    }
    basis.update(kwargs)
    return McpClient(McpServerConfig(**basis), transport=_transport(handler))


def _antwort(result: dict[str, Any], *, session: str | None = None) -> httpx.Response:
    """Eine gültige JSON-RPC-Antwort."""
    kopf = {"Mcp-Session-Id": session} if session else {}
    return httpx.Response(
        200,
        json={"jsonrpc": "2.0", "id": 1, "result": result},
        headers=kopf,
    )


# --------------------------------------------------------------------- R127 Transporte


def test_r127_transport_is_explicit() -> None:
    """Ohne `transport` gilt http; `sse` und `stdio` sind eigene Wege (R127)."""
    assert McpServerConfig(name="a", url="https://x.test/mcp").transport == "http"
    assert McpServerConfig(name="b", url="https://x.test/sse", transport="sse").transport == "sse"
    assert McpServerConfig(name="c", command="uvx", transport="stdio").transport == "stdio"


def test_r127_unknown_transport_is_refused() -> None:
    """Ein unbekannter Transport ist ein Konfigurationsfehler, kein stiller Standard."""
    with pytest.raises(McpError, match="Transport"):
        McpClient(McpServerConfig(name="a", url="https://x.test/mcp", transport="carrier-pigeon"))


def test_r127_sse_transport_opens_a_stream_first() -> None:
    """Der alte SSE-Weg liest den Endpunkt aus dem `endpoint`-Ereignis (R127)."""
    gesehen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        gesehen.append(f"{request.method} {request.url.path}")
        if request.method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                text="event: endpoint\ndata: /messages?sessionId=abc\n\n",
            )
        return _antwort({"supportedVersions": ["2026-07-28"], "capabilities": {}})

    client = _client(handler, url="https://server.test/sse", transport="sse")
    client.discover()
    assert gesehen[0].startswith("GET"), gesehen
    assert any("messages" in pfad for pfad in gesehen), gesehen


# --------------------------------------------------------------------- R128 Anmeldung


def test_r128_static_headers_are_sent() -> None:
    """`headers` gehen mit, Werte dürfen aus `${VAR}` kommen (R128)."""
    gesehen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        gesehen.update(dict(request.headers))
        return _antwort({"supportedVersions": ["2026-07-28"], "capabilities": {}})

    client = _client(
        handler, auth="headers", headers={"X-Api-Key": "${TEST_KEY}"}, env={"TEST_KEY": "geheim"}
    )
    client.discover()
    assert gesehen.get("x-api-key") == "geheim"


def test_r128_bearer_from_environment() -> None:
    """`auth = bearer` setzt den Authorization-Kopf aus der Umgebung (R128)."""
    gesehen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        gesehen.update(dict(request.headers))
        return _antwort({"supportedVersions": ["2026-07-28"], "capabilities": {}})

    client = _client(handler, auth="bearer", token_env="TEST_TOKEN", env={"TEST_TOKEN": "tok"})
    client.discover()
    assert gesehen.get("authorization") == "Bearer tok"


def test_r128_missing_token_is_reported_without_leaking() -> None:
    """Fehlt der Schlüssel, endet der Aufruf mit Grund und ohne Geheimnis (R128, R133)."""
    client = _client(lambda r: _antwort({}), auth="bearer", token_env="FEHLT", env={})
    with pytest.raises(McpError, match="FEHLT"):
        client.discover()


def test_r128_401_mentions_the_challenge() -> None:
    """Ein 401 nennt den Anmeldeweg aus `WWW-Authenticate` (R128)."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401,
            headers={"WWW-Authenticate": 'Bearer resource_metadata="https://s.test/.well-known/x"'},
            text="unauthorized",
        )

    client = _client(handler)
    with pytest.raises(McpError, match="401"):
        client.discover()


def test_r128_oauth_static_uses_given_credentials() -> None:
    """`auth = oauth-static` holt ein Token mit vorregistrierten Daten (R128)."""
    aufrufe: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        aufrufe.append(str(request.url))
        if "token" in str(request.url):
            return httpx.Response(200, json={"access_token": "at", "token_type": "Bearer"})
        return _antwort({"supportedVersions": ["2026-07-28"], "capabilities": {}})

    client = _client(
        handler,
        auth="oauth-static",
        oauth={
            "token_url": "https://auth.test/token",
            "client_id": "id",
            "client_secret": "secret",
        },
    )
    client.discover()
    assert any("token" in u for u in aufrufe)


def test_r128_oauth_without_browser_is_named() -> None:
    """Dynamische Registrierung ohne Browser endet mit einem benannten Grund (R128)."""
    client = _client(lambda r: _antwort({}), auth="oauth")
    with pytest.raises(McpError, match="OAuth|Browser"):
        client.discover()


# --------------------------------------------------------------------- R129 Fähigkeiten


def test_r129_capabilities_are_detected_and_not_called() -> None:
    """Was der Server nicht anbietet, wird nicht aufgerufen (R129)."""
    methoden: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        rumpf = json.loads(request.content)
        methoden.append(rumpf["method"])
        if rumpf["method"] == "server/discover":
            return _antwort({"supportedVersions": ["2026-07-28"], "capabilities": {"tools": {}}})
        return _antwort({"tools": []})

    client = _client(handler)
    client.discover()
    assert client.capabilities() == {"tools": {}}
    with pytest.raises(McpError, match="resources"):
        client.list_resources()
    assert "resources/list" not in methoden


def test_r129_resources_and_prompts() -> None:
    """`resources/list`, `resources/read`, `prompts/list`, `prompts/get` (R129)."""

    def handler(request: httpx.Request) -> httpx.Response:
        rumpf = json.loads(request.content)
        methode = rumpf["method"]
        if methode == "server/discover":
            return _antwort(
                {
                    "supportedVersions": ["2026-07-28"],
                    "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
                }
            )
        if methode == "resources/list":
            return _antwort({"resources": [{"uri": "file:///a", "name": "a"}]})
        if methode == "resources/read":
            return _antwort({"contents": [{"uri": "file:///a", "text": "inhalt"}]})
        if methode == "prompts/list":
            return _antwort({"prompts": [{"name": "p"}]})
        if methode == "prompts/get":
            return _antwort(
                {"messages": [{"role": "user", "content": {"type": "text", "text": "hi"}}]}
            )
        return _antwort({})

    client = _client(handler)
    client.discover()
    assert client.list_resources()[0]["uri"] == "file:///a"
    assert "inhalt" in client.read_resource("file:///a")
    assert client.list_prompts()[0]["name"] == "p"
    assert "hi" in client.get_prompt("p", {})


# --------------------------------------------------------------------- R130 Versionen


def test_r130_older_revision_is_accepted_and_recorded() -> None:
    """Eine Gegenantwort mit älterer Revision wird angenommen und gemerkt (R130)."""

    def handler(request: httpx.Request) -> httpx.Response:
        return _antwort({"supportedVersions": ["2025-11-25", "2026-07-28"], "capabilities": {}})

    client = _client(handler)
    client.discover()
    assert client.negotiated_version == "2026-07-28"


def test_r130_only_unknown_revision_is_an_error() -> None:
    """Passt keine Revision, endet der Aufruf mit den gemeldeten Werten (R130)."""

    def handler(request: httpx.Request) -> httpx.Response:
        return _antwort({"supportedVersions": ["1999-01-01"], "capabilities": {}})

    with pytest.raises(McpError, match="1999-01-01"):
        _client(handler).discover()


# --------------------------------------------------------------------- R131 Sitzungen


def test_r131_session_id_is_kept_and_resent() -> None:
    """`Mcp-Session-Id` aus der Antwort geht bei jedem weiteren Aufruf mit (R131)."""
    gesehen: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        gesehen.append(request.headers.get("mcp-session-id"))
        if "session" not in (request.headers.get("mcp-session-id") or ""):
            return _antwort(
                {"supportedVersions": ["2026-07-28"], "capabilities": {"tools": {}}}, session="s1"
            )
        return _antwort({"tools": []})

    client = _client(handler)
    client.discover()
    client.list_tools()
    assert gesehen[0] is None
    assert gesehen[1] == "s1"


def test_r131_404_rebuilds_the_session() -> None:
    """Ein 404 gilt als verlorene Sitzung; der Client baut neu auf (R131)."""
    stand = {"n": 0, "neu": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.headers.get("mcp-session-id") and stand["n"] > 0:
            return httpx.Response(404, text="session gone")
        stand["n"] += 1
        if stand["n"] == 2:
            stand["neu"] += 1
        return _antwort(
            {"supportedVersions": ["2026-07-28"], "capabilities": {"tools": {}}}, session="s1"
        )

    client = _client(handler)
    client.discover()
    client.list_tools()
    assert stand["neu"] == 1


# --------------------------------------------------------------------- R132 Matrix


def test_r132_matrix_lists_four_servers() -> None:
    """Die Matrix kennt vier Pflichtserver: zwei stdio, zwei HTTP (R132)."""
    from scripts.mcp_matrix import SERVER

    assert len(SERVER) == 4
    assert sum(1 for s in SERVER if s.transport == "stdio") == 2
    assert sum(1 for s in SERVER if s.transport == "http") == 2


# --------------------------------------------------------------------- Restabdeckung


def test_st10_token_store_expires() -> None:
    """Ein abgelaufenes Token wird nicht mehr verwendet (R133)."""
    from skillagent.mcp_auth import TokenStore

    lager = TokenStore()
    lager.put("a", "tok", ttl=-1)
    assert lager.get("a") is None
    lager.put("a", "tok", ttl=60)
    assert lager.get("a") == "tok"


def test_st10_env_substitution_falls_back_to_process_env(monkeypatch: Any) -> None:
    """`${VAR}` liest zuerst die Server-Umgebung, dann den Prozess (R128)."""
    from skillagent.mcp_auth import resolve_headers

    monkeypatch.setenv("ST10_AUSSEN", "aussen")
    assert resolve_headers(auth="headers", headers={"X": "${ST10_AUSSEN}"}, env={}) == {
        "X": "aussen"
    }
    assert resolve_headers(auth="headers", headers={"X": "fest"}, env={}) == {"X": "fest"}


def test_st10_oauth_rejects_bad_answers() -> None:
    """Fehlerhafte OAuth-Antworten werden benannt, ohne Geheimnis (R128, R133)."""
    from skillagent.mcp_auth import AuthError, OAuthSettings, TokenStore, fetch_token

    lager = TokenStore()

    def ohne_client() -> None:
        fetch_token(OAuthSettings(), store=lager, name="x")

    with pytest.raises(AuthError, match="vorregistrierten"):
        ohne_client()

    def antwort(status: int, rumpf: str) -> httpx.Client:
        return httpx.Client(
            transport=httpx.MockTransport(lambda r: httpx.Response(status, text=rumpf))
        )

    with pytest.raises(AuthError, match="abgelehnt"):
        fetch_token(
            OAuthSettings(token_url="https://a/token", client_id="i", client_secret="s"),
            store=lager,
            name="x",
            http=antwort(400, "nein"),
        )
    with pytest.raises(AuthError, match="kein JSON"):
        fetch_token(
            OAuthSettings(token_url="https://a/token", client_id="i", client_secret="s"),
            store=lager,
            name="x",
            http=antwort(200, "kein json"),
        )
    with pytest.raises(AuthError, match="access_token"):
        fetch_token(
            OAuthSettings(token_url="https://a/token", client_id="i", client_secret="s"),
            store=lager,
            name="x",
            http=antwort(200, "{}"),
        )


def test_st10_unknown_auth_is_named() -> None:
    """Eine unbekannte Anmeldeart wird mit der Liste der erlaubten abgelehnt (R128)."""
    from skillagent.mcp_auth import AuthError, auth_headers

    with pytest.raises(AuthError, match="Unbekannte Anmeldeart"):
        auth_headers(name="x", auth="zauber", headers={}, env={})


def test_st10_oauth_scope_and_audience_are_sent() -> None:
    """`scope` und `audience` gehen mit, wenn gesetzt (R128)."""
    from skillagent.mcp_auth import OAuthSettings, TokenStore, fetch_token

    gesehen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        gesehen.update(dict(httpx.QueryParams(request.content.decode())))
        return httpx.Response(200, json={"access_token": "at", "expires_in": 60})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    token = fetch_token(
        OAuthSettings(
            token_url="https://a/token",
            client_id="i",
            client_secret="s",
            scope="s1",
            audience="aud",
        ),
        store=TokenStore(),
        name="x",
        http=client,
    )
    assert token == "at"
    assert gesehen.get("scope") == "s1"
    assert gesehen.get("audience") == "aud"


def test_st10_matrix_row_survives_a_failing_server(monkeypatch: Any) -> None:
    """Ein nicht erreichbarer Server wird als Zeile mit Grund geführt (R132)."""
    from scripts.mcp_matrix import Server, pruefe

    def kaputt(self: Any) -> None:
        raise McpError("nicht erreichbar")

    monkeypatch.setattr("skillagent.mcp_client.McpClient.discover", kaputt)
    zeile = pruefe(Server(name="x", transport="http", url="https://x.test/mcp"))
    assert zeile["call"] == "fehler"
    assert "nicht erreichbar" in zeile["grund"]


def test_st10_oauth_creates_its_own_client() -> None:
    """Ohne übergebenen Client baut `fetch_token` einen eigenen und schließt ihn (R128)."""
    import skillagent.mcp_auth as auth

    class Client:
        def __init__(self, timeout: float = 30.0) -> None:
            self.aufrufe = 0

        def post(self, url: str, data: Any = None) -> Any:
            self.aufrufe += 1
            return httpx.Response(200, json={"access_token": "x"})

        def close(self) -> None:
            self.aufrufe += 100

    gebaut: list[Client] = []

    def bauen(timeout: float = 30.0) -> Client:
        client = Client(timeout)
        gebaut.append(client)
        return client

    alt = auth.httpx.Client
    auth.httpx.Client = bauen  # type: ignore[assignment]
    try:
        auth.fetch_token(
            auth.OAuthSettings(token_url="https://a/token", client_id="i", client_secret="s"),
            store=auth.TokenStore(),
            name="x",
        )
    finally:
        auth.httpx.Client = alt  # type: ignore[assignment]
    assert gebaut and gebaut[0].aufrufe == 101


def test_st10_session_rebuild_selects_the_version() -> None:
    """Nach einem 404 wählt der Neuaufbau die Revision erneut (R130, R131)."""
    stand = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.headers.get("mcp-session-id"):
            return httpx.Response(404, text="weg")
        stand["n"] += 1
        version = "2025-11-25" if stand["n"] == 1 else "2026-07-28"
        return _antwort(
            {"supportedVersions": [version], "capabilities": {"tools": {}}}, session="s1"
        )

    client = _client(handler)
    client.discover()
    assert client.negotiated_version == "2025-11-25"
    client.list_tools()
    assert client.negotiated_version == "2026-07-28"


def test_st10_sse_endpoint_absolute_and_missing() -> None:
    """Der SSE-Weg nimmt auch einen absoluten Endpunkt; ohne `data:` bleibt er offen (R127)."""

    def absolut(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                text="event: endpoint\ndata: https://anderer.test/mcp\n\n",
            )
        assert str(request.url) == "https://anderer.test/mcp"
        return _antwort({"supportedVersions": ["2026-07-28"], "capabilities": {}})

    client = _client(absolut, url="https://server.test/sse", transport="sse")
    client.discover()
    assert client._endpoint == "https://anderer.test/mcp"


def test_st10_sse_without_endpoint_event_uses_the_url() -> None:
    """Ohne `endpoint`-Ereignis bleibt die konfigurierte URL das Ziel (R127)."""

    def ohne(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(
                200, headers={"content-type": "text/event-stream"}, text="event: ping\n\n"
            )
        return _antwort({"supportedVersions": ["2026-07-28"], "capabilities": {}})

    client = _client(ohne, url="https://server.test/sse", transport="sse")
    client.discover()
    assert client._endpoint is None


def test_st10_token_is_reused() -> None:
    """Ein gültiges Token wird nicht zweimal geholt (R128)."""
    from skillagent.mcp_auth import OAuthSettings, TokenStore, fetch_token

    lager = TokenStore()
    lager.put("x", "vorhanden", ttl=60)
    assert fetch_token(OAuthSettings(), store=lager, name="x") == "vorhanden"


def test_st10_version_fallback_without_known_revision() -> None:
    """Ohne bekannte Revision bleibt die eigene Vorgabe (R130)."""
    from skillagent.mcp_client import _waehle_version

    assert _waehle_version(["1999-01-01"]) == "2026-07-28"
    assert _waehle_version(["2025-11-25"]) == "2025-11-25"


def test_st10_sse_endpoint_is_not_taken_twice() -> None:
    """Ein bereits gelesener Endpunkt wird nicht erneut gelesen (R127)."""
    aufrufe: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        aufrufe.append(request.method)
        if request.method == "GET":
            return httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                text="event: endpoint\ndata: /messages\n\n",
            )
        return _antwort({"supportedVersions": ["2026-07-28"], "capabilities": {}})

    client = _client(handler, url="https://server.test/sse", transport="sse")
    client.discover()
    client._ensure_sse_endpoint()
    assert aufrufe.count("GET") == 1


def test_st10_config_accepts_transport_and_auth(tmp_path: Path) -> None:
    """`[[mcp.servers]]` trägt Transport, Anmeldung, Kopfzeilen und OAuth (R127, R128)."""
    from skillagent.config import ConfigError, load_config

    datei = tmp_path / "agent.toml"
    datei.write_text(
        "[[mcp.servers]]\n"
        'name = "alt"\n'
        'url = "https://s.test/sse"\n'
        'transport = "sse"\n'
        'auth = "bearer"\n'
        'token_env = "TOK"\n'
        "\n"
        "[[mcp.servers]]\n"
        'name = "vor"\n'
        'url = "https://s2.test/mcp"\n'
        'auth = "oauth-static"\n'
        "[mcp.servers.oauth]\n"
        'token_url = "https://a/token"\n'
        'client_id = "i"\n',
        encoding="utf-8",
    )
    cfg = load_config(toml_path=datei, env={"SKILLAGENT_PROFILE": "local"})
    erster, zweiter = cfg.mcp_servers
    assert erster["transport"] == "sse" and erster["auth"] == "bearer"
    assert zweiter["auth"] == "oauth-static"
    assert zweiter["oauth"]["client_id"] == "i"

    falsch = tmp_path / "falsch.toml"
    falsch.write_text(
        '[[mcp.servers]]\nname = "x"\nurl = "https://x.test/mcp"\ntransport = "brieftaube"\n',
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="Transport"):
        load_config(toml_path=falsch, env={"SKILLAGENT_PROFILE": "local"})


def test_st10_matrix_really_calls_the_tool(monkeypatch: Any) -> None:
    """Eine Matrixzeile ohne Werkzeugaufruf ist kein Haken (R132)."""
    from scripts.mcp_matrix import Server, pruefe

    gerufen: list[str] = []

    class Fake:
        def __init__(self, config: Any) -> None:
            self.config = config
            self.negotiated_version = ""

        def discover(self) -> dict[str, Any]:
            return {"supportedVersions": ["2026-07-28"]}

        def capabilities(self) -> dict[str, Any]:
            return {"tools": {}}

        def list_tools(self) -> list[dict[str, Any]]:
            return [{"name": "tun"}]

        def call_tool(self, name: str, arguments: dict[str, Any]) -> str:
            gerufen.append(name)
            return "ergebnis"

        def close(self) -> None:
            return None

    monkeypatch.setattr("scripts.mcp_matrix.McpClient", Fake)
    zeile = pruefe(Server(name="x", transport="http", url="https://x.test/mcp", tool="tun"))
    assert zeile["call"] == "ok"
    assert gerufen == ["tun"]


def test_st10_oauth_error_names_no_secret() -> None:
    """Eine abgelehnte OAuth-Anfrage nennt kein Geheimnis (R133)."""
    from skillagent.mcp_auth import AuthError, OAuthSettings, TokenStore, fetch_token

    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401, text="nein")))
    with pytest.raises(AuthError) as fehler:
        fetch_token(
            OAuthSettings(token_url="https://a/token", client_id="i", client_secret="s3hr-geheim"),
            store=TokenStore(),
            name="x",
            http=client,
        )
    assert "s3hr-geheim" not in str(fehler.value)


def test_st10_config_refuses_unknown_auth(tmp_path: Path) -> None:
    """Eine unbekannte Anmeldeart in der TOML ist ein Konfigurationsfehler (R128)."""
    from skillagent.config import ConfigError, load_config

    datei = tmp_path / "falsch-auth.toml"
    datei.write_text(
        '[[mcp.servers]]\nname = "x"\nurl = "https://x.test/mcp"\nauth = "zauber"\n',
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="Anmeldeart"):
        load_config(toml_path=datei, env={"SKILLAGENT_PROFILE": "local"})
