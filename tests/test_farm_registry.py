"""OST1 (O01–O07): Verzeichnis, Prüfungen, Erreichbarkeit."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from skillagent.farm import FarmConfigError, farm_agents_json, lade_registry

KOPF = """
[farm]
max_workers = 8
max_depth = 3
"""


def _schreibe(tmp_path: Path, inhalt: str) -> Path:
    pfad = tmp_path / "farm.toml"
    pfad.write_text(inhalt, encoding="utf-8")
    return pfad


def _agent(name: str = "uebersetzer", url: str = "http://127.0.0.1:8801", extra: str = "") -> str:
    return f"""
[[agent]]
name = "{name}"
url = "{url}"
token = "geheim-{name}"
skills = ["uebersetzen-franzoesisch"]
{extra}
"""


class _Karte(BaseHTTPRequestHandler):
    """Antwortet wie ein Arbeiter auf die Agent-Card."""

    def do_GET(self) -> None:  # noqa: N802
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps({"name": "arbeiter"}).encode())

    def log_message(self, *args: object) -> None:
        """Still bleiben."""


@pytest.fixture()
def karte() -> int:
    """Startet einen Arbeiter auf einem freien Port und liefert den Port."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Karte)
    faden = threading.Thread(target=server.serve_forever, daemon=True)
    faden.start()
    yield server.server_address[1]
    server.shutdown()


def test_o01_pflichtfeld_fehlt_nennt_datei_zeile_feld(tmp_path: Path) -> None:
    pfad = _schreibe(
        tmp_path,
        KOPF
        + """
[[agent]]
name = "ohne-url"
token = "x"
skills = ["a"]
""",
    )
    with pytest.raises(FarmConfigError) as fehler:
        lade_registry(pfad)
    text = str(fehler.value)
    assert "farm.toml" in text
    assert "1" in text
    assert "url" in text


def test_o02_doppelter_name_und_doppelte_url(tmp_path: Path) -> None:
    pfad = _schreibe(tmp_path, KOPF + _agent() + _agent())
    with pytest.raises(FarmConfigError) as fehler:
        lade_registry(pfad)
    assert "doppelt" in str(fehler.value)

    pfad2 = _schreibe(
        tmp_path,
        KOPF + _agent(name="a") + _agent(name="b"),
    )
    with pytest.raises(FarmConfigError) as fehler2:
        lade_registry(pfad2)
    assert "URL" in str(fehler2.value) and "doppelt" in str(fehler2.value)


def test_o03_nur_http_und_https(tmp_path: Path) -> None:
    pfad = _schreibe(tmp_path, KOPF + _agent(url="ftp://127.0.0.1:1"))
    with pytest.raises(FarmConfigError) as fehler:
        lade_registry(pfad)
    assert "Schema" in str(fehler.value)


def test_o04_allow_remote_verlangt_https(tmp_path: Path) -> None:
    pfad = _schreibe(tmp_path, KOPF + _agent(url="http://192.168.178.76:8801"))
    with pytest.raises(FarmConfigError) as fehler:
        lade_registry(pfad)
    assert "allow_remote" in str(fehler.value)

    pfad2 = _schreibe(
        tmp_path,
        KOPF + _agent(url="http://192.168.178.76:8801", extra="allow_remote = true"),
    )
    with pytest.raises(FarmConfigError) as fehler2:
        lade_registry(pfad2)
    assert "https" in str(fehler2.value)

    pfad3 = _schreibe(
        tmp_path,
        KOPF + _agent(url="https://192.168.178.76:8801", extra="allow_remote = true"),
    )
    registry = lade_registry(pfad3)
    assert registry.names() == ["uebersetzer"]


def test_o05_zu_viele_arbeiter(tmp_path: Path) -> None:
    viel = KOPF.replace("max_workers = 8", "max_workers = 1")
    pfad = _schreibe(
        tmp_path, viel + _agent(name="a") + _agent(name="b", url="http://127.0.0.1:8802")
    )
    with pytest.raises(FarmConfigError) as fehler:
        lade_registry(pfad)
    assert "höchstens" in str(fehler.value) and "2" in str(fehler.value)


def test_o06_farm_agents_hat_genau_vier_felder_ohne_token(tmp_path: Path, karte: int) -> None:
    pfad = _schreibe(
        tmp_path,
        KOPF + _agent(url=f"http://127.0.0.1:{karte}", extra='description = "Übersetzt"'),
    )
    registry = lade_registry(pfad)
    daten = json.loads(farm_agents_json(registry))
    assert daten == [
        {
            "name": "uebersetzer",
            "url": f"http://127.0.0.1:{karte}",
            "skills": ["uebersetzen-franzoesisch"],
            "erreichbar": "ja",
        }
    ]
    assert "geheim" not in farm_agents_json(registry)


def test_o06_als_werkzeug_mit_vier_feldern(tmp_path: Path, karte: int) -> None:
    """Das Werkzeug liefert dieselben vier Felder als Tabelle."""
    from skillagent.farm import farm_tools
    from skillagent.tools import Registry

    pfad = _schreibe(tmp_path, KOPF + _agent(url=f"http://127.0.0.1:{karte}"))
    registry = lade_registry(pfad)
    reg = Registry()
    reg.add_all(farm_tools(registry))
    assert reg.names() == ["farm_agents", "farm_dispatch"]

    text = reg.dispatch("farm_agents", "{}").text
    assert "uebersetzer" in text
    assert f"http://127.0.0.1:{karte}" in text
    assert "uebersetzen-franzoesisch" in text
    assert "erreichbar: ja" in text
    assert "geheim" not in text


def test_o07_erreichbarkeit_parallel_mit_frist_und_zwischenspeicher(tmp_path: Path) -> None:
    pfad = _schreibe(
        tmp_path,
        KOPF
        + _agent(name="a", url="http://127.0.0.1:1")
        + _agent(name="b", url="http://127.0.0.1:2")
        + _agent(name="c", url="http://127.0.0.1:3"),
    )
    registry = lade_registry(pfad)
    start = __import__("time").monotonic()
    ergebnis = registry.alle_erreichbar()
    dauer = __import__("time").monotonic() - start
    assert ergebnis == {"a": False, "b": False, "c": False}
    assert dauer < 3.0  # parallel, nicht dreimal 2 s

    # Zwischenspeicher: ein zweiter Aufruf fragt nicht erneut
    registry._zwischenspeicher[registry.workers[0].url] = (10_000.0, True)
    assert registry.erreichbar(registry.workers[0], jetzt=10_000.5) is True
    assert registry.erreichbar(registry.workers[0], jetzt=10_061.0) is False


def test_o33_doppelpunkt_als_trenner() -> None:
    """`agent: Auftrag` gilt als zweite Form, `Teil 1 (an: agent)` nicht."""
    from skillagent.farm import _teile_lesen

    liste = _teile_lesen("uebersetzer: Übersetze das.", ["uebersetzer", "raetsel"])
    assert not isinstance(liste, str)
    assert liste[0].agent == "uebersetzer"
    assert liste[0].auftrag == "Übersetze das."

    zwei = _teile_lesen("uebersetzer: Eins.\nraetsel: Zwei.", ["uebersetzer", "raetsel"])
    assert not isinstance(zwei, str)
    assert [t.agent for t in zwei] == ["uebersetzer", "raetsel"]

    fremd = _teile_lesen("Teil 1 (an: uebersetzer) — Text", ["uebersetzer"])
    assert isinstance(fremd, str)
    assert "Trenner" in fremd
