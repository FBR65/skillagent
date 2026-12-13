"""OST2 (O08–O19): Teile verteilen, Fristen, Ausfallregel, Marker, Ergebnisvertrag."""

from __future__ import annotations

import json
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from skillagent.farm import FarmRegistry
from skillagent.farm_ablage import LaufAblage

MARKER = re.compile(r"^\[farm:run=([0-9a-f]{12});depth=(\d+);seq=(\d+)(;nf=1)?\]$")
STATUS = ("ok", "format_fehlt", "nicht erreichbar", "zeitueberschreitung", "fehler")


class FarmDispatchError(Exception):
    """Ein Aufruf ist unzulässig (O08, O14)."""


@dataclass(frozen=True)
class Teil:
    """Ein Teil des Auftrags (O08)."""

    agent: str
    auftrag: str
    seq: int = 0


@dataclass
class TeilErgebnis:
    """Ergebnis eines Teils (O13)."""

    agent: str
    status: str
    text: str = ""
    ms: int = 0
    nachforderungen: int = 0
    fehlende: list[str] = field(default_factory=list)
    url: str = ""
    ohne_pruefung: bool = False

    def als_dict(self) -> dict[str, Any]:
        """Form für `teile.jsonl` und das Gesamtergebnis."""
        return {
            "agent": self.agent,
            "status": self.status,
            "text": self.text,
            "ms": self.ms,
            "nachforderungen": self.nachforderungen,
            "fehlende": self.fehlende,
            "url": self.url,
            "ohne_pruefung": self.ohne_pruefung,
        }


def baue_marker(run_id: str, depth: int, seq: int, *, nachforderung: bool = False) -> str:
    """Die Markerzeile, die `farm_dispatch` vor den Auftragstext setzt (O16, O15)."""
    zusatz = ";nf=1" if nachforderung else ""
    return f"[farm:run={run_id};depth={depth};seq={seq}{zusatz}]"


def ist_nachforderung(text: str) -> bool:
    """Prüfe, ob die Markerzeile die Kennzeichnung `nf=1` trägt (O15)."""
    kopf = text.split("\n", 1)[0].strip()
    treffer = MARKER.match(kopf)
    return bool(treffer and treffer.group(4))


def lies_marker(text: str) -> tuple[tuple[str, int, int] | None, str, str | None]:
    """Zerlege `[farm:…]`-Zeile, Text und Fehlergrund (O16)."""
    zeilen = text.split("\n", 1)
    kopf = zeilen[0].strip()
    rest = zeilen[1] if len(zeilen) > 1 else ""
    if not kopf.startswith("[farm:"):
        return None, text, None
    treffer = MARKER.match(kopf)
    if treffer is None:
        return None, rest, f"Marker unbrauchbar: {kopf!r}"
    return (treffer.group(1), int(treffer.group(2)), int(treffer.group(3))), rest, None


class RunStore:
    """Wiederholungssperre je (run_id, seq) mit gespeichertem Ergebnis (O15)."""

    def __init__(self, pfad: Path, *, keep_s: float = 604800.0) -> None:
        """Merke Pfad und Haltbarkeit."""
        self.pfad = pfad
        self.keep_s = keep_s

    def _zeilen(self) -> list[dict[str, Any]]:
        if not self.pfad.exists():
            return []
        roh = self.pfad.read_text(encoding="utf-8").splitlines()
        return [json.loads(z) for z in roh if z.strip()]

    def _schreibe(self, zeilen: list[dict[str, Any]]) -> None:
        self.pfad.parent.mkdir(parents=True, exist_ok=True)
        inhalt = "".join(json.dumps(z, ensure_ascii=False) + "\n" for z in zeilen)
        self.pfad.write_text(inhalt, encoding="utf-8")

    def hole(self, run_id: str, seq: int) -> dict[str, Any] | None:
        """Eintrag zu einem Paar, oder `None`."""
        schluessel = f"{run_id}:{seq}"
        for eintrag in self._zeilen():
            if eintrag.get("paar") == schluessel:
                return eintrag
        return None

    def schon_bearbeitet(self, run_id: str, seq: int) -> bool:
        """Prüfe, ob das Paar in der Datei steht."""
        return self.hole(run_id, seq) is not None

    def merke(self, run_id: str, seq: int, *, ergebnis: str | None = None) -> None:
        """Trage das Paar beim Empfang ein; `ergebnis` bleibt zunächst leer (O15)."""
        paare = [z for z in self._zeilen() if z.get("paar") != f"{run_id}:{seq}"]
        paare.append({"paar": f"{run_id}:{seq}", "zeit": time.time(), "ergebnis": ergebnis})
        self._schreibe(paare)

    def setze_ergebnis(self, run_id: str, seq: int, ergebnis: str) -> None:
        """Ergänze das Ergebnis nach dem Lauf (O15)."""
        zeilen = self._zeilen()
        for eintrag in zeilen:
            if eintrag.get("paar") == f"{run_id}:{seq}":
                eintrag["ergebnis"] = ergebnis
                break
        else:
            zeilen.append({"paar": f"{run_id}:{seq}", "zeit": time.time(), "ergebnis": ergebnis})
        self._schreibe(zeilen)

    def saeubere(self) -> int:
        """Entferne Einträge älter als `keep_s`; liefere die Zahl (O15)."""
        grenze = time.time() - self.keep_s
        zeilen = self._zeilen()
        rest = [z for z in zeilen if float(z.get("zeit", 0)) >= grenze]
        if len(rest) != len(zeilen):
            self._schreibe(rest)
        return len(zeilen) - len(rest)

    def kuerze(self, grenze: int) -> int:
        """Entferne die ältesten Einträge über eine Zahl; liefere die Zahl (Betreibermaß)."""
        zeilen = self._zeilen()
        if len(zeilen) <= grenze:
            return 0
        self._schreibe(zeilen[-grenze:])
        return len(zeilen) - grenze


