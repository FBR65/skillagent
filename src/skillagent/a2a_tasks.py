"""A2A task store (append-only)."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

TASK_STATE_SUBMITTED = "TASK_STATE_SUBMITTED"
TASK_STATE_WORKING = "TASK_STATE_WORKING"
TASK_STATE_COMPLETED = "TASK_STATE_COMPLETED"
TASK_STATE_CANCELED = "TASK_STATE_CANCELED"
TASK_STATE_FAILED = "TASK_STATE_FAILED"
TERMINAL_STATES = frozenset({TASK_STATE_COMPLETED, TASK_STATE_CANCELED, TASK_STATE_FAILED})


def _now() -> str:
    """UTC timestamp in ISO 8601."""
    return dt.datetime.now(dt.UTC).isoformat(timespec="milliseconds")


@dataclass
class Task:
    """One A2A task."""

    id: str
    context_id: str
    state: str = TASK_STATE_SUBMITTED
    status_timestamp: str = ""
    artifacts: list[dict[str, Any]] = field(default_factory=list)
    history: list[dict[str, Any]] = field(default_factory=list)
    reason: str = ""

    def to_json(self) -> dict[str, Any]:
        """Return the wire shape of this task (Q4)."""
        status: dict[str, Any] = {"state": self.state, "timestamp": self.status_timestamp}
        if self.reason:
            status["message"] = {"role": "ROLE_AGENT", "parts": [{"text": self.reason}]}
        out: dict[str, Any] = {
            "id": self.id,
            "contextId": self.context_id,
            "status": status,
            "history": self.history,
        }
        if self.artifacts:
            out["artifacts"] = self.artifacts
        return out


class TaskStore:
    """`tasks.jsonl`, one line per state change (R63)."""

    def __init__(self, root: Path) -> None:
        """Load the stored tasks; open ones become FAILED after a restart."""
        self.root = Path(root)
        self.path = self.root / "tasks.jsonl"
        self._tasks: dict[str, Task] = {}
        self._load()

    def _load(self) -> None:
        """Rebuild the state from the file and close open tasks."""
        if not self.path.exists():
            return
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            daten = json.loads(line)
            aufgabe = Task(
                id=daten["id"],
                context_id=daten["contextId"],
                state=daten["state"],
                status_timestamp=daten.get("statusTimestamp", ""),
                artifacts=list(daten.get("artifacts") or []),
                history=list(daten.get("history") or []),
                reason=daten.get("reason", ""),
            )
            self._tasks[aufgabe.id] = aufgabe
        offen = [t for t in self._tasks.values() if t.state not in TERMINAL_STATES]
        for aufgabe in offen:
            aufgabe.state = TASK_STATE_FAILED
            aufgabe.reason = "neustart"
            aufgabe.status_timestamp = _now()
            self._persist(aufgabe)

    def _persist(self, task: Task) -> None:
        """Append one state line to the store file."""
        self.root.mkdir(parents=True, exist_ok=True)
        zeile = {
            "id": task.id,
            "contextId": task.context_id,
            "state": task.state,
            "statusTimestamp": task.status_timestamp,
            "artifacts": task.artifacts,
            "history": task.history,
            "reason": task.reason,
        }
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(zeile, ensure_ascii=False) + "\n")

    def create(self, context_id: str, message: dict[str, Any]) -> Task:
        """Create a task in `TASK_STATE_WORKING` with the incoming message."""
        aufgabe = Task(
            id=str(uuid.uuid4()),
            context_id=context_id or str(uuid.uuid4()),
            state=TASK_STATE_WORKING,
            status_timestamp=_now(),
            history=[message],
        )
        self._tasks[aufgabe.id] = aufgabe
        self._persist(aufgabe)
        return aufgabe

    def complete(self, task_id: str, text: str) -> Task:
        """Set `TASK_STATE_COMPLETED` and store the answer as an artifact."""
        aufgabe = self.get(task_id)
        aufgabe.state = TASK_STATE_COMPLETED
        aufgabe.status_timestamp = _now()
        aufgabe.artifacts.append(
            {
                "artifactId": str(uuid.uuid4()),
                "name": "answer",
                "parts": [{"text": text}],
            }
        )
        aufgabe.history.append({"role": "ROLE_AGENT", "parts": [{"text": text}]})
        self._persist(aufgabe)
        return aufgabe

    def fail(self, task_id: str, reason: str) -> Task:
        """Set `TASK_STATE_FAILED` with a reason."""
        aufgabe = self.get(task_id)
        aufgabe.state = TASK_STATE_FAILED
        aufgabe.reason = reason
        aufgabe.status_timestamp = _now()
        self._persist(aufgabe)
        return aufgabe

    def cancel(self, task_id: str) -> Task:
        """Set `TASK_STATE_CANCELED`; raises `KeyError` for unknown ids."""
        aufgabe = self.get(task_id)
        aufgabe.state = TASK_STATE_CANCELED
        aufgabe.reason = "abgebrochen"
        aufgabe.status_timestamp = _now()
        self._persist(aufgabe)
        return aufgabe

    def get(self, task_id: str) -> Task:
        """One task; raises `KeyError`."""
        return self._tasks[task_id]

    def list_tasks(self, *, page_size: int = 50, page_token: str = "") -> tuple[list[Task], str]:
        """Newest first, cursor pagination with `nextPageToken` (R50)."""
        sortiert = sorted(self._tasks.values(), key=lambda t: t.status_timestamp, reverse=True)
        try:
            start = int(page_token) if page_token else 0
        except ValueError as exc:
            raise KeyError(page_token) from exc
        seite = sortiert[start : start + page_size]
        naechste = start + len(seite)
        token = str(naechste) if naechste < len(sortiert) else ""
        return seite, token

    def total(self) -> int:
        """Return the number of known tasks."""
        return len(self._tasks)
