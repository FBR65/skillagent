"""OST6/E22: Die Form baut der Code, Behauptungen werden gegen die Ablage geprüft."""

from __future__ import annotations

import json
from pathlib import Path

from skillagent.farm_answer import baue_antwort, falsche_behauptungen, nachbereiten, zerlege

TEILE = [
    {"agent": "uebersetzer", "status": "ok", "ms": 14551},
    {"agent": "raetsel", "status": "nicht erreichbar", "ms": 7},
]


def test_e22_code_baut_drei_abschnitte_modell_nur_ergebnis() -> None:
    """„Auftrag", „Teile", „Lücken" stammen aus der Ablage, „Ergebnis" vom Modell."""
    modell = (
        "## Auftrag\nIrgendwas.\n## Teile\n- uebersetzer: ok\n"
        "## Ergebnis\nDie Zahl ist 36.\n## Lücken\nkeine"
    )
    text = baue_antwort("Rätsel lösen", TEILE, modell)
    assert "## Auftrag\n\nRätsel lösen" in text
    assert "- uebersetzer: ok (14551 ms)" in text
    assert "- raetsel: nicht erreichbar (7 ms)" in text
    assert "## Ergebnis\n\nDie Zahl ist 36." in text
    assert "## Lücken\n\n- raetsel: nicht erreichbar" in text


def test_e22_falsches_ok_wird_zur_luecke() -> None:
    """Meldet das Modell „ok" für einen ausgefallenen Arbeiter, steht das unter „Lücken"."""
    modell = (
        "## Teile\n- uebersetzer: ok (14551 ms)\n- raetsel: ok (15119 ms)\n"
        "## Ergebnis\n36\n## Lücken\nkeine"
    )
    assert falsche_behauptungen(modell, TEILE) == [
        ("raetsel", "als ok gemeldet, war aber nicht erreichbar")
    ]
    text = baue_antwort("Rätsel", TEILE, modell)
    assert "- raetsel: als ok gemeldet, war aber nicht erreichbar" in text
    assert "## Lücken\n\n- raetsel: nicht erreichbar" in text


def test_e22_erfundener_arbeiter_wird_zur_luecke() -> None:
    """Ein Arbeiter, der nie lief, wird als Erfindung geführt."""
    modell = "## Teile\n- uebersetzer: ok\n- zaubrer: ok (99 ms)\n## Ergebnis\n36"
    assert falsche_behauptungen(modell, TEILE) == [
        ("zaubrer", "vom Modell behauptet, aber nicht gelaufen")
    ]


def test_e22_ohne_erfundene_keine_falsche_luecke() -> None:
    """Ein Lauf, in dem alle Teile gut sind, hat keine Lücken."""
    teile = [{"agent": "uebersetzer", "status": "ok", "ms": 10}]
    modell = "## Teile\n- uebersetzer: ok (10 ms)\n## Lücken\nkeine"
    assert falsche_behauptungen(modell, teile) == []
    assert "## Lücken\n\nkeine" in baue_antwort("x", teile, modell)


def test_e22_zerlege_erkennt_ueberschriften_mit_raute() -> None:
    """`# Auftrag` und `**Ergebnis**`-Formen: nur echte Überschriften zählen."""
    zerlegt = zerlege("# Auftrag\nA\n### Teile\nB\n## Ergebnis\nC\n## Lücken\nD")
    assert zerlegt == {"Auftrag": "A", "Teile": "B", "Ergebnis": "C", "Lücken": "D"}


def test_e22_nachbereiten_liest_den_lauf(tmp_path: Path) -> None:
    """Ohne Ablage bleibt der Modelltext, mit Ablage wird ersetzt."""
    assert nachbereiten(tmp_path, "", "", "roh") == "roh"
    assert nachbereiten(tmp_path, "gibtsnicht", "", "roh") == "roh"

    ordner = tmp_path / "0123456789ab"
    ordner.mkdir()
    (ordner / "auftrag.json").write_text(json.dumps({"auftrag": "Rätsel"}), encoding="utf-8")
    (ordner / "teile.jsonl").write_text(
        "\n".join(json.dumps(t) for t in TEILE) + "\n", encoding="utf-8"
    )
    text = nachbereiten(tmp_path, "0123456789ab", "", "## Ergebnis\n36")
    assert "## Auftrag\n\nRätsel" in text
    assert "36" in text
    assert "raetsel: nicht erreichbar" in text
