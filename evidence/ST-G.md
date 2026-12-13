# EVIDENCE — Stufe G (GAUNTLET-Ende, README, Echtlauf, Push)

Datum: 2026-12-11
Stufe: G (SPEC Revision 20), Anforderungen R58, R69; GAUNTLET nach §13
Umfang: ST1–ST8 sind gebaut; ST8 (Streaming, R95–R111) kam nach dieser Stufe hinzu und ist in
`evidence/ST8.md` belegt.

## 1. Echtlauf R58/R69 — beide Profile

Frage: „Wann startet der Kurs?“ · Daten: `examples/notes` (3 Dateien) · Skript:
`scripts/live_run.py <profil>`

### Profil `local` (llama-swap, `Nemotron-3.5-Bolt-E4B`)

```
profil: local
modell: Nemotron-3.5-Bolt-E4B
endpunkt: http://127.0.0.1:8080/v1
stop_reason: stop
werkzeugfolge: ['search_notes', 'read_note']
antwort: Der Kurs "Agenten von Grund auf" startet am 12. Januar 2027.
kurs_erwaehnt: True
```

### Profil `cloud` (`https://ollama.com/v1`, `deepseek-v4.1-flash:1017`)

```
profil: cloud
modell: deepseek-v4.1-flash:1017
endpunkt: https://ollama.com/v1
stop_reason: stop
werkzeugfolge: ['list_notes', 'memory_search', 'read_note', 'read_note']
antwort: Der Kurs **„Agenten von Grund auf“** startet am **12. Januar 2027** (online).
        Das steht in der Notiz `kurs.txt`.
kurs_erwaehnt: True
```

### Echtlauf des Stroms (`scripts/stream_live.py`) — beide Profile, beide Wege

| Profil | `/chat` | Fassade | Text |
|---|---|---|---|
| `local` | 19 Ereignisse in 6,2 s, `start` → Werkzeuge → `token` → `ende` → `[DONE]` | 39 Rahmen in 5,2 s, `finish_reason: stop`, alle `object` korrekt | „Es gibt keine .txt-Dateien im Notizverzeichnis.“ |
| `cloud` | 19 Ereignisse in 4,3 s, gleiche Reihenfolge | 42 Rahmen in 8,3 s, `finish_reason: stop`, alle `object` korrekt | „Es gibt keine .txt-Notizen im Notizverzeichnis.“ |

Lebenszeichen: in beiden Echtläufen 0 Pings, weil das Modell nie länger als
`api.stream_ping_s` schwieg. Die Ping-Fälle sind durch Tests mit künstlichem Schweigen belegt.

### Abgleich mit R58

R58 verlangt die Folge `list_notes` → `read_note` → Prosa-Antwort.

| Profil | Werkzeugfolge | Bewertung |
|---|---|---|
| `cloud` | `list_notes` → `memory_search` → `read_note` → `read_note` | erfüllt; `memory_search` zusätzlich, `read_note` doppelt (Modellwahl), ohne Schaden |
| `local` | `search_notes` → `read_note` | **Abweichung**: das Modell wählte `search_notes` statt `list_notes`. Beide Werkzeuge lesen nur; die Antwort ist richtig und belegt (`12. Januar 2027`) |

Die Abweichung ist eine Wahl des Modells, kein Fehler des Codes: beide Werkzeuge stehen im
Schema, beide liefern dasselbe Ergebnis. R58 im Wortlaut „über `list_notes`“ ist damit auf
`local` nicht wörtlich erfüllt. Das ist hier festgehalten, nicht geglättet.

## 2. GAUNTLET (§13)

