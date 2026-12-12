"""Prüft die Lösung eines Stellenzahl-Rätsels rechnerisch. Schreibt probe.txt."""

import pathlib
import sys

ZIEL = pathlib.Path("/out")


def main(argv: list[str]) -> int:
    """Zeigt Zehner, Einer, Doppeltes und die Bedingungen als Tabelle."""
    if len(argv) != 1:
        print("Aufruf: probe.py <zweistellige Zahl>", file=sys.stderr)
        return 2
    roh = argv[0].strip()
    if not roh.isdigit() or len(roh) != 2:
        print(f"Keine zweistellige Zahl: {roh}", file=sys.stderr)
        return 2
    zehner, einer = int(roh[0]), int(roh[1])
    doppelt = 2 * zehner
    zeilen = [
        f"Zahl: {roh}",
        f"Zehnerstelle: {zehner}",
        f"Einerstelle: {einer}",
        f"Doppeltes der Zehnerstelle: {doppelt}",
        f"Bedingung Zehner = 3: {'erfuellt' if zehner == 3 else 'verletzt'}",
        f"Bedingung Einer = 2 x Zehner: {'erfuellt' if einer == doppelt else 'verletzt'}",
    ]
    ZIEL.mkdir(exist_ok=True)
    (ZIEL / "probe.txt").write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    print("\n".join(zeilen))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
