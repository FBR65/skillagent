"""Zählt die Tage bis zu einem Stichtag. Kein Netz, keine Uhrzeit."""

import datetime
import pathlib
import sys

ZIEL = pathlib.Path("/out")


def main(argv: list[str]) -> int:
    """Liest den Stichtag, schreibt `frist.txt` und nennt das Ergebnis."""
    if len(argv) != 1:
        print("Aufruf: frist.py YYYY-MM-DD", file=sys.stderr)
        return 2
    try:
        stichtag = datetime.date.fromisoformat(argv[0])
    except ValueError:
        print(f"Kein gültiges Datum: {argv[0]}", file=sys.stderr)
        return 2
    heute = datetime.date.today()
    tage = (stichtag - heute).days
    zeile = f"Stichtag: {stichtag.isoformat()}, Tage: {tage}"
    ZIEL.mkdir(exist_ok=True)
    (ZIEL / "frist.txt").write_text(zeile + "\n", encoding="utf-8")
    print(zeile)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
