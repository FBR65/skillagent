# SPEC — skillfarm (Orchestratorsystem auf skillagent)

Status: Revision 20 — freigegeben (E9). Einstiegspunkt `skillagent farm …` (E10). OST1 ist gebaut und belegt
(`evidence/OST1.md`); OST2 ist gebaut und verdrahtet (`evidence/OST2.md`); OST3 ist gebaut und belegt
(`evidence/OST3.md`); die Wiederholungssperre ist nachgezogen (E14); OST4 ist gebaut und belegt
(`evidence/OST4.md`); OST5 ist gebaut und belegt (`evidence/OST5.md`); OST6 ist gelaufen (`evidence/OST6.md`), die Grenze des Modells ist benannt.
Datum: 2026-12-11
Grundlage: `SPEC.md` (skillagent, Revision 39). Dieses Dokument ergänzt es, es ersetzt nichts.

## 0. In einfacher Sprache: was hier entsteht

Ein Verbund aus mehreren kleinen Agenten. Jeder Arbeiter kann genau eine Sache, weil er genau
einen Skill hat: einer übersetzt, einer rechnet, einer prüft Quellen. Ein Orchestrator nimmt den
Auftrag eines Menschen an, zerlegt ihn, verteilt die Teile an die Arbeiter, sammelt die
Ergebnisse und setzt sie zusammen. Nach außen gibt es **einen** Eingang: eine HTTP-Schnittstelle
(FastAPI), die ausschließlich mit dem Orchestrator spricht. Kein Aufrufer erreicht einen
Arbeiter direkt.

**Wie ein Auftrag läuft.**

1. Ein Programm sendet `POST /auftrag` an die Schnittstelle.
2. Die Schnittstelle prüft Token und Rumpf und gibt den Auftrag an den Orchestrator. Sie hat
   keinen anderen Weg.
3. Der Orchestrator liest das Verzeichnis der Arbeiter: wer kann was, unter welcher Adresse.
4. Er zerlegt den Auftrag und schickt jeden Teil über A2A an den passenden Arbeiter.
5. Jeder Arbeiter läuft wie heute: Modell, Werkzeuge, Skill, Schleife.
6. Der Orchestrator sammelt die Antworten, prüft je Antwort das Ausgabeformat des Skills und
   fügt zusammen. Fehlt ein Teil, steht das im Ergebnis.
7. Die Schnittstelle liefert das zusammengefügte Ergebnis.

**Was heute schon da ist.** A2A-Server und -Client, Aufgaben mit Endzustand, Skills als Ordner,
Sandbox für Programme, Sperre je Agent, HTTP-API je Agent (`SPEC.md` R45–R54, R77–R94, R118–R146).

**Was fehlt.** Verzeichnis, Fächerung mit Budget, Ausfallregel, Rekursionsschutz, Aufsicht,
Lauf-Kennung über Agentengrenzen, Ergebnisprüfung zwischen Agenten, ein Orchestrator-Skill.

## 1. Problem, Nutzen und Ziele

### 1.1 Problem

Ein einzelner skillagent kann eine Aufgabe lösen, für die ein Skill und ein Modell reichen. Bei
breiteren Aufgaben wird der Skill zum Roman und das Modell überfordert: In Stufe 11 des
Basissystems hielt dasselbe Modell nicht einmal zwei Ausgabeabschnitte ein, bis ein Prüfschritt
nachhalf. Mehrere kleine Agenten mit je einem engen Skill sind leichter zu prüfen als ein großer
mit einem Sammelskill.

### 1.2 Ziele

1. Ein Auftrag, viele Arbeiter: der Mensch spricht mit einem Eingang, nicht mit fünf Diensten.
2. Jeder Arbeiter bleibt ein Ordner mit einer SKILL.md. Ein neuer Arbeiter ist Konfiguration.
3. Ausfälle sind sichtbar: ein fehlender Teil steht im Ergebnis, er verschwindet nicht.
4. Die Schnittstelle ist der einzige Weg hinein und endet am Orchestrator.
5. Grenzen sind hart: Tiefe, Zeit, Zahl der Arbeiter, Zahl der Teile.

## 2. Nicht-Ziele

| ID | Nicht-Ziel | Grund |
|---|---|---|
| ON1 | Automatische Skalierung nach Last | Verlangt eine Plattform (Scheduler, Metriken, Health-Checks); der Nutzen für einen Rechner mit acht Arbeitern ist gering |
| ON2 | Lastverteilung über mehrere Rechner | Erlaubt ist nur, einzelne Arbeiter auf einem zweiten Rechner zu betreiben (E7). Eine Verteilung nach Last, Umschalten bei Ausfall oder mehrere Instanzen desselben Skills bleibt außen vor |
| ON3 | Arbeiter ohne Orchestrator ansprechen | Ausdrücklich ausgeschlossen (§7, OI3); jeder zweite Weg vervielfacht die Freigabepfade |
| ON4 | Ein freies Graph-Werkzeug für beliebige Abläufe | Ein Modell, das einen Graphen baut, ist schwer prüfbar; die Zerlegung steht im Orchestrator-Skill |
| ON5 | Chat-Oberfläche im Browser | Die Schnittstelle ist für Programme; eine Oberfläche wäre eine zweite Anwendung |
| ON6 | Auslieferung als Kubernetes-Betrieb | Kein Bedarf genannt; der Betrieb ist systemd auf einem Rechner |

## 3. Quellen

| ID | Quelle | Wofür |
|---|---|---|
| Q1 | `SPEC.md` dieses Repos, Revision 39 | Laufzeit, Werkzeuge, A2A, Sandbox, Freigabepfad, GAUNTLET |
| Q2 | A2A 1.0 (`/.well-known/agent-card.json`, `SendMessage`, `GetTask`, `SendStreamingMessage`) | Aufgabe, Zustand, Artefakt, Strom |
| Q3 | Agent Skills (SKILL.md mit Rumpf) | Form der Arbeiter-Skills, toleranter Leser im Basissystem (R112–R117) |
| Q4 | Franks Auftrag vom 2026-12-11 (Ort: dieses Repo, E3), wörtlich: „Wenn ich mehrere Agenten mit jeweils einem Skill betreibe, könnte ich dann eine Agentenfarm eröffnen mit einem Agenten als Orchestrator (mit Orchestrator Skill)" und „Erstelle die SPEC für das System. Sehe auch eine FastAPI dafür vor. Diese soll aber nur mit dem Orchestrator kommunizieren." | Umfang dieses Dokuments |

## 4. Architektur

