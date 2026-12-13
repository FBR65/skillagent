"""OST6: drei Echtläufe über die Schnittstelle, mit echten Arbeitern."""

from __future__ import annotations

import contextlib
import json
import time
from typing import Any

import httpx

BASIS = "http://127.0.0.1:8899"
GEHEIM = "farm-echtlauf-geheimnis-32-bytes-lang"
RAETSEL = "Je suis un nombre à deux chiffres. Mon chiffre des dizaines est 3."
TEILE = (
    "uebersetzer | Übersetze ins Deutsche und nenne den Wortlaut: " + RAETSEL + "\n"
    "raetsel | Löse dieses Rätsel und prüfe die Bedingungen: " + RAETSEL
)


def token(geheim: str = GEHEIM) -> str:
    """HS256-Token für die Schnittstelle."""
    import jwt

    return jwt.encode(
        {"sub": "echtlauf", "exp": int(time.time()) + 1800}, geheim, algorithm="HS256"
    )


def kopf(geheim: str = GEHEIM) -> dict[str, str]:
    """Kopfzeilen mit Token."""
    return {"Authorization": f"Bearer {token(geheim)}"}


def warte_gesund(sekunden: float = 60.0) -> bool:
    """Warte, bis /health antwortet."""
    ende = time.monotonic() + sekunden
    while time.monotonic() < ende:
        try:
            if httpx.get(f"{BASIS}/health", timeout=2).status_code == 200:
                return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def auftrag(teile: str, frage: str = "Übersetze dieses Rätsel und löse es") -> dict[str, Any]:
    """Ein Auftrag über die Schnittstelle, mit Warten."""
    antwort = httpx.post(
        f"{BASIS}/auftrag",
        json={"auftrag": frage, "teile": teile, "warte": True},
        headers=kopf(),
        timeout=600,
    )
    return {"status": antwort.status_code, "daten": antwort.json()}


def lauf_dauer(text: str) -> float:
    """Dauer aus dem Abschnitt 'Teile' ziehen (längste Teilzeit in Sekunden)."""
    zeiten: list[float] = []
    for zeile in text.splitlines():
        if " ms)" not in zeile:
            continue
        with contextlib.suppress(ValueError):
            zeiten.append(int(zeile.split("(")[-1].split(" ms)")[0]) / 1000)
    return max(zeiten) if zeiten else 0.0


if __name__ == "__main__":
    print(json.dumps({"gesund": warte_gesund(5.0)}, ensure_ascii=False))
