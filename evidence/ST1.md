# EVIDENCE — ST1 (Kern)

Datum: 2026-12-10
Stufe: ST1 (SPEC Revision 5)
Befehl für alle Schichten: `bash scripts/gauntlet.sh` (oder die Einzelbefehle unten)

## 1. Anforderungen und Tests

| Anforderung | Test | Ergebnis |
|---|---|---|
| R01 Präzedenz CLI > env > TOML > Profil, Schlüsselvorrang | `tests/test_config.py::test_r01_cli_beats_env_beats_toml_beats_profile`, `::test_r01_key_resolution_openai_key_beats_profile_variable` | grün |
| R02 fehlender Schlüssel im Profil `cloud`, `local` ohne Schlüssel | `::test_r02_missing_key_in_cloud_profile_names_both_variables`, `::test_r02_local_profile_runs_without_key` | grün |
| R03 unbekannter TOML-Schlüssel | `::test_r03_unknown_toml_key_lists_valid_keys` | grün |
| R05 Anfrageform (`max_tokens` inklusive) | `tests/test_llm.py::test_r05_request_contains_the_exact_fields`, `::test_r05_request_without_tools_has_no_tools_key` | grün |
| R06 Antwortanalyse | `::test_r06_parse_content_and_tool_calls`, `::test_r06_plain_answer` | grün |
| R07 Argumente kein JSON | `tests/test_tools.py::test_r07_broken_json_arguments_become_error` | grün |
| R08 429 mit einem Wiederholungsversuch | `tests/test_llm.py::test_r08_retries_once_on_429_then_raises`, `::test_r08_second_attempt_succeeds` | grün |
| R09 Endpunkt ohne Werkzeugaufrufe | `::test_r09_tools_unsupported_names_model_and_hint` | grün |
| R10 Schema aus Typhinweisen | `tests/test_tools.py::test_r10_schema_from_type_hints_and_docstring` | grün |
| R11 Parameter ohne Typhinweis | `::test_r11_unannotated_parameter_is_rejected`, `tests/test_edges.py::test_tool_definition_error_names_the_function` | grün |
| R12 unbekanntes Werkzeug | `::test_r12_unknown_tool_lists_available`, `tests/test_edges.py::test_tools_unknown_tool_with_empty_registry` | grün |
| R13 Ausnahme wird Fehler mit Folgesatz | `::test_r13_exception_becomes_error_with_next_step` | grün |
| R14 fehlendes Argument | `::test_r14_missing_argument_is_reported_without_calling` | grün |
| R15 Pfadschutz | `::test_r15_path_traversal_reads_only_notes_dir` | grün |
| R16 Freigabe (ohne / ablehnend / zustimmend) | `::test_r16_write_note_without_approval_has_no_effect`, `::test_r16_refusing_approval_has_no_effect`, `::test_r16_approving_writes_the_file` | grün |
| R17 Suche in Notizen | `::test_r17_search_notes_names_file_and_line`, `tests/test_last_branches.py::test_search_notes_without_hit` | grün |
| R75 schreibendes Werkzeug ohne Listeneintrag | `::test_r75_writing_tool_must_be_declared` | grün |
| R18 zwei Werkzeugaufrufe in einem Zug | `tests/test_loop.py::test_r18_two_tool_calls_in_one_turn` | grün |
| R19 Schrittgrenze | `::test_r19_stops_after_max_turns`, `::test_r19_text_follows_configured_max_turns` | grün |
| R20 Werkzeugprotokoll | `::test_r20_tool_log_has_one_line_per_call` | grün |
| R21 Systemprompt-Reihenfolge (Golden) | `::test_r21_system_prompt_order_and_golden_text`, `::test_r21_prompt_reaches_the_client` | grün |
| R22 Sitzung persistiert und wird erneut gesendet | `tests/test_memory_wiki.py::test_r22_session_is_persisted_and_replayed` | grün |
| R23 Seite, Index, Protokoll | `::test_r23_write_creates_page_index_entry_and_log` | grün |
| R24 Verweisregel | `::test_r24_new_page_needs_a_link_to_an_existing_page`, `tests/test_builtin_memory.py::test_memory_write_needs_approval_and_links` | grün |
| R25 Index im Prompt, Schnitt an vollständiger Zeile | `::test_r25_index_is_cut_at_a_complete_line` | grün |
| R26 Suche casefold, ein Treffer je Seite | `::test_r26_search_is_casefold_and_reports_line`, `tests/test_builtin_memory.py::test_memory_search_reports_hits_and_misses` | grün |
| R27 leeres Wiki | `::test_r27_empty_wiki_starts_empty_and_first_write_creates_files` | grün |
| R61 Rotation des Werkzeugprotokolls | `::test_r61_tool_log_rotates` | grün |
| R67 Seite lesen | `::test_r67_read_returns_page_and_lists_known_pages` | grün |
| R68 Lint | `::test_r68_lint_reports_orphans_broken_links_and_frontmatter` | grün |
| R55 CLI deutsch, `--once`, Code 2, Freigabe | `tests/test_cli.py` (4 Tests), `tests/test_wiring.py::test_cli_reports_config_errors_with_exit_one`, `::test_cli_builds_the_agent_when_none_is_given`, `::test_cli_interactive_with_real_agent_object` | grün |

