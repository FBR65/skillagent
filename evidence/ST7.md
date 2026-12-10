# EVIDENCE — ST7 (optionale HTTP-API mit FastAPI)

Datum: 2026-12-10
Stufe: ST7, Revision 10, Anforderungen R77–R94
Freigabe: Frank, 2026-12-10 („D1: tools werden nicht durchgereicht", „D2: ich folge dem Vorschlag", „D3: Freigabe ST7")

## 1. Anforderungen und Tests

| Anforderung | Test | Ergebnis |
|---|---|---|
| R77 `serve --http` startet FastAPI auf `a2a.host:a2a.port`, `/health` ohne Token, `/docs` und `/openapi.json` mit Token, A2A-Pfade unverändert | `tests/test_api.py::test_r77_health_without_token`, `::test_r77_docs_requires_token`, `::test_r77_a2a_card_and_rpc_unchanged`, `tests/test_cli_http.py::test_serve_http_prints_addresses_and_runs` | grün |
| R78 `POST /chat` liefert Antwort, Schritte, `stop_reason`, Sitzung, Werkzeugspur; ohne Sitzung vergibt der Server einen Namen | `::test_r78_chat_returns_answer_and_trace`, `::test_r78_without_session_name_the_server_invents_one` | grün |
| R79 leere Frage 422, unbekanntes Feld 422, Rumpf über Grenze 413 | `::test_r79_empty_question_is_rejected`, `::test_r79_unknown_field_is_rejected`, `::test_r79_body_over_the_limit`, `tests/test_api_edges.py::test_body_through_content_length_is_refused` | grün |
| R80 schreibendes Werkzeug → 200 mit `stop_reason: wartet_freigabe`, keine Datei | `::test_r80_write_tool_stays_pending`, `tests/test_api_edges.py::test_facade_keeps_stop_reason` | grün |
| R81 JWT nur auf FastAPI-Pfaden; fehlend/abgelaufen/falsch signiert → 401; `alg: none` abgelehnt; leerer Schlüssel → `ConfigError`; `sub`-Liste | `::test_r81_missing_or_bad_token`, `::test_r81_expired_token`, `::test_r81_alg_none_is_rejected`, `::test_r81_secret_missing_is_a_config_error`, `::test_r81_subject_not_allowed`, `tests/test_api_edges.py::test_token_without_sub_is_rejected`, `::test_docs_with_bad_token_is_rejected` | grün |
| R82 `--http` ohne FastAPI → Code 1 mit Hinweis, alles andere läuft | `tests/test_cli_http.py::test_serve_http_without_fastapi_returns_one`, `tests/test_api.py::test_api_without_fastapi_reports_a_hint` | grün |
| R83 gleiche Sitzung läuft nacheinander | `::test_r83_same_session_runs_one_after_another` (maximal 1 gleichzeitig) | grün |
| R84 Fassade antwortet in OpenAI-Form, Sitzung aus `user` | `::test_r84_facade_answers_in_openai_shape`, `::test_r84_facade_uses_user_as_session` | grün |
| R85 `tools`/`tool_choice`/`functions`, `stream:true`, `messages` ohne `user` → 422 | `::test_r85_tools_are_refused`, `::test_r85_stream_is_refused`, `::test_r85_message_without_user_role_is_refused` | grün |
| R86 `skillagent token --subject … [--ttl …]`, `--ttl` schlägt `api.jwt_ttl_s`, Warnung bei kurzem Schlüssel | `tests/test_cli_http.py::test_token_command_prints_a_jwt`, `::test_token_command_uses_ttl`, `::test_token_command_without_secret`, `::test_token_command_warns_about_a_short_secret`, `::test_token_command_without_pyjwt` | grün |
| R87 `../x`, `a/b`, `..`, absoluter Pfad → 422, keine Datei außerhalb; Dateiname ≤ 64 | `::test_r87_session_name_cannot_escape`, `::test_r87_finished_file_name_is_at_most_64_characters`, `tests/test_api_edges.py::test_chat_with_bad_session_field` | grün |
| R88 fremder `Host` → 421, `localhost` und `127.0.0.1` angenommen | `::test_r88_foreign_host_header_is_refused` | grün |
| R89 `/health` antwortet während eines Laufs in unter 200 ms | `::test_r89_health_answers_while_a_run_is_active` (gemessen) | grün |
| R90 HTTP-Präfix, Trennung von A2A-Sitzungen | `::test_r92_sessions_are_separate_per_subject`, `::test_r78_chat_returns_answer_and_trace` (Name `http-alice-b1`) | grün |
| R91 `--http --mcp` → `ConfigError` | `tests/test_cli_http.py::test_serve_http_and_mcp_is_refused`, `tests/test_api.py::test_r91_http_and_mcp_are_exclusive` | grün |
| R92 zwei `sub`, gleiche Sitzung → zwei Dateien | `::test_r92_sessions_are_separate_per_subject` | grün |
| R93 `GET /v1/models` mit einem Eintrag `skillagent`, nur mit Token | `::test_r93_models_list` | grün |
| R94 Fehler auf `/v1/…` im OpenAI-Format | `::test_r94_errors_use_the_openai_shape`, `tests/test_api_edges.py::test_facade_with_bad_user_field` | grün |

## 2. Echtlauf (§1.1, beide Erfolgsmaßstäbe)

`scripts/http_live.py` gegen das Profil `local`, Port 8791:

```
health: {'status': 'ok', 'modell': 'Nemotron-3.5-Bolt-E4B', 'werkzeuge': 11}
1. antwort: Der Kurs "Agenten von Grund auf" startet am 12. Januar 2027. Ein Beschluss besagt,
   dass der Kurs im Januar startet und die Anmeldung ab dem 1. Dezember möglich …
   sitzung: http-frank-echtlauf | schritte: 2
   werkzeuge: ['search_notes']
2. antwort: Der Kurs findet online statt.
modelle: ['skillagent']
fassade: Der Kurs startet am 12. Januar 2027.
finish_reason: stop
sitzungsdateien: ['http-frank-echtlauf.jsonl', 'http-frank-t-1796940177511.jsonl']
```

Zwei Fragen in **einer** Sitzung (zweite Antwort nutzt den Verlauf) und die Fassade über das
offizielle `openai`-SDK (`client.chat.completions.create`) — damit ist „ohne Umbau" belegt,
nicht behauptet.

## 3. GAUNTLET

| Schicht | Ergebnis |
|---|---|
| Testlauf | 301 passed, 1 skipped, 4 deselected |
| Abdeckung | 1921 Anweisungen, 0 verfehlt, **100 %** |
| Typen | `mypy --strict src`: 0 Fehler, 17 Dateien |
| Lint / Format | 0 Befunde |
| Mutation | **40 von 40 getötet** (neu: M37 Ablaufprüfung aus, M38 Sitzung ohne `sub`, M39 Werkzeuge durchgereicht, M40 Host-Prüfung aus) |
| RED | `evidence/red_st7.log` — `ModuleNotFoundError: No module named 'skillagent.api'` vor der Implementierung |

## 4. Was beim Bau schiefging (behoben)

| Fehler | Wirkung | Reparatur |
|---|---|---|
| `from __future__ import annotations` in `api.py` | FastAPI konnte `Request` und `HTTPAuthorizationCredentials` nicht auflösen: jede Anfrage kam als 422 „query parameter request fehlt" an, das Host-Prüfungs-Middleware lief davor nicht | Die Future-Annotation entfernt; die Typen werden beim Bau der Routen ausgewertet |
| Host-Prüfung nur gegen `127.0.0.1:<port>` | Der `TestClient` schickt `Host: testserver`, also 421 auf allen Tests | `TestClient` mit `base_url` des Binde-Paars; das ist auch der realistische Aufruf |
| Erste Fassung prüfte JWT auf **allen** Pfaden | Die A2A-Card wäre hinter dem Token gelegen (Blocker der Review-Runde 2) | JWT nur auf den FastAPI-Pfaden; Card und `/rpc` behalten `a2a.token` |
| `content-length`-Prüfung doppelt (Middleware und Rumpfleser) | Der zweite Zweig war nicht erreichbar, Abdeckung 99 % | Nur noch in der Middleware |

## 5. Grenzen

| Punkt | Stand |
|---|---|
| Kein Streaming | `stream: true` → 422 im OpenAI-Format. **Nicht entschieden, sondern offen (D4):** ich hatte das am 2026-12-10 selbst als Nicht-Ziel (NZ8) gesetzt, ohne zu fragen. Frank hat es am selben Tag bemerkt; der Punkt steht jetzt als Frage D4 im SPEC |
| Keine fremden Werkzeuge | `tools` wird abgelehnt (D1, E11) — ein fremdes Framework bekommt keine Werkzeugaufrufe zurück |
| HS256 mit gemeinsamem Geheimnis | kein Schlüsselpaar, kein JWKS (ALT13); wer den Schlüssel kennt, kann jeden `sub` ausstellen |
| Keine Ratenbegrenzung | gehört vor den Dienst (RIS11, RIS19) |
| `werkzeuge` in `/health` | wird beim ersten Aufruf einmal gezählt und dann behalten |
| MCP und HTTP getrennt | `--http --mcp` → `ConfigError` (R91); zwei Prozesse auf zwei Ports wären möglich, sind aber nicht verdrahtet |
