"""R28–R34, R56, R57: skills."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from skillagent.skills import (
    REQUIRED_SECTIONS,
    SkillFormatError,
    SkillLibrary,
    parse_skill,
    skills_tools,
    sync_corpus,
)
from skillagent.tools import Registry

SCHEMA_SKILL = """---
name: api-design-rest
description: Entwirft REST-Schnittstellen mit stabilen Pfaden und Fehlercodes
version: 1.2.0
category: backend
tags: [api, rest]
skill_type: architecture
author: beispiel
license: MIT
dangerous: false
requires_review: false
security_level: safe
dependencies: []
triggers: [rest api, http, endpoints]
permissions:
  filesystem: { read: true, write: false }
  network: { outbound: false }
  shell: { execute: false }
input_requirements: [bestehende API]
output_contract: [OpenAPI-Datei]
failure_conditions: [kein Schema]
last_updated: 2026-05-15
---

# REST-API entwerfen

## Purpose
Beschreibt, wie eine REST-Schnittstelle konsistent entworfen wird.

## When to use
- Neue Schnittstelle
- Bestehende erweitern

## When NOT to use
- GraphQL

## Inputs required
- Bestehende API

## Workflow
1. Ressourcen sammeln
2. Pfade festlegen
3. Fehlercodes prüfen

## Rules
- MUST: Plural für Sammlungen
- NEVER: Verben in Pfaden

## Anti-patterns
- **Verben im Pfad**: bricht die Ressourcenlogik

## Failure conditions
- Kein Schema vorhanden

## Validation checklist
- [ ] Jede Ressource hat einen Pfad

## Output format
- OpenAPI-Datei

## Security considerations
- Authentifizierung je Endpunkt

## Agent execution notes
- Agent MAY: Pfade vorschlagen
- Agent MUST NEVER: produktive Daten ändern

## Example
**Schlecht:** /getUser
**Gut:** /users/{id}
"""

DANGEROUS_SKILL = """---
name: db-migration
description: Führt Datenbankmigrationen aus
version: 0.1.0
tags: [datenbank]
triggers: [migration, schemawechsel, massnahme]
dangerous: true
requires_review: true
permissions:
  shell: { execute: true }
---

# Migration

## Purpose
Migriert ein Schema.

## When to use
- Schemaänderung

## When NOT to use
- Nur Daten

## Inputs required
- Migrationsskript

## Workflow
1. Sichern
2. Migrieren
3. Prüfen

## Rules
- MUST: vorher sichern

## Anti-patterns
- **Ohne Sicherung**: Datenverlust

## Failure conditions
- Keine Sicherung vorhanden

## Validation checklist
- [ ] Sicherung liegt vor

## Output format
- Protokolldatei

## Security considerations
- Schreibrechte nötig

## Agent execution notes
- Agent MUST ASK: vor jeder Migration

