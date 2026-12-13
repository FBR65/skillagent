"""OST6/E22: Die Form der Orchestrator-Antwort baut der Code, nicht das Modell (O19).

Das Modell schreibt nur den Abschnitt „Ergebnis". „Auftrag", „Teile" und „Lücken" entstehen aus
`teile.jsonl`. Behauptet das Modell einen Arbeiter, der dort nicht steht, wird das als Lücke
geführt — nicht als Ergebnis.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ABSCHNITTE = ("Auftrag", "Teile", "Ergebnis", "Lücken")
_KOPF = re.compile(
    r"^\s*(?:#{1,6}\s*)?(?:\*\*|__)?\s*(Auftrag|Teile|Ergebnis|Lücken)\s*(?:\*\*|__)?\s*:?\s*$",
    re.MULTILINE,
)


def zerlege(text: str) -> dict[str, str]:
    """Zerlege eine Modellantwort in die vier Abschnitte (fehlende bleiben leer)."""
    teile: dict[str, str] = {}
    treffer = list(_KOPF.finditer(text))
    for nummer, fund in enumerate(treffer):
        name = fund.group(1)
        beginn = fund.end()
        ende = treffer[nummer + 1].start() if nummer + 1 < len(treffer) else len(text)
        teile[name] = text[beginn:ende].strip()
    return teile


def lies_teile(pfad: Path) -> list[dict[str, Any]]:
    """Lies `teile.jsonl` eines Laufs."""
    if not pfad.exists():
        return []
    return [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines() if z.strip()]


def falsche_behauptungen(modell_text: str, teile: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """Behauptungen des Modells im Abschnitt „Teile", die die Ablage widerlegt.

    Zwei Fälle zählen: ein Arbeiter, der gar nicht lief, und einer, der lief, aber nicht „ok" war
    und trotzdem als „ok" gemeldet wird.
    """
    abschnitt = zerlege(modell_text).get("Teile", "")
    if not abschnitt:
        return []
    stand = {str(t.get("agent")): str(t.get("status")) for t in teile}
    generisch = {"arbeiter", "agent", "name", "rolle", "status", "zustand", "dauer"}
    falsch: list[tuple[str, str]] = []
    for zeile in abschnitt.splitlines():
        roh = zeile.strip().lstrip("-*•").strip()
        if ":" not in roh:
            continue
        name = roh.split(":", 1)[0].strip().strip("*_`").strip()
        if not name or " " in name or name.casefold() in generisch:
            continue
        if name not in stand:
            falsch.append((name, "vom Modell behauptet, aber nicht gelaufen"))
        elif stand[name] != "ok" and roh.casefold().split(":", 1)[1].strip().startswith("ok"):
            falsch.append((name, f"als ok gemeldet, war aber {stand[name]}"))
    return falsch


def baue_antwort(auftrag: str, teile: list[dict[str, Any]], modell_text: str) -> str:
    """Setze die Antwort zusammen: drei Abschnitte aus dem Code, „Ergebnis" vom Modell."""
    zerlegt = zerlege(modell_text)
    falsch = falsche_behauptungen(modell_text, teile)

    zeilen = [f"- {t.get('agent')}: {t.get('status')} ({t.get('ms')} ms)" for t in teile]
    luecken = [f"- {t.get('agent')}: {t.get('status')}" for t in teile if t.get("status") != "ok"]
    if not teile:
        luecken.append("- kein Teil gelaufen: der Orchestrator hat farm_dispatch nicht aufgerufen")
    for name, grund in falsch:
        luecken.append(f"- {name}: {grund}")

    bloecke = [
        "## Auftrag",
        auftrag.strip() or "kein Auftrag",
        "## Teile",
        "\n".join(zeilen) or "keine Teile gelaufen",
        "## Ergebnis",
        zerlegt.get("Ergebnis", "").strip() or "keine Zusammenfassung",
        "## Lücken",
        "\n".join(luecken) or "keine",
    ]
    return "\n\n".join(bloecke)


def nachbereiten(state_dir: Path, run_id: str, auftrag: str, modell_text: str) -> str:
    """Antwort eines Laufs nachbereiten; ohne Lauf bleibt der Modelltext unverändert."""
    if not run_id:
        # Kein Aufruf des Verteilers: dann darf die Antwort keine Teile behaupten (O19).
        return baue_antwort(auftrag, [], modell_text)
    ordner = Path(state_dir) / run_id
    if not ordner.exists():
        return baue_antwort(auftrag, [], modell_text)
    teile = lies_teile(ordner / "teile.jsonl")
    if not teile:
        return baue_antwort(auftrag, [], modell_text)
    if not auftrag.strip():
        try:
            auftrag = str(
                json.loads((ordner / "auftrag.json").read_text("utf-8")).get("auftrag", "")
            )
        except (OSError, json.JSONDecodeError):
            auftrag = ""
    return baue_antwort(auftrag, teile, modell_text)
