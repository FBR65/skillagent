"""Lädt die Umgebung aus ~/.hermes/.env und startet den Agenten.

Werte werden nur in die Umgebung gelegt, nie ausgegeben (N5).
"""

import os
import pathlib
import sys

PFAD = pathlib.Path.home() / ".hermes" / ".env"
geladen = 0
for zeile in PFAD.read_text(encoding="utf-8").splitlines():
    zeile = zeile.strip()
    if not zeile or zeile.startswith("#") or "=" not in zeile:
        continue
    name, wert = zeile.split("=", 1)
    name = name.strip().removeprefix("export ").strip()
    wert = wert.strip().strip('"').strip("'")
    if name and wert:
        os.environ.setdefault(name, wert)
        geladen += 1
print(f"{geladen} Variablen geladen", file=sys.stderr)

from skillagent.cli import main  # noqa: E402

raise SystemExit(main(sys.argv[1:]))
