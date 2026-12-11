# EVIDENCE ST8 — zweiter Skill-Leser (R112–R117)

Stand: SPEC Revision 22. Bau: `src/skillagent/skills.py`; Grund: Franks Satz „Setze das so um,
Beide Wege" (E15).

## Was gebaut wurde

`parse_skill()` erkennt den Leser **am Inhalt**:

- Rumpf enthält alle 13 Abschnitte → strenger Leser (`format = "skiLL.Md"`), unverändert.
- Rumpf ohne diese Abschnitte, aber `name` und `description` vorhanden → toleranter Leser nach
  der Agent-Skills-Spezifikation (`format = "agent-skills"`).
- Weder noch → `SkillFormatError`; eine kaputte Datei bricht den Korpus nicht ab (R29 bleibt).

Der tolerante Leser prüft `name` (1–64, `a-z0-9-`, kein `-` am Rand, kein `--`) und
`description` (1–1024). `license`, `compatibility`, `metadata`, `allowed-tools` landen im
`frontmatter` und werden nicht ausgewertet.

## Anforderungen

| ID | Anforderung (kurz) | Beleg |
| --- | --- | --- |
| R112 | Leser am Inhalt erkannt, `Skill.format` gesetzt | `test_r112_strict_body_uses_the_strict_reader`, `test_r112_free_body_uses_the_tolerant_reader`, `test_r112_detection_is_by_content_not_by_folder`, `tests/test_skills.py::test_r29_missing_section_switches_to_the_tolerant_reader` |
| R113 | Namens- und Beschreibungsregeln, Grund im Fehler | `test_r113_bad_names_are_refused` (4 Fälle), `test_r113_missing_description_is_refused`, `test_r113_long_description_is_refused`, `test_r113_broken_file_does_not_stop_the_corpus`, `test_r113_name_without_yaml_or_without_name`, `tests/test_skills.py::test_r29_missing_section_without_description_is_an_error` |
| R114 | Trefferwörter aus der Beschreibung, ohne Füllwörter | `test_r114_hint_uses_description_words`, `test_r114_hint_ignores_filler_words`, `test_r114_strict_reader_keeps_triggers`, `test_r114_matching_without_trailing_s` |
| R115 | `scripts/` wird nicht gelesen, aber benannt | `test_r115_load_names_the_missing_execution_path`, `test_r115_no_sentence_without_scripts` |
| R116 | `skill_list` nennt Format und Programme | `test_r116_list_names_format_and_scripts`, `tests/test_skills.py::test_r31_catalogue_names_description_triggers_only` |
| R117 | Kein Ausführungsweg | `test_r117_no_execution_tool_exists` (Werkzeugliste enthält kein Shell-/Prozess-/Eval-Werkzeug) |

## Echte fremde Skills

Am 2026-12-11 geladen, ohne Umbau der Dateien:

| Datei | vorher | jetzt |
| --- | --- | --- |
| `anthropics/skills/skills/pdf/SKILL.md` | `Pflichtabschnitte fehlen: …` | **geladen**, `agent-skills`; `scripts: ja`, sobald der Ordner `scripts/` enthält (in der Probe nachgestellt) |
| `anthropics/skills/skills/docx/SKILL.md` | abgelehnt | **geladen** |
| `anthropics/skills/skills/brand-guidelines/SKILL.md` | abgelehnt | **geladen** |
| `tt-a1i/archify/archify/SKILL.md` | abgelehnt | **geladen** (SKILL.md allein; die Node-CLI bleibt ungenutzt, R117) |

## Gesamtlauf

```
uv run pytest -q --cov=skillagent   362 passed, 2 skipped, 4 deselected
                                    Coverage 100 % (2210 Anweisungen)
uv run mypy --strict src            Success: no issues found in 17 source files
uv run ruff check .                 All checks passed!
uv run ruff format --check .        86 files already formatted
```

## Mutationsbilanz (neue Mutanten)

| Mutant | Tötung durch |
| --- | --- |
| M55 Erkennung folgt dem Ordnernamen (Abschnittsprüfung aus) | `test_r112_*`, `test_r29_*` |
| M56 Namensregel aus | `test_r113_bad_names_are_refused` |
| M57 Beschreibungsgrenze aus | `test_r113_long_description_is_refused` |
| M58 keine Wörter aus der Beschreibung | `test_r114_hint_uses_description_words` |
| M59 Hinweis auf `scripts/` fehlt | `test_r115_load_names_the_missing_execution_path` |
| M60 Katalog ohne Format | `test_r116_list_names_format_and_scripts` |
| M61 Füllwörter wieder erlaubt | `test_r114_hint_ignores_filler_words` |
| M62 kein `s`-Abgleich | `test_r114_matching_without_trailing_s` |

Gesamt: **62 von 62 getötet** (M1–M62), 0 Überlebende, 0 Hänger — in **einem** Durchgang
(`bash scripts/mutants.sh`: 62 × GETOETET, keine Zeile UEBERLEBT/HAENGT/FEHLER).

Vorher hatte es zwei Durchgänge gekostet, weil M49 (unbegrenzte Warteschlange) den Lauf
blockierte: `test_st8_429_on_the_facade_carries_retry_after` schickte seine Anfrage ohne
Zeitgrenze und hing beim Mutanten, statt zu scheitern. Der Test greift jetzt über einen Faden mit
Zeitgrenze und gibt im `finally` bis zu vier Plätze frei, damit ein blockierter Serverfaden den
Prozess nicht am Beenden hindert. Ein hängender Mutant ist kein getöteter Mutant.

## Grenzen

- **Die Erwartung „Skill erkennen und ausführen" gilt nur für Anleitungen.** Ein Skill, dessen
  Schritte die vorhandenen Werkzeuge nutzen, wird befolgt (belegt: `kurs-bote`, Werkzeugfolge
  `skill_load → search_notes → read_note`). Ein Skill, der ein Programm startet, bleibt Text; R115
  sagt das im Ladetext.
- **`references/` und `assets/` werden nicht gelesen.** Für Dateien außerhalb der Notizen gibt es
  kein Werkzeug.
- **Der tolerante Leser prüft keine Abschnitte.** Ein fremder Skill kann also Regeln enthalten,
  die dieses System nicht durchsetzt (z. B. `allowed-tools`).
- **Die Trefferwörter sind eine Heuristik** (Länge ≥ 3, Füllwortliste, `s`-Abgleich). Sie wurde an
  fünf Fällen geprüft, nicht an einem großen Korpus gemessen.
