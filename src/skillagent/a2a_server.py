"""A2A 1.0 server (JSON-RPC binding)."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route

from skillagent.a2a_tasks import (
    TASK_STATE_FAILED,
    TASK_STATE_WORKING,
    TERMINAL_STATES,
    TaskStore,
)
from skillagent.config import AgentConfig
from skillagent.farm_context import loesche_lauf, setze_lauf

AgentFactory = Callable[[str], Any]

A2A_VERSION = "1.0"
STREAM_TIMEOUT_S = 30.0
SUPPORTED_VERSIONS = {"1.0"}
ERRORS = {
    -32001: "TaskNotFoundError",
    -32002: "TaskNotCancelableError",
    -32004: "UnsupportedOperationError",
    -32009: "VersionNotSupportedError",
    -32600: "InvalidRequest",
    -32601: "MethodNotFound",
    -32602: "InvalidParams",
}


class A2AApp:
    """The HTTP application: agent card plus JSON-RPC endpoint."""

    def __init__(
        self,
        config: AgentConfig,
        *,
        store: TaskStore,
        agent_factory: AgentFactory,
        skills: list[dict[str, Any]] | None = None,
        streaming: bool = False,
        ping_s: float = 15.0,
        task_deadline_s: float | None = None,
        farm_runs: Any | None = None,
        farm_max_depth: int = 3,
    ) -> None:
        """Wire the server; nothing listens yet."""
        self.config = config
        self.store = store
        self.agent_factory = agent_factory
        self.skills = skills or []
        self.streaming = streaming
        self.ping_s = max(0.05, float(ping_s))
        self.task_deadline_s = (
            float(task_deadline_s)
            if task_deadline_s is not None
            else float(config.a2a_task_deadline_s)
        )
        self.farm_runs = farm_runs
        self.farm_max_depth = int(farm_max_depth)
        self.task_started: dict[str, float] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()

    # ------------------------------------------------------------------ Karte

    def card(self) -> dict[str, Any]:
        """Build the agent card (R45)."""
        return {
            "name": self.config.a2a_name,
            "description": self.config.a2a_description,
            "version": "0.1.0",
            "supportedInterfaces": [
                {
                    "url": f"http://{self.config.a2a_host}:{self.config.a2a_port}"
                    f"{self.config.a2a_rpc_path}",
                    "protocolBinding": "JSONRPC",
                    "protocolVersion": A2A_VERSION,
                }
            ],
            "capabilities": {
                "streaming": self.streaming,
                "pushNotifications": False,
            },
            "defaultInputModes": ["text/plain"],
            "defaultOutputModes": ["text/plain"],
            "skills": self.skills,
        }

    def app(self) -> Starlette:
        """Build the ASGI application."""
        return Starlette(
            routes=[
                Route("/.well-known/agent-card.json", self._card, methods=["GET"]),
                Route(self.config.a2a_rpc_path, self._rpc, methods=["POST"]),
            ]
        )

    # ------------------------------------------------------------------ HTTP

    async def _card(self, request: Request) -> Response:
        """Serve the agent card."""
        return JSONResponse(self.card())

    async def _rpc(self, request: Request) -> Response:
        """One JSON-RPC call (R46–R52, R60, R64, R76)."""
        roh = await request.body()
        if len(roh) > self.config.a2a_max_body_bytes:
            return JSONResponse(
                {"error": f"Anfragerumpf größer als {self.config.a2a_max_body_bytes} Bytes"},
                status_code=413,
            )
        if self.config.a2a_token and not _token_ok(request, self.config.a2a_token):
            return JSONResponse({"error": "fehlende oder falsche Anmeldung"}, status_code=401)

        try:
            body = json.loads(roh or b"{}")
        except json.JSONDecodeError:
            return _error(None, -32600, "Rumpf ist kein JSON")
        if not isinstance(body, dict):
            return _error(None, -32600, "Rumpf ist kein JSON-Objekt")

        version = request.headers.get("a2a-version", "")
        if version not in SUPPORTED_VERSIONS:
            gefunden = version or "0.3 (keine Kopfzeile)"
            return _error(
                body.get("id"),
                -32009,
                f"A2A-Version {gefunden} wird nicht unterstützt; "
                f"dieser Server spricht {A2A_VERSION}.",
            )

        method = str(body.get("method") or "")
        params = body.get("params") or {}
        kennung = body.get("id")
        if not isinstance(params, dict):
            return _error(kennung, -32602, "params muss ein Objekt sein")

        if method == "SendStreamingMessage":
            return self._start_stream(kennung, params)
        if method == "SubscribeToTask":
            return self._subscribe(kennung, params)

        handler = {
            "SendMessage": self._send_message,
            "GetTask": self._get_task,
            "ListTasks": self._list_tasks,
            "CancelTask": self._cancel_task,
            "GetExtendedAgentCard": self._extended_card,
        }.get(method)
        if handler is None:
            return _error(kennung, -32601, f"Methode nicht unterstützt: {method}")
        try:
            result = handler(params)
        except A2AError as exc:
            return _error(kennung, exc.code, exc.message)
        return JSONResponse({"jsonrpc": "2.0", "id": kennung, "result": result})

    # ------------------------------------------------------------------ Streaming

    def _start_stream(self, kennung: Any, params: dict[str, Any]) -> Response:
        """`SendStreamingMessage`: SSE with task, artifacts and status updates (R70, R73)."""
        if not self.streaming:
            return _error(
                kennung, -32004, "SendStreamingMessage wird nicht angeboten (streaming: false)"
            )
        nachricht = params.get("message")
        if not isinstance(nachricht, dict):
            return _error(kennung, -32602, "message fehlt")
        text = _message_text(nachricht)
        if not text:
            return _error(kennung, -32602, "message enthält keinen Text")
        text, farmfehler, lauf, seq, gespeichert = self._farm_empfang(text)
        if farmfehler is not None:
            return _error(kennung, -32602, farmfehler)
        context_id = str(nachricht.get("contextId") or "") or str(_uuid())
        aufgabe = self.store.create(context_id, nachricht)
        self.task_started[aufgabe.id] = time.time()
        erster_stand = aufgabe.to_json()  # vor dem Agentenlauf festhalten (R70)

        def arbeite() -> None:
            """Run the agent in the background so the stream can start at once."""
            try:
                if gespeichert is not None:
                    self.store.complete(aufgabe.id, gespeichert)
                    return
                token = setze_lauf(lauf) if lauf else None
                try:
                    antwort = self.agent_factory(context_id).ask(text)
                finally:
                    if token is not None:
                        loesche_lauf(token)
                ergebnis_text = str(getattr(antwort, "text", antwort))
                self._farm_merke_ergebnis(lauf, seq, ergebnis_text)
                self.store.complete(aufgabe.id, ergebnis_text)
            except Exception as exc:  # noqa: BLE001 - the peer must see a failed task
                self.store.fail(aufgabe.id, f"{type(exc).__name__}: {exc}")

        threading.Thread(target=arbeite, daemon=True).start()
        return StreamingResponse(
            self._events(kennung, aufgabe, first_doc=erster_stand),
            media_type="text/event-stream",
        )

    def _subscribe(self, kennung: Any, params: dict[str, Any]) -> Response:
        """`SubscribeToTask`: first the current task, then its updates (R71)."""
        if not self.streaming:
            return _error(
                kennung, -32004, "SubscribeToTask wird nicht angeboten (streaming: false)"
            )
        task_id = str(params.get("id") or "")
        try:
            aufgabe = self.store.get(task_id)
        except KeyError:
            return _error(kennung, -32001, f"Task {task_id} ist unbekannt")
        if aufgabe.state in TERMINAL_STATES:
            return _error(
                kennung,
                -32004,
                f"Aufgabe {task_id} ist im Endzustand {aufgabe.state}; "
                f"abonnieren ist nicht möglich",
            )
        return StreamingResponse(
            self._events(kennung, aufgabe, first_doc=aufgabe.to_json()),
            media_type="text/event-stream",
        )

    def _events(self, kennung: Any, aufgabe: Any, *, first_doc: dict[str, Any]) -> Any:
        """Yield the SSE events of one task in order (R70)."""

        def sende(result: dict[str, Any]) -> str:
            """One SSE frame."""
            rahmen = {"jsonrpc": "2.0", "id": kennung, "result": result}
            return "data: " + json.dumps(rahmen) + "\n\n"

        frist = time.time() + STREAM_TIMEOUT_S
        aufgabe_frist = self.task_started.get(aufgabe.id, time.time()) + self.task_deadline_s
        naechstes_ping = time.monotonic() + self.ping_s
        yield sende({"task": first_doc})
        while True:
            aktuell = self.store.get(aufgabe.id)
            if aktuell.state in TERMINAL_STATES:
                for artefakt in aktuell.artifacts:
                    yield sende(
                        {
                            "artifactUpdate": {
                                "taskId": aktuell.id,
                                "contextId": aktuell.context_id,
                                "artifact": artefakt,
                            }
                        }
                    )
                yield sende(
                    {
                        "statusUpdate": {
                            "taskId": aktuell.id,
                            "contextId": aktuell.context_id,
                            "status": aktuell.to_json()["status"],
                        }
                    }
                )
                return
            if time.time() > frist:
                yield sende(
                    {
                        "statusUpdate": {
                            "taskId": aktuell.id,
                            "contextId": aktuell.context_id,
                            "status": {
                                "state": TASK_STATE_WORKING,
                                "message": {
                                    "role": "ROLE_AGENT",
                                    "parts": [
                                        {
                                            "text": "Der Strom endet nach "
                                            f"{STREAM_TIMEOUT_S:.0f} s; die Aufgabe läuft weiter."
                                        }
                                    ],
                                },
                            },
                        }
                    }
                )
                return
            if time.time() > aufgabe_frist:
                self.store.fail(aktuell.id, "frist")
                yield sende(
                    {
                        "statusUpdate": {
                            "taskId": aktuell.id,
                            "contextId": aktuell.context_id,
                            "status": {
                                "state": TASK_STATE_FAILED,
                                "message": {
                                    "role": "ROLE_AGENT",
                                    "parts": [{"text": "frist"}],
                                },
                            },
                        }
                    }
                )
                return
            if time.monotonic() >= naechstes_ping:
                yield ": ping\n\n"
                naechstes_ping = time.monotonic() + self.ping_s
            yield sende(
                {
                    "statusUpdate": {
                        "taskId": aktuell.id,
                        "contextId": aktuell.context_id,
                        "status": {"state": TASK_STATE_WORKING},
                    }
                }
            )
            time.sleep(0.05)

    # ------------------------------------------------------------------ Methoden

    def _farm_empfang(self, text: str) -> tuple[str, str | None, str, int, str | None]:
        """Marker prüfen, Wiederholung erkennen, Text und Kennung liefern (O15, O16, O21)."""
        if self.farm_runs is None:
            return text, None, "", 0, None
        from skillagent.farm_dispatch import FarmDispatchError, empfange_auftrag

        try:
            empfang = empfange_auftrag(text, store=self.farm_runs, max_depth=self.farm_max_depth)
        except FarmDispatchError as fehler:
            return text, str(fehler), "", 0, None
        return empfang.text, None, empfang.lauf, empfang.seq, empfang.gespeichert

    def _farm_merke_ergebnis(self, lauf: str, seq: int, text: str) -> None:
        """Ergebnis für die Wiederholungssperre nachtragen (O15)."""
        if self.farm_runs is not None and lauf:
            self.farm_runs.setze_ergebnis(lauf, seq, text)

    def _send_message(self, params: dict[str, Any]) -> dict[str, Any]:
        """Run the agent for one message (R46, R49, R51, R60, R62)."""
        nachricht = params.get("message")
        if not isinstance(nachricht, dict):
            raise A2AError(-32602, "message fehlt")
        text = _message_text(nachricht)
        if not text:
            raise A2AError(-32602, "message enthält keinen Text")
        text, farmfehler, lauf, seq, gespeichert = self._farm_empfang(text)
        if farmfehler is not None:
            raise A2AError(-32602, farmfehler)
        if gespeichert is not None:
            return {
                "message": {
                    "role": "ROLE_AGENT",
                    "parts": [{"text": gespeichert}],
                    "messageId": _uuid(),
                }
            }
        task_id = nachricht.get("taskId") or params.get("taskId")
        context_id = str(nachricht.get("contextId") or "")

        if task_id:
            try:
                vorhanden = self.store.get(str(task_id))
            except KeyError as exc:
                raise A2AError(-32001, f"Task {task_id} ist unbekannt") from exc
            if context_id and context_id != vorhanden.context_id:
                raise A2AError(
                    -32602,
                    f"contextId {context_id!r} widerspricht der Aufgabe {task_id} "
                    f"(contextId {vorhanden.context_id!r})",
                )
            if vorhanden.state in TERMINAL_STATES:
                raise A2AError(
                    -32004,
                    f"Aufgabe {task_id} ist im Endzustand {vorhanden.state} und nimmt keine "
                    f"Nachricht mehr an",
                )
            context_id = vorhanden.context_id
        if not context_id:
            context_id = str(_uuid())

        with self._lock(context_id):
            aufgabe = self.store.create(context_id, nachricht)
            if task_id:
                aufgabe.id = str(task_id)
                self.store._tasks[aufgabe.id] = aufgabe  # noqa: SLF001 - same module family
            try:
                token = setze_lauf(lauf) if lauf else None
                try:
                    antwort = self.agent_factory(context_id).ask(text)
                finally:
                    if token is not None:
                        loesche_lauf(token)
                ergebnis_text = str(getattr(antwort, "text", antwort))
                self._farm_merke_ergebnis(lauf, seq, ergebnis_text)
                fertig = self.store.complete(aufgabe.id, ergebnis_text)
            except Exception as exc:  # noqa: BLE001 - the peer must see a failed task
                self.store.fail(aufgabe.id, f"{type(exc).__name__}: {exc}")
                raise A2AError(-32603, f"Agent ist gescheitert: {exc}") from exc
        return {"task": fertig.to_json()}

    def _get_task(self, params: dict[str, Any]) -> dict[str, Any]:
        """`GetTask` (R48)."""
        task_id = str(params.get("id") or "")
        try:
            aufgabe = self.store.get(task_id)
        except KeyError as exc:
            raise A2AError(-32001, f"Task {task_id} ist unbekannt") from exc
        daten = aufgabe.to_json()
        laenge = params.get("historyLength")
        if isinstance(laenge, int) and laenge >= 0:
            daten["history"] = daten["history"][-laenge:] if laenge else []
        return {"task": daten}

    def _list_tasks(self, params: dict[str, Any]) -> dict[str, Any]:
        """`ListTasks` (R50)."""
        page_size = params.get("pageSize")
        try:
            groesse = 50 if page_size is None else int(page_size)
        except (TypeError, ValueError) as exc:
            raise A2AError(-32602, f"pageSize {page_size!r} ist keine Zahl") from exc
        page_size_out = max(1, min(100, groesse))
        token = str(params.get("pageToken") or "")
        try:
            seite, naechste = self.store.list_tasks(page_size=page_size_out, page_token=token)
        except KeyError as exc:
            raise A2AError(-32602, f"pageToken {token!r} ist unbekannt") from exc
        return {
            "tasks": [t.to_json() for t in seite],
            "nextPageToken": naechste,
            "pageSize": page_size_out,
            "totalSize": self.store.total(),
        }

    def _cancel_task(self, params: dict[str, Any]) -> dict[str, Any]:
        """`CancelTask` (R48)."""
        task_id = str(params.get("id") or "")
        try:
            aufgabe = self.store.get(task_id)
        except KeyError as exc:
            raise A2AError(-32001, f"Task {task_id} ist unbekannt") from exc
        if aufgabe.state in TERMINAL_STATES:
            raise A2AError(
                -32002,
                f"Aufgabe {task_id} ist im Endzustand {aufgabe.state} und nicht abbrechbar",
            )
        return {"task": self.store.cancel(task_id).to_json()}

    def _extended_card(self, params: dict[str, Any]) -> dict[str, Any]:
        """`GetExtendedAgentCard` is not implemented (NZ7, R76)."""
        raise A2AError(-32004, "GetExtendedAgentCard wird nicht angeboten; die Card ist öffentlich")

    # ------------------------------------------------------------------ Sperren

    def _lock(self, context_id: str) -> threading.Lock:
        """One lock per context so the same session runs one message at a time (R62)."""
        with self._locks_guard:
            return self._locks.setdefault(context_id, threading.Lock())


class A2AError(Exception):
    """A JSON-RPC error with the A2A code (Q4)."""

    def __init__(self, code: int, message: str) -> None:
        """Keep code and message."""
        super().__init__(message)
        self.code = code
        self.message = message


def _uuid() -> str:
    """Return a new identifier."""
    import uuid

    return str(uuid.uuid4())


def _token_ok(request: Request, token: str) -> bool:
    """Check the bearer token (R52)."""
    kopf = request.headers.get("authorization", "")
    return kopf.strip() == f"Bearer {token}"


def _message_text(message: dict[str, Any]) -> str:
    """Join the text parts of an incoming message."""
    teile = [
        str(teil.get("text", ""))
        for teil in (message.get("parts") or [])
        if isinstance(teil, dict) and "text" in teil
    ]
    return "\n".join(t for t in teile if t).strip()


def _error(kennung: Any, code: int, message: str) -> JSONResponse:
    """Build a JSON-RPC error answer."""
    return JSONResponse(
        {
            "jsonrpc": "2.0",
            "id": kennung,
            "error": {"code": code, "message": message, "data": ERRORS.get(code, "")},
        }
    )
