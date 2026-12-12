# Rohprotokolle zum Drei-Agenten-Lauf

Diese Dateien sind **unveränderte Kopien** der Laufprotokolle vom 2026-12-12. Sie sind der Beleg
zum Bericht `evidence/PROTOKOLL-3-AGENTEN.md`; dort ist der Inhalt zitiert, hier steht er roh.

| Datei | Herkunft | Inhalt |
|---|---|---|
| `agent-uebersetzer.log` | `/tmp/lauf_1.log` | Frage und Antwort von Agent 1 (`uebersetzer-1`) |
| `agent-mathematiker-loesung.log` | `/tmp/lauf_2.log` | Frage und Antwort von Agent 2, Lösung im Text (`mathematiker-1`) |
| `agent-mathematiker-container.log` | `/tmp/lauf_2b.log` | Frage, Freigabeabfragen, Antwort von Agent 2, Probe im Container (`mathematiker-2`) |
| `agent-researcher.log` | `/tmp/lauf_3.log` | Frage und Antwort von Agent 3 (`researcher-1`) |
| `tools-uebersetzer.log` | `~/.local/share/skillagent-uebersetzer/tools.log` | Werkzeugspur Agent 1 |
| `tools-mathematiker.log` | `~/.local/share/skillagent-mathematiker/tools.log` | Werkzeugspur Agent 2 (drei Aufrufversuche) |
| `tools-researcher.log` | `~/.local/share/skillagent-researcher/tools.log` | Werkzeugspur Agent 3 |

## Was in den Protokollen steht und was nicht

- **Steht drin:** der Wortlaut von Frage und Antwort, die Freigabeabfragen der Sandbox, je
  Werkzeugaufruf Sitzung, Werkzeugname, Hash der Argumente, Erfolg und Dauer in Millisekunden.
- **Steht nicht drin:** die Werte der Umgebungsvariablen. Die Zeile „22 Variablen geladen" nennt
  nur die Anzahl; die Argumente der Werkzeuge erscheinen als Hash, nicht im Klartext (N5). Ein
  Geheimnis-Scan über diesen Ordner ergab keine Treffer.
- **Nicht enthalten:** der Modellname je Rahmen. Der steht in der Konfiguration
  (`examples/configs/agent-*.toml`) und im Bericht.

## Nachprüfen

```
cat evidence/protokolle/agent-uebersetzer.log
cat evidence/protokolle/tools-mathematiker.log
grep -c '"ok": true' evidence/protokolle/tools-*.log
```