```
Aufrufer (Programm)
      │  HTTPS/HTTP + JWT
      ▼
┌───────────────────────────┐
│ FastAPI (ein Port)        │   nur Orchestrator, keine Arbeiter-Routen
│  /auftrag /auftrag/{id}   │
└─────────────┬─────────────┘
              │ in-process
              ▼
┌───────────────────────────┐        registry (farm.toml)
│ Orchestrator (skillagent) │◄──────  wer kann was, welche URL, welcher Token
│  Skill: auftrag-verteilen │
│  Werkzeuge: farm_agents,  │
│  farm_dispatch            │
└──────┬─────────┬──────────┘
       │ A2A     │ A2A
       ▼         ▼
  ┌────────┐ ┌────────┐        je Arbeiter: eigener Prozess, eigenes Gedächtnis,
  │Arbeiter│ │Arbeiter│        eigener Port, ein Skill, Bindung an 127.0.0.1
  │ 1 Skill│ │ 1 Skill│
  └────────┘ └────────┘
```

**Vier Bausteine.**

| Baustein | Aufgabe | Neu? |
|---|---|---|
| Schnittstelle (FastAPI) | Auftrag annehmen, Zustand liefern, Ergebnis ausliefern; **kein** Zugriff auf Arbeiter | teilweise (je Agent gibt es sie schon, hier nur für den Orchestrator) |
| Orchestrator | zerlegen, verteilen, einsammeln, prüfen, zusammenfügen | ja, als Skill plus zwei Werkzeuge |
| Verzeichnis | Arbeiter mit Name, URL, Token, Fähigkeiten | ja |
| Aufsicht | Prozesse starten, prüfen, beenden, Logs trennen | ja, als Unterbefehl |

## 5. Konfiguration

Eine Datei `farm.toml` beschreibt den Verbund. Sie ist die einzige Stelle, an der Arbeiter
vorkommen. Gelesen wird sie von Orchestrator und Aufsicht vollständig; ein Arbeiter liest nur
`farm.max_depth` und die Grenze aus `farm.keep_runs` — mehr braucht er nicht.

| Schlüssel | Vorgabe | Bedeutung |
|---|---|---|
| `farm.registry` | `farm.toml` | Pfad des Verzeichnisses, das Orchestrator und Aufsicht lesen |
| `farm.max_depth` | `3` | Höchste Tiefe einer Aufgabenkette (O14); durch E8 festgelegt |
| `farm.max_parts` | `8` | Höchste Zahl der Teile je Auftrag (O09) |
| `farm.part_timeout_s` | `120` | Zeit für einen Teil (O09) |
| `farm.total_budget_s` | `240` | Gesamtzeit je Auftrag; darunter bleibt `api.run_deadline_s` (O10) |
| `farm.max_workers` | `8` | Höchste Zahl der Arbeiter im Verzeichnis (O05) |
| `farm.still_seit_s` | `300` | Stille in Sekunden, ab der ein Lauf ohne Ergebnis als hängend gilt (O48) |
| `farm.run_keep_s` | `604800` | Haltbarkeit der Wiederholungssperre je Arbeiter in Sekunden (O15); ältere Einträge fallen beim Start weg |
| `farm.state_dir` | `./farm-state` | Ablage für Aufträge, Lauf-Kennungen, Protokolle (O20). Der Start gibt den aufgelösten absoluten Pfad aus (wie `SPEC.md` R136) |
| `api.jwt_secret` | — | wie im Basissystem (R81); leer und `--http` → Fehler |
| `api.allowed_hosts` | Bindepaar | `Host`-Prüfung wie im Basissystem (R88) |

Die Datei enthält Tokens im Klartext; sie bekommt die Rechte `0600` (ORIS5). Ein Eintrag je Arbeiter:

```toml
[[agent]]
name = "uebersetzer"
url = "http://127.0.0.1:8801"
token = "…"              # A2A-Token des Arbeiters
skills = ["uebersetzen-franzoesisch"]
description = "Übersetzt französische Texte ins Deutsche"
```

## 6. Anforderungen und Abnahmekriterien

Jede Zeile ist ein Test. „Stufe" verweist auf §11.

### 6.1 Verzeichnis

| ID | Prüfung | Stufe |
|---|---|---|
| O01 | `farm.registry` wird beim Start gelesen; je Eintrag sind `name`, `url`, `token`, `skills` Pflicht. Ein fehlender Schlüssel → Startfehler mit Datei, Zeile und Feldnamen, kein Betrieb | OST1 |
| O02 | Doppelte `name` oder doppelte `url` → Startfehler mit beiden Zeilen; der Betrieb beginnt nicht | OST1 |
| O03 | `http` und `https` sind erlaubt, jedes andere Schema → Startfehler. Umleitungen werden nicht verfolgt | OST1 |
| O04 | Ein Arbeiter außerhalb von `127.0.0.1`/`localhost` braucht in `farm.registry` das Feld `allow_remote = true` **und** eine `https`-URL; `allow_remote` mit `http` → Startfehler mit Grund (der A2A-Token läge im Klartext im Netz). **TLS beendet ein Rückspiegel vor dem Arbeiter** — der Prozess selbst spricht kein TLS (Basissystem NZ6); der Betreiber richtet ihn ein, ein Test prüft nur, dass die URL `https` ist. Ohne `allow_remote` → Startfehler. Der Grund steht im Fehlertext | OST1 |
| O05 | Mehr Einträge als `farm.max_workers` → Startfehler mit der Zahl | OST1 |
| O06 | `farm_agents()` liefert je Arbeiter genau die Felder `name`, `url`, `skills`, `erreichbar` (`ja`/`nein`), ohne `token` und ohne `description`. Ein Test prüft die Feldliste, nicht die Länge; `description` steht nur im Verzeichnis | OST1 |
| O07 | Die Erreichbarkeitsprüfung fragt `/.well-known/agent-card.json` **parallel** an (ein Faden je Arbeiter) mit höchstens 2 s Frist je Arbeiter. Der Start wartet darauf und ist danach höchstens 2 s später fertig, unabhängig von der Zahl der Arbeiter; `farm_agents()` (O06) misst frisch, aber höchstens einmal je 60 s; ein innerhalb von 60 s erneut gefragter Arbeiter liefert das zwischengespeicherte Ergebnis. Ein ausgefallener Arbeiter kostet damit je Auftrag höchstens einmal 2 s | OST1 |

### 6.2 Verteilung

