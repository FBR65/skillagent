"""Command line interface (German output)."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from typing import Any

from skillagent.builtin import memory_tools, notes_tools
from skillagent.config import AgentConfig, ConfigError, load_config
from skillagent.llm import ChatClient
from skillagent.loop import Agent
from skillagent.memory import SessionStore, ToolLogger
from skillagent.tools import Registry, ToolRequest
from skillagent.wiki import Wiki


def confirm(request: ToolRequest) -> bool:
    """Ask the human on stdin; anything but `j` refuses (R55, §4.3)."""
    prompt = f"Werkzeug {request.wirkung}. Ausführen? [j/N] "
    antwort = input(prompt).strip().lower()
    return antwort in {"j", "ja"}


def _parser() -> argparse.ArgumentParser:
    """Build the argument parser (unknown flags exit 2)."""
    parser = argparse.ArgumentParser(
        prog="skillagent",
        description="Kleiner Agent über jeden OpenAI-kompatiblen Endpunkt.",
        add_help=True,
    )
    parser.add_argument("--once", metavar="FRAGE", help="Eine Frage beantworten und beenden.")
    parser.add_argument("--profile", help="Profil: local oder cloud.")
    parser.add_argument("--model", help="Modellkennung.")
    parser.add_argument("--session", default="default", help="Name der Sitzung.")
    parser.add_argument("--config", help="Pfad zur TOML-Datei.")
    return parser


def parse_args(argv: Sequence[str]) -> dict[str, Any]:
    """Parse the CLI arguments; an unknown flag exits with code 2 (R55)."""
    from pathlib import Path

    parser = _parser()
    args = parser.parse_args(list(argv))
    out: dict[str, Any] = {"once": args.once, "session": args.session}
    if args.profile:
        out["profile"] = args.profile
    if args.model:
        out["model"] = args.model
    out["config"] = Path(args.config).expanduser() if args.config else None
    return out


def build_agent(config: AgentConfig, session: str) -> Agent:
    """Wire the real agent from a configuration."""
    client = ChatClient(
        base_url=config.base_url,
        api_key=config.api_key,
        model=config.model,
        max_tokens=config.max_tokens,
        temperature=config.temperature,
    )
    registry = Registry(approval=confirm)
    registry.add_all(notes_tools(config.notes_dir))
    wiki = Wiki(config.memory_dir / "wiki", index_budget=config.wiki_index_budget)
    registry.add_all(memory_tools(wiki))
    return Agent(
        config,
        registry,
        client,
        wiki,
        session=session,
        store=SessionStore(config.memory_dir),
        tool_logger=ToolLogger(config.memory_dir),
    )


def main(argv: Sequence[str] | None = None, agent: Any | None = None) -> int:
    """Entry point."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if agent is None:
        try:
            config = load_config(
                cli={k: v for k, v in args.items() if k in {"profile", "model"}},
                toml_path=args["config"],
            )
        except ConfigError as exc:
            print(f"Konfigurationsfehler: {exc}", file=sys.stderr)
            return 1
        agent = build_agent(config, args["session"])

    if args["once"]:
        frage = str(args["once"])
        print(f"Frage: {frage}")
        antwort = agent.ask(frage)
        print(f"Antwort: {antwort.text}")
        print(f"Schritte: {antwort.stop_reason}")
        return 0

    print("skillagent — leere Eingabe beendet.")
    while True:
        try:
            frage = input("Frage: ").strip()
        except EOFError:
            return 0
        if not frage:
            return 0
        antwort = agent.ask(frage)
        print(f"Antwort: {antwort.text}")
