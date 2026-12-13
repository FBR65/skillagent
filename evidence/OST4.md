# EVIDENCE — OST4 (O23–O31, O41–O45): Schnittstelle nur für den Orchestrator

Datum: 2026-12-11
Vertrag: `SPEC-FARM.md` Revision 8, §6.4 und §6.6
Freigabe: Franks Wort „Freigabe OST4" (2026-12-11)

## 1. Ergebnis

`skillagent farm serve --http` startet die FastAPI-Anwendung auf `127.0.0.1`. Vier Pfade, keiner
zu einem Arbeiter. Aufträge nehmen drei Formen an (Strom, Warten, Kennung), Fehler kommen in
einer Form, und ohne `jwt_secret` startet nichts.

## 2. RED

Ehrlich: **kein sauberer RED.** Die Schnittstelle entstand vor den Tests. Der erste Testlauf war
tatsächlich rot (12 von 14 mit `422 Unprocessable Entity`), weil FastAPI `request: Any` nicht als
Anfrageobjekt erkennt — ein echter Fehler, gefunden durch die Tests, behoben durch echte
`Request`-Annotationen. Das ist der einzige beobachtete rote Lauf.

## 3. GREEN — `tests/test_farm_api.py`, 17 Tests, 6,9 s

| Anforderung | Prüfung | Ergebnis |
|---|---|---|
| O23 | `/openapi.json` kennt genau `/health`, `/farm/agenten`, `/auftrag`, `/auftrag/{run_id}`; keine Route zu einem Arbeiter | grün |
| O23 | `/farm/agenten` liest nur die Datei, der Token steht nicht in der Antwort | grün |
| O24 | ohne Token 401 auf allen Pfaden außer `/health`; `sub` nur aus `api.jwt_subjects` | grün |
| O25 | `warte: true` liefert `status: fertig` mit dem zusammengesetzten Ergebnis; `warte: false` liefert `run_id` und `angenommen`; leerer Auftrag → 422 | grün |
| O26 | Zustand über `/auftrag/{run_id}`; unbekannte Kennung → 404 `unbekannt`; falsche Form → 422 | grün |
| O27 | Fehler haben die Form `{error:{message,type,code}}`; fremder `Host` → 421 | grün |
| O28 | Rumpf über der Grenze → 413 | grün |
| O29 | Budget 0,3 s bei 2 s Laufzeit → `status: fertig`, `code: budget` | grün |
| O30 | `farm serve` ohne `SKILLAGENT_API_JWT_SECRET` → Exitcode 1 | grün |
| O31 | `farm token --subject alice` gibt ein HS256-Token, `sub` und `exp` stimmen | grün |
| O41 | Strom liefert `start`, `teil`, `ende`, `[DONE]`; Inhaltstyp `text/event-stream` | grün |
| O42 | Lebenszeichen bei `ping_s = 0,2` im Strom enthalten | grün |
| O43 | Fehler im Lauf erscheint als `fehler`-Ereignis nach dem ersten Byte, Statuscode bleibt 200 | grün |
| O45 | `strom: true` zusammen mit `warte: true` → 422 | grün |
| O06/O23 | `farm agents` listet das Verzeichnis ohne Token | grün |

Ein Nachtrag: Der Pfad hieß zuerst `/gesundheit` und heißt seit Franks Entscheidung `/health`
(E16) — der übliche Name bei FastAPI-Anwendungen, den Prüfer und Container-Checks erwarten.

## 4. GAUNTLET

| Schicht | Befehl | Ergebnis |
|---|---|---|
| Testlauf | `uv run pytest` | **526 passed**, 2 skipped, 5 deselected (vorher 509) |
| Typen | `uv run mypy --strict src` | 0 Fehler, 26 Dateien |
| Lint | `uv run ruff check .` | All checks passed |
| Format | `uv run ruff format --check .` | 125 Dateien unverändert |

## 5. Grenzen

- **O44 (Abbruch durch den Aufrufer) ist gebaut, aber nicht geprüft.** Der Strom setzt bei
  `GeneratorExit` den Zustand `fehler`/`abbruch`, und der Dienst schreibt dann kein
  `ergebnis.md`. Ein Test dafür fehlt: der Testclient bricht nicht so ab, wie ein echter Client
  es tut. Das ist eine Lücke im Beleg, nicht im Code — sie bleibt hier stehen.
- **Der Strom endet nach dem letzten Ereignis, nicht beim Client.** Ein abgebrochener Client
  beendet den Lauf erst beim nächsten fertigen Teil, wie O44 es verlangt; ein laufender
  Modellaufruf wird nicht abgebrochen (das Basissystem kann das nicht, `SPEC.md` NZ6).
- **`warte: true` wartet höchstens `total_budget_s + 5` Sekunden**, dann kommt `fehler`/`frist`.
  Das ist eine Notbremse, kein Ersatz für O09.
- **Kein TLS.** Die Bindung ist `127.0.0.1`; für einen Zugriff von außen gilt ORIS6
  (Rückspiegel), und der ist nicht Teil dieser Stufe.
- **`/farm/agenten` prüft die Erreichbarkeit nicht.** Es liest das Verzeichnis, wie O23 es
  verlangt; `erreichbar` steht dort nicht, absichtlich, damit kein Arbeiter angefasst wird.

## 6. Dateien

- `src/skillagent/farm_api.py` — `Lauf`, `FarmService`, `create_app`
- `src/skillagent/cli.py` — `farm` mit `serve`, `token`, `agents`; `--registry`, `--state`, `--port`
- `src/skillagent/farm_dispatch.py` — `on_teil` für den Strom
- `tests/test_farm_api.py` — neu, 17 Tests
