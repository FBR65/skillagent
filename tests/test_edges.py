"""Edge cases that complete the coverage of ST1 (config, llm, tools, wiki)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from skillagent.config import ConfigError, load_config, with_overrides
from skillagent.llm import ChatClient, LLMError, parse_response
from skillagent.tools import (
    Registry,
    ToolArgumentError,
    ToolDefinitionError,
    parse_arguments,
    tool,
)
from skillagent.wiki import Wiki, WikiError


def test_config_a2a_table_and_peers(tmp_path: Path) -> None:
    toml = tmp_path / "c.toml"
    toml.write_text(
        'model = "m"\n[a2a]\nport = 9999\nhost = "0.0.0.0"\ntoken = "geheim"\n'
        'peers = ["http://127.0.0.1:8788"]\n',
        encoding="utf-8",
    )
    cfg = load_config(toml_path=toml, env={})
    assert cfg.a2a_port == 9999
    assert cfg.a2a_host == "0.0.0.0"
    assert cfg.a2a_token == "geheim"
    assert cfg.a2a_peers == ("http://127.0.0.1:8788",)


def test_config_a2a_peer_list_from_env_style_string(tmp_path: Path) -> None:
    toml = tmp_path / "c.toml"
    toml.write_text("peers_dummy = 1\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(toml_path=toml, env={})

    toml.write_text('[a2a]\npeers = "http://a, http://b"\n', encoding="utf-8")
    assert load_config(toml_path=toml, env={}).a2a_peers == ("http://a", "http://b")


def test_config_unknown_a2a_key_and_bad_types(tmp_path: Path) -> None:
    toml = tmp_path / "c.toml"
    toml.write_text("[a2a]\nportx = 1\n", encoding="utf-8")
    with pytest.raises(ConfigError) as err:
        load_config(toml_path=toml, env={})
    assert "portx" in str(err.value)

    toml.write_text('max_turns = "viele"\n', encoding="utf-8")
    with pytest.raises(ConfigError) as err2:
        load_config(toml_path=toml, env={})
    assert "max_turns" in str(err2.value)

    toml.write_text("temperature = 0.7\n", encoding="utf-8")
    assert load_config(toml_path=toml, env={}).temperature == 0.7


def test_config_unknown_profile_and_cli_key(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as err:
        load_config(cli={"profile": "gibtsnicht"}, env={})
    assert "gibtsnicht" in str(err.value)

    with pytest.raises(ConfigError) as err2:
        load_config(cli={"quatsch": 1}, env={})
    assert "quatsch" in str(err2.value)


def test_config_paths_are_expanded_and_overridable() -> None:
    cfg = load_config(env={"SKILLAGENT_MEMORY_DIR": "~/speicher-test"})
    assert str(cfg.memory_dir).startswith("/")
    neu = with_overrides(cfg, max_turns=1)
    assert neu.max_turns == 1 and cfg.max_turns != 1


def test_llm_network_error_is_reported() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("kein Netz", request=request)

    client = ChatClient(
        base_url="http://test/v1", api_key="", model="m", transport=httpx.MockTransport(handler)
    )
    with pytest.raises(httpx.ConnectError):
        client.complete([{"role": "user", "content": "x"}])


def test_llm_4xx_without_tools_hint_is_plain_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": {"message": "kaputt"}})

    client = ChatClient(
        base_url="http://test/v1", api_key="", model="m", transport=httpx.MockTransport(handler)
    )
    with pytest.raises(LLMError) as err:
        client.complete([{"role": "user", "content": "x"}])
    assert "500" in str(err.value)
    assert "Werkzeugaufrufe" not in str(err.value)


def test_llm_non_json_answer_is_reported() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>nein</html>")

    client = ChatClient(
        base_url="http://test/v1", api_key="", model="m", transport=httpx.MockTransport(handler)
    )
    with pytest.raises(LLMError) as err:
        client.complete([{"role": "user", "content": "x"}])
    assert "kein JSON" in str(err.value)


def test_chat_client_repr_hides_the_key() -> None:
    client = ChatClient(base_url="http://x/v1", api_key="streng-geheim", model="m")
    assert "streng-geheim" not in repr(client)
    assert "m" in repr(client)
    with pytest.raises(LLMError):
        parse_response({})


class Etwas:
    """Eigener Typ für den Schema-Test."""


def test_tools_schema_for_container_types_and_unknown_annotation() -> None:
    @tool()
    def sammle(items: list[str], karte: dict[str, int]) -> str:
        """Sammelt Werte."""
        return json.dumps([items, karte])

    assert sammle.parameters["properties"]["items"]["type"] == "array"
    assert sammle.parameters["properties"]["karte"]["type"] == "object"

    def fremd(x: Etwas) -> str:
        """Nimmt einen eigenen Typ."""
        return str(x)

    assert tool()(fremd).parameters["properties"]["x"]["type"] == "string"

    def doppelt(x: int, x2: int = 1) -> str:  # noqa: ARG001
        """Zwei Zahlen."""
        return "ok"

    assert tool()(doppelt).parameters["required"] == ["x"]


def test_tools_parse_arguments_edge_cases() -> None:
    assert parse_arguments(None) == {}
    assert parse_arguments("") == {}
    assert parse_arguments({"a": 1}) == {"a": 1}
    with pytest.raises(ToolArgumentError):
        parse_arguments("[1, 2]")


def test_tools_register_function_directly_and_get() -> None:
    def sage() -> str:
        """Sagt etwas."""
        return "hallo"

    reg = Registry()
    reg.register(sage)
    assert reg.get("sage").fn() == "hallo"
    assert reg.names() == ["sage"]


def test_tools_unknown_tool_with_empty_registry() -> None:
    result = Registry().dispatch("nichts", "{}")
    assert result.is_error is True
    assert "keine" in result.text


def test_tools_write_tool_error_inside_function_is_reported(tmp_path: Path) -> None:
    @tool(writes=True)
    def write_note(name: str) -> str:  # gleicher Name wie das echte Werkzeug
        """Schreibt und scheitert."""
        raise OSError("Platte voll")

    reg = Registry(approval=lambda req: True)
    reg.register(write_note)
    result = reg.dispatch("write_note", '{"name": "x.txt"}')
    assert result.is_error is True
    assert "Platte voll" in result.text


def test_wiki_rejects_invalid_slug_and_bad_frontmatter(tmp_path: Path) -> None:
    wiki = Wiki(tmp_path / "wiki")
    with pytest.raises(WikiError):
        wiki.write("...", "x", links=[])

    seite = tmp_path / "wiki" / "pages" / "kaputt.md"
    seite.parent.mkdir(parents=True, exist_ok=True)
    seite.write_text("---\nkein: [yaml\n---\nText\n", encoding="utf-8")
    assert "kaputt" in wiki.lint()["ohne_frontmatter"]

    seite.write_text("---\ntitle: x\n---\nohne Ende", encoding="utf-8")
    assert "kaputt" in wiki.lint()["ohne_frontmatter"]


def test_wiki_index_summary_is_shortened(tmp_path: Path) -> None:
    wiki = Wiki(tmp_path / "wiki")
    wiki.write("lang", "wort " * 60, links=[])
    index = (tmp_path / "wiki" / "index.md").read_text(encoding="utf-8")
    assert "…" in index
    assert len(max(index.splitlines(), key=len)) < 130


def test_tool_definition_error_names_the_function() -> None:
    with pytest.raises(ToolDefinitionError) as err:

        @tool()
        def ohne_hinweis(a) -> str:  # type: ignore[no-untyped-def]
            """Ohne Typhinweis."""
            return str(a)

    assert "ohne_hinweis" in str(err.value)
