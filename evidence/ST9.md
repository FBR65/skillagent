# EVIDENCE ST9 — Sandbox-Ausführung (R118–R143)

Stand: SPEC Revision 29. Bau: `src/skillagent/sandbox.py`, `cli.py` (doctor, pull-image),
`config.py` (`[run]`), `tools.py` (`WRITE_TOOLS`), `examples/configs/*.toml`.

## Was gebaut wurde

Ein Weg, fremden Code zu starten: `run_skill_script(skill, programm, argumente)`. Der Aufruf
baut eine `podman run`-Zeile ohne Shell, montiert den Skillordner lesend und einen privaten
Arbeitsordner als `/out`, wartet mit Zeitgrenze und übernimmt danach die Dateien in
`<run.out_dir>/<sitzung>/<lauf-id>/`.

## Echtlauf: Grenzen, nicht Behauptungen

`docker.io/library/python:3.12-slim`, Skript, das die Grenzen selbst prüft:

```
NETZ: blockiert (OSError)
SKILL: schreibgeschuetzt (OSError)
WURZEL: schreibgeschuetzt (OSError)
/out: schreibbar
/tmp: schreibbar
uid=1000 gid=1000
```

Ergebnis: `stop_reason: ok`, Exitcode 0, zwei Dateien übernommen (`grenzen.txt`, `probe.txt`).
Zweiter Lauf mit Argumenten: `stdout: "gelaufen unter 3.12.14"`, `Dateien: [('bericht.txt', 15)]`.

## Anforderungen

| ID | Beleg |
| --- | --- |
| R118 (ein Weg, Erlaubnisliste, relative Pfade) | `test_r118_program_outside_the_allowlist_is_refused`, `…_outside_the_skill_folder_is_refused`, `…_absolute_program_path_is_refused`, `…_arguments_are_a_list_never_a_shell`, `test_st9_absolute_script_argument_is_refused`, `test_st9_cross_platform_program_separator`, `test_st9_script_path_too_deep` |
| R119 (Podman-Grenzen) | `test_r119_command_carries_every_limit` (`--network none`, `--read-only`, `--cap-drop ALL`, `no-new-privileges`, `--pids-limit`, `--memory`, `--cpus`) |
| R120 (nur Skill lesend, keine Umgebung) | `test_r120_skill_is_mounted_read_only_and_env_is_empty`, `test_r120_no_home_and_no_geheimnis` |
| R121 (Zeit, Budget, Ausgabegrenze, getrennte Endwerte) | `test_r121_timeout_ends_with_its_own_reason`, `test_r121_output_is_capped_with_a_note`, `test_r121_budget_ends_before_a_second_start` |
| R122 (Exitcode ist Ergebnis, fehlendes Podman ist Fehler) | `test_r122_nonzero_exit_is_a_result_not_a_crash`, `test_r122_missing_podman_is_reported` |
| R123 (Freigabe je Paar, nichts ohne Freigabe) | `test_r123_approval_is_asked_per_pair`, `test_r123_without_approval_nothing_runs` |
| R124 (Protokoll ohne Argumenttexte) | `test_r124_log_has_no_argument_text` |
| R125 (kein Auto-Pull) | `test_st9_disabled_or_without_image`, `test_st9_pull_image_runs_podman_pull`, `test_r138_pull_image_requires_confirmation` |
| R126 (Ablehnungen mit Grund) | `test_st9_unknown_skill_is_refused`, `test_st9_tool_without_skill_root_and_missing_folder` |
| R139 (ein beschreibbarer Ordner) | `test_r119_command_carries_every_limit` (zwei Mounts), `test_r120_skill_is_mounted_read_only_and_env_is_empty` |
| R140 (Übernahme, Pfad- und Größengrenzen) | `test_r140_artifacts_are_copied_with_hash`, `test_r140_paths_are_reduced`, `test_r140_symlink_is_rejected`, `test_r140_too_many_files_and_too_large`, `test_r140_depth_limit`, `test_st9_too_large_file_is_rejected` |
| R141 (Name, Größe, SHA-256 im Ergebnis) | `test_st9_report_contains_stdout_stderr_and_files` |
| R142 (harte Grenzen, `partial_ok`) | `test_r142_partial_ok_keeps_the_valid_files`, `test_st9_clearing_when_a_rejected_file_comes_last`, `test_st9_partial_ok_with_rejected_file_marks_ausgabe` |
| R143 (Nebenläufigkeit) | `test_r143_parallel_limit_waits_then_refuses` |
| R134–R137 (Blaupause) | `test_r137_three_example_configs_load`, `test_r136_doctor_reports_each_check`, `test_st9_doctor_reports_sandbox_state`, `test_st9_run_section_must_be_a_table`, `test_st9_build_agent_registers_the_tool_only_when_enabled` |
| R138 (`pull-image`) | `test_st9_pull_image_paths`, `test_st9_pull_image_without_podman`, `test_st9_cli_dispatches_doctor_and_pull_image` |

