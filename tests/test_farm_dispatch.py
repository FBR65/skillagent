"""OST2 (O08–O19): Teile verteilen, Fristen, Ausfall, Marker, Ergebnisvertrag."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from skillagent.farm import FarmRegistry, lade_registry
from skillagent.farm_dispatch import (
    FarmDispatcher,
    FarmDispatchError,
    RunStore,
    Teil,
    baue_marker,
    budget_anpassen,
    empfange_auftrag,
    lies_marker,
    zusammensetzen,
)

from .support.fake_peer import PruefArbeiter

KOPF = """
[farm]
max_workers = 8
max_depth = 3
"""


def _registry(tmp_path: Path, *urls: str, max_depth: int = 3) -> FarmRegistry:
    eintraege = "\n".join(
        f"""
[[agent]]
name = "a{i}"
url = "{url}"
token = "t{i}"
skills = ["uebersetzen-franzoesisch"]
"""
        for i, url in enumerate(urls)
    )
    pfad = tmp_path / "farm.toml"
    pfad.write_text(KOPF.replace("max_depth = 3", f"max_depth = {max_depth}") + eintraege, "utf-8")
    return lade_registry(pfad)


def test_o08_grenzen_und_unbekannter_arbeiter(tmp_path: Path) -> None:
    registry = _registry(tmp_path, "http://127.0.0.1:1")
    d = FarmDispatcher(registry, max_parts=2)

    with pytest.raises(FarmDispatchError) as zu_viele:
        d.dispatch([Teil("a0", "x")] * 3, run_id="0123456789ab")
    assert "höchstens 2" in str(zu_viele.value)

    with pytest.raises(FarmDispatchError) as unbekannt:
        d.dispatch([Teil("gibtsnicht", "x")], run_id="0123456789ab")
    assert "a0" in str(unbekannt.value)


def test_o14_tiefengrenze(tmp_path: Path) -> None:
    registry = _registry(tmp_path, "http://127.0.0.1:1", max_depth=3)
    d = FarmDispatcher(registry)
    with pytest.raises(FarmDispatchError) as fehler:
        d.dispatch([Teil("a0", "x")], run_id="0123456789ab", depth=3)
    assert "Grenze 3" in str(fehler.value)


def test_o16_marker_wird_vom_code_gesetzt_und_gelesen(tmp_path: Path) -> None:
    arbeiter = PruefArbeiter(antwort="**Ergebnis**\n36").start()  # noqa: SIM117
    try:
        registry = _registry(tmp_path, arbeiter.url)
        d = FarmDispatcher(registry)
        d.dispatch([Teil("a0", "Löse das Rätsel.", seq=2)], run_id="abcdefabcdef", depth=1)
        gesendet = arbeiter.empfangen[0]
        assert gesendet.startswith("[farm:run=abcdefabcdef;depth=2;seq=2]")
        marker, text, grund = lies_marker(gesendet)
        assert marker == ("abcdefabcdef", 2, 2)
        assert text == "Löse das Rätsel."
        assert grund is None
    finally:
        arbeiter.stop()


def test_o16_kaputter_marker_wird_erkannt() -> None:
    marker, text, grund = lies_marker("[farm:run=kurz;depth=x;seq=1]\nAuftrag")
    assert marker is None
    assert grund is not None
    assert "unbrauchbar" in grund
    assert text == "Auftrag"


def test_o12_nicht_erreichbarer_arbeiter_kippt_den_auftrag_nicht(tmp_path: Path) -> None:
    gut = PruefArbeiter(antwort="**Ergebnis**\n36").start()
    try:
        registry = _registry(tmp_path, gut.url, "http://127.0.0.1:1")
        d = FarmDispatcher(registry)
        ergebnis = d.dispatch([Teil("a0", "eins"), Teil("a1", "zwei")], run_id="0123456789ab")
        status = {t["agent"]: t["status"] for t in ergebnis["teile"]}
        assert status["a0"] == "ok"
        assert status["a1"] in ("nicht erreichbar", "fehler")
        assert ergebnis["teile"][1]["url"] == "http://127.0.0.1:1"
    finally:
        gut.stop()


def test_o09_frist_je_teil(tmp_path: Path) -> None:
    langsam = PruefArbeiter(antwort="spät", verzoegerung_s=3.0).start()
    try:
        registry = _registry(tmp_path, langsam.url)
        d = FarmDispatcher(registry, part_timeout_s=0.5, total_budget_s=5)
        ergebnis = d.dispatch([Teil("a0", "x")], run_id="0123456789ab")
        assert ergebnis["teile"][0]["status"] in ("nicht erreichbar", "fehler")
    finally:
        langsam.stop()


def test_o09_budget_liefert_teilergebnis(tmp_path: Path) -> None:
    langsam = PruefArbeiter(antwort="spät", verzoegerung_s=3.0).start()
    try:
        registry = _registry(tmp_path, langsam.url)
        d = FarmDispatcher(registry, part_timeout_s=10, total_budget_s=0.3)
        ergebnis = d.dispatch([Teil("a0", "x")], run_id="0123456789ab")
        assert ergebnis["budget"] is True
        assert ergebnis["teile"][0]["status"] == "zeitueberschreitung"
    finally:
        langsam.stop()


def test_o11_teile_laufen_parallel(tmp_path: Path) -> None:
    arbeiter = [PruefArbeiter(antwort="ok", verzoegerung_s=2.0).start() for _ in range(8)]
    try:
        registry = _registry(tmp_path, *(a.url for a in arbeiter))
        d = FarmDispatcher(registry, part_timeout_s=10, total_budget_s=30)
        start = time.monotonic()
        ergebnis = d.dispatch([Teil(f"a{i}", "x") for i in range(8)], run_id="0123456789ab")
        dauer = time.monotonic() - start
        assert all(t["status"] == "ok" for t in ergebnis["teile"])
        assert dauer < 6.0, f"acht Teile à 2 s dauerten {dauer:.1f} s"
    finally:
        for a in arbeiter:
            a.stop()


def test_o17_o18_nachforderung_und_format_fehlt(tmp_path: Path) -> None:
    ohne = PruefArbeiter(antwort="Die Zahl ist 36.").start()
    try:
        registry = _registry(tmp_path, ohne.url)
        d = FarmDispatcher(registry, abschnitte=lambda agent: ["Ergebnis"])
        ergebnis = d.dispatch([Teil("a0", "x")], run_id="0123456789ab")
        teil = ergebnis["teile"][0]
        assert teil["nachforderungen"] == 1
        assert teil["status"] == "format_fehlt"
        assert teil["fehlende"] == ["Ergebnis"]
        assert "Überschrift" in ohne.empfangen[1]
    finally:
        ohne.stop()


def test_o17_format_ok_ohne_nachforderung(tmp_path: Path) -> None:
    mit = PruefArbeiter(antwort="**Ergebnis**\n36").start()
    try:
        registry = _registry(tmp_path, mit.url)
        d = FarmDispatcher(registry, abschnitte=lambda agent: ["Ergebnis"])
        teil = d.dispatch([Teil("a0", "x")], run_id="0123456789ab")["teile"][0]
        assert teil["status"] == "ok"
        assert teil["nachforderungen"] == 0
        assert len(mit.empfangen) == 1
    finally:
        mit.stop()


def test_o19_zusammensetzen_hat_vier_abschnitte() -> None:
    ergebnis = {
        "teile": [
            {"agent": "a0", "status": "ok", "text": "36", "ms": 5},
            {"agent": "a1", "status": "nicht erreichbar", "text": "weg", "ms": 0},
        ]
    }
    text = zusammensetzen("Übersetze und löse.", ergebnis, "")
    for titel in ("## Auftrag", "## Teile", "## Ergebnis", "## Lücken"):
        assert titel in text
    assert "keine Zusammenfassung" in text
    assert "- a1: nicht erreichbar" in text


def test_o15_run_store_merkt_und_kuerzt(tmp_path: Path) -> None:
    store = RunStore(tmp_path / "farm-runs.jsonl")
    assert store.schon_bearbeitet("0123456789ab", 1) is False
    store.merke("0123456789ab", 1)
    assert store.schon_bearbeitet("0123456789ab", 1) is True
    assert store.schon_bearbeitet("0123456789ab", 2) is False

    for seq in range(2, 8):
        store.merke("0123456789ab", seq)
    entfernt = store.kuerze(3)
    assert entfernt == 4
    assert store.schon_bearbeitet("0123456789ab", 7) is True
    assert store.schon_bearbeitet("0123456789ab", 1) is False


def test_marker_ist_die_erste_zeile() -> None:
    assert baue_marker("0123456789ab", 0, 1) == "[farm:run=0123456789ab;depth=0;seq=1]"


def test_o15_o16_empfang_prueft_marker_und_doppelte(tmp_path: Path) -> None:
    store = RunStore(tmp_path / "farm-runs.jsonl")
    text = f"{baue_marker('0123456789ab', 1, 2)}\nLöse das Rätsel."

    assert empfange_auftrag(text, store=store, max_depth=3).text == "Löse das Rätsel."
    with pytest.raises(FarmDispatchError) as doppelt:
        empfange_auftrag(text, store=store, max_depth=3)  # ohne Ergebnis: gesperrt
    assert "Ergebnis steht noch aus" in str(doppelt.value)

    with pytest.raises(FarmDispatchError) as tief:
        empfange_auftrag(f"{baue_marker('0123456789ab', 3, 1)}\nx", store=store, max_depth=3)
    assert "Grenze 3" in str(tief.value)

    with pytest.raises(FarmDispatchError) as kaputt:
        empfange_auftrag("[farm:run=abc;depth=1;seq=1]\nx", store=store, max_depth=3)
    assert "unbrauchbar" in str(kaputt.value)

    # ohne Marker: unverändert, von außen gestartet
    assert empfange_auftrag("nur Text", store=store, max_depth=3).text == "nur Text"


def test_o10_budget_unter_laufgrenze() -> None:
    assert budget_anpassen(240, 300) == (240, None)
    wert, warnung = budget_anpassen(400, 300)
    assert wert == 150.0
    assert warnung is not None and "run_deadline_s" in warnung


def test_o16_dispatch_weist_marker_im_modelltext_ab(tmp_path: Path) -> None:
    registry = _registry(tmp_path, "http://127.0.0.1:1")
    d = FarmDispatcher(registry)
    with pytest.raises(FarmDispatchError) as fehler:
        d.dispatch([Teil("a0", "[farm:run=0123456789ab;depth=0;seq=1]\nx")], run_id="0123456789ab")
    assert "Marker" in str(fehler.value)


# --- Die drei Anschlüsse ---------------------------------------------------


def test_anschluss_server_entfernt_marker_und_weist_doppelte_ab(
    config: object, tmp_path: Path
) -> None:
    """a2a_server ruft empfange_auftrag: Marker weg, zweiter Aufruf abgewiesen (O15, O16)."""
    from starlette.testclient import TestClient

    from skillagent.a2a_server import A2AApp
    from skillagent.a2a_tasks import TaskStore
    from skillagent.loop import Answer

    class FakeAgent:
        def __init__(self) -> None:
            self.fragen: list[str] = []

        def ask(self, frage: str) -> Answer:
            self.fragen.append(frage)
            return Answer(text="**Ergebnis**\n36", stop_reason="stop")

    agent = FakeAgent()
    store = RunStore(tmp_path / "farm-runs.jsonl")
    app = A2AApp(
        config,  # type: ignore[arg-type]
        store=TaskStore(tmp_path / "tasks.jsonl"),
        agent_factory=lambda context_id: agent,
        farm_runs=store,
        farm_max_depth=3,
    )
    client = TestClient(app.app())

    def send(text: str) -> dict:
        return client.post(
            "/rpc",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "SendMessage",
                "params": {
                    "message": {"role": "ROLE_USER", "parts": [{"text": text}], "messageId": "m1"}
                },
            },
            headers={
                "A2A-Version": "1.0",
                "Authorization": "Bearer " + str(getattr(config, "a2a_token", "")),
            },
        ).json()

    text = f"{baue_marker('0123456789ab', 1, 1)}\nLöse das Rätsel."
    erst = send(text)
    assert "result" in erst, erst
    assert agent.fragen == ["Löse das Rätsel."]  # Marker entfernt

    zweit = send(text)
    # zweiter Aufruf: gespeichertes Ergebnis, kein zweiter Agentenlauf
    assert "result" in zweit, zweit
    assert agent.fragen == ["Löse das Rätsel."]

    tief = send(f"{baue_marker('0123456789ac', 3, 1)}\nx")
    assert "error" in tief
    assert "Grenze 3" in json.dumps(tief, ensure_ascii=False)


def test_anschluss_abschnitte_kommen_aus_dem_korpus(tmp_path: Path) -> None:
    """Der Verteiler holt die Pflichtabschnitte über den Skill des Arbeiters (O17)."""
    from skillagent.farm import FarmRegistry, FarmSettings, Worker
    from skillagent.farm_dispatch import abschnitte_aus_korpus

    class Korpus:
        def names(self) -> list[str]:
            return ["uebersetzen-franzoesisch"]

        def required_sections(self, name: str) -> list[str]:
            return ["Übersetzung", "Wortlaut"]

    registry = FarmRegistry(
        workers=(
            Worker("a0", "http://127.0.0.1:1", "t", ("uebersetzen-franzoesisch",)),
            Worker("a1", "http://127.0.0.1:2", "t", ("fremder-skill",)),
        ),
        settings=FarmSettings(),
    )
    hole = abschnitte_aus_korpus(registry, Korpus())
    assert hole("a0") == ["Übersetzung", "Wortlaut"]
    with pytest.raises(KeyError):
        hole("a1")


def test_anschluss_ohne_korpus_ist_im_ergebnis_sichtbar(tmp_path: Path) -> None:
    """Fehlt der Skill im Korpus, steht ohne_pruefung im Teil (Grenze, nicht still)."""
    arbeiter = PruefArbeiter(antwort="irgendwas").start()
    try:
        registry = _registry(tmp_path, arbeiter.url)

        class LeererKorpus:
            def names(self) -> list[str]:
                return []

            def required_sections(self, name: str) -> list[str]:
                return []

        from skillagent.farm_dispatch import abschnitte_aus_korpus

        d = FarmDispatcher(registry, abschnitte=abschnitte_aus_korpus(registry, LeererKorpus()))
        teil = d.dispatch([Teil("a0", "x")], run_id="0123456789ab")["teile"][0]
        assert teil["ohne_pruefung"] is True
        assert teil["status"] == "ok"
    finally:
        arbeiter.stop()


def test_anschluss_budget_wird_beim_bauen_geprueft(tmp_path: Path) -> None:
    """baue_verteiler liest die Grenzen aus farm.toml und korrigiert das Budget (O10)."""
    from skillagent.farm_dispatch import baue_verteiler

    pfad = tmp_path / "farm.toml"
    pfad.write_text(
        """
