# EVIDENCE — ST6 (A2A-Streaming)

Datum: 2026-12-10
Stufe: ST6 (SPEC Revision 5, E4 = b), Anforderungen R70–R73

## 1. Anforderungen und Tests

| Anforderung | Test | Ergebnis |
|---|---|---|
| R70 `SendStreamingMessage` → `text/event-stream`, erstes Ereignis Aufgabe in `TASK_STATE_WORKING`, dann `artifactUpdate`/`statusUpdate`, letztes Ereignis Endzustand, danach Ende | `tests/test_a2a_stream.py::test_r70_stream_has_the_required_event_order`, `::test_r70_stream_reports_artifacts_after_the_answer`, `tests/test_a2a_stream_edges.py::test_stream_reports_working_until_the_agent_finishes` | grün |
| R70 ehrlicher Zwischenstand: solange der Agent rechnet, meldet der Strom `WORKING` | `::test_r70_stream_shows_working_while_the_agent_runs` | grün |
| R71 `SubscribeToTask` auf unbekannte Aufgabe `-32001`, auf Endzustand `-32004`, auf laufende Aufgabe zuerst deren Stand | `::test_r71_subscribe_is_refused_for_a_finished_task`, `::test_r71_subscribe_to_a_running_task_starts_with_its_state` | grün |
| R72 Card meldet `streaming: true` nur wenn gebaut | `::test_r72_card_reports_streaming_only_when_built`, `tests/test_a2a_stream_wiring.py::test_serve_enables_streaming_in_the_card`, `::test_a2a_app_without_streaming_flag_stays_false` | grün |
| R73 Client-Abbruch verliert die Aufgabe nicht | `::test_r73_client_disconnect_does_not_lose_the_task` | grün |

Zusätzlich: Ablehnung ohne Flag (`tests/test_a2a_stream_edges.py::test_subscribe_without_streaming_is_refused`,
`tests/test_a2a_stream.py::test_streaming_without_the_flag_is_refused`), fehlende Nachricht und
fehlender Text (`-32602`), scheiternder Agent (Strom endet mit `TASK_STATE_FAILED` und Grund),
Frist von 30 s beendet den Strom mit Hinweis, ohne die Aufgabe zu beenden.

## 2. GAUNTLET

| Schicht | Ergebnis |
|---|---|
| Testlauf | 236 passed, 1 skipped, 4 deselected |
| Integration | 4 passed, darunter Streaming mit echter Modellantwort (`test_streaming_reaches_a_real_answer`) |
| Abdeckung | 100 % (0 verfehlt) |
| Typen | `mypy --strict src`: 0 Fehler, 16 Dateien |
| Lint / Format | 0 Befunde |
| Mutation | **34 von 34 getötet** (M1–M34; neu: Streaming ohne Flag erlaubt, Subscribe im Endzustand erlaubt, erster Strom-Stand leer) |

## 3. Zwei Fehler beim Bau (behoben)

| Fehler | Wirkung | Reparatur |
|---|---|---|
| Erster Strom-Stand wurde erst beim Senden gebaut | Das erste Ereignis meldete schon `TASK_STATE_COMPLETED`, weil der Agent im Hintergrundfaden den Zustand vorher änderte — genau die Race, die R70 verbietet | Der Stand wird jetzt **vor** dem Start des Agentenfadens festgehalten (`erster_stand = aufgabe.to_json()`) |
| Strom ohne Frist | Ein Abonnement auf eine nie endende Aufgabe hielt die Verbindung offen; ein Test blieb hängen (Zeitlimit der Suite) | Frist `STREAM_TIMEOUT_S = 30 s`; danach endet der Strom mit einem `WORKING`-Ereignis und dem Hinweis, dass die Aufgabe weiterläuft |

## 4. Betriebsgrenzen

| Punkt | Stand |
|---|---|
| Strom-Semantik | Ereignisse werden aus dem Aufgabenspeicher abgeleitet (Polling alle 50 ms), nicht aus einem Ereignisbus. Für einen Agenten mit einem Lauf je Aufgabe reicht das; mehrere Abonnenten je Aufgabe funktionieren, weil jeder Strom den Speicher liest. |
| `SubscribeToTask` auf abgeschlossene Aufgabe | `-32004` (Q4 verlangt das). Wer den Endstand will, ruft `GetTask`. |
| Push-Webhooks | weiterhin nicht beauftragt (NZ4). |
| Last | Ein Strom kostet einen Faden je Verbindung (Starlette). Bei vielen gleichzeitigen Abonnenten ist das die Grenze, nicht der Agent. |