## Gesamtlauf

```
uv run pytest -q --cov=skillagent   411 passed, 2 skipped, 4 deselected
                                    Coverage 100 % (2480 Anweisungen)
uv run mypy --strict src            Success: no issues found in 18 source files
uv run ruff check .                 All checks passed!
```

## Mutationsbilanz

**75 von 75 getötet** in einem Durchgang (M1–M75, keine Zeile `UEBERLEBT`/`HAENGT`/`FEHLER`).

Neu: M63–M75. M63–M73 und M75 werden getötet; **M74 musste ersetzt werden**: er hieß „Protokoll
speichert Argumente" und überlebte, weil `ToolLogger` nur einen **Hash** der Argumente schreibt —
jede Änderung am Argumentinhalt ist im Protokoll unsichtbar, der Mutant war also äquivalent. An
seiner Stelle steht jetzt „Protokoll wird nicht geschrieben", und der wird getötet.

## Nachtrag Revision 31 — Frist, Sperre, Hinweis

| Anforderung | Beleg |
| --- | --- |
| R143 Warteschlange mit eigener Frist `run.queue_deadline_s` | `test_st9_queue_has_its_own_deadline` |
| R146 eine Ablage, ein Prozess (`flock` auf `<memory_dir>/.lock`) | `tests/test_lock.py` (3 Tests: zweite Sperre abgelehnt, Freigabe, `serve` und `chat` enden mit 1) |
| R25 Kürzung des Wiki-Index wird im Prompt benannt | `test_st9_index_truncation_is_visible`, `tests/test_memory_wiki.py::test_r25_index_is_cut_at_a_complete_line` |
| R145 A2A-Aufgabenfrist endet mit `TASK_STATE_FAILED` und „frist" | `tests/test_a2a_stream.py::test_r145_task_deadline_ends_with_failed` |

## Grenzen, die der Bau nicht aufhebt

- **Rootless Podman ist eine Grenze, kein Beweis.** Ein Ausbruch aus dem Container ist nicht
  ausgeschlossen; das steht als Risiko in der SPEC.
- **`--userns keep-id`** lässt den Prozess unter der Host-UID laufen (Echtlauf: `uid=1000`), damit
  er den Ausgabeordner beschreiben darf. Damit sieht er Dateien im Ausgabeordner mit
  Host-Rechten — bewusst, weil der Agent sie danach selbst übernimmt.
- **`/tmp` im Container ist beschreibbar** (32 MiB tmpfs). Ein Skill kann dort arbeiten; nichts
  davon wird übernommen.
- **Die Übernahme hängt an einer Freigabe.** Ohne Freigabe (Serverbetrieb) wird nichts kopiert —
  die Dateien im privaten Arbeitsordner werden gelöscht.
- **Kein Netz heißt kein Netz.** Skills, die Pakete nachladen (ppt-agent, vieles aus
  `anthropics/skills`), scheitern im Container. Das ist die Folge der Vorgabe, nicht ein Fehler.
