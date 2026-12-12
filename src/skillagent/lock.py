"""Eine Ablage, ein Prozess: flock auf `<memory_dir>/.lock` (R146, RIS28)."""

from __future__ import annotations

import fcntl
import os
from pathlib import Path


class LockError(Exception):
    """Die Ablage wird bereits von einem anderen Prozess benutzt."""


class MemoryLock:
    """Hält eine exklusive Sperre auf `<memory_dir>/.lock`, solange das Objekt lebt."""

    def __init__(self, memory_dir: Path) -> None:
        """Öffnet die Sperrdatei; die Sperre wird mit `acquire` gesetzt."""
        self.path = Path(memory_dir) / ".lock"
        self._handle: int | None = None

    def acquire(self) -> None:
        """Setzt die Sperre oder wirft `LockError` mit deutschem Text."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            os.close(handle)
            raise LockError(
                f"Die Ablage {self.path.parent} wird bereits von einem anderen Prozess benutzt. "
                f"Beende ihn, oder setze eine eigene memory_dir für diese Instanz."
            ) from exc
        os.write(handle, str(os.getpid()).encode("ascii"))
        self._handle = handle

    def release(self) -> None:
        """Gibt die Sperre frei."""
        if self._handle is None:
            return
        fcntl.flock(self._handle, fcntl.LOCK_UN)
        os.close(self._handle)
        self._handle = None

    def __enter__(self) -> MemoryLock:
        """Sperrt beim Betreten."""
        self.acquire()
        return self

    def __exit__(self, *args: object) -> None:
        """Gibt beim Verlassen frei."""
        self.release()
