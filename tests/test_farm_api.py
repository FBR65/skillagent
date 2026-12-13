"""OST4 (O23–O31, O41–O45): FastAPI nur für den Orchestrator."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from skillagent.farm import lade_registry
from skillagent.farm_ablage import LaufAblage
from skillagent.farm_api import FarmService, create_app
from skillagent.farm_dispatch import FarmDispatcher

from .support.fake_peer import PruefArbeiter

GEHEIM = "test-geheimnis-mindestens-32-bytes-lang"
KOPF = """
[farm]
max_workers = 4
max_depth = 3
keep_runs = 50
"""


def _registry(tmp_path: Path, url: str) -> Any:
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


def _token(sub: str = "messung") -> str:
    import jwt

    return jwt.encode({"sub": sub, "exp": int(time.time()) + 600}, GEHEIM, algorithm="HS256")


class Fabrik:
    """Baut je Lauf einen Verteiler gegen einen Prüf-Arbeiter."""

    def __init__(self, registry: Any, url: str, **kwargs: Any) -> None:
        self.registry = registry
        self.url = url
        self.kwargs = kwargs

    def __call__(self, *, on_teil: Any = None) -> FarmDispatcher:
        return FarmDispatcher(self.registry, on_teil=on_teil, **self.kwargs)


@pytest.fixture()
def arbeiter() -> Any:
    a = PruefArbeiter(antwort="**Ergebnis**\n36").start()
    yield a
    a.stop()


def _client(tmp_path: Path, arbeiter: Any, **app_kw: Any) -> TestClient:
    registry = _registry(tmp_path, arbeiter.url)
    service = FarmService(
        Fabrik(registry, arbeiter.url, total_budget_s=5),
        ablage=LaufAblage(tmp_path / "state", keep_runs=50),
        max_parts=4,
        total_budget_s=5,
    )
    app = create_app(service, secret=GEHEIM, **app_kw)
    return TestClient(app)


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {_token()}"}


def test_o23_vier_pfade_und_keine_arbeiterroute(tmp_path: Path, arbeiter: Any) -> None:
    client = _client(tmp_path, arbeiter)
    pfade = {p for p in client.get("/openapi.json", headers=_auth()).json()["paths"]}
    assert pfade == {
        "/health",
        "/farm/agenten",
        "/farm/laeufe",
        "/auftrag",
        "/auftrag/{run_id}",
    }


def test_o24_ohne_token_401_health_frei(tmp_path: Path, arbeiter: Any) -> None:
    client = _client(tmp_path, arbeiter)
    assert client.get("/health").status_code == 200
    assert client.get("/farm/agenten").status_code == 401
    assert client.post("/auftrag", json={"auftrag": "x"}).status_code == 401
    falsch = {"Authorization": "Bearer falsch"}
    assert client.get("/farm/agenten", headers=falsch).status_code == 401


def test_o24_subjektliste(tmp_path: Path, arbeiter: Any) -> None:
    client = _client(tmp_path, arbeiter, subjects=("erlaubt",))
    assert client.get("/farm/agenten", headers=_auth()).status_code == 401
    import jwt

    gueltig = jwt.encode(
        {"sub": "erlaubt", "exp": int(time.time()) + 60}, GEHEIM, algorithm="HS256"
    )
    assert (
        client.get("/farm/agenten", headers={"Authorization": f"Bearer {gueltig}"}).status_code
        == 200
    )


def test_o25_warte_true_liefert_ergebnis(tmp_path: Path, arbeiter: Any) -> None:
    client = _client(tmp_path, arbeiter)
    antwort = client.post(
        "/auftrag", json={"auftrag": "Löse das Rätsel.", "warte": True}, headers=_auth()
    )
    assert antwort.status_code == 200
    daten = antwort.json()
    assert daten["status"] == "fertig"
    assert "## Auftrag" in (daten["ergebnis"] or "")


def test_o25_warte_false_liefert_kennung(tmp_path: Path, arbeiter: Any) -> None:
    client = _client(tmp_path, arbeiter)
    antwort = client.post("/auftrag", json={"auftrag": "x", "warte": False}, headers=_auth())
    assert antwort.status_code == 200
    assert antwort.json()["status"] == "angenommen"
    assert len(antwort.json()["run_id"]) == 12


def test_o25_leerer_auftrag_422(tmp_path: Path, arbeiter: Any) -> None:
    client = _client(tmp_path, arbeiter)
    assert client.post("/auftrag", json={"auftrag": "  "}, headers=_auth()).status_code == 422


def test_o26_zustand_und_fehlerfaelle(tmp_path: Path, arbeiter: Any) -> None:
    client = _client(tmp_path, arbeiter)
    lauf = client.post("/auftrag", json={"auftrag": "x", "warte": False}, headers=_auth()).json()
    time.sleep(0.4)
    daten = client.get(f"/auftrag/{lauf['run_id']}", headers=_auth()).json()
    assert daten["status"] in ("laeuft", "fertig")

    unbekannt = client.get("/auftrag/0123456789ab", headers=_auth())
    assert unbekannt.status_code == 404
    assert unbekannt.json()["error"]["code"] == "unbekannt"

    form = client.get("/auftrag/xyz", headers=_auth())
    assert form.status_code == 422


def test_o28_rumpfgrenze(tmp_path: Path, arbeiter: Any) -> None:
    client = _client(tmp_path, arbeiter, max_body_bytes=100)
    antwort = client.post("/auftrag", json={"auftrag": "x" * 500}, headers=_auth())
    assert antwort.status_code == 413


def test_o27_host_pruefung(tmp_path: Path, arbeiter: Any) -> None:
    client = _client(tmp_path, arbeiter, allowed_hosts=("testserver",))
    assert client.get("/health").status_code == 200
    fremd = client.get("/health", headers={"Host": "evil.example"})
    assert fremd.status_code == 421


def test_o41_o42_strom_mit_ereignissen_und_lebenzeichen(tmp_path: Path, arbeiter: Any) -> None:
    client = _client(tmp_path, arbeiter, ping_s=0.2)
    with client.stream(
        "POST", "/auftrag", json={"auftrag": "x", "strom": True}, headers=_auth()
    ) as antwort:
        assert antwort.status_code == 200
        assert antwort.headers["content-type"].startswith("text/event-stream")
        zeilen = [z for z in antwort.iter_lines() if z.strip()]
    roh = "\n".join(zeilen)
    assert '"typ": "start"' in roh
    assert '"typ": "ende"' in roh
    assert "[DONE]" in roh


def test_o45_strom_und_warte_422(tmp_path: Path, arbeiter: Any) -> None:
    client = _client(tmp_path, arbeiter)
    antwort = client.post(
        "/auftrag", json={"auftrag": "x", "strom": True, "warte": True}, headers=_auth()
    )
    assert antwort.status_code == 422


def test_o23_agenten_liest_nur_das_verzeichnis(tmp_path: Path, arbeiter: Any) -> None:
    client = _client(tmp_path, arbeiter)
    daten = client.get("/farm/agenten", headers=_auth()).json()
    assert daten["agenten"][0]["name"] == "a0"
    assert "token" not in json.dumps(daten)


def test_o29_budget_setzt_code(tmp_path: Path) -> None:
    """Läuft das Budget ab, ist der Auftrag `fertig` mit `code: budget` (O29)."""
    langsam = PruefArbeiter(antwort="spät", verzoegerung_s=2.0).start()
    try:
        registry = _registry(tmp_path, langsam.url)
        service = FarmService(
            Fabrik(registry, langsam.url, total_budget_s=0.3),
            ablage=LaufAblage(tmp_path / "state"),
            total_budget_s=0.3,
        )
        app = create_app(service, secret=GEHEIM)
        client = TestClient(app)
        antwort = client.post("/auftrag", json={"auftrag": "x", "warte": True}, headers=_auth())
        daten = antwort.json()
        assert daten["status"] == "fertig"
        assert daten["code"] == "budget"
    finally:
        langsam.stop()


def test_o43_fehler_nach_dem_ersten_byte_kommt_als_ereignis(tmp_path: Path) -> None:
    """Ein Fehler im Lauf erscheint als `fehler`-Ereignis, nicht als Statuscode (O43)."""
    from skillagent.farm_dispatch import FarmDispatchError

    class KaputteFabrik(Fabrik):
        def __call__(self, *, on_teil: Any = None) -> Any:
            class Kaputt:
                registry = self.registry

                def dispatch(self, *a: Any, **k: Any) -> Any:
                    raise FarmDispatchError("Testfehler")

                def beende(self, *a: Any, **k: Any) -> None:
                    pass

            return Kaputt()

    registry = _registry(tmp_path, "http://127.0.0.1:1")
    service = FarmService(
        KaputteFabrik(registry, "http://127.0.0.1:1"), ablage=LaufAblage(tmp_path / "state")
    )
    client = TestClient(create_app(service, secret=GEHEIM, ping_s=0.1))
    with client.stream(
        "POST", "/auftrag", json={"auftrag": "x", "strom": True}, headers=_auth()
    ) as antwort:
        assert antwort.status_code == 200
        roh = "\n".join(z for z in antwort.iter_lines() if z.strip())
    assert '"typ": "fehler"' in roh
    assert "[DONE]" in roh


def test_o30_serve_ohne_schluessel_exit1(tmp_path: Path, monkeypatch: Any) -> None:
    """Ohne api.jwt_secret endet `farm serve` mit Exitcode 1 und Hinweis (O30)."""
    from skillagent.cli import main

    monkeypatch.delenv("SKILLAGENT_API_JWT_SECRET", raising=False)
    pfad = tmp_path / "farm.toml"
    pfad.write_text(
        KOPF + '[[agent]]\nname = "a0"\nurl = "http://127.0.0.1:1"\ntoken = "t"\nskills = ["s"]\n',
        encoding="utf-8",
    )
    code = main(["farm", "serve", "--registry", str(pfad)])
    assert code == 1


def test_o31_token_mit_schluessel(tmp_path: Path, monkeypatch: Any, capsys: Any) -> None:
    """`farm token` gibt ein HS256-Token mit sub und exp aus (O31)."""
    import jwt

    from skillagent.cli import main

    monkeypatch.setenv("SKILLAGENT_API_JWT_SECRET", GEHEIM)
    pfad = tmp_path / "farm.toml"
    pfad.write_text(
        KOPF + '[[agent]]\nname = "a0"\nurl = "http://127.0.0.1:1"\ntoken = "t"\nskills = ["s"]\n',
        encoding="utf-8",
    )
    assert main(["farm", "token", "--subject", "alice", "--registry", str(pfad)]) == 0
    token = capsys.readouterr().out.strip()
    daten = jwt.decode(token, GEHEIM, algorithms=["HS256"])
    assert daten["sub"] == "alice"
    assert daten["exp"] > int(time.time())


def test_o31_agenten_ueber_die_cli(tmp_path: Path, arbeiter: Any, capsys: Any) -> None:
    """`farm agents` listet das Verzeichnis ohne Token (O06, O23)."""
    from skillagent.cli import main

    pfad = tmp_path / "farm.toml"
    pfad.write_text(
        KOPF + f'[[agent]]\nname = "a0"\nurl = "{arbeiter.url}"\ntoken = "t"\nskills = ["s"]\n',
        "utf-8",
    )
    assert main(["farm", "agents", "--registry", str(pfad)]) == 0
    aus = capsys.readouterr().out
    assert "a0" in aus and "erreichbar: ja" in aus


def test_o38_teile_aus_dem_rumpf(tmp_path: Path, arbeiter: Any) -> None:
    """`teile` im Rumpf: eine Zeile je Arbeiter, beide Teile im Ergebnis (O38)."""
    client = _client(tmp_path, arbeiter)
    antwort = client.post(
        "/auftrag",
        json={
            "auftrag": "Übersetze das Rätsel.",
            "teile": "a0 | Löse das Rätsel.\na0 | Prüfe die Lösung.",
            "warte": True,
        },
        headers=_auth(),
    )
    assert antwort.status_code == 200
    daten = antwort.json()
    assert daten["status"] == "fertig"
    assert (daten["ergebnis"] or "").count("- a0: ok") == 2
