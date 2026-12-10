"""Verdrahtung von `serve --http` und `skillagent token` (R77, R82, R86, R91)."""

from __future__ import annotations

from typing import Any

import pytest

pytest.importorskip("fastapi")

from skillagent import cli  # noqa: E402
from skillagent.config import AgentConfig, ConfigError  # noqa: E402

SECRET = "ein-schluessel-mit-mindestens-32-zeichen-laenge"


def _cfg(config: AgentConfig) -> AgentConfig:
    from dataclasses import replace

    return replace(config, api_jwt_secret=SECRET)


def test_serve_http_prints_addresses_and_runs(
    config: AgentConfig, capsys: pytest.CaptureFixture[str]
) -> None:
    gesehen: dict[str, Any] = {}

    def fake_run(app: Any, host: str, port: int) -> None:
        gesehen.update({"app": app, "host": host, "port": port})

    assert cli._serve(_cfg(config), runner=fake_run, http=True) == 0
    aus = capsys.readouterr().out
    assert "/chat" in aus and "/docs" in aus
    assert gesehen["port"] == config.a2a_port
    assert gesehen["app"] is not None


def test_serve_http_without_fastapi_returns_one(
    config: AgentConfig, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setitem(__import__("sys").modules, "fastapi", None)
    assert cli._serve(_cfg(config), runner=lambda app, host, port: None, http=True) == 1
    assert "uv sync --extra http" in capsys.readouterr().err


def test_serve_http_and_mcp_is_refused(config: AgentConfig) -> None:
    with pytest.raises(ConfigError):
        cli._serve(config, mcp=True, http=True, runner=lambda app, host, port: None)


def test_main_serve_http_reports_config_error(
    config: AgentConfig, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch_free = _cfg(config)
    cli.load_config = lambda **kwargs: monkeypatch_free  # type: ignore[assignment]
    try:
        assert cli.main(["serve", "--mcp", "--http"]) == 1
        assert "Konfigurationsfehler" in capsys.readouterr().err
    finally:
        import importlib

        importlib.reload(cli)


def test_token_command_prints_a_jwt(
    config: AgentConfig, capsys: pytest.CaptureFixture[str]
) -> None:
    import jwt

    assert cli._token_command(_cfg(config), "alice", None) == 0
    token = capsys.readouterr().out.strip()
    daten = jwt.decode(token, SECRET, algorithms=["HS256"])
    assert daten["sub"] == "alice"
    import time

    assert 3500 < daten["exp"] - int(time.time()) <= 3600


def test_token_command_uses_ttl(config: AgentConfig, capsys: pytest.CaptureFixture[str]) -> None:
    import jwt

    assert cli._token_command(_cfg(config), "bob", 60) == 0
    daten = jwt.decode(capsys.readouterr().out.strip(), SECRET, algorithms=["HS256"])
    assert daten["sub"] == "bob"


def test_token_command_without_secret(
    config: AgentConfig, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli._token_command(config, "alice", None) == 1
    assert "SKILLAGENT_API_JWT_SECRET" in capsys.readouterr().err


def test_token_command_warns_about_a_short_secret(
    config: AgentConfig, capsys: pytest.CaptureFixture[str]
) -> None:
    from dataclasses import replace

    assert cli._token_command(replace(config, api_jwt_secret="kurz"), "alice", 60) == 0
    assert "kürzer als 32 Zeichen" in capsys.readouterr().err


def test_token_command_without_pyjwt(
    config: AgentConfig, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setitem(__import__("sys").modules, "jwt", None)
    assert cli._token_command(_cfg(config), "alice", None) == 1
    assert "PyJWT" in capsys.readouterr().err


def test_main_token_requires_a_subject(
    config: AgentConfig, capsys: pytest.CaptureFixture[str]
) -> None:
    cli.load_config = lambda **kwargs: _cfg(config)  # type: ignore[assignment]
    try:
        assert cli.main(["token"]) == 2
        assert "--subject" in capsys.readouterr().err
    finally:
        import importlib

        importlib.reload(cli)
