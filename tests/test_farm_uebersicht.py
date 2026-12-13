"""OST5/E26: Übersicht über die Ablage, `--watch`, Stille-Meldung (O46–O48)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from starlette.testclient import TestClient

from skillagent.farm import lade_registry
from skillagent.farm_ablage import LaufAblage
from skillagent.farm_api import FarmService, create_app
from skillagent.farm_supervisor import FarmSupervisor, lauf_tabelle

GEHEIM = "uebersicht-geheimnis-32-bytes-lang"


def _lauf(
    ablage: LaufAblage,
    run_id: str,
    *,
    teile: list[dict[str, Any]],
    ergebnis: bool = False,
    alter_s: float = 0.0,
) -> None:
    """Einen Lauf in die Ablage schreiben, mit wählbarem Alter."""
    ablage.beginne(run_id, auftrag="Rätsel lösen", depth=0)
    for teil in teile:
        ablage.teil(run_id, teil)
    if ergebnis:
        ablage.beende(run_id, "## Ergebnis\n36")
    if alter_s:
        ordner = ablage.ordner(run_id)
        alt = time.time() - alter_s
        for datei in ordner.iterdir():
            if datei.is_file():
                datei.touch()
                import os

                os.utime(datei, (alt, alt))


def test_o46_uebersicht_nennt_alle_felder(tmp_path: Path) -> None:
    """Je Lauf: Kennung, Auftrag, depth, start, Zählung je Zustand, Dauer, fertig, Stille."""
    ablage = LaufAblage(tmp_path / "state", keep_runs=10)
    _lauf(
        ablage,
        "aaaaaaaaaaa1",
        teile=[
            {"agent": "uebersetzer", "status": "ok", "ms": 1400},
            {"agent": "raetsel", "status": "nicht erreichbar", "ms": 7},
        ],
        ergebnis=True,
    )
    daten = ablage.uebersicht()
    assert len(daten) == 1
    eintrag = daten[0]
    assert eintrag["run_id"] == "aaaaaaaaaaa1"
    assert eintrag["auftrag"] == "Rätsel lösen"
    assert eintrag["depth"] == 0
    assert eintrag["teile"]["ok"] == 1
    assert eintrag["teile"]["nicht erreichbar"] == 1
    assert eintrag["anzahl"] == 2
    assert eintrag["dauer_ms"] == 1400
    assert eintrag["fertig"] is True
    assert eintrag["haengt"] is False
    assert set(eintrag["teile"]) == {
        "ok",
        "format_fehlt",
        "nicht erreichbar",
        "zeitueberschreitung",
        "fehler",
    }


def test_o48_haengender_lauf_wird_gemeldet(tmp_path: Path) -> None:
    """Ohne Ergebnis und ohne junge Datei: `haengt` mit Stille (O48)."""
    ablage = LaufAblage(tmp_path / "state")
    _lauf(
        ablage,
        "aaaaaaaaaaa2",
        teile=[{"agent": "uebersetzer", "status": "ok", "ms": 10}],
        ergebnis=False,
        alter_s=900,
    )
    eintrag = ablage.uebersicht(still_seit_s=300)[0]
    assert eintrag["fertig"] is False
    assert eintrag["haengt"] is True
    assert eintrag["still_seit_s"] >= 890

    # frisches Alter: kein Hängen
    _lauf(ablage, "aaaaaaaaaaa3", teile=[{"agent": "a", "status": "ok", "ms": 1}])
    frisch = [e for e in ablage.uebersicht(still_seit_s=300) if e["run_id"] == "aaaaaaaaaaa3"][0]
    assert frisch["haengt"] is False


def test_o46_sortierung_juengster_zuerst(tmp_path: Path) -> None:
    """Der jüngste Lauf steht oben."""
    ablage = LaufAblage(tmp_path / "state")
    _lauf(ablage, "aaaaaaaaaaa4", teile=[], alter_s=600)
    _lauf(ablage, "aaaaaaaaaaa5", teile=[])
    assert [e["run_id"] for e in ablage.uebersicht()] == ["aaaaaaaaaaa5", "aaaaaaaaaaa4"]


def test_o47_tabelle_nennt_zustand_teile_und_stille(tmp_path: Path) -> None:
    """Die Terminaltabelle zeigt Kennung, Zustand, Teile und Stille (O47)."""
    ablage = LaufAblage(tmp_path / "state")
    _lauf(
        ablage,
        "aaaaaaaaaaa6",
        teile=[{"agent": "uebersetzer", "status": "ok", "ms": 1500}],
        ergebnis=True,
    )
    _lauf(ablage, "aaaaaaaaaaa7", teile=[], alter_s=900)
    uebersicht = ablage.uebersicht(still_seit_s=300)
    zeilen = lauf_tabelle(uebersicht)
    text = "\n".join(zeilen)
    assert "Lauf" in zeilen[0]
    assert "aaaaaaaaaaa6" in text and "fertig" in text
    assert "aaaaaaaaaaa7" in text and "haengt" in text
    assert "1500 ms" in text


def test_o47_status_text_mit_uebersicht(tmp_path: Path) -> None:
    """`status_text` zeigt Prozesse und Läufe in einem Bild."""
    registry = lade_registry(_farm(tmp_path))
    aufsicht = FarmSupervisor(registry, state_dir=tmp_path / "state")
    ablage = LaufAblage(tmp_path / "state")
    _lauf(ablage, "aaaaaaaaaaa8", teile=[], ergebnis=True)
    text = aufsicht.status_text(laeufe=1, uebersicht=ablage.uebersicht())
    assert "Rolle" in text
    assert "aaaaaaaaaaa8" in text


def _farm(tmp_path: Path) -> Path:
    pfad = tmp_path / "farm.toml"
    pfad.write_text(
        f"""
[farm]
state_dir = "{tmp_path}/state"

[[agent]]
name = "a0"
url = "http://127.0.0.1:1"
token = "t"
skills = ["s"]
""",
        encoding="utf-8",
    )
    return pfad


class _Fabrik:
    """Verteiler, der nie aufgerufen wird."""

    registry: Any = None

    def __call__(self, *, on_teil: Any = None) -> Any:
        raise AssertionError("kein Aufruf im Test")


def test_o46_get_farm_laeufe(tmp_path: Path) -> None:
    """Die Schnittstelle liefert die Übersicht, nur lesen, hinter Bearer (O46)."""
    import jwt

    ablage = LaufAblage(tmp_path / "state")
    _lauf(ablage, "aaaaaaaaaaa9", teile=[{"agent": "a0", "status": "ok", "ms": 5}], ergebnis=True)
    service = FarmService(_Fabrik(), ablage=ablage)
    app = create_app(service, secret=GEHEIM)
    client = TestClient(app)

    assert client.get("/farm/laeufe").status_code == 401
    token = jwt.encode({"sub": "x", "exp": int(time.time()) + 60}, GEHEIM, algorithm="HS256")
    antwort = client.get("/farm/laeufe", headers={"Authorization": f"Bearer {token}"})
    assert antwort.status_code == 200
    laeufe = antwort.json()["laeufe"]
    assert laeufe[0]["run_id"] == "aaaaaaaaaaa9"
    assert laeufe[0]["teile"]["ok"] == 1
    assert "auftrag" in laeufe[0]