## 2. GAUNTLET (letzter Lauf nach der letzten Änderung)

| Schicht | Befehl | Ergebnis |
|---|---|---|
| Testlauf | `uv run pytest` | 79 passed, 0 failed, 0 skipped |
| Abdeckung | `uv run pytest --cov=skillagent --cov-report=term-missing` | 702 Anweisungen, 0 verfehlt, 100 % |
| Typen | `uv run mypy --strict src` | Success, 10 Dateien |
| Lint | `uv run ruff check .` | All checks passed |
| Format | `uv run ruff format --check .` | 24 Dateien formatiert |
| Mutation (handgeschrieben) | `bash scripts/mutants.sh` | 7 von 7 getötet (M1 Freigabe, M2 Pfadschutz, M3 Verweisregel, M4 Schrittgrenze, M5 Präzedenz, M6 Argumentprüfung, M7 Index-Budget) |
| Testgesundheit | `uv run pytest -p randomly` (zweimal) | 79 passed, 79 passed |
| Geheimnisse | Sichtprüfung des Diff, Tests mit `geheim-1234` | kein Schlüssel in Log, Fehlertext oder Transkript (R08-Test prüft es) |

## 3. Echtlauf (Vorgriff auf R58, Profil `local`)

Frage: „Wann startet der Kurs?" — Notizen in `examples/notes`.

```
Frage: Wann startet der Kurs?
Antwort: Der Kurs "Agenten von Grund auf" startet am 12. Januar 2027. Der Kurs findet online statt.
Schritte: stop
```

Werkzeugfolge aus `tools.log`:
```
list_notes  ok
read_note   ok
```

Damit ist die Reihenfolge aus R58 auf dem lokalen Profil belegt (Modell
`Nemotron-3.5-Bolt-E4B` über llama-swap, 65536 Kontext). Profil `cloud` folgt in Stufe G.

## 4. Abweichungen und offene Punkte

| Punkt | Stand |
|---|---|
| Erster Echtlauf rief nur `memory_search` auf und antwortete dann | Behoben durch geschärften Rollentext in `loop.ROLE_TEXT` (nennt `list_notes` → `read_note` und die Regel „anderes Werkzeug versuchen, bevor du antwortest"). Zweiter Lauf korrekt. Das ist der Fall aus RIS1/RIS12 und bleibt als Beobachtung notiert. |
| Mutant M6 überlebte im ersten Lauf | Ursache: der fehlende Parameter löste einen `TypeError` aus, der ebenfalls als Werkzeugfehler ankam; der Test prüfte nur `is_error` und den Argumentnamen. Test um „Fehlende Argumente" verschärft (R14 verlangt genau diesen Text), danach getötet. |
| R21-Golden | Der Rollentext selbst ist nicht Teil des Golden-Fixtures (Fixture prüft `build_system_prompt` mit übergebenem Text); die Verdrahtung prüft `test_build_agent_wires_tools_and_prompt` über den Präfix. |
| Profil `cloud` ungeprüft | R69 und der Echtlauf auf `cloud` gehören zu Stufe G, wie im SPEC geplant. |
| `a2a_*`, `skills_*`, MCP | Nicht in ST1. Stufen 2–6. |