| ID | Prüfung | Stufe |
|---|---|---|
| O08 | `farm_dispatch(teile)` nimmt höchstens `farm.max_parts` Teile; jedes Teil nennt `agent` (Name aus dem Verzeichnis) und `auftrag` (Text). Mehr Teile oder ein unbekannter Name → `is_error=True` mit Liste der bekannten Namen, kein Aufruf. Die Zulassung bestimmt allein das Verzeichnis (OI2) | OST2 |
| O09 | Je Teil gilt `farm.part_timeout_s`; läuft die Frist ab, steht das Teil als `zeitueberschreitung` im Ergebnis, die übrigen laufen weiter. Erreicht der Auftrag `farm.total_budget_s`, wartet der Orchestrator nicht weiter: jedes noch laufende Teil bekommt den Status `zeitueberschreitung` und den Vermerk `budget`, das Ergebnis wird trotzdem zusammengesetzt und ausgeliefert. Die Fäden der Teile werden **nicht** abgebrochen (in Python nicht möglich); jeder Teil endet an seiner eigenen Frist `farm.part_timeout_s` und schreibt sein Ergebnis in `teile.jsonl`, ohne den Auftrag zu ändern | OST2 |
| O10 | `farm.total_budget_s` ist kleiner als `api.run_deadline_s` des Orchestrators; ist es größer, korrigiert der Start den Wert auf die Hälfte und schreibt eine Warnzeile | OST2 |
| O11 | Die Teile laufen **parallel** (ein Faden je Teil, höchstens `farm.max_parts`). Gemessen wird die Gesamtzeit von acht Teilen à 2 s gegen einen Prüf-Arbeiter: unter 6 s. Obergrenze 16 s nur als Notbremse gedacht: sie fängt einen Prüfstand ab, in dem die Teile unbemerkt nacheinander laufen (8 × 2 s) | OST2 |
| O12 | Ein Teil, dessen Arbeiter nicht erreichbar ist, wird mit `nicht erreichbar` und URL im Ergebnis geführt; der Auftrag endet dadurch nicht | OST2 |
| O13 | Jedes Ergebnis je Teil enthält `agent`, `status` (`ok`, `format_fehlt`, `nicht erreichbar`, `zeitueberschreitung`, `fehler`; genau einer davon), `text`, `ms` und die Zahl der Nachforderungen | OST2 |

### 6.3 Rekursionsschutz und Kennung

| ID | Prüfung | Stufe |
|---|---|---|
| O14 | Jeder Auftrag trägt `run_id` (Zufallswert, 12 Hex) und `depth` (Start 0). `farm_dispatch` erhöht die Tiefe um eins und reicht `run_id` mit. Ein Aufruf mit `depth ≥ farm.max_depth` → `is_error=True` mit Grund, kein Aufruf | OST2 |
| O15 | Empfängt ein Arbeiter eine Aufgabe mit einem Paar aus `run_id` und `seq`, das er schon bearbeitet hat, antwortet er **mit dem gespeicherten Ergebnis** statt neu zu rechnen; ein zweiter Modellaufruf findet nicht statt. Das Paar wird **beim Empfang** mit Zeitpunkt eingetragen, das Ergebnis nach dem Lauf ergänzt. Einträge, die älter sind als `farm.run_keep_s` (Vorgabe 604800 s = 7 Tage), entfernt der Arbeiter beim Start — danach gilt ein wiederholter Aufruf wieder als neu. Zwei Teile desselben Auftrags an denselben Arbeiter haben verschiedene `seq` und laufen beide. Eine Nachforderung (O17) trägt dieselbe `seq` **und** `nf=1`, gilt nie als Wiederholung und wird nicht eingetragen. Die Ablage ist `<memory_dir>/farm-runs.jsonl`, eine Zeile je Paar mit `paar`, `zeit`, `ergebnis` | OST2 |
| O16 | Kennung, Tiefe und Teilnummer reisen **im Auftragstext**, nicht in eigenen Kopfzeilen: die erste Zeile lautet `[farm:run=<12 hex>;depth=<n>;seq=<k>]`. **Diese Zeile schreibt `farm_dispatch` als Code**, nie das Modell (O08); ein Modelltext, der eine solche Zeile enthält, ist ein Fehler (`is_error=True`). Der empfangende Arbeiter entfernt die Zeile vor dem Modellaufruf. Fehlt sie, gilt die Aufgabe als von außen gestartet (neue Kennung, Tiefe 0, Teilnummer 0). Ist sie vorhanden, aber fehlerhaft (kein 12-Hex-Wert, `depth` oder `seq` keine Zahl, `depth` ≥ `farm.max_depth`), antwortet er mit `is_error=True` und Grund, ohne Ausführung. Test: vier Fälle — ohne Marker, gültig, kaputt, Modelltext mit Marker | OST2 |

### 6.4 Ergebnisvertrag zwischen den Agenten

