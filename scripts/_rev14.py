"""D5 = c: auch `/chat` streamt, mit Werkzeugereignissen (Revision 14)."""

import pathlib

p = pathlib.Path("SPEC.md")
t = p.read_text()


def ersetze(alt: str, neu: str) -> str:
    global t
    assert t.count(alt) == 1, alt[:90]
    t = t.replace(alt, neu)
    return t


# Kopf
ersetze(
    "Revision: 13 (Runde-3-Befunde eingearbeitet: R102, R103 neu; R85/R94 gegen R96 aufgelöst)",
    "Revision: 14 (D5 = c: auch `/chat` streamt; §6.14 um R104–R107 erweitert; E14)",
)
t = ersetze("Status: Revision 13 —", "Status: Revision 14 —")
t = ersetze("Offen: D5 (§10.2).", "Offen ist nur die Freigabe von ST8.")

# Ziele
t = ersetze(
    "ein fremdes Werkzeug, das nur `/chat/completions` kennt, kann diesen Agenten als Modell\neinsetzen.",
    "ein fremdes Werkzeug, das nur `/chat/completions` kennt, kann diesen Agenten als Modell\neinsetzen. Beide Wege können ihren Fortschritt als Strom liefern (Franks Antwort „c“), damit\nhinter Ingress und Rückspiegel keine Anfrage ohne Byte stehen bleibt.",
)

# Anforderungen: R104–R107 nach R103
zeile_r103 = [z for z in t.splitlines() if z.startswith("| R103 |")][0]
neu = "\n".join(
    [
        "| R104 | `POST /chat` mit `stream: true` antwortet `text/event-stream`; Ereignisse sind "
        "`data: {\"typ\":\"start\",\"sitzung\":…}`, dann `data: {\"typ\":\"token\",\"text\":…}` je "
        "Textstück, dann genau ein `data: {\"typ\":\"ende\",\"stop_reason\":…,\"schritte\":…,"
        "\"werkzeuge\":[…]}`. Ein Strom ohne `start` oder ohne `ende` gilt als Fehler | ST8 |",
        "| R105 | Werkzeugereignisse sind sichtbar: vor jedem Werkzeugaufruf "
        "`data: {\"typ\":\"werkzeug\",\"name\":…,\"phase\":\"start\"}`, danach dasselbe mit "
        "`phase:\"ende\"` und `ok`; der Werkzeugtext erscheint **nicht** als `token`. Damit sieht "
        "der Aufrufer auch während einer langen Werkzeugkette Fortschritt (R97) | ST8 |",
        "| R106 | Das `ende`-Ereignis trägt, was die JSON-Antwort aus R78 trägt: `stop_reason`, "
        "`schritte`, `sitzung`, `werkzeuge` mit `name`, `ok`, `ms`; ein Aufrufer kann den Strom "
        "also ohne zweiten Aufruf auswerten | ST8 |",
        "| R107 | `/chat` mit `stream: true` durchläuft vor dem ersten Byte dieselben Prüfungen wie "
        "der JSON-Weg (R79, R81, R87, R88), sendet Lebenszeichen nach R97 und beendet Fehler nach "
        "dem ersten Byte mit `data: {\"typ\":\"fehler\",\"message\":…,\"code\":…}` und `data: [DONE]`; "
        "die Warteschlange aus R103 gilt für beide Ströme | ST8 |",
        ""
    ]
)
t = t.replace(zeile_r103, zeile_r103 + "\n" + neu.rstrip("\n"))

# Invariante
zeile_n17 = [z for z in t.splitlines() if z.startswith("| N17 |")][0]
t = t.replace(
    zeile_n17,
    zeile_n17
    + "\n| N18 | Beide Ströme tragen denselben Inhalt: was das `ende`-Ereignis von `/chat` meldet, "
    "ist dasselbe, was die JSON-Antwort ohne `stream` liefert (R78, R106) |",
)

