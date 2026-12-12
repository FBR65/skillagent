"""Anmeldung für MCP-Server: Kopfzeilen, Bearer, OAuth (R128, R133).

Geheimnisse werden nie protokolliert; Fehler nennen den Namen der Umgebungsvariablen, nicht
ihren Wert.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any

import httpx


class AuthError(Exception):
    """Die Anmeldung ist nicht möglich; der Text nennt den Grund, nie ein Geheimnis."""


@dataclass
class OAuthSettings:
    """Vorregistrierte OAuth-Daten (`auth = oauth-static`)."""

    token_url: str = ""
    client_id: str = ""
    client_secret: str = ""
    scope: str = ""
    audience: str = ""


@dataclass
class TokenStore:
    """Ein Token je Server, im Speicher; nichts wird auf Platte geschrieben (R133)."""

    tokens: dict[str, tuple[str, float]] = field(default_factory=dict)

    def get(self, name: str) -> str | None:
        """Liefert ein gültiges Token oder `None`."""
        eintrag = self.tokens.get(name)
        if eintrag is None:
            return None
        token, gueltig_bis = eintrag
        if gueltig_bis and gueltig_bis < time.time():
            return None
        return token

    def put(self, name: str, token: str, *, ttl: float = 0.0) -> None:
        """Merkt ein Token mit optionaler Gültigkeit."""
        self.tokens[name] = (token, time.time() + ttl if ttl else 0.0)


def _aus_umgebung(wert: str, env: dict[str, str]) -> str:
    """Ersetzt `${VAR}` durch den Wert aus `env` oder der Prozessumgebung (R128)."""
    if not wert.startswith("${") or not wert.endswith("}"):
        return wert
    name = wert[2:-1]
    if name in env:
        return env[name]
    return os.environ.get(name, "")


def resolve_headers(*, auth: str, headers: dict[str, str], env: dict[str, str]) -> dict[str, str]:
    """Statische Kopfzeilen mit `${VAR}`-Ersetzung (R128)."""
    return {name: _aus_umgebung(wert, env) for name, wert in headers.items()}


def bearer_header(*, token_env: str, env: dict[str, str]) -> dict[str, str]:
    """Authorization-Kopf aus der Umgebung; fehlt der Wert, wird das benannt (R128)."""
    token = env.get(token_env) or os.environ.get(token_env, "")
    if not token:
        raise AuthError(
            f"Für den MCP-Server fehlt der Schlüssel: setze die Umgebungsvariable {token_env}. "
            f"Der Wert erscheint nie in einer Meldung."
        )
    return {"Authorization": f"Bearer {token}"}


def fetch_token(
    settings: OAuthSettings,
    *,
    http: httpx.Client | None = None,
    store: TokenStore,
    name: str,
    env: dict[str, str] | None = None,
) -> str:
    """Holt ein Token mit `client_credentials` (R128, oauth-static)."""
    vorhanden = store.get(name)
    if vorhanden:
        return vorhanden
    if not settings.token_url or not settings.client_id:
        raise AuthError(
            "OAuth ohne vorregistrierten Client ist hier nicht möglich: setze oauth.token_url, "
            "oauth.client_id und oauth.client_secret (der Browser-Weg ist nicht gebaut)."
        )
    umgebung = env or {}
    secret = _aus_umgebung(settings.client_secret, umgebung)
    daten = {
        "grant_type": "client_credentials",
        "client_id": _aus_umgebung(settings.client_id, umgebung),
        "client_secret": secret,
    }
    if settings.scope:
        daten["scope"] = settings.scope
    if settings.audience:
        daten["audience"] = settings.audience
    client = http or httpx.Client(timeout=30.0)
    try:
        antwort = client.post(settings.token_url, data=daten)
    finally:
        if http is None:
            client.close()
    if antwort.status_code >= 400:
        raise AuthError(
            f"OAuth-Token abgelehnt (HTTP {antwort.status_code}). Prüfe client_id und "
            f"client_secret; der Wert erscheint nie in einer Meldung."
        )
    try:
        rumpf = antwort.json()
    except ValueError as exc:
        raise AuthError("OAuth-Antwort ist kein JSON") from exc
    token = str(rumpf.get("access_token") or "")
    if not token:
        raise AuthError("OAuth-Antwort ohne access_token")
    store.put(name, token, ttl=float(rumpf.get("expires_in") or 0))
    return token


def oauth_browser_hinweis(name: str) -> AuthError:
    """Der Browser-Weg (PKCE + DCR) ist nicht gebaut; der Text sagt das (R128)."""
    return AuthError(
        f"MCP-Server {name!r} verlangt OAuth mit Browser-Freigabe (PKCE/Registrierung). "
        f"Dieser Weg ist nicht gebaut; nutze auth = oauth-static mit vorregistrierten Daten "
        f"oder auth = bearer."
    )


def auth_headers(
    *,
    name: str,
    auth: str,
    headers: dict[str, str],
    env: dict[str, str],
    token_env: str = "",
    oauth: dict[str, Any] | None = None,
    store: TokenStore | None = None,
    http: httpx.Client | None = None,
) -> dict[str, str]:
    """Baut die Kopfzeilen für einen Transport (R128)."""
    if auth in {"", "none"}:
        return {}
    if auth == "headers":
        return resolve_headers(auth=auth, headers=headers, env=env)
    if auth == "bearer":
        return bearer_header(token_env=token_env or "MCP_TOKEN", env=env)
    if auth == "oauth-static":
        daten = oauth or {}
        settings = OAuthSettings(
            token_url=str(daten.get("token_url", "")),
            client_id=str(daten.get("client_id", "")),
            client_secret=str(daten.get("client_secret", "")),
            scope=str(daten.get("scope", "")),
            audience=str(daten.get("audience", "")),
        )
        lager = store or TokenStore()
        token = fetch_token(settings, store=lager, name=name, env=env, http=http)
        return {"Authorization": f"Bearer {token}"}
    if auth == "oauth":
        raise oauth_browser_hinweis(name)
    raise AuthError(
        f"Unbekannte Anmeldeart {auth!r}. Erlaubt: none, headers, bearer, oauth, oauth-static"
    )
