# SPEC — skillagent

Status: Revision 39 — ST1–ST7 und Stufe G sind gebaut, gepusht und belegt (`evidence/`).
ST8 ist gebaut: R95–R111 (Streaming) mit `evidence/ST8.md`, R112–R117 (zweiter Skill-Leser) mit `evidence/ST8-skills.md`. **ST9 und ST10 sind ebenfalls gebaut, belegt und gepusht:** Sandbox-Ausführung mit `evidence/ST9.md` (Echtlauf im Container, 75 von 75 Mutanten, 411 Tests) und MCP-Konformität mit `evidence/ST10.md` (Matrix gegen vier echte Server, 86 von 86 Mutanten, 441 Tests). Stand: Commit `6cb956d` auf `origin/master`. Auf Profil `local` lief der Echtlauf als `search_notes` → `read_note`; R58 ist damit auf `local` im Werkzeugnamen nicht wörtlich erfüllt, auf `cloud` dagegen mit `list_notes` → `memory_search` → `read_note` (`evidence/ST-G.md`). Offen ist die Abnahme durch Frank. ST11 (R148–R153) ist gebaut und belegt (`evidence/ST11.md`).
Datum: 2026-12-11 (Datum der Revision; erste Fassung 2026-12-10)
Revision: 39 (R102 gemessen, Skip-Gründe benannt; keine Anforderung geändert)

## 0. In einfacher Sprache: was das System tut

Dieser Abschnitt erklärt das Ganze ohne Kennungen. Die verbindlichen Zeilen stehen ab §6.

**Was es ist.** Ein kleiner Agent, der mit jedem OpenAI-kompatiblen Modell läuft. Er hat
Werkzeuge (Notizen, Gedächtnis, Skills, fremde Server) und eine Schleife: Frage, Werkzeug,
Antwort, nächster Schritt. Er kann nichts, was nicht in einem Werkzeug steckt — er ist
absichtlich dünn, damit die Mechanik sichtbar bleibt.

**Wie ein Lauf aussieht.**

1. Der Nutzer stellt eine Frage.
2. Der Agent bekommt einen Grundauftrag: nutze die Werkzeuge, erfinde nichts, antworte auf
   Deutsch, und gib geladene Skill-Texte nicht wörtlich in der Antwort wieder (Ausnahme: die
   Kurzfassung selbst und die Abschnitte, die das Ausgabeformat verlangt — §6.4, R148).
3. Das Modell entscheidet, ob es ein Werkzeug braucht. Braucht es eins, ruft es das Werkzeug.
4. Das Werkzeug antwortet mit Text. Der Agent gibt den Text an das Modell zurück.
5. Das wiederholt sich, bis das Modell antwortet oder die Schrittzahl erreicht ist.
6. Schreibende Werkzeuge halten vorher an und fragen einen Menschen.

**Was die Teile tun.**

| Teil | Was es tut | Was du davon hast |
|---|---|---|
| Werkzeuge | Notizen lesen und schreiben, Gedächtnis durchsuchen, Skills laden, fremde Programme im Container starten | der Agent kann etwas, statt nur zu reden |
| Skills | Anleitungen als Textdatei; der Agent lädt sie bei Bedarf | eine Aufgabe lässt sich durch eine Datei ändern, nicht durch Code |
| Gedächtnis | Sitzungen als Protokoll, Wissen als verlinktes Wiki | der Agent weiß beim nächsten Mal noch etwas |
| MCP | der Agent nutzt fremde Werkzeugserver, und er bietet seine eigenen an | fremde Fähigkeiten ohne Umbau |
| A2A | andere Agenten schicken ihm Aufgaben, auch als Strom | er ist Teil eines Verbunds |
| HTTP-API | `/chat` für eigene Programme, `/v1/chat/completions` für OpenAI-Clients | der Agent wird zum Dienst |
| Sandbox | fremde Programme laufen im Container ohne Netz, nur lesend | fremder Code kann dem Rechner nichts tun |
| Konfiguration | eine Datei beschreibt eine Einsatzumgebung vollständig | gleicher Code, anderer Einsatz |

**Was es nicht tut.** Keine Shell im Agentenprozess, kein unbegrenzter Lauf, keine
Weboberfläche, keine Werkzeuge des Aufrufers über die Fassade. Jede dieser Grenzen steht als
Nicht-Ziel in §2 mit einem Grund.

**Wie die Stufen zusammenhängen.** Stufe 1 bis 10 sind gebaut und belegt. Stufe 11 ist
vorgeschlagen und noch nicht gebaut; sie ändert, wie der Agent mit Skill-Texten umgeht, und
§6.18 erklärt sie in einfacher Sprache. Jede Stufe endet mit Bericht und Haltepunkt (§11).

## 1. Problem, Nutzen und Ziele

### 1.1 Problem

Der Quellartikel (`~/Downloads/The 60 Lines of Python ... .pdf`) zeigt einen Agenten in
60 Zeilen: Werkzeuge beschreiben, Modell fragen, Werkzeuge ausführen, Ergebnis zurücksenden.
Das ist lehrbar, aber es kann nichts, was ein Agent im Alltag braucht: kein Wissen außerhalb
des Promptfensters, keine Erweiterbarkeit durch fremde Werkzeuge, keine Anbindung an andere
Agenten, kein Gedächtnis über eine Sitzung hinaus. Fertige Frameworks liefern das, verbergen
aber genau die Mechanik, um die es hier geht.

### 1.2 Ziele

1. Die Mechanik des Artikels unverändert sichtbar halten (Werkzeuge, Schleife, Fehlertexte).
2. Jeder OpenAI-kompatible Endpunkt genügt als Modellquelle.
3. Skills aus skiLL.Md nutzbar machen, ohne den Kontext zu fluten.
4. Fremde Werkzeuge über MCP 2.0 einbinden und eigene über MCP 2.0 anbieten.
5. Mit fremden Agenten über A2A 1.0 sprechen, in beide Richtungen, geprüft gegen den
   offiziellen Client.
6. Gedächtnis als verlinktes Markdown-Wiki, ohne Vektordatenbank.
7. Den Agenten über eine HTTP-Schnittstelle nutzbar machen (JSON, ohne Weboberfläche) — und ihn
   zugleich als OpenAI-kompatibles Modell anbieten, damit fremde Werkzeuge ihn ohne Umbau
   ansprechen können. Beides optional, hinter einem Schalter (E8, E9).

Erfolgsmaßstab ist R58: eine echte Frage an ein Notizverzeichnis wird über
`list_notes` → `read_note` beantwortet, nachvollziehbar im Werkzeugprotokoll.

Nutzen der HTTP-Schnittstelle (§4.4, Stufe ST7): ein Programm, ein Skript oder eine Automation
kann den Agenten aufrufen, ohne die CLI zu bedienen oder das A2A-Wire-Format zu sprechen — mit
derselben Sitzung, demselben Wiki und derselben Werkzeugliste wie auf der Kommandozeile. Und
ein fremdes Werkzeug, das nur `/chat/completions` kennt, kann diesen Agenten als Modell
einsetzen. Beide Wege können ihren Fortschritt als Strom liefern (Antwort „c“), damit hinter
Ingress und Rückspiegel keine Anfrage ohne Byte stehen bleibt.

Warum Streaming (Franks Antwort „c“, Begründung): „sonst kann das System nie in einem OpenShift
Cluster laufen ohne ständige 504“. Ein Rückspiegel, eine Anmeldeschicht oder ein Ingress
bricht eine Anfrage ab, die zu lange keine Bytes liefert; eine Antwort, die erst nach dem
gesamten Lauf kommt, ist genau dieser Fall. Der Strom beginnt mit dem ersten Textstück des
Modells und hält die Verbindung durch regelmäßige Lebenszeichen offen.

Zwei Erfolgsmaßstäbe der Stufe, beide in der EVIDENCE:

1. Eigene Sicht: ein Skript stellt zwei Fragen über `POST /chat` in derselben Sitzung, und die
   zweite Antwort verwertet die erste (Vorgeschichte, R22), belegt im Transkript (R78).
2. Fassade: das offizielle Python-SDK `openai` ruft `client.chat.completions.create(...)` mit
   `base_url=http://127.0.0.1:<port>/v1` gegen den laufenden Dienst und bekommt eine Antwort
   (R93, R94). Das SDK ist Prüfwerkzeug, keine Laufzeitabhängigkeit (§12.3). Damit ist „ohne
   Umbau" belegt und nicht behauptet.

## 2. Nicht-Ziele

