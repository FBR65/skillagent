"""Branches of the skill parser, the registry and the git sync."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from skillagent.skills import SkillFormatError, SkillLibrary, parse_skill, sync_corpus

from .test_skills import SCHEMA_SKILL, _write


def test_frontmatter_not_closed(tmp_path: Path) -> None:
    path = _write(tmp_path / "SKILL.md", "---\nname: x\n")
    with pytest.raises(SkillFormatError) as err:
        parse_skill(path)
    assert "nicht geschlossen" in str(err.value)


def test_frontmatter_broken_yaml(tmp_path: Path) -> None:
    path = _write(tmp_path / "SKILL.md", "---\nname: [x\n---\nText\n")
    with pytest.raises(SkillFormatError) as err:
        parse_skill(path)
    assert "kein YAML" in str(err.value)


def test_frontmatter_is_not_a_mapping(tmp_path: Path) -> None:
    path = _write(tmp_path / "SKILL.md", "---\n- eins\n- zwei\n---\nText\n")
    with pytest.raises(SkillFormatError) as err:
        parse_skill(path)
    assert "keine Zuordnung" in str(err.value)


def test_name_field_is_required(tmp_path: Path) -> None:
    path = _write(tmp_path / "SKILL.md", "---\nversion: 1.0.0\n---\nText\n")
    with pytest.raises(SkillFormatError) as err:
        parse_skill(path)
    assert "name" in str(err.value)


def test_single_string_tag_is_normalised(tmp_path: Path) -> None:
    text = SCHEMA_SKILL.replace("tags: [api, rest]", "tags: api")
    text = text.replace("triggers: [rest api, http, endpoints]", "triggers: http")
    skill = parse_skill(_write(tmp_path / "SKILL.md", text))
    assert skill.tags == ["api"]
    assert skill.triggers == ["http"]


def test_registry_entry_with_broken_file_warns(tmp_path: Path) -> None:
    _write(tmp_path / "skills" / "kaputt" / "SKILL.md", "# ohne Frontmatter\n")
    registry = {
        "version": "2.0.0",
        "skills": [{"name": "kaputt", "path": "skills/kaputt", "tags": [], "triggers": []}],
    }
    (tmp_path / "registry.json").write_text(json.dumps(registry), encoding="utf-8")
    library = SkillLibrary(tmp_path)
    assert library.load() == []
    assert any("übersprungen" in w for w in library.warnings())


def test_sync_refuses_a_directory_that_is_no_repository(tmp_path: Path) -> None:
    ziel = tmp_path / "korpus"
    ziel.mkdir()
    with pytest.raises(RuntimeError) as err:
        sync_corpus("https://example.org/repo.git", ziel)
    assert "kein Git-Verzeichnis" in str(err.value)


def test_sync_reports_a_failing_git_command(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError) as err:
        sync_corpus(str(tmp_path / "gibtsnicht"), tmp_path / "ziel")
    assert "git" in str(err.value)


def test_sync_needs_git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import skillagent.skills as modul

    monkeypatch.setattr(modul.shutil, "which", lambda name: None)
    with pytest.raises(RuntimeError) as err:
        sync_corpus("x", tmp_path / "ziel")
    assert "nicht installiert" in str(err.value)
