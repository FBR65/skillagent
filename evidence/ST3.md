# EVIDENCE — ST3 (MCP 2.0 Client)

Datum: 2026-12-10
Stufe: ST3 (SPEC Revision 5 + E7), Anforderungen R04, R35–R41

## 1. Abweichung vom SPEC, sichtbar korrigiert (E7)

Der SPEC hatte den MCP-Client als „offizielles SDK" entschieden. Messung vor der
Implementierung (`scripts/probe_mcp_sdk.py`, 2026-12-10, mcp 2.3.0): der SDK-Client sendet
beim Verbinden nur `content-type: application/json` und
`accept: application/json, text/event-stream`. Keine `MCP-Protocol-Version`, kein `Mcp-Method`,
kein `Mcp-Name`, kein `params._meta`. R35–R37 sind damit nicht erfüllbar.

Folge: Client selbst implementiert (zustandsloses JSON-RPC mit den Kopfzeilen aus Q2).
SPEC angepasst: §4-Entscheidung, ALT4, neuer Eintrag E7. Das SDK bleibt für den Server in ST5.

## 2. Anforderungen und Tests

| Anforderung | Test | Ergebnis |
|---|---|---|
| R04 MCP-Eintrag ohne `command`/`url`, mit beidem, ohne Namen, mit ftp-URL | `tests/test_mcp_wiring.py::test_r04_*` (2), `tests/test_mcp.py::test_r04_config_rejects_*`, `tests/test_mcp_edges.py::test_servers_from_config_errors` | grün |
| R35 `server/discover` mit `MCP-Protocol-Version`, `Mcp-Method`, `Accept`, `_meta` | `tests/test_mcp.py::test_r35_discover_sends_the_required_headers` | grün |
| R35 fremde Revision wird abgelehnt | `::test_r35_server_without_the_revision_is_refused` | grün |
| R36 `tools/list` → `mcp_<server>_<tool>`, Schema unverändert | `::test_r36_list_tools_registers_prefixed_names`, `tests/test_mcp_edges.py::test_tool_name_is_llm_safe` | grün |
| R37 `tools/call` mit `Mcp-Method`, `Mcp-Name`, `_meta` | `::test_r37_call_tool_sends_method_and_name_headers` | grün |
| R38 `input_required` → Fehler | `::test_r38_input_required_is_an_error_not_a_success` | grün |
| R39 fehlendes `resultType` = `complete` | `::test_r39_missing_result_type_is_complete` | grün |
| R40 Startfehler wird Warnung, Agent läuft weiter, `skillagent tools` nennt den Grund | `::test_r40_failing_server_becomes_a_warning`, `tests/test_mcp_wiring.py::test_r40_cli_tools_lists_mcp_reason` | grün |
| R40 Werkzeugname unbekannt → Fehler | `::test_r40_unknown_tool_name_on_the_server_is_reported` | grün |
| R41 echter stdio-Server (`uvx mcp-server-time`) über die Schleife | `tests/test_mcp.py::test_r41_real_mcp_server_over_stdio`, `tests/test_mcp_wiring.py::test_r41_real_server_answers_through_the_loop` (Marke `integration`) | grün |

Zusätzlich gedeckt: stdio-Transport mit eigenem Kindprozess, SSE-Antworten, Zeitüberschreitung,
HTTP 400/500, `resultType: task`, `isError`, Antwort ohne `result`, `repr` ohne Geheimnisse.

## 3. GAUNTLET

| Schicht | Befehl | Ergebnis |
|---|---|---|
| Testlauf | `uv run pytest` | 151 passed, 2 deselected (Integrationsmarke) |
| Integration | `uv run pytest -m integration` | 2 passed (echter `mcp-server-time`) |
| Abdeckung | `uv run pytest --cov=skillagent` | 1175 Anweisungen, 0 verfehlt, 100 % |
| Typen | `uv run mypy --strict src` | Success, 12 Dateien |
| Lint / Format | `uv run ruff check .`, `uv run ruff format --check .` | 0 Befunde |
| Mutation | `bash scripts/mutants.sh` | **18 von 18 getötet** (M1–M18; die fünf neuen: fehlendes `Mcp-Name`, fehlende Version in `_meta`, übersprungene Revisionsprüfung, `input_required` als Erfolg, Werkzeugname ohne Serverpräfix) |

## 4. Was der Client am Draht tut (gemessen, nicht behauptet)

Der Mitschnitt im Test (`FakeMcpServer.requests`) zeigt für `tools/call`:

```
mcp-protocol-version: 2026-07-28
mcp-method: tools/call
mcp-name: ping_tool
accept: application/json, text/event-stream
_meta: {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
        "io.modelcontextprotocol/clientCapabilities": {...}}
```

Damit ist R37 nicht nur implementiert, sondern am empfangenden Ende belegt.

## 5. Offene Punkte

| Punkt | Stand |
|---|---|
| MRTR (`input_required`) | wird erkannt und als Fehler gemeldet, aber nicht fortgesetzt. Ein `requestState`-Rücksprung ist nicht beauftragt (Grenze, in der README zu nennen). |
| `resultType: task` | wird abgelehnt, nicht verfolgt (Tasks-Erweiterung nicht beauftragt). |
| SSE-Antworten | gelesen wird die letzte `data:`-Zeile; ein Strom mit mehreren Ereignissen je Aufruf ist nicht getestet, weil der Client nur unäre Methoden nutzt. |
| `mcp-server-time` | braucht `uvx` und Netz beim ersten Lauf; Test ist auf `integration` markiert. |
