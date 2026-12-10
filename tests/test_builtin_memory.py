"""Memory tools through the registry (R23, R24, R26, R67, R68) and the CLI wiring."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from skillagent.builtin import memory_tools
from skillagent.cli import build_agent
from skillagent.config import AgentConfig
from skillagent.tools import Registry
from skillagent.wiki import Wiki


def test_memory_search_reports_hits_and_misses(tmp_path: Path) -> None:
    wiki = Wiki(tmp_path / "wiki")
    wiki.write("start", "Der Kurs startet im Mai", links=[])
    reg = Registry(approval=lambda req: True)
    reg.add_all(memory_tools(wiki))

    treffer = reg.dispatch("memory_search", '{"query": "kurs"}')
    assert treffer.is_error is False
    assert "start:4" in treffer.text or "start:" in treffer.text
    assert "Kurs" in treffer.text

    leer = reg.dispatch("memory_search", '{"query": "nichtsda"}')
    assert leer.is_error is False
    assert "Kein Treffer" in leer.text
    assert "start" in leer.text


def test_memory_read_and_lint_through_registry(tmp_path: Path) -> None:
    wiki = Wiki(tmp_path / "wiki")
    wiki.write("start", "Inhalt", links=[])
    reg = Registry(approval=lambda req: True)
    reg.add_all(memory_tools(wiki))

    gelesen = reg.dispatch("memory_read", '{"page": "start"}')
    assert gelesen.is_error is False
    assert "Inhalt" in gelesen.text

    fehlt = reg.dispatch("memory_read", '{"page": "fehlt"}')
    assert fehlt.is_error is True
    assert "start" in fehlt.text

    bericht = reg.dispatch("memory_lint", "{}")
    assert bericht.is_error is False
    assert "ohne_eingehenden_verweis" in bericht.text


def test_memory_write_needs_approval_and_links(tmp_path: Path) -> None:
    wiki = Wiki(tmp_path / "wiki")
    ohne = Registry()
    ohne.add_all(memory_tools(wiki))
    blockiert = ohne.dispatch("memory_write", '{"page": "start", "text": "x"}')
    assert blockiert.is_error is True
    assert blockiert.text.startswith("wartet_freigabe")
    assert not wiki.pages()

    mit = Registry(approval=lambda req: True)
    mit.add_all(memory_tools(wiki))
    erste = mit.dispatch("memory_write", '{"page": "start", "text": "erste"}')
    assert erste.is_error is False
    assert wiki.pages() == ["start"]

    ohne_verweis = mit.dispatch("memory_write", '{"page": "zweit", "text": "x"}')
    assert ohne_verweis.is_error is True
    assert "Verweis" in ohne_verweis.text

    mit_verweis = mit.dispatch("memory_write", '{"page": "zweit", "text": "x", "links": ["start"]}')
    assert mit_verweis.is_error is False
    assert wiki.pages() == ["start", "zweit"]


def test_build_agent_wires_tools_and_prompt(config: AgentConfig) -> None:
    agent = build_agent(config, "s1")
    namen = agent.registry.names()
    assert namen[:4] == ["list_notes", "read_note", "search_notes", "write_note"]
    assert namen[4:] == [
        "memory_search",
        "memory_read",
        "memory_lint",
        "memory_write",
        "skill_list",
        "skill_load",
        "a2a_send",
    ]
    prompt = agent.system_prompt()
    assert prompt.startswith("Du bist ein kleiner Agent")
    assert "Werkzeuge: list_notes" in prompt
    assert "geheim" not in repr(agent.client)


def test_cli_interactive_loop_stops_on_empty_input(
    config: AgentConfig, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from skillagent import cli

    klassen: list[str] = []

    def fake_input(prompt: str = "") -> str:
        if not klassen:
            klassen.append("gefragt")
            return "  "
        raise EOFError

    monkeypatch.setattr("builtins.input", fake_input)
    assert cli.main([], agent=_FakeAgent()) == 0
    out = capsys.readouterr().out
    assert "leere Eingabe beendet" in out


class _FakeAgent:
    """Minimal agent for the interactive path."""

    def ask(self, question: str) -> Any:
        from skillagent.loop import Answer

        return Answer(text="ok")
