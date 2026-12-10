"""MCP 2.0 server: skills and wiki memory for other agents (R42–R44, R59)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mcp.server.caching import CacheHint
from mcp.server.mcpserver import MCPServer

from skillagent.config import AgentConfig
from skillagent.skills import SkillLibrary
from skillagent.wiki import Wiki, WikiError

PENDING_APPROVAL = (
    "wartet_freigabe: memory_write braucht eine menschliche Freigabe. "
    "Im Serverbetrieb gibt es sie nicht, deshalb bleibt die Wirkung aus."
)


def build_server(
    config: AgentConfig,
    *,
    library: SkillLibrary | None = None,
    wiki: Wiki | None = None,
) -> MCPServer:
    """Build the MCP server with the read tools and the pending write tool."""
    katalog = library or SkillLibrary(config.skills_dir)
    if library is None:
        katalog.load()
    speicher = wiki or Wiki(config.memory_dir / "wiki", index_budget=config.wiki_index_budget)

    server: MCPServer = MCPServer(
        "skillagent",
        version="0.1.0",
        instructions="Skills und Wiki-Gedächtnis des skillagent.",
        cache_hints={
            "tools/list": CacheHint(ttl_ms=0, scope="private"),
            "prompts/list": CacheHint(ttl_ms=0, scope="private"),
            "resources/list": CacheHint(ttl_ms=0, scope="private"),
            "server/discover": CacheHint(ttl_ms=0, scope="private"),
        },
    )

    @server.tool()
    def skill_list() -> str:
        """List every available skill with a one-line description and its triggers."""
        text = katalog.catalogue()
        return text or "Keine Skills im Korpus."

    @server.tool()
    def skill_load(name: str) -> str:
        """Return the full text of one skill so its workflow and rules can be followed."""
        try:
            return katalog.load_text(name)
        except KeyError:
            vorhanden = ", ".join(katalog.names()) or "keine"
            return f"Unbekannter Skill: {name}. Vorhanden: {vorhanden}. Rufe skill_list auf."

    @server.tool()
    def memory_search(query: str, limit: int = 5) -> str:
        """Search the wiki for a word; returns page, line number and the matching line."""
        treffer = speicher.search(query, limit=limit)
        if not treffer:
            bekannt = ", ".join(speicher.pages()) or "keine"
            return f"Kein Treffer für {query!r}. Vorhandene Seiten: {bekannt}"
        return "\n".join(f"{t.page}:{t.line}: {t.text}" for t in treffer)

    @server.tool()
    def memory_read(page: str) -> str:
        """Return the full text of one wiki page, including frontmatter and links."""
        try:
            return speicher.read(page)
        except WikiError as exc:
            return f"{exc}. Rufe memory_search auf."

    @server.tool()
    def memory_write(page: str, text: str, links: list[str] | None = None) -> str:
        """Write a wiki page. Needs human approval; without it nothing is written."""
        del page, text, links  # bewusst nicht verwendet: fail closed (N4, RIS9)
        return PENDING_APPROVAL

    return server


def build_app(config: AgentConfig) -> Any:
    """Build the ASGI application of the MCP server (streamable HTTP)."""
    return build_server(config).streamable_http_app()


def run(config: AgentConfig, *, host: str = "127.0.0.1", port: int = 8788) -> None:
    """Serve the MCP endpoint (blocking)."""
    import uvicorn

    uvicorn.run(build_app(config), host=host, port=port, log_level="info")


def workspace_root(config: AgentConfig) -> Path:
    """Where the served wiki lives, for logs and tests."""
    return Path(config.memory_dir) / "wiki"
