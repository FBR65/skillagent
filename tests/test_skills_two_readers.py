"""R112–R117: zweiter Skill-Leser (Agent Skills) neben dem strengen skiLL.Md-Leser."""

from __future__ import annotations

from pathlib import Path

import pytest

from skillagent.skills import SkillFormatError, SkillLibrary, parse_skill

STRENG = """---
name: streng
description: Strenger Skill mit allen Abschnitten
version: 1.0.0
tags: [streng]
triggers: [streng]
---

## Purpose
Prüft.

## When to use
Immer.

## When NOT to use
Nie.

## Inputs required
Keine.

## Workflow
1. Prüfen.

## Rules
Nichts erfinden.

## Anti-patterns
Raten.

## Failure conditions
Abbruch.

## Validation checklist
- [ ] geprüft

## Output format
Text.

## Security considerations
Nur lesen.

## Agent execution notes
Ein Schritt.

## Example
Beispiel.
"""

TOLERANT = """---
name: pdf-processing
description: Extracts text and tables from PDF files, fills forms, merges PDFs.
  Use when working with PDF documents.
license: Apache-2.0
metadata:
  author: example-org
  version: "1.0"
---

# PDF Processing

## Overview

Use the libraries below.
"""


def _schreibe(tmp_path: Path, name: str, text: str, *, scripts: bool = False) -> Path:
    """Legt einen Skillordner an und gibt den Pfad der SKILL.md zurück."""
    ordner = tmp_path / name
    ordner.mkdir(parents=True, exist_ok=True)
    pfad = ordner / "SKILL.md"
    pfad.write_text(text, encoding="utf-8")
    if scripts:
        (ordner / "scripts").mkdir(exist_ok=True)
        (ordner / "scripts" / "extract.py").write_text("print('hi')\n", encoding="utf-8")
    return pfad


# --------------------------------------------------------------------- R112


def test_r112_strict_body_uses_the_strict_reader(tmp_path: Path) -> None:
    skill = parse_skill(_schreibe(tmp_path, "streng", STRENG))
    assert skill.format == "skiLL.Md"
    assert skill.name == "streng"


def test_r112_free_body_uses_the_tolerant_reader(tmp_path: Path) -> None:
    skill = parse_skill(_schreibe(tmp_path, "pdf-processing", TOLERANT))
    assert skill.format == "agent-skills"
    assert skill.description.startswith("Extracts text")
    assert skill.frontmatter["license"] == "Apache-2.0"
    assert skill.frontmatter["metadata"]["author"] == "example-org"


def test_r112_detection_is_by_content_not_by_folder(tmp_path: Path) -> None:
    """Derselbe Ordnername, einmal streng, einmal frei — der Leser folgt dem Inhalt."""
    streng = parse_skill(_schreibe(tmp_path / "a", "gleich", STRENG))
    frei = parse_skill(_schreibe(tmp_path / "b", "gleich", TOLERANT))
    assert streng.format == "skiLL.Md"
    assert frei.format == "agent-skills"


# --------------------------------------------------------------------- R113


@pytest.mark.parametrize(
    ("name", "grund"),
    [
        ("PDF-Processing", "a-z0-9"),
        ("-pdf", "Bindestrich"),
        ("pdf--processing", "Bindestrich"),
        ("x" * 65, "64"),
    ],
)
def test_r113_bad_names_are_refused(tmp_path: Path, name: str, grund: str) -> None:
    text = TOLERANT.replace("name: pdf-processing", f"name: {name}")
    with pytest.raises(SkillFormatError, match=grund):
        parse_skill(_schreibe(tmp_path, "probe", text))


def test_r113_missing_description_is_refused(tmp_path: Path) -> None:
    text = "---\nname: ohne-beschreibung\n---\n\n# Text\n"
    with pytest.raises(SkillFormatError, match="description"):
        parse_skill(_schreibe(tmp_path, "probe", text))


def test_r113_long_description_is_refused(tmp_path: Path) -> None:
    text = f"---\nname: lang\ndescription: {'x' * 1025}\n---\n\n# Text\n"
    with pytest.raises(SkillFormatError, match="1024"):
        parse_skill(_schreibe(tmp_path, "probe", text))


