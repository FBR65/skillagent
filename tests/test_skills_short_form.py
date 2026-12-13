"""R148–R151: Ausgabeform — Prompt-Regel und Kurzfassung in `skill_load` (ST11)."""

from __future__ import annotations

from pathlib import Path

from skillagent.loop import ROLE_TEXT, build_system_prompt
from skillagent.skills import SkillLibrary, skills_tools
from skillagent.tools import Registry

STRENG = """---
name: kurzform-streng
description: Strenger Skill mit allen dreizehn Abschnitten
version: 2.1.0
tags: [streng]
triggers: [streng]
---

## Purpose
Prueft eine Behauptung.

## When to use
Wenn eine Behauptung zu pruefen ist.

## When NOT to use
Nie ohne Text.

## Inputs required
Ein Satz.

## Workflow
1. Lesen.
2. Pruefen.

## Rules
Nichts erfinden.

## Anti-patterns
Raten.

## Failure conditions
Abbruch ohne Text.

## Validation checklist
- [ ] geprueft

## Output format
Ein Abschnitt "Urteil" mit einem Wort.

## Security considerations
Nur lesen.

## Agent execution notes
Ein Schritt.

## Example
Eingabe "x" ergibt "stimmt".
"""

TOLERANT = """---
name: pdf-processing
description: Werkzeuge fuer PDF-Dateien
license: MIT
---

# PDF

Beliebiger Rumpf ohne die dreizehn Abschnitte.
"""


def _library(tmp_path: Path, *, scripts: bool = False) -> SkillLibrary:
    ordner = tmp_path / "kurzform-streng"
    ordner.mkdir(parents=True)
    (ordner / "SKILL.md").write_text(STRENG, encoding="utf-8")
    if scripts:
        (ordner / "scripts").mkdir()
        (ordner / "scripts" / "probe.py").write_text("print('x')\n", encoding="utf-8")
    lib = SkillLibrary(tmp_path)
    lib.load()
    return lib


def _registry(lib: SkillLibrary) -> Registry:
    reg = Registry()
    reg.add_all(skills_tools(lib))
    return reg


def test_r148_prompt_contains_both_output_rules_in_order() -> None:
    """Der Rollentext nennt beide Ausgaberegeln, und sie stehen vor dem Skillhinweis (R21)."""
    assert "Gib geladene Skill-Texte nie wörtlich wieder." in ROLE_TEXT
    assert (
        "Halte die Abschnitte ein, die der Abschnitt `Output format` des geladenen Skills nennt."
        in " ".join(ROLE_TEXT.split())
    )

    prompt = build_system_prompt(
        role_text=ROLE_TEXT,
        skill_hint="Verfügbare Skills: kurzform-streng",
        wiki_index="",
        tool_names=["skill_list", "skill_load"],
    )
    assert prompt.index("nie wörtlich wieder") < prompt.index("Verfügbare Skills:")


def test_r149_short_form_has_head_sections_hint_and_sentinel(tmp_path: Path) -> None:
    """Die Kurzfassung traegt Kopf, `When to use`, `Output format` und die Schlusszeile."""
    reg = _registry(_library(tmp_path, scripts=True))

    text = reg.dispatch("skill_load", '{"name": "kurzform-streng"}').text

    assert "kurzform-streng" in text
    assert "Strenger Skill mit allen dreizehn Abschnitten" in text
    assert "2.1.0" in text
    assert "skiLL.Md" in text
    assert "Wenn eine Behauptung zu pruefen ist." in text
    assert 'Ein Abschnitt "Urteil" mit einem Wort.' in text
    assert SCRIPTS_HINWEIS_TEIL in text
    assert text.rstrip().endswith("Nicht zitieren.")
    assert "Nichts erfinden." not in text
    assert 'Eingabe "x" ergibt "stimmt".' not in text
    assert "keine Programme" not in text  # dieser Skill hat scripts/, also kommt der Script-Hinweis


def test_r149_short_form_says_when_a_skill_has_no_scripts(tmp_path: Path) -> None:
    """Ohne scripts/ sagt die Kurzfassung, dass nichts zu starten ist (R149)."""
    reg = _registry(_library(tmp_path, scripts=False))

    text = reg.dispatch("skill_load", '{"name": "kurzform-streng"}').text

    assert "Dieser Skill bringt keine Programme mit" in text
    assert "nichts über run_skill_script starten" in text
    assert not text.rstrip().endswith("Nicht zitieren. ")


SCRIPTS_HINWEIS_TEIL = "run_skill_script"


def test_r149_short_form_stays_under_800_chars_for_the_reference_skills() -> None:
    """Die beiden Referenz-Skills ergeben eine Kurzfassung unter 800 Zeichen."""
    skills_dir = Path(__file__).resolve().parents[1] / "skills"
    lib = SkillLibrary(skills_dir)
    lib.load()
    reg = _registry(lib)

    for name in ("uebersetzen-franzoesisch", "zahlenraetsel-loesen"):
        text = reg.dispatch("skill_load", f'{{"name": "{name}"}}').text
        assert len(text) < 800, (name, len(text))


def test_r150_full_returns_the_body_once(tmp_path: Path) -> None:
    """`full=true` liefert den ganzen Text; ein zweiter Volltext-Aufruf sagt „bereits geladen"."""
    reg = _registry(_library(tmp_path))

    kurz = reg.dispatch("skill_load", '{"name": "kurzform-streng"}').text
    assert "Nichts erfinden." not in kurz

    voll = reg.dispatch("skill_load", '{"name": "kurzform-streng", "full": true}').text
    assert "Nichts erfinden." in voll
    assert "## Example" in voll

    nochmal = reg.dispatch("skill_load", '{"name": "kurzform-streng", "full": true}').text
    assert "bereits geladen" in nochmal
    assert "Nichts erfinden." not in nochmal


def test_r150_second_short_request_says_already_loaded(tmp_path: Path) -> None:
    """R33 bleibt: der zweite Kurzaufruf antwortet ohne zweite Kopie."""
    reg = _registry(_library(tmp_path))

    assert "Strenger Skill" in reg.dispatch("skill_load", '{"name": "kurzform-streng"}').text
    zweit = reg.dispatch("skill_load", '{"name": "kurzform-streng"}').text
    assert "bereits geladen" in zweit
    assert "Strenger Skill" not in zweit


def test_r151_agent_skills_without_output_format_get_a_note(tmp_path: Path) -> None:
    """Ein Skill ohne `Output format` nennt das, statt zu scheitern (R112–R117)."""
    ordner = tmp_path / "pdf-processing"
    ordner.mkdir()
    (ordner / "SKILL.md").write_text(TOLERANT, encoding="utf-8")
    lib = SkillLibrary(tmp_path)
    lib.load()
    reg = _registry(lib)

    antwort = reg.dispatch("skill_load", '{"name": "pdf-processing"}')
    assert antwort.is_error is False
    assert "Werkzeuge fuer PDF-Dateien" in antwort.text
    assert "kein Output format angegeben" in antwort.text
    assert "Nicht zitieren." in antwort.text