| ID | Nicht-Ziel | Grund |
|---|---|---|
| NZ1 | Kein Agenten-Framework (LangChain, CrewAI, LlamaIndex, OpenAI Assistants) | Der Auftrag lautet „ähnlich dem PDF"; ein Framework verdeckt die Mechanik |
| NZ2 | Keine eigene Weboberfläche | Nicht beauftragt. Schnittstellen sind CLI, HTTP-API (§4.4), MCP und A2A. Die von FastAPI erzeugte OpenAPI-Seite `/docs` ist Dokumentation der Schnittstelle, keine Anwendung; sie liegt hinter demselben JWT wie `POST /chat` (R81) |
| NZ3 | Keine Vektordatenbank und keine Embeddings | Durch E3 entschieden: das Gedächtnis ist ein Markdown-Wiki |
| NZ4 | Kein A2A-Push (Webhooks) | Nicht beauftragt; die Card meldet `pushNotifications:false` |
| NZ5 | Keine Änderung an der skiLL.Md-Bibliothek | Fremdes Repository, nur lesend genutzt |
| NZ6 | Kein TLS im Prozess | Dienst lauscht auf `127.0.0.1`; TLS gehört vor den Dienst (RIS11) |
| NZ7 | `GetExtendedAgentCard` wird nicht implementiert | Die Card ist statisch und vollständig öffentlich; die Methode aus Q4 wird nicht gebraucht. Ein Aufruf antwortet `-32004` (R76) |
| NZ8 | Keine weiteren OpenAI-Endpunkte | `POST /v1/completions` und `POST /v1/embeddings` werden nicht angeboten; `GET /v1/models` und `POST /v1/chat/completions` sind gebaut. Die frühere Ablehnung des Streamings ist mit E13 aufgehoben und steht als Historie in §15 |
| NZ9 | Keine Benutzerverwaltung (Registrierung, Rollen, Rechte je Werkzeug) | Frank hat JWT gewählt (E10): geprüft werden Signatur, Ablauf und `sub`. Wer Rechte je Benutzer braucht, betreibt das vor dem Dienst |
| NZ10 | Keine Änderung am Verhalten der bestehenden Wege durch `--http` | `serve` ohne den Schalter muss sich unverändert verhalten; die HTTP-API ist ein Zusatz, kein Umbau (R77, R82). „Unverändert" heißt **strukturgleich nach Entfernen flüchtiger Felder** (`id`, `contextId`, `statusTimestamp`, `artifactId`), nicht byte-gleich: diese Felder entstehen bei jedem Aufruf neu |
| NZ11 | Die Fassade führt keine Werkzeuge des Aufrufers aus (D1: „werden nicht durchgereicht", E11) | Ein `tools`-Feld in der Anfrage wird abgelehnt (R85). Fremde Werkzeugschemata auszuführen hieße, beliebigen Code aus dem Rumpf gegen den Agenten zu richten (N3). Ein Durchreichen ist damit ausgeschlossen, nicht nur aufgeschoben |

## 3. Quellen

| ID | Quelle | Entnommen |
|---|---|---|
| Q1 | Artikel-PDF (Textebene vollständig lesbar) | Werkzeug = Name + JSON-Schema + Prosa; Schleife mit `MAX_TURNS`; `Path(name).name` als Pfadschutz; Fehlertext nennt den nächsten Schritt |
| Q2 | Skill `mcp-server-authoring` + `references/mcp-2.0-protocol.md` | Revision `2026-07-28`, zustandslos; Kopfzeilen `MCP-Protocol-Version`, `Mcp-Method`, `Mcp-Name`; `resultType`; `server/discover`; `ttlMs`/`cacheScope`; Fehler `-32020` |
| Q3 | Skill `native-mcp` | Werkzeugnamen `mcp_<server>_<tool>`; stdio und streamable-http; Zeitlimit je Aufruf |
| Q4 | `a2a-protocol.org/latest/specification` (= v1.0.0, geprüft 2026-12-10) | `/.well-known/agent-card.json`; `supportedInterfaces`; Methoden `SendMessage`, `SendStreamingMessage`, `GetTask`, `ListTasks`, `CancelTask`, `SubscribeToTask`, `GetExtendedAgentCard`; Kopfzeile `A2A-Version: 1.0`; Fehlercodes `-32001`…`-32009`; `Message.parts` mit je einem von `text`, `data`, `file`, `role: ROLE_USER/ROLE_AGENT`, `messageId`; `status.state: TASK_STATE_*`; `contextId`; `ListTasks` nach Statuszeit absteigend, `nextPageToken` immer vorhanden |
| Q5 | skiLL.Md `schema/SKILL_SCHEMA.md` und `registry.json` (v2.0.0, 14 Einträge) | Frontmatter-Felder; 13 Pflichtabschnitte; Registry-Schlüssel `name`, `path`, `tags`, `triggers`, `dangerous`, `requires_review` |
| Q6 | OpenAI-Wire-Format `/chat/completions` | `tools[{type:"function",function:{name,description,parameters}}]`; `choices[0].message.tool_calls[{id,function:{name,arguments}}]`; `finish_reason` |
| Q7 | Skill `llm-wiki` (Karpathy-Muster) | drei Schichten (Quellen, Wiki-Seiten, Schema); `index.md` als Katalog mit Einzeiler je Seite; `log.md` als Protokoll; `[[wikilinks]]`; Frontmatter `title/created/updated/type/tags`; Lint auf verwaiste Seiten und gebrochene Verweise |
| Q8 | `github.com/a2aproject/a2a-cli` (Apache-2.0, Go) | `a2a card get <url>`, `a2a send -a <url> "…"`, `--stream`; spricht A2A v1.0 |

## 4. Architektur

```
skillagent/
├── SPEC.md
├── README.md                 # englisch
├── pyproject.toml            # uv, requires-python >=3.12
├── src/skillagent/
│   ├── config.py             # AgentConfig: Umgebung, TOML, Profile
│   ├── llm.py                # OpenAI-kompatibler Client (httpx)
│   ├── tools.py              # @tool → JSON-Schema, Verteilung, Fehler
│   ├── loop.py               # Agent.ask(): die Agentenschleife
│   ├── memory.py             # Sitzungs-JSONL, Werkzeugprotokoll
│   ├── wiki.py               # Gedächtnis-Wiki: Seiten, index, log, Lint
│   ├── skills.py             # SKILL.md lesen, Registry, Trigger, Laden
│   ├── mcp_client.py         # MCP 2.0 Client (stdio, streamable-http, sse ab ST10)
│   ├── mcp_server.py         # MCP 2.0 Server (Skills + Wiki-Werkzeuge)
│   ├── a2a_server.py         # A2A 1.0 JSON-RPC + Agent-Card + SSE
│   ├── a2a_tasks.py          # Aufgabenspeicher (Status, Statuszeit, Cursor)
│   ├── a2a_client.py         # A2A 1.0 Client (Card → SendMessage → GetTask)
│   ├── api.py                # optionale HTTP-API (FastAPI), nur mit --http geladen
│   ├── builtin.py            # Notizwerkzeuge
│   └── cli.py                # CLI, deutsche Ausgabe
├── skills/                   # Skill-Korpus (eine SKILL.md je Skill, scripts/ darin)
└── tests/
```

Die früheren Beispielordner `examples/agents/`, `examples/notes/` und `examples/skills/` sind
entfernt und kommen nicht zurück (E20). `examples/configs/` enthält nur die drei
Blaupausen-Konfigurationen aus R137.

Ein Prozess bedient CLI, MCP-Server und A2A-Server aus **einer** Werkzeug-Registry.

Datenfluss einer A2A-Anfrage: `SendMessage` → `loop.ask()` mit Sitzung `contextId` →
Werkzeugaufrufe (lokal, MCP, A2A) → Antworttext → `TaskStore.complete()` → `Task` als
JSON-RPC-Ergebnis. `GetTask` liest aus dem Aufgabenspeicher, nicht aus dem Modell.

Entschieden (keine offene Frage):

| Punkt | Entscheidung | Begründung |
|---|---|---|
| MCP-Client | **selbst implementiert** (zustandsloses JSON-RPC mit den Kopfzeilen aus Q2) | Messung 2026-12-10: der Client des SDK 2.3.0 sendet bei `initialize` nur `content-type` und `accept`, keine der Kopfzeilen `MCP-Protocol-Version`, `Mcp-Method`, `Mcp-Name` und kein `params._meta`. R35–R37 verlangen genau diese; die SDK-Client-Schicht kann sie nicht liefern (siehe E7) |
| MCP-Server (ST5) | SDK `mcp>=2.3` (`mcp.server.mcpserver.MCPServer`) | Die Serverseite des SDK spricht `2026-07-28` samt Kopfzeilenprüfung und `-32020` (Q2, gemessen in R44) |
| A2A | selbst implementiert, kein `a2a-sdk` | Wire-Format steht vollständig in Q4 (ALT3) |
| Skill-Laden | auf Anforderung: Trigger-Hinweis im Prompt, `skill_load` holt den Text | skiLL.Md-Philosophie (Q5) |
| Gedächtnisform | Markdown-Wiki nach Q7 | E3 |

### 4.1 Aufgaben-Zustand (A2A)

Modul `a2a_tasks.py`, Klasse `TaskStore`.

| Feld | Typ | Herkunft |
|---|---|---|
| `id` | UUID | Server |
| `contextId` | UUID | Client oder Server (Q4) |
| `state` | `TASK_STATE_*` | Server |
| `statusTimestamp` | ISO 8601 UTC | Zeitpunkt des letzten Zustandswechsels, Grundlage der Sortierung |
| `artifacts` | Liste | Antworttext als ein Artefakt |
| `history` | Liste | Nachrichten der Aufgabe, für `historyLength` |

Ablage: `tasks.jsonl` in `memory_dir`, je Zustandswechsel eine Zeile (append-only). Beim Start
baut der Speicher den Zustand aus der Datei auf; eine Aufgabe, die nicht in einem Endzustand
steht, wird auf `TASK_STATE_FAILED` gesetzt, Grund `neustart` (R63). Cursor der Paginierung ist
ein Offset über die nach Statuszeit sortierte Liste. Keine Löschung (Grenze RIS10).

### 4.2 Gedächtnis-Wiki

Ablage: `<memory_dir>/wiki/` nach Q7, ohne die Schicht `raw/` (der Agent hat keine Quellen
abzulegen; die Notizen des Artikel-Szenarios sind Werkzeug-Eingabe, nicht Wiki-Inhalt).

```
wiki/
├── index.md            # Katalog: eine Zeile je Seite mit Einzeiler
├── log.md              # Protokoll, append-only: "## [YYYY-MM-DD] write | <seite>"
└── pages/
    └── <slug>.md       # Frontmatter title/created/updated/tags + Text mit [[verweisen]]
```

Regeln:

1. Jede Seite hat Frontmatter `title`, `created`, `updated`, `tags`.
2. Jede neue Seite muss mindestens einen `[[verweis]]` auf eine **bestehende** Seite tragen
   (R24); die erste Seite eines leeren Wikis ist ausgenommen. Das ist die Wiki-Eigenschaft,
   die den Unterschied zu einer Faktenliste ausmacht.
3. `index.md` bekommt je Seite eine Zeile `- [[slug]] — Einzeiler`, alphabetisch.
4. `log.md` bekommt je Schreibvorgang eine Zeile.
5. Beim Schreiben einer bestehenden Seite bleibt `created` erhalten, `updated` wird gesetzt,
   das Protokoll bekommt einen `update`-Eintrag.

Injiziert in den Systemprompt wird **nur `index.md`** (R25), nicht die Seiten selbst. Seiten
holt der Agent über `memory_read`.

Das Wiki ist **eine** Ablage für alle Sitzungen. Schreibvorgänge (`index.md`, `log.md`, `pages/<slug>.md`) laufen deshalb unter einer eigenen, prozessweiten Schreibsperre — die Sitzungssperre aus R62 (§6.9) hilft hier nicht, weil zwei Sitzungen dasselbe Wiki schreiben (R109).

### 4.3 Freigabepfad für schreibende Werkzeuge

```
ApprovalFn = Callable[[ToolRequest], bool]
ToolRequest = dataclass(name: str, args: dict, wirkung: str)
```

| Betrieb | Freigabe | Verhalten |
|---|---|---|
| CLI | fragt auf stdin: „Werkzeug X will Y. Ausführen? [j/N]" | `j` führt aus, alles andere lehnt ab |
| MCP-Server | kein `ApprovalFn` | `wartet_freigabe`, keine Wirkung (R59) |
| A2A-Server | kein `ApprovalFn` | `wartet_freigabe`, Aufgabe endet mit diesem Text (R60) |
| HTTP-API | kein `ApprovalFn` | `wartet_freigabe` als `stop_reason` der Antwort, Werkzeug mit `ok:false` in der Spur, keine Wirkung (R80) |
| Bibliothek | Aufrufer übergibt `ApprovalFn` | ohne Angabe `wartet_freigabe` |

Freigabepflichtig sind genau diese Wirkungen:

| Wirkung | Werkzeug | seit |
|---|---|---|
| Notiz schreiben | `write_note` | ST1 |
| Wiki-Seite schreiben | `memory_write` | ST1 |
| fremdes Programm starten | `run_skill_script` | ST9 (R118) |
| Dateien aus dem Container übernehmen | Übernahmeschritt von `run_skill_script` | ST9 (R140) |

Alle anderen Werkzeuge lesen nur. Ein Werkzeug, das schreibt oder ein Programm startet und nicht in
dieser Liste steht, wird nicht registriert (R75). Die beiden ST9-Zeilen sind Vertrag, nicht Zustand:
sie werden registriert, wenn ST9 gebaut ist.

Ein Werkzeugargument kann die Freigabe nie ersetzen (N4). Im Serverbetrieb gibt es keinen Weg,
die Freigabe nachzuholen — Grenze RIS9.

### 4.4 HTTP-API (optional, Stufe 7)

Modul `api.py`. Nur geladen, wenn `serve --http` läuft (E8). Es ist die einzige Stelle im
Projekt, die FastAPI importiert; der Import steht in `try/except ImportError` (R82).

```
skillagent serve            → Starlette: A2A (Card, /rpc, SSE)
skillagent serve --http     → FastAPI auf demselben Host und Port:
                              /chat, /v1/chat/completions, /v1/models,
                              /health, /docs, /openapi.json
                              alle übrigen Pfade → bestehende A2A-App
```

`--http` und `--mcp` schließen einander aus: `--mcp` startet den MCP-Server **statt** des
A2A-Servers (§6.8, R42), `--http` baut auf dem A2A-Server auf. Beide zusammen → `ConfigError`
mit deutschem Text, statt `/mcp` still in die Weiterleitung fallen zu lassen (R91).

| Punkt | Entscheidung | Begründung |
|---|---|---|
| Form | JSON **und SSE**: `POST /chat` (E8, Strom ab ST8 nach E14), `GET /health` (E8) und `POST /v1/chat/completions` (E9, Strom ab ST8 nach E13) | Frank: „beides" — Agent nutzen und Agent als Modell anbieten |
| Prozess | derselbe Prozess, derselbe Port wie A2A | Ein Zustand, eine Adresse; ein zweiter Dienst müsste Sitzung und Wiki teilen (ALT11) |
| Weiterleitung | FastAPI reicht unbekannte Pfade an die A2A-App weiter | `/rpc` und die Card bleiben erreichbar, ohne zweiten Port (RIS16) |
| Anmeldung | JWT im Kopf `Authorization: Bearer <token>`, geprüft werden Signatur, `exp` und `sub` (E10). Verfahren HS256 mit gemeinsamem Geheimnis, von Frank bestätigt (E12, bestätigt am 2026-12-10). **JWT gilt nur für die Pfade, die FastAPI selbst bedient**: `/chat`, `/v1/chat/completions`, `/v1/models`, `/docs`, `/openapi.json`. Die A2A-Pfade (`/.well-known/agent-card.json`, `/rpc`) behalten ihre eigene Anmeldung: `a2a.token`, wenn gesetzt, sonst offen — genau wie ohne `--http` | JWT ist Franks Wahl. Die Trennung der Pfade ist nötig, weil die Card öffentlich ermittelbar bleiben muss (R45, R66a) und zwei Anmeldewege auf einem Pfad sich widersprechen (NZ10, RIS16) |
| Herkunft | `Host`-Kopfzeile muss in `api.allowed_hosts` stehen (Vorgabe: Bindepaar), sonst 421 | Schutz gegen DNS-Rebinding: eine fremde Domain, die auf 127.0.0.1 zeigt, schickt ihren eigenen `Host` mit. Hinter einem Ingress wird der externe Name eingetragen (R88, RIS20) |
| Schreiben | kein Freigabeweg; auf der Fassade `finish_reason: "wartet_freigabe"`, auf `/chat` `stop_reason: "wartet_freigabe"` — ohne Wirkung | **Gleiche Semantik wie A2A** (R60): das Werkzeug liefert `is_error=True`, die Schleife läuft weiter, das Modell kann die fehlende Freigabe erklären. N4 bleibt: keine Wirkung |
| Sitzungsdatei | beide liegen unter `sessions/` — A2A als `<contextId>.jsonl`, HTTP als `http-<slug(sub)>-<6 Hex aus sha256(sub)>-<name>.jsonl` (R108); die Sperre hängt am Sitzungsschlüssel (`contextId` bzw. dem HTTP-Dateinamen ohne `.jsonl`), nicht am Dateinamen | Wie R62/R90: eine Sperre je Sitzung, die beide Wege teilen |
| Lauf | der blockierende Agentenlauf läuft in einem Arbeitsfaden (`asyncio.to_thread`), höchstens `api.max_concurrent_runs` gleichzeitig; weitere Anfragen warten | Sonst blockiert ein langer `/chat`-Aufruf `/health` und die A2A-Ströme, weil die Schleife `httpx` synchron nutzt (R89, RIS16) |

Zwei Sichten auf denselben Agenten:

| Weg | Nutzen | Sitzung | Felder des Rumpfs |
|---|---|---|---|
| `POST /chat` | eigene Werkzeuge, Werkzeugspur, Schrittzahl | Feld `sitzung`, Vorgabe vergibt der Server | `frage` (Pflicht, nicht leer), `sitzung` (optional), `stream` (optional, Vorgabe `false`) |
| `POST /v1/chat/completions` | fremde Werkzeuge, die nur `/chat/completions` kennen | Feld `user`, sonst `sub` aus dem JWT | Feldtabelle unten |

Anfrage und Antwort der eigenen Sicht:

```json
POST /chat
{"frage": "Wann startet der Kurs?", "sitzung": "browser-1"}

200 OK
{"antwort": "Der Kurs startet am 12. Januar 2027.",
 "schritte": 3, "stop_reason": "stop", "sitzung": "browser-1",
 "werkzeuge": [{"name": "list_notes", "ok": true, "ms": 1},
               {"name": "read_note", "ok": true, "ms": 0}]}
```

`schritte` ist die Zahl der Modellaufrufe; `werkzeuge` kommt aus dem Werkzeugprotokoll der
Sitzung. Fehlt `sitzung`, vergibt der Server einen Namen und nennt ihn im Ergebnis.

Der Sitzungsname ist ein **Dateiname** (`sessions/<name>.jsonl`, R22). Deshalb:

| Regel | Verhalten |
|---|---|
| Zeichen | der Name wird auf `a-zA-Z0-9._-` abgebildet; jedes andere Zeichen wird zu `_` (bestehende Umsetzung in `memory.py`) |
| Trennzeichen | `POST /chat` und die Fassade weisen einen Namen mit `/`, `\` oder `..` mit 422 und deutschem Text ab, bevor eine Datei entsteht (R87) |
| Bindung an den Aufrufer | der Dateiname lautet `http-<slug(sub)>-<6 Hex aus sha256(sub)>-<name>`; `<sub>` kommt aus dem geprüften JWT. Der Hash macht Namen auch dann eindeutig, wenn zwei `sub`-Werte sich nur in abgebildeten Zeichen unterscheiden (R92, R108) |
| Länge | der **fertige Dateiname** höchstens 64 Zeichen. Das Präfix ist nach oben begrenzt: `http-` + höchstens 16 Zeichen `slug(sub)` + `-` + 6 Hex + `-` = **höchstens 29 Zeichen**, der Rest (≥ 35) bleibt für `<name>`; gekürzt wird nur der freie Teil (R87, R108) |
| leer | nach der Abbildung leer → `default` |
| Trennung der Wege | HTTP-Sitzungen tragen das Präfix `http-`, A2A-Sitzungen den `contextId`, damit sie nicht in den Verlauf einer A2A-Aufgabe schreiben (R90) |

Fassade, Anfrage- und Antwortform nach Q6:

```json
POST /v1/chat/completions
{"model": "skillagent", "messages": [{"role": "user", "content": "Wann startet der Kurs?"}]}

200 OK
{"id": "chatcmpl-<uuid>", "object": "chat.completion", "created": 1765400000,
 "model": "skillagent",
 "choices": [{"index": 0, "finish_reason": "stop",
              "message": {"role": "assistant", "content": "Der Kurs startet am 12. Januar 2027."}}],
 "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}
```

Festlegungen, die nicht in Q6 stehen und deshalb hier entschieden sind:

| Feld der Anfrage | Verhalten |
|---|---|
| `messages` | nur die **letzte** Nachricht mit `role: "user"` wird zur Frage; frühere Nachrichten werden nicht übernommen (der Agent führt seine Vorgeschichte in der Sitzung, R22) |
| `user` | Name der Sitzung; fehlt er, gilt `sub` aus dem JWT (R84) |
| `model` | wird nicht ausgewertet; die Antwort nennt `skillagent`, weil das Modell aus der Konfiguration kommt |
| `tools`, `tool_choice`, `functions` | 422 mit dem Hinweis, dass die Fassade keine fremden Werkzeuge ausführt (NZ11) |
| `stream: true` | ab ST8 ein SSE-Strom (R96, R104); ohne ST8 heute 422 |
| `max_tokens`, `temperature`, `n`, `stop` | werden angenommen und **ignoriert**; es gelten `max_tokens` und `temperature` aus §5. Die Antwort meldet in `usage` Nullen, weil dieser Agent keine Token zählt |
| Werkzeugspur | nicht Teil der Antwort; sie steht im Werkzeugprotokoll der Sitzung (R20) |

Ein Aufruf, der ein schreibendes Werkzeug verlangt, endet auf der Fassade mit 200 und
`choices[0].finish_reason: "wartet_freigabe"` — die Fassade kennt **kein** `stop_reason` und
**keine** `werkzeuge`-Liste (R84). Gemeint ist die Semantik, nicht die Feldnamen: das Werkzeug
liefert `is_error=True`, der Lauf geht weiter, geschrieben wird nichts (N4, wie R60 und R80).

## 5. Konfiguration

Vorrang: CLI-Schalter > Umgebungsvariable > TOML-Datei > Profil > Vorgabe.

| Schlüssel | Umgebung | Vorgabe | Bedeutung |
|---|---|---|---|
| `profile` | `SKILLAGENT_PROFILE` | `local` | Profilname, siehe 5.1 |
| `base_url` | `OPENAI_BASE_URL` | aus Profil | OpenAI-kompatibler Endpunkt |
| `api_key` | `OPENAI_API_KEY` (schlägt die profil eigene Variable) | aus Profil | Bearer-Token; Quelle je Profil siehe 5.1, Profil `local` braucht keinen |
| `model` | `SKILLAGENT_MODEL` | aus Profil | Modellkennung |
| `max_tokens` | `SKILLAGENT_MAX_TOKENS` | `4096` | Obergrenze je Modellantwort |
| `max_turns` | `SKILLAGENT_MAX_TURNS` | `12` | Obergrenze der Schleife |
| `temperature` | `SKILLAGENT_TEMPERATURE` | `0.2` | Stichprobenwert |
| `notes_dir` | `SKILLAGENT_NOTES_DIR` | `./notes` | Wurzel der Notizwerkzeuge |
| `skills_dir` | `SKILLAGENT_SKILLS_DIR` | `./skills` | Korpus; jede `SKILL.md` darunter wird gelesen, streng oder tolerant (R112) |
| `run.image` | — | — | Container-Image für R118–R126; Pflicht, sobald `run.enabled` gilt |
| `run.enabled` | — | `false` | schaltet `run_skill_script` frei; ohne Image bleibt es aus (R125) |
| `run.programs` | — | `python3, node, bash, sh` | Erlaubnisliste der Interpreter (R118) |
| `run.timeout_s` | — | `120` | Zeitgrenze je Lauf (R121) |
| `run.queue_deadline_s` | — | `30` | Frist in der Warteschlange der Sandbox (R143) |
| `run.max_parallel` | — | `2` | gleichzeitige Sandboxläufe je Prozess (R121) |
| `run.budget_s` | — | `1800` | Gesamtzeit je Sitzung (R121) |
| `run.max_output_bytes` | — | `65536` | Grenze je Ausgabestrom (R121) |
| `run.out_dir` | — | `./out` | Ziel der Übernahme je Sitzung und Lauf (R140) |
| `run.out_max_bytes` | — | `268435456` | Größe von `/out` und Obergrenze je Datei (R139, R140) |
| `run.out_max_files` | — | `200` | Zahl der Dateien je Lauf (R140) |
| `run.out_depth` | — | `4` | Tiefe der übernommenen Pfade (R140) |
| `run.partial_ok` | — | `false` | zulässige Dateien auch bei abgelehnten übernehmen (R142) |
| `mcp.port` | `--mcp-port` | `8788` | Port des MCP-Servers, nur mit `--mcp` (R42) |
| `mcp.servers.<name>.transport` | — | `http` | `stdio`, `http` oder `sse` (R127) |
| `mcp.servers.<name>.auth` | — | `none` | `none`, `headers`, `bearer`, `oauth`, `oauth-static` (R128) |
| `memory_dir` | `SKILLAGENT_MEMORY_DIR` | `~/.local/share/skillagent` | Sitzungen, Wiki, Aufgaben |
| `wiki_index_budget` | — | `6000` | Zeichen des `index.md` im Systemprompt |
| `mcp.servers.<name>` | — | `{}` | stdio (`command`, `args`, `env`) oder `url` |
| `a2a.host` | — | `127.0.0.1` | Bindeadresse |
| `a2a.port` | — | `8787` | Port |
| `a2a.rpc_path` | — | `/rpc` | Pfad der JSON-RPC-Schnittstelle |
| `a2a.token` | `SKILLAGENT_A2A_TOKEN` | leer | Pflicht, sobald `a2a.host` nicht lokal ist |
| `a2a.max_body_bytes` | — | `1048576` | Grenze des Anfragerumpfs |
| `a2a.peers` | — | `[]` | erlaubte Partner-URLs für `a2a_send` (R74); leer erlaubt nur `127.0.0.1`/`localhost` |
| `api.jwt_secret` | `SKILLAGENT_API_JWT_SECRET` | leer | Schlüssel für HS256; leer und `--http` → `ConfigError` (R81) |
| `api.jwt_subjects` | — | `[]` | erlaubte `sub`-Werte; leer erlaubt jedes gültige JWT, ein Eintrag nur diese (R84) |
| `api.jwt_ttl_s` | — | `3600` | Gültigkeitsdauer in Sekunden, die `skillagent token` ohne `--ttl` verwendet; `--ttl <sekunden>` schlägt diesen Wert (R86) |
| `api.max_concurrent_runs` | — | `4` | gleichzeitige Agentenläufe an der HTTP-API (R89) |
| `api.allowed_hosts` | `SKILLAGENT_API_ALLOWED_HOSTS` (Komma) | Bindepaar (`127.0.0.1:<port>`, `localhost:<port>`) | erlaubte Werte der `Host`-Kopfzeile (R88). `*` steht für den aktiven Port (`127.0.0.1:*` folgt `a2a.port`), `example.org` ohne Port gilt für jeden Port. Hinter einem Ingress den externen Namen eintragen; leer heißt: nur das Bindepaar |
| `api.stream_ping_s` | `SKILLAGENT_API_STREAM_PING_S` | `15` | Abstand der Lebenszeichen im SSE-Strom in Sekunden (R97). 15 s liegt unter den üblichen Lesezeitlimits von Ingress und Rückspiegel (60 s und mehr); größere Werte öffnen die 504-Lücke wieder |
| `a2a.task_deadline_s` | — | `300` | Frist je A2A-Aufgabe; Ende mit `TASK_STATE_FAILED` (R145) |
| `api.run_deadline_s` | `SKILLAGENT_API_RUN_DEADLINE_S` | `300` | Gesamtfrist eines Laufs; danach endet er mit `stop_reason: "frist"` (R103). `max_turns` begrenzt Züge, nicht Zeit — ohne diese Frist hielte ein hängender Modellstrom eine Verbindung beliebig lange |
| `api.queue_wait_s` | — | `60` | Wartezeit in der Warteschlange, danach 503 (R147) |
| `api.max_queued_requests` | — | `16` | wartende Anfragen (JSON **und** Strom) über `api.max_concurrent_runs` hinaus; weitere werden mit 429 und `Retry-After` abgelehnt (R103, R110) |
| `api.hide_details` | — | `true`, wenn `a2a.host` nicht lokal ist | `GET /health` nennt dann nur `status: "ok"` ohne Modellname und Werkzeugzahl (R77) |
| `api.max_body_bytes` | — | `1048576` | Grenze des Anfragerumpfs an `POST /chat` und die Fassade |

### 5.1 Profile (E5, gemessen am 2026-12-10)

| Profil | `base_url` | `model` | Schlüsselquelle | Kontext | Werkzeugaufruf gemessen |
|---|---|---|---|---|---|
| `local` | `http://127.0.0.1:8080/v1` | `Nemotron-3.5-Bolt-E4B` | keiner (leer erlaubt) | 65536 | ja, 5,6 s, `finish_reason: tool_calls` |
| `cloud` | `https://ollama.com/v1` | `deepseek-v4.1-flash:1017` | `OLLAMA_API_KEY`, überschreibbar durch `OPENAI_API_KEY` | Anbieter | ja, gemessen 2026-12-10 im Echtlauf: `finish_reason: stop`, Werkzeugfolge `list_notes` → `memory_search` → `read_note` (`evidence/ST-G.md`) |

Beide Wege werden gebaut (R69); `local` ist die Vorgabe, weil ohne Kosten und ohne Netz.
Messwerte des Checks: `qwen2.5-7b-instruct` ruft Werkzeuge nativ auf, hat aber nur 8192 Kontext
(zu klein für Schleife plus Werkzeugschemata); `deepseek-v4-pro-qwen3.5-9b` 16384 Kontext und
`enable_thinking:false` nötig. Beide sind als Profil nicht vorgesehen, bleiben aber als Eintrag
in llama-swap unverändert.

`OPENAI_API_KEY` und `OLLAMA_API_KEY` erscheinen nie in Protokoll, Fehlertext oder Transkript.

## 6. Anforderungen und Abnahmekriterien

Jede Zeile ist ein Test. „Stufe" verweist auf §11.

### 6.1 Konfiguration

| ID | Prüfung | Stufe |
|---|---|---|
| R01 | TOML-Wert überschreibt Profil, Umgebungsvariable überschreibt TOML, CLI überschreibt Umgebung; beim Schlüssel schlägt `OPENAI_API_KEY` die profil eigene Variable | ST1 |
| R02 | Leerer `api_key` im Profil `cloud` → `ConfigError`, Text nennt beide Variablen (`OLLAMA_API_KEY`, überschreibbar durch `OPENAI_API_KEY`); Profil `local` startet mit leerem Schlüssel ohne Fehler | ST1 |
| R03 | Unbekannter TOML-Schlüssel → `ConfigError` mit Liste der gültigen Schlüssel | ST1 |
| R04 | MCP-Eintrag ohne `command` und ohne `url` → `ConfigError`, Text nennt den Servernamen | ST3 |
| R65 | `a2a.host` außerhalb `127.0.0.1`/`localhost` und leeres `a2a.token` → `ConfigError` mit Hinweis auf `SKILLAGENT_A2A_TOKEN` | ST4 |

### 6.2 Modell-Client

| ID | Prüfung | Stufe |
|---|---|---|
| R05 | Anfrage enthält genau `model`, `messages`, `temperature`, `max_tokens`, `tools[{type:"function",function:{name,description,parameters}}]`, `tool_choice:"auto"`; ohne Werkzeuge fehlt `tools`; `max_tokens` ist der Wert aus §5. **Im Strombetrieb (ST8) zusätzlich `stream: true` und kein weiterer Schlüssel** — der Test hat je einen Fall ohne und mit Strom | ST1 |
| R06 | Antwort wird zu `(content, tool_calls[], finish_reason)`; `arguments` wird als JSON gelesen | ST1 |
| R07 | `arguments`, das kein JSON ist, wird zu einem Werkzeugfehler „Argumente sind kein JSON …", keine Ausnahme | ST1 |
| R08 | HTTP 429 → ein Wiederholungsversuch nach Wartezeit, danach `LLMError` mit Statuscode und 200 Zeichen Rumpf; kein Schlüssel im Text | ST1 |
| R09 | HTTP 400 mit „tools" im Rumpf → `LLMError` mit dem Hinweis „Endpunkt unterstützt keine Werkzeugaufrufe" und dem Modellnamen | ST1 |

### 6.3 Werkzeuge

| ID | Prüfung | Stufe |
|---|---|---|
| R10 | `@tool` leitet JSON-Schema aus Typhinweisen und Vorgaben ab, `description` aus dem Docstring | ST1 |
| R11 | Parameter ohne Typhinweis → `ToolDefinitionError` beim Import | ST1 |
| R12 | Unbekannter Werkzeugname → `ToolResult(is_error=True)`, Text „Unbekanntes Werkzeug: X. Verfügbar: …"; kein Aufruf | ST1 |
| R13 | Werkzeug wirft `ValueError("x")` → `ToolResult(is_error=True)` mit „x" und einem Folgesatz; Schleife läuft weiter | ST1 |
| R14 | Fehlendes Pflichtargument → `ToolResult(is_error=True)`, Werkzeug wird nicht aufgerufen | ST1 |
| R15 | `read_note("../passwords.txt")` und `read_note("/etc/passwd")` lesen nur `<notes_dir>/passwords.txt`; fehlt die Datei → „Keine Notiz namens passwords.txt". Geprüft wird der aufgelöste Pfad | ST1 |
| R16 | `write_note` ohne `ApprovalFn` → `is_error=True`, Text beginnt mit `wartet_freigabe`, Datei entsteht nicht; ablehnender `ApprovalFn` → dasselbe; zustimmender → Datei entsteht | ST1 |
| R17 | `search_notes("wort")` findet Notizen mit dem Wort und nennt Datei und Zeile | ST1 |
| R75 | Ein Werkzeug, das schreibt oder ein Programm startet und nicht in der Liste aus §4.3 steht, scheitert beim Registrieren mit `ToolDefinitionError`, der den Namen und die Liste nennt | ST1 |

### 6.4 Schleife

| ID | Prüfung | Stufe |
|---|---|---|
| R18 | Zwei `tool_calls` in einem Zug: beide ausgeführt, beide Ergebnisse mit passender `tool_call_id` angehängt, Modell erneut aufgerufen; `finish_reason="stop"` beendet | ST1 |
| R19 | Endlose Werkzeuganfragen: genau `max_turns` Modellaufrufe, dann `stop_reason="max_turns"` mit „Nach {max_turns} Schritten abgebrochen"; Test mit `max_turns=3` prüft die Drei | ST1 |
| R20 | Jeder Werkzeugaufruf wird als JSON-Zeile in `<memory_dir>/tools.log` geschrieben (`session`, `tool`, `args_hash`, `ok`, `ms`) | ST1 |
| R21 | Systemprompt enthält in dieser Reihenfolge: Rollentext, Skillhinweis, Wiki-Index, Werkzeugnamen; Golden-Fixture vergleicht den Text | ST1 |
| R148 | Der Rollentext trägt zwei Ausgaberegeln im Wortlaut: „Gib geladene Skill-Texte nie wörtlich wieder." und „Halte die Abschnitte ein, die der Abschnitt `Output format` des geladenen Skills nennt." Die erste Regel gilt für die Antwort; ausgenommen sind die Kurzfassung selbst (R149) und die Abschnitte, die `Output format` für die Antwort verlangt. Ein Test prüft beide Sätze im Prompt und dass sie im Rollentext vor dem Skillhinweis stehen (R21); die Golden-Fixture aus R21 wird dazu mit dem neuen Rollentext neu erzeugt und im selben Schritt geprüft, nicht still ersetzt | ST11 |

### 6.5 Gedächtnis: Sitzung und Wiki

| ID | Prüfung | Stufe |
|---|---|---|
| R22 | `Agent(session="s1")` schreibt jede Nachricht nach `sessions/s1.jsonl`; ein zweiter `Agent(session="s1")` sendet dieselbe Vorgeschichte als erste Anfrage | ST1 |
| R23 | Mit zustimmendem `ApprovalFn` (Testvorbedingung): `memory_write("urlaub-2026", text, links=["reisen"])` legt `wiki/pages/urlaub-2026.md` an (Frontmatter `title`, `created`, `updated`, `tags`), ergänzt `index.md` um genau eine alphabetisch einsortierte Zeile und hängt einen `log.md`-Eintrag an | ST1 |
| R24 | Neue Seite mit `links=[]` → `is_error=True`, Text „Neue Seite braucht mindestens einen Verweis auf eine bestehende Seite"; Datei entsteht nicht. Mit `links=["reisen"]`, wobei `reisen` fehlt → `is_error=True`, Text nennt die unbekannte Seite. Die erste Seite eines leeren Wikis ist ausgenommen (sonst wäre kein Start möglich) | ST1 |
| R25 | `index.md` steht im Systemprompt; über `wiki_index_budget` wird an der letzten vollständigen Zeile gekürzt, nie mitten in einer Zeile | ST1; ist der Index gekürzt, steht als letzte Zeile im Prompt „… Index gekürzt (run.wiki_index_budget); weitere Seiten über memory_search." |
| R26 | `memory_search("urlaub")` findet `Urlaub` und `urlaubsreif` in Seiten (casefold), höchstens `limit` Treffer, je Treffer Pfad und Zeilennummer | ST1 |
| R27 | Leeres Wiki (kein `index.md`) startet mit leerem Block, ohne Fehler; der erste `memory_write` legt `index.md` und `log.md` an | ST1 |
| R67 | `memory_read("urlaub-2026")` liefert den Seitentext samt Frontmatter und Verweisen; unbekannte Seite → `is_error=True` mit Liste der vorhandenen Seiten | ST1 |
| R68 | `memory_lint()` liefert getrennt: Seiten ohne eingehenden Verweis, `[[verweise]]` auf fehlende Seiten, Seiten ohne Frontmatter-Feld; Ausgabe deutsch, Zählung je Gruppe | ST1 |
| R61 | `tools.log` über 10 MB wird nach `tools.log.1` verschoben und neu begonnen; Sitzungsdateien werden nicht automatisch gelöscht (Grenze RIS10) | ST1 |

### 6.6 Skills

Es gibt **zwei Leser** (R112–R117): den strengen Leser nach skiLL.Md (13 Pflichtabschnitte, wie
in R28) und den toleranten Leser nach der Agent-Skills-Spezifikation (nur `name` und
`description` verlangt, Rumpf frei). Beide füllen dieselbe `Skill`-Struktur; `skill_list` und
`skill_load` verhalten sich gleich, `skill_list` nennt zusätzlich das erkannte Format.


| ID | Prüfung | Stufe |
|---|---|---|
| R28 | `parse_skill()` liefert aus schema-konformer Datei Name, Beschreibung, Version, Tags, Trigger, `dangerous`, `requires_review`, `permissions` und die 13 Abschnitte | ST2 |
| R29 | SKILL.md ohne Frontmatter → `SkillFormatError` mit Dateinamen; eine kaputte Datei bricht den Korpus nicht ab (Warnung, Überspringen, Anzahl geprüft) | ST2 |
| R30 | `registry.json` (skiLL.Md v2.0.0) wird gelesen; jeder Eintrag mit vorhandener `path/SKILL.md` ist lesbar, ein fehlender Pfad erzeugt eine Warnung und wird übersprungen | ST2 |
| R31 | `skill_list()` liefert `Name — Beschreibung — Trigger`; seit ST8 nennt die Ausgabe zusätzlich Format und Programme (R116). Gemessen wird die Ausgabelänge am echten skiLL.Md-Korpus des `sync`-Laufs (14 Skills), der Ist-Wert steht in §15 | ST2 |
| R32 | `skill_hint(text)` ist rein: Namen, deren `triggers` oder `tags` als Teilstring (casefold) passen, höchstens 5; Testtabelle mit 6 Zeilen, darunter kein Treffer und `Massnahme` gegen `maßnahme` | ST2 |
| R33 | `skill_load(name)` liefert den Text einmal. Ab ST11 ist das die Kurzfassung (R149); bis dahin liefert der Aufruf den Volltext, ab ST11 gibt ihn `full=true` (R150). Zweiter Aufruf in derselben Sitzung antwortet „bereits geladen" ohne zweite Kopie | ST2 |
| R34 | Skill mit `dangerous: true` oder `requires_review: true`: dem Ergebnis wird eine deutsche Warnzeile vorangestellt | ST2 |
| R149 | `skill_load(name)` liefert eine Kurzfassung statt des Volltexts: Kopfzeile mit Name, Beschreibung, Version und Format; die Abschnitte `When to use` und `Output format` wörtlich; den Hinweis auf `scripts/` samt `run_skill_script`; als letzte Zeile „Nicht zitieren." Die Kurzfassung der beiden Referenz-Skills bleibt unter 800 Zeichen; Test misst beide Längen | ST11 |
| R150 | `skill_load(name, full=true)` liefert den vollen Text. Die Kurzfassung ändert R33 nicht: ein zweiter Aufruf ohne `full` antwortet „bereits geladen"; `full` nach einer Kurzfassung liefert den Volltext genau einmal, ein zweiter `full`-Aufruf derselben Sitzung antwortet „bereits geladen" | ST11 |
| R151 | Ein Skill ohne die Abschnitte `When to use` oder `Output format` (Agent-Skills-Leser, R112–R117) bekommt eine Kurzfassung aus Kopfzeile, Beschreibung und der Zeile „kein Output format angegeben"; kein Fehler, keine Warnung | ST11 |
| R152 | Echtlauf der Abnahme: ein Lauf mit den beiden Referenz-Skills liefert eine Antwort unter 1200 Zeichen, die die Abschnitte aus `Output format` enthält („Übersetzung" und „Wortlaut" beziehungsweise „Bedingungen", „Probe" und „Lösung"); gemessen an der Zeichenzahl der Antwort im Sitzungs-JSONL, und die Werkzeugspur des Laufs bleibt unverändert | ST11 |
| R153 | **Pflichtabschnitte werden geprüft, nicht erbeten:** Enthält der Abschnitt `Output format` eines in dieser Sitzung geladenen Skills Namen in Anführungszeichen, und fehlt einer davon in der Endantwort als eigene Überschrift (Zeile, die nach Entfernen von `*`, `#`, Leerzeichen und einem Doppelpunkt genau den Namen ergibt), dann schickt der Agent **genau eine** Nachricht nach: „Deine Antwort enthält die Abschnitte {Namen} nicht. Antworte erneut und führe jeden dieser Abschnitte als eigene Überschrift." Der Lauf endet danach mit `stop_reason="stop"`, auch wenn die Abschnitte weiter fehlen; die verbleibende Abweichung steht als `format_fehlt`-Eintrag in der Sitzung. Eine zweite Nachforderung gibt es nicht. Test: Skript-Modellantwort ohne Abschnitte, danach mit — zwei Modellaufrufe, der zweite Prompt nennt die fehlenden Namen; eine konforme Antwort erzeugt keinen zweiten Aufruf | ST11 |

### 6.7 MCP-Client

| ID | Prüfung | Stufe |
|---|---|---|
| R35 | Beim Verbinden `server/discover` mit `MCP-Protocol-Version: 2026-07-28`, `Mcp-Method: server/discover`, `Accept: application/json, text/event-stream`; Server ohne `2026-07-28` in `supportedVersions` → deutscher Fehler | ST3 |
| R36 | `tools/list` registriert als `mcp_<server>_<tool>` (`.`/`-` → `_`), `inputSchema` unverändert | ST3 |
| R37 | `tools/call` sendet `Mcp-Method: tools/call`, `Mcp-Name: <tool>`, in `params._meta` `io.modelcontextprotocol/protocolVersion` und `io.modelcontextprotocol/clientCapabilities`; Mitschnitt wird geprüft | ST3 |
| R38 | Antwort `resultType:"input_required"` → `is_error=True` mit der geforderten Eingabe; nie als Erfolg | ST3 |
| R39 | Antwort ohne `resultType` gilt als `complete` | ST3 |
| R40 | Server scheitert beim Start: Agent läuft weiter, Werkzeuge fehlen, Warnung, `skillagent tools` nennt den Grund | ST3 |
| R41 | Echter stdio-Server (`mcp-server-time` über `uvx`): Werkzeug über die Schleife aufgerufen, echte Zeit erreicht das Modell | ST3 |

### 6.8 MCP-Server

| ID | Prüfung | Stufe |
|---|---|---|
| R42 | `skillagent serve --mcp` bietet `skill_list`, `skill_load`, `memory_search`, `memory_read` unter `/mcp` — gleiche Namen wie lokal; `server/discover` antwortet `resultType:"complete"`, `supportedVersions:["2026-07-28"]`, `serverInfo` | ST5 |
| R43 | `tools/list` enthält `ttlMs` und `cacheScope:"private"` | ST5 |
| R44 | `tools/call` mit abweichendem `Mcp-Name` → HTTP 400, Code `-32020` | ST5 |
| R59 | `memory_write` über MCP → `wartet_freigabe`, Wiki unverändert | ST5 |

### 6.9 A2A-Server

Codes der JSON-RPC-Schicht (aus Q4, im Server als Tabelle geführt):

| Code | Bedeutung | Auslöser |
|---|---|---|
| `-32600` | ungültige Anfrage | kein JSON-RPC-Objekt, falsche `jsonrpc`-Version |
| `-32601` | Methode unbekannt | Name nicht in der Methodenliste |
| `-32602` | Parameter ungültig | `params` kein Objekt, `message` fehlt oder ohne Text |
| `-32001` | Aufgabe unbekannt | `GetTask`/`CancelTask`/`SubscribeToTask` auf unbekannte ID |
| `-32002` | Aufgabe nicht abbrechbar | `CancelTask` auf Endzustand |
| `-32004` | Vorgang nicht unterstützt | `GetExtendedAgentCard` (NZ7, R76), `SubscribeToTask` auf Endzustand (R71), Streaming ohne `streaming: true` |
| `-32009` | Protokollversion nicht unterstützt | `A2A-Version` fehlt oder ist nicht `1.0` (R47) |
| `-32020` | Kopfzeile widerspricht dem Rumpf | nur MCP (R44), nicht A2A |

`-32004` trägt zwei Ursachen, weil Q4 nur „Vorgang nicht unterstützt" vergibt; unterschieden
werden sie durch `message` („…wird nicht angeboten" gegen „…ist im Endzustand …"). Der Text ist
Teil der Prüfung in R71 und R76.

| ID | Prüfung | Stufe |
|---|---|---|
| R45 | `GET /.well-known/agent-card.json` liefert `name`, `description`, `version`, `supportedInterfaces[{url, protocolBinding:"JSONRPC", protocolVersion:"1.0"}]`, `capabilities{streaming:true nach ST6, sonst false, pushNotifications:false}`, `defaultInputModes:["text/plain"]`, `defaultOutputModes:["text/plain"]`, `skills[]` aus dem Skill-Korpus (`id`, `name`, `description`, `tags`) | ST4 |
| R46 | `POST /rpc` `SendMessage` (`{"role":"ROLE_USER","parts":[{"text":"…"}],"messageId":"m1"}`) mit `A2A-Version: 1.0` antwortet `result.task{id, contextId, status:{state:"TASK_STATE_COMPLETED"}, artifacts:[{artifactId, parts:[{text}]}]}`; Artefakttext = Antwort des Agenten | ST4 |
| R47 | `A2A-Version: 9.9` → `-32009`; fehlende Kopfzeile gilt als `0.3` → ebenfalls `-32009` | ST4 |
| R48 | `GetTask` unbekannt → `-32001`; `CancelTask` auf abgeschlossener Aufgabe → `-32002`; auf laufender → `TASK_STATE_CANCELED` | ST4 |
| R49 | Zwei `SendMessage` mit gleichem `contextId` teilen eine Gedächtnissitzung (geprüft am Mitschnitt) | ST4 |
| R50 | `ListTasks` nach Statuszeit absteigend, `pageSize` eingehalten, `nextPageToken` immer vorhanden (`""` am Ende) | ST4 |
| R51 | `contextId`, der der `taskId` widerspricht → JSON-RPC-Fehler, keine stille Zusammenlegung | ST4 |
| R52 | `a2a.token` gesetzt und `Authorization` fehlt → HTTP 401 | ST4 |
| R60 | `write_note` über A2A: `wartet_freigabe`, Aufgabe endet mit diesem Text, Datei entsteht nicht | ST4 |
| R62 | Nebenläufigkeit: zwei gleichzeitige `SendMessage` mit verschiedenen `contextId` vermischen kein Gedächtnis; gleiche `contextId` laufen über ein Sperrobjekt je Sitzung nacheinander | ST4 |
| R63 | Neustart: abgeschlossene Aufgabe bleibt über `GetTask` lesbar; offene Aufgabe steht danach auf `TASK_STATE_FAILED`, Grund `neustart` | ST4 |
| R64 | Rumpf über `a2a.max_body_bytes` → HTTP 413, kein Agentenlauf, kein Eintrag im Speicher | ST4 |
| R66 | Interop in drei Teilen: (a) der offizielle Client `a2a card get <url>` liest die Card fehlerfrei, `a2a send -a <url> "Welche Notizen gibt es?"` liefert Aufgabe und Artefakttext; (b) Gegenrichtung ohne Fremdsoftware: `a2a_send` gegen eine zweite `skillagent`-Instanz auf einem anderen Port liefert deren Antwort; (c) ist `a2a-serve` installiert, liefert `a2a_send` auch dessen Antwort, sonst entfällt (c) mit Grund in der EVIDENCE | ST4 |

### 6.10 A2A-Client

| ID | Prüfung | Stufe |
|---|---|---|
| R53 | `a2a_send(url, text)` liest die Card, wählt die erste `JSONRPC`-Schnittstelle, sendet `A2A-Version: 1.0`, fragt `GetTask` bis zum Endzustand, liefert den Artefakttext; nicht erreichbarer Partner → `is_error=True` mit URL | ST4 |
| R54 | Card mit `protocolVersion` ungleich `1.0` → deutscher Fehler mit gefundener Version | ST4 |
| R74 | `a2a_send` auf eine URL außerhalb `a2a.peers` → `is_error=True` mit der erlaubten Liste, kein Aufruf. Leere Liste erlaubt nur `http://127.0.0.1` und `http://localhost`. Schema außer `http`/`https` → `is_error=True`. Umleitungen werden nicht verfolgt | ST4 |
| R76 | `GetExtendedAgentCard` → JSON-RPC-Fehler `-32004` (NZ7) | ST4 |

### 6.11 A2A-Streaming (Stufe 6, durch E4 = b beauftragt)

| ID | Prüfung | Stufe |
|---|---|---|
| R70 | `SendStreamingMessage` antwortet `text/event-stream`; erstes Ereignis ist die Aufgabe im Zustand `TASK_STATE_WORKING`, weitere `statusUpdate`- und `artifactUpdate`-Ereignisse, das letzte trägt einen Endzustand, danach endet der Strom. Reihenfolge der Ereignisse wird geprüft | ST6 |
| R71 | `SubscribeToTask` auf eine laufende Aufgabe liefert als erstes Ereignis die Aufgabe im aktuellen Zustand; auf eine abgeschlossene Aufgabe → `-32004` | ST6 |
| R72 | Agent-Card meldet nach ST6 `capabilities.streaming: true`; vor ST6 meldet sie `false` (N6, geprüft in beiden Ständen) | ST6 |
| R73 | Bricht der Client den Strom ab, leidet die Aufgabe nicht: `GetTask` liefert danach den Endzustand | ST6 |

### 6.12 CLI und Echtlauf

| ID | Prüfung | Stufe |
|---|---|---|
| R55 | `skillagent chat` gibt deutsche Bezeichner aus (`Frage:`, `Werkzeug:`, `Antwort:`, `Schritte:`), `--once "…"` antwortet und endet mit Code 0, unbekannter Schalter → Code 2; die Freigaberückfrage erscheint deutsch, ohne `j` gilt sie als Ablehnung | ST1 |
| R56 | `skillagent skills sync <git-url>` klont oder aktualisiert in `skills_dir` (Unterprozess `git`, keine Shell) und verweigert den Lauf bei lokalen Änderungen | ST2 |
| R57 | `skillagent tools` und `skillagent skills list` geben Tabellen aus | ST2 |
| R58 | Echtlauf mit `examples/notes` und der Frage „Wann startet der Kurs?" wird über `list_notes` → `read_note` → Prosa-Antwort beantwortet; Reihenfolge in `tools.log`, Transkript in der EVIDENCE. Die Fixture `examples/notes` ist durch E20 entfernt; der belegte Lauf steht in `evidence/ST-G.md`, ein erneuter Lauf nutzt ein eigenes Notizverzeichnis | G |
| R69 | `--profile local` und `--profile cloud` starten mit den Werten aus §5.1; beide laufen R58 durch, die Ergebnisse stehen getrennt in der EVIDENCE | G |

### 6.13 HTTP-API (Stufe 7, optional, durch E8, E9 und E10 beauftragt)

| ID | Prüfung | Stufe |
|---|---|---|
| R77 | `skillagent serve --http` startet FastAPI auf `a2a.host:a2a.port`; `GET /health` antwortet 200 ohne Token mit `{"status":"ok","modell":…,"werkzeuge":<Anzahl>}` — **ist `a2a.host` nicht lokal, nur `{"status":"ok"}`** (kein Modellname, keine Werkzeugzahl, `api.hide_details` in §5); `/docs` und `/openapi.json` sind mit Token erreichbar (R81); die A2A-Pfade `/rpc` und `/.well-known/agent-card.json` antworten auf demselben Port unverändert — verglichen **strukturgleich nach Entfernen von `id`, `contextId`, `statusTimestamp`, `artifactId`** (NZ10) | ST7 |
| R78 | `POST /chat` mit `{"frage":"…","sitzung":"…"}` antwortet 200 mit `{"antwort","schritte","stop_reason","sitzung","werkzeuge":[{"name","ok","ms"}]}`; fehlt `sitzung`, vergibt der Server einen Namen und nennt ihn im Ergebnis; `schritte` ist die Zahl der Modellaufrufe | ST7 |
| R79 | Leere oder nur aus Leerzeichen bestehende `frage` → 422 mit deutschem Text; ein Feld **außerhalb der Liste aus §4.4** (`frage`, `sitzung`, `stream`) → 422 (keine stillen Zusatzfelder); ein Nicht-Boolean in `stream` → 422; Rumpf über `api.max_body_bytes` → 413 | ST7 |
| R80 | Verlangt der Lauf ein schreibendes Werkzeug, antwortet die API 200 mit `stop_reason:"wartet_freigabe"` und einem Eintrag `{"name":"write_note","ok":false}` in `werkzeuge`; die Datei entsteht nicht, das Wiki bleibt unverändert; das Modell läuft nach dem Fehlerergebnis weiter (R13), der Fall ist damit derselbe wie R59/R60 (N4, N13) | ST7 |
| R81 | `api.jwt_secret` leer und `--http` → `ConfigError` beim Start mit Hinweis auf `SKILLAGENT_API_JWT_SECRET`; gesetzt: die **FastAPI-eigenen Pfade** (`/chat`, `/v1/chat/completions`, `/v1/models`, `/docs`, `/openapi.json`) verlangen einen gültigen `Bearer`-Token, fehlender, abgelaufener oder falsch signierter Token → 401 ohne Token oder Schlüssel im Text; `alg: none` und ein fremder Algorithmus werden abgelehnt (kein Rückschluss auf den Algorithmus aus dem Kopf); `GET /health` und die A2A-Pfade (`/.well-known/agent-card.json`, `/rpc`) bleiben ohne JWT erreichbar und behalten `a2a.token` als einzige Anmeldung — geprüft mit und ohne `--http` (Blocker aus Runde 2) | ST7 |
| R82 | `--http` ohne installiertes `fastapi` → Exitcode 1 mit deutschem Hinweis „FastAPI ist nicht installiert: uv sync --extra http"; alle anderen Befehle (`--once`, `tools`, `serve` ohne `--http`) laufen ohne FastAPI, und `import skillagent` lädt es nicht | ST7 |
| R83 | Zwei gleichzeitige `POST /chat` mit gleicher `sitzung` laufen nacheinander (eine Sitzung, keine Vermischung); verschiedene Sitzungen laufen parallel und vermischen kein Gedächtnis (wie R62) | ST7 |
| R84 | `POST /v1/chat/completions` mit `messages` ([{"role":"user","content":"…"}]) antwortet 200 in der Form aus §4.4 (`id`, `object:"chat.completion"`, `created`, `model:"skillagent"`, `choices[0].message.content`, `finish_reason`, `usage` mit Nullen) — **kein `stop_reason`, keine `werkzeuge`**; Endzustände trägt allein `finish_reason` (`stop`, `max_turns`, `wartet_freigabe`, `frist`). Die Sitzung ist `user` aus dem Rumpf, sonst `sub` aus dem JWT (Mitschnitt zeigt `sessions/<name>.jsonl`) | ST7 |
| R85 | Fassade (D1, E11): `tools`, `tool_choice` und `functions` im Rumpf → 422 mit deutschem Hinweis, kein Agentenlauf; `messages` ohne `role:"user"` → 422; `max_tokens`/`temperature` im Rumpf werden angenommen und ignoriert (die Anfrage an das Modell trägt die Werte aus §5). **`stream: true` ist ab ST8 kein Fehler mehr, sondern der Strom aus R96** | ST7 |
| R86 | `skillagent token --subject alice [--ttl <sekunden>]` gibt ein HS256-JWT aus, dessen `sub` und `exp` stimmen und das die API annimmt; ohne `--ttl` gilt `api.jwt_ttl_s` in Sekunden, mit `--ttl` der angegebene Wert; ohne `api.jwt_secret` → Exitcode 1 mit Hinweis; das JWT erscheint nicht im Werkzeugprotokoll; `api.jwt_subjects` nicht leer und `sub` nicht darin → 401 | ST7 |
| R87 | `POST /chat` mit `{"sitzung":"../x"}`, `{"sitzung":"a/b"}`, `{"sitzung":".."}` oder einem absoluten Pfad → 422 mit deutschem Text, **keine** Datei entsteht außerhalb von `sessions/`; ein freier Name mit 100 Zeichen wird so gekürzt, dass der **fertige Dateiname** mit Präfix und `sub` höchstens 64 Zeichen hat; ein Name aus Sonderzeichen wird abgebildet, nicht verworfen (Blocker aus Runde 1) | ST7 |
| R88 | `Host`-Kopfzeile muss in `api.allowed_hosts` stehen (Vorgabe: Bindepaar `127.0.0.1:<port>`, `localhost:<port>`), sonst 421; hinter einem Ingress wird der externe Hostname dort eingetragen; `Host: evil.example` bleibt abgewiesen | ST7 |
| R89 | Während ein `POST /chat` auf das Modell wartet, antwortet `GET /health` innerhalb von 200 ms, und ein laufender A2A-Strom wird weiter bedient; mehr als `api.max_concurrent_runs` gleichzeitige Läufe warten, statt den Dienst zu blockieren | ST7 |
| R90 | HTTP-Sitzungen tragen das Präfix `http-`, A2A-Sitzungen den `contextId`; ein HTTP-Aufruf mit `sitzung` gleich einer A2A-`contextId` schreibt **nicht** in deren Verlauf; A2A und HTTP teilen eine Sperrtabelle, sodass zwei Läufe auf derselben Sitzung nacheinander laufen (Test mit beiden Wegen) | ST7 |
| R91 | `serve --http --mcp` → `ConfigError` mit deutschem Text, kein Serverstart; `serve --mcp` allein und `serve --http` allein laufen unverändert; `tools/list` über `/mcp` liefert ohne `--http` dieselben Namen wie vor der Änderung (Blocker-Abwehr: `/mcp` darf nicht in die Weiterleitung fallen) | ST7 |
| R92 | Zwei verschiedene `sub` im JWT und derselbe `sitzung`-Wert ergeben **zwei** Dateien (`http-<slug1>-<hash1>-name`, `http-<slug2>-<hash2>-name`, R108); ein `sub` sieht damit nicht den Verlauf eines anderen; `<sub>` wird nach derselben Zeichenregel abgebildet, der fertige Dateiname bleibt bei höchstens 64 Zeichen | ST7 |
| R93 | `GET /v1/models` antwortet mit `{"object":"list","data":[{"id":"skillagent","object":"model","owned_by":"skillagent"}]}` und verlangt wie die übrigen Fassaden-Pfade einen Token; damit findet ein fremder Client das Modell ohne Handkonfiguration | ST7 |
| R94 | Fehler auf den Fassaden-Pfaden kommen im OpenAI-Format (`{"error":{"message":…,"type":…,"code":…}}`), nicht als FastAPI-`detail`; geprüft für 401, 413, 421, 422 (leere Nachricht, `tools`, `stream` ohne ST8 (**historisch**, mit ST8 entfallen)), **429** (Warteschlange voll, R110), **502** (Modellfehler vor dem ersten Byte, R99) und **503** (Wartefrist abgelaufen, R147); die deutschen Texte aus `/chat` bleiben unverändert deutsch. Ab ST8 trägt auch das `error`-Ereignis im Strom dieselbe Objektform | ST7 |

### 6.14 Streaming aus dem Modell (Stufe 8, durch E13 beauftragt)

| ID | Prüfung | Stufe |
|---|---|---|
| R95 | `llm.py` liest den OpenAI-Strom (`stream: true`): Textstücke kommen als `choices[0].delta.content`, Werkzeugaufrufe als `delta.tool_calls` mit `index`, `id`, `function.name` und Bruchstücken von `arguments`, die zusammengesetzt werden; `finish_reason` beendet den Zug. Ein Test gegen einen aufgezeichneten Strom prüft Reihenfolge und Zusammensetzung | ST8 |
| R96 | `POST /v1/chat/completions` mit `stream: true` antwortet `text/event-stream`; jedes Ereignis ist `data: {"id","object":"chat.completion.chunk","created","model","choices":[{"index":0,"delta":…,"finish_reason":…}]}` — **Ausnahme:** das Fehlerereignis aus R99 sowie die Lebenszeichen (`: ping`, kein `data:`). Den Strom beendet `data: [DONE]`. `delta` trägt zuerst `{"role":"assistant"}`, dann Textstücke, am Ende `finish_reason` (`stop`, `max_turns`, `wartet_freigabe`, `frist`); Zwischenzüge mit Werkzeugaufrufen tragen `finish_reason: "tool_calls"`. **Unter Last** (R103) sendet die Fassade nur Lebenszeichen, kein Statusereignis | ST8 |
| R97 | **Alle drei SSE-Wege** — Fassade (R96), `/chat` (R104), A2A `SendStreamingMessage`/`SubscribeToTask` (R70, R71) — senden mindestens alle `api.stream_ping_s` Sekunden ein Lebenszeichen (`: ping`), auch wenn das Modell oder das Werkzeug gerade nichts liefert; jeder Strom trägt `X-Accel-Buffering: no` und `Cache-Control: no-cache`. Der A2A-Weg hat dieselbe 504-Lücke, weil er denselben Port und denselben Proxy nutzt | ST8 |
| R98 | Ein Zug, der Werkzeuge verlangt, wird vollständig ausgeführt: Werkzeugtexte erscheinen **nicht** als Assistententext im Strom, die Werkzeugspur steht danach im Protokoll (R20); der Strom endet mit der Antwort des letzten Zuges. **Präambeltext** eines solchen Zuges (Text vor den `tool_calls`) wird **nicht** als `token` gesendet; er steht in der Sitzung. `finish_reason` trägt im Strom nur der letzte Zug den Endwert | ST8 |
| R99 | Echte Fehler nach dem ersten Byte (**Modellfehler, Ausnahme, unerwarteter Abbruch**) enden mit `data: {"error":{"message":…,"type":…,"code":…}}` und danach `data: [DONE]`; der Statuscode bleibt 200, weil die Kopfzeilen schon gesendet sind. **`max_turns`, `wartet_freigabe` und `frist` sind keine Fehler**, sondern Endzustände (`finish_reason` in R96, `stop_reason` in R106). Vor dem ersten Byte gilt weiter `LLMError` → 502 | ST8 |
| R100 | Ein Client, der den Strom abbricht, beendet den Lauf **beim nächsten Zugsende**: kein weiterer Modellaufruf, aber der laufende Zug und seine Werkzeuge werden zu Ende geführt; die Sitzung bleibt lesbar, ein zweiter Aufruf derselben Sitzung sieht die bisherigen Nachrichten (R22), und der Server wirft keine Ausnahme. Damit sind die Kosten nach dem Abbruch begrenzt und benannt (ein Zug, seine Werkzeuge). Test: Client trennt nach dem ersten `token`, danach zählt der Mitschnitt genau einen weiteren Zug | ST8 |
| R101 | Ohne `stream` bleibt alles wie in R77–R94: gleiche Antwortform, gleiche Fehler, gleiche Abdeckung. `stream: true` durchläuft **vor dem ersten Byte dieselben Prüfungen** wie der JSON-Weg (R79 Rumpfgrenze, R81 JWT, R87 Sitzungsname, R88 `Host`); ein Verstoß endet mit dem Statuscode dieser Anforderung, ohne dass ein Strom geöffnet wird | ST8 |
| R102 | Zeit bis zum ersten Byte und Lebenszeichen werden gemessen: gegen einen aufgezeichneten Strom, der 30 s schweigt, erreicht den Client das **erste** Lebenszeichen innerhalb von `api.stream_ping_s` Sekunden nach dem ersten Byte (bzw. nach dem Eintritt in die Warteschlange, R103) — gemessen wird die Obergrenze, nicht nur ein Treffer; hinter einem puffernden Proxy kommen Textstücke einzeln an, nicht als ein Block. Werte in der EVIDENCE | ST8 |
| R103 | Last und Frist: Ist `api.max_concurrent_runs` erreicht, wird die Verbindung **sofort** geöffnet; `/chat` sendet `status`-Ereignisse (R104), die Fassade nur Lebenszeichen (R96) — ein Aufrufer bekommt nie eine offene Verbindung ohne Byte. Mehr als `api.max_queued_requests` wartende Anfragen (Strom und JSON, R110) werden **vor** dem Öffnen abgelehnt: auf der Fassade 429 im OpenAI-Format (R94), auf `/chat` 429 mit deutschem `{"fehler":…}`; beide mit `Retry-After`. Jeder Lauf — Strom **und** JSON-Weg — endet spätestens nach `api.run_deadline_s`; im Strom als `stop_reason: "frist"`, auf dem JSON-Weg als 200 mit `stop_reason: "frist"` (R78, R84). Tests mit `api.max_concurrent_runs = 1` und zwei Strömen, mit kleiner Frist auf beiden Wegen und mit erreichter Warteschlange | ST8 |
| R104 | `POST /chat` mit `stream: true` antwortet `text/event-stream` (Kopf wie R97); Ereigniskatalog, in dieser Reihenfolge: `data: {"typ":"status","text":…}` (null bis viele, **vor** `start`, während der Warteschlange aus R103), `data: {"typ":"start","sitzung":…}` (genau einmal), `data: {"typ":"token","text":…}` (null bis viele), `data: {"typ":"werkzeug",…}` (R105), `data: {"typ":"ende",…}` (genau einmal, letzter Datensatz), danach `data: [DONE]`. Ein Strom ohne `start` oder ohne `ende` gilt als Fehler | ST8 |
| R105 | Werkzeugereignisse sind sichtbar: vor jedem Werkzeugaufruf `data: {"typ":"werkzeug","name":…,"phase":"start"}`, danach dasselbe mit `phase:"ende"` und `ok`; der Werkzeugtext erscheint **nicht** als `token`. Damit sieht der Aufrufer auch während einer langen Werkzeugkette Fortschritt (R97) | ST8 |
| R106 | Das `ende`-Ereignis trägt, was die JSON-Antwort aus R78 trägt: `stop_reason`, `schritte`, `sitzung`, `werkzeuge` mit `name`, `ok`, `ms`; ein Aufrufer kann den Strom also ohne zweiten Aufruf auswerten | ST8 |
| R107 | `/chat` mit `stream: true`: die Prüfungen vor dem ersten Byte regelt R101 (dort genannt R79, R81, R87, R88), die Lebenszeichen R97, der Abschluss im Erfolgsfall R104 (`ende`, dann `[DONE]`); nach dem ersten Byte endet ein echter Fehler mit `data: {"typ":"fehler","message":…,"code":…}` und `data: [DONE]`. Die Warteschlange aus R103 gilt für beide Ströme | ST8 |
| R108 | Sitzungsschlüssel sind eindeutig: der Dateiname lautet `http-<slug(sub)>-<6 Hex aus sha256(sub)>-<name>`, höchstens 64 Zeichen. Zwei verschiedene `sub`-Werte, die sich nur in abgebildeten Zeichen (`a:b` gegen `a_b`) oder erst nach der 16. Stelle unterscheiden, ergeben damit **verschiedene** Dateien. Test mit drei Paaren, die vor dieser Änderung kollidierten | ST8 |
| R146 | **Eine Ablage, ein Prozess:** jeder Prozess, der `memory_dir` öffnet — `chat`, `serve`, `serve --mcp` und `serve --http` —, öffnet beim Start `<memory_dir>/.lock` und hält eine `flock`-Sperre. Ist sie belegt, endet der Start mit deutschem Hinweis und Exitcode 1. Damit schützt die prozessweite Sperre aus R62/R109 auch über Prozessgrenzen und über alle Betriebsarten | ST9 |
| R147 | Die Warteschlange der JSON- und Stromwege hat eine **begrenzte Wartezeit** `api.queue_wait_s` (Vorgabe 60 s). Läuft sie ab, endet die Anfrage mit 503 und deutschem Text; der Wartezähler wird dabei zurückgesetzt, damit die Grenze `api.max_queued_requests` nicht durch abgelaufene Anfragen belegt bleibt | ST8 |
| R109 | Das Wiki ist eine **globale** Ablage: Schreibvorgänge (`index.md`, `log.md`, `pages/<slug>.md`) laufen unter **einer** prozessweiten Schreibsperre, unabhängig von der Sitzung. Jede Datei wird daneben in eine temporäre Datei geschrieben und mit `os.replace` umbenannt, damit ein gleichzeitiger Leser nie eine halb geschriebene Datei sieht. Test: zwei gleichzeitige `memory_write` aus verschiedenen Sitzungen hinterlassen einen vollständigen `index.md` (jede Seite genau eine Zeile) und zwei `log.md`-Einträge; der Index bleibt danach im Systemprompt verwendbar (R25) | ST8 |
| R110 | Die Warteschlange ist für **alle** Anfragen begrenzt: gleichzeitige Läufe bis `api.max_concurrent_runs`, wartende Anfragen (JSON **und** Strom) bis `api.max_queued_requests`; darüber 429 mit `Retry-After` je Weg (R103). `api.run_deadline_s` zählt **ab Anfrageeingang**, also einschließlich Wartezeit; ein Aufruf, der in der Warteschlange die Frist überschreitet, endet mit `stop_reason: "frist"` ohne Modellaufruf. Test mit einem belegten Platz, einem wartenden und einem abgelehnten Aufruf sowie mit einer Frist, die schon im Warten abläuft; die Wartezeit ist auf `api.queue_wait_s` (Vorgabe 60 s) begrenzt — danach antwortet der Weg mit 503 und deutschem Text, statt unbegrenzt offen zu bleiben (R147) | ST8 |
| R145 | Der A2A-Strom hat eine eigene Frist `a2a.task_deadline_s` (Vorgabe 300 s): läuft sie ab, endet der Strom mit einem `statusUpdate` im Endzustand `TASK_STATE_FAILED` und `message` „frist"; die Aufgabe läuft nicht weiter. `api.run_deadline_s` gilt **nur** für den HTTP-Weg (R103). Überschneiden sich Fristen, zieht die kleinere: `a2a.task_deadline_s` beziehungsweise `api.run_deadline_s` gegen `max_turns`. `run.budget_s` ist **kein** Aufgabenende, sondern das Zeitbudget eines Sandbox-Laufs (§6.15, R121) | ST8 |
| R111 | Nach ST8 wird Teil (a) von R66 um `a2a send -a <url> --stream "…"` erweitert: der offizielle Client muss die Lebenszeichen (`: ping`, R97) und den Strom bis zum Endzustand vertragen. Ist `a2a` nicht installiert, entfällt der Teil mit diesem Grund in der EVIDENCE (wie R66a). Der Test hängt an ST8, weil er dessen Lebenszeichen voraussetzt | ST8 |
| R112 | Zwei Leser, ein Modell: `parse_skill()` erkennt den Leser **am Inhalt** — enthält der Rumpf alle 13 Pflichtabschnitte, gilt der strenge Leser (R28); sonst der tolerante Leser, sofern `name` und `description` vorhanden sind (R113). `Skill.format` ist `"skiLL.Md"` oder `"agent-skills"` | ST8 |
| R113 | Toleranter Leser: `name` Pflicht und nach den Regeln der Agent-Skills-Spezifikation geprüft (1–64 Zeichen, nur `a-z0-9-`, kein `-` am Rand, kein `--`), `description` Pflicht (1–1024 Zeichen); sonst wird die Datei mit Warnung und Grund übersprungen. `license`, `compatibility`, `metadata`, `allowed-tools` werden in `frontmatter` übernommen und nicht ausgewertet; die Warnfelder `dangerous`, `requires_review` und `permissions` liest auch der tolerante Leser, damit R34 in beiden Formaten gilt | ST8 |
| R114 | Auffindbarkeit ohne `triggers`/`tags`: der tolerante Leser bildet Trefferwörter aus `name` und den Wörtern der `description` (casefold, ohne Satzzeichen, ohne Füllwörter). `hint()` durchsucht für beide Leser `triggers + tags + words` | ST8 |
| R115 | `scripts/`, `references/`, `assets/` werden **nicht** gelesen. Ein Programm unter `scripts/` läuft ausschließlich über `run_skill_script` im Container ohne Netz und nur mit Freigabe (§4.3, R118). Enthält der Skillordner `scripts/`, hängt `skill_load` den Satz an: „Dieser Skill enthält Programme unter scripts/. Starten nur über run_skill_script, und nur wenn die Sandbox freigeschaltet ist (run.enabled); dann im Container ohne Netz (R115, R118)." Der Satz steht im Rückgabetext, nicht im Systemprompt | ST8 |
| R116 | `skill_list` nennt je Skill Format und Programme: `name — format — scripts: ja/nein — description`. Der Hinweis im Systemprompt bleibt bei Namen (R31) | ST8 |
| R117 | Es entsteht **kein** weiterer Ausführungsweg: kein Shell-, Prozess- oder Evaluierungswerkzeug. N3 bleibt unverändert; der einzige Weg zu einem Programm ist `run_skill_script` (R118), R115 macht die Grenze sichtbar | ST8 |

### 6.15 Ausführung fremder Programme (Stufe 9, durch E16 beauftragt)

Ein Skill bringt `scripts/` mit; der Agent startet diese Programme in einem Container. Es gibt
**genau einen** Weg dorthin: das Werkzeug `run_skill_script` (R118). Kein anderes Werkzeug, kein
anderer Pfad, keine Option „ohne Container".

| ID | Prüfung | Stufe |
|---|---|---|
| R118 | `run_skill_script(skill, programm, argumente)` ist das **einzige** Werkzeug, das ein Programm startet. `skill` muss im geladenen Korpus liegen, `programm` in der Erlaubnisliste (`python3`, `node`, `bash`, `sh`) und **innerhalb** des Skillordners liegen; Argumente werden als Liste übergeben, nie durch eine Shell interpretiert | ST9 |
| R119 | Der Lauf findet in einem rootless Podman-Container statt: `--network none`, `--read-only`, `--cap-drop=ALL`, `--security-opt no-new-privileges`, `--user` ohne Root, `--memory`, `--cpus`, `--pids-limit`, `--ulimit nofile` | ST9 |
| R120 | Montiert wird **nur** der Skillordner, schreibgeschützt (`:ro`, `Z`), auf einem festen Pfad im Container; kein Hostpfad, kein Home, kein `/etc`, kein Geheimnis. Umgebungsvariablen werden **nicht** durchgereicht (N5). Beschreibbar ist ausschließlich `/out` (R139); `/tmp` im Container ist Wegwerfspeicher ohne Übernahme | ST9 |
| R121 | Grenzen: Standardzeit `run.timeout_s` (120 s) je Lauf, Gesamtzeit `run.budget_s` je Sitzung, Ausgabe je Strom auf `run.max_output_bytes` gekürzt. Endwerte getrennt: `stop_reason: "timeout"` bei überschrittener Laufzeit, `stop_reason: "budget"` bei überschrittenem Sitzungsbudget; die Ausgabe wird in beiden Fällen mit Hinweis abgeschnitten | ST9 |
| R122 | Ergebnis: Exitcode, Laufzeit, gekürzte Ausgaben von `stdout` und `stderr`, Container-Kennung. Ein Exitcode ≠ 0 ist ein **Ergebnis**, kein Fehler des Agenten; ein fehlendes Image oder ein fehlendes Podman ist ein Fehler mit deutschem Text | ST9 |
| R123 | Freigabe: jedes (Skill, Programm)-Paar braucht den Freigabepfad aus §4.3 — einmal je Sitzung. Der Vermerk steht nur im Speicher des Prozesses und in `tools.log` (Sitzung, Skill, Programm, Zeitpunkt); nach einem Neustart ist die Freigabe erneut nötig. Im Serverbetrieb endet der Aufruf bei `wartet_freigabe` (R80, N13) | ST9 |
| R124 | Jeder Lauf steht im `tools.log`: Sitzung, Skill, Programm, Argumentanzahl (nicht die Argumente selbst), Exitcode, Dauer, Container-Kennung. Ausgaben stehen **nicht** im Protokoll | ST9 |
| R125 | Fehlt ein Image, bricht der Lauf mit Hinweis ab; das Image wird **nicht** automatisch gezogen (R138) | ST9 |
| R126 | Ohne geladenes Skill, ohne Erlaubnis für das Programm oder bei einem Pfad außerhalb des Skillordners antwortet das Werkzeug mit einer Ablehnung samt Grund und startet nichts | ST9 |
| R139 | **Ein** beschreibbarer Ordner je Lauf: `/out` ist ein **Arbeitsordner des Hosts**, der in den Container als einziger beschreibbarer Pfad gemountet wird; `/tmp` im Container ist `tmpfs` mit 32 MB und wird nicht übernommen. Die Grenzen `run.out_max_bytes`, `run.out_max_files` und `run.out_depth` prüft der Agent beim Übernehmen nach dem Lauf (R140–R142): ein Lauf, der mehr schreibt, verliert die Dateien, statt den Mount zu sprengen | ST9 |
| R140 | **Übernahme durch den Agenten:** nach Exitcode 0 kopiert der Agent die Dateien aus `/out` nach `<run.out_dir>/<sitzung>/<lauf-id>/`. Jeder Pfad wird auf relative Teile reduziert (kein `..`, kein absoluter Pfad, Tiefe ≤ `run.out_depth`), Dateien über `run.out_max_bytes` oder mehr als `run.out_max_files` werden abgelehnt. Die Übernahme ist ein **Schreibvorgang** und braucht den Freigabepfad aus §4.3 (N4); sie erbt die Freigabe aus R123 nur für dasselbe (Skill, Programm), sonst wird je Lauf neu gefragt. Im Serverbetrieb endet sie bei `wartet_freigabe`; die Dateien bleiben dann in `/out` auf dem Host und werden verworfen | ST9 |
| R141 | Das Werkzeugergebnis nennt je übernommener Datei Name, Größe und SHA-256, dazu die Zahl der abgelehnten Dateien mit Grund. Dateiinhalte stehen nie im Ergebnis und nie in `tools.log` | ST9 |
| R142 | Grenzen der Übernahme sind hart: ein Lauf mit abgelehnten Dateien endet mit `stop_reason: "ausgabe"`, übernimmt aber die zulässigen Dateien nur dann, wenn `run.partial_ok` gesetzt ist; sonst wird nichts übernommen | ST9 |
| R143 | Nebenläufigkeit: höchstens `run.max_parallel` Läufe je Prozess. Weitere Aufrufe warten in einer eigenen Warteschlange mit der Frist `run.queue_deadline_s`; läuft sie ab, endet der Aufruf mit `stop_reason: "belegt"` und startet nichts. Im Serverbetrieb gilt dieselbe Grenze; `api.max_queued_requests` betrifft nur die HTTP-Anfragen (R110) | ST9 |
| R144 | Der Strom der Fassade wird **mit dem offiziellen SDK** geprüft: `openai.OpenAI(base_url=…).chat.completions.create(stream=True)` gegen den laufenden Dienst liest alle Rahmen bis `[DONE]`, verträgt die `: ping`-Kommentare und mehrere `finish_reason`-Werte im selben Strom. Integrationstest, Ergebnis nach `evidence/ST8.md` | ST8 |

### 6.16 MCP-Konformität: jeder Server (Stufe 10, durch E16 beauftragt)

| ID | Prüfung | Stufe |
|---|---|---|
| R127 | **Transporte:** `mcp.servers.<name>.transport` wählt stdio, streamable HTTP (POST mit SSE-Antwort) oder den älteren SSE-Weg (GET-Stream plus POST-Endpunkt). Der Client wählt nach Konfiguration, nicht nach Vermutung, und meldet den benutzten Transport | ST10 |
| R128 | **Anmeldung:** keine, statische Kopfzeilen (`headers`, Werte aus `${VAR}`), Bearer-Token aus der Umgebung, OAuth 2.1 mit PKCE und dynamischer Registrierung, OAuth mit vorregistriertem Client (`client_id`, `client_secret`, fester Redirect-Port). Ein 401 mit `WWW-Authenticate` löst den passenden Weg aus oder endet mit benanntem Grund | ST10 |
| R129 | **Fähigkeiten:** `initialize` mit Aushandlung, `tools/list`, `tools/call`, `resources/list`, `resources/read`, `prompts/list`, `prompts/get`, `ping`, `notifications/*`. Nicht angebotene Fähigkeiten werden erkannt und nicht aufgerufen (kein 405-Raten) | ST10 |
| R130 | **Versionen:** Wunsch 2026-07-28; der Client nimmt die Gegenantwort des Servers an, speichert sie und protokolliert sie. Kein Abbruch, wenn der Server eine ältere Revision spricht, solange die benutzten Methoden darin vorkommen | ST10 |
| R131 | **Sitzungen:** `Mcp-Session-Id` wird geführt, weitergereicht und nach `404` neu aufgebaut; Wiederverbindung ist idempotent | ST10 |
| R132 | **Konformitätsmatrix** gegen eine feste, im SPEC genannte Liste: stdio `mcp-server-time` (Paket `@modelcontextprotocol/server-time`, Start `uvx mcp-server-time`) und `@upstash/context7-mcp`, HTTP `https://mcp.context7.com/mcp` und `https://mcp.deepwiki.com/mcp`. `scripts/mcp_matrix.py` schreibt je Server: Transport, ausgehandelte Version, Anmeldung, Fähigkeiten, Ergebnis eines echten Werkzeugaufrufs. Eine Zelle ohne Aufruf ist kein Haken. Weitere Server dürfen ergänzt werden; diese vier sind Pflicht. Ergebnis nach `evidence/ST10.md` | ST10 |
| R133 | **Geheimnisse:** Token und Client-Geheimnisse stehen nur in der Umgebung oder in `${VAR}`-Verweisen; sie erscheinen nie in Protokoll, Fehlertext oder Matrix (N5) | ST10 |

### 6.17 Blaupause (durch E16 beauftragt, Querschnitt)

| ID | Prüfung | Stufe |
|---|---|---|
| R134 | **Ein Konfigurationsfile** (`agent.toml`) beschreibt eine Einsatzumgebung vollständig: Profil, Modell, Werkzeuge, Skill-Korpus, Sandbox-Policy, MCP-Server. Wie die Freigabe läuft, folgt aus dem Betrieb, nicht aus einer Einstellung (§4.3). Kein Code wird je Einsatz geändert | ST9 |
| R135 | **Adapter statt Umbau:** Skill-Format, Werkzeugsatz und MCP-Server sind Konfiguration; ein neuer Einsatz fügt höchstens einen Adapter und einen Abschnitt in `agent.toml` hinzu. `docs/BLUEPRINT.md` nennt die Änderungspunkte als Tabelle | ST9 |
| R136 | **Prüfbarer Minimalzustand:** `skillagent doctor` (Unterbefehl der bestehenden CLI, kein zweiter Einstiegspunkt) prüft ohne Netz: Konfiguration gültig, Sandbox-Image vorhanden, Podman rootless erreichbar, Skill-Korpus lesbar, MCP-Server erreichbar (optional), Werkzeuge geladen. Ausgabe: je Prüfung `ok`/`fehlt` mit Grund, Exitcode 1 bei „fehlt". Relative Pfade (`notes_dir`, `run.out_dir`) gibt `doctor` als aufgelösten absoluten Pfad aus, damit ein Start aus dem falschen Arbeitsverzeichnis sichtbar wird | ST9 |
| R137 | **Ein Beispiel pro Bauart:** die Blaupause enthält drei fertige `agent.toml`-Beispiele — „Notizen" (heute), „Skill-Runner" (Sandbox, lesend), „Doku-Assistent" (MCP mit Anmeldung). Jedes Beispiel wird in einem Test geladen und geprüft | ST9 |
| R138 | `skillagent pull-image` beschafft das Sandbox-Image ausschließlich auf ausdrücklichen Befehl, zeigt vorher Image-Name und Quelle und zieht nur bei Bestätigung | ST9 |

### 6.18 Was ST11 ändert — in einfacher Sprache (durch E19 beauftragt)

Diese Stufe behebt zwei Mängel aus dem Lauf `raetsel-fr-2`. Die Zahlen stammen aus dessen
Sitzungsprotokoll: Die Antwort war **5.882 Zeichen** lang, **114 von 138 Zeilen** standen
**wortgleich** in den beiden geladenen Skill-Dokumenten (77 Prozent der Zeichen), und die
geforderten Abschnitte fehlten teils. Die eigentliche Antwort war drei Zeilen lang.

**Was bisher passierte.** Der Agent rief `skill_load` auf. Das Werkzeug gab das ganze
Skill-Dokument zurück, rund 2.000 Zeichen. Das kleine Modell nahm diesen Text als Vorlage für
seine Endantwort und schrieb ihn ab. Die Regel, wie eine Antwort aussehen soll, stand im
Dokument — mitten im abgeschriebenen Text, und wurde dabei übersehen.

**Was jetzt passiert.**

| Schritt | Vorher | Nachher |
|---|---|---|
| Was der Agent vom Skill zu sehen bekommt | das ganze Dokument, 2.158 und 2.459 Zeichen | eine Kurzfassung unter 800 Zeichen: Name, Beschreibung, Version, „Wann anwenden", „Ausgabeformat", Hinweis auf mitgelieferte Programme, Schlusszeile „Nicht zitieren." |
| Was in der Antwort landet | der Skill-Text, zu 77 Prozent | die Abschnitte, die das „Ausgabeformat" des Skills verlangt |
| Der volle Skill-Text | immer und sofort | nur auf ausdrückliche Anforderung, und nur einmal je Sitzung |
| Ein fremder Skill ohne „Ausgabeformat" | Fehler oder leere Antwort | eine Zeile „kein Output format angegeben", kein Fehler |

**Wie ein Lauf jetzt aussieht.** Der Agent fragt die Skill-Liste ab. Er lädt den Skill und
bekommt die Kurzfassung. Darin steht das Ausgabeformat, also weiß er, welche Abschnitte seine
Antwort braucht. Er rechnet oder übersetzt, und die Antwort besteht aus diesen Abschnitten in
der vorgeschriebenen Reihenfolge. Braucht er wirklich den vollen Wortlaut — etwa eine
Sonderregel —, fordert er ihn mit `full=true` an.

**Was das nicht leistet.** Ein kleines Modell kann eine Regel weiterhin übergehen. Dagegen hilft
nicht die Regel allein, sondern die kleinere Textmenge: Was nicht im Gespräch steht, kann nicht
abgeschrieben werden. Ob es gereicht hat, sagt der Lauf aus R152, nicht die Absicht.

**Woran die Abnahme hängt.** Ein echter Lauf mit den beiden Referenz-Skills: Antwort unter
1.200 Zeichen, die Abschnitte „Übersetzung" und „Wortlaut" beziehungsweise „Bedingungen",
„Probe" und „Lösung" vorhanden, die Zeichenzahl aus dem Sitzungsprotokoll gelesen. Die
verbindlichen Zeilen stehen in §6.4 (R148), §6.6 (R33, R149–R151) und §6.12 (R152).


## 7. Invarianten

| ID | Invariante |
|---|---|
| N1 | Nur OpenAI-kompatibles `/chat/completions`. Kein `anthropic`, kein Anbieter-SDK |
| N2 | Abhängigkeiten ausschließlich aus §12.1 |
| N3 | Werkzeugargumente, MCP-Ergebnisse, A2A-Nachrichten und **Felder aus HTTP-Rümpfen** sind nicht vertrauenswürdig: Dateipfade auf `Path(x).name` reduziert, Sitzungsnamen auf `a-zA-Z0-9._-` abgebildet und mit Präfix versehen (R87, R108), kein `eval`, keine Shell **im Agentenprozess**. Fremder Code läuft ausschließlich über den einen Ausführungsweg aus §6.15 (Container, kein Netz, nur lesend, R118–R126); ohne diesen Weg gilt „keine Wirkung" |
| N4 | Jede schreibende oder löschende Wirkung braucht den Freigabepfad aus §4.3; ohne Freigabepfad gilt „keine Wirkung" |
| N5 | Geheimnisse stehen nie in Protokoll, Transkript, Fehlertext oder EVIDENCE |
| N6 | Die Agent-Card meldet keine Fähigkeit, die nicht gebaut ist |
| N7 | Der skiLL.Md-Korpus wird nur gelesen; `sync` schreibt ausschließlich in `skills_dir` |
| N8 | Oberfläche deutsch, Code und README englisch |
| N9 | `max_turns` ist Pflicht; kein unbegrenzter Lauf auf irgendeinem Weg |
| N10 | Das Verhalten aus dem Artikel (`list_notes` → `read_note` → Antwort) bleibt unverändert nutzbar |
| N11 | Das Wiki ist die einzige Langzeitablage des Agenten; Sitzungen sind Protokoll, keine Wissensbasis |
| N12 | Die HTTP-API ist optional: ohne `--http` startet alles wie zuvor; ohne installiertes FastAPI endet `--http` mit deutschem Hinweis und Exitcode 1, importiert aber nichts (R82) |
| N13 | Die HTTP-API öffnet keinen neuen Schreibweg: ein schreibendes Werkzeug endet dort wie in jedem Serverbetrieb bei „wartet_freigabe" (R80, R84, §4.3) |
| N14 | Die Fassade führt keine Werkzeuge des Aufrufers aus (D1, bestätigt) und streamt ab ST8 aus dem Modell (E13); beides wird klar geregelt statt still ignoriert (R85, R96) |
| N15 | Ein JWT wird nur mit festgelegtem Algorithmus (HS256) und geprüfter Signatur angenommen; `sub` und `exp` werden geprüft (R81, R86) |
| N16 | Ein Sitzungsname ist ein Dateiname: er wird abgebildet, gekürzt und mit einem Präfix je Weg versehen, bevor daraus ein Pfad wird (R87, R90, N3) |
| N17 | Solange der Client liest, endet ein Strom nach dem ersten Byte mit genau einem Abschluss — `ende` (`/chat`), `finish_reason` (Fassade) oder einem Fehlerereignis (`error` bzw. `typ:"fehler"`) — und danach `[DONE]`; bei Client-Abbruch endet der Lauf ohne Ausnahme (R100) |
| N18 | Beide Ströme tragen denselben Inhalt: was das `ende`-Ereignis von `/chat` meldet, ist dasselbe, was die JSON-Antwort ohne `stream` liefert (R78, R106) |

## 8. Alternativen

| ID | Alternative | Ablehnung |
|---|---|---|
| ALT1 | Fertiges Framework (LangChain, CrewAI, smolagents) | Verdeckt die Mechanik, die der Auftrag sichtbar machen will; großer Abhängigkeitsbaum |
| ALT2 | Anthropic-SDK wie im Artikel | Der Auftrag verlangt OpenAI-kompatible Endpunkte |
| ALT3 | `a2a-sdk` (PyPI 1.4.1) für Server und Client | Zieht eine eigene Schema- und Lebenszyklusschicht ein; ob ein Bruch bei einer SDK-Revision droht, ist **ungeprüft** — nicht gemessen. Das Wire-Format steht vollständig in Q4, ein SDK spart daher wenig |
| ALT4 | Client des SDK `mcp` benutzen | Messung 2026-12-10: der SDK-Client 2.3.0 setzt keine der geforderten Kopfzeilen (`MCP-Protocol-Version`, `Mcp-Method`, `Mcp-Name`) und kein `params._meta`; R35–R37 wäre damit nicht erfüllbar. Das SDK bleibt für den Server in ST5 im Einsatz |
| ALT5 | Skills beim Start vollständig in den Prompt | Kontextkosten wachsen mit jedem Skill; gemessen: der Katalog von 14 Skills belegt 2225 Zeichen (§15), der Volltext eines einzelnen Skills liegt in derselben Größenordnung — bei 14 Skills wäre der Prompt um ein Vielfaches größer |
| ALT6 | Vektor-Gedächtnis (sqlite-vec, Embeddings) | Durch E3 verworfen: das Wiki trägt Verweise und Widersprüche selbst, ohne zweites Modell |
| ALT7 | Faktenliste `facts.md` statt Wiki | Durch E3 verworfen: eine Liste hat keine Verweise, keinen Katalog und keine Lint-Prüfung; sie wächst zu einem unstrukturierten Block |
| ALT8 | Nur ein Modellprofil (lokal oder Cloud) | Beide sind baubar und billig umschaltbar; ein Entweder-oder nähme eine Fähigkeit ohne Not weg. Profilwechsel ist eine Konfigurationszeile (R69) |
| ALT9 | HTTP-API nur mit Starlette, ohne FastAPI | Nicht gebaut, weil der Auftrag FastAPI nannte (wörtlich in E8). Starlette wäre ohne neue Abhängigkeit baubar (es trägt bereits A2A), bringt aber keine Schema-Validierung und keine OpenAPI-Doku |
| ALT10 | HTTP-API als OpenAI-kompatible Fassade **statt** eigener Endpunkte | Durch E9 verworfen: Frank will beides. Die Fassade allein verlöre Werkzeugspur, Schrittzahl und `stop_reason`, die eine eigene Sicht billig mitliefert |
| ALT11 | HTTP-API als eigener Prozess und eigener Port (`skillagent api`) | Zwei Dienste, zwei Zustände, zwei Aufgaben: der Agent müsste in beiden Prozessen dieselbe Sitzung und dasselbe Wiki teilen. Frank hat `serve --http` gewählt: ein Prozess, eine Adresse, A2A bleibt erreichbar (E8) |
| ALT12 | Anmeldung mit einem gemeinsamen Token (`api.token`) | Durch E10 verworfen: ein gemeinsames Token trägt weder `sub` noch `exp`, lässt sich nicht befristen und sagt im Protokoll nicht, wer angefragt hat. JWT kostet eine Bibliothek (`pyjwt`) und ~40 Zeilen |
| ALT13 | JWT-Prüfung über JWKS eines fremden Ausstellers | Mehr Betrieb (Schlüsselabruf, Zwischenspeicher, Ausfall) für einen Dienst, der auf Loopback läuft. HS256 mit einem Schlüssel aus der Umgebung genügt; ein Wechsel wäre ein eigener Auftrag |
| ALT14 | Sitzungslose Fassade, jeder Aufruf ohne Gedächtnis | Der Agent führt seine Vorgeschichte in der Sitzung (R22); eine Fassade ohne Sitzung verlöre genau die Fähigkeit, die dieses Projekt von einem einzelnen Modellaufruf unterscheidet. Die Sitzung kommt aus `user` oder `sub` (R84) |
| ALT15 | SSE-Strom erst nach dem Laufende (D4 b) | Durch D4 = c verworfen: die Wartezeit bleibt, und genau sie erzeugt die 504 hinter Ingress und Rückspiegel |
| ALT16 | Nur `/chat` erweitern, Fassade bleibt JSON | Durch D4 = c verworfen: Franks Begründung nennt den Betrieb, nicht den Endpunkt; die Fassade ist der Weg, den fremde Werkzeuge nutzen |
| ALT17 | `/chat` nur als JSON, Streaming ausschließlich in der Fassade | Durch D5 = c verworfen: derselbe Proxy bricht auch den JSON-Weg ab; und nur der Strom kann Werkzeugschritte zeigen, die JSON-Antwort zeigt sie erst am Ende |
| ALT18 | Sandbox mit Docker, gVisor oder firejail statt rootless Podman | **Docker** ist auf dieser Maschine nicht der Standardweg (Podman 4.9.3 rootless vorhanden, `docker` nur für vLLM-LB) und braucht einen Dienst mit Root-Rechten; **gVisor** verlangt eine eigene Runtime-Installation und einen Kernel-Emulationslayer, dessen Verhalten bei `python3`-Interpretern nicht gemessen wurde; **firejail** ist ein Setuid-Programm ohne Netzabschaltung auf Dateisystemebene. Podman rootless bietet Mount-, Netz- und Rechtegrenzen mit einem Befehl und ist bereits im Einsatz |
| ALT19 | Konformität gegen einen selbstgebauten Testserver statt gegen echte Server | Ein eigener Testserver prüft genau die Fälle, die ich selbst geschrieben habe — dieselbe Doppelblindheit wie bei R66 (b). Die Matrix gegen fremde Server prüft dagegen Verhalten, das ich nicht kontrolliere; Preis: Abhängigkeit von fremden Diensten und deren Änderungen |
| ALT20 | Nur eine Prompt-Regel gegen das Wiedergeben der Skill-Texte (Teil A allein) | Die Regel ist eine Bitte an das Modell, kein Mechanismus: im Lauf `raetsel-fr-2` befolgte dasselbe Modell die vorhandenen Rollenregeln nur teilweise. A allein lässt den zitierbaren Text so groß wie den Skill; B begrenzt ihn. Deshalb beide (E19) |
| ALT21 | Endantwort nachträglich kürzen (Zeilen entfernen, die wortgleich im Skill stehen) | Ein Filter auf Zeichenebene schneidet auch die geforderten Abschnitte weg, wenn sie wörtlich aus dem Beispiel des Skills stammen; die Antwort wäre dann formal kürzer und inhaltlich falsch. Die Ursache liegt im angebotenen Text, nicht in der Ausgabe |

## 9. Risiken

| ID | Risiko | Gegenmaßnahme |
|---|---|---|
| RIS1 | Das Modell ruft Werkzeuge schlecht auf (falsches Werkzeug, gar keinen Aufruf) | R12/R13 nennen dem Modell die verfügbaren Werkzeuge und den nächsten Schritt; Profil `cloud` als Rückfall (R69, RIS12); Messung im Echtlauf |
| RIS2 | Das MCP-SDK weicht von der Skill-Dokumentation ab | R35–R39 prüfen die echten Anfragen am laufenden Server; Q2 bleibt maßgeblich |
| RIS3 | A2A-Interop mit fremden Agenten ist ungetestet | **behoben durch R66**: (a) offizieller `a2a`-Client gegen unseren Server, (b) unser Client gegen eine zweite Instanz, (c) optional `a2a-serve` |
| RIS4 | Prompt-Injection über Skill-Texte, MCP-Ergebnisse, A2A-Nachrichten oder Wiki-Seiten | N3, N4; Fremdtext wird im Prompt als fremd markiert; keine Shell |
| RIS5 | Unbegrenzte Kosten durch lange Schleifen | `max_turns` (R19), `max_tokens` (R05), ein Aufruf je Zug |
| RIS6 | Geheimnisse im Transkript | N5; Protokoll maskiert Kopfzeilen; Test prüft den Mitschnitt auf den Schlüsselwert |
| RIS7 | skiLL.Md ändert das Format (v3) | Parser tolerant (R29): Warnung und Überspringen statt Absturz |
| RIS8 | Port belegt | Deutsche Fehlermeldung, `--port` als Schalter |
| RIS9 | Schreibende Werkzeuge sind im Serverbetrieb nie ausführbar | Bewusst: fail closed (§4.3), in der README als Grenze genannt |
| RIS10 | Zustand wächst unbegrenzt (`tools.log`, `sessions/*.jsonl`, Wiki, `tasks.jsonl`, übernommene Ausgabeordner je Lauf unter `run.out_dir`) | `tools.log` rotiert (R61); Wiki-Index hat ein Budget (R25); Sitzungen, Aufgaben und die Ausgabeordner (`run.out_dir/<sitzung>/<lauf-id>/`, bis `run.out_max_bytes` je Lauf) werden nicht automatisch gelöscht — der Betreiber räumt auf, Grenze in der README. Der Aufgabenspeicher wird bei jedem Start vollständig gelesen (`tasks.jsonl`), die Startzeit wächst also monoton; jeder Neustart schreibt zusätzlich mindestens eine Zeile je offener Aufgabe (Repair auf `TASK_STATE_FAILED`, R63), vergrößert die Datei also selbst. Kürzen oder Archivieren ist Betreibermaß |
| RIS11 | Dienst ohne TLS und ohne Ratenbegrenzung | `127.0.0.1` als Vorgabe, Token-Pflicht bei nicht-lokalem Host (R65), Rumpfgrenze (R64); TLS und Ratenbegrenzung gehören vor den Dienst |
| RIS12 | Das kleine lokale Modell (4B wirksam) ist für mehrstufige Aufgaben zu schwach | R58 wird auf beiden Profilen gefahren (R69); die EVIDENCE nennt je Profil, ob die Werkzeugfolge vollständig war. Bei Ausfall bleibt `cloud` als Vorgabe, ohne Codeänderung |
| RIS13 | SSRF über `a2a_send`: das Modell könnte eine beliebige URL aufrufen (interne Dienste, Metadaten-Endpunkt) | Partnerliste `a2a.peers` in der Konfiguration (R74); ohne Eintrag nur `127.0.0.1` und `localhost`; nur `http`/`https`; keine Umleitungen |
| RIS14 | Die HTTP-API öffnet den Agenten über das Netz und lädt zu langen Läufen ein | Loopback als Vorgabe, JWT-Pflicht in jedem Betrieb (R81), Rumpfgrenze (R79), `max_turns` und `max_tokens` gelten unverändert (N9, RIS5). Eine Ratenbegrenzung fehlt weiterhin — sie gehört vor den Dienst (RIS11) |
| RIS15 | FastAPI fehlt in einer bestehenden Umgebung, `serve --http` scheitert mit einem Importfehler statt mit einer Anleitung | Optionale Abhängigkeit `[http]`; der Import steht in `try/except ImportError`; `--http` ohne FastAPI endet mit Exitcode 1 und dem Befehl `uv sync --extra http` (R82). Ein Test läuft ohne installiertes FastAPI |
| RIS16 | Zwei Schnittstellen auf einem Port: eine Änderung an `--http` bricht den A2A-Verkehr | FastAPI reicht alle fremden Pfade an die bestehende A2A-App weiter; R77 vergleicht Card und `SendMessage` mit und ohne `--http`, ein Unterschied ist ein Fehlschlag |
| RIS17 | Ein fremdes Werkzeug ruft die Fassade im Kreis auf (dieser Agent als Modell, der selbst ein Modell ruft) | `max_turns` und `max_tokens` gelten je Aufruf (N9), die Fassade führt keine fremden Werkzeuge aus (N14). Ein Aufruf, der diesen Dienst selbst als `base_url` trägt, ist eine Fehlkonfiguration; er läuft in `max_turns` und endet mit `stop_reason: max_turns` — Grenze, nicht verhindert |
| RIS18 | JWT-Fehler (abgelaufener Token, falscher Schlüssel, `alg: none`) werden zu 500 statt zu 401 | R81 prüft Signatur, `exp`, `sub` und lehnt fremde Algorithmen ab; ein fehlendes oder falsches Geheimnis ist ein `ConfigError` beim Start, nicht beim ersten Aufruf |
| RIS19 | Die Fassade wird für beliebige Zwecke missbraucht (Prompt-Injection im Rumpf, lange Läufe) | Der Rumpf ist nach N3 Fremdtext; Werkzeuge des Aufrufers werden abgelehnt (N14); `max_turns`/`max_tokens` begrenzen den Lauf; keine Ratenbegrenzung — sie gehört vor den Dienst (RIS11) |
| RIS20 | DNS-Rebinding: eine fremde Seite lässt den Browser `127.0.0.1:<port>/chat` aufrufen und liest die Antwort | `Host`-Prüfung gegen `api.allowed_hosts` (R88); JWT in jedem Betrieb (R81), das ein Browser ohne Kenntnis des Tokens nicht mitbringt. Grenze: ein lokales Programm, das den Token lesen kann, bleibt berechtigt. **Hinter einem Ingress muss der externe Hostname eingetragen sein**, sonst antwortet der Dienst mit 421 |
| RIS21 | Sitzungsname aus dem Rumpf wird zum Dateipfad | Abbildung auf `a-zA-Z0-9._-`, Kürzung auf 64, Präfix je Weg, Ablehnung von `/`, `\` und `..` mit 422 (R87, R90, N16); Test schreibt gegen `../x` und einen absoluten Pfad |
| RIS22 | Ein Rückspiegel oder Ingress puffert den Strom und die 504 bleibt | `X-Accel-Buffering: no`, `Cache-Control: no-cache`, Lebenszeichen alle `api.stream_ping_s` Sekunden; Prüfung im Echtlauf mit `curl --no-buffer` und Zeitmessung bis zum ersten Byte. Grenze: ob der offizielle `a2a`-Client SSE-Kommentare verträgt, ist nicht belegt — R111 prüft das nach ST8, sonst bleibt es offen |
| RIS23 | Fehler nach dem ersten Byte können den Statuscode nicht mehr ändern | N17 und R99: Abschlussereignis mit `error` und `[DONE]`, Statuscode 200; die EVIDENCE nennt den Fall |
| RIS24 | Ein Zug mit Werkzeugaufrufen liefert lange kein Textstück | Die Lebenszeichen aus R97 laufen auch dann; die Zeit bis zum ersten Byte wird gemessen und in der EVIDENCE genannt |
| RIS25 | Unter Last wartet eine Anfrage in der Warteschlange und sendet kein Byte — genau der 504-Fall, den ST8 beheben soll | R103: Verbindung sofort öffnen, Lebenszeichen und `status`-Ereignisse; über `api.max_queued_requests` hinaus 429. Die Zahl gleichzeitiger Ströme gegen `api.max_concurrent_runs` gehört in die EVIDENCE |
| RIS26 | Ein hängender Modellstrom hält eine Verbindung und einen Platz unbegrenzt offen (`max_turns` zählt Züge, nicht Zeit) | `api.run_deadline_s` (Vorgabe 300 s); danach endet der Lauf mit `stop_reason: "frist"` im `ende`-Ereignis auf `/chat` bzw. als `finish_reason` auf der Fassade (R96, R103) |
| RIS27 | Ein HS256-JWT ist bis `exp` nicht widerrufbar; wer das Geheimnis teilt, stellt jedes `sub` aus, und eine leere `api.jwt_subjects`-Liste akzeptiert jedes gültige Token | Außerhalb von Loopback `api.jwt_subjects` füllen (Positivliste); Geheimnis nicht teilen, `api.jwt_ttl_s` klein halten; ein Geheimniswechsel entwertet alle Tokens |
| RIS28 | Zwei Prozesse auf derselben `memory_dir` würden Sitzungen, Wiki und Aufgabenspeicher ohne gemeinsame Sperre schreiben | `serve` und `chat` halten eine `flock`-Sperre auf `<memory_dir>/.lock` (R146); ein zweiter Prozess startet nicht. Ein Netzdateisystem ohne `flock` hebt die Grenze auf — dort eine eigene `memory_dir` |
| RIS29 | Die Warteschlange ist der einzige Ort, an dem eine Anfrage ohne eigene Frist auf einen Platz wartet | `api.queue_wait_s` begrenzt das Warten (R147); ein Mutant, der die Längengrenze entfernt, wird dadurch in Sekunden getötet statt den Prüfstand zu blockieren |
| RIS30 | Das kleine Modell gibt die Kurzfassung trotzdem wieder und lässt die Abschnitte weg | Zwei Maßnahmen greifen zusammen: die Prompt-Regel (R148) und der auf unter 800 Zeichen begrenzte Text (R149). Bleibt der Mangel, zeigt ihn R152 am echten Lauf — die Antwortlänge ist dann die Messung, nicht der Eindruck |

## 10. Entscheidungen

### 10.1 Entschieden (Eintrag, Datum, betroffene Stellen)

| ID | Datum | Entscheidung | betroffene Stellen |
|---|---|---|---|
| E1 | 2026-12-10 | Projektname `skillagent`, Pfad `~/projects/skillagent`, Repo `FBR65/skillagent`, MIT, privat | §12, §15 — Beleg: „Freigabe“ auf SPEC Revision 5, die diesen Punkt enthielt |
| E2 | 2026-12-10 | Zusätzlich MCP-Server bauen (Stufe 5) | §4, §6.8, §11 — Beleg: „Freigabe ST5“ |
| E3 | 2026-12-10 | Gedächtnis als verlinktes Markdown-Wiki nach Q7 statt Faktenliste, ohne Embeddings | §4.2, §6.5, NZ3, ALT6, ALT7, N11 — Beleg: „D3 LLM Wiki“ |
| E4 | 2026-12-10 | A2A mit Streaming (`SendStreamingMessage`, `SubscribeToTask`) in Stufe 6 | §6.11, §11, R72 — Beleg: „D4 b -> ST 6“ |
| E5 | 2026-12-10 | Zwei Modellprofile, `local` (llama-swap, Nemotron-3.5-Bolt-E4B) als Vorgabe und `cloud` (ollama-cloud); beide im Echtlauf geprüft (Werkzeugfolgen in §5.1 und `evidence/ST-G.md`) | §5.1, R69, RIS12 — Beleg: „Freigabe ST1“ (enthielt die Profiltabelle) |
| E6 | 2026-12-10 | RIS3 wird mit dem offiziellen `a2a`-Client geprüft (neue Anforderung R66) | §6.9, RIS3, §12.3 — Beleg: „RIS3 ja“ |
| E7 | 2026-12-10 | MCP-Client selbst implementiert statt SDK-Client; SDK bleibt für den Server (ST5). Grund: der SDK-Client 2.3.0 setzt die geforderten Kopfzeilen nicht (gemessen, siehe §4) | §4, ALT4, §6.7 |
| E8 | 2026-12-10 | Optionale HTTP-API mit FastAPI (Stufe 7; Stream ab E13/E14): Aufruf über `serve --http`, nur JSON, ein Prozess und ein Port, A2A bleibt erreichbar. Frank hat auf die drei Fragen geantwortet: (1) Nutzung des Agents, (2) JSON, (3) `serve --http`. Offen gelassen und deshalb nach §4.3 fail closed: schreibende Werkzeuge enden an der HTTP-API bei `wartet_freigabe` | §4.4, §6.13, §5, NZ10, RIS14–RIS16, ST7 — Beleg: „Nutzung des Agents“, „JSON“, „serve --http“ |
| E9 | 2026-12-10 | Auf die Rückfrage zum Umfang: **beides** — eigene Sicht (`/chat`) **und** OpenAI-kompatible Fassade (`/v1/chat/completions`) auf demselben Dienst. Die Fassade ersetzt nichts, sie kommt hinzu. Grenzen der Fassade: NZ11 (D1, bestätigt); Streaming ist seit E13 beauftragt | §4.4, R84, R85, NZ8, NZ11, N14, ALT10, ALT14, RIS17, RIS19 — Beleg: „beides“ |
| E10 | 2026-12-10 | Anmeldung an der HTTP-API mit **JWT** (Franks Antwort „bei Nutzung der FastAPI JWT"). Offen und als Vorschlag geführt: das Verfahren HS256 mit gemeinsamem Geheimnis sowie `api.jwt_subjects` und `skillagent token` (§10.2) | §4.4, §5, R81, R86, NZ9, N15, ALT12, ALT13, RIS18 |
| E11 | 2026-12-10 | Die OpenAI-Fassade reicht `tools`, `tool_choice` und `functions` **nicht** durch; ein solches Feld wird mit 422 abgewiesen (D1: „tools werden nicht durchgereicht“) | §4.4, R85, NZ11, N14 |
| E12 | 2026-12-10 | JWT-Verfahren: HS256 mit gemeinsamem Geheimnis aus `SKILLAGENT_API_JWT_SECRET`, Ausgabe über `skillagent token`, Einschränkung über `api.jwt_subjects` (D2: „ich folge dem Vorschlag“) | §4.4, §5, R81, R86, N15 |
| E13 | 2026-12-10 | Streaming aus dem Modell statt Ablehnung (Antwort „c“): `llm.py` liest den OpenAI-Strom, die Fassade liefert SSE. Franks Wort: „D4 c <- sonst kann das System nie in einem OpenShift Cluster laufen ohne ständige 504“ | §6.14, R95–R101, N17, ST8, RIS22–RIS24, ALT15, ALT16 |
| E14 | 2026-12-10 | Auch `POST /chat` streamt, mit Werkzeugereignissen (D5 = c). Franks Wort: „D5 c“ | §6.14, R104–R107, N18, ST8, ALT17 |
| E15 | 2026-12-11 | Skills werden in beiden Formaten gelesen: skiLL.Md streng (13 Abschnitte), Agent Skills tolerant (Rumpf frei); kein Ausführungsweg für `scripts/` | §6.6, R112–R117, N3, ST8 — Beleg: „Setze das so um, Beide Wege“ |
| E16 | 2026-12-11 | Fremder Code wird ausgeführt, aber **nur** im Container ohne Netz und nur lesend; jeder MCP-Server soll nutzbar sein; das Ganze wird als wiederverwendbare Blaupause gebaut | §6.15–6.17, N3, ST9, ST10 — Beleg, wörtlich (2026-12-11): „der Agent darf fremde Programme starten, ausschließlich im Container ohne Netz!", „Nur lesen", „Jeder MCP Server soll nutzbar sein", „Ich brauche eine AGENT Blaupause die mit minimalen Änderungen einsetzbar ist" |
| E17 | 2026-12-11 | Ergebnisdateien: je Lauf ein beschreibbarer Ordner `/out` im Container; danach übernimmt der Agent die Dateien in einen Ordner je Sitzung, mit Prüfung der Pfade und Größen und mit Freigabe (R139–R142) | §6.15, R120, R139–R142, §5 — Beleg, wörtlich: „ein Ausgabeordner je Sitzung, danach übernimmt der Agent die Dateien“ |
| E18 | 2026-12-11 | ST9 und ST10 sind freigegeben und gebaut: Sandbox-Ausführung (R118–R126, R139–R143) und MCP-Konformität (R127–R133), dazu die Blaupause (R134–R138) | §6.15–6.17, ST9, ST10, §11 — Beleg, wörtlich: „Freigabe von ST9 und ST10" und „Freigabe ST 10" (2026-12-11) |
| E19 | 2026-12-11 | Skill-Texte werden nicht mehr wiedergegeben: Prompt-Regel **und** Kurzfassung in `skill_load` (A+B) | §6.4 (R148), §6.6 (R33, R149–R151), §6.12 (R152), ALT20, ALT21, RIS30, ST11 — Beleg, wörtlich: „A+B" auf die Frage nach der Variante; Auslöser war Franks Befund zum Lauf `raetsel-fr-2` (77 % der Antwort wortgleich aus den SKILL.md) |
| E20 | 2026-12-11 | Die unversioniert gelöschten Dateien unter `examples/` (agents, notes, skills) bleiben gelöscht; sie werden nicht zurückgeholt und nicht ersetzt. **Ausnahme (2026-12-11):** die drei Blaupausen-Konfigurationen aus R137 — `examples/configs/notizen.toml`, `skill-runner.toml`, `doku-assistent.toml` — sind zurückgeholt, weil R137 sie verlangt | §6.12 (R58), §6.17 (R137), §14 — Beleg, wörtlich: „Löschen" auf die Frage, ob die Dateien zurückkommen, danach „Ja, hol sie zurück" auf die Frage nach den drei Konfigurationen. Folge: Die Fixture `examples/notes` aus Stufe G existiert nicht mehr; R58 verweist für den belegten Lauf auf `evidence/ST-G.md` |
| E21 | 2026-12-11 | Stufe 11 (R148–R153) ist abgenommen: Kurzfassung, Prompt-Regel, Volltext über `full`, Bereich für fremde Skills, Prüfung der Pflichtabschnitte | §6.4 (R148), §6.6 (R33, R149–R151), §6.12 (R152), R153, ST11 — Beleg, wörtlich: „Stufe 11 ist abgenommen" (2026-12-11); Messung in `evidence/ST11.md` |

### 10.2 Offen

| ID | Frage | Stand | Was Frank tun muss |
|---|---|---|---|
| — | keine | Alle Fragen sind beantwortet (E11–E21); ST11 ist abgenommen (E21), ST8, ST9 und ST10 sind gebaut und belegt | Abnahme von ST8 (`evidence/ST8.md`, `evidence/ST8-skills.md`), Abnahme von ST9 und ST10 (`evidence/ST9.md`, `evidence/ST10.md`), Bau von ST11 nach der Freigabe |

Stille ist keine Freigabe. Gegeben am 2026-12-10 und wörtlich in §14 geführt: „tools werden nicht durchgereicht“, „ich folge dem Vorschlag“, „Freigabe ST7“, die Antwort auf die Frage nach der Herkunft von NZ8 („c“) und die Antwort auf die Frage nach einer einzigen oder zwei Streaming-Formen („c“). ST8 hat die Freigabe vom 2026-12-11 („Freigabe ST 8“) und ist gebaut, einschließlich R112–R117.

## 11. Stufen

Jede Stufe endet mit Bericht und Haltepunkt; die nächste Stufe braucht eine neue Freigabe.
Jede Stufe beginnt mit RED: Tests schreiben, fehlschlagen sehen, dann bauen — **Ausnahme ST5**, dort wurde der RED-Lauf nicht beobachtet (siehe Zeile in der Tabelle und `evidence/ST5.md`).

| ID | Inhalt | Anforderungen | Aufwand (Schätzung) |
|---|---|---|---|
| ST1 | Konfiguration mit Profilen, Modell-Client, Werkzeuge, Schleife, Gedächtnis (Sitzung + Wiki), Notizwerkzeuge, CLI `chat` | R01–R03, R05–R27, R55, R61, R67, R68, R75 | etwa 4 h für 31 Anforderungen |
| ST2 | Skills (Lesen, Registry, Hinweise, Laden, Sync) | R28–R34, R56, R57 | etwa 1,5 h für 9 Anforderungen |
| ST3 | MCP-Client (stdio und streamable-http) | R04, R35–R41 | etwa 2 h für 8 Anforderungen |
| ST4 | A2A-Server mit Aufgabenspeicher, A2A-Client, Interop gegen den offiziellen Client | R45–R54, R60, R62–R66, R74, R76 | etwa 3,5 h für 18 Anforderungen |
| ST5 | MCP-Server (Skills, Wiki-Werkzeuge) | R42–R44, R59 | etwa 1 h für 4 Anforderungen — **Ausnahme:** der RED-Lauf dieser Stufe wurde nicht beobachtet (das Servermodul entstand vor den Tests), siehe `evidence/ST5.md`; alle anderen Stufen haben einen RED-Beleg |
| ST6 | A2A-Streaming (`SendStreamingMessage`, `SubscribeToTask`, Card-Fähigkeit) | R70–R73 | etwa 1,5 h für 4 Anforderungen |
| ST7 | Optionale HTTP-API (`serve --http`): `/chat`, `/health`, OpenAI-Fassade mit `/v1/chat/completions` und `/v1/models`, JWT, Host-Prüfung, Sitzungsnamen je `sub`, Sperrtabelle, FastAPI und PyJWT als Extras | R77–R94 | etwa 5,5 h für 18 Anforderungen (gebaut) |
| ST8 | Streaming: Strom im Modell-Client, SSE in Fassade **und** `/chat` (mit Werkzeugereignissen), Lebenszeichen auf allen drei SSE-Wegen, Frist, Last, Fehler im Strom, Abbruch durch den Client, Messung bis zum ersten Byte — **einschließlich der Nachbesserungen aus ST7**: eindeutige Sitzungsschlüssel (R108), Wiki-Schreibsperre (R109), begrenzte Warteschlange (R110), Interop-Nachweis mit `a2a --stream` (R111), zweiter Skill-Leser nach der Agent-Skills-Spezifikation (R112–R117) | R95–R117 | etwa 13 h für 23 Anforderungen — der zweite Skill-Leser kam nach der ersten Freigabe hinzu (E15); R95–R111 und R112–R117 sind beide gebaut und belegt |
| ST9 | Sandbox-Ausführung (`run_skill_script`), Grenzen, Freigabe, Protokoll, `skillagent doctor`, `agent.toml` und drei Beispiele, Ausgabeordner je Sitzung mit Übernahme | R118–R126, R134–R143 | etwa 17 h für 19 Anforderungen |
| ST10 | MCP-Konformität: Transporte, Anmeldung, Fähigkeiten, Versionen, Sitzungen, Matrix gegen echte Server | R127–R133 | etwa 18 h für 7 Anforderungen |
| ST11 | Ausgabeform: Prompt-Regel gegen das Wiedergeben von Skill-Texten, Kurzfassung in `skill_load`, Volltext über `full`, Agent-Skills ohne `Output format`, Prüfung der Pflichtabschnitte mit einer Nachforderung, Echtlauf als Abnahme — **gebaut und belegt** (`evidence/ST11.md`) | R148–R153 | etwa 3 h für 6 Anforderungen |
| G | GAUNTLET, EVIDENCE, README, Echtlauf auf beiden Profilen | R58, R69 | etwa 2 h |

Die Stunden sind Schätzungen ohne Messgrundlage. Die Zusage „nach ST1 wird neu geschätzt" ist
für den gebauten Teil **aufgegeben**: ST1–ST7 und Stufe G sind gebaut, ihre Ist-Zeiten stehen in
der jeweiligen EVIDENCE, nicht hier. Für ST8 (13 h, 23 Anforderungen) ist die Zusage einer **gemessenen** Zeit **nicht eingelöst**: die EVIDENCE-Dateien nennen Dauer, Teststand und Mutationsbilanz, aber keine Stundenzahl. Sie bleibt deshalb als Schätzung stehen und wird nicht nachträglich als Messung ausgegeben.

## 12. Setup-Plan

Die Freigabe dieses SPEC genehmigt genau diese Änderungen für den in E1 gewählten Namen und Pfad.

- `git init` im Projektverzeichnis, Prüfpunkt-Commit bei SPEC und nach jedem GREEN/REFACTOR.
- `uv init`, `uv python pin 3.12`, `uv add` der Abhängigkeiten aus §12.1.
- Werkzeuge: `ruff`, `mypy --strict` auf `src`, `pytest` mit Abdeckung, `hypothesis`, `mutmut`,
  `pytest-randomly`.
- Privates Repo `FBR65/skillagent` (SSH und Token vorhanden), Push nach der EVIDENCE.
- Keine Systempakete, keine Dienste, keine Autostart-Einheiten.

### 12.1 Abhängigkeiten mit Begründung

| Paket | Zweck | Warum nicht Standardbibliothek |
|---|---|---|
| `httpx` | HTTP-Client für `/chat/completions` und A2A | `urllib` bietet keine bequemen Zeitlimits, Wiederholungen und Kopfzeilensteuerung |
| `pydantic` | Validierung der A2A- und MCP-Nutzlasten | Handprüfung wäre mehr Code; kommt mit `mcp` ohnehin |
| `pyyaml` | Frontmatter von SKILL.md und Wiki-Seiten | Kein YAML-Leser in der Standardbibliothek |
| `mcp` (>=2.3) | MCP-2.0-**Server** (ST5). Der Client ist selbst gebaut (E7) | Für die Serverseite ist der Eigenbau die teuerste Fehlerquelle: Kopfzeilenprüfung, `-32020`, Cache-Hinweise. Die Clientseite kann das SDK nicht liefern (ALT4, gemessen) |
| `starlette` | HTTP-Rahmen für A2A-RPC, Card und SSE | Gleiche Basis wie der MCP-Transport |
| `fastapi` (Extra `http`) | HTTP-API (§4.4): Rumpfprüfung, OpenAPI, `/docs` | **optional**: nur `serve --http` lädt es; ohne das Extra laufen alle anderen Befehle (R82). Starlette allein brächte weder Schema-Validierung noch Doku (ALT9) |
| `pyjwt` (Extra `http`) | JWT prüfen und ausgeben (§4.4, R81, R86) | Eigenbau einer Signaturprüfung ist die klassische Fehlerquelle (Algorithmusverwechslung, `alg: none`); `pyjwt` ist die geprüfte Variante. Optional wie `fastapi` |
| `uvicorn` | ASGI-Server | Ohne ihn kein laufender Endpunkt |
| `pytest`, `pytest-cov` | Tests und Abdeckung | Entwicklung |
| `pytest-randomly` | Reihenfolgezufall im GAUNTLET | Entwicklung |
| `ruff` | Lint und Format | Entwicklung |
| `mypy` | Typprüfung | Entwicklung |
| `hypothesis` | Eigenschaftstests für Schema- und Pfadlogik | Entwicklung |
| `mutmut` | Mutationsprüfung | Entwicklung |

### 12.2 Vorabprüfung (vor ST1)

| Prüfung | Befehl | Stand 2026-12-10 |
|---|---|---|
| Profil `cloud`: Schlüssel | Eintrag in `~/.hermes/.env` | vorhanden |
| Profil `local`: Endpunkt | `curl -s http://127.0.0.1:8080/v1/models` | erreichbar, 15 Einträge |
| Profil `local`: Werkzeugaufruf | Probe mit `tools`-Feld gegen `Nemotron-3.5-Bolt-E4B` | ja, `finish_reason: tool_calls` |
| SSH zu GitHub | `ssh -T git@github.com` | nicht blockierend für ST1, nötig für den Push |
| Testserver für R41 | `uvx mcp-server-time --help` | wird vor ST3 geprüft |
| A2A-Prüfwerkzeuge für R66 | `a2a --version`, zweite `skillagent`-Instanz auf Port 8788 | vor ST4 geprüft; die `a2a`-Installation braucht eine eigene Freigabe |

### 12.3 Werkzeuge für Prüfungen (nicht Teil des Pakets)

| Werkzeug | Zweck | Installation |
|---|---|---|
| `a2a` (offizieller Client, Go) | R66: Interop in beiden Richtungen | `install.sh` aus `a2aproject/a2a-cli` oder `go install`; Ausführung nur nach eigener Freigabe |
| `a2a-serve` (`github.com/a2aproject/a2a-serve`, Apache-2.0, Go) | R66 Teil (c): fremder A2A-Partner | `go install` oder Release-Binär; optional, Teil (b) genügt ohne Netz |
| `uvx mcp-server-time` | R41 | `uvx`, kein Systempaket |
| `openai` (Python-SDK, Apache-2.0) | Erfolgsmaßstab der Fassade (§1): `client.chat.completions.create` gegen den laufenden Dienst | `uv add --dev openai`; nur Prüfwerkzeug, keine Laufzeitabhängigkeit |
| llama-swap `:8080` | Profil `local` (R69) | vorhanden, unverändert |

## 13. GAUNTLET

| Schicht | Befehl | Bestehen |
|---|---|---|
| Testlauf | `uv run pytest` | 0 Fehlschläge, 0 übersprungen außer Integrationsmarken (R41, R66, brauchen Netz) |
| Typen | `uv run mypy --strict src` | 0 Fehler |
| Lint und Format | `uv run ruff check .` und `uv run ruff format --check .` | 0 Befunde |
| Abdeckung der geänderten Zeilen | `uv run pytest --cov=skillagent --cov-report=term-missing` | 100 % der neuen Zeilen |
| Mutation | `uv run mutmut run`, sonst 5 handgeschriebene Mutanten | kein Überlebender ohne Gleichwertigkeitsgrund |
| Echtlauf | R58 und R69 gegen beide Profile | Werkzeugfolge, Antwort und Profil in der EVIDENCE |
| Interop | R66 | `a2a card get` und `a2a send` liefern Aufgabe und Artefakt |
| Netz-Ausnahmen | `-m integration` und `scripts/mcp_matrix.py` laufen **nicht** im Standardlauf; sie brauchen Netz, fremde Server und zum Teil Anmeldung | Ergebnis gehört nach `evidence/ST10.md` (R132); ohne Netz endet der Lauf mit `übersprungen: Netz` und das zählt als nicht belegt |
| Testgesundheit | `uv run pytest -p randomly` zweimal | gleiches Ergebnis |
| Optionale Abhängigkeit | `uv run --no-extra http pytest -q` (ohne FastAPI) | gleiche Zahl grün, `--http` endet mit Exitcode 1 und Hinweis (R82) |
| Sitzungsname | ein Test mit `sitzung="../../x"` gegen `/chat` | 422, keine Datei (R87) |
| Herkunft der Entscheidungen | `python3 scripts/check_decisions.py SPEC.md` (Kopie aus der Skill `fresh-eyes-spec-review`, auch als Test) | 0 Entscheidungen ohne Beleg; jede Zeile zitiert eine Äußerung, nennt eine Messung oder ist als Setzung mit offener Frage markiert |
| Widersprüche zwischen Zeilen | `python3 scripts/check_terms.py SPEC.md stream frist max_turns 429 wartet_freigabe` (Kopie aus der Skill `fresh-eyes-spec-review`, auch als Test) | 0 Literale, die in einer Zeile Fehler und in einer anderen Erfolg sind |
| Schlüssel ohne Definition | `python3 scripts/check_terms.py SPEC.md --keys` | 0 Schlüssel, die eine Anforderung nennt und §5 nicht führt |
| Geheimnisse | Durchsicht des Diff auf Schlüsselmuster | kein Treffer, keine echten Notizinhalte in Fixtures |

## 14. Was ich von Frank brauche

1. Freigabe dieses SPEC (Revision 33) oder die gewünschten Änderungen je Abschnitt.
2. Abnahme von ST8. Gebaut und belegt sind ST1–ST7, Stufe G, R95–R111 und R112–R117
   (`evidence/ST8.md`, `evidence/ST8-skills.md`).
3. Abnahme von ST9 und ST10 (Vertrag R118–R143, gebaut und belegt). Der Bau geht auf Franks Freigabe vom 2026-12-11 zurück (E18).
4. Stufe 11 ist abgenommen (E21, „Stufe 11 ist abgenommen"); nichts offen.

Stille ist keine Freigabe.

## 15. Historie

| Revision | Datum | Änderung |
|---|---|---|
| 1 | 2026-12-10 | Erste Fassung, englisch, ohne Alternativen- und Risikotabelle |
| 2 | 2026-12-10 | Deutsche Neufassung, nummeriert, ALT1–ALT6, RIS1–RIS8 |
| 3 | 2026-12-10 | Fresh-Eyes-Prüfung eingearbeitet (17 Befunde): Problemstellung, Aufgabenspeicher, Freigabepfad, `max_tokens`, Stufenzuordnung, Werkzeugnamen, Skalabilität, Abhängigkeitsbegründung, `pytest-randomly`, Aufwandsschätzung, Kopplung des Setup-Plans an die Namensentscheidung, Vorabprüfung, Bindeadresse, Kleinigkeiten |
| 4 | 2026-12-10 | E1–E6 eingearbeitet: Gedächtnis als Wiki (§4.2, R22–R27, R67, R68, N11, ALT7), A2A-Streaming als Stufe 6 (R70–R73), Modellprofile mit Messung (§5.1, R69, RIS12, ALT8), Interop gegen den offiziellen `a2a`-Client (R66, RIS3 geschlossen), MCP-Server-Werkzeugliste auf Wiki-Namen umgestellt (R42, R59) |
| 5 | 2026-12-10 | Fresh-Eyes-Runde 2 eingearbeitet (8 Befunde): Liste der freigabepflichtigen Werkzeuge (§4.3, R75), R23 mit Freigabe als Testvorbedingung, N3 gegen R53 abgegrenzt und SSRF-Risiko (RIS13, R74, `a2a.peers`), Stufenzählung ST1 auf 31 und ST4 auf 17, §10.2 auf sechs Entscheidungen, Schlüsselauflösung je Profil (§5, §5.1, R01, R02), R66 in drei reproduzierbare Teile, `a2a-serve` mit Quelle (§12.2, §12.3), RIS1-Verweis auf R12/R13, `GetExtendedAgentCard` als NZ7 mit R76 |
| 6 | 2026-12-10 | Auftrag „zusätzlich eine optional nutzbare FastAPI" eingearbeitet: HTTP-API als §4.4 (FastAPI auf demselben Port, Weiterleitung an A2A), R77–R83 als §6.13, Stufe ST7, Schlüssel `api.token` und `api.max_body_bytes` (§5), `fastapi` als optionales Extra (§12.1), N12/N13, NZ8–NZ10, ALT9–ALT11, RIS14–RIS16, E8 |
| 7 | 2026-12-10 | Franks Antworten eingearbeitet: **beides** (eigene Sicht und OpenAI-Fassade `/v1/chat/completions`, R84/R85, E9, NZ8/NZ11, N14, ALT10/ALT14, RIS17/RIS19) und **JWT** statt gemeinsamem Token (R81 neu, R86 Ausgabe, `api.jwt_secret`/`api.jwt_subjects`/`api.jwt_ttl_s`, `pyjwt`, E10, NZ9, N15, ALT12/ALT13, RIS18). ST7 von 7 auf 10 Anforderungen und von 2 auf 3,5 h |
| 8 | 2026-12-10 | Fresh-Eyes-Runde 1 (1 Blocker, 11 Major, 3 Nit; `~/.hermes/reviews/skillagent/SPEC-2026-12-10-r1.md`) eingearbeitet: Sitzungsname als Dateiname (R87, N16, N3, RIS21), Statuszeile auf den Bauzustand, `cloud`-Messwert in §5.1, JWT in jedem Betrieb plus `Host`-Prüfung (R81, R88, RIS20), NZ2 präzisiert, Lauf im Arbeitsfaden (R89, `api.max_concurrent_runs`), `wartet_freigabe` einheitlich als `stop_reason` statt 409 (R80, §4.3), geschützte Pfade aufgezählt (R81), „strukturgleich" statt „byte-gleich" (NZ10, R77), Sitzungspräfix und gemeinsame Sperre (R90), Nutzen und Erfolgsmaßstab in §1.1, ST4 auf 18, §10.2 auf E1–E10, Codetabelle in §6.9. Der Befund „Maskierungsrest in R81" war ein Artefakt des Berichts, nicht des Dokuments |
| 9 | 2026-12-10 | Fresh-Eyes-Runde 2 (1 Blocker, 3 Major, 4 Nit) eingearbeitet: JWT nur auf den FastAPI-Pfaden, A2A-Card und `/rpc` behalten `a2a.token` (R81, §4.4) — der Blocker; `--http` und `--mcp` schließen einander aus (R91); Sitzungsdatei an `sub` gebunden (R92, §4.4); Fassade mit `GET /v1/models` und OpenAI-Fehlerformat (R93, R94, NZ8); zweiter Erfolgsmaßstab mit dem `openai`-SDK (§1.1, §12.3); Routing-Block um die Fassade ergänzt; `mcp`-Begründung auf die Serverseite eingeschränkt; `--ttl` in Sekunden mit Vorrang vor `api.jwt_ttl_s`; Kürzung auf den fertigen Dateinamen bezogen. ST7 auf 18 Anforderungen und 5,5 h |
| 10 | 2026-12-10 | Die drei Fragen beantwortet, E11 und E12 eingetragen, ST7 freigegeben und gebaut |
| 11 | 2026-12-10 | Nach Franks Frage nach der Herkunft: NZ8 ist **keine Entscheidung**, sondern meine Setzung aus Revision 7 (beim Einarbeiten von „beides“). Als offene Frage nachgetragen, mit drei baubaren Formen; `stream: true` → 422 bleibt heutiges Verhalten, bis du entschieden hast |
| 12 | 2026-12-10 | Streaming beauftragt (Antwort „c“): §6.14 mit R95–R101, Invariante N17, E13, ALT15/ALT16, RIS22–RIS24, ST8 |
| 13 | 2026-12-10 | Runde 3 (1 Blocker, 5 Major, 4 Nit): Widerspruch R85/R94 gegen R96 aufgelöst (stream ist ab ST8 kein Fehler), `api.stream_ping_s` in §5, NZ8/N14/E9 auf den Stand von E13, N17 eingeschränkt und einsortiert, R101 um die Prüfungen vor dem Strom ergänzt, R99 trägt das Fehlerobjekt aus R94, R102 (Messung bis zum ersten Byte) und R103 (Last und sofort geöffnete Verbindung) neu, RIS25, §14 und Historie nachgezogen |
| 14 | 2026-12-10 | Antwort „c“ auf die Streaming-Frage von `/chat`: `/chat` streamt ebenfalls, mit Werkzeugereignissen (§6.14 R104–R107), Invariante N18, E14, ALT17 |
| 15 | 2026-12-10 | Runde 4 (1 Blocker, 6 Major, 2 Nit): Feldschema für `/chat` in §4.4 (Blocker), R79 darauf bezogen, `max_turns`/`wartet_freigabe` als Endzustände statt Fehler (R99), `stream: true` in R05 erlaubt, §4.4-Reste auf ST8 gezogen, Ereigniskatalog mit `status` und `[DONE]` (R104), Abschluss und Fehlerform vereinheitlicht (R96, R107), Frist `api.run_deadline_s` und `api.max_queued_streams` (R103, §5), Präambeltext und `finish_reason` geregelt (R98) |
| 16 | 2026-12-10 | Runde 5 (1 Blocker, 2 Major, 3 Nit): „Frist" aus der Fehlerliste in R99 gestrichen und als Endzustand geführt, `frist` in die `finish_reason`-Liste (R96), Status-Ereignis ausdrücklich nur auf `/chat` (R96, R103), 429 je Weg (OpenAI-Objekt bzw. deutsches `fehler`), Frist gilt jetzt für Strom **und** JSON-Weg (R103), N17 um den Fehlerabschluss ergänzt, §14 auf Revision 16 |
| 17 | 2026-12-10 | GAUNTLET: `scripts/check_terms.py` prüft, ob dasselbe Literal in einer Zeile als Fehler und in einer anderen als Erfolg steht (Kopie aus der Skill, mit Drift-Test). Grund: fünf Runden mit je einem Blocker derselben Klasse |
| 18 | 2026-12-10 | Runde 6 (1 Blocker, 2 Major, 3 Nit): Fassade kennt nur `finish_reason`, kein `stop_reason` und keine `werkzeuge` (R84, §4.4) — der Blocker; `api.allowed_hosts` für den Betrieb hinter einem Ingress (R88, §5, RIS20); R97 gilt für alle drei SSE-Wege einschließlich A2A; Sitzungsdatei-Zeile korrigiert; §11 sagt, dass die Neuschätzung für den gebauten Teil aufgegeben ist; ALT9 nennt Auftrag und Zitat |
| 19 | 2026-12-10 | Befunde beider Läufe auf `glm-5.3-flash` (7 Major, 5 Nit) eingearbeitet: Sitzungsschlüssel mit Hash gegen Kollision (R108, Blocker-Kandidat der Runde), Wiki-Schreibsperre (R109, §4.2), begrenzte Warteschlange und Frist ab Anfrageeingang (R110, `api.max_queued_requests`), Abbruch endet beim nächsten Zugsende (R100), `Host`-Platzhalter `*` für den Port (R88/§5), `/health` hinter Ingress nur Statuscode (R77), `a2a --stream` in R66a nach ST8, NZ8 auf die verbleibenden Endpunkte gekürzt, RIS10 um die Neustart-Kosten, RIS22 um die ungeprüfte Kommentar-Verträglichkeit; ST8 auf 16 Anforderungen und 11,5 h |
| 20 | 2026-12-10 | Runde 7, zwei Läufe auf `glm-5.3-flash`: `api.max_queued_streams` auf `api.max_queued_requests` vereinheitlicht (R103, RIS25 — der Befund beider Läufe), Statuszeile und §14 auf R95–R111, Schätzung im Absatz auf 11,5 h, §4.4 und R92 auf das Hash-Format aus R108, R66-Zelle getrennt und der `--stream`-Interop als eigene Anforderung R111, R102 misst die Obergrenze, RIS10 nennt den Repair-Lauf, RIS26 beide Wege, §12.3 auf §1 |
| 21 | 2026-12-11 | Auf Franks „Beide Wege": §6.6 nennt zwei Leser; R112–R117 (Erkennung am Inhalt, Namensprüfung nach der Spezifikation, Trefferwörter aus der Beschreibung, sichtbare Grenze für `scripts/`, Format in `skill_list`, kein Ausführungsweg); E15 mit Franks Satz; ST8 wächst auf 23 Anforderungen und 13 h |
| 22 | 2026-12-11 | Review-Befunde zu Revision 21: Status überall gleich (R95–R111 gebaut, R112–R117 im Bau), Schätzung im Absatz auf 13 h, Längenregel des `sub`-Präfixes (≤ 29 Zeichen), ALT3 als ungeprüft markiert, §14, ALT9 und GAUNTLET-Zeile berichtigt |
| 23 | 2026-12-11 | Franks drei Antworten als E16: Ausführung nur im Container ohne Netz und nur lesend, jeder MCP-Server nutzbar, Blaupause mit minimalen Änderungen. N3 um den Ausführungsweg erweitert; §6.15 (R118–R126, R138), §6.16 (R127–R133), §6.17 (R134–R137); §5 um `run.*` und `mcp.*.transport`/`auth`; ST9 (14 h) und ST10 (18 h) |
| 24 | 2026-12-11 | Review-Befunde zu Revision 23: §14/§15 auf Revision 24, die Ausgabefrage als offene Frage gestellt, Freigabevermerk nur im Speicher plus `tools.log` (R123), JWT-Risiko RIS27, R138 hinter R137, ST8-Zeile nennt den Bauzustand, Warnfelder im toleranten Leser (R113) |
| 25 | 2026-12-11 | Ausgabefrage entschieden („ein Ausgabeordner je Sitzung, danach übernimmt der Agent die Dateien"): `/out` als tmpfs, Übernahme mit Pfad- und Größengrenzen und eigener Freigabe (R139–R142), fünf `run.out_*`-Schlüssel in §5, ST9 auf 19 Anforderungen und 17 h, E17 |
| 26 | 2026-12-11 | Review-Befunde zu Revision 25: Bauzustand an allen vier Stellen gleich (R95–R117 gebaut), §14 auf Revision 26 mit R139–R142 im Freigabegesuch, ST9 auf 18 Anforderungen korrigiert, Messzusage für ST8 als nicht eingelöst benannt, Datumsfeld auf Revision 26 gezogen, Wächter-Literal `status` durch `wartet_freigabe` ersetzt |
| 27 | 2026-12-11 | Review-Befunde zu Revision 26: §4.3 nennt vier freigabepflichtige Wirkungen statt zwei (Blocker gegen R123/R140), R75 entsprechend erweitert, R132 mit fester Serverliste, ALT18 und ALT19 ergänzt, E8 um den Streamvermerk, Strukturbaum um `sse`, Verweis §4.1/R62 auf R62 (§6.9) berichtigt |
| 28 | 2026-12-11 | Review-Befunde zu Revision 27: §14 auf Revision 28, GAUNTLET nennt die Netz-Ausnahmen und `evidence/ST10.md`, Servername `mcp-server-time` mit Paket und Start, `run.max_parallel` für gleichzeitige Läufe (R121, §5), `skillagent doctor` und `skillagent pull-image` als Unterbefehle der bestehenden CLI, ALT3 entdoppelt |
| 29 | 2026-12-11 | Review-Befunde zu Revision 28: ST5-Ausnahme (kein RED-Beleg) in der Stufentabelle sichtbar, `mcp.port` in §5, MCP-Schlüssel auf eine Ebene (`mcp.servers.<name>.transport`/`.auth`), R121 mit getrennten Endwerten `timeout`/`budget`, neue R143 für die Warteschlange der Sandbox (`run.max_parallel`), R31 auf das gemessene Korpus bezogen, R94-Streamfall als historisch markiert, ALT5 auf die Messung gestützt |
| 30 | 2026-12-11 | Review-Befunde zu Revision 29: Statusdrift behoben (ST9/ST10 gebaut, belegt, gepusht), Freigabe als E18 mit wörtlichem Beleg nachgetragen, §10.2 und §14 auf Abnahme gestellt, Vertragsumfang R118–R143, R143 an das Ende der §6.15-Tabelle sortiert, §11-Kopf nennt die ST5-Ausnahme |
| 31 | 2026-12-11 | Zweiter Review-Lauf: R144 (SDK-Strom), R145 (A2A-Frist und Vorrang), R134 ohne „Freigabemodus", R146 (flock) mit RIS28, R25 mit Kürzungshinweis, `run.queue_deadline_s` (R143), R140 mit Übernahmefreigabe |
| 32 | 2026-12-11 | Befund aus dem Mutantenlauf: R147 (`api.queue_wait_s`, 503 nach Ablauf) mit RIS29; R110 nennt die Grenze; Test für die Warteschlange prüft die Entscheidung jetzt ohne blockierenden Anfragefaden |
| 33 | 2026-12-11 | Zwei Mängel aus dem Lauf `raetsel-fr-2`: R148 (Prompt-Regel gegen Wiedergabe und für `Output format`), R149–R151 (Kurzfassung, `full`, Agent-Skills ohne `Output format`), R152 (Echtlauf als Abnahme), R33 auf die Kurzfassung bezogen, ALT20/ALT21, RIS30, ST11, E19. Review Runde 1 (0 Blocker, 2 Major, 5 Nit): R115/R117 auf den gebauten Stand von ST9 gebracht, R31 und R33 stufengenau gefasst, R148 um die Ausnahme für die Antwortabschnitte ergänzt, RIS22-Satzfehler behoben, RIS-Tabelle sortiert; Befund 1 war ein Berichtsfehler (R147 steht bereits in §6.14 mit Stufe ST8). Runde 2 (0 Blocker, 5 Major, 4 Nit): Statuszeile zitiert jetzt 441 Tests aus `evidence/ST10.md` und Commit `6cb956d`, R58-Abweichung auf Profil `local` im Status genannt, R139 beschreibt den gebauten `/out`-Mount statt `tmpfs`, R94 um 429/503 ergänzt, R145 grenzt `run.budget_s` ab, R146 nennt alle Betriebsarten, R110-Stufenzelle repariert. Offen bleiben nur Messungen in der EVIDENCE (R102 Erstes-Byte, Skip-Grund-Differenz). Runde 3 (0 Blocker, 2 Major): §10.2 auf E11–E19 gezogen, R58-Abweichung je Profil in der Statuszeile getrennt; E20 für das Löschen der Beispielordner, R58 verweist auf `evidence/ST-G.md` |
| 34 | 2026-12-11 | §6.18 ergänzt: Was ST11 ändert, in einfacher Sprache — gemessene Zahlen des Laufs `raetsel-fr-2`, Vorher/Nachher-Tabelle, Ablauf, Grenzen, Abnahme. Keine Anforderung geändert. Auslöser: Franks Satz „nichts von dem wirklich erklärt was passiert … nicht für einen Menschen" |
| 35 | 2026-12-11 | §0 „In einfacher Sprache" ergänzt: was das System ist, wie ein Lauf abläuft, was die Teile tun, was es nicht tut, wie die Stufen zusammenhängen. Keine Anforderung geändert. Auslöser: Franks „Komplett!" auf die Frage, ob nur die neue Stelle oder das ganze Dokument verständlich werden soll |
| 36 | 2026-12-11 | E20 mit Nachtrag: die drei Blaupausen-Konfigurationen aus R137 sind zurückgeholt (`examples/configs/notizen.toml`, `skill-runner.toml`, `doku-assistent.toml`); R152 bleibt als Kriterium unverändert, zwei weitere Echtläufe gemessen (`raetsel-fr-3`, `raetsel-fr-4`). Auslöser: „Ja, hol sie zurück" und „Kriterium bleibt erstmal. Messe trotzdem" |
| 37 | 2026-12-11 | R153 eingeführt und ST11 gebaut: der Agent prüft die Pflichtabschnitte aus `Output format` und fordert genau einmal nach. Beleg: Echtlauf `raetsel-fr-13` mit 557 Zeichen und fünf von fünf Abschnitten (`evidence/ST11.md`). Auslöser: „Setze 1 um" |
| 38 | 2026-12-11 | Abnahme von Stufe 11 als E21 mit wörtlichem Beleg nachgetragen; Status, §10.2 und §14 darauf gezogen |
| 39 | 2026-12-11 | Zwei offene Messungen nachgeholt: R102 mit Zahl (erstes Byte 0,00 s, Lebenszeichen 15,00 s und 30,01 s bei stummem Modell, `evidence/ST8.md`), Skip-Gruende in `ST8.md` und `ST-G.md` namentlich benannt. Der Proxy-Fall aus R102 bleibt offen |

Messwerte aus ST2 (R31, Ausgabelänge `skill_list`): **2225 Zeichen** für die 14 Skills des
echten skiLL.Md-Korpus (Commit vom 2026-12-10), 0 Warnungen, 14/14 mit 13 Pflichtabschnitten.
Messung: `scripts/measure_corpus.py` gegen einen Klon von `sf-scalar/skiLL.Md`.
