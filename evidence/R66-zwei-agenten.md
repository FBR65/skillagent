# EVIDENCE — R66 ohne Fremdsoftware: zwei Agenten über A2A

Datum: 2026-12-10
Anforderung: R66 (Gegenprobe des A2A-Verkehrs ohne Installation fremder Software)

## 1. Was geprüft wird

Zwei echte `skillagent`-Instanzen auf getrennten Ports, jede mit eigener Fähigkeit und
eigenem Aufgabenspeicher. Agent B ist ein vollständiger Agent mit dem Werkzeug `a2a_send`
und ruft beide Peers als Werkzeug auf. Der Verkehr läuft über HTTP, nicht über einen
Funktionsaufruf.

| Prüfpunkt | Test | Ergebnis |
|---|---|---|
| Jede Karte nennt genau ihre eigene Fähigkeit | `tests/test_a2a_two_agents.py::test_two_agents_with_different_skills` | grün |
| B fragt A und C über `a2a_send`; beide Antworten kommen als Werkzeugergebnis an | derselbe Test (Antworten enthalten „RFC 7807" und „sichern") | grün |
| Jeder Peer bekommt genau seine Frage (keine Verwechslung) | derselbe Test (`api.fragen`, `db.fragen`) | grün |
| Ein toter Peer stoppt den lebenden nicht | `::test_one_dead_peer_does_not_stop_the_other` | grün |
| Peer mit echtem Skill-Korpus antwortet aus seinen eigenen Skills | `::test_a_specialist_uses_its_own_skill_corpus` | grün |
| Peer ohne passenden Skill sagt das | `::test_peer_without_matching_skill_says_so` | grün |

## 2. Echtlauf, Protokoll

`scripts/two_agents_live.py`:

```
Peer 8801: skillagent | Skills: ['api-design-rest'] | streaming: True
Peer 8802: skillagent | Skills: ['db-migration'] | streaming: True
-> 8801: TASK_STATE_COMPLETED | [api-design-rest] Pfade als Nomen, Fehler als RFC 7807.
-> 8802: TASK_STATE_COMPLETED | [db-migration] Vor jeder Migration sichern.
Stream-Ereignisse: ['task', 'artifactUpdate', 'statusUpdate']
Endzustand: TASK_STATE_COMPLETED
Fragen an api: ['Wie entwerfe ich Pfade?']
Fragen an db: ['Wie migriere ich?', 'Wie migriere ich?']
```

Die zweite Frage an `db` stammt aus der Streaming-Gegenprobe (zweiter Aufruf am selben Peer).

## 3. Fehler, den der Lauf gefunden hat

Die Karte meldete als `name` den Bind-Host („127.0.0.1") statt eines Agentennamens. Ursache:
`a2a.name` und `a2a.description` fehlten in `config.py`, obwohl §5.1 sie führt. Behoben:
`a2a_name` (Vorgabe `skillagent`), `a2a_description`, Umgebungsvariablen
`SKILLAGENT_A2A_NAME`/`SKILLAGENT_A2A_DESCRIPTION`, TOML `[a2a] name`/`description`.
Tests: `tests/test_a2a_card_name.py` (4 Fälle: Konfiguration, TOML, Umgebung, Vorgabe).

Genau diesen Fehler hätte ein Test mit einer Instanz nicht gefunden: Zwei Peers mit
verschiedenen Fähigkeiten machen sichtbar, dass die Karte den Agenten beschreiben muss und
nicht den Netzwerkanschluss.

## 4. Grenze dieser Prüfung (offen gesagt)

Beide Seiten sind eigener Code. Liest der Code die Spezifikation an einer Stelle falsch,
lesen beide Rollen sie gleich falsch, und der Test bleibt grün. Der Zwei-Agenten-Lauf prüft
das Verhalten der eigenen Umsetzung in beiden Rollen, **nicht** die Übereinstimmung mit einer
fremden Implementierung. Dafür bleibt der offizielle `a2a`-Client die einzige Gegenprobe; er
ist nicht installiert, und R66 Teil (a) entfällt damit mit diesem Grund.

## 5. GAUNTLET nach dieser Änderung

| Schicht | Ergebnis |
|---|---|
| Tests | 244 passed, 1 skipped, 4 deselected |
| Abdeckung | 100 % |
| Typen | `mypy --strict src`: 0 Fehler, 16 Dateien |
| Lint / Format | 0 Befunde |
| Mutation | **36 von 36 getötet** (M35 Kartenname ist der Host, M36 erstes Stream-Ereignis fehlt) |
