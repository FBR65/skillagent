"""R58/R69: Echtlauf mit example notes on both profiles.

Usage: uv run python scripts/live_run.py local|cloud
Writes nothing except the session files of the agent itself.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from skillagent.cli import build_agent
from skillagent.config import load_config
from skillagent.memory import ToolLogger

ROOT = Path(__file__).resolve().parents[1]
FRAGE = "Wann startet der Kurs?"


def _lade_env(pfad: Path) -> None:
    """Read KEY=VALUE lines; no third-party loader needed."""
    if not pfad.exists():
        return
    for zeile in pfad.read_text(encoding="utf-8", errors="replace").splitlines():
        zeile = zeile.strip()
        if not zeile or zeile.startswith("#") or "=" not in zeile:
            continue
        schluessel, _, wert = zeile.partition("=")
        os.environ.setdefault(schluessel.strip(), wert.strip().strip('"').strip("'"))


def main(profil: str) -> int:
    """Run one question and print answer, tool order and stop reason."""
    _lade_env(Path.home() / ".hermes" / ".env")
    env = {
        "SKILLAGENT_NOTES_DIR": str(ROOT / "examples" / "notes"),
        "SKILLAGENT_SKILLS_DIR": str(ROOT / "examples" / "skills"),
        "SKILLAGENT_MEMORY_DIR": str(ROOT / ".live" / profil),
    }
    if profil == "cloud":
        key = os.environ.get("OLLAMA_API_KEY", "")
        if not key:
            print("FEHLT: OLLAMA_API_KEY")
            return 2
        env["OLLAMA_API_KEY"] = key
    cfg = load_config(cli={"profile": profil}, env=env)
    agent = build_agent(cfg, f"echtlauf-{profil}")
    antwort = agent.ask(FRAGE)
    log = agent.tool_logger.lines() if hasattr(agent, "tool_logger") else []
    print(f"profil: {profil}")
    print(f"modell: {cfg.model}")
    print(f"endpunkt: {cfg.base_url}")
    print(f"stop_reason: {antwort.stop_reason}")
    print(f"werkzeugfolge: {[eintrag['tool'] for eintrag in log]}")
    print(f"antwort: {' '.join(str(antwort.text).split())[:400]}")
    print(f"kurs_erwaehnt: {bool(re.search(r'Januar|12\\.', str(antwort.text)))}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "local"))
