"""OST5 (O34–O36): Orchestrator und Arbeiter starten, fragen, beenden."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from skillagent.farm import FarmRegistry


@dataclass(frozen=True)
class Prozess:
    """Ein zu startender Teil des Verbunds."""

    rolle: str
    name: str
    befehl: tuple[str, ...]
    pid_datei: Path

    def pid(self) -> int | None:
        """PID aus der Datei, oder `None`."""
        if not self.pid_datei.exists():
            return None
        try:
            return int(self.pid_datei.read_text(encoding="utf-8").strip())
        except ValueError:
            return None

    def laeuft(self) -> bool:
        """Läuft der Prozess noch? Ein Zombie gilt als beendet."""
        pid = self.pid()
        if pid is None:
            return False
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        zustand = Path(f"/proc/{pid}/stat")
        try:
            felder = zustand.read_text(encoding="utf-8").split()
        except OSError:
            return False
        return not (len(felder) > 2 and felder[2] == "Z")


class FarmSupervisor:
    """Startet Orchestrator und Arbeiter, ohne doppelt zu starten (O34–O36)."""

    def __init__(
        self,
        registry: FarmRegistry,
        *,
        state_dir: Path | str,
        configs: dict[str, str] | None = None,
    ) -> None:
        """Merke Verzeichnis, Ablage und die Konfigurationsdateien der Arbeiter."""
        self.registry = registry
        self.state_dir = Path(state_dir)
        self.configs = configs or {}

    def _lauf_ordner(self) -> Path:
        ordner = self.state_dir / "prozesse"
        ordner.mkdir(parents=True, exist_ok=True)
        return ordner

    def plaene(self) -> list[Prozess]:
        """Orchestrator und je Arbeiter ein Prozess (O34)."""
        ordner = self._lauf_ordner()
        plaene = [
            Prozess(
                rolle="orchestrator",
                name="orchestrator",
                befehl=(
                    sys.executable,
                    "-m",
                    "skillagent",
                    "farm",
                    "serve",
                    "--registry",
                    str(self.registry_pfad),
                    "--state",
                    str(self.state_dir),
                ),
                pid_datei=ordner / "orchestrator.pid",
            )
        ]
        for worker in self.registry.workers:
            config = self.configs.get(worker.name)
            if config is None:
                continue  # ohne Konfiguration kein Arbeiterprozess; benannt in `status`
            plaene.append(
                Prozess(
                    rolle="arbeiter",
                    name=worker.name,
                    befehl=(sys.executable, "-m", "skillagent", "serve", "--config", config),
                    pid_datei=ordner / f"arbeiter-{worker.name}.pid",
                )
            )
        return plaene

    @property
    def registry_pfad(self) -> Path:
        """Pfad der `farm.toml`; wird von `start` gesetzt."""
        return getattr(self, "_registry_pfad", Path("farm.toml"))

    def starte(self, pfad: Path | str, *, dry_run: bool = False) -> list[dict[str, Any]]:
        """Start everything that is not running; a second call starts nothing twice (O34)."""
        self._registry_pfad = Path(pfad)
        berichte: list[dict[str, Any]] = []
        for plan in self.plaene():
            if plan.laeuft():
                berichte.append(
                    {
                        "rolle": plan.rolle,
                        "name": plan.name,
                        "zustand": "laeuft schon",
                        "pid": plan.pid(),
                    }
                )
                continue
            if dry_run:
                berichte.append(
                    {
                        "rolle": plan.rolle,
                        "name": plan.name,
                        "zustand": "geplant",
                        "befehl": " ".join(plan.befehl),
                    }
                )
                continue
            prozess = subprocess.Popen(  # noqa: S603 - eigener Aufruf
                list(plan.befehl),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            plan.pid_datei.write_text(str(prozess.pid), encoding="utf-8")
            berichte.append(
                {"rolle": plan.rolle, "name": plan.name, "zustand": "gestartet", "pid": prozess.pid}
            )
        for worker in self.registry.workers:
            if worker.name not in self.configs:
                berichte.append(
                    {"rolle": "arbeiter", "name": worker.name, "zustand": "keine Konfiguration"}
                )
        return berichte

    def stoppe(self, *, frist_s: float = 10.0) -> list[dict[str, Any]]:
        """Beende alle gestarteten Prozesse; Dateien bleiben liegen (O35)."""
        berichte: list[dict[str, Any]] = []
        for plan in self.plaene():
            pid = plan.pid()
            if pid is None or not plan.laeuft():
                if plan.pid_datei.exists():
                    plan.pid_datei.unlink()
                berichte.append(
                    {"rolle": plan.rolle, "name": plan.name, "zustand": "war nicht aktiv"}
                )
                continue
            try:
                os.killpg(pid, signal.SIGTERM)
            except OSError:
                os.kill(pid, signal.SIGTERM)
            ende = time.monotonic() + frist_s
            while time.monotonic() < ende and plan.laeuft():
                time.sleep(0.1)
            if plan.laeuft():
                try:
                    os.killpg(pid, signal.SIGKILL)
                except OSError:
                    os.kill(pid, signal.SIGKILL)
                berichte.append({"rolle": plan.rolle, "name": plan.name, "zustand": "hart beendet"})
            else:
                berichte.append({"rolle": plan.rolle, "name": plan.name, "zustand": "beendet"})
            if plan.pid_datei.exists():
                plan.pid_datei.unlink()
        return berichte

    def status(self, *, laeufe: int = 0) -> dict[str, Any]:
        """Zustand der Prozesse und Zahl der Läufe (O36)."""
        prozesse = [
            {"rolle": plan.rolle, "name": plan.name, "laeuft": plan.laeuft(), "pid": plan.pid()}
            for plan in self.plaene()
        ]
        return {"prozesse": prozesse, "laeufe": laeufe}

    def status_text(
        self, *, laeufe: int = 0, uebersicht: list[dict[str, Any]] | None = None
    ) -> str:
        """Derselbe Zustand als Tabelle für das Terminal (O36, O47)."""
        daten = self.status(laeufe=laeufe)
        zeilen = ["Rolle       Name          Zustand   PID"]
        for eintrag in daten["prozesse"]:
            zustand = "laeuft" if eintrag["laeuft"] else "steht"
            zeilen.append(
                f"{eintrag['rolle']:<11} {eintrag['name']:<13} {zustand:<9} {eintrag['pid'] or '-'}"
            )
        zeilen.append(f"Laeufe in der Ablage: {daten['laeufe']}")
        if uebersicht is not None:
            zeilen.append("")
            zeilen.extend(lauf_tabelle(uebersicht))
        return "\n".join(zeilen)


def lauf_tabelle(uebersicht: list[dict[str, Any]], *, grenze: int = 10) -> list[str]:
    """Tabelle der letzten Läufe mit Teilen und Stille (O47, O48)."""
    zeilen = ["Lauf         Alter   Zustand     Teile                       Dauer     Stille"]
    jetzt = time.time()
    for eintrag in uebersicht[:grenze]:
        alter = _dauer(jetzt - float(eintrag.get("start") or jetzt))
        if eintrag.get("haengt"):
            zustand = "haengt"
        elif eintrag.get("fertig"):
            zustand = "fertig"
        else:
            zustand = "laeuft"
        teile = eintrag.get("teile") or {}
        kurz = ", ".join(f"{name} {zahl}" for name, zahl in teile.items() if zahl) or "keine"
        stille = _dauer(float(eintrag.get("still_seit_s") or 0.0))
        zeilen.append(
            f"{eintrag['run_id']:<12} {alter:<7} {zustand:<11} {kurz[:26]:<27} "
            f"{int(eintrag.get('dauer_ms') or 0):>6} ms {stille:>8}"
        )
    if not uebersicht:
        zeilen.append("(keine Läufe in der Ablage)")
    return zeilen


def _dauer(sekunden: float) -> str:
    """Sekunden als kurzer Text: `12 s`, `4 min`, `2 h`."""
    if sekunden < 60:
        return f"{int(sekunden)} s"
    if sekunden < 3600:
        return f"{int(sekunden // 60)} min"
    return f"{int(sekunden // 3600)} h"


def zaehle_laeufe(state_dir: Path) -> int:
    """Zahl der Lauf-Ordner in der Ablage."""
    if not state_dir.exists():
        return 0
    return len([p for p in state_dir.iterdir() if p.is_dir() and p.name != "prozesse"])


def als_json(daten: Any) -> str:
    """Ausgabe als JSON, für Prüfungen."""
    return json.dumps(daten, ensure_ascii=False, indent=1)
