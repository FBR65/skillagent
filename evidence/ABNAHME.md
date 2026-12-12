# ABNAHME — zwei Agenten mit unterschiedlichen Skills und Anforderungen

Stand: SPEC Revision 32. Beide Läufe sind **echte Läufe** gegen echte Modelle, keine Nachstellung.
Sie haben zwei Fehler gefunden, die weder Review noch Mutation gefunden haben.

## Die zwei Agenten

| | Agent A „Prüfer" | Agent B „Fristen" |
|---|---|---|
| Konfiguration | `examples/configs/abnahme-pruefer.toml` | `examples/configs/abnahme-fristen.toml` |
| Profil / Modell | `local` / Nemotron-3.5-Bolt-E4B | `cloud` / deepseek-v4.1-flash:1017 |
| Skill | `vertragspruefung` (13 Abschnitte, keine Programme) | `fristen`/`protokoll-aus-fristen` (mit `scripts/frist.py`) |
| Werkzeuge | Notizen, Wiki, `write_note` mit Freigabe | `run_skill_script` im Container, Ausgabeübernahme |
| Anforderung | Vertrag lesen, Fristen/Beträge/Kündigung ziehen, Ergebnis als Notiz ablegen | Programm ohne Netz starten, `frist.txt` übernehmen, Tage nennen |

## Lauf A — Ergebnis

Frage: „Prüfe die Notiz mietvertrag: nenne die Fristen, die Beträge und die Kündigungsregel. Lege
das Ergebnis als Notiz mietvertrag-pruefung ab."

Auszug der Antwort:

```
**Fristen:** Mietbeginn 2027-01-01 · Erste Nebenkostenabrechnung 2027-12-31 ·
Zahlung der Kaution in voller Höhe 2027-03-31 · Kündigungsfrist drei Monate zum Monatsende
**Beträge:** 850,00 EUR · 210,00 EUR · 1.060,00 EUR · 2.550,00 EUR
**Kündigungsregel:** Mieter drei Monate, Vermieter sechs Monate, schriftlich
```

Alle sechs Zahlen und alle drei Daten stimmen mit der Notiz überein. Die geschriebene Notiz liegt
in `examples/agents/pruefer/notes/`, das Protokoll in `~/.local/share/skillagent-abnahme-pruefer/`
(`list_notes`, `write_note`, `read_note`, alle `ok`).

## Lauf B — Ergebnis

Frage: „Berechne mit dem Skill fristen die Tage bis zum 2027-01-12 und nenne das Ergebnis."

```
Antwort: **31**
(Ergebnis aus frist.txt: Stichtag: 2027-01-12, Tage: 31)
```

Übernommene Datei: `examples/agents/fristen/out/cli/18416-77631f/frist.txt`. Protokoll: zwei
abgelehnte Versuche (falsches Argument, falsches Programm), dann `ok: true` in 250 ms.

Die zwei Ablehnungen sind erwünschtes Verhalten, kein Fehler: das Modell probierte erst
`programm='frist.py'` (nicht in der Erlaubnisliste), dann `programm='scripts/frist.py'` (Pfad als
Programm). Beide Antworten nannten den Grund auf Deutsch, das Modell korrigierte sich selbst.

## Die zwei Fehler, die diese Läufe gefunden haben

1. **Ordnername ≠ Skillname.** Der Skill meldet `name: protokoll-aus-fristen`, liegt aber im
   Ordner `fristen`. Der Sandbox-Weg suchte `skills/<name>` und meldete „Skillordner fehlt", obwohl
   der Ordner da war. Behoben in `cli.py` (Zuordnung Name → geladener Pfad) und `sandbox.py`
   (Rückfall auf den Ordner mit `SKILL.md`). Tests:
   `test_st9_skill_folder_follows_the_loaded_path`, `test_st9_folder_search_without_mapping`.
2. **`write_note` schrieb ohne `.txt`.** `list_notes` und `search_notes` arbeiten auf `*.txt`; die
   geschriebene Notiz wäre unsichtbar gewesen. Behoben in `builtin.py`, Test
   `test_r15_write_note_gets_the_txt_extension`.

Beide Fehler waren im gebauten Stand, beide betrafen den Weg, den ein Nutzer zuerst geht. Kein
Review und kein Mutant hat sie gefunden — nur der Lauf.

## Gesamtstand nach der Abnahme

```
uv run pytest -q --cov=skillagent   458 passed, 2 skipped, 5 deselected
                                    Coverage 100 % (2751 Anweisungen)
uv run mypy --strict src            Success: no issues found in 20 source files
uv run ruff check .                 All checks passed!
uv run ruff format --check .        sauber
```

## Grenzen dieser Abnahme

- **Zwei Fälle sind kein Beweis für alle Fälle.** Sie belegen: Notizenweg, Schreibfreigabe,
  Containerlauf, Ausgabeübernahme, Selbstkorrektur nach Ablehnung. Sie belegen nicht: MCP-Werkzeuge
  im laufenden Chat, A2A zwischen zwei Instanzen, Strom an einen Browser.
- **Agent A lief auf dem lokalen Modell.** Das ist der langsamere Weg, aber der, der ohne
  Geheimnis auskommt. Agent B brauchte das Cloud-Profil, weil das lokale Modell die
  Werkzeugargumente für den Containerweg nicht stabil bildet.
- **Die Freigabe wurde im Lauf bestätigt** (Eingabe `j`). Ohne Freigabe endet der Schreibvorgang
  bei `wartet_freigabe` — das ist der geprüfte Serverweg, nicht dieser Lauf.
