# EVIDENCE — OST6 (O37–O40): drei Echtläufe mit zwei Arbeitern

Datum: 2026-12-11
Vertrag: `SPEC-FARM.md` Revision 11, §6.7
Freigabe: Franks Wort „Freigabe OST6, die einzelnen Schritte des französischen Rätsels soll
entsprechend auf verschiedene Agents verteilt werden, der Orchestrator soll dann entsprechend
agieren"

## 1. Ergebnis

Der Verbund arbeitet: zwei Arbeiter mit je einem Skill, ein Orchestrator mit dem Skill
`farm-orchestrator`, ein Verzeichnis, ein Verteiler. Gemessen sind die drei Läufe aus O38–O40 mit
echten Modellaufrufen gegen `Nemotron-3.5-Bolt-E4B` über llama-swap, echte A2A-Aufrufe zwischen
Prozessen und echten Dateien in der Ablage.

**Der Orchestrator verteilt, aber nicht zuverlässig in einem Aufruf.** Das ist das wichtigste
Messergebnis dieser Stufe und steht in §5.

## 2. Der Aufbau

| Rolle | Port | Skill | Sitzung |
|---|---|---|---|
| `uebersetzer` | 8811 | `uebersetzen-franzoesisch` | eigener Prozess, `skillagent serve` |
| `raetsel` | 8812 | `zahlenraetsel-loesen` | eigener Prozess, `skillagent serve` |
| Orchestrator | 8899 | `farm-orchestrator` | `skillagent farm serve` |
| Orchestrator im Gespräch | — | `farm-orchestrator` | `skillagent chat --farm farm.toml` |

## 3. Die drei Läufe (O38–O40)

### O38 — zwei Arbeiter, ein Auftrag

`POST /auftrag` mit `teile` (zwei Zeilen) und `warte: true`:

```
HTTP 200, 28,5 s, status fertig, code null
## Teile
- uebersetzer: ok (14205 ms)
- raetsel:      ok (28517 ms)
## Lücken
keine
```

Beide Teile `ok`, Gesamtdauer 28,5 s bei 42,7 s Teilsumme — **die Teile liefen parallel**.
Ordner: `auftrag.json`, `teile.jsonl` (2 Zeilen), `ergebnis.md` — alle drei da.

### O39 — ein Arbeiter abgeschaltet

`raetsel` beendet (`pkill`), derselbe Auftrag:

```
HTTP 200, 11,4 s, status fertig
- uebersetzer: ok (11424 ms)
- raetsel:      nicht erreichbar (7 ms) — http://127.0.0.1:8812
## Lücken
- raetsel: nicht erreichbar
```

Der Auftrag bleibt `fertig`, die Lücke steht im eigenen Abschnitt, der ausgefallene Arbeiter wird
nicht ersetzt und nicht selbst gerechnet.

### O40 — zwei Aufträge gleichzeitig

Zwei Aufträge parallel gestartet, verschiedene Arbeiter, verschiedene `run_id`:

```
B: status=fertig run=c424e2b22030 teile=['raetsel']
A: status=fertig run=0d21a399f314 teile=['uebersetzer']
Dauer beide: 8,3 s
```

Keine Vermischung: jedes `teile.jsonl` enthält genau seinen Teil.

## 4. Der Orchestrator im Gespräch — sechs Läufe, und was sie zeigten

| Lauf | Ergebnis | Befund |
|---|---|---|
| `farm-fr-1` | Antwort richtig, aber **kein** `farm_dispatch` | Der Orchestrator rief `a2a_send` direkt auf — die Route zum Arbeiter, die §12 ausschließt. **Behoben:** im Farmbetrieb wird `a2a_send` nicht mehr registriert |
| `farm-fr-2` | `uebersetzer` 14,4 s, `raetsel` 6,4 s, beide `ok` | Arbeit verteilt, Antwort richtig (36), aber **zwei** Aufrufe statt einem |
| `farm-fr-3` | Abbruch nach 8 Schritten | Das Modell schickte JSON in einem Textfeld und verlor dabei `auftrag`. **Behoben:** Zeilenformat `agent \| Auftrag` |
| `farm-fr-4` | ein Arbeiter, Antwort richtig | Modell bildete nur einen Teil und antwortete den Rest selbst |
| `farm-fr-5` | Abbruch nach 8 Schritten | Modell legte den Text in den Parameter `auftrag` statt `teile`. **Behoben:** nur noch ein Parameter `teile` |
| `farm-fr-6` | `uebersetzer` 10,4 s, `raetsel` 6,1 s | Arbeit verteilt, Antwort richtig, wieder zwei Aufrufe |

