"""Misst eine Antwort aus einem Sitzungs-JSONL gegen die Abschnitte aus `Output format`.

Aufruf: uv run python scripts/measure_answer.py <session.jsonl>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

SCHNITTE = {
    "uebersetzen-franzoesisch": ["Übersetzung", "Wortlaut"],
    "zahlenraetsel-loesen": ["Bedingungen", "Probe", "Lösung"],
}


def letzte_antwort(pfad: Path) -> str:
    """Letzte Assistenten-Antwort ohne Werkzeugaufrufe."""
    antwort = ""
    for zeile in pfad.read_text(encoding="utf-8").splitlines():
        if not zeile.strip():
            continue
        eintrag = json.loads(zeile)
        if eintrag.get("role") == "assistant" and not eintrag.get("tool_calls"):
            antwort = eintrag.get("content") or ""
    return antwort


def abschnitt_da(antwort: str, titel: str) -> bool:
    """Steht der Titel als eigene Ueberschrift da, nicht nur als Wort im Satz?"""
    for zeile in antwort.splitlines():
        roh = zeile.strip().strip("*_# ").rstrip(":").strip()
        if roh.casefold() == titel.casefold():
            return True
        if roh.startswith(titel) and roh.endswith(":") and len(roh) <= len(titel) + 1:
            return True
    return False


def main() -> int:
    """Gib Laenge und Abschnittsbilanz einer Sitzung aus."""
    if len(sys.argv) != 2:
        print("Aufruf: measure_answer.py <session.jsonl>")
        return 2
    pfad = Path(sys.argv[1])
    antwort = letzte_antwort(pfad)
    print(f"Datei: {pfad}")
    print(f"Antwortlaenge: {len(antwort)} Zeichen")
    for skill, titel_liste in SCHNITTE.items():
        for titel in titel_liste:
            print(f"  {skill}/{titel}: {'ja' if abschnitt_da(antwort, titel) else 'NEIN'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
