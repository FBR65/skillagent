"""Optional HTTP API (FastAPI). Loaded only by `serve --http` (SPEC §4.4, R77–R94)."""

import asyncio
import json
import re
import threading
import time
import uuid
from collections.abc import Callable
from typing import Any

from skillagent.config import AgentConfig, ConfigError
from skillagent.memory import ToolLogger
from skillagent.tools import PENDING_APPROVAL

ALLOWED_NAME = re.compile(r"[^A-Za-z0-9._-]")
MAX_SESSION_FILE = 64
FASTAPI_HINT = "FastAPI ist nicht installiert: uv sync --extra http"


class ApiUnavailable(RuntimeError):
    """FastAPI or PyJWT is missing; `serve --http` cannot start."""


class _Abweisung(Exception):
    """A failed authentication, raised inside the token check."""


class _Fehler(Exception):
    """Carries an HTTP status out of a handler."""

    def __init__(self, status: int, text: str) -> None:
        super().__init__(text)
        self.status = status
        self.text = text


def _imports() -> tuple[Any, Any]:
    """Import FastAPI and PyJWT, or raise `ApiUnavailable` with a German hint."""
    try:
        import fastapi
        import jwt
    except ImportError as exc:
        raise ApiUnavailable(FASTAPI_HINT) from exc
    return fastapi, jwt


def _clean(value: str) -> str:
    """Reduce a free string to the character set of a file name."""
    return ALLOWED_NAME.sub("_", value)


def session_name(sub: str, name: str) -> str:
    """Build `http-<sub>-<name>`, at most 64 characters (R87, R92, N16)."""
    sub_teil = _clean(sub)[:24] or "anon"
    praefix = f"http-{sub_teil}-"
    frei = _clean(name).strip("._-") or "default"
    return praefix + frei[: MAX_SESSION_FILE - len(praefix)]


def check_session_name(name: str) -> None:
    """Refuse a session name that could leave the session directory (R87)."""
    if any(zeichen in name for zeichen in ("/", "\\")) or ".." in name:
        raise ValueError(
            "Der Sitzungsname darf weder Pfadtrenner (/, \\) noch '..' enthalten. "
            "Erlaubte Zeichen: Buchstaben, Ziffern, Punkt, Bindestrich, Unterstrich."
        )


class _Runner:
    """Runs one agent turn per request: thread, semaphore, one lock per session (R83, R89)."""

    def __init__(self, config: AgentConfig, factory: Callable[[str], Any]) -> None:
        """Keep the factory and the limits from the configuration."""
        self.config = config
        self.factory = factory
        self.slots = threading.BoundedSemaphore(max(1, config.api_max_concurrent_runs))
        self.locks: dict[str, threading.Lock] = {}
        self.locks_guard = threading.Lock()
        self._tools = -1

    def _lock(self, session: str) -> threading.Lock:
        """One lock per session, shared by every request of this process."""
        with self.locks_guard:
            return self.locks.setdefault(session, threading.Lock())

    def tool_count(self) -> int:
        """Count the registered tools once and remember the number (R77)."""
        with self.locks_guard:
            if self._tools < 0:
                registry = getattr(self.factory("http-zaehlung"), "registry", None)
                self._tools = len(registry.names()) if registry is not None else 0
            return self._tools

    def run(self, session: str, question: str) -> tuple[str, str, int]:
        """Run the loop synchronously; returns text, stop reason and steps."""
        with self.slots, self._lock(session):
            agent = self.factory(session)
            antwort = agent.ask(question)
            store = getattr(agent, "store", None)
            schritte = (
                len(
                    [zeile for zeile in store.messages(session) if zeile.get("role") == "assistant"]
                )
                if store is not None
                else 1
            )
            return str(antwort.text), str(antwort.stop_reason), schritte

    def trace(self, session: str) -> list[dict[str, Any]]:
        """Tool calls of this session from the tool log (R20)."""
        return [
            {"name": zeile["tool"], "ok": zeile["ok"], "ms": zeile["ms"]}
            for zeile in ToolLogger(self.config.memory_dir).lines()
            if zeile.get("session") == session
        ]


def _openai_error(status: int, message: str) -> Any:
    """One error in the shape foreign clients expect (R94)."""
    from fastapi.responses import JSONResponse

    return JSONResponse(
        status_code=status,
        content={"error": {"message": message, "type": "invalid_request_error", "code": status}},
    )


