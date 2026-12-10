"""Prüft, ob jede Entscheidung im SPEC auf einer Äußerung des Nutzers beruht.

Aufruf: python3 check_decisions.py <pfad/zur/SPEC.md>

Eine Zeile der Entscheidungstabelle (E…) gilt nur als gedeckt, wenn sie
  (a) eine wörtliche Antwort des Nutzers in Anführungszeichen zitiert („…“), oder
  (b) ausdrücklich als Messung/Beleg markiert ist ("gemessen"), oder
  (c) als "meine Setzung" markiert ist UND eine offene Frage (D…) dazu existiert.

Sonst endet das Skript mit Code 1: die Entscheidung ist dann die eigene, nicht seine.
Hintergrund: eine selbst gesetzte Grenze, die im Vertrag als Entscheidung des Nutzers
steht, ist keine Doku-Schwäche, sondern eine erfundene Freigabe.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ZITAT = re.compile(r"„[^“”]{3,}“|„[^“”]{3,}\"")
MESSUNG = re.compile(r"gemessen|Messung")
SETZUNG = re.compile(r"meine Setzung")


def zeilen(text: str) -> list[str]:
    """Alle Zeilen der Entscheidungstabelle."""
    return [z for z in text.splitlines() if re.match(r"^\| E\d+ \|", z)]


def offene(text: str) -> list[str]:
    """Alle offenen Fragen (D-Zeilen)."""
    return [z for z in text.splitlines() if re.match(r"^\| D\d+ \|", z)]


def main(argv: list[str]) -> int:
    """Jede Entscheidung ohne Quelle melden."""
    pfad = Path(argv[1] if len(argv) > 1 else "SPEC.md")
    if not pfad.exists():
        print(f"FEHLER: {pfad} fehlt")
        return 1
    text = pfad.read_text(encoding="utf-8")
    entscheidungen = zeilen(text)
    if not entscheidungen:
        print("FEHLER: keine Entscheidungszeilen gefunden")
        return 1

    ungedeckt: list[str] = []
    for zeile in entscheidungen:
        kennung = zeile.split("|")[1].strip()
        setzung_mit_frage = SETZUNG.search(zeile) and offene(text)
        if ZITAT.search(zeile) or MESSUNG.search(zeile) or setzung_mit_frage:
            continue
        ungedeckt.append(f"{kennung}: keine Äußerung, keine Messung, keine offene Frage")

    print(f"Entscheidungen: {len(entscheidungen)}, offene Fragen: {len(offene(text))}")
    if ungedeckt:
        print("NICHT GEDECKT (eigene Entscheidung, nicht seine):")
        for eintrag in ungedeckt:
            print(f"  - {eintrag}")
        return 1
    print("OK: jede Entscheidung nennt eine Äußerung, eine Messung oder eine offene Frage")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
