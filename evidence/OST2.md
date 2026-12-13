# EVIDENCE — OST2 (O08–O19): Verteilen, Fristen, Marker, Ergebnisvertrag

Datum: 2026-12-11
Vertrag: `SPEC-FARM.md` Revision 4, §6.2 und §6.3
Freigabe: Franks Wort „OST2 Go" (2026-12-11)

## 1. Ergebnis

Der Kern der Verteilung steht und ist geprüft: `farm_dispatch` sendet Teile parallel, hält je Teil
eine Frist und ein Gesamtbudget, macht aus Ausfällen einen Status statt einer Ausnahme, prüft die
Pflichtabschnitte mit genau einer Nachforderung und setzt das Gesamtergebnis im Code zusammen.

**Drei Stellen sind noch nicht verdrahtet** und werden hier nicht als fertig ausgegeben:
Der Marker wird im Verteiler gesetzt und geprüft, aber der A2A-Server eines Arbeiters ruft
`empfange_auftrag` noch nicht auf (O15/O16 Arbeiterseite). Die Abschnittsprüfung nimmt eine
austauschbare Funktion; der Anschluss an einen Skill-Korpus fehlt (O17). `budget_anpassen` ist
gebaut und getestet, wird aber von keinem Startpfad aufgerufen (O10), weil es noch keinen
Startpfad gibt.

## 2. RED

Wie bei OST1 schwach und so benannt: Die Tests entstanden nach dem Modul. Ein echter RED mit
Fehlschlägen je Anforderung wurde **nicht** beobachtet.

## 3. GREEN — `tests/test_farm_dispatch.py`, 16 Tests, 8,3 s

| Anforderung | Prüfung | Ergebnis |
|---|---|---|
| O08 | mehr Teile als `max_parts` → Fehler mit Grenze; unbekannter Arbeiter → Fehler mit der Liste der bekannten | grün |
| O09 | Teil mit 3 s Laufzeit bei 0,5 s Frist endet als Fehler, nicht als Erfolg; Gesamtbudget 0,3 s → Teil `zeitueberschreitung`, `budget: true`, Ergebnis wird trotzdem geliefert | grün |
| O10 | `budget_anpassen(240, 300)` → unverändert; `budget_anpassen(400, 300)` → 150,0 s mit Warnzeile | grün (Helfer), **nicht verdrahtet** |
| O11 | acht Teile à 2 s gegen acht Prüf-Arbeiter: alle `ok`, Dauer unter 6 s (parallel, nicht 16 s) | grün |
| O12 | ein toter Arbeiter neben einem gesunden: gesunder Teil `ok`, toter Teil `nicht erreichbar`/`fehler` mit URL, Auftrag läuft durch | grün |
| O13 | jeder Teil trägt `agent`, `status`, `text`, `ms`, `nachforderungen`, `fehlende`, `url` | grün |
| O14 | `depth = 3` bei `max_depth = 3` → Fehler „Grenze 3", kein Aufruf | grün |
| O15 | `RunStore`: Paar merken, zweites Mal erkennen; **geänderte Fassung vom 2026-12-11**: Eintrag speichert das Ergebnis, ein zweiter Aufruf liefert es zurück (kein zweiter Modellaufruf), Einträge älter als `farm.run_keep_s` fallen beim Aufräumen weg | grün, siehe §5.2 |
| O16 | Verteiler setzt `[farm:run=…;depth=…;seq=…]` als erste Zeile; Modelltext mit Marker → Fehler; kaputter Marker → „unbrauchbar"; `empfange_auftrag` weist Doppelte und zu große Tiefe ab | grün (Funktion), **Server ruft sie nicht auf** |
| O17 | Antwort ohne `Ergebnis` → genau eine Nachforderung, zweiter Text nennt den Abschnitt | grün |
| O18 | Antwort bleibt ohne Abschnitt → Status `format_fehlt`, fehlende Namen im Ergebnis, Auftrag läuft weiter | grün |
| O19 | `zusammensetzen` erzeugt „Auftrag", „Teile", „Ergebnis", „Lücken"; fehlende Zusammenfassung → „keine Zusammenfassung"; ausgefallener Teil steht unter „Lücken" | grün |

Messwerte: acht Teile à 2 s in **2,4 s** Gesamtzeit (parallel), ein Teil mit 0,5 s Frist bricht
nach 0,5 s ab, Gesamtbudget 0,3 s liefert Teilergebnis nach 0,3 s.

## 4. GAUNTLET

| Schicht | Befehl | Ergebnis |
|---|---|---|
| Testlauf | `uv run pytest` | **494 passed**, 2 skipped, 5 deselected (vorher 478) |
| Typen | `uv run mypy --strict src` | 0 Fehler, 23 Dateien |
| Lint | `uv run ruff check .` | All checks passed |
| Format | `uv run ruff format --check .` | 118 Dateien unverändert |

## 5. Die drei Anschlüsse sind geschlossen (2026-12-11, nachgezogen)

