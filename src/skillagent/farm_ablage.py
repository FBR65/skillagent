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

    def uebersicht(
        self, *, still_seit_s: float = 300.0, jetzt: float | None = None
    ) -> list[dict[str, Any]]:
        """Übersicht aller Läufe für Anzeige und Schnittstelle (O46, O48)."""
        zeit = time.time() if jetzt is None else jetzt
        daten: list[dict[str, Any]] = []
        for ordner in self._ordner_nach_zeit():
            eintrag = self._eintrag(ordner, zeit=zeit, still_seit_s=still_seit_s)
            if eintrag is not None:
                daten.append(eintrag)
        daten.sort(key=lambda e: e["start"], reverse=True)
        return daten

    def _ordner_nach_zeit(self) -> list[Path]:
        """Lauf-Ordner, ältester zuerst."""
        if not self.state_dir.exists():
            return []
        ordner = [p for p in self.state_dir.iterdir() if p.is_dir() and p.name != "prozesse"]
        return sorted(ordner, key=lambda p: p.stat().st_mtime)

    def _eintrag(self, ordner: Path, *, zeit: float, still_seit_s: float) -> dict[str, Any] | None:
        """Ein Lauf als Datensatz (O46)."""
        auftrag_pfad = ordner / "auftrag.json"
        if not auftrag_pfad.exists():
            return None
        try:
            kopf = json.loads(auftrag_pfad.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        zeilen: list[dict[str, Any]] = []
        teile_pfad = ordner / "teile.jsonl"
        if teile_pfad.exists():
            try:
                roh = teile_pfad.read_text(encoding="utf-8").splitlines()
                zeilen = [json.loads(z) for z in roh if z.strip()]
            except (OSError, json.JSONDecodeError):
                zeilen = []
        from skillagent.farm_dispatch import STATUS

        zaehlung: dict[str, int] = {name: 0 for name in STATUS}
        for zeile in zeilen:
            zustand = str(zeile.get("status") or "fehler")
            zaehlung[zustand] = zaehlung.get(zustand, 0) + 1
        fertig = (ordner / "ergebnis.md").exists()
        juengste = max(
            (p.stat().st_mtime for p in ordner.iterdir() if p.is_file()),
            default=ordner.stat().st_mtime,
        )
        stille = max(0.0, zeit - juengste)
        return {
            "run_id": ordner.name,
            "auftrag": str(kopf.get("auftrag") or "")[:120],
            "depth": int(kopf.get("depth") or 0),
            "start": float(kopf.get("zeit") or juengste),
            "teile": zaehlung,
            "anzahl": len(zeilen),
            "dauer_ms": max((int(z.get("ms") or 0) for z in zeilen), default=0),
            "fertig": fertig,
            "still_seit_s": round(stille, 1),
            "haengt": bool(not fertig and stille > still_seit_s),
        }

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
