# EVIDENCE — Stufe G (GAUNTLET-Ende, README, Echtlauf, Push)

Datum: 2026-12-10
Stufe: G (SPEC Revision 5), Anforderungen R58, R69; GAUNTLET nach §13

## 1. Echtlauf R58/R69 — beide Profile

Frage: „Wann startet der Kurs?" · Daten: `examples/notes` (3 Dateien) · Skript:
`scripts/live_run.py`

### Profil `local` (llama-swap, `Nemotron-3.5-Bolt-E4B`)

```
modell: Nemotron-3.5-Bolt-E4B
endpunkt: http://127.0.0.1:8080/v1
stop_reason: stop
werkzeugfolge: ['search_notes', 'read_note']
antwort: Der Kurs "Agenten von Grund auf" startet am 12. Januar 2027. Der Kurs findet online statt.
```

### Profil `cloud` (`https://ollama.com/v1`, `deepseek-v4.1-flash:1017`)

```
modell: deepseek-v4.1-flash:1017
endpunkt: https://ollama.com/v1
stop_reason: stop
werkzeugfolge: ['list_notes', 'memory_search', 'read_note']
antwort: Der Kurs **„Agenten von Grund auf"** startet am **12. Januar 2027** und findet online statt. (Quelle: Notiz `kurs.txt`. Im Langzeitgedächtnis gab es dazu keine Einträge.)
```

### Abgleich mit R58

R58 verlangt die Folge `list_notes` → `read_note` → Prosa-Antwort.

| Profil | Werkzeugfolge | Bewertung |
|---|---|---|
| `cloud` | `list_notes` → `memory_search` → `read_note` | erfüllt; `memory_search` zusätzlich, ohne Schaden |
| `local` | `search_notes` → `read_note` | **Abweichung**: das Modell wählte `search_notes` statt `list_notes`. Beide Werkzeuge lesen nur; die Antwort ist richtig und belegt (`12. Januar 2027`). |

Die Abweichung ist eine Wahl des Modells, kein Fehler des Codes: beide Werkzeuge stehen im
Schema, beide liefern dasselbe Ergebnis. R58 im Wortlaut „über `list_notes`" ist damit auf
`local` nicht wörtlich erfüllt. Das ist hier festgehalten, nicht geglättet.

## 2. GAUNTLET (§13)

| Schicht | Befehl | Ergebnis |
|---|---|---|
| Testlauf | `uv run pytest -q` | 244 passed, 1 skipped, 4 deselected |
| Testgesundheit | `uv run pytest -q -p randomly` zweimal | beide Male 244 passed, gleiche Zahl |
| Typen | `uv run mypy --strict src` | 0 Fehler, 16 Dateien |
| Lint | `uv run ruff check .` | 0 Befunde |
| Format | `uv run ruff format --check .` | 62 Dateien formatiert, 0 offen |
| Abdeckung | `uv run pytest --cov=skillagent --cov-report=term-missing` | 100 %, 0 verfehlt |
| Mutation | `bash scripts/mutants.sh` | **36 von 36 getötet**, kein Überlebender |
| Echtlauf | beide Profile (Abschnitt 1) | Werkzeugfolge und Antwort oben |
| Interop | R66 | Zwei-Agenten-Lauf, `evidence/R66-zwei-agenten.md`; fremder Client nicht installiert, Teil (a) entfällt mit diesem Grund |
| Geheimnisse | `git log -p --all` gegen `sk-…`, `OLLAMA_API_KEY=…`, `ghp_…` | kein Treffer |

## 3. README

`README.md` (englisch, N8): Zweck, Voraussetzungen, Installation, Aufrufe, Konfiguration samt
Vorrang und Tabelle, Profile, Werkzeugtabelle mit Schreibmarkierung, Skills, MCP, A2A,
Sicherheitsmodell, **Grenzen** (kein Freigabeweg im Serverbetrieb, keine Authentifizierung am
MCP-Server, unbegrenzter Zustand, ein Faden je Aufgabe, Stromfrist 30 s, kein Push, keine
fremde Implementierung geprüft, kein Modell-Streaming) und Entwicklung.

## 4. Push

| Punkt | Wert |
|---|---|
| Repository | `https://github.com/FBR65/skillagent` (privat) |
| Zweig | `master` |
| Stand | `dceedcca36d94a586b3808ea797df34ab83d3a33` |
| Inhalt geprüft | `.gitignore`, `.python-version`, `LICENSE`, `README.md`, `SPEC.md`, `evidence`, `examples`, `pyproject.toml`, `scripts`, `src`, `tests`, `uv.lock` |

`.live/` (Sitzungen und Wiki des Echtlaufs) steht in `.gitignore` und ist nicht im Repository.

## 5. Was offen bleibt

| Punkt | Stand |
|---|---|
| R58 auf `local` | Werkzeugfolge weicht ab (`search_notes` statt `list_notes`); Antwort richtig. Kein Codeeingriff, weil beide Werkzeuge zulässig sind — Feststellung, keine Reparatur. |
| R66 Teil (a)/(c) | `a2a` und `a2a-serve` sind nicht installiert; Ersatz ist der Zwei-Agenten-Lauf. Grenze: beide Seiten eigener Code. |
| MCP-Server ohne Authentifizierung | nur Loopback; nicht beauftragt, in der README als Grenze genannt. |
| Zustand wächst | Sitzungen, Aufgaben, Wiki-Seiten werden nicht automatisch gelöscht (RIS10), in der README genannt. |
