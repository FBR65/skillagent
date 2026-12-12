# Agent-Blaupause (Stand Revision 30)

Status: **Gebaut und abnahmefähig.** ST1–ST10 sind umgesetzt, belegt und gepusht
(`evidence/ST1.md` … `ST10.md`). Dieses
Dokument beschreibt den gebauten Zustand; wo etwas fehlt, steht die Grenze im Abschnitt 7.

Der Sandbox-Weg ist gebaut (`src/skillagent/sandbox.py`), der Ausgabeordner ist entschieden
(`/out` je Lauf, Übernahme durch den Agenten, R139–R142), und der MCP-Client spricht drei
Transporte und vier Anmeldearten (`mcp_auth.py`, Matrix in `evidence/ST10.md`).

## 1. Was die Blaupause ist

Ein Agent aus einer Codebasis, der je Einsatz **nur über Konfiguration** verändert wird: ein
File `agent.toml`, kein Codeeingriff. Alles, was sich je Umgebung unterscheidet — Modell,
Werkzeuge, Skill-Korpus, Sandbox, MCP-Server, Freigabemodus — steht in diesem File.

```
agent.toml          # einziger Änderungspunkt je Einsatz (R134)
skills/             # Korpus: SKILL.md, streng oder tolerant (R112)
mcp.<name>          # Server mit Transport und Anmeldung (R127, R128)
run.*               # Sandbox-Policy (R118–R126)
```

## 2. Drei fertige Bauarten

Jede Bauart ist ein `agent.toml`-Beispiel; alle drei werden in einem Test geladen (R137).

| Bauart | Skills | Ausführung | MCP | Einsatz |
|---|---|---|---|---|
| **Notizen** (heute) | lesen, keine Programme | aus | keiner | Fragen zu einem Dokumentenordner, Wiki als Gedächtnis |
| **Skill-Runner** | lesen, Programme im Container | an, nur lesend | keiner | fremde Skills wie `ppt-agent`, `archify`, `anthropics/skills` |
| **Doku-Assistent** | lesen | aus | einer oder mehrere, mit Anmeldung | Bibliotheksdokumentation (Context7), interne Server |

## 3. Änderungspunkte je Einsatz

Nur diese Zeilen werden angefasst; alles andere bleibt (R135).

| Ziel | Änderung | Datei |
|---|---|---|
| anderes Modell | `model`, `base_url`, `api_key_env` | `agent.toml` |
| anderer Dokumentenordner | `notes_dir` | `agent.toml` |
| fremde Skills zulassen | `skills_dir`; Format wird erkannt, nicht gesetzt | `agent.toml` |
| Programme erlauben | `run.enabled = true`, `run.image`, `run.programs` | `agent.toml` |
| Netz für einen MCP-Server | `mcp.<name>.url`, `mcp.<name>.auth` | `agent.toml` |
| schreibende Werkzeuge sperren | `run.enabled = false`, Serverbetrieb | `agent.toml` |
| neuer Werkzeugsatz | ein Adaptermodul, ein Abschnitt `tools` | Code + `agent.toml` |

## 4. Sandbox-Policy (ST9, gebaut)

Genau ein Weg: `run_skill_script` (R118). Die Grenzen stehen fest, unabhängig vom Skill:

| Grenze | Wert | Anforderung |
|---|---|---|
| Netzwerk | aus (`--network none`) | R119 |
| Dateisystem | Skillordner `:ro`, Wurzel `--read-only`, `/tmp` als begrenzte `tmpfs` | R119, R120 |
| Rechte | kein Root, `--cap-drop=ALL`, `--security-opt no-new-privileges` | R119 |
| Programme | `python3`, `node`, `bash`, `sh`; nur Dateien im Skillordner | R118 |
| Umgebung | nichts durchgereicht, keine Geheimnisse | R120 |
| Zeit | 120 s je Lauf, `run.budget_s` je Sitzung | R121 |
| Ausgabe | 64 KiB je Strom, danach abgeschnitten mit Hinweis | R121 |
| Freigabe | je (Skill, Programm), einmal je Sitzung; Vermerk im Speicher und in `tools.log` | R123 |
| Warteschlange | `run.queue_deadline_s` (30 s), eigene Frist neben `run.timeout_s` | R143 |
| Protokoll | `tools.log`: Skill, Programm, Anzahl Argumente, Exitcode, Dauer | R124 |
| Image | nur auf Befehl `skillagent pull-image` | R138 |
| Nachweis | Matrix gegen vier Server: `evidence/ST10.md` | R132 |