def test_r113_broken_file_does_not_stop_the_corpus(tmp_path: Path) -> None:
    _schreibe(tmp_path, "gut", TOLERANT)
    _schreibe(tmp_path, "schlecht", "---\nname: SCHLECHT\ndescription: x\n---\n\nText\n")
    lib = SkillLibrary(tmp_path)
    geladen = lib.load()
    assert [s.name for s in geladen] == ["pdf-processing"]
    assert any("schlecht" in w or "SCHLECHT" in w for w in lib.warnings())


# --------------------------------------------------------------------- R114


def test_r114_hint_uses_description_words(tmp_path: Path) -> None:
    """Ohne `triggers` und `tags` findet der Hinweis den Skill über seine Beschreibung."""
    _schreibe(tmp_path, "pdf-processing", TOLERANT)
    lib = SkillLibrary(tmp_path)
    lib.load()
    assert lib.hint("Führe zwei PDF zusammen") == ["pdf-processing"]


def test_r114_hint_ignores_filler_words(tmp_path: Path) -> None:
    """Füllwörter der Beschreibung dürfen keinen Treffer auslösen."""
    _schreibe(tmp_path, "pdf-processing", TOLERANT)
    lib = SkillLibrary(tmp_path)
    lib.load()
    assert lib.hint("when use the") == []


def test_r114_strict_reader_keeps_triggers(tmp_path: Path) -> None:
    _schreibe(tmp_path, "streng", STRENG)
    lib = SkillLibrary(tmp_path)
    lib.load()
    assert lib.hint("bitte streng prüfen") == ["streng"]


# --------------------------------------------------------------------- R115


def test_r115_load_names_the_missing_execution_path(tmp_path: Path) -> None:
    """`skill_load` nennt den Weg zum Starten, nicht eine Behauptung, es gebe keinen (R115)."""
    _schreibe(
        tmp_path, "mit-skript", TOLERANT.replace("pdf-processing", "mit-skript"), scripts=True
    )
    lib = SkillLibrary(tmp_path)
    lib.load()
    text = lib.load_text("mit-skript")
    assert "scripts/" in text
    assert "run_skill_script" in text
    assert "run.enabled" in text


def test_r115_no_sentence_without_scripts(tmp_path: Path) -> None:
    _schreibe(tmp_path, "ohne-skript", TOLERANT.replace("pdf-processing", "ohne-skript"))
    lib = SkillLibrary(tmp_path)
    lib.load()
    assert "startet keine Programme" not in lib.load_text("ohne-skript")


# --------------------------------------------------------------------- R116


def test_r116_list_names_format_and_scripts(tmp_path: Path) -> None:
    _schreibe(tmp_path, "pdf-processing", TOLERANT, scripts=True)
    _schreibe(tmp_path, "streng", STRENG)
    lib = SkillLibrary(tmp_path)
    lib.load()
    katalog = lib.catalogue()
    zeile_pdf = [z for z in katalog.splitlines() if z.startswith("pdf-processing")][0]
    zeile_streng = [z for z in katalog.splitlines() if z.startswith("streng")][0]
    assert "agent-skills" in zeile_pdf and "scripts: ja" in zeile_pdf
    assert "skiLL.Md" in zeile_streng and "scripts: nein" in zeile_streng


# --------------------------------------------------------------------- R117


def test_r117_no_execution_tool_exists() -> None:
    """Kein Shell-, Prozess- oder Evaluierungswerkzeug im Werkzeugkasten."""
    from skillagent.cli import build_agent
    from skillagent.config import load_config

    agent = build_agent(load_config(), "r117")
    verboten = {"bash", "shell", "exec", "python", "run", "eval", "subprocess"}
    assert not verboten & set(agent.registry.names())


def test_r114_matching_without_trailing_s() -> None:
    """Ein abschließendes `s` darf den Treffer nicht verhindern (R114)."""
    from skillagent.skills import _passt

    assert _passt("pdfs", "führe zwei pdf zusammen")
    assert _passt("pdf", "führe zwei pdf zusammen")
    assert not _passt("s", "irgendein text")
    assert not _passt("", "text")


def test_r113_name_without_yaml_or_without_name(tmp_path: Path) -> None:
    """Fehlt `name`, wird die Datei mit Grund übersprungen (R113)."""
    from skillagent.skills import SkillFormatError, parse_skill

    ohne = tmp_path / "ohne" / "SKILL.md"
    ohne.parent.mkdir()
    ohne.write_text("---\ndescription: Text ohne Namen\n---\n\n## Overview\nx\n", encoding="utf-8")
    with pytest.raises(SkillFormatError, match="name"):
        parse_skill(ohne)
