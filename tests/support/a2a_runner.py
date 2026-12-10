"""Run an ASGI app on a real local port, for client tests.

The factory form is needed because the agent card must name the port the server really
listens on, and that port is only known once it is chosen.
"""

from __future__ import annotations

import contextlib
import socket
import threading
import time
from collections.abc import Callable
from typing import Any

import uvicorn

AppFactory = Callable[[int], Any]


class RunningApp:
    """Serve an ASGI app (or a factory that builds one for a port) in a thread."""

    def __init__(self, app: Any = None, *, factory: AppFactory | None = None) -> None:
        if app is None and factory is None:
            raise ValueError("RunningApp braucht app oder factory")
        self.app = app
        self.factory = factory
        self.port = _free_port()
        self.base_url = f"http://127.0.0.1:{self.port}"
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None
        self.errors: list[str] = []

    def __enter__(self) -> RunningApp:
        app = self.factory(self.port) if self.factory is not None else self.app
        config = uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="error")
        server = uvicorn.Server(config)
        self._server = server

        def serve() -> None:
            try:
                server.run()
            except BaseException as exc:  # noqa: BLE001 - reported to the caller
                self.errors.append(f"{type(exc).__name__}: {exc}")

        self._thread = threading.Thread(target=serve, daemon=True)
        self._thread.start()
        try:
            _wait_for_port(self.port)
        except RuntimeError:
            raise RuntimeError(f"Server startete nicht: {self.errors}") from None
        return self

    def __exit__(self, *exc: object) -> None:
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=5)
        if self.errors:
            raise RuntimeError(f"Serverfehler: {self.errors}")


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_port(port: int, timeout: float = 5.0) -> None:
    ende = time.time() + timeout
    while time.time() < ende:
        with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", port), 0.2):
            return
        time.sleep(0.05)
    raise RuntimeError(f"Port {port} wurde nicht erreichbar")
