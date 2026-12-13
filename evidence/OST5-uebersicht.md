# EVIDENCE — Übersicht ohne Browser (O46–O48, E26)

Datum: 2026-12-11
Freigabe: Franks Antwort „1. A+B“, „2. kein C“, „3. Ja“ auf die Frage nach der Board-Form

## 1. Ergebnis

Es gibt jetzt zwei Wege, den Zustand der Farm zu lesen, beide ohne Browser:

- `GET /farm/laeufe` — Übersicht als JSON, hinter `Bearer`, ohne einen Arbeiter anzufassen.
- `skillagent farm status` — dieselbe Übersicht als Tabelle, mit `--watch` alle zwei Sekunden neu.
- Ein Lauf ohne `ergebnis.md`, dessen jüngste Datei älter als `farm.still_seit_s` (300 s) ist,
  gilt als **hängend** und wird mit Stille genannt. Er wird nicht beendet und nicht verändert.

## 2. Handlauf am echten Bestand

```
$ skillagent farm status --registry farm-oss.toml --state state-oss
Rolle       Name          Zustand   PID
orchestrator orchestrator  steht     -
Laeufe in der Ablage: 4

Lauf         Alter   Zustand     Teile                       Dauer     Stille
haengtbeispiel1 12 min  haengt      ok 1                          1400 ms   12 min
d28c7411b5b4 17 min  fertig      ok 2                          6706 ms   16 min
10507f277fb5 17 min  fertig      ok 2                          6755 ms   17 min
6e44d8734a1c 19 min  fertig      ok 2                          7064 ms   19 min
```

Der hängende Lauf ist ein künstlicher Eintrag (`haengt.py`: `auftrag.json` und `teile.jsonl` mit
Alter 12 Minuten, kein `ergebnis.md`) — er zeigt die Erkennung, nicht einen echten Hänger.

Die Schnittstelle am selben Bestand:

```
$ curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8899/farm/laeufe
401
$ curl -s .../farm/laeufe -H "Authorization: Bearer <token>"
{"laeufe": [{"run_id": "d28c7411b5b4", "auftrag": "Übersetze das französische Rätsel …",
             "depth": 0, "start": 1797166504.9,
             "teile": {"ok": 2, "format_fehlt": 0, "nicht erreichbar": 0,
                       "zeitueberschreitung": 0, "fehler": 0},
             "anzahl": 2, "dauer_ms": 6706, "fertig": true,
             "still_seit_s": 1008.4, "haengt": false}, …]}
```

## 3. GREEN — `tests/test_farm_uebersicht.py`, 6 Tests

| Anforderung | Prüfung | Ergebnis |
|---|---|---|
| O46 | alle Felder je Lauf, Zählung über genau die fünf Zustände aus O13 | grün |
| O46 | jüngster Lauf steht oben | grün |
| O46 | `GET /farm/laeufe`: ohne Token 401, mit Token Liste mit `run_id`, `teile`, `auftrag` | grün |
| O47 | Tabelle nennt Kennung, Zustand (`fertig`, `haengt`), Teile, Dauer, Stille | grün |
| O47 | `status_text` zeigt Prozesse und Läufe in einem Bild | grün |
| O48 | Lauf mit Alter 900 s ohne Ergebnis → `haengt: true`, `still_seit_s ≥ 890`; frischer Lauf → `false` | grün |

## 4. GAUNTLET

| Schicht | Befehl | Ergebnis |
|---|---|---|
| Testlauf | `uv run pytest` | **553 passed**, 2 skipped, 5 deselected (vorher 547) |
| Typen | `uv run mypy --strict src` | 0 Fehler, 28 Dateien |
| Lint | `uv run ruff check .` | All checks passed |
| Format | `uv run ruff format --check .` | 138 Dateien unverändert |

## 5. Grenzen

- **Die Stille ist eine Dateibeobachtung, keine Prozessaufsicht.** Ein Lauf, der rechnet, aber
  nichts schreibt, gilt nach 300 s als hängend, obwohl er arbeitet. Die Anzeige sagt „seit wann
  keine Datei mehr kam", nicht „der Prozess lebt".
- **`--watch` liest nur die Ablage.** Läuft der Orchestrator in einem anderen Prozess auf einer
  anderen Maschine, sieht das Terminal nichts; dafür ist `GET /farm/laeufe` da.
- **Kein Schreibweg.** Das war die Bedingung beider Wege: sie zeigen an, sie ändern nichts. Ein
  hängender Lauf wird nicht beendet — dafür ist `farm stop` da, und das ist bewusst getrennt.
- **Die Tabelle ist auf zehn Läufe begrenzt** (`grenze = 10`), die Schnittstelle liefert alle. Wer
  mehr sehen will, hebt die Grenze im Code oder fragt die Schnittstelle.

## 6. Dateien

- `src/skillagent/farm_ablage.py` — `uebersicht`, `_eintrag`, `_ordner_nach_zeit`
- `src/skillagent/farm_supervisor.py` — `status_text(uebersicht=…)`, `lauf_tabelle`, `_dauer`
- `src/skillagent/farm_api.py` — `GET /farm/laeufe`, `still_seit_s` im Dienst
- `src/skillagent/cli.py` — `--watch`, `--interval`, Übersicht im `status`
- `src/skillagent/farm.py` — `FarmSettings.still_seit_s`
- `tests/test_farm_uebersicht.py` — neu, 6 Tests
