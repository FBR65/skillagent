"""Helper: Pflichtabschnitte aus dem Abschnitt `Output format` eines Skills (R153)."""

from __future__ import annotations

import re

MUSTER = re.compile(r'"([^"\n]{2,40})"|„([^“"\n]{2,40})“')


def namen_aus_format(text: str) -> list[str]:
    """Lies die Namen in Anführungszeichen aus einem Ausgabeformat-Text."""
    treffer: list[str] = []
    for a, b in MUSTER.findall(text):
        name = (a or b).strip()
        if name and name not in treffer:
            treffer.append(name)
    return treffer
