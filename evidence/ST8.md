# EVIDENCE ST8 — Streaming (R95–R111)

Stand: Revision 20. Bau: `src/skillagent/llm.py` (Strom), `loop.py` (`ask_stream`),
`api.py` (SSE, Warteschlange, Sitzungs-Hash), `wiki.py` (Schreibsperre),
`a2a_server.py` (Lebenszeichen), `config.py` (`api.*`).

## Anforderungen

| ID | Anforderung (kurz) | Beleg |
| --- | --- | --- |
| R95 | Modell-Client liest den Strom, setzt Werkzeugargumente zusammen | `tests/test_stream.py::test_r95_stream_parses_text_and_finish_reason`, `…_assembles_tool_arguments`, `…_body_asks_for_stream`, `…_error_status_raises`, `test_st8_stream_line_without_choices_is_ignored`, `test_st8_broken_stream_line_raises`, `test_st8_stream_http_errors` |
| R96 | Fassade streamt `chat.completion.chunk`, endet mit `finish_reason` und `[DONE]` | `test_r96_facade_stream_chunks` |
| R97 | Lebenszeichen auf allen drei Wegen | `test_r97_chat_stream_sends_pings_while_the_model_is_silent`, `test_r97_headers_prevent_proxy_buffering`, `test_r97_a2a_stream_has_life_signs` |
| R98 | Text vor einem Werkzeugaufruf und Werkzeugergebnisse werden nicht gestreamt | `test_r98_tool_arguments_and_result_are_not_streamed` |
| R99 | Fehler nach dem ersten Byte als Ereignis, vorher als Statuscode | `test_r99_error_after_first_byte_ends_the_stream`, `test_r107_stream_without_token_is_rejected_before_opening` |
| R100 | Abbruch endet beim nächsten Zugsende | `test_r100_client_abort_ends_the_run_at_the_next_turn`, `test_st8_abort_inside_the_worker_stops_sending` |
| R101 | Der JSON-Weg bleibt unverändert | `test_r101_json_path_unchanged` |
| R102 | Erstes Lebenszeichen innerhalb `api.stream_ping_s` gemessen | `test_r97_chat_stream_sends_pings_while_the_model_is_silent` (misst die Dauer bis zum Ende und die Lage des Pings) **und** der Echtlauf vom 2026-12-11 gegen ein 35 s stummes Modell: erstes Byte 0,00 s, Lebenszeichen bei 15,00 s und 30,01 s (§ Grenzen) |
| R103 | Last: 429 mit `Retry-After` je Weg | `test_r110_queue_limits_waiters`, `test_r110_full_queue_is_429_with_retry_after`, `test_st8_429_on_the_facade_carries_retry_after` |
| R104 | Katalog `/chat`: `start`, `token`, `werkzeug`, `ende`, `[DONE]` | `test_r104_chat_stream_catalog_order` |
| R105 | Werkzeugereignisse mit Phase und Erfolg | `test_r105_tool_events_are_visible` |
| R106 | `ende` trägt `stop_reason`, `schritte`, `sitzung`, `werkzeuge`; Text gleich der JSON-Antwort | `test_r106_end_event_carries_the_json_answer`, `test_r106_tokens_form_the_same_text_as_the_json_answer` |
| R107 | Vorprüfungen vor dem Öffnen, Fehlerform der Fassade | `test_r107_stream_without_token_is_rejected_before_opening` |
| R108 | Sitzungsschlüssel eindeutig (Hash über `sub`) | `test_r108_session_hash_prevents_collisions`, `tests/test_api.py::test_r87_finished_file_name_is_at_most_64_characters`, `test_r92_sessions_are_separate_per_subject`, `test_r84_facade_uses_user_as_session` |
| R109 | Wiki-Schreibsperre prozessweit | `test_r109_two_sessions_write_one_complete_index` (6 Fäden, jede Seite genau eine Indexzeile) |
| R110 | Warteschlange für alle Anfragen, Frist ab Anfrageeingang | `test_r110_queue_limits_waiters`, `test_r110_full_queue_is_429_with_retry_after`, `test_st8_deadline_and_turn_limit_in_stream` |
| R111 | `a2a --stream` gegen den offiziellen Client | **nicht ausgeführt**: `a2a` ist nicht installiert; `test_r111_a2a_stream_interop_needs_the_official_client` überspringt mit diesem Grund (wie R66a) |

