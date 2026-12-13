"""Command line interface (German output)."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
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
from skillagent.lock import LockError, MemoryLock
from skillagent.loop import Agent
from skillagent.mcp_client import McpServerConfig, mcp_tools, start_servers
from skillagent.memory import SessionStore, ToolLogger
from skillagent.sandbox import Sandbox, SandboxPolicy, sandbox_tools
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
    parser.add_argument(
        "befehl",
        nargs="?",
        choices=["chat", "tools", "skills", "serve", "token", "doctor", "pull-image", "farm"],
    )
    parser.add_argument(
        "unterbefehl",
        nargs="?",
        choices=["list", "sync", "serve", "token", "agents", "start", "status", "stop"],
    )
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
    parser.add_argument("--yes", action="store_true", help="Bestätigung für pull-image.")
    parser.add_argument("--toml", help="Pfad zur TOML-Datei (wie --config).")
    parser.add_argument("--registry", help="Pfad der farm.toml (Vorgabe: ./farm.toml).")
    parser.add_argument("--farm", help="farm.toml; gibt dem Agenten farm_agents und farm_dispatch.")
    parser.add_argument("--state", help="Ablage der Farm (Vorgabe: ./farm-state).")
    parser.add_argument("--port", type=int, help="Port der Farm-Schnittstelle.")
    parser.add_argument("--dry-run", action="store_true", help="Nur zeigen, was gestartet würde.")
    parser.add_argument(
        "--watch", action="store_true", help="Status alle --interval Sekunden neu zeichnen."
    )
    parser.add_argument(
        "--interval", type=float, help="Sekunden zwischen zwei Bildern (Vorgabe 2)."
    )
    parser.add_argument(
        "--arbeiter",
        action="append",
        help="Arbeiterkonfiguration als name=pfad; mehrfach erlaubt.",
    )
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
        "yes": bool(args.yes),
        "registry": args.registry,
        "farm": args.farm,
        "state": args.state,
        "port": args.port,
        "dry_run": bool(args.dry_run),
        "watch": bool(args.watch),
        "interval": args.interval,
        "arbeiter": list(args.arbeiter or []),
    }
    if args.profile:
        out["profile"] = args.profile
    if args.model:
        out["model"] = args.model
    pfad = args.config or args.toml
    out["config"] = Path(pfad).expanduser() if pfad else None
    return out


def _farm_nachbereitung(farm_registry: Any) -> Any:
    """Baut die Schlussantwort aus der Ablage; das Modell liefert nur „Ergebnis" (O19)."""
    from skillagent.farm_answer import nachbereiten
    from skillagent.farm_context import letzter_lauf

    def fertig(frage: str, text: str) -> str:
        run_id = letzter_lauf()
        return nachbereiten(Path(farm_registry.settings.state_dir), run_id, frage, text)

    return fertig


def build_agent(config: AgentConfig, session: str, farm: str | None = None) -> Agent:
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
    if config.run_enabled and config.run_image:
        sandbox = Sandbox(
            SandboxPolicy(
                enabled=True,
                image=config.run_image,
                programs=tuple(config.run_programs),
                timeout_s=config.run_timeout_s,
                budget_s=config.run_budget_s,
                max_output_bytes=config.run_max_output_bytes,
                max_parallel=config.run_max_parallel,
                out_dir=Path(config.run_out_dir),
                out_max_bytes=config.run_out_max_bytes,
                out_max_files=config.run_out_max_files,
                out_depth=config.run_out_depth,
                partial_ok=config.run_partial_ok,
            ),
            logger=ToolLogger(config.memory_dir),
        )
        geladen = library.load()
        registry.add_all(
            sandbox_tools(
                sandbox,
                skill_order=[s.name for s in geladen],
                skill_root=Path(config.skills_dir),
                skill_dirs={s.name: s.path.parent if s.path.is_file() else s.path for s in geladen},
            )
        )
    farm_registry = None
    if farm:
        from skillagent.farm import farm_tools, lade_registry

        farm_registry = lade_registry(Path(farm).expanduser())
        registry.add_all(farm_tools(farm_registry))
    else:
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
        vorab=("farm-orchestrator",) if farm else (),
        nachbereitung=_farm_nachbereitung(farm_registry) if farm else None,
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
    try:
        sperre = MemoryLock(config.memory_dir)
        sperre.acquire()
    except LockError as fehler:
        print(str(fehler), file=sys.stderr)
        return 1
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


