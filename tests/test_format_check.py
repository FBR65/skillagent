"""R153: Pflichtabschnitte werden geprüft und genau einmal nachgefordert."""

from __future__ import annotations

from pathlib import Path

from skillagent.config import AgentConfig
from skillagent.llm import LLMResponse
from skillagent.loop import Agent
from skillagent.memory import SessionStore, ToolLogger
from skillagent.skills import SkillLibrary, skills_tools
from skillagent.tools import Registry
from skillagent.wiki import Wiki

from .conftest import ScriptedClient, call

SKILL = """---
name: kurzform-streng
description: Strenger Skill mit Ausgabeformat
version: 1.0.0
tags: [streng]
triggers: [streng]
---

## Purpose
Prueft.

## When to use
Immer.

## When NOT to use
Nie.

## Inputs required
Keine.

## Workflow
1. Pruefen.

## Rules
Nichts erfinden.

## Anti-patterns
Raten.

## Failure conditions
Abbruch.

## Validation checklist
- [ ] geprueft

## Output format
Zwei Abschnitte: "Ergebnis" (die Zahl) und "Probe" (die Rechnung).

## Security considerations
Nur lesen.

## Agent execution notes
Ein Schritt.

## Example
Eingabe 1 ergibt 2.
"""

OHNE = "Die Zahl ist 36."
MIT = "**Ergebnis**\n36\n\n**Probe**\n2 * 3 = 6"


def _agent(config: AgentConfig, answers: list[LLMResponse], skills_dir: Path) -> Agent:
    library = SkillLibrary(skills_dir)
    library.load()
    registry = Registry(approval=lambda req: True)
    registry.add_all(skills_tools(library))
    return Agent(
        config,
        registry,
        ScriptedClient(answers),  # type: ignore[arg-type]
        Wiki(config.memory_dir / "wiki"),
        store=SessionStore(config.memory_dir),
        tool_logger=ToolLogger(config.memory_dir),
        skills=library,
    )


def _skill_dir(tmp_path: Path) -> Path:
    ordner = tmp_path / "kurzform-streng"
    ordner.mkdir(parents=True)
    (ordner / "SKILL.md").write_text(SKILL, encoding="utf-8")
    return tmp_path


def test_r153_missing_sections_trigger_exactly_one_reask(
    config: AgentConfig, tmp_path: Path
) -> None:
    """Fehlt ein Abschnitt, fragt der Agent genau einmal nach und liefert die zweite Antwort."""
    skills_dir = _skill_dir(tmp_path / "skills")
    answers = [
        LLMResponse(tool_calls=[call("skill_load", '{"name": "kurzform-streng"}', "c1")]),
        LLMResponse(content=OHNE, finish_reason="stop"),
        LLMResponse(content=MIT, finish_reason="stop"),
    ]
    agent = _agent(config, answers, skills_dir)

    answer = agent.ask("Wie lautet das Ergebnis?")

    assert answer.text == MIT
    client = agent.client
    assert isinstance(client, ScriptedClient)
    assert len(client.requests) == 3  # laden, Antwort, Nachforderung
    nachforderung = client.requests[2]["messages"][-1]
    assert nachforderung["role"] == "user"
    assert "Ergebnis" in nachforderung["content"]
    assert "Probe" in nachforderung["content"]
    assert "Überschrift" in nachforderung["content"]


def test_r153_compliant_answer_is_not_reasked(config: AgentConfig, tmp_path: Path) -> None:
    """Eine Antwort mit beiden Abschnitten erzeugt keinen zweiten Modellaufruf."""
    skills_dir = _skill_dir(tmp_path / "skills")
    answers = [
        LLMResponse(tool_calls=[call("skill_load", '{"name": "kurzform-streng"}', "c1")]),
        LLMResponse(content=MIT, finish_reason="stop"),
    ]
    agent = _agent(config, answers, skills_dir)

    answer = agent.ask("Wie lautet das Ergebnis?")

    assert answer.text == MIT
    client = agent.client
    assert isinstance(client, ScriptedClient)
    assert len(client.requests) == 2


def test_r153_only_one_reask_even_if_sections_stay_missing(
    config: AgentConfig, tmp_path: Path
) -> None:
    """Bleibt es nach der Nachforderung falsch, endet der Lauf trotzdem, ohne zweite Frage."""
    skills_dir = _skill_dir(tmp_path / "skills")
    answers = [
        LLMResponse(tool_calls=[call("skill_load", '{"name": "kurzform-streng"}', "c1")]),
        LLMResponse(content=OHNE, finish_reason="stop"),
        LLMResponse(content=OHNE, finish_reason="stop"),
    ]
    agent = _agent(config, answers, skills_dir)

    answer = agent.ask("Wie lautet das Ergebnis?")

    assert answer.text == OHNE
    assert answer.stop_reason == "stop"
    client = agent.client
    assert isinstance(client, ScriptedClient)
    assert len(client.requests) == 3  # genau eine Nachforderung, keine zweite
    zeilen = (config.memory_dir / "sessions" / f"{agent.session}.jsonl").read_text().splitlines()
    assert any("format_fehlt" in zeile for zeile in zeilen)


def test_r153_no_skill_loaded_means_no_check(config: AgentConfig, tmp_path: Path) -> None:
    """Ohne geladenen Skill gibt es nichts zu prüfen."""
    skills_dir = _skill_dir(tmp_path / "skills")
    answers = [LLMResponse(content=OHNE, finish_reason="stop")]
    agent = _agent(config, answers, skills_dir)

    answer = agent.ask("Wie lautet das Ergebnis?")

    assert answer.text == OHNE
    client = agent.client
    assert isinstance(client, ScriptedClient)
    assert len(client.requests) == 1