def is_pending(text: str) -> bool:
    """Report whether an answer says that a write waited for approval (R80)."""
    return PENDING_APPROVAL in text


def _pruefe(jwt: Any, token: str, secret: str, subjects: tuple[str, ...]) -> str:
    """Check one token: signature, expiry, subject (R81, N15)."""
    try:
        daten = jwt.decode(token, secret, algorithms=["HS256"], options={"require": ["exp"]})
    except jwt.PyJWTError:
        raise _Fehler(401, "Der Token ist ungültig oder abgelaufen.") from None
    sub = str(daten.get("sub") or "")
    if not sub:
        raise _Fehler(401, "Dem Token fehlt die Angabe sub.")
    if subjects and sub not in subjects:
        raise _Fehler(401, f"Der Token-Inhaber {sub!r} ist nicht zugelassen.")
    return sub


def _sitzung(sub: str, name: Any) -> str:
    """Session name of one request (R87, R92)."""
    if name is None or str(name).strip() == "":
        return session_name(sub, f"t-{int(time.time() * 1000)}")
    check_session_name(str(name))
    return session_name(sub, str(name))


def build_app(
    config: AgentConfig,
    *,
    agent_factory: Callable[[str], Any] | None = None,
    jwt_secret: str | None = None,
    a2a_app: Any | None = None,
) -> Any:
    """Build the FastAPI application that also serves the existing A2A app (R77)."""
    _fastapi, jwt = _imports()
    secret = config.api_jwt_secret if jwt_secret is None else jwt_secret
    if not secret:
        raise ConfigError(
            "Für die HTTP-API fehlt der Schlüssel. Setze SKILLAGENT_API_JWT_SECRET "
            "([api] jwt_secret), sonst wäre jeder Aufruf unsigniert."
        )

    from fastapi import Depends, FastAPI, Request
    from fastapi.responses import JSONResponse
    from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

    if agent_factory is None:
        from skillagent.cli import build_agent

        agent_factory = lambda session: build_agent(config, session)  # noqa: E731
    lauf = _Runner(config, agent_factory)
    app = FastAPI(title="skillagent", version="0.1.0")
    wache = HTTPBearer(auto_error=False)

    def angemeldet(
        credentials: HTTPAuthorizationCredentials | None = Depends(wache),  # noqa: B008
    ) -> str:
        """Check signature, expiry and subject of the JWT (R81, N15)."""
        if credentials is None:
            raise _Fehler(401, "Kein Token. Setze den Kopf Authorization: Bearer <token>.")
        return _pruefe(jwt, credentials.credentials, secret, config.api_jwt_subjects)

    @app.middleware("http")
    async def pruefungen(request: Any, call_next: Any) -> Any:
        """Host check (R88) and body limit (R79) before any handler runs."""
        erlaubt = {f"{config.a2a_host}:{config.a2a_port}", f"localhost:{config.a2a_port}"}
        host = request.headers.get("host", "")
        if host not in erlaubt:
            return JSONResponse(
                status_code=421,
                content={"fehler": f"Unbekannter Host {host!r}. Erlaubt: {sorted(erlaubt)}"},
            )
        if request.url.path in {"/docs", "/redoc", "/openapi.json"}:
            token = request.headers.get("authorization", "")
            if not token.lower().startswith("bearer "):
                return JSONResponse(
                    status_code=401,
                    content={"fehler": "Kein Token. Setze den Kopf Authorization: Bearer <token>."},
                )
            try:
                _pruefe(jwt, token.split(" ", 1)[1], secret, config.api_jwt_subjects)
            except _Fehler as fehler:
                return JSONResponse(status_code=fehler.status, content={"fehler": fehler.text})
        laenge = request.headers.get("content-length")
        if laenge is not None and laenge.isdigit() and int(laenge) > config.api_max_body_bytes:
            return JSONResponse(
                status_code=413, content={"fehler": "Der Anfragerumpf ist zu groß."}
            )
        return await call_next(request)

    @app.exception_handler(_Fehler)
    async def fehler_handler(request: Any, exc: Any) -> Any:
        """Answer errors in the shape of the path (R94)."""
        if request.url.path.startswith("/v1/"):
            return _openai_error(exc.status, exc.text)
        return JSONResponse(status_code=exc.status, content={"fehler": exc.text})

    @app.get("/health")
    def health() -> dict[str, Any]:
        """Liveness without a token (R77)."""
        return {"status": "ok", "modell": config.model, "werkzeuge": lauf.tool_count()}

    async def _rumpf(request: Any, erlaubt: set[str]) -> dict[str, Any]:
        """Read and validate the JSON body; unknown fields are refused (R79)."""
        roh = await request.body()
        try:
            daten = json.loads(roh or b"{}")
        except ValueError:
            raise _Fehler(422, "Der Rumpf ist kein gültiges JSON.") from None
        if not isinstance(daten, dict):
            raise _Fehler(422, "Der Rumpf muss ein JSON-Objekt sein.")
        unbekannt = sorted(set(daten) - erlaubt)
        if unbekannt:
            raise _Fehler(422, f"Unbekannte Felder: {unbekannt}.")
        return daten

    @app.post("/chat")
    async def chat(request: Request, sub: str = Depends(angemeldet)) -> Any:  # noqa: B008
        """One question in one session, with the tool trace (R78–R80)."""
        rumpf = await _rumpf(request, {"frage", "sitzung"})
        frage = str(rumpf.get("frage", "")).strip()
        if not frage:
            raise _Fehler(422, "Das Feld frage darf nicht leer sein.")
        try:
            sitzung = _sitzung(sub, rumpf.get("sitzung"))
        except ValueError as fehler:
            raise _Fehler(422, str(fehler)) from None
        text, stop, schritte = await asyncio.to_thread(lauf.run, sitzung, frage)
        return {
            "antwort": text,
            "schritte": schritte,
            "stop_reason": stop,
            "sitzung": sitzung,
            "werkzeuge": lauf.trace(sitzung),
        }

    @app.get("/v1/models")
    def models(_sub: str = Depends(angemeldet)) -> dict[str, Any]:  # noqa: B008
        """One static model entry, so a foreign client finds this agent (R93)."""
        return {
            "object": "list",
            "data": [{"id": "skillagent", "object": "model", "owned_by": "skillagent"}],
        }

    @app.post("/v1/chat/completions")
    async def completions(request: Request, sub: str = Depends(angemeldet)) -> Any:  # noqa: B008
        """OpenAI-compatible view of the same agent (R84, R85)."""
        rumpf = await _rumpf(
            request,
            {
                "model",
                "messages",
                "user",
                "max_tokens",
                "temperature",
                "n",
                "stop",
                "tools",
                "tool_choice",
                "functions",
                "stream",
            },
        )
        for verboten in ("tools", "tool_choice", "functions"):
            if verboten in rumpf:
                raise _Fehler(
                    422,
                    "Die Fassade führt keine Werkzeuge des Aufrufers aus. "
                    f"Entferne das Feld {verboten!r}.",
                )
        if rumpf.get("stream") is True:
            raise _Fehler(422, "Dieser Agent streamt nicht. Entferne stream: true.")
        nachrichten = rumpf.get("messages")
        if not isinstance(nachrichten, list) or not nachrichten:
            raise _Fehler(422, "Das Feld messages fehlt oder ist leer.")
        fragen = [
            str(eintrag.get("content", ""))
            for eintrag in nachrichten
            if isinstance(eintrag, dict) and eintrag.get("role") == "user"
        ]
        if not fragen:
            raise _Fehler(422, "messages enthält keine Nachricht mit role: user.")
        frage = fragen[-1].strip()
        if not frage:
            raise _Fehler(422, "Die letzte user-Nachricht ist leer.")
        try:
            sitzung = _sitzung(sub, rumpf.get("user"))
        except ValueError as fehler:
            raise _Fehler(422, str(fehler)) from None
        text, stop, _schritte = await asyncio.to_thread(lauf.run, sitzung, frage)
        return {
            "id": f"chatcmpl-{uuid.uuid4()}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": "skillagent",
            "choices": [
                {
                    "index": 0,
                    "finish_reason": stop,
                    "message": {"role": "assistant", "content": text},
                }
            ],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        }

    if a2a_app is None:
        from skillagent.a2a_server import A2AApp
        from skillagent.a2a_tasks import TaskStore

        a2a_app = A2AApp(
            config,
            store=TaskStore(config.memory_dir),
            agent_factory=agent_factory,
            skills=[],
            streaming=True,
        ).app()
    app.mount("/", a2a_app)
    return app
