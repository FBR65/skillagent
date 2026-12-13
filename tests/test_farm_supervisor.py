"""OST5 (O32–O36): Orchestrator-Skill, `farm_dispatch` als Werkzeug, start/status/stop."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from skillagent.farm import lade_registry
from skillagent.farm_supervisor import FarmSupervisor, zaehle_laeufe

from .support.fake_peer import PruefArbeiter

KOPF = """
[farm]
max_workers = 4
max_depth = 3
keep_runs = 50
state_dir = "{state}"
"""


def _registry(tmp_path: Path, *urls: str) -> Any:
    state = tmp_path / "state"
    eintraege = "\n".join(
        f'[[agent]]\nname = "a{i}"\nurl = "{url}"\ntoken = "t{i}"\nskills = ["s"]\n'
        for i, url in enumerate(urls)
    )
    pfad = tmp_path / "farm.toml"
    pfad.write_text(KOPF.format(state=state) + eintraege, encoding="utf-8")
    return lade_registry(pfad)


def test_o32_orchestrator_skill_nennt_keinen_arbeiter() -> None:
    """Der Orchestrator-Skill nennt keine Arbeiternamen, nur die Werkzeuge (O32)."""
    text = (Path(__file__).parents[1] / "skills" / "farm-orchestrator" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    assert "farm_agents" in text
    assert "farm_dispatch" in text
    for fremd in ("uebersetzer", "zahlenraetsel", "quellen", "a0", "a1"):
        assert fremd not in text.casefold()


def test_o33_farm_dispatch_als_werkzeug(tmp_path: Path) -> None:
    """`farm_dispatch` nimmt JSON-Teile und liefert das zusammengesetzte Ergebnis (O33)."""
    from skillagent.farm import farm_tools
    from skillagent.tools import Registry

    arbeiter = PruefArbeiter(antwort="**Ergebnis**\n36").start()
    try:
        registry = _registry(tmp_path, arbeiter.url)
        reg = Registry()
        reg.add_all(farm_tools(registry))
        assert reg.names() == ["farm_agents", "farm_dispatch"]

        teile = "a0 | Löse das Rätsel."
        text = reg.dispatch("farm_dispatch", json.dumps({"teile": teile})).text
        assert "## Auftrag" in text
        assert "## Teile" in text
        assert "36" in text
        assert "a0: ok" in text
        assert "geheim" not in text
    finally:
        arbeiter.stop()


def test_o33_unbekannter_arbeiter_als_klartextfehler(tmp_path: Path) -> None:
    """Ein falscher Name endet als lesbarer Fehler, nicht als Ausnahme (O33)."""
    from skillagent.farm import farm_tools
    from skillagent.tools import Registry

    registry = _registry(tmp_path, "http://127.0.0.1:1")
    reg = Registry()
    reg.add_all(farm_tools(registry))
    teile = "gibtsnicht | x"
    text = reg.dispatch("farm_dispatch", json.dumps({"teile": teile})).text
    assert text.startswith("Fehler:")
    assert "a0" in text


def test_o34_start_ist_idempotent_und_plant_orchestrator(tmp_path: Path) -> None:
    """Ein zweiter `start` startet nichts doppelt; ohne Konfiguration kein Arbeiter (O34)."""
    registry = _registry(tmp_path, "http://127.0.0.1:8801")
    aufsicht = FarmSupervisor(registry, state_dir=tmp_path / "state")
    erst = aufsicht.starte(tmp_path / "farm.toml", dry_run=True)
    rollen = {b["rolle"]: b for b in erst}
    assert rollen["orchestrator"]["zustand"] == "geplant"
    assert rollen["arbeiter"]["zustand"] == "keine Konfiguration"
    assert "--registry" in rollen["orchestrator"]["befehl"]

    mit_arbeiter = FarmSupervisor(
        registry, state_dir=tmp_path / "state", configs={"a0": "/tmp/a0.toml"}
    )
    plaene = mit_arbeiter.plaene()
    assert [p.rolle for p in plaene] == ["orchestrator", "arbeiter"]
    assert plaene[1].befehl[-1] == "/tmp/a0.toml"


def test_o34_o35_o36_starten_fragen_beenden(tmp_path: Path) -> None:
    """start/status/stop mit einem echten Prozess: läuft, wird gefunden, wird beendet."""
    registry = _registry(tmp_path, "http://127.0.0.1:8801")
    aufsicht = FarmSupervisor(registry, state_dir=tmp_path / "state")
    aufsicht._registry_pfad = tmp_path / "farm.toml"

    # statt des echten Orchestrators ein schlafender Prozess
    plan = aufsicht.plaene()[0]
    import subprocess
    import sys

    prozess = subprocess.Popen(  # noqa: S603
        [sys.executable, "-c", "import time; time.sleep(30)"], start_new_session=True
    )
    plan.pid_datei.write_text(str(prozess.pid), encoding="utf-8")
    try:
        assert plan.laeuft() is True
        status = aufsicht.status(laeufe=0)
        assert status["prozesse"][0]["laeuft"] is True
        assert "laeuft" in aufsicht.status_text()

        berichte = aufsicht.stoppe(frist_s=2.0)
        assert berichte[0]["zustand"] == "beendet"
        assert plan.laeuft() is False
        assert plan.pid_datei.exists() is False
    finally:
        if prozess.poll() is None:
            prozess.kill()


def test_o35_stop_laesst_die_ablage_stehen(tmp_path: Path) -> None:
    """`stop` beendet Prozesse, die Lauf-Ordner bleiben (O35)."""
    registry = _registry(tmp_path, "http://127.0.0.1:8801")
    state = tmp_path / "state"
    (state / "aaaaaaaaaaa1").mkdir(parents=True)
    (state / "aaaaaaaaaaa1" / "auftrag.json").write_text("{}", encoding="utf-8")

    aufsicht = FarmSupervisor(registry, state_dir=state)
    aufsicht._registry_pfad = tmp_path / "farm.toml"
    aufsicht.stoppe(frist_s=1.0)
    assert (state / "aaaaaaaaaaa1" / "auftrag.json").exists()
    assert zaehle_laeufe(state) == 1


def test_o36_status_zaehlt_laeufe(tmp_path: Path) -> None:
    """`status` nennt Prozesse und Zahl der Läufe (O36)."""
    registry = _registry(tmp_path, "http://127.0.0.1:8801")
    state = tmp_path / "state"
    (state / "prozesse").mkdir(parents=True)
    for nummer in (1, 2, 3):
        (state / f"{nummer:012d}").mkdir()
    assert zaehle_laeufe(state) == 3
    aufsicht = FarmSupervisor(registry, state_dir=state)
    text = aufsicht.status_text(laeufe=zaehle_laeufe(state))
    assert "Laeufe in der Ablage: 3" in text
    assert "steh" in text


def test_o19_output_format_wird_erkannt() -> None:
    """Der Orchestrator-Skill trägt ein Output format mit genau vier Abschnitten (R153, O19)."""
    from pathlib import Path

    from skillagent.skills import SkillLibrary

    lib = SkillLibrary(Path(__file__).parents[1] / "skills")
    lib.load()
    assert lib.required_sections("farm-orchestrator") == ["Auftrag", "Teile", "Ergebnis", "Lücken"]