| ID | Prüfung | Stufe |
|---|---|---|
| O17 | Der Orchestrator prüft die Antwort jedes Teils gegen die Pflichtabschnitte des Arbeiter-Skills (Mechanik aus `SPEC.md` R153). Fehlt ein Abschnitt, fordert er beim selben Arbeiter **einmal** nach | OST2 |
| O18 | Bleibt der Abschnitt danach weg, trägt das Teil den Status `format_fehlt` (O13) und führt die fehlenden Namen; der Auftrag läuft weiter | OST2 |
| O19 | Das Gesamtergebnis setzt **Code** zusammen, nicht das Modell: Abschnitt „Auftrag" (der Wortlaut), Abschnitt „Teile" (je Teil Arbeiter, Status, Ergebnis, Dauer), Abschnitt „Ergebnis" (der Text des Orchestrator-Modells), Abschnitt „Lücken" (jeder Teil ohne `ok`, oder „keine"). Fehlt der Abschnitt „Ergebnis" oder ist er leer, schreibt der Code „keine Zusammenfassung"; die drei anderen Abschnitte entstehen immer aus `teile.jsonl`. Test: Auftrag mit einem ausgefallenen Teil, Modellantwort ohne Zusammenfassung — alle vier Überschriften sind vorhanden, „Lücken" nennt den Ausfall | OST2 |

### 6.5 Kennung, Protokoll und Ablage

| ID | Prüfung | Stufe |
|---|---|---|
| O20 | Je Auftrag entsteht `<farm.state_dir>/<run_id>/` mit `auftrag.json` (Wortlaut, Zeitpunkt, Tiefe), `teile.jsonl` (eine Zeile je Teil, geschrieben beim Abschluss) und `ergebnis.md`. Ein abgebrochener Auftrag hinterlässt die ersten beiden Dateien | OST3 |
| O21 | Jeder Teilvorgang steht zusätzlich im `tools.log` des jeweiligen Agenten mit `run_id`; ein Auftrag ist damit über alle Agenten auswertbar | OST3 |
| O22 | `farm.state_dir` wächst mit jedem Auftrag; `farm.keep_runs` (Vorgabe 50) hält die letzten Läufe. Aufgeräumt wird **nach jedem abgeschlossenen Auftrag**, nicht nur beim Start: der älteste Lauf fällt weg, sobald die Zahl überschritten ist. `farm-runs.jsonl` der Arbeiter ist ausgenommen (O15). Grenze in der README | OST3 |

### 6.6 Schnittstelle (FastAPI), nur Orchestrator

Die Kennungen O41–O45 kamen in Revision 2 hinzu (E5) und stehen deshalb hinter O31.

| ID | Prüfung | Stufe |
|---|---|---|
| O23 | `skillagent farm serve --http` startet FastAPI auf einem Port. Pfade: `POST /auftrag`, `GET /auftrag/{run_id}`, `GET /health`, `GET /farm/agenten`. **Keine** Route führt zu einem Arbeiter; `GET /farm/agenten` liest nur das Verzeichnis und ruft keinen Arbeiter auf | OST4 |
| O24 | Jede Anfrage außer `GET /health` verlangt einen gültigen `Bearer`-Token (HS256, `sub`, `exp`), sonst 401 ohne Angabe des Grundes. `alg: none` und fremde Verfahren werden abgelehnt. `api.jwt_subjects` ist optional: leer erlaubt jedes gültige Token des Geheimnisses (Vorgabe), gefüllt nur die genannten `sub`-Werte | OST4 |
| O25 | `POST /auftrag` mit `{"auftrag": "…", "warte": true oder false}`: `warte=true` antwortet mit dem Ergebnis, sobald der Auftrag endet, höchstens aber nach `farm.total_budget_s` (die Frist aus O29 gilt, nicht eine längere). `warte=false` antwortet sofort mit `{"run_id": …}` und Status `angenommen`. Leerer Auftrag → 422 mit deutschem Text | OST4 |
| O26 | `GET /auftrag/{run_id}` liefert `{"run_id", "status", "ergebnis"}`; `status` ist `laeuft`, `fertig` oder `fehler`. Unbekannte Kennung → 404 mit `code: "unbekannt"`; eine gültige Kennung, deren Lauf nach `farm.keep_runs` aufgeräumt wurde, → 404 mit `code: "aufgeraeumt"` und deutschem Hinweis. Kennungen werden auf `[0-9a-f]{12}` geprüft, alles andere → 422 | OST4 |
| O27 | Fehler kommen im JSON-Format `{"error": {"message", "type", "code"}}`, deutsche Texte; `Host`-Prüfung wie `SPEC.md` R88 → 421 bei fremdem Host | OST4 |
| O28 | Der Rumpf ist auf `api.max_body_bytes` begrenzt (Vorgabe 65536); darüber 413 | OST4 |
| O29 | Läuft ein Auftrag in `farm.total_budget_s`, endet er mit `status: "fertig"` und dem Vermerk `code: "budget"`; das Ergebnis wird zusammengesetzt und ausgeliefert, jedes noch laufende Teil trägt `zeitueberschreitung` mit dem Vermerk `budget` (O09). Ein Abbruch des Orchestratorlaufs findet **nicht** statt | OST4 |
| O30 | Ist `api.jwt_secret` leer, endet der Start mit Exitcode 1 und Hinweis auf `SKILLFARM_API_JWT_SECRET` | OST4 |
| O31 | `skillagent farm token --subject <name> [--ttl <s>]` gibt ein JWT aus, wie `SPEC.md` R86; das Token erscheint nie im Protokoll | OST4 |
| O46 | `GET /farm/laeufe` liefert die vorhandenen Läufe aus der Ablage, ohne einen Arbeiter anzufassen: je Lauf `run_id`, `auftrag` (gekürzt auf 120 Zeichen), `depth`, `start` (ISO-Zeit), `teile` als Zählung je Zustand, `dauer_ms` (längste Teilzeit), `fertig` (liegt `ergebnis.md`), `still_seit_s` und `haengt` (wahr, wenn keine Datei des Laufs jünger ist als `farm.still_seit_s` und `ergebnis.md` fehlt). Sortierung: jüngster Lauf zuerst. Verlangt `Bearer` wie jeder Pfad außer `/health` | OST5 |
| O47 | `skillagent farm status --watch [--interval N]` zeigt dieselbe Übersicht als Tabelle im Terminal und zeichnet sie alle N Sekunden neu (Vorgabe 2 s). Ohne `--watch` bleibt es bei einem Bild. Die Tabelle nennt je Lauf: Kennung, Alter, Zustand, Teile je Zustand, Dauer und die Stille | OST5 |
| O48 | Ein Lauf ohne `ergebnis.md`, dessen jüngste Datei älter ist als `farm.still_seit_s` (Vorgabe 300 s), gilt als hängend; die Übersicht nennt ihn mit `haengt: true` und der Stille in Sekunden. Der Lauf wird **nicht** beendet und **nicht** verändert — die Meldung ist eine Anzeige, keine Aufsicht (Abgrenzung zu O34–O36) | OST5 |
| O41 | `POST /auftrag` mit `{"auftrag": "…", "strom": true}` antwortet `text/event-stream` (Kopf `Cache-Control: no-cache`, `X-Accel-Buffering: no`). Ereignisse in dieser Reihenfolge: `{"typ":"start","run_id":…}`, beliebig viele `{"typ":"teil","agent":…,"status":…}`, ein `{"typ":"ende","status":…,"ergebnis":…}`, dann `data: [DONE]`. Jedes Ereignis ist eine Zeile `data: {…}` mit Leerzeile danach | OST4 |
| O42 | Während der Auftrag wartet, sendet der Strom alle `api.stream_ping_s` (Vorgabe 15 s) ein Lebenszeichen `: ping`. Gemessen wie in `SPEC.md` R102: erstes Byte sofort, erstes Lebenszeichen ≤ 15 s, danach Abstand ≤ 15 s | OST4 |
| O43 | Fehler **vor** dem ersten Byte sind ein Statuscode im JSON-Format aus O27; Fehler **nach** dem ersten Byte kommen als `{"typ":"fehler","message":…,"code":…}` und dann `[DONE]`, Statuscode bleibt 200 | OST4 |
| O44 | Bricht der Aufrufer den Strom ab, endet der Orchestratorlauf beim nächsten Teilabschluss (höchstens `farm.part_timeout_s` später); die bereits geschriebenen Teile bleiben in `teile.jsonl`, ein `ergebnis.md` entsteht nicht. Der Status über `GET /auftrag/{run_id}` ist danach `fehler` mit `code: "abbruch"` | OST4 |
| O45 | `strom: false` oder fehlend bleibt der JSON-Weg aus O25 (`warte`), damit ein Programm ohne Stromunterstützung arbeiten kann. Ein Rumpf mit `strom` und `warte: true` → 422 mit deutschem Hinweis | OST4 |

### 6.7 Orchestrator-Skill und Aufsicht

| ID | Prüfung | Stufe |
|---|---|---|
| O32 | Der Orchestrator trägt genau einen Skill `auftrag-verteilen`. Er nennt in `Output format` die vier Abschnitte aus O19 und in `Workflow` die Reihenfolge: Verzeichnis lesen, zerlegen, verteilen, prüfen, zusammenfügen | OST5 |
| O33 | Der Skill enthält keine Namen von Arbeitern. Welche Arbeiter es gibt, steht nur im Verzeichnis; ein Test prüft, dass kein `agent.name` im Skill-Text vorkommt | OST5 |
| O34 | `skillagent farm start` startet Orchestrator und alle Arbeiter als systemd-User-Units (je Arbeiter eine Unit, eigener Port, eigenes `memory_dir`, `Restart=always`, `StartLimitBurst=5`, `StartLimitIntervalSec=60`), schreibt die Units nach `~/.config/systemd/user/` und meldet je Unit `ok` oder den Grund. Laufen Units desselben Namens schon, ersetzt `start` sie (Neustart je Unit), statt abzulehnen. `skillagent farm status` zeigt je Unit `aktiv`, `aus`, `startgrenze` oder `fehlerhaft` und den Port | OST5 |
| O35 | `skillagent farm stop` beendet die Units in umgekehrter Reihenfolge (erst Arbeiter, dann Orchestrator) und wartet je Unit höchstens 10 s | OST5 |
| O36 | Der Port jedes Agenten wird aus seiner `url` gelesen; fehlt der Port in der `url`, ist der Eintrag ungültig (Startfehler, O01). Belegter Port → Startfehler mit Port und Unit; geprüft wird vor dem Start aller Units, kein Halbstart | OST5 |
| O37 | Der Orchestrator und jeder Arbeiter binden an `127.0.0.1`. Eine Bindung an `0.0.0.0` ist nur mit `--erlaube-fernzugriff` möglich und schreibt eine Warnzeile | OST5 |

### 6.8 Echtlauf

| ID | Prüfung | Stufe |
|---|---|---|
| O38 | Echtlauf mit zwei Arbeitern (Übersetzer, Zahlenrätsel) und dem Orchestrator: `POST /auftrag` mit „Übersetze dieses Rätsel und löse es" liefert ein Ergebnis mit den vier Abschnitten aus O19, beide Teile `ok`, unter `farm.total_budget_s` | OST6 |
| O39 | Derselbe Lauf mit einem abgeschalteten Arbeiter (einer von zwei aus) liefert Teil `nicht erreichbar`, Abschnitt „Lücken" nennt ihn, das Gesamtergebnis bleibt `fertig` | OST6 |
| O40 | Zwei gleichzeitige Aufträge mit verschiedener `run_id` vermischen keine Teile; jedes `teile.jsonl` enthält nur seine Teile | OST6 |

## 7. Invarianten

| ID | Invariante |
|---|---|
| OI1 | Kein Weg von der Schnittstelle zu einem Arbeiter außer durch den Orchestrator (ON3, O23) |
| OI2 | Das Verzeichnis ist die einzige Stelle, an der Arbeiter-URLs stehen (O33, O01) und die einzige Zulassungsliste für `farm_dispatch`. Die Liste `a2a.peers` des Basissystems gilt nur für das Werkzeug `a2a_send` des Modells (SPEC.md R74); `farm_dispatch` prüft gegen `farm.toml` und schreibt `a2a.peers` nicht um |
| OI3 | Keine Aufgabenkette tiefer als `farm.max_depth` (O14) |
| OI4 | Ein fehlender Teil verschwindet nie stillschweigend; er steht im Ergebnis (O13, O19, O39) |
| OI5 | Jeder Auftrag ist über seine `run_id` in allen Protokollen auffindbar (O20, O21) |
| OI6 | Ein Token gilt je Arbeiter, nicht für den Verbund; der Orchestrator trägt es nur im Aufruf, nie im Text (O01, O31) |

## 8. Alternativen

| ID | Alternative | Ablehnung |
|---|---|---|
| OALT1 | Ein Agent, ein großer Skill, keine Farm | Der Anlass: dasselbe Modell hielt in Stufe 11 zwei Abschnitte nicht ein. Ein größerer Skill macht das schlimmer, nicht besser |
| OALT2 | Orchestrierung als freier Graph im Modell | Nicht prüfbar, ob der Graph sinnvoll ist; die Zerlegung gehört in einen Text, den ein Mensch liest (ON4) |
| OALT3 | Fertiges Framework (LangGraph, CrewAI) | Verdeckt die Mechanik, zieht einen großen Abhängigkeitsbaum; das Basissystem hat A2A bereits gebaut und belegt |
| OALT4 | Ein Prozesstitel für alle Agenten, gemeinsam genutztes Gedächtnis | Eine Sperre je `memory_dir` (`SPEC.md` R146) verhindert genau das; getrennte Ablagen sind der Preis für getrennte Agenten |
| OALT5 | Schnittstelle je Arbeiter, Aufrufer wählt | Widerspricht OI1; die Freigabepfade und Tokenprüfungen vervielfachen sich, und der Aufrufer müsste die Zerlegung kennen |
| OALT6 | Verzeichnis als Dienst mit Selbstregistrierung | Mehr Betrieb (Ausfall, Wettlauf, veraltete Einträge) für höchstens acht Arbeiter; eine Datei ist prüfbar und versionierbar. Ein Dienst wäre ein eigener Auftrag |
| OALT7 | Auslieferung als Container je Agent | Möglich, aber der Betrieb ist ein Rechner mit systemd; Container fügen eine Ebene hinzu, ohne die Ziele aus §1.2 zu verbessern |

## 9. Risiken

| ID | Risiko | Gegenmaßnahme |
|---|---|---|
| ORIS1 | Das Modell zerlegt schlecht: ein Teil zu viel, ein Teil am falschen Arbeiter | Zerlegung im Skill mit Beispielen; `farm.max_parts` begrenzt; das Ergebnis nennt jeden Teil, ein Mensch sieht die Zerlegung (O13, O19) |
| ORIS2 | Endlosschleife zwischen Agenten | Tiefenzähler (O14) und Wiederholungssperre je (`run_id`, `seq`) (O15); die Sperre steht dauerhaft in `farm-runs.jsonl` und übersteht einen Neustart der Units (O34). Ein wiederholter Aufruf nach Ablauf der Frist rechnet neu — das ist die Grenze der Haltbarkeit, keine Lücke |
| ORIS3 | Ein Arbeiter hängt und blockiert den Auftrag | Frist je Teil (O09) und Gesamtbudget (O10, O29) |
| ORIS4 | Ein Arbeiter wird zum Flaschenhals (ein Prozess, `max_turns`) | `farm.max_parts` und Fristen; bei Bedarf zwei Instanzen desselben Skills unter zwei Namen im Verzeichnis |
| ORIS5 | Token im Verzeichnis wird vorgelesen, protokolliert oder aus der Datei gelesen | Tokens nur im Aufruf, nie im Text oder Protokoll (OI6); Protokoll maskiert Kopfzeilen wie im Basissystem. **`farm.toml` enthält die Tokens im Klartext** — Rechte `0600`, Eigentümer der Dienstnutzer; das ist eine akzeptierte Grenze, in der README genannt |
| ORIS6 | Offene Schnittstelle im Netz | Bindung an `127.0.0.1` (O37), JWT (O24), `Host`-Prüfung (O27), Rumpfgrenze (O28) |
| ORIS7 | Zustand wächst (Aufträge, Teile, Protokolle) | `farm.keep_runs` (O22), Grenze in der README. Folge, die der Betreiber kennen muss: ein aufgeräumter Lauf ist über `GET /auftrag/{id}` nicht mehr abrufbar, danach antwortet 404 mit `code: "aufgeraeumt"` (O26) |
| ORIS8 | Ergebnis klingt vollständig, obwohl ein Teil fehlt | Abschnitt „Lücken" ist Pflicht (O19), Test mit abgeschaltetem Arbeiter (O39) |
| ORIS9 | Der Orchestrator wird selbst zu groß (viele Werkzeuge, langer Prompt) | Er hat genau zwei Werkzeuge und einen Skill (O32); die Arbeiterzahl steht im Verzeichnis, nicht im Prompt |
| ORIS10 | Arbeiter auf einem zweiten Rechner: Netzausfall, Fremdzugriff, veraltete Software dort | `allow_remote` nur mit `https` (O04); je Arbeiter ein eigenes Token (OI6); die Erreichbarkeit ist Teil jedes Auftrags (O12); Softwarestand auf beiden Rechnern gleiche Revision, in der README als Betriebsregel |

## 10. Entscheidungen

### 10.1 Entschieden

| ID | Datum | Entscheidung | beteiligte Stellen und Beleg |
|---|---|---|---|
| E1 | 2026-12-11 | Ein Orchestrator nimmt Aufträge an und verteilt sie an Arbeiter mit je einem Skill | §1, §4 — Beleg, wörtlich (Q4): „Wenn ich mehrere Agenten mit jeweils einem Skill betreibe, könnte ich dann eine Agentenfarm eröffnen mit einem Agenten als Orchestrator (mit Orchestrator Skill)" |
| E2 | 2026-12-11 | Es gibt eine FastAPI-Schnittstelle, und sie spricht ausschließlich mit dem Orchestrator | §4, O23, OI1, OALT5 — Beleg, wörtlich (Q4): „Sehe auch eine FastAPI dafür vor. Diese soll aber nur mit dem Orchestrator kommunizieren." |
| E3 | 2026-12-11 | Ort: dieses Dokument liegt im Repo `FBR65/skillagent`, kein eigenes Repo | §3, D1 — Beleg, wörtlich: „D1 im skillagent-Repo" |
| E4 | 2026-12-11 | Zwei Arbeiter im ersten Lauf (Übersetzer, Zahlenrätsel) | O38, D2 — Beleg, wörtlich: „D2 2" (Antwortliste auf die sechs Fragen, je Zeile „D<n> <Antwort>") |
| E5 | 2026-12-11 | `POST /auftrag` liefert einen Strom (`text/event-stream`), kein Nur-Polling | §4, O41–O45, D3 — Beleg, wörtlich: „D3 stream" |
| E6 | 2026-12-11 | `GET /farm/agenten` zeigt nur das Verzeichnis, keinen Arbeiterzustand über Aufrufe | O06, O23, D4 — Beleg, wörtlich: „D4 nur Verzeichnis" |
| E7 | 2026-12-11 | Arbeiter auf einem zweiten Rechner sind erlaubt (`allow_remote`), dann nur über `https` | O04, ORIS10, D5 — Beleg, wörtlich: „D5 allow_remote" |
| E8 | 2026-12-11 | `farm.max_depth = 3`; eine Kette darf Orchestrator → Arbeiter → Arbeiter → Arbeiter erreichen | §5, O14, O16, D6 — Beleg, wörtlich: „D6 3" |
| E9 | 2026-12-11 | Revision 2 ist freigegeben; OST1 ist gebaut und belegt (`evidence/OST1.md`) | §14, §11 — Beleg, wörtlich: „Freigabe" |
| E10 | 2026-12-11 | Einstiegspunkt ist `skillagent farm …`, kein eigener Befehl: so bleibt ein Einstiegspunkt, und dasselbe Programm läuft im Einzelbetrieb und im Farmbetrieb | §14, O23, O31, O34–O36, §12 — Beleg, wörtlich: „skillagent farm, so kann das System im Eizelbetrieb und Farmbetrieb arbeiten" |
| E11 | 2026-12-11 | OST2 ist gebaut, aber drei Anschlüsse fehlen (Arbeiterseite des Markers, Abschnittsprüfung am Korpus, Budgetprüfung im Startpfad); sie stehen in `evidence/OST2.md` §5 | §6.2, §6.3, §11 — Beleg, wörtlich: „OST2 Go" |
| E12 | 2026-12-11 | Die drei Anschlüsse aus `evidence/OST2.md` sind geschlossen; beim Verdrahten kam eine Lücke in O15 ans Licht (Nachforderung wäre gesperrt worden) und ist mit `;nf=1` behoben | §6.2, §6.3, §11 — Beleg, wörtlich: „Schliesse die drei Anschlüsse" |
| E13 | 2026-12-11 | OST3 ist gebaut und belegt: Ablage je Auftrag, `run_id` im `tools.log`, Aufbewahrung nach jedem Lauf (`evidence/OST3.md`) | §6.5, §11 — Beleg, wörtlich: „OST3 Freigabe" |
| E14 | 2026-12-11 | Die Wiederholungssperre speichert das Ergebnis und hat eine Haltbarkeitsfrist `farm.run_keep_s` (7 Tage); Einträge werden nicht am Laufende gelöscht, weil ein verlorener Rückweg sonst doppelt rechnet | §5, O15, ORIS2 — Beleg, wörtlich: „Ergebnis mitspeichern und Haltbarkeitsfrist" |
| E15 | 2026-12-11 | OST4 ist gebaut und belegt: vier Pfade, JWT, Strom, Fehlerform, `farm serve/token/agents`; O44 ist gebaut, aber ohne Test (`evidence/OST4.md` §5) | §6.4, §6.6, §11 — Beleg, wörtlich: „Freigabe OST4" |
| E16 | 2026-12-11 | Der Gesundheitspfad heißt `/health` statt `/gesundheit`: das ist der übliche Name bei FastAPI-Anwendungen und passt zu Prüfern und Container-Checks | O23, O24 — Beleg, wörtlich: „Ändere auf /health, da dass dem Standard einer FastAPI entspricht" |
| E17 | 2026-12-11 | OST5 ist gebaut und belegt: Orchestrator-Skill ohne Arbeiternamen, `farm_dispatch` als Werkzeug, `start/status/stop` über PID-Dateien; Grenzen in `evidence/OST5.md` §5 | §6.7, §11 — Beleg, wörtlich: „Freigabe OST5" |
| E18 | 2026-12-11 | OST6 ist gelaufen: O38–O40 gemessen, beide Arbeiter im Einsatz, Lücke bleibt der Orchestrator selbst — das 4B-Modell zerlegt unsicher, drei Formatfehler sind behoben (`evidence/OST6.md` §4, §5) | §6.7, O38–O40, §11 — Beleg, wörtlich: „Freigabe OST6, die einzelnen Schritte des französischen Rätsels soll entsprechend auf verschiedene Agents verteilt werden, der Orchestrator soll dann entsprechend agieren" |
| E19 | 2026-12-11 | Der Orchestrator läuft mit `glm-5.3-flash` (Ollama Cloud): 4 von 4 Läufen verteilten auf beide Arbeiter, 3 davon in einem Aufruf; `farm_dispatch` akzeptiert zusätzlich `agent: Auftragstext` | §6.7, O38 — Beleg, wörtlich: „dann nutze glm 5.3 flash für den Test" und „über ollama" |
| E20 | 2026-12-11 | Der Orchestrator-Skill trägt einen Abschnitt `Output format` mit den vier Namen in Anführungszeichen; damit prüft das Basissystem die Form (R153) und fordert einmal nach | O19, §6.7 — Beleg, wörtlich: „Man kann doch ein Output Format vorgeben, oder nicht?" |
| E21 | 2026-12-11 | `--farm` lädt den Orchestrator-Skill vorab: Kurztext im Systemprompt, Formprüfung ohne `skill_load`. Gemessen: beide Modelle halten die vier Abschnitte; Nemotron erfindet dabei einen Teil, der nie lief | O19, O32, §6.7 — Beleg, wörtlich: „Ja, ich dachte der wäre längst erfolgt.“ |
| E22 | 2026-12-11 | Auftrag, Teile und Lücken baut der Code aus der Ablage, das Modell liefert nur Ergebnis; falsche Behauptungen erscheinen als Lücke. Gemessen: Nemotron erfindet raetsel ok, die Nachbereitung führt es als Lücke | O19, §6.7 — Beleg, wörtlich: „Ja“ auf die Frage „Soll ich das bauen?“ |
| E23 | 2026-12-11 | Arbeiter zu Arbeiter über `a2a_send` ist erlaubt und geprüft: der Übersetzer hat den Rätsel-Arbeiter direkt beauftragt (4,7 s, Aufgabe abgeschlossen). Im Farmbetrieb bleibt `a2a_send` aus dem Werkzeugsatz | §12, O2A — Beleg, wörtlich: „Jetzt noch ein Test, zwischen den Arbeitern sollte ja a2asend gehen, ohne Orchestrator“ |
| E24 | 2026-12-11 | Derselbe Arbeiter-zu-Arbeiter-Weg mit glm-5.3-flash: beide Richtungen gehen (1,8 s und 3,6 s), das Ergebnis wird übernommen; bei Nemotron nur eine Richtung und ohne Übernahme | §12, O2A, E23 — Beleg, wörtlich: „Prüfe dasselbe mit glm 5.3“ |
| E25 | 2026-12-11 | glm-5.3-flash ist durch `gpt-oss:120b` ersetzt: 2 von 3 Läufen verteilen beide Teile in einem Aufruf (6,7 s); Arbeiter zu Arbeiter funktioniert, aber das Ergebnis wird nicht übernommen. Zwei eigene Fehler dabei behoben: fette Überschriften und Behauptungen ohne Verteiler-Aufruf | §6.7, E19, E24 — Beleg, wörtlich: „jetzt ersetze glm 5.3 durch gpt-oss-120b“ |
| E26 | 2026-12-11 | Übersicht ohne Browser: `GET /farm/laeufe` (nur lesen) und `farm status --watch`; keine Board-Seite (NZ2 bleibt); ein Lauf ohne Ergebnis und ohne neue Datei gilt nach `farm.still_seit_s` als hängend und wird angezeigt, nicht beendet | O46–O48, §5 — Beleg, wörtlich: „1. A+B“, „2. kein C“, „3. Ja“ |

