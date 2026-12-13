"""OST1 (O01–O07): das Verzeichnis der Arbeiter lesen, prüfen und abfragen."""

from __future__ import annotations

import json
import threading
import time
import tomllib
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class FarmConfigError(Exception):
    """Die Datei `farm.toml` ist nicht brauchbar (O01–O05)."""


LOKAL = ("127.0.0.1", "localhost")
SCHEMATA = ("http", "https")
FRIST_S = 2.0
ZWISCHENSPEICHER_S = 60.0


@dataclass(frozen=True)
class Worker:
    """Ein Arbeiter aus dem Verzeichnis (O01)."""

    name: str
    url: str
    token: str
    skills: tuple[str, ...]
    allow_remote: bool = False
    description: str = ""


@dataclass(frozen=True)
class FarmSettings:
    """Grenzen aus `[farm]` in `farm.toml` (O09–O11, O14)."""

    max_workers: int = 8
    max_depth: int = 3
    max_parts: int = 8
    part_timeout_s: float = 120.0
    total_budget_s: float = 240.0
    keep_runs: int = 50
    state_dir: str = "./farm-state"
    still_seit_s: float = 300.0


@dataclass
class FarmRegistry:
    """Verzeichnis plus Erreichbarkeit mit Zwischenspeicher (O06, O07)."""

    workers: tuple[Worker, ...]
    max_workers: int = 8
    max_depth: int = 3
    settings: FarmSettings = field(default_factory=FarmSettings)
    _zwischenspeicher: dict[str, tuple[float, bool]] = field(default_factory=dict)
    _sperre: threading.Lock = field(default_factory=threading.Lock)

    def names(self) -> list[str]:
        """Namen in Dateireihenfolge."""
        return [w.name for w in self.workers]

    def get(self, name: str) -> Worker:
        """Ein Arbeiter nach Namen."""
        for w in self.workers:
            if w.name == name:
                return w
        raise KeyError(name)

    def erreichbar(self, worker: Worker, *, jetzt: float | None = None) -> bool:
        """Frage die Agent-Card ab, höchstens einmal je 60 s (O07)."""
        zeit = time.monotonic() if jetzt is None else jetzt
        with self._sperre:
            gemerkt = self._zwischenspeicher.get(worker.url)
            if gemerkt is not None and zeit - gemerkt[0] < ZWISCHENSPEICHER_S:
                return gemerkt[1]
        ok = _karte_erreichbar(worker.url)
        with self._sperre:
            self._zwischenspeicher[worker.url] = (zeit, ok)
        return ok

    def alle_erreichbar(self) -> dict[str, bool]:
        """Prüfe alle Arbeiter parallel; der Aufruf dauert höchstens `FRIST_S` (O07)."""
        ergebnis: dict[str, bool] = {}
        faeden = [
            threading.Thread(target=lambda w=w: ergebnis.__setitem__(w.name, self.erreichbar(w)))
            for w in self.workers
        ]
        for faden in faeden:
            faden.daemon = True
            faden.start()
        for faden in faeden:
            faden.join(FRIST_S + 0.5)
        for w in self.workers:
            ergebnis.setdefault(w.name, False)
        return ergebnis


def _karte_erreichbar(url: str) -> bool:
    """`GET <url>/.well-known/agent-card.json` mit 2 s Frist (O07)."""
    ziel = url.rstrip("/") + "/.well-known/agent-card.json"
    try:
        with urllib.request.urlopen(ziel, timeout=FRIST_S) as antwort:  # noqa: S310
            return bool(antwort.status == 200)
    except (urllib.error.URLError, OSError, ValueError):
        return False


def _pflicht(roh: dict[str, Any], feld: str, *, datei: Path, zeile: int) -> Any:
    """Pflichtfeld prüfen (O01)."""
    if feld not in roh:
        raise FarmConfigError(f"{datei}:{zeile}: Pflichtfeld {feld!r} fehlt")
    return roh[feld]


