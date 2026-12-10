"""Command line interface (German output)."""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from skillagent.a2a_client import a2a_tool
from skillagent.a2a_server import A2AApp
from skillagent.a2a_tasks import TaskStore
from skillagent.builtin import memory_tools, notes_tools
from skillagent.config import AgentConfig, ConfigError, load_config
from skillagent.llm import ChatClient
from skillagent.loop import Agent
from skillagent.mcp_client import McpServerConfig, mcp_tools, start_servers
from skillagent.memory import SessionStore, ToolLogger
from skillagent.skills import SkillLibrary, skills_tools, sync_corpus
from skillagent.tools import Registry, ToolRequest
from skillagent.wiki import Wiki


def confirm(request: ToolRequest) -> bool:
    """Ask the human on stdin; anything but `j` refuses (R55, §4.3)."""
    prompt = f"Werkzeug {request.wirkung}. Ausführen? [j/N] "
    antwort = input(prompt).strip().lower()
    return antwort in {"j", "ja"}


def _table(rows: Sequence[Sequence[str]], kopf: Sequence[str]) -> str:
    """Format a simple text table with aligned columns."""
    breiten = [len(zelle) for zelle in kopf]
    for row in rows:
        for index, zelle in enumerate(row):
            breiten[index] = max(breiten[index], len(zelle))
    linie = "  ".join("-" * breite for breite in breiten)
    zeilen = ["  ".join(z.ljust(b) for z, b in zip(kopf, breiten, strict=True)), linie]
    for row in rows:
        zeilen.append("  ".join(z.ljust(b) for z, b in zip(row, breiten, strict=True)))
    return "\n".join(zeilen)


def _parser() -> argparse.ArgumentParser:
    """Build the argument parser (unknown flags exit 2)."""
    parser = argparse.ArgumentParser(
        prog="skillagent",
        description="Kleiner Agent über jeden OpenAI-kompatiblen Endpunkt.",
        add_help=True,
    )
    parser.add_argument("befehl", nargs="?", choices=["chat", "tools", "skills", "serve", "token"])
    parser.add_argument("unterbefehl", nargs="?", choices=["list", "sync"])
    parser.add_argument("ziel", nargs="?", help="URL für skills sync.")
    parser.add_argument("--once", metavar="FRAGE", help="Eine Frage beantworten und beenden.")
    parser.add_argument("--profile", help="Profil: local oder cloud.")
    parser.add_argument("--model", help="Modellkennung.")
    parser.add_argument("--session", default="default", help="Name der Sitzung.")
    parser.add_argument("--config", help="Pfad zur TOML-Datei.")
    parser.add_argument("--mcp", action="store_true", help="MCP-Server statt A2A-Server starten.")
    parser.add_argument(
        "--http", action="store_true", help="HTTP-API (FastAPI) zusätzlich zum A2A-Server starten."
    )
    parser.add_argument("--subject", help="Name (sub) für das auszugebende JWT.")
    parser.add_argument("--ttl", type=int, help="Gültigkeitsdauer des JWT in Sekunden.")
    parser.add_argument("--mcp-port", type=int, default=8788, help="Port des MCP-Servers.")
    return parser


def parse_args(argv: Sequence[str]) -> dict[str, Any]:
    """Parse the CLI arguments; an unknown flag exits with code 2 (R55)."""
    parser = _parser()
    args = parser.parse_args(list(argv))
    out: dict[str, Any] = {
        "once": args.once,
        "session": args.session,
        "befehl": args.befehl,
        "unterbefehl": args.unterbefehl,
        "ziel": args.ziel,
        "mcp": bool(args.mcp),
        "mcp_port": int(args.mcp_port),
        "http": bool(args.http),
        "subject": args.subject,
        "ttl": args.ttl,
    }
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
    library = SkillLibrary(config.skills_dir)
    library.load()
    registry.add_all(skills_tools(library))
    registry.register(a2a_tool(config.a2a_peers))
    clients, mcp_warnings = start_servers(
        [McpServerConfig(**eintrag) for eintrag in config.mcp_servers]
    )
    registry.add_all(mcp_tools(clients))
    agent = Agent(
        config,
        registry,
        client,
        wiki,
        session=session,
        store=SessionStore(config.memory_dir),
        tool_logger=ToolLogger(config.memory_dir),
        skills=library,
    )
    agent.mcp_clients = clients
    agent.mcp_warnings = mcp_warnings
    return agent


def _config_from(args: dict[str, Any]) -> AgentConfig:
    """Load the configuration or raise `ConfigError`."""
    return load_config(
        cli={k: v for k, v in args.items() if k in {"profile", "model"}},
        toml_path=args.get("config"),
    )


def _skills_list(config: AgentConfig) -> int:
    """Print the skill corpus (R57)."""
    library = SkillLibrary(config.skills_dir)
    library.load()
    if not library.names():
        print(f"Keine Skills in {config.skills_dir}.")
    else:
        zeilen = [
            (
                library.get(name).name,
                library.get(name).description,
                ", ".join(library.get(name).triggers),
            )
            for name in library.names()
        ]
        print(_table(zeilen, ("Skill", "Beschreibung", "Trigger")))
    for warning in library.warnings():
        print(f"Warnung: {warning}", file=sys.stderr)
    return 0


def _tools_list(config: AgentConfig) -> int:
    """Print the tools of the agent and every MCP problem (R57, R40)."""
    agent = build_agent(config, "liste")
    zeilen: list[tuple[str, ...]] = []
    for name in agent.registry.names():
        eintrag = agent.registry.get(name)
        zeilen.append((name, "schreibt" if eintrag.writes else "liest", eintrag.description[:60]))
    print(_table(zeilen, ("Werkzeug", "Art", "Beschreibung")))
    for warning in agent.mcp_warnings:
        print(f"MCP: {warning}", file=sys.stderr)
    return 0


