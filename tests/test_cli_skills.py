"""CLI: successful sync and the config-error path of the subcommands."""

from __future__ import annotations

from pathlib import Path

import pytest

from skillagent import cli
from skillagent.config import AgentConfig, ConfigError


def test_cli_skills_sync_reports_success(
    config: AgentConfig, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "load_config", lambda **kwargs: config)
    monkeypatch.setattr(cli, "sync_corpus", lambda url, ziel: f"geklont nach {ziel}")
    assert cli.main(["skills", "sync", "https://example.org/x.git"]) == 0
    assert "geklont nach" in capsys.readouterr().out


def test_cli_subcommands_report_config_errors(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def kaputt(**kwargs: object) -> AgentConfig:
        raise ConfigError("Profil cloud braucht OLLAMA_API_KEY")

    monkeypatch.setattr(cli, "load_config", kaputt)
    for argv in (["tools"], ["skills", "list"]):
        assert cli.main(argv) == 1
    assert "Konfigurationsfehler" in capsys.readouterr().err


def test_cli_skills_list_shows_warnings_on_stderr(
    config: AgentConfig, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    from .test_skills import SCHEMA_SKILL, _write

    _write(config.skills_dir / "a" / "SKILL.md", SCHEMA_SKILL)
    _write(config.skills_dir / "kaputt" / "SKILL.md", "# nichts\n")
    monkeypatch.setattr(cli, "load_config", lambda **kwargs: config)
    assert cli.main(["skills", "list"]) == 0
    aus = capsys.readouterr()
    assert "api-design-rest" in aus.out
    assert "Warnung:" in aus.err


def test_table_has_aligned_columns() -> None:
    text = cli._table([("a", "bbb"), ("aaaa", "b")], ("x", "y"))
    zeilen = text.splitlines()
    assert set(zeilen[1]) == {"-", " "}
    assert len({len(z) for z in zeilen}) == 1


def test_parse_args_reports_the_target(tmp_path: Path) -> None:
    args = cli.parse_args(["skills", "sync", "https://example.org/x", "--session", "s3"])
    assert args["befehl"] == "skills"
    assert args["unterbefehl"] == "sync"
    assert args["ziel"] == "https://example.org/x"
    assert args["session"] == "s3"
    assert cli.parse_args(["tools"])["befehl"] == "tools"
