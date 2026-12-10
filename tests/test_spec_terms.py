"""Begriffe quer lesen: der Wächter gegen Widersprüche zwischen zwei Absätzen.

Entstanden, weil fünf Review-Runden je genau einen Blocker hatten und jeder eine Zeile war,
die eine andere Zeile ungültig machte. Das Skript liest alle Anforderungszeilen zu einem
Begriff gemeinsam und meldet, wenn dasselbe Literal einmal Fehler und einmal Erfolg ist.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKRIPT = ROOT / "scripts" / "check_terms.py"


def test_current_spec_has_no_term_conflicts() -> None:
    ergebnis = subprocess.run(
        [sys.executable, str(SKRIPT), str(ROOT / "SPEC.md"), "stream", "frist", "max_turns", "429"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ergebnis.returncode == 0, ergebnis.stdout
    assert "OK:" in ergebnis.stdout


def test_planted_conflict_is_reported(tmp_path: Path) -> None:
    """Ein eingebauter Widerspruch muss auffallen, sonst taugt der Wächter nicht."""
    probe = tmp_path / "SPEC.md"
    text = (ROOT / "SPEC.md").read_text(encoding="utf-8")
    zeilen = [
        zeile.replace("| R79 | Leere", "| R79 | `stream: true` → 422. Leere")
        if zeile.startswith("| R79 |")
        else zeile
        for zeile in text.splitlines()
    ]
    probe.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    ergebnis = subprocess.run(
        [sys.executable, str(SKRIPT), str(probe), "stream"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ergebnis.returncode == 1
    assert "WIDERSPRUCH" in ergebnis.stdout
    assert "R79" in ergebnis.stdout


def test_usage_without_terms() -> None:
    ergebnis = subprocess.run(
        [sys.executable, str(SKRIPT), str(ROOT / "SPEC.md")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ergebnis.returncode == 2


def test_every_named_key_exists_in_the_config_table() -> None:
    """Ein Schlüssel, den eine Anforderung nennt, muss in §5 definiert sein."""
    ergebnis = subprocess.run(
        [sys.executable, str(SKRIPT), str(ROOT / "SPEC.md"), "--keys"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ergebnis.returncode == 0, ergebnis.stdout
    assert "OK:" in ergebnis.stdout


def test_undefined_key_is_reported(tmp_path: Path) -> None:
    """Der Lauf aus Runde 7 nannte `api.max_queued_streams`; der Wächter muss das melden."""
    probe = tmp_path / "SPEC.md"
    text = (ROOT / "SPEC.md").read_text(encoding="utf-8")
    zeilen = [
        zeile.replace(
            "`api.max_queued_requests` wartende Anfragen (Strom und JSON, R110)",
            "`api.max_queued_streams` wartende Ströme",
        )
        if zeile.startswith("| R103 |")
        else zeile
        for zeile in text.splitlines()
    ]
    probe.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    ergebnis = subprocess.run(
        [sys.executable, str(SKRIPT), str(probe), "--keys"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ergebnis.returncode == 1
    assert "api.max_queued_streams" in ergebnis.stdout
