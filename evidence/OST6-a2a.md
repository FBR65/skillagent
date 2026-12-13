# EVIDENCE — Arbeiter zu Arbeiter ohne Orchestrator (a2a_send)

Datum: 2026-12-11
Anlass: Franks Auftrag „Jetzt noch ein Test, zwischen den Arbeitern sollte ja a2a_send gehen,
ohne Orchestrator"
Aufbau: `uebersetzer` auf `127.0.0.1:8811`, `raetsel` auf `127.0.0.1:8812`, beide als
`skillagent serve` aus `ueb.toml`/`rae.toml` mit `[a2a] peers = [...beide...]`. Kein Orchestrator,
kein `--farm`.

## 1. Richtung `uebersetzer` → `raetsel`: geht

Aufgabe per A2A an 8811 (`send_a2a.py`):

> Übersetze dieses Rätsel ins Deutsche: «Je suis un nombre à deux chiffres …». Danach soll der
> Arbeiter auf http://127.0.0.1:8812 das deutsche Rätsel lösen. Nutze dafür das Werkzeug
> `a2a_send`.

Protokoll des Übersetzers (`mem-ueb/tools.log`, Sitzung `5042be35…`):

```
skill_load  uebersetzen-franzoesisch   ok  0 ms
a2a_send    {"text": "Ich bin eine zweistellige Zahl …", "url": "http://127.0.0.1:8812"}  ok  4658 ms
```

Antwort des Rätsel-Arbeiters an den Übersetzer (aus dessen Werkzeugergebnis):

> Du bist die Zahl 36. (Aufgabe 61f24343-77ee-481b-8d50-360bc6341de4, Zustand TASK_STATE_COMPLETED)

Der Rätsel-Arbeiter hat die Aufgabe also selbst gelöst und über A2A zurückgegeben. Die Sitzung
`7bd8921b…` in `mem-rae/sessions/` zeigt Auftrag und Antwort im Klartext.

**Grenze:** Der Übersetzer hat das Ergebnis **nicht** in seine Antwort übernommen — er antwortete
mit „Übersetzung" und „Wortlaut" und ließ die 36 weg, obwohl sie im Werkzeugergebnis stand. Der
Weg funktioniert, das 4B-Modell nutzt ihn nur halb.

## 2. Richtung `raetsel` → `uebersetzer`: nicht ausgelöst

Aufgabe per A2A an 8812:

> Lass diesen französischen Satz vom Arbeiter auf http://127.0.0.1:8811 ins Deutsche übersetzen
> (nutze a2a_send) und löse dann das Rätsel: «Je suis un nombre à deux chiffres …»

Ergebnis: `a2a_send` **wurde nicht aufgerufen** (`mem-rae/tools.log` zeigt nur `skill_load`). Der
Arbeiter antwortete:

> Bitte gib mir den französischen Satz, den ich übersetzen soll. … **Lösung des Rätsels:** Die
> gesuchte Zahl ist **36**.

Er hat also selbst gelöst statt zu delegieren. Die Mechanik ist auf beiden Seiten dieselbe
(gleiches Werkzeug, gleiche `peers`-Liste), gemessen ist nur eine Richtung.

## 3. Was das für den Vertrag bedeutet

- **Der Weg Arbeiter → Arbeiter ist offen und funktioniert** (O2A/§12 verbietet nur die Route von
  der API zu einem Arbeiter, nicht den Weg zwischen Arbeitern).
- Im Farmbetrieb ist `a2a_send` **nicht** im Werkzeugsatz: `--farm` ersetzt es durch
  `farm_agents` und `farm_dispatch`, damit der Orchestrator nicht am Verteiler vorbeiarbeitet.
  Ohne `--farm` bleibt `a2a_send` verfügbar.
- Ein Test hält diese Grenze fest: `test_e20_arbeiter_hat_a2a_send_orchestrator_nicht`
  (ohne `--farm`: `a2a_send` da, `farm_dispatch` fehlt; mit `--farm`: umgekehrt).

## 4. Offen

- **Nur eine Richtung gemessen.** Ein zweiter Lauf mit klarerem Auftrag („Der Satz steht unten;
  delegiere ihn, ohne zu übersetzen") fehlt; ob das 4B-Modell dann delegiert, ist ungemessen.
- **Kein Token zwischen Arbeitern.** Die `peers`-Liste ist die Zulassung; für Rechner außerhalb
  von `127.0.0.1` gilt ORIS10 (https und `allow_remote`), geprüft ist das nicht.


## 5. Dasselbe mit glm-5.3-flash (Ollama Cloud)

Zwei zusätzliche Arbeiter, gleiche Skills, gleiche Bauart, andere Ports und Modell:
`ueb-glm` auf `127.0.0.1:8821`, `rae-glm` auf `127.0.0.1:8822`, je `peers` auf den anderen.

### Richtung `ueb-glm` → `rae-glm`: geht, und das Ergebnis wird übernommen

```
mem-ueb-glm/tools.log, Sitzung 9ffab234:
  skill_load  uebersetzen-franzoesisch                     ok      0 ms
  a2a_send    an http://127.0.0.1:8822                     ok   1843 ms
```

Antwort des Übersetzers enthält die Lösung des anderen Arbeiters:

> # Übersetzung … # Wortlaut … Zum Abschluss noch das Ergebnis des Arbeiters unter
> http://127.0.0.1:8822 … # Lösung des Arbeiters — **Lösung: 36**

Damit ist genau die Lücke geschlossen, die Nemotron offen ließ: der Aufruf **und** die
Übernahme. Nebenbei griff die Formatprüfung: der erste Versuch ließ „Übersetzung"/„Wortlaut"
weg, das System forderte einmal nach, danach standen beide Abschnitte.

### Richtung `rae-glm` → `ueb-glm`: geht auch

```
mem-rae-glm/tools.log, Sitzung 947aa253:
  a2a_send    an http://127.0.0.1:8821                     ok   3580 ms
```

Der Rätsel-Arbeiter ließ übersetzen und antwortete mit Übersetzung und Lösung (36). Der
Übersetzer-Arbeiter hat die Aufgabe angenommen (Sitzung `c1c01224`).

**Auffällig:** diese Antwort kam auf **Englisch** („Here is the translation … The answer is 36"),
der Auftrag war deutsch. Kein Fehler des Wegs, aber ein Sprachwechsel, den man im Betrieb sehen
muss.

## 6. Vergleich der beiden Modelle auf demselben Weg

| Modell | Richtung 1 (Übersetzer → Rätsel) | Ergebnis übernommen | Richtung 2 (Rätsel → Übersetzer) |
|---|---|---|---|
| Nemotron-3.5-Bolt-E4B | `a2a_send` ok, 4,7 s | **nein** | **nicht ausgelöst**, selbst gelöst |
| glm-5.3-flash | `a2a_send` ok, 1,8 s | **ja** | **ja**, 3,6 s |

Der Weg Arbeiter → Arbeiter ist bei beiden Modellen offen (gleiches Werkzeug, gleiche
`peers`-Liste). Ob er genutzt und das Ergebnis eingebaut wird, hängt am Modell.
