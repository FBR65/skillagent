"""Session transcript and tool log."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from skillagent.farm_context import aktueller_lauf


class SessionStore:
    """Append-only transcript per session id (R22)."""

    def __init__(self, root: Path) -> None:
        """Keep the transcript under `<root>/sessions`."""
        self.root = Path(root)
        self._dir = self.root / "sessions"

    def _path(self, session: str) -> Path:
        """File of one session."""
        sicher = "".join(c if c.isalnum() or c in "-_." else "_" for c in session) or "default"
        return self._dir / f"{sicher}.jsonl"

    def append(self, session: str, message: dict[str, Any]) -> None:
        """Append one message to `sessions/<session>.jsonl`."""
        self._dir.mkdir(parents=True, exist_ok=True)
        with self._path(session).open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(message, ensure_ascii=False) + "\n")

    def messages(self, session: str) -> list[dict[str, Any]]:
        """All messages of a session, in order."""
        path = self._path(session)
        if not path.exists():
            return []
        out: list[dict[str, Any]] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                out.append(json.loads(line))
        return out


class ToolLogger:
    """One JSON line per tool call, rotated at `max_bytes` (R20, R61)."""

    def __init__(self, root: Path, max_bytes: int = 10 * 1024 * 1024) -> None:
        """Write `<root>/tools.log` and rotate it into `tools.log.1`."""
        self.root = Path(root)
        self.max_bytes = max_bytes
        self.path = self.root / "tools.log"
        self.rotated = self.root / "tools.log.1"

    def log(self, *, session: str, tool: str, args: dict[str, Any], ok: bool, ms: int) -> None:
        """Write one line; rotate when the file would exceed the limit."""
        self.root.mkdir(parents=True, exist_ok=True)
        eintrag: dict[str, Any] = {
            "session": session,
            "tool": tool,
            "args_hash": self.args_hash(args),
            "ok": ok,
            "ms": ms,
        }
        lauf = aktueller_lauf()
        if lauf:
            eintrag["run_id"] = lauf  # O21: Zuordnung über Agentengrenzen
        line = json.dumps(eintrag, ensure_ascii=False)
        groesse = self.path.stat().st_size if self.path.exists() else 0
        if groesse + len(line.encode("utf-8")) + 1 > self.max_bytes and self.path.exists():
            os.replace(self.path, self.rotated)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")

    def lines(self) -> list[dict[str, Any]]:
        """Read back the current log (test helper)."""
        if not self.path.exists():
            return []
        return [
            json.loads(line)
            for line in self.path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    @staticmethod
    def args_hash(args: dict[str, Any]) -> str:
        """Stable short hash of the arguments."""
        blob = json.dumps(args, ensure_ascii=False, sort_keys=True).encode("utf-8")
        return hashlib.sha256(blob).hexdigest()[:16]