def lade_registry(pfad: Path | str) -> FarmRegistry:
    """Lies und prüfe `farm.toml` (O01–O05)."""
    datei = Path(pfad)
    if not datei.exists():
        raise FarmConfigError(f"{datei}: Datei fehlt")
    try:
        daten = tomllib.loads(datei.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise FarmConfigError(f"{datei}: kein gültiges TOML ({exc})") from exc

    farm = daten.get("farm", {})
    if not isinstance(farm, dict):
        raise FarmConfigError(f"{datei}: [farm] ist keine Tabelle")
    einstellungen = FarmSettings(
        max_workers=int(farm.get("max_workers", 8)),
        max_depth=int(farm.get("max_depth", 3)),
        max_parts=int(farm.get("max_parts", 8)),
        part_timeout_s=float(farm.get("part_timeout_s", 120)),
        total_budget_s=float(farm.get("total_budget_s", 240)),
        keep_runs=int(farm.get("keep_runs", 50)),
        still_seit_s=float(farm.get("still_seit_s", 300)),
        state_dir=str(farm.get("state_dir", "./farm-state")),
    )
    max_workers = einstellungen.max_workers
    max_depth = einstellungen.max_depth

    eintraege = daten.get("agent", [])
    if not isinstance(eintraege, list):
        raise FarmConfigError(f"{datei}: [[agent]] ist keine Liste von Tabellen")
    if len(eintraege) > max_workers:
        raise FarmConfigError(
            f"{datei}: {len(eintraege)} Arbeiter, erlaubt sind höchstens {max_workers} "
            f"(farm.max_workers)"
        )

    gesehen_name: dict[str, int] = {}
    gesehen_url: dict[str, int] = {}
    workers: list[Worker] = []
    for nummer, roh in enumerate(eintraege, start=1):
        if not isinstance(roh, dict):
            raise FarmConfigError(f"{datei}: Eintrag {nummer} ist keine Tabelle")
        name = str(_pflicht(roh, "name", datei=datei, zeile=nummer))
        url = str(_pflicht(roh, "url", datei=datei, zeile=nummer))
        token = str(_pflicht(roh, "token", datei=datei, zeile=nummer))
        skills = _pflicht(roh, "skills", datei=datei, zeile=nummer)
        if not isinstance(skills, list) or not skills:
            raise FarmConfigError(
                f"{datei}:{nummer}: Feld 'skills' muss eine nichtleere Liste sein"
            )
        allow_remote = bool(roh.get("allow_remote", False))

        schema = url.split("://", 1)[0].lower() if "://" in url else ""
        if schema not in SCHEMATA:
            raise FarmConfigError(
                f"{datei}:{nummer}: Schema {schema or '(keines)'!r} ist nicht erlaubt, "
                f"nur http und https"
            )
        ist_lokal = any(url.lower().startswith(f"{s}://{h}") for s in SCHEMATA for h in LOKAL)
        if not ist_lokal:
            if not allow_remote:
                raise FarmConfigError(
                    f"{datei}:{nummer}: {url} liegt nicht auf 127.0.0.1 oder localhost; "
                    f"für einen anderen Rechner fehlt 'allow_remote = true'"
                )
            if schema != "https":
                raise FarmConfigError(
                    f"{datei}:{nummer}: allow_remote verlangt https, {url} ist http "
                    f"(der A2A-Token läge im Klartext im Netz)"
                )

        if name in gesehen_name:
            raise FarmConfigError(
                f"{datei}: Name {name!r} steht doppelt (Eintrag {gesehen_name[name]} und {nummer})"
            )
        if url in gesehen_url:
            raise FarmConfigError(
                f"{datei}: URL {url} steht doppelt (Eintrag {gesehen_url[url]} und {nummer})"
            )
        gesehen_name[name] = nummer
        gesehen_url[url] = nummer
        workers.append(
            Worker(
                name=name,
                url=url,
                token=token,
                skills=tuple(str(s) for s in skills),
                allow_remote=allow_remote,
                description=str(roh.get("description", "")),
            )
        )
    return FarmRegistry(
        workers=tuple(workers),
        max_workers=max_workers,
        max_depth=max_depth,
        settings=einstellungen,
    )


def farm_agents_text(registry: FarmRegistry) -> str:
    """Ausgabe von `farm_agents` je Arbeiter: genau vier Felder, nie der Token (O06)."""
    if not registry.workers:
        return "Keine Arbeiter im Verzeichnis."
    erreichbar = registry.alle_erreichbar()
    zeilen = [
        f"{w.name} — {w.url} — skills: {', '.join(w.skills)} — "
        f"erreichbar: {'ja' if erreichbar.get(w.name) else 'nein'}"
        for w in registry.workers
    ]
    return "\n".join(zeilen)


def farm_tools(registry: FarmRegistry) -> list[Any]:
    """Die Werkzeuge des Orchestrators: `farm_agents` und `farm_dispatch` (O06, O32, O33)."""
    from skillagent.tools import tool

    def farm_agents() -> str:
        """Listet die Arbeiter im Verzeichnis mit Adresse, Fähigkeiten und Erreichbarkeit."""
        return farm_agents_text(registry)

    def farm_dispatch(teile: str = "") -> str:
        """Verteilt Teile an die Arbeiter der Farm und liefert das zusammengesetzte Ergebnis.

        `teile` hat eine Zeile je Teil: `agent | Auftragstext`. Alle Teile in einem Aufruf.
        """
        import uuid as _uuid

        from skillagent.farm_ablage import LaufAblage
        from skillagent.farm_dispatch import FarmDispatchError, baue_verteiler, zusammensetzen

        liste = _teile_lesen(teile, registry.names())
        if isinstance(liste, str):
            return liste
        auftrag = "\n".join(t.auftrag for t in liste)
        ablage = LaufAblage(registry.settings.state_dir, keep_runs=registry.settings.keep_runs)
        verteiler, warnungen = baue_verteiler(registry)
        verteiler.ablage = ablage
        run_id = _uuid.uuid4().hex[:12]
        ablage.beginne(run_id, auftrag=auftrag, depth=0)
        from skillagent.farm_context import setze_letzten_lauf

        setze_letzten_lauf(run_id)
        try:
            ergebnis = verteiler.dispatch(liste, run_id=run_id, auftrag=auftrag)
        except FarmDispatchError as fehler:
            return f"Fehler: {fehler}"
        ergebnis_text = "\n\n".join(
            str(t.get("text") or "") for t in ergebnis["teile"] if t.get("status") == "ok"
        )
        text = zusammensetzen(auftrag, ergebnis, ergebnis_text)
        verteiler.beende(run_id, text)
        if warnungen:
            text += "\n\nWarnung: " + "; ".join(warnungen)
        return f"Lauf {run_id}\n\n" + text

    return [tool()(farm_agents), tool()(farm_dispatch)]


def _teile_lesen(teile: str, bekannt: list[str]) -> list[Any] | str:
    """Lies Teile aus Zeilen `agent | Auftragstext` (JSON-Liste wird weiter unterstützt)."""
    from skillagent.farm_dispatch import Teil

    roh = (teile or "").strip()
    if not roh:
        return "Fehler: 'teile' ist leer. Erwartet wird eine Zeile je Teil: `agent | Auftragstext`."
    liste: list[Teil] = []
    if roh.startswith("[") or roh.startswith("{"):
        try:
            daten = json.loads(roh)
        except json.JSONDecodeError as fehler:
            return (
                f"Fehler: 'teile' ist kein gültiges JSON ({fehler}). Erwartet wird eine Zeile je "
                f"Teil: `agent | Auftragstext`."
            )
        if isinstance(daten, dict):
            daten = daten.get("teile", [])
        if isinstance(daten, str):
            daten = [daten]
        if not isinstance(daten, list):
            daten = []
        for eintrag in daten:
            if isinstance(eintrag, dict) and "agent" in eintrag and "auftrag" in eintrag:
                liste.append(
                    Teil(
                        agent=str(eintrag["agent"]),
                        auftrag=str(eintrag["auftrag"]),
                        seq=len(liste) + 1,
                    )
                )
    else:
        for zeile in roh.splitlines():
            if not zeile.strip():
                continue
            name, trenner, text = zeile.partition("|")
            if not trenner:
                # zweite erlaubte Form: `agent: Auftragstext`, wenn der Name bekannt ist
                kopf, doppelpunkt, rest = zeile.partition(":")
                if doppelpunkt and " " not in kopf.strip() and kopf.strip() in bekannt:
                    liste.append(Teil(agent=kopf.strip(), auftrag=rest.strip(), seq=len(liste) + 1))
                    continue
                return (
                    "Fehler: Zeile ohne Trenner. Jede Zeile hat die Form "
                    "`agent | Auftragstext`, zum Beispiel `uebersetzer | Übersetze: …`."
                )
            if not text.strip():
                return f"Fehler: Zeile für {name.strip()!r} hat keinen Auftragstext."
            liste.append(Teil(agent=name.strip(), auftrag=text.strip(), seq=len(liste) + 1))
    if not liste:
        return "Fehler: kein Teil erkannt. Jede Zeile hat die Form `agent | Auftragstext`."
    return liste


def farm_agents_json(registry: FarmRegistry) -> str:
    """Dieselbe Ausgabe als JSON, für Tests und Programme (O06)."""
    erreichbar = registry.alle_erreichbar()
    daten = [
        {
            "name": w.name,
            "url": w.url,
            "skills": list(w.skills),
            "erreichbar": "ja" if erreichbar.get(w.name) else "nein",
        }
        for w in registry.workers
    ]
    return json.dumps(daten, ensure_ascii=False)