### 10.2 Offen

Die Fragen aus Revision 1 sind beantwortet und bleiben hier stehen, damit die Herkunft der
Entscheidungen nachvollziehbar ist.

| ID | Frage | Stand | Antwort |
|---|---|---|---|
| D1 | Name und Ort | beantwortet (E3) | im Repo `FBR65/skillagent` |
| D2 | Zahl der Arbeiter im ersten Lauf | beantwortet (E4) | zwei |
| D3 | Strom auf `POST /auftrag` | beantwortet (E5) | ja, `text/event-stream` (O41–O45) |
| D4 | Umfang von `GET /farm/agenten` | beantwortet (E6) | nur Verzeichnis |
| D5 | Arbeiter auf einem zweiten Rechner | beantwortet (E7) | erlaubt, dann nur `https` |
| D6 | Tiefe `farm.max_depth` | beantwortet (E8) | 3 |

Offen ist nur die Abnahme dieses Entwurfs.

## 11. Stufen

| ID | Inhalt | Anforderungen |
|---|---|---|
| OST1 | Verzeichnis: lesen, prüfen, `farm_agents` mit Erreichbarkeit | O01–O07 |
| OST2 | Verteilung: `farm_dispatch` mit Fristen, Parallelität, Ausfallregel, Tiefe, Ergebnisprüfung — **gebaut und verdrahtet** (`evidence/OST2.md`) | O08–O19 |
| OST3 | Ablage und Protokoll: Lauf-Ordner, Korrelation im `tools.log`, Aufbewahrung — **gebaut und belegt** (`evidence/OST3.md`) | O20–O22 |
| OST4 | Schnittstelle: FastAPI, JWT, Auftrag annehmen und abfragen, Strom mit Lebenszeichen und Abbruch, Fehlerform, Fristen | O23–O31, O41–O45 |
| OST5 | Orchestrator-Skill und Aufsicht: ein Skill ohne Arbeiternamen, `start`/`status`/`stop`, Bindung an Loopback | O32–O37 |
| OST6 | Echtlauf und Abnahme: drei Läufe (beide Arbeiter, einer aus, zwei gleichzeitig) | O38–O40 |

