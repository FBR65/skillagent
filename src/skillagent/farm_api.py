"""OST4 (O23–O31, O41–O45): FastAPI-Schnittstelle, die nur mit dem Orchestrator spricht."""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from skillagent.farm_ablage import LaufAblage
from skillagent.farm_dispatch import FarmDispatcher, Teil, zusammensetzen

try:  # nur nötig, wenn die Farm-API benutzt wird
    import fastapi
    import jwt
    from fastapi import Request
    from fastapi.responses import JSONResponse, StreamingResponse
except ImportError as importfehler:  # pragma: no cover - nur ohne Extra
    raise ImportError("FastAPI ist nicht installiert: uv sync --extra http") from importfehler

LAUF_ID = re.compile(r"^[0-9a-f]{12}$")
FASTAPI_HINT = "FastAPI ist nicht installiert: uv sync --extra http"


class FarmApiUnavailable(Exception):
    """FastAPI oder PyJWT fehlen."""


@dataclass
class Lauf:
    """Zustand eines Auftrags (O26)."""

    run_id: str
    auftrag: str
    status: str = "laeuft"
    ergebnis: str | None = None
    code: str | None = None
    teile: list[dict[str, Any]] = field(default_factory=list)
    fertig: threading.Event = field(default_factory=threading.Event)

    def als_dict(self) -> dict[str, Any]:
        """Form für die Schnittstelle."""
        return {
            "run_id": self.run_id,
            "status": self.status,
            "ergebnis": self.ergebnis,
            "code": self.code,
        }


class FarmService:
    """Führt Aufträge aus und hält ihren Zustand (O25, O26, O41)."""

    def __init__(
        self,
        verteiler_factory: Any,
        *,
        ablage: LaufAblage,
        max_parts: int = 8,
        total_budget_s: float = 240.0,
        still_seit_s: float = 300.0,
    ) -> None:
        """Merke die Fabrik (je Lauf ein Verteiler) und die Ablage."""
        self.verteiler_factory = verteiler_factory
        self.ablage = ablage
        self.max_parts = max_parts
        self.total_budget_s = total_budget_s
        self.still_seit_s = still_seit_s
        self._laeufe: dict[str, Lauf] = {}
        self._sperre = threading.Lock()

    def teile_aus(self, roh: Any) -> list[Teil] | None:
        """Teile aus `agent | Auftragstext`, falls der Auftrag sie mitbringt (O38)."""
        if isinstance(roh, list):
            return [
                Teil(agent=str(t.get("agent")), auftrag=str(t.get("auftrag")), seq=i + 1)
                for i, t in enumerate(roh)
                if isinstance(t, dict) and t.get("agent") and t.get("auftrag")
            ] or None
        if isinstance(roh, str) and "|" in roh:
            teile: list[Teil] = []
            for zeile in roh.splitlines():
                name, trenner, auftrag = zeile.partition("|")
                if trenner and auftrag.strip():
                    teile.append(
                        Teil(agent=name.strip(), auftrag=auftrag.strip(), seq=len(teile) + 1)
                    )
            return teile or None
        return None

    def hole(self, run_id: str) -> Lauf | None:
        """Lauf nach Kennung."""
        with self._sperre:
            return self._laeufe.get(run_id)

    def starte(self, auftrag: str, teile: list[Teil] | None = None) -> Lauf:
        """Neuen Lauf beginnen; läuft im Hintergrund (O25)."""
        run_id = uuid.uuid4().hex[:12]
        lauf = Lauf(run_id=run_id, auftrag=auftrag)
        with self._sperre:
            self._laeufe[run_id] = lauf
        threading.Thread(target=self._arbeite, args=(lauf, teile or []), daemon=True).start()
        return lauf

    def _arbeite(self, lauf: Lauf, teile: list[Teil]) -> None:
        """Ein Auftrag: verteilen, prüfen, zusammensetzen (O19, O29, O41)."""
        if not teile:
            teile = [Teil(agent=name, auftrag=lauf.auftrag) for name in self._agenten()[:1]]
        self.ablage.beginne(lauf.run_id, auftrag=lauf.auftrag, depth=0)
        verteiler: FarmDispatcher = self.verteiler_factory(on_teil=lauf.teile.append)
        verteiler.ablage = self.ablage
        try:
            ergebnis = verteiler.dispatch(
                teile[: self.max_parts], run_id=lauf.run_id, auftrag=lauf.auftrag
            )
        except Exception as fehler:  # noqa: BLE001 - jede Störung wird zum Fehlerzustand
            lauf.status = "fehler"
            lauf.code = "fehler"
            lauf.ergebnis = str(fehler)
            lauf.fertig.set()
            return
        ergebnis_text = "\n\n".join(
            str(t.get("text") or "") for t in ergebnis["teile"] if t.get("status") == "ok"
        )
        text = zusammensetzen(lauf.auftrag, ergebnis, ergebnis_text)
        if lauf.code == "abbruch":  # O44: der Aufrufer ist weg, kein ergebnis.md
            lauf.ergebnis = text
            lauf.fertig.set()
            return
        lauf.ergebnis = text
        lauf.status = "fertig"
        if ergebnis.get("budget"):
            lauf.code = "budget"
        verteiler.beende(lauf.run_id, text)
        lauf.fertig.set()

    def _agenten(self) -> list[str]:
        """Namen der Arbeiter aus dem Verzeichnis der Fabrik."""
        registry = getattr(self.verteiler_factory, "registry", None)
        if registry is None:
            return []
        return list(registry.names())


