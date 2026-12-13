"""OST3 (O20–O22): Ablage je Auftrag, Korrelation im Protokoll, Aufbewahrung."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from skillagent.farm import lade_registry
from skillagent.farm_ablage import LaufAblage
from skillagent.farm_context import aktueller_lauf, loesche_lauf, setze_lauf
from skillagent.farm_dispatch import FarmDispatcher, RunStore, Teil, zusammensetzen
from skillagent.memory import ToolLogger

from .support.fake_peer import PruefArbeiter

KOPF = """
[farm]
max_workers = 4
max_depth = 3
keep_runs = 3
"""


def _registry(tmp_path: Path, url: str) -> object:
    pfad = tmp_path / "farm.toml"
    pfad.write_text(
        KOPF
        + f"""
[[agent]]
name = "a0"
url = "{url}"
token = "t"
skills = ["uebersetzen-franzoesisch"]
""",
        encoding="utf-8",
    )
    return lade_registry(pfad)


def test_o20_ablage_schreibt_auftrag_teile_und_ergebnis(tmp_path: Path) -> None:
    arbeiter = PruefArbeiter(antwort="**Ergebnis**\n36").start()
    try:
        registry = _registry(tmp_path, arbeiter.url)
        ablage = LaufAblage(tmp_path / "state", keep_runs=3)
        d = FarmDispatcher(registry, ablage=ablage)  # type: ignore[arg-type]
        ergebnis = d.dispatch(
            [Teil("a0", "Löse das Rätsel.")], run_id="aaaaaaaaaaa1", auftrag="Löse das Rätsel."
        )
        d.beende("aaaaaaaaaaa1", zusammensetzen("Löse das Rätsel.", ergebnis))

        ordner = tmp_path / "state" / "aaaaaaaaaaa1"
        auftrag = json.loads((ordner / "auftrag.json").read_text())
        assert auftrag["auftrag"] == "Löse das Rätsel."
        assert auftrag["depth"] == 0
        assert "zeit" in auftrag

        zeilen = (ordner / "teile.jsonl").read_text().splitlines()
        assert len(zeilen) == 1
        assert json.loads(zeilen[0])["agent"] == "a0"

        text = (ordner / "ergebnis.md").read_text()
        assert "## Auftrag" in text and "## Lücken" in text
    finally:
        arbeiter.stop()


def test_o20_abgebrochener_lauf_hat_kein_ergebnis(tmp_path: Path) -> None:
    langsam = PruefArbeiter(antwort="spät", verzoegerung_s=2.0).start()
    try:
        registry = _registry(tmp_path, langsam.url)
        ablage = LaufAblage(tmp_path / "state", keep_runs=3)
        d = FarmDispatcher(registry, total_budget_s=0.2, ablage=ablage)  # type: ignore[arg-type]
        d.dispatch([Teil("a0", "x")], run_id="aaaaaaaaaaa2", auftrag="x")
        ordner = tmp_path / "state" / "aaaaaaaaaaa2"
        assert (ordner / "auftrag.json").exists()
        assert not (ordner / "ergebnis.md").exists()
    finally:
        langsam.stop()


def test_o22_aufbewahrung_nach_jedem_lauf(tmp_path: Path) -> None:
    ablage = LaufAblage(tmp_path / "state", keep_runs=3)
    for nummer in range(5):
        run_id = f"{nummer:012d}"
        ablage.beginne(run_id, auftrag=f"Lauf {nummer}", depth=0)
        ablage.beende(run_id, "fertig")
        time.sleep(0.01)
    assert ablage.laeufe() == ["000000000002", "000000000003", "000000000004"]


def test_o21_protokoll_traegt_die_laufkennung(tmp_path: Path) -> None:
    logger = ToolLogger(tmp_path)
    logger.log(session="s", tool="read_note", args={"name": "a"}, ok=True, ms=3)
    token = setze_lauf("aaaaaaaaaaa3")
    try:
        assert aktueller_lauf() == "aaaaaaaaaaa3"
        logger.log(session="s", tool="list_notes", args={}, ok=True, ms=2)
    finally:
        loesche_lauf(token)
    logger.log(session="s", tool="memory_read", args={}, ok=True, ms=1)

    zeilen = logger.lines()
    assert "run_id" not in zeilen[0]
    assert zeilen[1]["run_id"] == "aaaaaaaaaaa3"
    assert "run_id" not in zeilen[2]
    assert set(zeilen[0]) == {"session", "tool", "args_hash", "ok", "ms"}


@pytest.mark.parametrize("run_id", ["aaaaaaaaaaa4"])
def test_o20_o21_zusammen(tmp_path: Path, run_id: str) -> None:
    """Ein Lauf: Ablage und Protokoll nennen dieselbe Kennung."""
    arbeiter = PruefArbeiter(antwort="**Ergebnis**\n1").start()
    try:
        registry = _registry(tmp_path, arbeiter.url)
        ablage = LaufAblage(tmp_path / "state", keep_runs=3)
        d = FarmDispatcher(registry, ablage=ablage)  # type: ignore[arg-type]
        d.dispatch([Teil("a0", "x")], run_id=run_id, auftrag="x")
        d.beende(run_id, "## Auftrag\n\nx")
        assert (tmp_path / "state" / run_id / "ergebnis.md").exists()
        assert (tmp_path / "state" / run_id / "auftrag.json").exists()
    finally:
        arbeiter.stop()


def test_o21_arbeiterserver_setzt_die_kennung(config: object, tmp_path: Path) -> None:
    """Der A2A-Server setzt die Laufkennung, damit das tools.log sie trägt (O21)."""
    from starlette.testclient import TestClient

    from skillagent.a2a_server import A2AApp
    from skillagent.a2a_tasks import TaskStore
    from skillagent.loop import Answer

    gesehen: list[str] = []

    class FakeAgent:
        def ask(self, frage: str) -> Answer:
            gesehen.append(aktueller_lauf())
            return Answer(text="**Ergebnis**\n1", stop_reason="stop")

    store = RunStore(tmp_path / "farm-runs.jsonl")
    app = A2AApp(
        config,  # type: ignore[arg-type]
        store=TaskStore(tmp_path / "tasks.jsonl"),
        agent_factory=lambda context_id: FakeAgent(),
        farm_runs=store,
        farm_max_depth=3,
    )
    client = TestClient(app.app())
    antwort = client.post(
        "/rpc",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "SendMessage",
            "params": {
                "message": {
                    "role": "ROLE_USER",
                    "parts": [{"text": "[farm:run=bbbbbbbbbbbb;depth=1;seq=1]\nLöse."}],
                    "messageId": "m1",
                }
            },
        },
        headers={"A2A-Version": "1.0"},
    ).json()
    assert "result" in antwort
    assert gesehen == ["bbbbbbbbbbbb"]
    assert aktueller_lauf() == ""  # nach dem Lauf zurückgesetzt