Jede Stufe endet mit Bericht und Haltepunkt; die nächste Stufe braucht eine Freigabe.

## 12. Setup

| Abhängigkeit | Zweck | Begründung |
|---|---|---|
| Das Basissystem (`skillagent`) als Bibliothek oder Prozess | Laufzeit, A2A, Werkzeuge, Sandbox | bereits gebaut und belegt; die Farm erweitert es, statt es zu kopieren |
| `fastapi`, `uvicorn`, `pyjwt` | Schnittstelle | im Basissystem bereits als Extra `http` vorhanden |
| `httpx` | Aufrufe an Arbeiter und Erreichbarkeitsprüfung | bereits im Basissystem |
| `systemd --user` | Aufsicht der Prozesse | vorhanden; Lingering muss aktiv sein |

## 13. GAUNTLET

| Schicht | Befehl | Bestehen |
|---|---|---|
| Testlauf | `uv run pytest` | 0 Fehlschläge, 0 übersprungen außer Netzmarken |
| Typen | `uv run mypy --strict src` | 0 Fehler |
| Lint und Format | `uv run ruff check .`, `uv run ruff format --check .` | 0 Befunde |
| Abdeckung der geänderten Zeilen | `uv run pytest --cov` | 100 % der neuen Zeilen |
| Mutation | `uv run mutmut run`, sonst fünf handgeschriebene Mutanten | kein Überlebender ohne Gleichwertigkeitsgrund |
| Parallelität | O11 gegen einen Prüf-Arbeiter | acht Teile à 2 s unter 6 s |
| Fristen | O09, O10, O29 | je Fall ein Test mit verkürzter Frist |
| Rekursion | O14, O15 | Kette endet mit Grund, kein zweiter Aufruf |
| Schnittstelle ohne Arbeiterroute | Durchsicht der Routentabelle in `/openapi.json` | keine Route außer O23 |
| Bindung | O37 | `ss -ltn` zeigt nur `127.0.0.1` |
| Herkunft der Entscheidungen | `uv run python scripts/check_decisions.py SPEC-FARM.md` | 0 Entscheidungen ohne Beleg |
| Geheimnisse | Durchsicht des Diff auf Tokenmuster | kein Treffer, keine Tokens in Fixtures |

