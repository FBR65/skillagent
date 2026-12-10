"""R55: German CLI, --once, exit codes, approval prompt."""

from __future__ import annotations

import pytest

from skillagent import cli
from skillagent.loop import Answer
from skillagent.tools import ToolRequest


class FakeAgent:
    """Records the questions and answers them."""

    def __init__(self) -> None:
        self.fragen: list[str] = []

    def ask(self, question: str) -> Answer:
        self.fragen.append(question)
        return Answer(text="Antwort auf " + question, stop_reason="stop")


def test_r55_once_prints_german_labels_and_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    agent = FakeAgent()
    code = cli.main(["--once", "Wann startet der Kurs?"], agent=agent)  # type: ignore[arg-type]
    out = capsys.readouterr().out
    assert code == 0
    assert "Frage: Wann startet der Kurs?" in out
    assert "Antwort: Antwort auf Wann startet der Kurs?" in out
    assert agent.fragen == ["Wann startet der Kurs?"]


def test_r55_unknown_flag_exits_two() -> None:
    with pytest.raises(SystemExit) as err:
        cli.parse_args(["--gibtsnicht"])
    assert err.value.code == 2


def test_r55_confirm_needs_j(monkeypatch: pytest.MonkeyPatch) -> None:
    request = ToolRequest(
        name="write_note", args={"name": "x.txt"}, wirkung="write_note schreibt x.txt"
    )
    monkeypatch.setattr("builtins.input", lambda _prompt="": "n")
    assert cli.confirm(request) is False
    monkeypatch.setattr("builtins.input", lambda _prompt="": "")
    assert cli.confirm(request) is False
    monkeypatch.setattr("builtins.input", lambda _prompt="": "j")
    assert cli.confirm(request) is True


def test_r55_confirm_prompt_is_german(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    gesehen: list[str] = []

    def fake_input(prompt: str = "") -> str:
        gesehen.append(prompt)
        return "n"

    monkeypatch.setattr("builtins.input", fake_input)
    request = ToolRequest(name="write_note", args={}, wirkung="write_note schreibt x.txt")
    cli.confirm(request)
    assert gesehen and "Ausführen" in gesehen[0]
    assert "[j/N]" in gesehen[0]
