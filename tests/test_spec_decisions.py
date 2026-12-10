"""Der Wächter gegen eigene Entscheidungen (GAUNTLET, §13; Skill `fresh-eyes-spec-review`).

Jede Zeile der Entscheidungstabelle muss eine Äußerung von Frank zitieren, eine Messung
nennen oder als meine Setzung mit offener Frage markiert sein. Der Wächter ist eine Kopie
aus der Skill; beide Fassungen müssen gleich bleiben.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJEKT = ROOT / "scripts" / "check_decisions.py"
SKILL = (
    Path.home()
    / ".hermes"
    / "skills"
    / "software-development"
    / "fresh-eyes-spec-review"
    / "scripts"
    / "check_decisions.py"
)


def test_every_decision_names_a_source() -> None:
    ergebnis = subprocess.run(
        [sys.executable, str(PROJEKT), str(ROOT / "SPEC.md")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ergebnis.returncode == 0, ergebnis.stdout + ergebnis.stderr
    assert "OK:" in ergebnis.stdout


def test_the_guard_reports_a_missing_source(tmp_path: Path) -> None:
    """Der Wächter muss eine Entscheidung ohne Beleg wirklich melden."""
    kopie = tmp_path / "SPEC.md"
    text = (ROOT / "SPEC.md").read_text(encoding="utf-8")
    zeilen = [
        "| E99 | 2026-12-10 | Eine Entscheidung ohne Beleg | §1 |"
        if zeile.startswith("| E1 |")
        else zeile
        for zeile in text.splitlines()
    ]
    kopie.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    ergebnis = subprocess.run(
        [sys.executable, str(PROJEKT), str(kopie)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ergebnis.returncode == 1
    assert "E99" in ergebnis.stdout


def test_project_copy_matches_the_skill_copy() -> None:
    """Projekt und Skill dürfen nicht auseinanderlaufen."""
    if not SKILL.exists():
        return  # anderes Gerät, Skill nicht installiert
    assert PROJEKT.read_text(encoding="utf-8") == SKILL.read_text(encoding="utf-8"), (
        f"scripts/check_decisions.py weicht von der Skill-Fassung ab: cp {SKILL} {PROJEKT}"
    )