## 14. Was ich von Frank brauche

1. Freigabe je Stufe: OST1 ist abgenommen (E9). OST2 braucht eine eigene Freigabe.
2. Sonst nichts: der Einstiegspunkt ist entschieden (`skillagent farm …`, E10), die Fragen D1–D6
   sind beantwortet (E3–E8).

Stille ist keine Freigabe.

## 15. Historie

| Revision | Datum | Änderung |
|---|---|---|
| 20 | 2026-12-11 | O46–O48 als E26: Übersicht über Ablage, `--watch`, Stille-Meldung |
| 19 | 2026-12-11 | gpt-oss:120b ersetzt glm-5.3-flash (E25); zwei eigene Fehler behoben |
| 18 | 2026-12-11 | Arbeiter-zu-Arbeiter mit glm-5.3-flash: beide Richtungen (E24) |
| 17 | 2026-12-11 | Arbeiter-zu-Arbeiter gemessen (E23); nur eine Richtung, Grenze benannt |
| 16 | 2026-12-11 | E22: Form aus dem Code, Erfindungen als Lücke; drei Nachläufe |
| 15 | 2026-12-11 | Vorladen als E21: zwei Nachläufe (Nemotron, glm), Form hält bei beiden, Nemotron erfindet einen Teil |
| 14 | 2026-12-11 | `Output format` im Orchestrator-Skill (E20); zwei Läufe zeigen die vier Überschriften |
| 13 | 2026-12-11 | Zweiter Durchgang mit `glm-5.3-flash` (E19): 4/4 Läufe mit beiden Arbeitern; Vergleichstabelle in `evidence/OST6.md` |
| 12 | 2026-12-11 | OST6 gelaufen (E18): sechs Gesprächsläufe, drei Fehler behoben, Modellgrenze gemessen |
| 11 | 2026-12-11 | OST5 gebaut und belegt (E17) |
| 10 | 2026-12-11 | Gesundheitspfad auf `/health` umbenannt (E16) |
| 9 | 2026-12-11 | OST4 gebaut und belegt (E15); O44 gebaut, Test fehlt und ist benannt |
| 8 | 2026-12-11 | O15 geändert (E14): Eintrag mit Ergebnis, Antwort aus dem Eintrag, Frist `farm.run_keep_s`; §5 und ORIS2 nachgezogen |
| 7 | 2026-12-11 | OST3 gebaut und belegt (E13) |
| 6 | 2026-12-11 | Die drei Anschlüsse geschlossen (E12): Arbeiterseite im `a2a_server`, Abschnittsprüfung aus dem Korpus, Budgetprüfung in `baue_verteiler`. Nachforderung mit `;nf=1` gegen die Sperre abgesichert |
| 5 | 2026-12-11 | OST2 gebaut und belegt (E11); die drei fehlenden Anschlüsse sind benannt, nicht verdeckt |
| 4 | 2026-12-11 | Einstiegspunkt `skillagent farm …` als E10; alle Befehle in der SPEC umbenannt |
| 3 | 2026-12-11 | Freigabe als E9; OST1 gebaut und belegt. Offen benannt: Einstiegspunkt `skillfarm` gegen `skillagent farm` (Basissystem R136) |
| 2 | 2026-12-11 | Review-Runde 4 eingearbeitet: O29 an O09 angeglichen (Teilergebnis bei Budget statt Fehler), TLS vor dem Arbeiter benannt, Schreibzeitpunkt der Wiederholungssperre festgelegt, Stufenspalte O38–O40 auf OST6, `start` idempotent, `state_dir` absolut, O11-Obergrenze begründet. Antworten D1–D6 als E3–E8 eingetragen: Ort skillagent-Repo, zwei Arbeiter, Strom statt nur Polling (O41–O45), nur Verzeichnis, `allow_remote` mit https, Tiefe 3. Drei Review-Runden eingearbeitet (Marker mit Teilnummer, Zusammensetzung im Code, Aufbewahrung) |
| 1 | 2026-12-11 | Erste Fassung: Verzeichnis, Verteilung mit Fristen und Parallelität, Rekursionsschutz, Ergebnisvertrag, Ablage, FastAPI nur für den Orchestrator, Orchestrator-Skill, Aufsicht, sechs Stufen, sechs offene Fragen (D1–D6) |
