"""Der Wächter gegen meine eigenen Entscheidungen (GAUNTLET, §13).

Jede Zeile der Entscheidungstabelle muss eine Äußerung von Frank zitieren, eine Messung
nennen oder als meine Setzung mit offener Frage markiert sein.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_every_decision_names_a_source() -> None:
    ergebnis = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "check_user_decisions.py")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ergebnis.returncode == 0, ergebnis.stdout + ergebnis.stderr
    assert "OK:" in ergebnis.stdout


def test_the_gate_reports_a_missing_source(tmp_path: Path) -> None:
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

    skript = tmp_path / "check.py"
    quelle = (ROOT / "scripts" / "check_user_decisions.py").read_text(encoding="utf-8")
    skript.write_text(
        quelle.replace(
            'Path(__file__).resolve().parents[1] / "SPEC.md"', f'Path("{kopie}")'
        ),
        encoding="utf-8",
    )
    ergebnis = subprocess.run(
        [sys.executable, str(skript)], capture_output=True, text=True, check=False
    )
    assert ergebnis.returncode == 1
    assert "E99" in ergebnis.stdout