def _teil_ereignis(teil: dict[str, Any]) -> str:
    """Eine SSE-Zeile für ein fertiges Teil (O41)."""
    daten = {"typ": "teil", "agent": teil.get("agent"), "status": teil.get("status")}
    return f"data: {json.dumps(daten)}\n\n"


def _fehler(code: int, nachricht: str, art: str, kennung: str) -> tuple[dict[str, Any], int]:
    """Fehlerform aus O27."""
    return {"error": {"message": nachricht, "type": art, "code": kennung}}, code


def create_app(
    service: FarmService,
    *,
    secret: str,
    subjects: tuple[str, ...] = (),
    allowed_hosts: tuple[str, ...] = (),
    ping_s: float = 15.0,
    max_body_bytes: int = 65536,
) -> Any:
    """Baue die FastAPI-Anwendung: vier Pfade, keiner zu einem Arbeiter (O23)."""
    app = fastapi.FastAPI(title="skillagent farm", version="0.1.0")

    def pruefe_host(host: str | None) -> bool:
        if not allowed_hosts:
            return True
        if not host:
            return False
        gast = host.split(":")[0]
        return any(
            host == muster or (muster.endswith(":*") and gast == muster[:-2])
            for muster in allowed_hosts
        )

    def pruefe_token(kopf: str | None) -> tuple[str, str | None]:
        """Liefert (sub, fehlerhinweis)."""
        if not kopf or not kopf.lower().startswith("bearer "):
            return "", "Token fehlt"
        roh = kopf.split(" ", 1)[1].strip()
        try:
            daten = jwt.decode(roh, secret, algorithms=["HS256"])
        except Exception:  # noqa: BLE001 - jede Prüfung endet in 401
            return "", "Token ungültig"
        sub = str(daten.get("sub") or "")
        if subjects and sub not in subjects:
            return "", "Token ungültig"
        return sub, None

    @app.middleware("http")
    async def grenzen(request: Request, call_next: Any) -> Any:
        if not pruefe_host(request.headers.get("host")):
            inhalt, code = _fehler(421, "Host nicht erlaubt", "host", "host")
            return JSONResponse(inhalt, status_code=code)
        laenge = request.headers.get("content-length")
        if laenge and int(laenge) > max_body_bytes:
            inhalt, code = _fehler(413, "Anfrage zu groß", "rumpf", "zu_gross")
            return JSONResponse(inhalt, status_code=code)
        return await call_next(request)

    def autorisiert(request: Request) -> tuple[str | None, Any]:
        sub, fehler = pruefe_token(request.headers.get("authorization"))
        if fehler:
            inhalt, code = _fehler(401, fehler, "auth", "token")
            return None, JSONResponse(inhalt, status_code=code)
        return sub, None

    @app.get("/health")
    def health() -> dict[str, Any]:
        """Ohne Token erreichbar (O23, O24)."""
        return {"status": "ok"}

    @app.get("/farm/agenten")
    def agenten(request: Request) -> Any:
        """Nur das Verzeichnis, kein Aufruf an einen Arbeiter (O06, O23)."""
        _, fehlerantwort = autorisiert(request)
        if fehlerantwort is not None:
            return fehlerantwort
        registry = getattr(service.verteiler_factory, "registry", None)
        if registry is None:
            return {"agenten": []}
        return {
            "agenten": [
                {"name": w.name, "url": w.url, "skills": list(w.skills)} for w in registry.workers
            ]
        }

    @app.get("/farm/laeufe")
    def laeufe(request: Request) -> Any:
        """Übersicht aller Läufe aus der Ablage, ohne Arbeiter anzufassen (O46)."""
        _, fehlerantwort = autorisiert(request)
        if fehlerantwort is not None:
            return fehlerantwort
        return {"laeufe": service.ablage.uebersicht(still_seit_s=service.still_seit_s)}

    @app.post("/auftrag")
    def auftrag(request: Request, rumpf: dict[str, Any]) -> Any:
        """Auftrag annehmen: Strom, Warten oder Kennung (O25, O41, O45)."""
        _, fehlerantwort = autorisiert(request)
        if fehlerantwort is not None:
            return fehlerantwort
        text = str(rumpf.get("auftrag") or "").strip()
        if not text:
            inhalt, code = _fehler(422, "Der Auftrag ist leer", "auftrag", "leer")
            return JSONResponse(inhalt, status_code=code)
        strom = bool(rumpf.get("strom", False))
        warte = bool(rumpf.get("warte", not strom))
        if strom and warte:
            inhalt, code = _fehler(422, "strom und warte schließen sich aus", "auftrag", "beides")
            return JSONResponse(inhalt, status_code=code)

        teile = service.teile_aus(rumpf.get("teile"))
        lauf = service.starte(text, teile)
        if strom:
            return StreamingResponse(_strom(lauf), media_type="text/event-stream")
        if not warte:
            return {"run_id": lauf.run_id, "status": "angenommen"}
        if not lauf.fertig.wait(timeout=service.total_budget_s + 5):
            lauf.status, lauf.code = "fehler", "frist"
        return lauf.als_dict()

    def _strom(lauf: Lauf) -> Iterator[str]:
        """Ereignisse `start`, `teil`, `ende`, `[DONE]`, dazwischen Lebenszeichen (O41–O44)."""
        try:
            yield f"data: {json.dumps({'typ': 'start', 'run_id': lauf.run_id})}\n\n"
            yield from _verlauf(lauf)
        except GeneratorExit:
            # O44: der Aufrufer hat abgebrochen; kein Ergebnis schreiben
            lauf.status, lauf.code = "fehler", "abbruch"
            raise

    def _verlauf(lauf: Lauf) -> Iterator[str]:
        """Der laufende Teil des Stroms."""
        gemeldet = 0
        letztes = time.monotonic()
        while not lauf.fertig.is_set():
            while gemeldet < len(lauf.teile):
                teil = lauf.teile[gemeldet]
                gemeldet += 1
                yield _teil_ereignis(teil)
            if time.monotonic() - letztes >= ping_s:
                letztes = time.monotonic()
                yield ": ping\n\n"
            lauf.fertig.wait(timeout=0.1)
        while gemeldet < len(lauf.teile):
            teil = lauf.teile[gemeldet]
            gemeldet += 1
            yield _teil_ereignis(teil)
        if lauf.status == "fehler":
            fehler = {"typ": "fehler", "message": lauf.ergebnis or "Fehler", "code": lauf.code}
            yield f"data: {json.dumps(fehler)}\n\n"
        else:
            ende = {
                "typ": "ende",
                "status": lauf.status,
                "ergebnis": lauf.ergebnis,
                "code": lauf.code,
            }
            yield f"data: {json.dumps(ende)}\n\n"
        yield "data: [DONE]\n\n"

    @app.get("/auftrag/{run_id}")
    def auftrag_holen(request: Request, run_id: str) -> Any:
        """Zustand eines Auftrags (O26)."""
        _, fehlerantwort = autorisiert(request)
        if fehlerantwort is not None:
            return fehlerantwort
        if not LAUF_ID.match(run_id):
            inhalt, code = _fehler(422, "Kennung hat die falsche Form", "kennung", "form")
            return JSONResponse(inhalt, status_code=code)
        lauf = service.hole(run_id)
        if lauf is not None:
            return lauf.als_dict()
        if service.ablage.ordner(run_id).exists():
            inhalt, code = _fehler(404, "Lauf wurde aufgeräumt", "kennung", "aufgeraeumt")
            return JSONResponse(inhalt, status_code=code)
        inhalt, code = _fehler(404, "Unbekannte Kennung", "kennung", "unbekannt")
        return JSONResponse(inhalt, status_code=code)

    return app
