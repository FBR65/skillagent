"""Liest alle Anforderungszeilen zu einem Begriff gemeinsam und meldet echte Widersprüche.

Aufruf: python3 check_terms.py SPEC.md stream frist max_turns

Hintergrund: eine Änderung in §6.14 kann eine Zeile in §6.13 ungültig machen. Wer nur die
geänderte Zeile liest, sieht das nicht; der Widerspruch fällt erst im Review auf.

Regel: geprüft wird je **wörtlichem Literal** (Rückticks, z. B. `stream: true`). Ein
Widerspruch liegt vor, wenn dasselbe Literal in einer Anforderungszeile mit einem
Fehlercode (4xx/5xx) und in einer anderen mit 200 oder `text/event-stream` steht.
Verlaufszeilen, Konfigurationszeilen und Zeilen mit ausdrücklicher Verneinung
(„keine Fehler", „Endzustand") zählen nicht als Fehlerseite.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SCHLUESSEL = re.compile(r"`((?:api|a2a)\.[a-z_]+)`")
SCHLUESSEL_ZEILE = re.compile(r"^\| `((?:api|a2a)\.[a-z_]+)` \|")
ID_ZEILE = re.compile(r"^\| ([A-Z]{1,3}\d+) \|")
LITERAL = re.compile(r"`([^`]+)`")
CODE_FEHLER = re.compile(r"→ ?([45]\d\d)")
CODE_OK = re.compile(r"→ ?200|text/event-stream")
VERNEINT = re.compile(r"keine Fehler|kein Fehler|nicht als Fehler|Endzust|kein Fehler mehr")
PRUEFBAR = frozenset({"R", "N", "NZ", "E", "ALT", "RIS", "D"})


def art(kennung: str) -> str:
    """Präfix der ID (R, N, NZ …)."""
    return re.match(r"[A-Z]+", kennung).group(0) if re.match(r"[A-Z]+", kennung) else ""


def zeilen(text: str) -> list[tuple[str, str]]:
    """Alle Tabellenzeilen mit ID, die eine Anforderung oder Regel sind."""
    ergebnis: list[tuple[str, str]] = []
    for zeile in text.splitlines():
        treffer = ID_ZEILE.match(zeile)
        if treffer and art(treffer.group(1)) in PRUEFBAR:
            ergebnis.append((treffer.group(1), zeile))
    return ergebnis


def schluessel_pruefen(text: str) -> list[str]:
    """Jeder in einer Anforderung genannte `api.*`/`a2a.*`-Schlüssel muss in §5 stehen."""
    definiert = {
        treffer.group(1)
        for zeile in text.splitlines()
        if (treffer := SCHLUESSEL_ZEILE.match(zeile))
    }
    fehlend: list[str] = []
    for kid, zeile in zeilen(text):
        if kid.startswith("ALT"):
            continue  # Alternativen nennen abgelehnte Schlüssel
        for name in SCHLUESSEL.findall(zeile):
            if name not in definiert:
                fehlend.append(f"{kid}: `{name}` fehlt in der Konfiguration (§5)")
    return sorted(set(fehlend))


def main(argv: list[str]) -> int:
    """Begriffe quer lesen; echter Widerspruch → Exitcode 1."""
    if len(argv) < 3:
        print("Aufruf: check_terms.py <SPEC.md> <begriff> [<begriff> …] | --keys")
        return 2
    pfad = Path(argv[1])
    if not pfad.exists():
        print(f"FEHLER: {pfad} fehlt")
        return 1
    text = pfad.read_text(encoding="utf-8")
    alle = zeilen(text)

    if argv[2] == "--keys":
        fehlend = schluessel_pruefen(text)
        for eintrag in fehlend:
            print(f"  {eintrag}")
        if fehlend:
            print(f"\n{len(fehlend)} Schlüssel ohne Definition in §5")
            return 1
        print("OK: jeder genannte Schlüssel steht in der Konfiguration")
        return 0

    konflikte: list[str] = []
    for begriff in argv[2:]:
        funde = [
            (kid, zeile)
            for kid, zeile in alle
            if re.search(re.escape(begriff), zeile, re.IGNORECASE)
        ]
        print(f"\n=== {begriff}: {len(funde)} Anforderungs-/Regelzeilen ===")
        for kid, zeile in funde:
            print(f"  {kid:>5}  {zeile[:140]}")

        # Literale sammeln: nur Zeilen mit Fehlercode und Zeilen mit Erfolgscode vergleichen
        fehler: dict[str, list[str]] = {}
        erfolg: dict[str, list[str]] = {}
        for kid, zeile in funde:
            literale = [f"`{lit}`" for lit in LITERAL.findall(zeile)]
            literale = [lit for lit in literale if begriff.lower() in lit.lower()]
            if not literale:
                literale = [begriff]
            if VERNEINT.search(zeile):
                for lit in literale:
                    erfolg.setdefault(lit, []).append(kid)
                continue
            if CODE_FEHLER.search(zeile):
                for lit in literale:
                    fehler.setdefault(lit, []).append(kid)
            if CODE_OK.search(zeile):
                for lit in literale:
                    erfolg.setdefault(lit, []).append(kid)

        for lit in sorted(set(fehler) & set(erfolg)):
            konflikte.append(
                f"{lit}: Fehlercode in {fehler[lit]}, Erfolg/Strom in {erfolg[lit]}"
            )

    if konflikte:
        print("\nWIDERSPRUCH:")
        for eintrag in konflikte:
            print(f"  - {eintrag}")
        return 1
    print("\nOK: kein Literal wird gleichzeitig als Fehler und als Erfolg geführt")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
