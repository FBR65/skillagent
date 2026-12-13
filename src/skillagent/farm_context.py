"""Lauf-Kennung für die Protokollzeilen eines Arbeiters (O21)."""

from __future__ import annotations

from contextvars import ContextVar, Token

LAUF: ContextVar[str] = ContextVar("farm_run", default="")


def setze_lauf(run_id: str) -> Token[str]:
    """Setze die Kennung für den laufenden Teil und gib das Token zum Zurücksetzen zurück."""
    return LAUF.set(run_id)


def aktueller_lauf() -> str:
    """Kennung des laufenden Teils oder ein leerer Text."""
    return LAUF.get()


def loesche_lauf(token: Token[str]) -> None:
    """Setze die Kennung auf den vorherigen Stand zurück."""
    LAUF.reset(token)
