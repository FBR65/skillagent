"""Ein A2A-Prüf-Arbeiter für die Farm-Tests (Card, SendMessage, GetTask)."""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


class PruefArbeiter:
    """Antwortet wie ein echter Arbeiter, ohne Modell und ohne Werkzeuge."""

    def __init__(self, *, antwort: str = "Ergebnis", verzoegerung_s: float = 0.0) -> None:
        """Merke Antwort und Wartezeit."""
        self.antwort = antwort
        self.verzoegerung_s = verzoegerung_s
        self.empfangen: list[str] = []
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self._faden = threading.Thread(target=self._server.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        """Basis-URL des Prüf-Arbeiters."""
        port = self._server.server_address[1]
        return f"http://127.0.0.1:{port}"

    def start(self) -> PruefArbeiter:
        """Starte den Server."""
        self._faden.start()
        return self

    def stop(self) -> None:
        """Beende den Server."""
        self._server.shutdown()
        self._server.server_close()

    def _handler(self) -> type[BaseHTTPRequestHandler]:
        arbeiter = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                if self.path == "/.well-known/agent-card.json":
                    self._json(
                        {
                            "name": "pruef-arbeiter",
                            "supportedInterfaces": [
                                {
                                    "protocolBinding": "JSONRPC",
                                    "protocolVersion": "1.0",
                                    "url": f"{arbeiter.url}/rpc",
                                }
                            ],
                        }
                    )
                else:
                    self.send_error(404)

            def do_POST(self) -> None:  # noqa: N802
                laenge = int(self.headers.get("Content-Length", "0"))
                rumpf: dict[str, Any] = json.loads(self.rfile.read(laenge) or b"{}")
                methode = rumpf.get("method")
                if methode == "SendMessage":
                    text = rumpf["params"]["message"]["parts"][0]["text"]
                    arbeiter.empfangen.append(text)
                    if arbeiter.verzoegerung_s:
                        time.sleep(arbeiter.verzoegerung_s)
                    self._json(
                        {
                            "jsonrpc": "2.0",
                            "id": rumpf.get("id"),
                            "result": {
                                "task": {
                                    "id": "t1",
                                    "contextId": "c1",
                                    "status": {"state": "TASK_STATE_COMPLETED"},
                                    "artifacts": [{"parts": [{"text": arbeiter.antwort}]}],
                                }
                            },
                        }
                    )
                else:
                    self._json(
                        {
                            "jsonrpc": "2.0",
                            "id": rumpf.get("id"),
                            "result": {
                                "task": {"id": "t1", "status": {"state": "TASK_STATE_COMPLETED"}}
                            },
                        }
                    )

            def _json(self, daten: dict[str, Any]) -> None:
                roh = json.dumps(daten).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(roh)))
                self.end_headers()
                self.wfile.write(roh)

            def log_message(self, *args: object) -> None:
                """Still bleiben."""

        return Handler
