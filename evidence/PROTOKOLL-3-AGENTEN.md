# Protokoll: drei Agenten auf einem Rätsel

Datum: 2026-12-12 · SPEC Revision 32 · Modell für alle drei: `deepseek-v4.1-flash:1017` (Profil
`cloud`) · Sandbox-Image: `localhost/skillagent-sandbox:1` · Ausführung: `skillagent` dieser
Baum, jeweils ein Lauf über `--once` (kein Chat, kein Server).

## Aufgabe

```
Énigme :
Je suis un nombre à deux chiffres.
Mon chiffre des dizaines est 3.
Mon chiffre des unités est le double de celui des dizaines.
Qui suis-je ?
```

Ergebnis in Deutsch: Lösung, Rechenweg, Beleg.

## Ablauf

| Schritt | Agent | Eingabe | Ausgabe |
|---|---|---|---|
| 1 | Übersetzer | französischer Rätseltext | deutscher Wortlaut, ungelöst |
| 2 | Mathematiker | deutscher Wortlaut | `36` mit Bedingungen und Probe |
| 2b | Mathematiker | Zahl `36` | Probe im Container, `probe.txt` übernommen |
| 3 | Researcher | Frage nach Beleg für `36` | Fundstelle `raetsel-sammlung.txt`, Zeile 5–6 |

Die Kette ist bewusst arbeitsteilig: Agent 1 löst nicht, Agent 2 rechnet nicht gegen Quellen,
Agent 3 rechnet nicht selbst. Jeder kann nur seinen Teil.

---

## Agent 1 — Übersetzer

| | |
|---|---|
| Konfiguration | `examples/configs/agent-uebersetzer.toml` |
| Skill | `uebersetzen-franzoesisch` (13 Abschnitte, **keine** `scripts/`) |
| Werkzeuge | Notizen und Wiki verfügbar; gebraucht wurde nur `skill_load` |
| Sitzung | `uebersetzer-1` |
| Dauer | unter 5 s |

**Prompt, wörtlich:**

```
Übersetze den folgenden französischen Rätseltext ins Deutsche. Gib nur die Übersetzung und den
Wortlaut wieder, löse das Rätsel nicht.

Je suis un nombre à deux chiffres.
Mon chiffre des dizaines est 3.
Mon chiffre des unités est le double de celui des dizaines.
Qui suis-je ?
```

**Werkzeugaufrufe (aus `~/.local/share/skillagent-uebersetzer/tools.log`):**

```
{"tool": "skill_load", "ok": true, "ms": 0}
```

**Antwort, wörtlich:**

```
## Übersetzung

Ich bin eine zweistellige Zahl.
Meine Zehnerstelle ist 3.
Meine Einerstelle ist das Doppelte der Zehnerstelle.
Wer bin ich?

## Wortlaut

Je suis un nombre à deux chiffres.
Mon chiffre des dizaines est 3.
Mon chiffre des unités est le double de celui des dizaines.
Qui suis-je ?
```

**Prüfung:** vier Sätze, vier Sätze. Alle Zahlen (`deux`, `3`) richtig übertragen. `le double de
celui des dizaines` ist als „das Doppelte der Zehnerstelle" wiedergegeben, nicht als „doppelt so
groß" — genau die Stelle, an der eine Übersetzung das Rätsel zerstören könnte. Keine Lösung
enthalten. **Bestanden.**

---

## Agent 2 — Mathematiker

| | |
|---|---|
| Konfiguration | `examples/configs/agent-mathematiker.toml` |
| Skill | `zahlenraetsel-loesen` (13 Abschnitte, **mit** `scripts/probe.py`) |
| Werkzeuge | `run_skill_script` (Sandbox), Freigabe je Aufruf |
| Sitzung | `mathematiker-1` (Kopfrechnen), `mathematiker-2` (Containerprobe) |
| Besonderheit | Sandbox an, Netz aus, Programm nur `python3` |

### Lauf 2a — Lösung mit Probe im Text (`mathematiker-1`)

**Prompt, wörtlich:**

```
Löse das folgende Rätsel und prüfe jede Bedingung einzeln.

Ich bin eine zweistellige Zahl.
Meine Zehnerstelle ist 3.
Meine Einerstelle ist das Doppelte der Zehnerstelle.
Wer bin ich?
```

