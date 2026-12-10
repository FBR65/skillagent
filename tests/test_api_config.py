"""`[api]` in der TOML-Datei und die Reste von `token` (R01, R03, R86)."""

from __future__ import annotations

from typing import Any

import pytest

pytest.importorskip("fastapi")

from skillagent import cli  # noqa: E402
from skillagent.config import AgentConfig, ConfigError, load_config  # noqa: E402


def test_api_section_is_read(tmp_path: Any) -> None:
    toml = tmp_path / "agent.toml"
    toml.write_text(
        "[api]\n"
        'jwt_secret = "ein-sehr-langer-schluessel-fuer-hs256-123"\n'
        "jwt_ttl_s = 120\n"
        "max_concurrent_runs = 2\n"
        "max_body_bytes = 4096\n"
        'jwt_subjects = ["alice", "bob"]\n',
        encoding="utf-8",
    )
    cfg = load_config(env={}, toml_path=toml)
    assert cfg.api_jwt_secret.startswith("ein-sehr-langer")
    assert cfg.api_jwt_ttl_s == 120
    assert cfg.api_max_concurrent_runs == 2
    assert cfg.api_max_body_bytes == 4096
    assert cfg.api_jwt_subjects == ("alice", "bob")


def test_api_section_rejects_unknown_key(tmp_path: Any) -> None:
    toml = tmp_path / "agent.toml"
    toml.write_text("[api]\nquatsch = 1\n", encoding="utf-8")
    with pytest.raises(ConfigError) as fehler:
        load_config(env={}, toml_path=toml)
    assert "Erlaubt" in str(fehler.value)


def test_api_section_must_be_a_table(tmp_path: Any) -> None:
    toml = tmp_path / "agent.toml"
    toml.write_text("api = 5\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(env={}, toml_path=toml)


def test_jwt_secret_from_environment(tmp_path: Any) -> None:
    cfg = load_config(
        env={"SKILLAGENT_API_JWT_SECRET": "aus-der-umgebung-1234567890", "X": "1"},
        toml_path=None,
    )
    assert cfg.api_jwt_secret == "aus-der-umgebung-1234567890"
    assert tmp_path is not None


def test_main_token_reports_a_config_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def kaputt(**kwargs: Any) -> AgentConfig:
        raise ConfigError("Testfehler")

    monkeypatch.setattr(cli, "load_config", kaputt)
    assert cli.main(["token", "--subject", "a"]) == 1
    assert "Konfigurationsfehler: Testfehler" in capsys.readouterr().err


def test_main_token_dispatches_to_the_command(
    config: AgentConfig, monkeypatch: pytest.MonkeyPatch
) -> None:
    gesehen: list[Any] = []
    monkeypatch.setattr(cli, "load_config", lambda **kwargs: config)
    monkeypatch.setattr(
        cli, "_token_command", lambda cfg, subject, ttl: gesehen.append((subject, ttl)) or 0
    )
    assert cli.main(["token", "--subject", "alice", "--ttl", "30"]) == 0
    assert gesehen == [("alice", 30)]