**Was das heißt:** Das 4B-Modell ruft die Werkzeuge richtig auf und liefert richtige Antworten,
aber es baut die Teileliste nicht zuverlässig in einem Aufruf. Von sechs Läufen verteilten zwei
die Arbeit auf beide Arbeiter (Läufe 2 und 6), einer nur auf einen (Lauf 4), drei scheiterten an
Format oder Route und sind behoben. Die parallele Verteilung selbst ist gemessen (O38: 28,5 s
statt 42,7 s) — sie braucht einen Aufruf mit beiden Zeilen, und den liefert dieses Modell nicht
zuverlässig.

## 4.1 Zweiter Durchgang mit `glm-5.3-flash` (Ollama Cloud)

Auf Franks Anweisung lief derselbe Test mit `glm-5.3-flash` über `https://ollama.com/v1` als
Orchestrator; die Arbeiter blieben lokal.

| Lauf | `farm_dispatch` | Dauer | Teile | Antwort |
|---|---|---|---|---|
| `glm-fr-1` | **1×** | 24,0 s | uebersetzer ok 14,6 s, raetsel ok 24,0 s | richtig (36), vier Abschnitte |
| `glm-fr-2` | **1×** | 21,6 s | uebersetzer ok 10,3 s, raetsel ok 16,0 s | richtig (36), vier Abschnitte |
| `glm-fr-3` | 4× (3 Fehlversuche, dann 1×) | 16,0 s | uebersetzer ok 14,0 s, raetsel ok 21,6 s | richtig (36), Abschnitte als Fließtext |
| `glm-fr-4` | **1×** | 22,6 s | uebersetzer ok 15,9 s, raetsel ok 22,6 s | richtig (36), vier Abschnitte |

**Vier von vier Läufen** verteilten die Arbeit auf **beide** Arbeiter, dreimal sofort in einem
Aufruf, einmal nach drei Fehlversuchen mit anderem Trennzeichen. Kein Lauf wich auf `a2a_send`
aus, kein Lauf lief in `max_turns`. Dauer je Lauf 16–24 s bei 22–38 s Teilsumme: parallel.

Der Unterschied zum lokalen Modell ist damit gemessen und nicht behauptet:

| Modell | Läufe | beide Arbeiter | mehr als ein Teil je Aufruf | abgewiesene Aufrufe |
|---|---|---|---|---|
| Nemotron-3.5-Bolt-E4B (lokal) | 6 | 3 | **0** | **20** |
| glm-5.3-flash (Ollama Cloud) | 6 | **6** | **4** | 4 |

**Fairer Nachtest mit Nemotron (Lauf `farm-fr-7`, heutiger Code, `Output format` im Skill):**
2 `farm_dispatch`-Aufrufe, einer abgewiesen (Text ohne Trenner), dann **ein Aufruf mit beiden
Teilen** — `uebersetzer` ok 22,9 s, `raetsel` ok 6,9 s, parallel, Antwort richtig (36). Damit hat
auch Nemotron die Arbeit in **einem** Aufruf verteilt, was ihm vorher in sechs Läufen nie gelungen
war. Die vier Überschriften fehlten trotzdem — **weil Nemotron den Skill nie geladen hat**:
`skill_load` fehlt im Protokoll des Laufs, und die Formprüfung greift nur für geladene Skills
(`loop.py:157`, `geladen` wird aus `skill_load` gefüllt). Offen war damit nicht das Format, sondern der Weg dorthin: `--farm` lädt
seit E21 den Orchestrator-Skill **vorab** (`Agent(vorab=…)`): sein Kurztext steht im
Systemprompt, und die Formprüfung greift ohne `skill_load`.