def _farm_command(args: dict[str, Any]) -> int:
    """`skillagent farm serve|token|agents` (OST4)."""
    from skillagent.farm import lade_registry
    from skillagent.farm_ablage import LaufAblage

    unterbefehl = args.get("unterbefehl") or "agents"
    registry_pfad = Path(args.get("registry") or "farm.toml")
    if not registry_pfad.exists():
        print(f"Verzeichnis fehlt: {registry_pfad}", file=sys.stderr)
        return 1
    from skillagent.farm import FarmConfigError

    try:
        registry = lade_registry(registry_pfad)
    except FarmConfigError as fehler:
        print(f"Verzeichnisfehler: {fehler}", file=sys.stderr)
        return 1

    if unterbefehl in {"start", "status", "stop"}:
        from skillagent.farm_supervisor import FarmSupervisor, zaehle_laeufe

        state_dir = Path(args.get("state") or registry.settings.state_dir)
        configs: dict[str, str] = {}
        for eintrag in args.get("arbeiter") or []:
            name, _, pfad = eintrag.partition("=")
            if name and pfad:
                configs[name] = pfad
        aufsicht = FarmSupervisor(registry, state_dir=state_dir, configs=configs)
        if unterbefehl == "start":
            for bericht in aufsicht.starte(registry_pfad, dry_run=bool(args.get("dry_run"))):
                print(f"{bericht['rolle']:<12} {bericht['name']:<14} {bericht['zustand']}")
            return 0
        if unterbefehl == "stop":
            for bericht in aufsicht.stoppe():
                print(f"{bericht['rolle']:<12} {bericht['name']:<14} {bericht['zustand']}")
            return 0
        from skillagent.farm_ablage import LaufAblage

        ablage = LaufAblage(state_dir, keep_runs=registry.settings.keep_runs)
        intervall = float(args.get("interval") or 2.0)

        def bild() -> str:
            return aufsicht.status_text(
                laeufe=zaehle_laeufe(state_dir),
                uebersicht=ablage.uebersicht(still_seit_s=registry.settings.still_seit_s),
            )

        if not args.get("watch"):
            print(bild())
            return 0
        try:
            while True:
                print("\033[2J\033[H", end="")
                print(bild())
                time.sleep(max(0.5, intervall))
        except KeyboardInterrupt:
            print()
            return 0

    if unterbefehl == "agents":
        from skillagent.farm import farm_agents_text

        print(farm_agents_text(registry))
        return 0

    geheim = os.environ.get("SKILLAGENT_API_JWT_SECRET", "")
    if not geheim:
        print(
            "Kein Schlüssel: Setze SKILLAGENT_API_JWT_SECRET ([api] jwt_secret).",
            file=sys.stderr,
        )
        return 1

    if unterbefehl == "token":
        import jwt

        sub = args.get("subject")
        if not sub:
            print(
                "Aufruf: skillagent farm token --subject <name> [--ttl <sekunden>]",
                file=sys.stderr,
            )
            return 2
        gueltig = int(args.get("ttl") or 3600)
        print(
            jwt.encode({"sub": sub, "exp": int(time.time()) + gueltig}, geheim, algorithm="HS256")
        )
        return 0

    if unterbefehl == "serve":
        from skillagent.farm_api import FarmService, create_app
        from skillagent.farm_dispatch import baue_verteiler

        ablage = LaufAblage(
            Path(args.get("state") or registry.settings.state_dir),
            keep_runs=registry.settings.keep_runs,
        )

        class Fabrik:
            """Baut je Auftrag einen Verteiler aus dem Verzeichnis."""

            def __init__(self) -> None:
                self.registry = registry

            def __call__(self, *, on_teil: Any = None) -> Any:
                verteiler, warnungen = baue_verteiler(registry)
                for warnung in warnungen:
                    print(warnung, file=sys.stderr)
                verteiler.on_teil = on_teil
                return verteiler

        service = FarmService(
            Fabrik(),
            ablage=ablage,
            max_parts=registry.settings.max_parts,
            total_budget_s=registry.settings.total_budget_s,
            still_seit_s=registry.settings.still_seit_s,
        )
        app = create_app(
            service,
            secret=geheim,
            allowed_hosts=("127.0.0.1:*", "localhost:*"),
            ping_s=15.0,
        )
        _uvicorn_run(app, "127.0.0.1", int(args.get("port") or 8899))
        return 0

    print(f"Unbekannter Unterbefehl: {unterbefehl}", file=sys.stderr)
    return 2


