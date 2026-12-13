# EVIDENCE — gpt-oss:120b statt glm-5.3-flash

Datum: 2026-12-11
Anlass: Franks Auftrag „jetzt ersetze glm 5.3 durch gpt-oss-120b"

## 1. Aufbau

| Rolle | Port | Modell | Konfiguration |
|---|---|---|---|
| `uebersetzer` | 8831 | `gpt-oss:120b` | `ueb-oss.toml` |
| `raetsel` | 8832 | `gpt-oss:120b` | `rae-oss.toml` |
| Orchestrator | — | `gpt-oss:120b` | `orc-oss.toml`, `farm-oss.toml` |

Alle über `https://ollama.com/v1` (Ollama Cloud), `max_tokens = 3000`. Die glm-5.3-Arbeiter auf
8821/8822 und der Nemotron-Orchestrator sind beendet.

**Hinweis zum Modell:** `gpt-oss:120b` ist ein Denk-Modell. Es schreibt zuerst in ein Feld
`reasoning` und erst danach in `content`. Mit `max_tokens = 20` kam nur `reasoning` zurück und
`finish_reason: "length"` — der Lauf hätte eine leere Antwort ergeben. Mit 600 Token kam
`content: "bereit"`. Deshalb `max_tokens = 3000`; die Kosten je Lauf sind entsprechend höher als
bei glm-5.3-flash.

## 2. Orchestrator mit Farm: zwei Läufe, beide sauber

| Lauf | `farm_dispatch` | Teile | Ergebnis | Antwort |
|---|---|---|---|---|
| `oss-fr-3` | 2× (1 Fehlversuch, dann 1×) | `uebersetzer` ok 2,0 s + `raetsel` ok 6,8 s | `10507f277fb5` | richtig (36), vier Abschnitte vom Code |
| `oss-fr-4` | 2× (1 Fehlversuch, dann 1×) | `uebersetzer` ok 2,0 s + `raetsel` ok 6,7 s | `d28c7411b5b4` | richtig (36), vier Abschnitte vom Code |

Beide Teile in einem Aufruf, Dauer 6,7 s bei 8,7 s Teilsumme — parallel. Alle drei Lauf-Ordner
enthalten `auftrag.json`, `teile.jsonl` und `ergebnis.md`.

## 3. Zwei Fehler in meinem Code, die dabei auffielen

1. **Fette Überschriften wurden nicht erkannt.** `gpt-oss` schrieb `**Auftrag**` statt
   `## Auftrag`; `zerlege()` kannte nur Raute-Überschriften, deshalb stand im ersten Lauf
   „Ergebnis: keine Zusammenfassung", obwohl das Modell Text geliefert hatte. Jetzt gelten
   `#`, `**…**`, `__…__` und `Name:` als Überschrift (`test_e22_zerlege_erkennt_fette_ueberschriften`).
2. **Ohne Verteiler-Aufruf konnte das Modell Teile behaupten.** In `oss-fr-2` rief `gpt-oss`
   `farm_dispatch` **gar nicht** auf und schrieb „Arbeiter: uebersetzer, Zustand: bereit, Dauer:
   kurz" — erfunden. Vorher ließ die Nachbereitung den Text unverändert, wenn kein Lauf vorlag.
   Jetzt steht dort „keine Teile gelaufen" und „kein Teil gelaufen: der Orchestrator hat
   farm_dispatch nicht aufgerufen" (`test_e22_ohne_verteiler_keine_teile_behaupten`).

## 4. Arbeiter zu Arbeiter mit `gpt-oss:120b`

| Richtung | `a2a_send` | Ergebnis übernommen | Antwort |
|---|---|---|---|
| `ueb` (8831) → `rae` (8832) | ok, 836 ms | **nein** | nur „Übersetzung"/„Wortlaut", die 36 fehlt |
| `rae` (8832) → `ueb` (8831) | ok, 6483 ms | — | fragt nach dem Satz, den es selbst hätte mitschicken müssen |

Beim ersten Fall hat der Rätsel-Arbeiter geantwortet („Du bist die Zahl **36** …", Aufgabe
`58ec5865…`, `TASK_STATE_COMPLETED`), der Übersetzer hat es aber nicht in seine Antwort übernommen.
Beim zweiten Fall hat der Rätsel-Arbeiter den Auftrag **ohne den Rätseltext** verschickt —

> „Bitte übersetze den französischen Satz auf dieser Seite ins Deutsche."

Der Übersetzer antwortete zu Recht, er finde den Satz nicht. Der Weg funktioniert, der Inhalt ging
verloren.

## 5. Vergleich der drei Modelle

| Modell | Orchestrator: beide Teile je Lauf | Arbeiter→Arbeiter Richtung 1 | Ergebnis übernommen | Richtung 2 |
|---|---|---|---|---|
| Nemotron-3.5-Bolt-E4B | 3 von 6 (nur mit altem Werkzeug) | ok, 4,7 s | nein | nicht ausgelöst |
| glm-5.3-flash | 4 von 6 in einem Aufruf, 6 von 6 beide Teile | ok, 1,8 s | **ja** | **ja**, 3,6 s |
| gpt-oss:120b | 2 von 3 in einem Aufruf | ok, 0,8 s | nein | ausgelöst, Inhalt verloren |

## 6. Offen

- **Nur drei Läufe je Modell**, kein Wiederholungslauf für eine Streuung.
- **`max_tokens = 3000` ist eine Setzung von mir**, kein Messwert: bei 600 Token war die Antwort
  noch vollständig; ob 1500 reicht, ist ungemessen.
- **Der Orchestrator hat je Lauf einen Formatfehler** (1 von 2 Aufrufen abgewiesen). Die
  Fehlermeldung führt ihn jeweils zum richtigen Format; ob das bei anderen Aufträgen auch greift,
  ist ungemessen.