Nachgezählt am 2026-12-11 aus `mem-orc/sessions/*.jsonl` (Aufruf und Ergebnis je `tool_call_id`
zugeordnet). Die frühere Zahl „9 Fehlversuche" war falsch geschätzt; richtig sind 20 abgewiesene
`farm_dispatch`-Aufrufe bei Nemotron und 4 bei glm-5.3-flash (Läufe 1–6).

Aus den Fehlversuchen von `glm-fr-3` folgte eine Verbesserung: `farm_dispatch` akzeptiert jetzt
auch `agent: Auftragstext` als Trenner, wenn der Name im Verzeichnis steht.

**Nachtrag zu den Abschnitten.** Die Grenze „nicht immer als Überschriften" war kein Modellfehler,
sondern ein fehlender Abschnitt `Output format` in `skills/farm-orchestrator/SKILL.md`. Der Prüfer
liest Pflichtabschnitte nur von dort (`format_check.py`, `skills.required_sections`, angewandt in
`loop.py:157` mit genau einer Nachforderung). Der Skill hatte stattdessen „## Antworten" mit
fetten Etiketten — die prüft niemand.

Nach dem Ergänzen des Abschnitts (Namen in Anführungszeichen, wie bei `zahlenraetsel-loesen`):

| Lauf | Abschnitte | `farm_dispatch` | Antwort |
|---|---|---|---|
| `glm-fr-5` | `## Auftrag`, `## Teile`, `## Ergebnis`, `## Lücken` | 2× (1 Fehlversuch, dann 24,6 s) | richtig (36) |
| `glm-fr-6` | `# Auftrag`, `# Teile`, `# Ergebnis`, `# Lücken` | **1×** (24,9 s) | richtig (36) |

`skills.required_sections("farm-orchestrator")` liefert jetzt `['Auftrag', 'Teile', 'Ergebnis',
'Lücken']`; ein Test hält das fest (`test_o19_output_format_wird_erkannt`).

## 5. Grenzen

- **Der Orchestrator ist der schwache Punkt, nicht die Farm.** Verteiler, Fristen, Ausfallregel,
  Ablage und Schnittstelle arbeiten; das 4B-Modell zerlegt unsicher. Abhilfe: ein größeres Modell
  (`--model`, gegen denselben Endpunkt gemessen), oder ein Schritt „Plan" vor dem Verteilen, in
  dem das Modell die Teile als Text schreibt und der Code sie zählt. Beides ist nicht gebaut.
- **Keine Abschnittsprüfung im Betrieb.** `farm.ablage`-Läufe zeigen `ohne_pruefung: true`, weil
  der Orchestrator den Skill des Arbeiters nicht im eigenen Korpus hat (Grenze aus OST2 §5.2).
- **`teile` im Rumpf ist eine Krücke für die Messung.** O38 verlangt den Weg über den
  Orchestrator; gemessen wurde die Schnittstelle mit ausdrücklich genannten Teilen. Der Weg
  „Modell entscheidet, Schnittstelle führt aus" ist mit den Gesprächsläufen belegt, aber nicht in
  einem Lauf vereint.
- **Nur ein Modell.** Alle Läufe mit `Nemotron-3.5-Bolt-E4B` auf llama-swap; ein Vergleich mit
  einem größeren Modell fehlt.
- **`O37` (Bindung nur an 127.0.0.1)** ist eingehalten: `farm serve` bindet fest an `127.0.0.1`,
  `ss -ltn` zeigt das im Betrieb; kein `--erlaube-fernzugriff` vorhanden, weil nicht verlangt.

## 6. Dateien

