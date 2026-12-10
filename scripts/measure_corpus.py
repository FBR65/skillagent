"""Measure the real skiLL.Md corpus (R31, R30). Not part of the suite by default."""

from __future__ import annotations

import sys
from pathlib import Path

from skillagent.skills import SkillLibrary

root = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/speedy/.hermes/cache/scratch/skilmd")
library = SkillLibrary(root)
skills = library.load()
katalog = library.catalogue()

print(f"Skills geladen: {len(skills)}")
print(f"Warnungen: {len(library.warnings())}")
for warning in library.warnings():
    print(f"  - {warning}")
print(f"Laenge Katalog (Zeichen): {len(katalog)}")
print(f"Laenge Katalog (Zeilen): {len(katalog.splitlines())}")
print(f"Laengste Zeile: {max(len(z) for z in katalog.splitlines())}")
print(f"Anteil mit 13 Abschnitten: {sum(1 for s in skills if len(s.sections) >= 13)}/{len(skills)}")
print("Treffer fuer 'rest api':", library.hint("Wie entwerfe ich eine REST API?"))
print("Treffer fuer 'Massnahme':", library.hint("Massnahme zur Datenbankmigration"))
print("Erste Katalogzeile:", katalog.splitlines()[0][:150])