class FarmDispatcher:
    """Verteilt Teile parallel, hält Fristen und prüft die Ergebnisse (O08–O19)."""

    def __init__(
        self,
        registry: FarmRegistry,
        *,
        part_timeout_s: float = 120.0,
        total_budget_s: float = 240.0,
        max_parts: int = 8,
        abschnitte: Callable[[str], list[str]] | None = None,
        sender: Callable[[str, str, float], str] | None = None,
        ablage: LaufAblage | None = None,
        on_teil: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        """Nimm Verzeichnis, Grenzen und die beiden austauschbaren Teile."""
        self.registry = registry
        self.part_timeout_s = part_timeout_s
        self.total_budget_s = total_budget_s
        self.max_parts = max_parts
        self.abschnitte = abschnitte
        self.sender = sender or _standard_sender(registry)
        self.ablage = ablage
        self.on_teil = on_teil

    def dispatch(
        self, teile: list[Teil], *, run_id: str, depth: int = 0, auftrag: str = ""
    ) -> dict[str, Any]:
        """Dispatch all parts in parallel and keep every deadline (O08–O14)."""
        if len(teile) > self.max_parts:
            raise FarmDispatchError(f"{len(teile)} Teile, erlaubt sind höchstens {self.max_parts}")
        if depth >= self.registry.max_depth:
            raise FarmDispatchError(
                f"Tiefe {depth} erreicht die Grenze {self.registry.max_depth}; kein Aufruf"
            )
        bekannt = ", ".join(self.registry.names()) or "keine"
        for teil in teile:
            if teil.agent not in self.registry.names():
                raise FarmDispatchError(f"Unbekannter Arbeiter {teil.agent!r}. Bekannt: {bekannt}")
            marker, _, _ = lies_marker(teil.auftrag)
            if marker is not None or teil.auftrag.lstrip().startswith("[farm:"):
                raise FarmDispatchError(
                    "Der Auftragstext eines Teils darf keine Markerzeile enthalten; "
                    "diese setzt farm_dispatch selbst (O16)"
                )

        if self.ablage is not None:
            self.ablage.beginne(
                run_id, auftrag=auftrag or "\n".join(t.auftrag for t in teile), depth=depth
            )
        ergebnisse: dict[int, TeilErgebnis] = {}
        faeden: list[threading.Thread] = []
        start = time.monotonic()
        for nummer, teil in enumerate(teile):
            faden = threading.Thread(
                target=self._arbeite,
                args=(nummer, teil, run_id, depth, ergebnisse),
                daemon=True,
            )
            faeden.append(faden)
            faden.start()

        frist = start + self.total_budget_s
        for faden in faeden:
            faden.join(max(0.0, frist - time.monotonic()))

        fertig: list[TeilErgebnis] = []
        for nummer, teil in enumerate(teile):
            ergebnis = ergebnisse.get(nummer)
            if ergebnis is None:
                ergebnis = TeilErgebnis(
                    agent=teil.agent, status="zeitueberschreitung", url=self._url(teil.agent)
                )
            fertig.append(ergebnis)
        return {
            "run_id": run_id,
            "depth": depth,
            "budget": time.monotonic() >= frist,
            "dauer_ms": int((time.monotonic() - start) * 1000),
            "teile": [e.als_dict() for e in fertig],
        }

    def _melde(self, run_id: str, ergebnis: TeilErgebnis) -> None:
        """Teil-Ergebnis ablegen und melden (O20, O41)."""
        if self.ablage is not None:
            self.ablage.teil(run_id, ergebnis.als_dict())
        if self.on_teil is not None:
            self.on_teil(ergebnis.als_dict())

    def beende(self, run_id: str, ergebnis_text: str) -> None:
        """Schreibe `ergebnis.md` und räume ältere Läufe ab (O20, O22)."""
        if self.ablage is not None:
            self.ablage.beende(run_id, ergebnis_text)

    def _url(self, name: str) -> str:
        try:
            return self.registry.get(name).url
        except KeyError:
            return ""

    def _arbeite(
        self,
        nummer: int,
        teil: Teil,
        run_id: str,
        depth: int,
        ziel: dict[int, TeilErgebnis],
    ) -> None:
        """Ein Teil in seinem Faden (O09, O12, O17, O18)."""
        beginn = time.monotonic()
        url = self._url(teil.agent)
        seq = teil.seq or nummer + 1
        text = f"{baue_marker(run_id, depth + 1, seq)}\n{teil.auftrag}"
        try:
            antwort = self.sender(url, text, self.part_timeout_s)
        except Exception as fehler:  # noqa: BLE001 - jeder Ausfall wird zu einem Status
            grund = str(fehler)
            status = "nicht erreichbar" if "erreichbar" in grund.lower() else "fehler"
            abgebrochen = TeilErgebnis(
                agent=teil.agent,
                status=status,
                text=grund,
                ms=int((time.monotonic() - beginn) * 1000),
                url=url,
            )
            ziel[nummer] = abgebrochen
            self._melde(run_id, abgebrochen)
            return

        nachforderungen = 0
        ohne_pruefung = self._ohne_pruefung(teil.agent)
        fehlende = [] if ohne_pruefung else self._fehlende(teil.agent, antwort)
        if fehlende and self.abschnitte is not None:
            nachforderungen = 1
            nachtext = (
                f"{baue_marker(run_id, depth + 1, seq, nachforderung=True)}\n"
                f"Deine Antwort enthält die Abschnitte {', '.join(fehlende)} nicht. "
                f"Antworte erneut und führe jeden dieser Abschnitte als eigene Überschrift."
            )
            try:
                antwort = self.sender(url, nachtext, self.part_timeout_s)
                fehlende = self._fehlende(teil.agent, antwort)
            except Exception:  # noqa: BLE001 - die Nachforderung darf den Teil nicht kippen
                fehlende = fehlende
        fertig_teil = TeilErgebnis(
            agent=teil.agent,
            status="ok" if not fehlende else "format_fehlt",
            text=antwort,
            ms=int((time.monotonic() - beginn) * 1000),
            nachforderungen=nachforderungen,
            fehlende=fehlende,
            url=url,
            ohne_pruefung=ohne_pruefung,
        )
        ziel[nummer] = fertig_teil
        self._melde(run_id, fertig_teil)

    def _ohne_pruefung(self, agent: str) -> bool:
        """Wahr, wenn der Skill des Arbeiters nicht im Korpus liegt (O17, Grenze)."""
        if self.abschnitte is None:
            return True
        try:
            return not self.abschnitte(agent)
        except KeyError:
            return True

    def _fehlende(self, agent: str, antwort: str) -> list[str]:
        """Pflichtabschnitte, die in der Antwort fehlen (O17); ohne Korpus keine Prüfung."""
        if self.abschnitte is None:
            return []
        try:
            pflicht = self.abschnitte(agent)
        except KeyError:
            return []
        return [a for a in pflicht if not _hat_abschnitt(antwort, a)]


def abschnitte_aus_korpus(registry: FarmRegistry, korpus: Any) -> Callable[[str], list[str]]:
    """Leite die Pflichtabschnitte je Arbeiter aus seinem Skill im Korpus ab (O17)."""

    def abschnitte(agent: str) -> list[str]:
        worker = registry.get(agent)
        for skill in worker.skills:
            if skill in korpus.names():
                return list(korpus.required_sections(skill))
        raise KeyError(agent)

    return abschnitte


def baue_verteiler(
    registry: FarmRegistry,
    *,
    korpus: Any | None = None,
    run_deadline_s: float | None = None,
    sender: Callable[[str, str, float], str] | None = None,
) -> tuple[FarmDispatcher, list[str]]:
    """Baue den Verteiler aus dem Verzeichnis und prüfe das Budget (O10)."""
    warnungen: list[str] = []
    budget = registry.settings.total_budget_s
    if run_deadline_s is not None:
        budget, warnung = budget_anpassen(budget, run_deadline_s)
        if warnung is not None:
            warnungen.append(warnung)
    abschnitte = abschnitte_aus_korpus(registry, korpus) if korpus is not None else None
    verteiler = FarmDispatcher(
        registry,
        part_timeout_s=registry.settings.part_timeout_s,
        total_budget_s=budget,
        max_parts=registry.settings.max_parts,
        abschnitte=abschnitte,
        sender=sender,
    )
    return verteiler, warnungen


def _hat_abschnitt(antwort: str, name: str) -> bool:
    """Prüfe, ob der Name als eigene Überschrift in der Antwort steht."""
    for zeile in antwort.splitlines():
        roh = zeile.strip().strip("*_# ").rstrip(":").strip()
        if roh.casefold() == name.casefold():
            return True
    return False


def _standard_sender(registry: FarmRegistry) -> Callable[[str, str, float], str]:
    """Send through the A2A client; the registry is the allowlist (OI2)."""
    erlaubt = tuple(w.url for w in registry.workers)

    def senden(url: str, text: str, frist: float) -> str:
        from skillagent.a2a_client import A2AClient

        client = A2AClient(url, peers=erlaubt, timeout=frist)
        try:
            return client.send(text).text
        finally:
            client.close()

    return senden


@dataclass(frozen=True)
class Empfang:
    """Was der Arbeiter mit einer ankommenden Aufgabe tut (O15, O16)."""

    text: str
    lauf: str = ""
    seq: int = 0
    gespeichert: str | None = None


def empfange_auftrag(text: str, *, store: RunStore, max_depth: int) -> Empfang:
    """Marker prüfen, Wiederholung erkennen, Text freigeben (O15, O16)."""
    marker, rest, grund = lies_marker(text)
    if grund is not None:
        raise FarmDispatchError(grund)
    if marker is None:
        return Empfang(text=text)
    run_id, depth, seq = marker
    if depth >= max_depth:
        raise FarmDispatchError(f"Tiefe {depth} erreicht die Grenze {max_depth}")
    if ist_nachforderung(text):
        return Empfang(text=rest, lauf=run_id, seq=seq)
    eintrag = store.hole(run_id, seq)
    if eintrag is not None:
        gespeichert = eintrag.get("ergebnis")
        if gespeichert:
            return Empfang(text=rest, lauf=run_id, seq=seq, gespeichert=str(gespeichert))
        raise FarmDispatchError("schon bearbeitet, Ergebnis steht noch aus")
    store.merke(run_id, seq)
    return Empfang(text=rest, lauf=run_id, seq=seq)


def budget_anpassen(total_budget_s: float, run_deadline_s: float) -> tuple[float, str | None]:
    """O10: das Gesamtbudget bleibt unter der Laufgrenze, sonst halbieren und warnen."""
    if total_budget_s < run_deadline_s:
        return total_budget_s, None
    neu = round(run_deadline_s / 2, 1)
    return neu, (
        f"farm.total_budget_s ({total_budget_s:g} s) liegt nicht unter api.run_deadline_s "
        f"({run_deadline_s:g} s); auf {neu:g} s gesetzt"
    )


def zusammensetzen(auftrag: str, ergebnis: dict[str, Any], zusammenfassung: str = "") -> str:
    """Baut das Gesamtergebnis mit vier Abschnitten — im Code, nicht im Modell (O19)."""
    teile: list[dict[str, Any]] = list(ergebnis.get("teile") or [])
    luecken = [t for t in teile if t.get("status") != "ok"]
    bloecke = [
        "## Auftrag",
        auftrag.strip(),
        "## Teile",
        "\n".join(
            f"- {t.get('agent')}: {t.get('status')} ({t.get('ms')} ms)"
            + (f" — fehlt: {', '.join(t.get('fehlende') or [])}" if t.get("fehlende") else "")
            for t in teile
        )
        or "keine",
        "## Ergebnis",
        zusammenfassung.strip() or "keine Zusammenfassung",
        "## Lücken",
        "\n".join(f"- {t.get('agent')}: {t.get('status')}" for t in luecken) or "keine",
    ]
    return "\n\n".join(bloecke)
