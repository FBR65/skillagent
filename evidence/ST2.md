# EVIDENCE — ST2 (Skills)

Datum: 2026-12-10
Stufe: ST2 (SPEC Revision 5), Anforderungen R28–R34, R56, R57

## 1. Anforderungen und Tests

| Anforderung | Test | Ergebnis |
|---|---|---|
| R28 Parser liefert alle Felder und 13 Abschnitte | `tests/test_skills.py::test_r28_parses_schema_conforming_skill` | grün |
| R29 fehlendes Frontmatter, fehlender Abschnitt, kaputte Datei bricht Korpus nicht ab | `::test_r29_missing_frontmatter_names_the_file`, `::test_r29_missing_section_is_reported`, `::test_r29_one_broken_skill_does_not_abort_the_corpus`, `tests/test_skills_edges.py` (4 Tests) | grün |
| R30 Registry gelesen, fehlender Pfad warnt | `::test_r30_registry_is_read_and_missing_paths_warn`, `tests/test_skills_edges.py::test_registry_entry_with_broken_file_warns`, `tests/test_skills_cli.py::test_library_warns_on_broken_registry` | grün |
| R31 Katalog nur Name/Beschreibung/Trigger, < 4000 Zeichen | `::test_r31_catalogue_names_description_triggers_only`; Messung unten | grün |
| R32 Hinweis rein, casefold, Grenze 5 | `::test_r32_hint_is_pure_and_casefold` (6 Zeilen), `::test_r32_hint_limit` | grün |
| R33 `skill_load` einmal je Sitzung | `::test_skill_tools_are_read_only_and_load_once`, `tests/test_skills_cli.py::test_skills_tools_state_is_per_registry` | grün |
| R34 Warnzeile für gefährliche Skills | `::test_r34_dangerous_skill_gets_a_warning_line` | grün |
| R56 Sync klont, aktualisiert, verweigert lokale Änderungen | `::test_r56_sync_clones_and_updates`, `tests/test_skills_edges.py::test_sync_*` (3 Tests) | grün |
| R57 CLI-Tabellen `skills list`, `tools` | `tests/test_skills_cli.py::test_cli_skills_list_prints_a_table`, `::test_cli_tools_list_marks_writing_tools`, `tests/test_cli_skills.py` | grün |
| R32-Verdrahtung: Hinweis aus der Frage im Systemprompt | `tests/test_skills_cli.py::test_agent_sets_the_skill_hint_from_the_question` | grün |

## 2. GAUNTLET (letzter Lauf nach der letzten Änderung)

| Schicht | Befehl | Ergebnis |
|---|---|---|
| Testlauf | `uv run pytest` | 116 passed, 0 failed, 0 skipped |
| Abdeckung | `uv run pytest --cov=skillagent` | 959 Anweisungen, 0 verfehlt, 100 % |
| Typen | `uv run mypy --strict src` | Success, 11 Dateien |
| Lint / Format | `uv run ruff check .`, `uv run ruff format --check .` | 0 Befunde, 32 Dateien formatiert |
| Mutation | `bash scripts/mutants.sh` | **13 von 13 getötet** (M1–M13) |
| Testgesundheit | Reihenfolgezufall | grün (im Lauf enthalten) |

## 3. Messung am echten Korpus (R31)

`uv run python scripts/measure_corpus.py` gegen einen Klon von `sf-scalar/skiLL.Md`
(14 Skills, `main`, 2026-12-10):

| Messwert | Ergebnis |
|---|---|
| Skills geladen | 14 |
| Warnungen | 0 |
| Kataloglänge | 2225 Zeichen (Schätzung im SPEC: unter 4000) |
| Längste Katalogzeile | 201 Zeichen |
| Skills mit 13 Pflichtabschnitten | 14/14 |
| `hint("Wie entwerfe ich eine REST API?")` | `["api-design-rest"]` |
| `hint("Massnahme zur Datenbankmigration")` | `["db-migration"]` |

## 4. Echtlauf (Skill wird tatsächlich benutzt)

Frage: „Wie entwerfe ich eine REST API mit stabilen Pfaden?" gegen den echten 14-Skill-Korpus,
Profil `local` (Nemotron-3.5-Bolt-E4B):

```
Werkzeugfolge: skill_list → skill_load
Antwort (Auszug): "* Fehlerformat: Nutzen Sie das RFC 7807 Problem Detail Format … 7. Paginierung:
Alle Endpunkte … müssen Paginierung unterstützen. Zusammenfassend: Pfade sollten Nomen
(Ressourcen) sein …"
```

Der Agent hat den Katalog gelesen, den passenden Skill geladen und die Antwort folgt dessen
Regeln. Damit ist R32 (Hinweis), R33 (Laden) und R31 (Katalog) im echten Lauf belegt.

## 5. Abweichungen, Fehler, offene Punkte

| Punkt | Stand |
|---|---|
| Testannahmen zuerst falsch | Drei Testannahmen waren gegenüber dem SPEC zu streng: der Warnhinweis lautete „prüfungspflichtig" (nicht „Prüfung"), der Sync meldet „aktualisiert" (nicht „aktuell"), und der zweite `skill_load` ist laut R33 kein Fehler, sondern ein Hinweis ohne zweite Kopie. Tests an den SPEC angepasst, nicht umgekehrt. |
| Mutanten-Skript hat ungesicherte Arbeit gelöscht | `git checkout -- src/skillagent/loop.py` stellte die committete Fassung wieder her und entfernte damit die noch nicht committeten ST2-Änderungen an `loop.py`. Wiederhergestellt durch erneutes Anwenden der drei Änderungen; das Skript bricht jetzt ab, wenn eine Zieldatei nicht versioniert ist oder der Arbeitsbaum vor dem Lauf nicht sauber ist. |
| R31-Messwert | 2225 statt der geschätzten 4000 Zeichen; im SPEC §15 eingetragen. |
| `examples/skills` | Ein Muster-Skill (`api-design-rest`) liegt bei, damit `skills list` ohne Klon etwas zeigt. Lizenz des Beispiels: eigenes Material, MIT wie das Projekt. |