def _uvicorn_run(app: Any, host: str, port: int) -> None:
    """Start uvicorn (separate function so tests can replace it)."""
    import uvicorn

    uvicorn.run(app, host=host, port=port, log_level="info")


def _doctor(config: AgentConfig) -> int:
    """Prüft ohne Netz, ob dieser Einsatz lauffähig ist (R136)."""
    pruefungen: list[tuple[str, bool, str]] = []

    pruefungen.append(("Konfiguration", True, f"Profil {config.profile}, Modell {config.model}"))
    korpus = Path(config.skills_dir)
    pruefungen.append(
        ("Skill-Korpus", korpus.is_dir(), str(korpus) if korpus.is_dir() else f"fehlt: {korpus}")
    )
    notizen = Path(config.notes_dir)
    pruefungen.append(
        ("Notizen", notizen.is_dir(), str(notizen) if notizen.is_dir() else f"fehlt: {notizen}")
    )
    if config.run_enabled:
        podman = shutil.which("podman")
        pruefungen.append(("Podman", podman is not None, podman or "nicht installiert"))
        pruefungen.append(
            ("Sandbox-Image", bool(config.run_image), config.run_image or "run.image fehlt")
        )
        if podman and config.run_image:
            vorhanden = _image_da(podman, config.run_image)
            pruefungen.append(
                ("Image lokal", vorhanden, config.run_image if vorhanden else "nicht gezogen")
            )
    else:
        pruefungen.append(("Sandbox", True, "aus (run.enabled = false)"))

    for name, ok, detail in pruefungen:
        print(f"{'ok   ' if ok else 'fehlt'}  {name}: {detail}")
    return 0 if all(ok for _, ok, _ in pruefungen) else 1


def _image_da(podman: str, image: str) -> bool:
    """Prüft, ob ein Image lokal liegt; ohne Netz."""
    ergebnis = subprocess.run(  # noqa: S603 - feste Argumentliste, keine Shell
        [podman, "image", "exists", image],
        capture_output=True,
        text=True,
        check=False,
    )
    return ergebnis.returncode == 0


def _pull_image(config: AgentConfig, bestaetigung: bool) -> int:
    """Zieht das Sandbox-Image nur auf ausdrücklichen Befehl (R138)."""
    if not config.run_image:
        print("run.image ist nicht gesetzt. Trage zuerst ein Image ein.", file=sys.stderr)
        return 1
    print(f"Image: {config.run_image}")
    print("Quelle: Registry des Image-Namens (podman pull)")
    if not bestaetigung:
        print(
            "Zum Ziehen erneut mit --yes aufrufen: skillagent pull-image --yes",
            file=sys.stderr,
        )
        return 1
    podman = shutil.which("podman")
    if podman is None:
        print("podman ist nicht installiert.", file=sys.stderr)
        return 1
    ergebnis = subprocess.run(  # noqa: S603 - feste Argumentliste
        [podman, "pull", config.run_image], capture_output=True, text=True, check=False
    )
    print(ergebnis.stdout.strip() or ergebnis.stderr.strip())
    return 0 if ergebnis.returncode == 0 else 1


def main(argv: Sequence[str] | None = None, agent: Any | None = None) -> int:
    """Entry point."""
    args = parse_args(sys.argv[1:] if argv is None else argv)

    if args["befehl"] in {"doctor", "pull-image"}:
        try:
            config = _config_from(args)
        except ConfigError as exc:
            print(f"Konfigurationsfehler: {exc}", file=sys.stderr)
            return 1
        if args["befehl"] == "doctor":
            return _doctor(config)
        return _pull_image(config, bool(args.get("yes")))

    if args["befehl"] == "farm":
        return _farm_command(args)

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
        try:
            sperre = MemoryLock(config.memory_dir)
            sperre.acquire()
        except LockError as fehler:
            print(str(fehler), file=sys.stderr)
            return 1
        agent = build_agent(config, args["session"], args.get("farm"))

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