## Gesamtlauf

```
uv run pytest -q --cov=skillagent
342 passed, 2 skipped, 4 deselected   Coverage 100 % (2171 Anweisungen). Die zwei Skips: `tests/test_a2a.py::test_r66_interop_with_the_official_client` (R66 a) und `tests/test_stream.py::test_r111_a2a_stream_interop_needs_the_official_client` (R111) — beide mit demselben Grund: `a2a`-CLI nicht installiert
uv run mypy --strict src             Success: no issues found in 17 source files
uv run ruff check .                  All checks passed!
```

## Echtlauf (lokales Modell, echter Strom)

`uv run python scripts/stream_live.py`, Modell `Nemotron-3.5-Bolt-E4B` über
`http://127.0.0.1:8080/v1`:

```
/chat: 19 Ereignisse in 6,2 s
  Reihenfolge: ['start', 'werkzeug', 'werkzeug', 'token'] … ['token', 'ende', '[DONE]']
  Text: 'Es gibt keine .txt-Dateien im Notizverzeichnis.'
Fassade: 39 Rahmen in 5,2 s
  Text: 'Ich kann Notizen verwalten, im Langzeitgedächtnis suchen und lesen, …'
  finish_reason: stop
  object aller Rahmen korrekt: True
Gegenprobe Modellliste: HTTP 200
```

Beobachtung: die Werkzeugereignisse stehen **vor** dem Text — der Agent hat zuerst gesucht und
dann geantwortet (R98, R105). Pings: 0, weil das Modell nie länger als `api.stream_ping_s`
schwieg; die Ping-Fälle sind durch die Tests mit künstlichem Schweigen belegt.

## Mutationsbilanz

| Mutant | Tötung durch |
| --- | --- |
| M41 Strom ohne `stream`-Flag | `test_r95_stream_body_asks_for_stream` |
| M42 Werkzeugargumente nicht zusammengesetzt | `test_r95_stream_assembles_tool_arguments` |
| M43 Abbruch ignoriert | `test_r100_…`, `test_st8_abort_inside_the_worker_stops_sending` |
| M44 Frist ignoriert | `test_st8_deadline_and_turn_limit_in_stream` |
| M45 Sitzungsname ohne Hash | `test_r108_session_hash_prevents_collisions` |
| M46 Wiki ohne Sperre | `test_r109_two_sessions_write_one_complete_index` |
| M47 keine Lebenszeichen | `test_r97_chat_stream_sends_pings_while_the_model_is_silent` |
| M48 kein `Retry-After` | `test_r110_full_queue_is_429_with_retry_after` |
| M49 Warteschlange unbegrenzt | `test_r110_queue_limits_waiters` |
| M50 `/health` immer mit Details | `test_st8_health_hides_details_off_loopback` |
| M51 Host-Platzhalter wirkungslos | `test_st8_allowed_hosts_from_config_and_wildcard` |
| M52 Fassade ohne `role`-Rahmen | `test_r96_facade_stream_chunks` |
| M53 Fehler nach erstem Byte verschluckt | `test_r99_error_after_first_byte_ends_the_stream` |
| M54 A2A-Lebenszeichen fehlen | `test_r97_a2a_stream_has_life_signs` |

Ergebnis: **54 von 54 getötet, 0 Überlebende, 0 Hänger** (`bash scripts/mutants.sh`).

Zwei Mutanten hatten ihre Anker verloren, weil ST8 dieselben Zeilen umgebaut hat (M38 `[:24]`
→ `[:16]` mit Hash, M40 `host not in erlaubt` → `_host_erlaubt`). Mit den neuen Ankern sind
beide getötet; der Anker ist Teil des Mutanten und muss bei Umbauten mitgezogen werden.

M49 (unbegrenzte Warteschlange) hat zuerst den Lauf **blockiert** statt zu scheitern: die Tests
riefen `begin()` direkt. Zwei Tests greifen jetzt über einen Faden mit Zeitgrenze, und
`scripts/mutants.sh` führt `pytest` mit `timeout 180` aus und meldet `HAENGT` getrennt von
`GETOETET`. Ein Mutant, der hängt, ist kein getöteter Mutant.