| Schicht | Befehl | Ergebnis |
|---|---|---|
| Testlauf | `uv run pytest -q` | **342 passed**, 1 skipped, 4 deselected. Der eine Skip ist `tests/test_a2a.py::test_r66_interop_with_the_official_client` — Grund: `a2a`-CLI nicht installiert (R66 a). Später kam mit Stufe 8 ein zweiter Skip derselben Ursache hinzu (R111, `tests/test_stream.py`), deshalb meldet der heutige Lauf 2 skipped bei 470 Tests; die Differenz ist der Test aus Stufe 8, nicht ein anderer Grund |
| Testgesundheit | dreimal derselbe Lauf | dreimal 342 passed, gleiche Zahl (nach dem Beseitigen einer Störung, siehe unten) |
| Typen | `uv run mypy --strict src` | 0 Fehler, 17 Dateien |
| Lint | `uv run ruff check .` | 0 Befunde |
| Abdeckung | `uv run pytest --cov=skillagent` | **100 %**, 2171 Anweisungen, 0 verfehlt |
| Mutation | `bash scripts/mutants.sh` | **54 von 54 getötet**, 0 Überlebende, 0 Hänger |
| Echtlauf | beide Profile (Abschnitt 1) | Werkzeugfolge und Antwort oben |
| Interop A2A | R66 (b) | Zwei-Agenten-Lauf, `evidence/R66-zwei-agenten.md`; (a)/(c) und R111 entfallen, weil `a2a` nicht installiert ist |
| Geheimnisse | `git log -p --all` gegen `sk-…`, `ghp_…`, `OLLAMA_API_KEY=…` | 0 Treffer |
| SPEC-Struktur | `lint_spec_structure.py` | 41 Abschnitte, 213 IDs, keine offenen Verweise |
| Entscheidungen | `check_decisions.py SPEC.md` | „jede Entscheidung nennt eine Äußerung, eine Messung oder eine offene Frage“ |
| Schlüssel | `check_terms.py SPEC.md --keys` | jeder genannte `api.*`/`a2a.*`-Schlüssel steht in §5 |

### Störung, die der Abschluss aufgedeckt hat

Während ein Mutantenlauf im Hintergrund lief, habe ich die Testsuite **gleichzeitig** laufen
lassen. Beide benutzen denselben Arbeitsbaum; der Mutantenlauf ändert `src/` zwischen seinen
Läufen, und einzelne Tests scheiterten dadurch zufällig (413 statt 200, `http-anon-…` statt
`http-alice-…`). Der Fehler lag nicht in der Suite, sondern in meinem Zeitplan. Nach dem Beenden
des Mutantenlaufs und `git checkout -- .` lief die Suite dreimal hintereinander mit 342 passed.
Regel daraus: Mutantenlauf und Testlauf nie nebenläufig, und `mutants.sh` hält den Arbeitsbaum
zwischen seinen Läufen nicht frei.

## 3. README

`README.md` (englisch, N8): Zweck, Voraussetzungen, Installation, Aufrufe, Konfiguration samt
Vorrang und Tabelle (neu: `api.max_queued_requests`, `api.run_deadline_s`, `api.stream_ping_s`,
`api.allowed_hosts`, `api.hide_details`), Profile, Werkzeugtabelle mit Schreibmarkierung, Skills,
MCP, A2A, HTTP-API samt Streaming-Regeln, Sicherheitsmodell, **Grenzen** und Entwicklung.

Die Grenzen nennen jetzt: kein Freigabeweg im Serverbetrieb, keine Authentifizierung am
MCP-Server, unbegrenzter Zustand (mit Neustart-Kosten des Aufgabenspeichers), ein Faden je
Aufgabe, Stromfrist 30 s nur im A2A-Weg, kein Push, keine fremde Implementierung geprüft,
Abbruch endet beim nächsten Zugsende.

## 4. Push

| Punkt | Wert |
|---|---|
| Repository | `https://github.com/FBR65/skillagent` (privat) |
| Zweig | `master` |
| Stand | `cace38b4a975331955554b6b32fc7935f5533605` (102 Dateien) |
| Inhalt geprüft | `.gitignore`, `.python-version`, `LICENSE`, `README.md`, `SPEC.md`, `evidence`, `examples`, `pyproject.toml`, `scripts`, `src`, `tests`, `uv.lock` |

`.live/` (Sitzungen und Wiki der Echtläufe) steht in `.gitignore` und ist nicht im Repository.

## 5. Was offen bleibt

| Punkt | Stand |
|---|---|
| R58 auf `local` | Werkzeugfolge weicht ab (`search_notes` statt `list_notes`); Antwort richtig. Kein Codeeingriff, weil beide Werkzeuge zulässig sind — Feststellung, keine Reparatur |
| R66 (a)/(c), R111 | `a2a` und `a2a-serve` sind nicht installiert; Ersatz ist der Zwei-Agenten-Lauf. Grenze: beide Seiten eigener Code, die Lebenszeichen aus R97 sind gegen den offiziellen Client **nicht** geprüft |
| MCP-Server ohne Authentifizierung | nur Loopback; nicht beauftragt, in der README als Grenze genannt |
| Zustand wächst | Sitzungen, Aufgaben, Wiki-Seiten werden nicht automatisch gelöscht (RIS10); jeder Neustart schreibt zusätzlich Zeilen in `tasks.jsonl` |
| Abnahme | Stufe G ist gebaut und belegt; die Abnahme durch Frank steht aus |
