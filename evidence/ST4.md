# EVIDENCE — ST4 (A2A 1.0 Server, Client, Interop)

Datum: 2026-12-10
Stufe: ST4 (SPEC Revision 5), Anforderungen R45–R54, R60, R62–R66, R74, R76

## 1. Anforderungen und Tests

| Anforderung | Test | Ergebnis |
|---|---|---|
| R45 Agent-Card mit allen Pflichtfeldern | `tests/test_a2a.py::test_r45_agent_card_has_the_required_fields` | grün |
| R46 `SendMessage` → Aufgabe mit `TASK_STATE_COMPLETED` und Artefakt | `::test_r46_send_message_completes_a_task` | grün |
| R47 `A2A-Version: 9.9` und fehlende Kopfzeile → `-32009` | `::test_r47_wrong_or_missing_version_is_refused` | grün |
| R48 `GetTask` unbekannt `-32001`, `CancelTask` beendet `-32002`, laufend → `CANCELED`, Endzustand nimmt nichts an | `::test_r48_get_task_errors_and_cancel` | grün |
| R49 gleicher `contextId` teilt die Sitzung | `::test_r49_same_context_shares_the_session` | grün |
| R50 `ListTasks` sortiert, `pageSize`, `nextPageToken` vorhanden | `::test_r50_list_tasks_is_paginated_and_sorted`, `tests/test_a2a_edges.py::test_list_tasks_clamps_page_size_and_rejects_a_bad_token` | grün |
| R51 `contextId`-Widerspruch → `-32602` | `::test_r51_context_id_conflict_is_refused` | grün |
| R52 Token Pflicht (401) | `::test_r52_token_is_required_when_configured` | grün |
| R53 Client: Card → `SendMessage` → `GetTask` bis Endzustand | `tests/test_a2a_client.py::test_r66_part_b_own_client_against_own_instance`, `tests/test_a2a_edges.py::test_client_handles_a_message_only_answer`, `::test_client_times_out_on_a_task_that_never_ends` | grün |
| R54 Card mit fremder Version → Fehler | `tests/test_a2a_client.py::test_a2a_client_refuses_an_old_protocol_version` | grün |
| R60 schreibendes Werkzeug über A2A ohne Wirkung | `::test_r60_write_tool_is_not_executed_over_a2a` | grün |
| R62 gleiche `contextId` nacheinander | `::test_r62_same_context_is_serialised` | grün |
| R63 Neustart: fertig bleibt, offen wird `FAILED` | `::test_r63_restart_marks_open_tasks_failed` | grün |
| R64 Rumpf über der Grenze → HTTP 413 | `::test_r64_oversized_body_is_refused` | grün |
| R65 nicht-lokaler Host ohne Token → `ConfigError` | `::test_r65_non_local_host_needs_a_token` | grün |
| R66 Interop | Teil (b) grün (eigener Client gegen eigene Instanz auf echtem Port); Teil (a) **offen** (siehe §5); Teil (c) optional | teilweise |
| R74 Partnerliste (`a2a.peers`, leer = nur lokal) | `::test_r74_allowlist_rules`, `tests/test_a2a_edges.py::test_allowlist_rejects_ftp_and_credentials`, `tests/test_a2a_client.py::test_a2a_tool_*` | grün |
| R76 `GetExtendedAgentCard` → `-32004` | `::test_r76_extended_card_is_not_implemented` | grün |

Zusätzlich: CLI `serve` (`tests/test_a2a_wiring.py::test_serve_builds_an_app_with_card_and_skills`,
`tests/test_cli_serve.py`), `a2a_send` als Werkzeug des Agenten
(`tests/test_a2a_wiring.py::test_agent_uses_the_a2a_tool_through_the_loop`), Ende-zu-Ende mit
echtem Modell über A2A (`tests/test_a2a_wiring.py::test_real_agent_answers_over_a2a`, Marke
`integration`).

## 2. GAUNTLET (letzter Lauf nach der letzten Änderung)

| Schicht | Ergebnis |
|---|---|
| Testlauf | 205 passed, 1 skipped, 3 deselected |
| Integration | 3 passed (echtes Modell über A2A, echter `mcp-server-time`, eigener A2A-Client) |
| Abdeckung | 1560 Anweisungen, 0 verfehlt, **100 %** |
| Typen | `mypy --strict src`: 0 Fehler, 15 Dateien |
| Lint / Format | 0 Befunde, 56 Dateien formatiert |
| Mutation | **28 von 28 getötet** (M1–M28) |
| Testgesundheit | Reihenfolgezufall: 205 passed |

## 3. Zwei Mutanten überlebten zuerst — und was das gezeigt hat

| Mutant | Warum er überlebte | Reparatur |
|---|---|---|
| M23 „contextId-Konflikt erlaubt" | Der Test prüfte nur, dass irgendein Fehler kommt. Der Konfliktpfad fiel danach in die Prüfung „Aufgabe im Endzustand" und lieferte `-32004` — der Test war grün, obwohl der Konflikt nicht erkannt wurde. | R51-Test nutzt jetzt eine **offene** Aufgabe und prüft `-32602` und den Text mit dem fremden `contextId`. |
| M24 „Sperre je Sitzung entfernt" | Der Test rief die zweite Anfrage einfach auf und wartete; ohne Sperre war auch das erfolgreich. | Der Test startet jetzt einen zweiten Faden, prüft, dass er während der laufenden ersten Anfrage **noch läuft**, und erst nach Freigabe fertig wird. |

## 4. Ein Fehler, der ins Repository gelangte (und behoben ist)

Ein Mutanten-Lauf wurde vom Zeitlimit abgebrochen und ließ den Mutanten M19
(`if False:` statt Versionsprüfung) in `src/skillagent/a2a_server.py` stehen. Der nächste
Commit hat diesen Stand mitgenommen. Aufgefallen ist es, weil der folgende Mutanten-Lauf den
Anker nicht mehr fand.

Behoben: Datei wiederhergestellt (Commit „Fix: A2A-Versionspruefung wiederhergestellt"),
`git show HEAD:src/skillagent/a2a_server.py | grep -c "if False:"` = 0, Suite grün.
Das Skript sichert jetzt jede Zieldatei vor dem Mutieren in eine Sicherungskopie, stellt aus
dieser wieder her (nicht per `git checkout`) und hat einen `trap`, der bei Abbruch den
Arbeitsbaum zurücksetzt.

## 5. Offene Punkte

| Punkt | Stand |
|---|---|
| R66 Teil (a): offizieller `a2a`-Client | **nicht ausgeführt.** Das Go-Binär ist auf diesem Rechner nicht installiert (`which a2a` leer). Die Installation ist ein eigener Schritt (§12.3) und braucht deine Freigabe. Der Test `test_r66_interop_with_the_official_client` überspringt sich in diesem Fall mit Grund. |
| R66 Teil (c): `a2a-serve` | optional, ebenfalls nicht installiert. |
| A2A-Streaming (`SendStreamingMessage`) | Stufe 6 (E4). Die Card meldet `streaming: false` — R72 prüft beide Stände in ST6. |
| Push-Webhooks | nicht beauftragt (NZ4). |
| `historyLength` | wird beachtet, aber die Historie wächst unbegrenzt (Grenze RIS10). |
| Sperren | je `contextId` im Prozess; mehrere Instanzen teilen keine Sperre (Betriebsgrenze, in der README zu nennen). |