- `skills/farm-orchestrator/SKILL.md` — Zeilenformat, Vollständigkeitsregel, ein Parameter
- `src/skillagent/farm.py` — `farm_dispatch` mit Zeilenformat und Ablage
- `src/skillagent/farm_api.py` — `teile` im Rumpf, Teiltexte im Abschnitt „Ergebnis", Ablage im Lauf
- `src/skillagent/cli.py` — `--farm` registriert `farm_agents`/`farm_dispatch` **statt** `a2a_send`
- `scripts/farm_echtlauf.py` — Messwerkzeug für die drei Läufe
- `tests/test_farm_api.py` — 18 Tests (neu: `teile` im Rumpf)
- Ablage: `~/.hermes/cache/scratch/farm-frage/state/` — je Lauf ein Ordner


## 7. Nachtrag E21: vorgeladener Skill, zwei Modelle, je ein Lauf

`--farm` setzt jetzt `vorab=("farm-orchestrator",)`: der Kurztext (645 Zeichen, Abschnitt
`Output format`) steht im Systemprompt, und der Skill zählt als geladen — die Formprüfung greift
ohne `skill_load`.

| Modell | Abschnitte | `farm_dispatch` | Teile in der Ablage | Antwort |
|---|---|---|---|---|
| Nemotron-3.5-Bolt-E4B (`nem-fr-8`) | **vier**, ohne `#` | 2× je 1 Teil, 14,1 s + 14,6 s | nur `uebersetzer` (14,6 s) | **teils erfunden**: „raetsel: ok" behauptet, aber `raetsel` lief nie |
| glm-5.3-flash (`glm-fr-7`) | vier mit `##` | 3× (2 abgewiesen, dann 1×) 15,1 s | `uebersetzer` 14,5 s **und** `raetsel` 15,1 s | richtig (36), Ablage vollständig |

Damit sind zwei Dinge getrennt:

1. **Die Form ist gelöst.** Beide Modelle halten die vier Abschnitte, sobald der Skill vorgeladen
   ist. Vorher: Nemotron ohne `skill_load` → keine Prüfung, Fließtext.
2. **Die Wahrheit ist es nicht.** Nemotron schreibt „raetsel: ok" in den Abschnitt „Teile",
   obwohl der zweite Aufruf nur den Übersetzer betraf. Ein Modell, das den Abschnitt „Ergebnis"
   selbst schreibt, kann einen Teil erfinden — und niemand prüft es.

Das ist das stärkste Argument für den Code-Aufbau aus O19: „Auftrag", „Teile" und „Lücken" gehören
aus `teile.jsonl` erzeugt, nicht aus dem Modell. Offener Punkt, nicht gebaut.


## 8. Nachtrag E22: Form und Wahrheit kommen aus der Ablage

`--farm` setzt jetzt außerdem eine Nachbereitung: das Modell liefert nur den Abschnitt „Ergebnis";
„Auftrag" (die Frage im Wortlaut), „Teile" und „Lücken" baut der Code aus `teile.jsonl`. Behauptet
das Modell einen Arbeiter, der nicht lief, oder meldet „ok" für einen ausgefallenen, erscheint das
unter „Lücken" — nicht als Erfolg.

| Lauf | Modell | Abschnitte | Teile (aus der Ablage) | Erfindung |
|---|---|---|---|---|
| `nem-fr-9` | Nemotron | vier, vom Code | nur `uebersetzer` ok (20,2 s) | **erkannt**: „raetsel: vom Modell behauptet, aber nicht gelaufen" |
| `glm-fr-8` | glm-5.3-flash | vier, vom Code | `uebersetzer` 13,8 s + `raetsel` 19,4 s | keine |
| `glm-fr-9` | glm-5.3-flash | vier, vom Code | `raetsel` 23,5 s + `uebersetzer` 27,6 s | keine |

Der Nemotron-Lauf ist der Beweis: derselbe Fehlgriff wie in `nem-fr-8` (nur ein Teil verteilt,
den zweiten behauptet) steht jetzt als Lücke da, statt als „raetsel: ok". Die Antwort ist damit
unangenehmer und richtig.

Grenze: Die Prüfung liest nur Zeilen der Form `name: …` im Abschnitt „Teile". Ein Modell, das
seine Erfindung im Abschnitt „Ergebnis" versteckt, wird nicht erfasst — „Ergebnis" ist und bleibt
Modelltext.