[farm]
max_parts = 4
part_timeout_s = 30
total_budget_s = 400
max_depth = 3

[[agent]]
name = "a0"
url = "http://127.0.0.1:1"
token = "t"
skills = ["uebersetzen-franzoesisch"]
""",
        encoding="utf-8",
    )
    registry = lade_registry(pfad)
    verteiler, warnungen = baue_verteiler(registry, run_deadline_s=300)
    assert verteiler.max_parts == 4
    assert verteiler.part_timeout_s == 30
    assert verteiler.total_budget_s == 150.0
    assert warnungen and "run_deadline_s" in warnungen[0]


def test_o15_nachforderung_ist_erlaubt(tmp_path: Path) -> None:
    """Die Nachforderung trägt nf=1 und wird von der Sperre nicht abgewiesen (O15)."""
    from skillagent.farm_dispatch import ist_nachforderung

    store = RunStore(tmp_path / "farm-runs.jsonl")
    erst = f"{baue_marker('0123456789ab', 1, 2)}\nLöse."
    assert empfange_auftrag(erst, store=store, max_depth=3).text == "Löse."

    nach = f"{baue_marker('0123456789ab', 1, 2, nachforderung=True)}\nNochmal."
    assert ist_nachforderung(nach) is True
    assert empfange_auftrag(nach, store=store, max_depth=3).text == "Nochmal."
    # kein zweiter Eintrag durch die Nachforderung
    assert len(store._zeilen()) == 1


def test_o15_verteiler_schickt_nachforderung_mit_nf(tmp_path: Path) -> None:
    """End-to-end: erst ohne Abschnitt, dann Nachforderung — der Prüf-Arbeiter sieht nf=1."""
    ohne = PruefArbeiter(antwort="Die Zahl ist 36.").start()
    try:
        registry = _registry(tmp_path, ohne.url)
        d = FarmDispatcher(registry, abschnitte=lambda agent: ["Ergebnis"])
        teil = d.dispatch([Teil("a0", "x")], run_id="0123456789ab")["teile"][0]
        assert teil["nachforderungen"] == 1
        assert ";nf=1]" in ohne.empfangen[1]
    finally:
        ohne.stop()


def test_o15_wiederholung_liefert_das_gespeicherte_ergebnis(tmp_path: Path) -> None:
    """Zweiter Aufruf mit gleichem Paar: gespeichertes Ergebnis, kein neuer Lauf (O15)."""
    store = RunStore(tmp_path / "farm-runs.jsonl")
    text = f"{baue_marker('0123456789ab', 1, 1)}\nLöse das Rätsel."

    erst = empfange_auftrag(text, store=store, max_depth=3)
    assert erst.lauf == "0123456789ab" and erst.seq == 1
    assert erst.gespeichert is None
    store.setze_ergebnis("0123456789ab", 1, "**Ergebnis**\n36")

    zweit = empfange_auftrag(text, store=store, max_depth=3)
    assert zweit.gespeichert == "**Ergebnis**\n36"
    assert zweit.text == "Löse das Rätsel."


def test_o15_ohne_ergebnis_gilt_als_schon_bearbeitet(tmp_path: Path) -> None:
    """Eintrag ohne Ergebnis (Absturz mitten im Lauf) → Fehler, kein zweiter Lauf."""
    store = RunStore(tmp_path / "farm-runs.jsonl")
    text = f"{baue_marker('0123456789ab', 1, 2)}\nx"
    empfange_auftrag(text, store=store, max_depth=3)
    with pytest.raises(FarmDispatchError) as fehler:
        empfange_auftrag(text, store=store, max_depth=3)
    assert "Ergebnis steht noch aus" in str(fehler.value)


def test_o15_haltbarkeitsfrist_entfernt_alte_eintraege(tmp_path: Path) -> None:
    """Einträge älter als farm.run_keep_s fallen weg (O15)."""
    store = RunStore(tmp_path / "farm-runs.jsonl", keep_s=10.0)
    store.merke("aaaaaaaaaaa1", 1)
    store.merke("aaaaaaaaaaa2", 1)

    zeilen = store._zeilen()
    zeilen[0]["zeit"] = __import__("time").time() - 1000
    store._schreibe(zeilen)

    assert store.saeubere() == 1
    assert store.schon_bearbeitet("aaaaaaaaaaa1", 1) is False
    assert store.schon_bearbeitet("aaaaaaaaaaa2", 1) is True
