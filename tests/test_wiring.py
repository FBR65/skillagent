"""Remaining branches: CLI error path, wiring, log without file, YAML error."""

from __future__ import annotations

from pathlib import Path

import pytest

from skillagent import cli
from skillagent.config import AgentConfig, ConfigError
from skillagent.loop import _safe_args
from skillagent.memory import ToolLogger
from skillagent.wiki import Wiki


class _Agent:
    """Records the questions and answers them."""

    def __init__(self) -> None:
        self.fragen: list[str] = []

    def ask(self, question: str) -> object:
        from skillagent.loop import Answer

        self.fragen.append(question)
        return Answer(text="ok", stop_reason="stop")


def test_cli_reports_config_errors_with_exit_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def kaputt(**kwargs: object) -> AgentConfig:
        raise ConfigError("OPENAI_API_KEY fehlt")

    monkeypatch.setattr(cli, "load_config", kaputt)
    code = cli.main(["--once", "frage"])
    assert code == 1
    assert "Konfigurationsfehler" in capsys.readouterr().err


def test_cli_builds_the_agent_when_none_is_given(
    config: AgentConfig, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "load_config", lambda **kwargs: config)
    monkeypatch.setattr(cli, "build_agent", lambda cfg, session, farm=None: _Agent())
    code = cli.main(["--once", "frage", "--session", "s2", "--model", "m", "--profile", "local"])
    assert code == 0
    assert "Antwort: ok" in capsys.readouterr().out


def test_cli_interactive_with_real_agent_object(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    antworten = iter(["erste frage"])
    agent = _Agent()

    def fake_input(prompt: str = "") -> str:
        try:
            return next(antworten)
        except StopIteration:
            raise EOFError from None

    monkeypatch.setattr("builtins.input", fake_input)
    assert cli.main([], agent=agent) == 0
    out = capsys.readouterr().out
    assert agent.fragen == ["erste frage"]
    assert "Antwort: ok" in out
    assert "leere Eingabe beendet" in out


def test_safe_args_handles_broken_json() -> None:
    assert _safe_args("{kaputt") == {"_unparsed": "{kaputt"}
    assert _safe_args("[1, 2]") == {"_value": [1, 2]}
    assert _safe_args("") == {}


def test_tool_log_lines_without_file(tmp_path: Path) -> None:
    assert ToolLogger(tmp_path / "nirgends").lines() == []


def test_wiki_with_invalid_yaml_frontmatter(tmp_path: Path) -> None:
    wiki = Wiki(tmp_path / "wiki")
    wiki.write("start", "Inhalt", links=[])
    seite = tmp_path / "wiki" / "pages" / "start.md"
    seite.write_text("---\ntags: [a\n---\nText\n", encoding="utf-8")
    assert "start" in wiki.lint()["ohne_frontmatter"]
