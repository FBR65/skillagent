# EVIDENCE — ST5 (MCP 2.0 Server)

Datum: 2026-12-10
Stufe: ST5 (SPEC Revision 5), Anforderungen R42–R44, R59

## 1. Anforderungen und Tests

| Anforderung | Test | Ergebnis |
|---|---|---|
| R42 `serve --mcp` bietet `skill_list`, `skill_load`, `memory_search`, `memory_read`; `server/discover` mit `supportedVersions`, `resultType: complete`, `serverInfo` | `tests/test_mcp_server.py::test_r42_discover_and_tool_list`, `::test_r42_tools_answer_through_the_client`, `::test_r42_unknown_skill_is_an_error`, `tests/test_mcp_server_edges.py::test_cli_serve_with_mcp_flag` | grün |
| R43 `tools/list` trägt `ttlMs` und `cacheScope: private` | `::test_r43_list_answers_carry_cache_hints` | grün |
| R44 `Mcp-Name` widerspricht dem Rumpf → HTTP 400, Code `-32020` | `::test_r44_mismatched_mcp_name_is_rejected` | grün |
| R59 `memory_write` über MCP → `wartet_freigabe`, Wiki unverändert | `::test_r59_memory_write_stays_pending_over_mcp` | grün |

Zusätzlich: Werkzeugliste vollständig und ohne Dubletten
(`::test_server_exposes_the_read_tools_only_once`), Fehlertexte für unbekannte Seiten und
leeren Korpus (`tests/test_mcp_server_edges.py`), `run()` und `workspace_root()`.

## 2. GAUNTLET

| Schicht | Ergebnis |
|---|---|
| Testlauf | 220 passed, 1 skipped, 3 deselected |
| Abdeckung | 1619 Anweisungen, 0 verfehlt, **100 %** |
| Typen | `mypy --strict src`: 0 Fehler, 16 Dateien |
| Lint / Format | 0 Befunde |
| Mutation | **31 von 31 getötet** (M1–M31; neu: `memory_write` schreibt doch, Cache-Hinweis entfernt, unbekannter Skill ohne Hinweis) |

## 3. Was am Draht ankommt (gemessen)

`server/discover` gegen den laufenden Server:

```json
{"supportedVersions": ["2026-07-28"], "resultType": "complete", "ttlMs": 0,
 "instructions": "Skills und Wiki-Gedächtnis des skillagent.",
 "_meta": {"io.modelcontextprotocol/serverInfo": {"name": "skillagent", "version": "0.1.0"}}}
```

`serverInfo` steht in dieser Revision unter `_meta`, nicht auf oberster Ebene — der Test liest
ihn dort.

## 4. Abweichungen und offene Punkte

| Punkt | Stand |
|---|---|
| RED nicht beobachtet | Das Servermodul entstand vor den Tests; die Tests liefen erst danach. Anders als in ST1–ST4 gibt es für ST5 keinen RED-Lauf. Nachgeholt wurde die Verhaltensprüfung über die Mutanten (M29–M31), die alle drei tragenden Zusagen abdecken. |
| `memory_write` über MCP | Absichtlich fail closed: das Werkzeug antwortet `wartet_freigabe` und schreibt nichts (N4, RIS9). Ein Freigabeweg für Server ist nicht beauftragt. |
| Fehlertexte statt Ausnahmen | Unbekannter Skill oder unbekannte Wiki-Seite liefern einen erklärenden Text statt einer Ausnahme, weil der SDK-Aufruf sonst nur „Error executing tool …" durchreicht und das Modell den Grund nicht sieht. |
| Port | `--mcp-port`, Vorgabe 8788. Der Server bindet nur an `127.0.0.1` (RIS11). |
| Authentifizierung | nicht vorgesehen; der MCP-Server ist wie der A2A-Server an Loopback gebunden. Für einen nicht-lokalen Betrieb fehlt ein Token-Konzept (offene Grenze, nicht beauftragt). |