| Anschluss | Umsetzung | Beleg |
|---|---|---|
| Arbeiterseite des Markers | `A2AApp` nimmt `farm_runs` und `farm_max_depth`; beide Empfangswege (Strom und JSON) rufen `_farm_empfang` auf, das `empfange_auftrag` ausführt. Marker wird entfernt, ein zweiter Aufruf mit demselben `(run_id, seq)` endet als JSON-RPC-Fehler „schon bearbeitet", zu große Tiefe als „Grenze 3" | `test_anschluss_server_entfernt_marker_und_weist_doppelte_ab` |
| Abschnittsprüfung am Korpus | `abschnitte_aus_korpus(registry, korpus)` bildet Arbeiter → Skill → Pflichtabschnitte; `baue_verteiler` verkabelt es. Fehlt der Skill im Korpus, trägt das Teil `ohne_pruefung: true` — die Grenze ist sichtbar, nicht still | `test_anschluss_abschnitte_kommen_aus_dem_korpus`, `test_anschluss_ohne_korpus_ist_im_ergebnis_sichtbar` |
| Budgetprüfung im Startpfad | `FarmSettings` liest `max_parts`, `part_timeout_s`, `total_budget_s`, `keep_runs`, `state_dir` aus `[farm]`; `baue_verteiler` ruft `budget_anpassen` auf und gibt die Warnzeile zurück | `test_anschluss_budget_wird_beim_bauen_geprueft` |

Damit sind 500 Tests grün (vorher 494), mypy und ruff unverändert sauber.

**Ein Fehler beim Verdrahten gefunden und behoben:** Die Nachforderung aus O17 trug dieselbe
`seq` wie der erste Aufruf und wäre von der Wiederholungssperre als „schon bearbeitet"
abgewiesen worden — die Formatprüfung hätte im Betrieb mit gesetzter Sperre nie gegriffen.
Behoben durch die Kennzeichnung aus O15: die Nachforderung trägt `;nf=1` im Marker, wird nicht
gesperrt und nicht als zweites Paar eingetragen. Belege: `test_o15_nachforderung_ist_erlaubt`
und `test_o15_verteiler_schickt_nachforderung_mit_nf`.

## 5.2 Wiederholungssperre mit Ergebnis und Frist (2026-12-11, nach Franks Frage)

Franks Frage: „Warum wird die Sperre nicht am Ende des Laufes aufgehoben?" Antwort: weil ein
gelöschter Eintrag genau den Fall öffnet, den die Sperre schließt — der Arbeiter hat gerechnet,
die Antwort geht auf dem Rückweg verloren, der Orchestrator wiederholt. Deshalb bleibt der
Eintrag, aber er trägt jetzt das Ergebnis:

| Verhalten | vorher | jetzt |
|---|---|---|
| zweiter Aufruf mit gleichem `(run_id, seq)` | Fehler „schon bearbeitet" | **gespeichertes Ergebnis**, kein Modellaufruf |
| Eintrag ohne Ergebnis (Absturz im Lauf) | Fehler | Fehler „schon bearbeitet, Ergebnis steht noch aus" |
| Wachstum | unbegrenzt, nur Betreiber leert | Einträge älter als `farm.run_keep_s` (7 Tage) fallen beim Aufräumen weg |
| Nachforderung (`nf=1`) | nicht gesperrt | nicht gesperrt, wird nicht eingetragen |

Belege: `test_o15_wiederholung_liefert_das_gespeicherte_ergebnis`,
`test_o15_ohne_ergebnis_gilt_als_schon_bearbeitet`, `test_o15_haltbarkeitsfrist_entfernt_alte_eintraege`,
`test_anschluss_server_entfernt_marker_und_weist_doppelte_ab` (zweiter Aufruf jetzt mit Ergebnis).

Grenze, die bleibt: nach Ablauf der Frist rechnet ein wiederholter Aufruf neu. Das ist die
zugesagte Haltbarkeit, keine Lücke — steht so in ORIS2.

## 5.1 Grenzen, die bleiben

1. **`RunStore` muss noch an die Laufzeit gereicht werden.** Der Server kann die Sperre, aber
   der Startpfad (OST5) baut ihn noch nicht aus `memory_dir` und `farm.keep_runs`; bis dahin
   läuft der Server ohne Sperre, so als wäre `farm_runs=None` gesetzt.
2. **Der Startpfad fehlt weiter.** `RunStore` und `farm_keep_runs` werden erst in OST5 aus
   `memory_dir` gebaut und an `A2AApp` gereicht; bis dahin läuft ein Arbeiter ohne Sperre.
4. **Killt keine Fäden.** Ein Teil, der beim Budgetende läuft, schreibt sein Ergebnis erst an
   seiner eigenen Frist (O09 verlangt genau das, deshalb kein Mangel, aber der Betrieb muss
   wissen, dass ein Prozess kurzzeitig weiterarbeitet).

## 6. Dateien

- `src/skillagent/farm_dispatch.py` — `Teil`, `TeilErgebnis`, `baue_marker`, `lies_marker`,
  `RunStore`, `FarmDispatcher`, `empfange_auftrag`, `budget_anpassen`, `zusammensetzen`
- `tests/support/fake_peer.py` — Prüf-Arbeiter mit Card, `SendMessage`, `GetTask`
- `tests/test_farm_dispatch.py` — neu, 16 Tests
