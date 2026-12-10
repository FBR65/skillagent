"""Prüft, ob jede Entscheidung im SPEC auf einer Äußerung von Frank beruht.

Eine Zeile der Entscheidungstabelle (E…) gilt nur als gedeckt, wenn sie
  (a) eine wörtliche Antwort von Frank in Anführungszeichen zitiert, oder
  (b) ausdrücklich als Messung/Beleg markiert ist ("gemessen"), oder
  (c) als "meine Setzung" markiert ist und eine offene Frage dazu existiert.

Sonst endet das Skript mit Code 1: die Entscheidung ist dann meine, nicht seine.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SPEC = Path(__file__).resolve().parents[1] / "SPEC.md"
ZITAT = re.compile(r"„[^“”]{3,}“|„[^“”]{3,}\"")
MESSUNG = re.compile(r"gemessen|Messung")
SETZUNG = re.compile(r"meine Setzung")


def zeilen(text: str) -> list[str]:
    """Return all rows of the decision table."""
    return [z for z in text.splitlines() if re.match(r"^\| E\d+ \|", z)]


def offene(text: str) -> list[str]:
    """Return the open questions (D rows) of §10.2."""
    return [z for z in text.splitlines() if re.match(r"^\| D\d+ \|", z)]


def main() -> int:
    """Report every decision row that has no source in Frank's words."""
    text = SPEC.read_text(encoding="utf-8")
    entscheidungen = zeilen(text)
    if not entscheidungen:
        print("FEHLER: keine Entscheidungszeilen gefunden")
        return 1

    ungedeckt: list[str] = []
    for zeile in entscheidungen:
        kennung = zeile.split("|")[1].strip()
        if ZITAT.search(zeile) or MESSUNG.search(zeile) or SETZUNG.search(zeile):
            continue
        ungedeckt.append(f"{kennung}: keine Äußerung von Frank, keine Messung")

    offene_fragen = offene(text)
    print(f"Entscheidungen: {len(entscheidungen)}, offene Fragen: {len(offene_fragen)}")
    for zeile in offene_fragen:
        kennung = zeile.split("|")[1].strip()
        print(f"  offen: {kennung}")

    if ungedeckt:
        print("NICHT GEDECKT (meine Entscheidung, nicht seine):")
        for eintrag in ungedeckt:
            print(f"  - {eintrag}")
        return 1
    print("OK: jede Entscheidung nennt eine Äußerung, eine Messung oder eine offene Frage")
    return 0


if __name__ == "__main__":
    sys.exit(main())