**Antwort, wörtlich (gekürzt um die Wiederholung des Textes):**

```
**Bedingungen**

1. Zweistellige Zahl → Zehnerstelle Z und Einerstelle E, die Ziffernfolge ist ZE.
2. Zehnerstelle ist 3 → Z = 3.
3. Einerstelle ist das Doppelte der Zehnerstelle → E = 2 × Z = 2 × 3 = 6.

Daraus wird die Ziffernfolge ZE gebildet: Z = 3, E = 6 → **36**.

**Probe**

- ✓ Zweistellig: 36 hat genau zwei Stellen.
- ✓ Zehnerstelle: 3 (die Ziffer an der Zehnerstelle von 36 ist 3).
- ✓ Einerstelle: 6, und 2 × 3 = 6 — also genau das Doppelte der Zehnerstelle.

**Lösung**

**36**

Begründung: Die Zehnerstelle ist mit 3 fest vorgegeben, und die Einerstelle ist dadurch eindeutig
als 2 × 3 = 6 bestimmt. Da 6 eine gültige Ziffer ist, gibt es keine Ausweichlösung — die Zahl ist 36.
```

**Prüfung:** jede Bedingung als eigene Zeile, jede Probe mit Rechnung, Lösung **36**. Kein
Containerlauf in diesem Lauf — der Skill erlaubt Kopfrechnen. **Bestanden.**

### Lauf 2b — Probe im Container (`mathematiker-2`)

**Prompt, wörtlich:**

```
Prüfe die Zahl 36 mit dem Skript probe.py im Container: starte es über run_skill_script und nenne
das Ergebnis der beiden Bedingungen.
```

**Werkzeugaufrufe, wörtlich (drei Versuche, die ersten zwei abgelehnt):**

```
Werkzeug run_skill_script schreibt (skill='zahlenraetsel-loesen', programm='scripts/probe.py', argumente=['36']). Ausführen? [j/N]
Werkzeug run_skill_script schreibt (argumente=['36'], programm='probe.py', skill='zahlenraetsel-loesen'). Ausführen? [j/N]
Werkzeug run_skill_script schreibt (argumente=['scripts/probe.py', '36'], programm='python3', skill='zahlenraetsel-loesen'). Ausführen? [j/N]
```

Die ersten zwei Formen sind falsch: `scripts/probe.py` ist ein Pfad, kein Programm; `probe.py`
steht nicht in der Erlaubnisliste. Beide wurden abgelehnt, der Grund stand in der Antwort, das
Modell korrigierte sich. Der dritte Aufruf lief: Exitcode 0 in rund 250 ms, `tools.log` →
`{"tool": "run_skill_script", "ok": true, "ms": 252}`.

**Antwort, wörtlich:**

```
**Ergebnis für die Zahl 36** (Skript `probe.py`, gestartet im Container über `python3`, Exitcode 0):

| Prüfung | Rechnung | Ergebnis |
|---|---|---|
| Bedingung 1: Zehnerstelle = 3 | Zehnerstelle von 36 = 3 | erfüllt ✓ |
| Bedingung 2: Einerstelle = 2 × Zehnerstelle | 2 × 3 = 6, Einerstelle von 36 = 6 | erfüllt ✓ |

Beide Bedingungen sind erfüllt. Das Skript hat zusätzlich die Datei `probe.txt` (140 Bytes) in den
Ausgabeordner geschrieben.

Hinweis zum Aufruf: `scripts/probe.py` durfte nicht direkt angegeben werden — der Sandbox erlaubt
nur `python3`, das Skript selbst muss als erstes Argument übergeben werden.
```

**Übernommene Datei** `examples/agents/mathematiker/out/cli/19075-e979e3/probe.txt`, Inhalt
wörtlich:

```
Zahl: 36
Zehnerstelle: 3
Einerstelle: 6
Doppeltes der Zehnerstelle: 6
Bedingung Zehner = 3: erfuellt
Bedingung Einer = 2 x Zehner: erfuellt
```

**Prüfung:** Container gestartet, kein Netz, Ergebnisdatei entnommen, Inhalt stimmt mit der
Antwort überein. Der Agent nennt die Aufrufregel sogar selbst. **Bestanden.**

---

## Agent 3 — Researcher

