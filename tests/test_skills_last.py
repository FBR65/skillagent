"""Two remaining branches: skill without tags, empty catalogue through the tool."""

from __future__ import annotations

from pathlib import Path

from skillagent.skills import SkillLibrary, parse_skill, skills_tools
from skillagent.tools import Registry

from .test_skills import SCHEMA_SKILL, _write


def test_skill_without_tags_and_triggers(tmp_path: Path) -> None:
    text = SCHEMA_SKILL.replace("tags: [api, rest]\n", "").replace(
        "triggers: [rest api, http, endpoints]\n", ""
    )
    skill = parse_skill(_write(tmp_path / "SKILL.md", text))
    assert skill.tags == []
    assert skill.triggers == []


def test_skill_list_on_empty_corpus(tmp_path: Path) -> None:
    library = SkillLibrary(tmp_path / "leer")
    library.load()
    reg = Registry()
    reg.add_all(skills_tools(library))
    result = reg.dispatch("skill_list", "{}")
    assert result.is_error is False
    assert result.text == "Keine Skills im Korpus."