# Entscheidung E14
zeile_e13 = [z for z in t.splitlines() if z.startswith("| E13 |")][0]
t = t.replace(
    zeile_e13,
    zeile_e13
    + "\n| E14 | 2026-12-10 | Auch `POST /chat` streamt, mit Werkzeugereignissen (D5 = c). Franks "
    "Wort: „D5 c“ | §6.14, R104–R107, N18, ST8, ALT17 |",
)

# Alternative
zeile_alt16 = [z for z in t.splitlines() if z.startswith("| ALT16 |")][0]
t = t.replace(
    zeile_alt16,
    zeile_alt16
    + "\n| ALT17 | `/chat` nur als JSON, Streaming ausschließlich in der Fassade | Durch D5 = c "
    "verworfen: derselbe Proxy bricht auch den JSON-Weg ab; und nur der Strom kann Werkzeugschritte "
    "zeigen, die JSON-Antwort erst am Ende |",
)

# Stufe ST8
t = ersetze(
    "| ST8 | Streaming: Strom im Modell-Client, SSE in der Fassade, Lebenszeichen, Last, Fehler im "
    "Strom, Abbruch durch den Client, Messung bis zum ersten Byte | R95–R103 | etwa 6 h für 9 "
    "Anforderungen |",
    "| ST8 | Streaming: Strom im Modell-Client, SSE in Fassade **und** `/chat` (mit "
    "Werkzeugereignissen), Lebenszeichen, Last, Fehler im Strom, Abbruch durch den Client, Messung "
    "bis zum ersten Byte | R95–R107 | etwa 8 h für 13 Anforderungen |",
)

# Offene Fragen: D5 schließen
zeile_d5 = [z for z in t.splitlines() if z.startswith("| D5 |")][0]
t = t.replace(zeile_d5 + "\n", "")
t = ersetze(
    "Stille ist keine Freigabe. Gegeben am 2026-12-10: „tools werden nicht durchgereicht“, „ich folge dem Vorschlag“, „Freigabe ST7“, „D4 c“. Offen ist nur noch, ob auch `/chat` streamt.",
    "Stille ist keine Freigabe. Gegeben am 2026-12-10: „tools werden nicht durchgereicht“, „ich folge dem Vorschlag“, „Freigabe ST7“, „D4 c“, „D5 c“. Es steht keine Frage mehr offen; es fehlt allein die Freigabe von ST8.",
)
t = ersetze(
    "| ID | Frage | Stand | Was Frank tun muss |\n|---|---|---|---|\n\n",
    "| ID | Frage | Stand | Was Frank tun muss |\n|---|---|---|---|\n| — | keine | Alle Fragen vom 2026-12-10 sind beantwortet (E11–E14) | Freigabe ST8 erteilen oder Änderungen nennen |\n\n",
)

# §14
t = ersetze(
    "1. Freigabe dieses SPEC (Revision 13) oder die gewünschten Änderungen je Abschnitt.\n"
    "2. Ob ST8 (Streaming, R95–R103) gebaut werden darf. ST1–ST7 und Stufe G sind gebaut, gepusht und\n"
    "   belegt (`evidence/`); offen ist nur D5 (streamt auch `/chat`?) und diese Freigabe.",
    "1. Freigabe dieses SPEC (Revision 14) oder die gewünschten Änderungen je Abschnitt.\n"
    "2. Ob ST8 (Streaming, R95–R107) gebaut werden darf. ST1–ST7 und Stufe G sind gebaut, gepusht und\n"
    "   belegt (`evidence/`); offen ist allein diese Freigabe.",
)

# Historie
zeile_13 = [z for z in t.splitlines() if z.startswith("| 13 | 2026-12-10 |")][0]
t = t.replace(
    zeile_13,
    zeile_13
    + "\n| 14 | 2026-12-10 | D5 = „c“ eingearbeitet: `/chat` streamt ebenfalls, mit "
      "Werkzeugereignissen (§6.14 R104–R107), Invariante N18, E14, ALT17; ST8 auf 13 Anforderungen "
      "und 8 h; §10.2 ohne offene Frage |",
)

p.write_text(t)
print("Revision 14 geschrieben")