| | |
|---|---|
| Konfiguration | `examples/configs/agent-researcher.toml` |
| Skill | `quellen-pruefen` (13 Abschnitte, keine `scripts/`) |
| Werkzeuge | `list_notes`, `search_notes`, `read_note` — **nur lesend** |
| Sitzung | `researcher-1` |
| Notizen | `examples/agents/researcher/notes/raetsel-sammlung.txt` |

**Prompt, wörtlich:**

```
Prüfe, ob die Lösung 36 für das Rätsel mit Zehnerstelle 3 und Einerstelle als Doppeltes der
Zehnerstelle in den Notizen belegt ist. Nenne Fundstelle mit Datei und Zeile.
```

**Werkzeugaufrufe, wörtlich (`~/.local/share/skillagent-researcher/tools.log`):**

```
{"tool": "list_notes", "ok": true, "ms": 0}
{"tool": "search_notes", "ok": true, "ms": 0}
{"tool": "skill_load", "ok": true, "ms": 0}
{"tool": "read_note", "ok": true, "ms": 0}
```

**Antwort, wörtlich:**

```
## Fundstellen

**`raetsel-sammlung.txt`, Zeile 5:**
> Lösung: 36

**`raetsel-sammlung.txt`, Zeile 6:**
> Begründung: Zehnerstelle 3, Einerstelle 6 (= 2 × 3), also 36.

Ergänzend die Bedingung selbst in derselben Datei, Zeile 3–4:
> "Je suis un nombre à deux chiffres. Mon chiffre des dizaines est 3. / Mon chiffre des unités est
> le double de celui des dizaines."

## Urteil

Belegt – die Lösung 36 für das Rätsel mit Zehnerstelle 3 und Einerstelle als Doppeltem der
Zehnerstelle steht wörtlich in `raetsel-sammlung.txt`, Zeilen 5 und 6.
```

**Prüfung:** die Zeilenangaben stimmen mit der Datei überein (Zeile 5 `Lösung: 36`, Zeile 6 die
Begründung). Zitat wörtlich, Urteil nennt die Fundstelle. Kein Schreibvorgang im Protokoll.
**Bestanden.**

---

## Gesamtergebnis

| Frage | Antwort | Beleg |
|---|---|---|
| Wer bin ich? | **36** | Bedingung 1: Zehnerstelle 3; Bedingung 2: Einerstelle 6 = 2 × 3 |
| Übersetzung | „Ich bin eine zweistellige Zahl. Meine Zehnerstelle ist 3. Meine Einerstelle ist das Doppelte der Zehnerstelle. Wer bin ich?" | Agent 1, Wortlaut gegenübergestellt |
| Rechnerische Probe | beide Bedingungen erfüllt | `probe.txt` aus dem Container |
| Quellenlage | belegt in `raetsel-sammlung.txt`, Zeile 5–6 | Agent 3 mit Fundstelle |

## Was dieses Protokoll belegt

- Drei Agenten mit **verschiedenen Skills** (Übersetzen ohne Programme, Rechnen mit Programm im
  Container, Prüfen rein lesend) auf **einer** Aufgabe, jeder mit eigenem Konfigurationsfile und
  eigener Ablage.
- Der Containerweg läuft Ende zu Ende: Freigabe, Start ohne Netz, Ergebnisdatei entnommen, Größe
  140 Bytes, Inhalt wörtlich im Protokoll.
- Die Werkzeugprotokolle stammen aus `tools.log` jeder Ablage, nicht aus der Erinnerung des
  Modells.

## Was dieses Protokoll nicht belegt

- **Kein A2A, kein MCP, kein Strom** war Teil dieser Kette; die drei Agenten wurden nacheinander
  von Hand gestartet. Ein Verbund, in dem Agent 1 an Agent 2 übergibt, ist gebaut (R66), aber hier
  nicht gelaufen.
- **Die Freigabe kam von der Tastatur** (`j` je Aufruf). Ohne Freigabe hätte der Containerlauf bei
  `wartet_freigabe` geendet.
- **Agent 2a rechnete im Text**, nicht im Container. Erst der ausdrückliche Auftrag in 2b hat den
  Sandboxweg erzwungen — der Skill lässt beides zu.
- **Zwei Fehlversuche** beim Werkzeugaufruf sind Teil des Protokolls, nicht weggelassen: das
  Modell brauchte drei Anläufe für die richtige Argumentform.
