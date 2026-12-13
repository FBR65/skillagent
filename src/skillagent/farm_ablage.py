"""OST3 (O20–O22): Ablage je Auftrag und Aufbewahrung."""

from __future__ import annotations

import json
import shutil
import threading
import time
from pathlib import Path
from typing import Any


class LaufAblage:
    """Ein Ordner je Auftrag unter `<state_dir>/<run_id>/` (O20, O22)."""

    def __init__(self, state_dir: Path | str, *, keep_runs: int = 50) -> None:
        """Merke Ablage und Aufbewahrungsgrenze."""
        self.state_dir = Path(state_dir)
        self.keep_runs = keep_runs
        self._sperre = threading.Lock()

    def ordner(self, run_id: str) -> Path:
        """Ordner eines Laufs."""
        return self.state_dir / run_id

    def beginne(self, run_id: str, *, auftrag: str, depth: int) -> Path:
        """`auftrag.json` schreiben und den Ordner anlegen (O20)."""
        ziel = self.ordner(run_id)
        ziel.mkdir(parents=True, exist_ok=True)
        (ziel / "auftrag.json").write_text(
            json.dumps(
                {"run_id": run_id, "auftrag": auftrag, "depth": depth, "zeit": time.time()},
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )
        return ziel

    def teil(self, run_id: str, ergebnis: dict[str, Any]) -> None:
        """Eine Zeile in `teile.jsonl` anhängen, beim Abschluss des Teils (O20)."""
        ziel = self.ordner(run_id)
        ziel.mkdir(parents=True, exist_ok=True)
        with self._sperre, (ziel / "teile.jsonl").open("a", encoding="utf-8") as datei:
            datei.write(json.dumps(ergebnis, ensure_ascii=False) + "\n")

    def beende(self, run_id: str, ergebnis_text: str) -> None:
        """`ergebnis.md` schreiben, dann aufräumen (O20, O22)."""
        ziel = self.ordner(run_id)
        ziel.mkdir(parents=True, exist_ok=True)
        (ziel / "ergebnis.md").write_text(ergebnis_text + "\n", encoding="utf-8")
        self.aufraeumen()

    def aufraeumen(self) -> int:
        """Entferne die ältesten Läufe über `keep_runs`; liefere die Zahl (O22)."""
        laeufe = sorted(
            (p for p in self.state_dir.glob("*") if p.is_dir()),
            key=lambda p: (
                (p / "auftrag.json").stat().st_mtime
                if (p / "auftrag.json").exists()
                else p.stat().st_mtime
            ),
        )
        if len(laeufe) <= self.keep_runs:
            return 0
        weg = laeufe[: len(laeufe) - self.keep_runs]
        for ordner in weg:
            shutil.rmtree(ordner, ignore_errors=True)
        return len(weg)

    def laeufe(self) -> list[str]:
        """Kennungen der vorhandenen Läufe, ältester zuerst."""
        laeufe = sorted(
            (p for p in self.state_dir.glob("*") if p.is_dir()),
            key=lambda p: (
                (p / "auftrag.json").stat().st_mtime
                if (p / "auftrag.json").exists()
                else p.stat().st_mtime
            ),
        )
        return [p.name for p in laeufe]