**Entschieden (E17, 2026-12-11):** je Lauf ein beschreibbarer Ordner `/out` im Container; danach
übernimmt der Agent die Dateien nach `<run.out_dir>/<sitzung>/<lauf-id>/`. Pfade werden auf
relative Teile reduziert (Tiefe, Größe, Dateizahl), Symbole abgelehnt, und die Übernahme ist ein
Schreibvorgang mit eigener Freigabe (R139–R142). Ohne Freigabe bleibt es bei „nichts wird
übernommen" — die Dateien im privaten Arbeitsordner werden gelöscht.

**Freigabevermerk:** nur im Prozessspeicher und in `tools.log` (Sitzung, Skill, Programm,
Zeitpunkt); nach einem Neustart ist die Freigabe erneut nötig (R123).

## 5. MCP (ST10, gebaut)

Ziel: jeder Server ist nutzbar. Das ist messbar nur als Matrix, nicht als Behauptung.

| Achse | Werte | Anforderung |
|---|---|---|
| Transport | `stdio`, `http` (streamable), `sse` (älterer Weg) | R127 |
| Anmeldung | `none`, `headers` (aus `${VAR}`), `bearer`, `oauth` (PKCE, DCR), `oauth-static` | R128 |
| Fähigkeiten | `tools`, `resources`, `prompts`, `ping`, `notifications` | R129 |
| Version | Wunsch 2026-07-28, Gegenantwort des Servers wird angenommen und protokolliert | R130 |
| Sitzung | `Mcp-Session-Id` führen, nach `404` neu aufbauen | R131 |

Nachweis: `scripts/mcp_matrix.py` fährt die Serverliste und schreibt je Server Transport, Version,
Anmeldung, Fähigkeiten und das Ergebnis eines echten Werkzeugaufrufs (R132). Eine Zelle ohne
Aufruf ist kein Haken.

## 5a. Eine Ablage, ein Prozess (R146)

`serve` und `chat` öffnen beim Start `<memory_dir>/.lock` und halten eine `flock`-Sperre. Ein
zweiter Prozess auf derselben Ablage endet mit Exitcode 1 und dem Hinweis, dass die Ablage belegt
ist. Damit gilt die prozessweite Schreibsperre (R62, R109) auch über Prozessgrenzen. Ein
Netzdateisystem ohne `flock` hebt die Grenze auf (RIS28) — dort bekommt jede Instanz eine eigene
`memory_dir`.

## 5b. A2A-Aufgabenfrist (R145)

`a2a.task_deadline_s` (Vorgabe 300 s) begrenzt eine A2A-Aufgabe. Läuft sie ab, endet der Strom mit
`statusUpdate` im Zustand `TASK_STATE_FAILED` und `message` „frist". `api.run_deadline_s` gilt nur
für den HTTP-Weg. Bei Überschneidung zieht die kleinere Frist: `run.budget_s` vor
`a2a.task_deadline_s` vor `max_turns`.

## 6. Betrieb

| Aufgabe | Befehl | Anforderung |
|---|---|---|
| Prüfen, ob der Einsatz lauffähig ist | `skillagent doctor` (ohne Netz) | R136 |
| Bild beschaffen | `skillagent pull-image` | R138 |
| Chat | `skillagent chat` | R14 |
| Server (A2A, MCP, HTTP) | `skillagent serve [--mcp|--http]` | R45, R42, R77 |
| Matrix fahren | `python3 scripts/mcp_matrix.py` | R132 |

## 7. Was die Blaupause nicht verspricht

- **Kein „egal was".** Ein Skill, der GPU, Windows, Anmeldung oder Netzzugang braucht, scheitert;
  das System nennt den Grund (R122, R126).
- **Keine Isolation gegen einen bösartigen Container-Ausbruch.** Rootless Podman ohne Netz ist
  eine Grenze, kein Beweis. Die Grenze steht in §9 der SPEC als Risiko.
- **Kein Geheimnis im Container.** Was der Skill nicht mitgebracht hat, hat er nicht (R120).
