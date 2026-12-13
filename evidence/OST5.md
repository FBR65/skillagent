# EVIDENCE — OST5 (O32–O36): Orchestrator-Skill, Werkzeug, start/status/stop

Datum: 2026-12-11
Vertrag: `SPEC-FARM.md` Revision 10, §6.7
Freigabe: Franks Wort „Freigabe OST5" (2026-12-11)

## 1. Ergebnis

Der Orchestrator hat einen eigenen Skill ohne einen einzigen Arbeiternamen, das Werkzeug
`farm_dispatch` verteilt die Teile, und `skillagent farm start|status|stop` verwaltet die
Prozesse über PID-Dateien. Ein zweiter `start` startet nichts doppelt, `stop` lässt die Ablage
stehen, `status` zählt die Läufe.

## 2. RED

Kein sauberer RED — der Supervisor entstand vor den Tests. Zwei echte Fehler kamen durch die
Tests ans Licht und sind behoben:

1. `farm_dispatch` lieferte „keine Zusammenfassung", weil es die Teiltexte nicht weiterreichte.
2. `stoppe` meldete „hart beendet", obwohl der Prozess sauber beendet war: ein Zombie antwortet
   auf `kill(pid, 0)` mit Erfolg. Jetzt gilt ein Prozess mit Zustand `Z` in `/proc/<pid>/stat`
   als beendet.

## 3. GREEN — `tests/test_farm_supervisor.py`, 7 Tests, 0,8 s

| Anforderung | Prüfung | Ergebnis |
|---|---|---|
| O32 | `skills/farm-orchestrator/SKILL.md` nennt `farm_agents` und `farm_dispatch` und **keinen** Arbeiternamen (weder `uebersetzer`, `zahlenraetsel`, `quellen` noch `a0`/`a1`) | grün |
| O33 | `farm_dispatch` als Werkzeug: JSON-Teile, Ergebnis mit den vier Abschnitten, Teiltext enthalten, kein Token in der Ausgabe | grün |
| O33 | unbekannter Arbeitername endet als lesbarer Text `Fehler: …` mit der Liste der bekannten | grün |
| O34 | `start --dry-run` plant den Orchestrator mit `--registry` und meldet Arbeiter ohne Konfiguration als „keine Konfiguration" | grün |
| O34 | mit `--arbeiter name=pfad` entsteht ein zweiter Plan mit `--config pfad` | grün |
| O34–O36 | echter Prozess: `laeuft` erkennt ihn, `status` zeigt ihn, `stop` beendet ihn, PID-Datei verschwindet | grün |
| O35 | `stop` lässt die Lauf-Ordner stehen (`auftrag.json` bleibt) | grün |
| O36 | `status` zählt drei Läufe und nennt sie im Text | grün |

Handlauf im Terminal (`/tmp/farmprobe`):

```
$ skillagent farm start --dry-run --registry /tmp/farmprobe/farm.toml
orchestrator orchestrator   geplant
arbeiter     uebersetzer    keine Konfiguration
$ skillagent farm status --registry /tmp/farmprobe/farm.toml
Rolle       Name          Zustand   PID
orchestrator orchestrator  steht     -
Laeufe in der Ablage: 0
```

## 4. GAUNTLET

| Schicht | Befehl | Ergebnis |
|---|---|---|
| Testlauf | `uv run pytest` | **533 passed**, 2 skipped, 5 deselected (vorher 526) |
| Typen | `uv run mypy --strict src` | 0 Fehler, 27 Dateien |
| Lint | `uv run ruff check .` | All checks passed |
| Format | `uv run ruff format --check .` | 129 Dateien unverändert |

## 5. Grenzen

- **`start` startet den Orchestrator als Prozess, aber nicht ins Gespräch.** Der Prozess ist
  `skillagent farm serve` (die Schnittstelle aus OST4); Aufträge kommen über HTTP. Ein
  Terminal-Gespräch mit dem Orchestrator gibt es nicht — dafür fehlt der Werkzeugweg vom Modell
  zum `farm_dispatch`, der erst mit einem Modelllauf (OST6) geprüft werden kann.
- **Arbeiter brauchen eine eigene Konfiguration.** Ohne `--arbeiter name=pfad` startet kein
  Arbeiter; `status` und `start` sagen das, statt still nichts zu tun.
- **Kein Neustart bei Absturz.** `start` prüft nur, ob der Prozess läuft; ein abgestürzter
  Prozess wird beim nächsten `start` neu gestartet, aber nicht automatisch überwacht. Eine
  Aufsicht mit Neustart ist nicht Teil dieser Stufe.
- **Der Supervisor kennt keine Ports.** Er startet, was das Verzeichnis und die Konfigurationen
  sagen; ob der Arbeiter auf der URL im Verzeichnis lauscht, prüft er nicht. Das prüft
  `farm_agents` (Erreichbarkeit).
- **`RunStore` ist im Startpfad noch nicht gebaut.** Er wird in `A2AApp` gereicht, aber
  `farm serve` erzeugt ihn nicht; das bleibt offen und ist in `evidence/OST2.md` §5.1 benannt.

## 6. Dateien

- `skills/farm-orchestrator/SKILL.md` — neu, Orchestrator-Skill ohne Arbeiternamen
- `src/skillagent/farm_supervisor.py` — `Prozess`, `FarmSupervisor`, `zaehle_laeufe`
- `src/skillagent/farm.py` — `farm_dispatch` als zweites Werkzeug
- `src/skillagent/cli.py` — `farm start|status|stop`, `--dry-run`, `--arbeiter`
- `tests/test_farm_supervisor.py` — neu, 7 Tests
