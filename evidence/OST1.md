# EVIDENCE — OST1 (O01–O07): Verzeichnis der Arbeiter

Datum: 2026-12-11
Vertrag: `SPEC-FARM.md` Revision 2, §6.1
Freigabe: Franks Wort „Freigabe" (2026-12-11) auf Revision 2

## 1. Ergebnis

Alle sieben Anforderungen sind gebaut und geprüft. `skillagent/farm.py` liest und prüft `farm.toml`,
das Werkzeug `farm_agents` nennt je Arbeiter vier Felder ohne Token, die Erreichbarkeit wird
parallel mit 2 s Frist geprüft und 60 s zwischengespeichert.

## 2. RED

Der RED-Lauf war schwach und das gehört hierher: Nach dem Schreiben der Tests wurde das Modul
kurz weggeschoben, der Lauf endete mit einem Sammelfehler (`ModuleNotFoundError: skillagent.farm`),
also **kein** Test lief rot. Die Tests waren zuerst da, der Code dann — aber ein echter RED mit
Fehlschlägen je Anforderung wurde nicht beobachtet. Das ist derselbe Mangel wie bei ST5 im
Basissystem, und er wird nicht als sauberer RED verkauft.

## 3. GREEN

`tests/test_farm_registry.py`: 8 von 8 grün, 1,2 s.

| Anforderung | Prüfung | Ergebnis |
|---|---|---|
| O01 | `[[agent]]` ohne `url` → Fehler nennt Datei, Eintragsnummer und Feld | grün |
| O02 | gleicher Name zweimal und gleiche URL zweimal → Fehler nennt beide Einträge | grün |
| O03 | `ftp://` → Fehler „Schema … nicht erlaubt, nur http und https" | grün |
| O04 | fremder Host ohne `allow_remote` → Fehler; mit `allow_remote` und `http` → Fehler; mit `https` → geladen | grün |
| O05 | zwei Einträge bei `max_workers = 1` → Fehler mit beiden Zahlen | grün |
| O06 | JSON-Ausgabe hat genau `name`, `url`, `skills`, `erreichbar`; `token` und `description` fehlen; das Werkzeug `farm_agents` liefert dieselben vier Felder als Tabelle | grün |
| O07 | drei nicht erreichbare Arbeiter: alle `nein`, Dauer unter 3 s (parallel, nicht 6 s); Zwischenspeicher gilt 60 s, danach wird neu geprüft | grün |

## 4. GAUNTLET

| Schicht | Befehl | Ergebnis |
|---|---|---|
| Testlauf | `uv run pytest` | **478 passed**, 2 skipped, 5 deselected (vorher 470) |
| Typen | `uv run mypy --strict src` | 0 Fehler, 22 Dateien |
| Lint | `uv run ruff check .` | All checks passed |
| Format | `uv run ruff format --check .` | 114 Dateien unverändert |

## 5. Grenzen

- **Die Erreichbarkeit ist ein HTTP-Abruf, kein A2A-Handschlag.** Geprüft wird, dass
  `/.well-known/agent-card.json` mit 200 antwortet; ob der Arbeiter Aufgaben annimmt, zeigt erst
  OST2.
- **Kein TLS im Prozess.** `https`-Einträge setzen einen Rückspiegel voraus (O04, Basissystem NZ6);
  für den Test genügt die URL-Prüfung, ein echter `https`-Arbeiter ist nicht aufgebaut.
- **Die Obergrenze 3 s im Test ist eine Notbremse**, kein Messwert für den Betrieb; sie fängt nur
  ab, wenn die Prüfung unbemerkt nacheinander läuft.
- **Kein CLI-Unterbefehl in OST1.** Das Werkzeug `farm_agents` steht dem Orchestrator zur Verfügung;
  `start`/`status` folgen in OST5.

## 6. Dateien

- `src/skillagent/farm.py` — `Worker`, `FarmRegistry`, `lade_registry`, `farm_agents_text`,
  `farm_agents_json`, `farm_tools`
- `tests/test_farm_registry.py` — neu, 8 Tests

## 7. Offene Abweichung von der SPEC

`SPEC-FARM.md` nennt den Einstiegspunkt `skillfarm …`. Das Basissystem schließt einen zweiten
Einstiegspunkt aus (`SPEC.md` R136: „Unterbefehl der bestehenden CLI, kein zweiter
Einstiegspunkt"). OST1 bringt noch keinen Einstiegspunkt mit; vor OST4/OST5 muss die Frage
entschieden werden: `skillagent farm …` (ein Einstiegspunkt, Regel des Basissystems) oder
`skillfarm …` (eigener Befehl, wie in dieser SPEC geschrieben).
