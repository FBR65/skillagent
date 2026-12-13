# EVIDENCE — OST3 (O20–O22): Ablage je Auftrag, Korrelation, Aufbewahrung

Datum: 2026-12-11
Vertrag: `SPEC-FARM.md` Revision 6, §6.5
Freigabe: Franks Wort „OST3 Freigabe" (2026-12-11)

## 1. Ergebnis

Jeder Auftrag hat einen eigenen Ordner mit `auftrag.json`, `teile.jsonl` und `ergebnis.md`. Die
Teile werden **beim Abschluss** geschrieben, nicht am Ende — ein abgebrochener Lauf hinterlässt
deshalb Auftrag und Teile, aber kein Ergebnis. Aufgeräumt wird nach jedem abgeschlossenen Lauf.
Jede Protokollzeile eines Arbeiters trägt die Laufkennung, sodass ein Auftrag über alle Agenten
auswertbar ist.

## 2. RED

Wie bei OST1 und OST2: Tests nach dem Code, kein beobachteter RED. Ein Fehler kam dabei aber
ans Licht und ist behoben — der Parameter `auftrag` fehlte in `dispatch()`, der erste Testlauf
scheiterte mit `TypeError` (drei Tests rot), das ist der einzige echte RED dieser Stufe.

## 3. GREEN — `tests/test_farm_ablage.py`, 6 Tests, 1,9 s

| Anforderung | Prüfung | Ergebnis |
|---|---|---|
| O20 | nach einem Lauf: `auftrag.json` mit Auftrag, `depth`, `zeit`; `teile.jsonl` mit einer Zeile je Teil; `ergebnis.md` mit den vier Abschnitten | grün |
| O20 | abgebrochener Lauf (Budget 0,2 s bei 2 s Laufzeit): `auftrag.json` da, `ergebnis.md` fehlt | grün |
| O21 | `ToolLogger` schreibt `run_id`, wenn eine Kennung gesetzt ist; ohne Kennung bleibt die Zeile wie bisher (fünf Felder) | grün |
| O21 | der A2A-Server setzt die Kennung aus dem Marker, der Agent sieht sie während des Laufs, danach ist sie zurückgesetzt | grün |
| O22 | fünf Läufe bei `keep_runs = 3`: die drei jüngsten bleiben, Aufräumen nach jedem Lauf, nicht nur beim Start | grün |
| O20/O21 | Ablage und Protokoll nennen dieselbe Kennung | grün |

## 4. GAUNTLET

| Schicht | Befehl | Ergebnis |
|---|---|---|
| Testlauf | `uv run pytest` | **506 passed**, 2 skipped, 5 deselected (vorher 500) |
| Typen | `uv run mypy --strict src` | 0 Fehler, 25 Dateien |
| Lint | `uv run ruff check .` | All checks passed |
| Format | `uv run ruff format --check .` | 122 Dateien unverändert |

## 5. Grenzen

- **`farm-runs.jsonl` ist von der Aufbewahrung ausgenommen** (O15). Der Verteiler schreibt Läufe
  auf, die Sperre der Arbeiter wächst also getrennt; geleert wird sie nur vom Betreiber bei
  stehenden Units.
- **Die Aufbewahrung zählt Ordner, nicht Bytes.** Ein Lauf mit vielen großen Teilen kann die
  Ablage trotz `keep_runs = 50` groß machen; `farm.keep_runs` ist die einzige Grenze.
- **`ergebnis.md` schreibt der Aufrufer.** Der Verteiler kennt das zusammengesetzte Ergebnis
  nicht selbst; `FarmDispatcher.beende(run_id, text)` muss vom Orchestrator (OST5) oder von der
  Schnittstelle (OST4) gerufen werden. Bis dahin bleibt `ergebnis.md` aus.
- **Kein Sperren der Ablage über Prozesse.** Zwei Prozesse auf derselben `state_dir` schreiben
  ohne gemeinsame Sperre; das Basissystem verhindert das über die `flock` auf `memory_dir`
  (`SPEC.md` R146), die Farm verlässt sich darauf.

## 6. Dateien

- `src/skillagent/farm_ablage.py` — `LaufAblage` mit `beginne`, `teil`, `beende`, `aufraeumen`, `laeufe`
- `src/skillagent/farm_context.py` — `setze_lauf`, `aktueller_lauf`, `loesche_lauf`
- `src/skillagent/memory.py` — `ToolLogger.log` schreibt `run_id`, wenn eine Kennung gesetzt ist
- `src/skillagent/a2a_server.py` — setzt und löscht die Kennung um den Agentenlauf, in beiden Empfangswegen
- `src/skillagent/farm_dispatch.py` — `ablage` und `auftrag` in `dispatch`, `beende`
- `tests/test_farm_ablage.py` — neu, 6 Tests