## Nachtrag R144 — der Strom mit dem offiziellen SDK

`tests/test_sdk_stream.py` (Marke `integration`) startet die Fassade auf Port 8799 und liest den
Strom mit `openai.OpenAI(...).chat.completions.create(stream=True)`:

```
SDK-Text: Künstliche Intelligenz Agent
finish_reason: ['stop']
Dauer: 3.2 s | Stücke: 6
```

Damit ist der Erfolgsmaßstab aus §1.1 auch für `stream: true` belegt, nicht nur für den JSON-Weg.
Aufruf: `uv run pytest -q -m integration tests/test_sdk_stream.py` (braucht Netz und das lokale
Modell; im Standardlauf übersprungen).

## Nachtrag R147 — begrenzte Wartezeit in der Warteschlange

Der Mutantenlauf zu R110 hat eine Lücke aufgedeckt, die kein Review gefunden hatte: eine Anfrage,
die auf einen freien Platz wartete, wartete **unbegrenzt**. Jetzt begrenzt `api.queue_wait_s`
(Vorgabe 60 s) das Warten; danach antwortet der Weg mit 503, und der Wartezähler wird
zurückgesetzt, damit abgelaufene Anfragen die Länge `api.max_queued_requests` nicht belegen.

Belegt durch `test_r147_queue_wait_is_bounded` (misst die Wartezeit, prüft 503 und den Zähler) und
`test_r110_queue_limit_is_checked_before_waiting` (prüft die Grenzentscheidung ohne blockierenden
Anfragefaden). Der Mutant „Warteschlange unbegrenzt" (M49) wird dadurch in etwa zwei Sekunden
getötet; vorher lief er in die Zeitgrenze und zog den ganzen Prüfstand mit.

## Grenzen

- **R102, jetzt mit Zahl gemessen (2026-12-11).** Aufbau: ein stummer OpenAI-kompatibler
  Modellserver (`stub_model.py`, wartet 35 s vor dem ersten Zeichen), `skillagent serve --http`
  mit `api.stream_ping_s = 15`, Abruf über `POST /chat` mit `stream: true`.

  | Messgröße | Soll | Gemessen |
  |---|---|---|
  | Kopfzeilen beim Client | sofort | 0,00 s |
  | Erstes Byte (`typ: start`) | sofort | 0,00 s |
  | Erstes Lebenszeichen | ≤ 15 s nach dem ersten Byte | 15,00 s |
  | Zweites Lebenszeichen | Abstand ≤ 15 s | 30,01 s (Abstand 15,01 s) |

  Damit ist die Obergrenze aus R102 eingehalten und gemessen, nicht nur getestet. Das Modell
  schwieg 35 s; die beiden Pings kamen bei 15,0 s und 30,0 s.
- **Der Fall „hinter einem puffernden Proxy" ist weiterhin nicht gemessen.** R102 verlangt
  zusätzlich, dass Textstücke dort einzeln ankommen; dafür fehlt ein echter Proxy im Prüfstand.
  Offen, nicht behauptet.
- **R111 ist nicht belegt.** Ohne den offiziellen `a2a`-Client ist „der Strom verträgt die
  Lebenszeichen" nur gegen den eigenen Client geprüft. RIS22 bleibt offen.
- **Ströme laufen in einem Faden je Anfrage.** Bei vielen offenen Strömen wächst die Zahl der
  Fäden; `api.max_concurrent_runs` begrenzt sie, weil ein Strom einen Platz hält.
- **`abbruch` wirkt zwischen den Zügen**, nicht mitten im Modellaufruf. Ein laufender Aufruf wird
  zu Ende geführt — genau das verlangt R100, mehr nicht.
- **Der Ping hängt am Lesen der Warteschlange.** Schweigt das Modell, aber der Client liest
  langsam, kommen Pings trotzdem; das ist getestet, aber nicht unter echter Netzlast gemessen.
- **`finish_reason` der Fassade** bildet `max_turns` und `frist` auf `length` ab und `abbruch`
  auf `stop`; fremde Clients kennen keine eigenen Gründe.
