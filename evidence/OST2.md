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
| O15 | `RunStore`: Paar merken, zweites Mal erkennen, Kürzen auf drei Zeilen entfernt vier | grün (Funktion), **Server ruft sie nicht auf** |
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

## 5. Offene Punkte, die vor OST5 zu schließen sind

1. **Arbeiterseite des Markers.** `a2a_server.py` muss beim Empfang einer Aufgabe
   `empfange_auftrag(text, store=RunStore(<memory_dir>/farm-runs.jsonl), max_depth=…)` aufrufen
   und den Fehler als JSON-RPC-Fehler zurückgeben. Ohne das ist die Wiederholungssperre (O15)
   und die Marker-Entfernung (O16) im Betrieb nicht wirksam.
2. **Abschnittsprüfung an den Korpus.** Der Verteiler bekommt `abschnitte` als Funktion. Im
   Betrieb muss sie aus dem Skill des Arbeiters kommen; liegt der Skill nicht im Korpus des
   Orchestrators, entfällt die Prüfung — das ist eine Grenze, keine Lücke, aber sie muss im
   Betrieb sichtbar sein.
3. **Budgetprüfung beim Start.** `budget_anpassen` gehört in den Startpfad (OST5), inklusive
   Warnzeile im Protokoll.
4. **Killt keine Fäden.** Ein Teil, der beim Budgetende läuft, schreibt sein Ergebnis erst an
   seiner eigenen Frist (O09 verlangt genau das, deshalb kein Mangel, aber der Betrieb muss
   wissen, dass ein Prozess kurzzeitig weiterarbeitet).

## 6. Dateien

- `src/skillagent/farm_dispatch.py` — `Teil`, `TeilErgebnis`, `baue_marker`, `lies_marker`,
  `RunStore`, `FarmDispatcher`, `empfange_auftrag`, `budget_anpassen`, `zusammensetzen`
- `tests/support/fake_peer.py` — Prüf-Arbeiter mit Card, `SendMessage`, `GetTask`
- `tests/test_farm_dispatch.py` — neu, 16 Tests