## Example
**Schlecht:** direkt migrieren
**Gut:** sichern, dann migrieren
"""


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_r28_parses_schema_conforming_skill(tmp_path: Path) -> None:
    skill = parse_skill(_write(tmp_path / "SKILL.md", SCHEMA_SKILL))
    assert skill.name == "api-design-rest"
    assert skill.description.startswith("Entwirft REST")
    assert skill.version == "1.2.0"
    assert skill.tags == ["api", "rest"]
    assert skill.triggers == ["rest api", "http", "endpoints"]
    assert skill.dangerous is False
    assert skill.requires_review is False
    assert skill.permissions["filesystem"]["read"] is True
    for section in REQUIRED_SECTIONS:
        assert section in skill.sections, section
    assert "Plural für Sammlungen" in skill.sections["Rules"]


def test_r29_missing_frontmatter_names_the_file(tmp_path: Path) -> None:
    path = _write(tmp_path / "kaputt" / "SKILL.md", "# ohne Frontmatter\n")
    with pytest.raises(SkillFormatError) as err:
        parse_skill(path)
    assert "SKILL.md" in str(err.value)


def test_r29_missing_section_switches_to_the_tolerant_reader(tmp_path: Path) -> None:
    """Fehlt ein Abschnitt, aber `description` ist da, gilt der tolerante Leser (R112)."""
    text = SCHEMA_SKILL.replace("## Example", "## Beispiel")
    path = _write(tmp_path / "SKILL.md", text)
    skill = parse_skill(path)
    assert skill.format == "agent-skills"


def test_r29_missing_section_without_description_is_an_error(tmp_path: Path) -> None:
    """Ohne `description` greift auch der tolerante Leser nicht (R113)."""
    text = SCHEMA_SKILL.replace("## Example", "## Beispiel").replace(
        "description: Entwirft REST-Schnittstellen mit stabilen Pfaden und Fehlercodes\n", ""
    )
    path = _write(tmp_path / "SKILL.md", text)
    with pytest.raises(SkillFormatError) as err:
        parse_skill(path)
    assert "Example" in str(err.value)


def test_r29_one_broken_skill_does_not_abort_the_corpus(tmp_path: Path) -> None:
    _write(tmp_path / "gut" / "SKILL.md", SCHEMA_SKILL)
    _write(tmp_path / "kaputt" / "SKILL.md", "# kein Frontmatter\n")
    library = SkillLibrary(tmp_path)
    skills = library.load()
    assert [s.name for s in skills] == ["api-design-rest"]
    assert any("kaputt" in w for w in library.warnings())


def test_r30_registry_is_read_and_missing_paths_warn(tmp_path: Path) -> None:
    _write(tmp_path / "skills" / "api" / "SKILL.md", SCHEMA_SKILL)
    registry = {
        "version": "2.0.0",
        "skills": [
            {
                "name": "api-design-rest",
                "category": "backend",
                "path": "skills/api",
                "tags": ["api", "rest"],
                "triggers": ["rest api"],
                "dangerous": False,
                "requires_review": False,
            },
            {
                "name": "fehlt-ganz",
                "category": "backend",
                "path": "skills/gibtsnicht",
                "tags": [],
                "triggers": [],
            },
        ],
    }
    (tmp_path / "registry.json").write_text(json.dumps(registry), encoding="utf-8")
    library = SkillLibrary(tmp_path)
    skills = library.load()
    assert [s.name for s in skills] == ["api-design-rest"]
    assert any("fehlt-ganz" in w for w in library.warnings())
    assert any("gibtsnicht" in w for w in library.warnings())


def test_r31_catalogue_names_description_triggers_only(tmp_path: Path) -> None:
    _write(tmp_path / "a" / "SKILL.md", SCHEMA_SKILL)
    library = SkillLibrary(tmp_path)
    library.load()
    text = library.catalogue()
    assert text.strip() == (
        "api-design-rest — skiLL.Md — scripts: nein — Entwirft REST-Schnittstellen mit "
        "stabilen Pfaden und Fehlercodes"
    )
    assert "Purpose" not in text
    assert len(text) < 4000


def test_r32_hint_is_pure_and_casefold(tmp_path: Path) -> None:
    _write(tmp_path / "a" / "SKILL.md", SCHEMA_SKILL)
    _write(tmp_path / "b" / "SKILL.md", DANGEROUS_SKILL)
    library = SkillLibrary(tmp_path)
    library.load()

    tabelle = [
        ("Wir brauchen eine REST API für Bestellungen", ["api-design-rest"]),
        ("Der Schemawechsel braucht eine Migration", ["db-migration"]),
        ("Massnahmenplanung für Q1", ["db-migration"]),
        ("maßnahme in klein", ["db-migration"]),
        ("Wetter und Sonne", []),
        ("", []),
    ]
    for text, erwartet in tabelle:
        assert library.hint(text) == erwartet, text


def test_r32_hint_limit(tmp_path: Path) -> None:
    for i in range(7):
        text = SCHEMA_SKILL.replace("name: api-design-rest", f"name: skill-{i}")
        _write(tmp_path / f"s{i}" / "SKILL.md", text)
    library = SkillLibrary(tmp_path)
    library.load()
    assert len(library.hint("rest api", limit=3)) == 3
    assert len(library.hint("rest api")) == 5


def test_r34_dangerous_skill_gets_a_warning_line(tmp_path: Path) -> None:
    _write(tmp_path / "a" / "SKILL.md", SCHEMA_SKILL)
    _write(tmp_path / "b" / "SKILL.md", DANGEROUS_SKILL)
    library = SkillLibrary(tmp_path)
    library.load()
    harmlos = library.load_text("api-design-rest")
    assert not harmlos.startswith("Achtung")
    gefaehrlich = library.load_text("db-migration")
    assert gefaehrlich.startswith("Achtung")
    assert "prüfungspflichtig" in gefaehrlich.splitlines()[0]


def test_r56_sync_clones_and_updates(tmp_path: Path) -> None:
    quelle = tmp_path / "quelle"
    _write(quelle / "skills" / "api" / "SKILL.md", SCHEMA_SKILL)
    subprocess.run(["git", "init", "-q"], cwd=quelle, check=True)
    subprocess.run(["git", "add", "-A"], cwd=quelle, check=True)
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", "commit", "-qm", "init"],
        cwd=quelle,
        check=True,
    )

    ziel = tmp_path / "korpus"
    meldung = sync_corpus(str(quelle), ziel)
    assert "geklont" in meldung
    assert (ziel / "skills" / "api" / "SKILL.md").exists()

    meldung2 = sync_corpus(str(quelle), ziel)
    assert "aktualisiert" in meldung2

    (ziel / "skills" / "api" / "SKILL.md").write_text("lokal geändert", encoding="utf-8")
    with pytest.raises(RuntimeError) as err:
        sync_corpus(str(quelle), ziel)
    assert "lokale" in str(err.value)


def test_skill_tools_are_read_only_and_load_once(tmp_path: Path) -> None:
    _write(tmp_path / "a" / "SKILL.md", SCHEMA_SKILL)
    library = SkillLibrary(tmp_path)
    library.load()
    reg = Registry()
    reg.add_all(skills_tools(library))

    assert reg.names() == ["skill_list", "skill_load"]
    assert all(not reg.get(n).writes for n in reg.names())

    liste = reg.dispatch("skill_list", "{}")
    assert "api-design-rest" in liste.text

    erst = reg.dispatch("skill_load", '{"name": "api-design-rest"}')
    assert erst.is_error is False
    assert "api-design-rest" in erst.text
    assert "Nicht zitieren." in erst.text

    zweit = reg.dispatch("skill_load", '{"name": "api-design-rest"}')
    assert zweit.is_error is False  # kein Fehler, nur ein Hinweis ohne zweite Kopie
    assert "bereits geladen" in zweit.text
    assert "Nicht zitieren." not in zweit.text

    voll = reg.dispatch("skill_load", '{"name": "api-design-rest", "full": true}')
    assert voll.is_error is False
    assert "REST-API entwerfen" in voll.text

    fehlt = reg.dispatch("skill_load", '{"name": "gibtsnicht"}')
    assert fehlt.is_error is True
    assert "api-design-rest" in fehlt.text


def test_r115_hint_does_not_deny_the_sandbox(tmp_path: Path) -> None:
    """Der Hinweis darf nicht behaupten, es würden keine Programme gestartet (N6, R115)."""
    from skillagent.skills import SCRIPTS_HINWEIS

    assert "startet keine Programme" not in SCRIPTS_HINWEIS
    assert "run_skill_script" in SCRIPTS_HINWEIS
    assert "run.enabled" in SCRIPTS_HINWEIS