def _skills_command(args: dict[str, Any], config: AgentConfig) -> int:
    """`skills list` and `skills sync` (R56, R57)."""
    if args["unterbefehl"] == "list":
        return _skills_list(config)
    if args["unterbefehl"] == "sync":
        if not args["ziel"]:
            print("Aufruf: skillagent skills sync <git-url>", file=sys.stderr)
            return 2
        try:
            meldung = sync_corpus(str(args["ziel"]), config.skills_dir)
        except RuntimeError as exc:
            print(f"Sync fehlgeschlagen: {exc}", file=sys.stderr)
            return 1
        print(meldung)
        return 0
    print("Aufruf: skillagent skills list | skillagent skills sync <git-url>", file=sys.stderr)
    return 2


def _serve(
    config: AgentConfig,
    *,
    runner: Any | None = None,
    mcp: bool = False,
    mcp_port: int = 8788,
    http: bool = False,
) -> int:
    """Run the A2A server, the MCP server (`mcp=True`) or the HTTP API (`http=True`)."""
    if mcp and http:
        raise ConfigError(
            "Die Schalter --mcp und --http lassen sich nicht verbinden: --mcp startet den "
            "MCP-Server statt des A2A-Servers, --http baut auf dem A2A-Server auf. "
            "Starte zwei Prozesse auf verschiedenen Ports."
        )
    if http:
        from skillagent.api import ApiUnavailable, build_app

        try:
            app = build_app(config)
        except ApiUnavailable as fehler:
            print(str(fehler), file=sys.stderr)
            return 1
        print(f"HTTP-API: http://{config.a2a_host}:{config.a2a_port}/chat")
        print(f"OpenAPI:  http://{config.a2a_host}:{config.a2a_port}/docs")
        laufen_http = runner or _uvicorn_run
        laufen_http(app, config.a2a_host, config.a2a_port)
        return 0
    if mcp:
        from skillagent import mcp_server

        print(f"MCP-Server: http://127.0.0.1:{mcp_port}/mcp")
        laufen_mcp = runner or _uvicorn_run
        laufen_mcp(mcp_server.build_app(config), "127.0.0.1", mcp_port)
        return 0
    store = TaskStore(config.memory_dir)
    library = SkillLibrary(config.skills_dir)
    library.load()
    skills = [
        {
            "id": skill.name,
            "name": skill.name,
            "description": skill.description,
            "tags": skill.tags,
        }
        for skill in (library.get(name) for name in library.names())
    ]
    app = A2AApp(
        config,
        store=store,
        agent_factory=lambda context_id: build_agent(config, context_id),
        skills=skills,
        streaming=True,
        ping_s=config.api_stream_ping_s,
    ).app()
    print(f"A2A-Server: http://{config.a2a_host}:{config.a2a_port}{config.a2a_rpc_path}")
    print(f"Agent-Card: http://{config.a2a_host}:{config.a2a_port}/.well-known/agent-card.json")
    laufen = runner or _uvicorn_run
    laufen(app, config.a2a_host, config.a2a_port)
    return 0


def _token_command(config: AgentConfig, subject: str, ttl: int | None) -> int:
    """Print one HS256 token (R86)."""
    if not config.api_jwt_secret:
        print(
            "Kein Schlüssel: Setze SKILLAGENT_API_JWT_SECRET ([api] jwt_secret).",
            file=sys.stderr,
        )
        return 1
    try:
        import jwt
    except ImportError:
        print("PyJWT ist nicht installiert: uv sync --extra http", file=sys.stderr)
        return 1
    if len(config.api_jwt_secret) < 32:
        print(
            "Warnung: Der Schlüssel ist kürzer als 32 Zeichen; HS256 empfiehlt mindestens "
            "32 Byte. Nutze einen längeren Wert.",
            file=sys.stderr,
        )
    gueltig = int(ttl if ttl is not None else config.api_jwt_ttl_s)
    print(
        jwt.encode(
            {"sub": subject, "exp": int(time.time()) + gueltig},
            config.api_jwt_secret,
            algorithm="HS256",
        )
    )
    return 0


def _uvicorn_run(app: Any, host: str, port: int) -> None:
    """Start uvicorn (separate function so tests can replace it)."""
    import uvicorn

    uvicorn.run(app, host=host, port=port, log_level="info")


def main(argv: Sequence[str] | None = None, agent: Any | None = None) -> int:
    """Entry point."""
    args = parse_args(sys.argv[1:] if argv is None else argv)

    if args["befehl"] == "token":
        try:
            config = _config_from(args)
        except ConfigError as exc:
            print(f"Konfigurationsfehler: {exc}", file=sys.stderr)
            return 1
        if not args["subject"]:
            print("Aufruf: skillagent token --subject <name> [--ttl <sekunden>]", file=sys.stderr)
            return 2
        return _token_command(config, args["subject"], args["ttl"])

    if args["befehl"] in {"skills", "tools", "serve"}:
        try:
            config = _config_from(args)
        except ConfigError as exc:
            print(f"Konfigurationsfehler: {exc}", file=sys.stderr)
            return 1
        if args["befehl"] == "tools":
            return _tools_list(config)
        if args["befehl"] == "serve":
            try:
                return _serve(
                    config,
                    mcp=args["mcp"],
                    mcp_port=args["mcp_port"],
                    http=args["http"],
                )
            except ConfigError as exc:
                print(f"Konfigurationsfehler: {exc}", file=sys.stderr)
                return 1
        return _skills_command(args, config)

    if agent is None:
        try:
            config = _config_from(args)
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
