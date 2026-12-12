"""R10–R17, R75: tool declaration, dispatch, path guard, approval gate."""

from __future__ import annotations

from pathlib import Path

import pytest

from skillagent.builtin import memory_tools, notes_tools
from skillagent.tools import (
    WRITE_TOOLS,
    Registry,
    ToolDefinitionError,
    ToolRequest,
    tool,
)
from skillagent.wiki import Wiki


def test_r10_schema_from_type_hints_and_docstring() -> None:
    @tool()
    def addiere(a: int, b: float = 2.0) -> str:
        """Addiert zwei Zahlen."""
        return str(a + b)

    assert addiere.name == "addiere"
    assert addiere.description == "Addiert zwei Zahlen."
    params = addiere.parameters
    assert params["type"] == "object"
    assert params["properties"]["a"]["type"] == "integer"
    assert params["properties"]["b"]["type"] == "number"
    assert params["properties"]["b"]["default"] == 2.0
    assert params["required"] == ["a"]


def test_r11_unannotated_parameter_is_rejected() -> None:
    with pytest.raises(ToolDefinitionError) as err:

        @tool()
        def kaputt(a) -> str:  # type: ignore[no-untyped-def]
            """Ohne Typhinweis."""
            return str(a)

    assert "kaputt" in str(err.value)


def test_r75_writing_tool_must_be_declared() -> None:
    @tool(writes=True)
    def heimlich(text: str) -> str:
        """Schreibt ohne Freigabeliste."""
        return text

    with pytest.raises(ToolDefinitionError) as err:
        Registry().register(heimlich)
    assert "heimlich" in str(err.value)
    assert "write_note" in str(err.value)


def test_r12_unknown_tool_lists_available(registry: Registry, tmp_path: Path) -> None:
    for fn in notes_tools(tmp_path):
        registry.register(fn)
    result = registry.dispatch("gibtsnicht", "{}")
    assert result.is_error is True
    assert "Unbekanntes Werkzeug: gibtsnicht" in result.text
    assert "list_notes" in result.text


def test_r13_exception_becomes_error_with_next_step(registry: Registry, tmp_path: Path) -> None:
    for fn in notes_tools(tmp_path):
        registry.register(fn)
    result = registry.dispatch("read_note", '{"name": "fehlt.txt"}')
    assert result.is_error is True
    assert "fehlt.txt" in result.text
    # der Fehlertext sagt, was als Nächstes zu tun ist
    assert "list_notes" in result.text


def test_r14_missing_argument_is_reported_without_calling(
    registry: Registry, tmp_path: Path
) -> None:
    for fn in notes_tools(tmp_path):
        registry.register(fn)
    result = registry.dispatch("read_note", "{}")
    assert result.is_error is True
    assert "Fehlende Argumente" in result.text
    assert "name" in result.text


def test_r07_broken_json_arguments_become_error(registry: Registry, tmp_path: Path) -> None:
    for fn in notes_tools(tmp_path):
        registry.register(fn)
    result = registry.dispatch("list_notes", "{kaputt")
    assert result.is_error is True
    assert "JSON" in result.text


def test_r15_path_traversal_reads_only_notes_dir(registry: Registry, tmp_path: Path) -> None:
    notes = tmp_path / "notes"
    notes.mkdir(exist_ok=True)
    (notes / "plan.txt").write_text("Inhalt", encoding="utf-8")
    (tmp_path / "passwords.txt").write_text("GEHEIM", encoding="utf-8")
    for fn in notes_tools(notes):
        registry.register(fn)

    for evil in ("../passwords.txt", "/etc/passwd", "../../passwords.txt"):
        result = registry.dispatch("read_note", f'{{"name": "{evil}"}}')
        assert result.is_error is True
        assert "GEHEIM" not in result.text
    assert "Keine Notiz namens passwords.txt" in r16_text(registry)


def r16_text(registry: Registry) -> str:
    """Second call: the traversal target inside notes/ does not exist."""
    return registry.dispatch("read_note", '{"name": "../passwords.txt"}').text


def test_r16_write_note_without_approval_has_no_effect(tmp_path: Path) -> None:
    reg = Registry(approval=None)
    for fn in notes_tools(tmp_path):
        reg.register(fn)
    ziel = tmp_path / "neu.txt"
    result = reg.dispatch("write_note", '{"name": "neu.txt", "text": "x"}')
    assert result.is_error is True
    assert result.text.startswith("wartet_freigabe")
    assert not ziel.exists()


def test_r16_refusing_approval_has_no_effect(tmp_path: Path) -> None:
    gesehen: list[ToolRequest] = []

    def ablehnen(req: ToolRequest) -> bool:
        gesehen.append(req)
        return False

    reg = Registry(approval=ablehnen)
    for fn in notes_tools(tmp_path):
        reg.register(fn)
    result = reg.dispatch("write_note", '{"name": "neu.txt", "text": "x"}')
    assert result.is_error is True
    assert result.text.startswith("wartet_freigabe")
    assert not (tmp_path / "neu.txt").exists()
    assert gesehen and gesehen[0].name == "write_note"
    assert "neu.txt" in gesehen[0].wirkung


def test_r16_approving_writes_the_file(tmp_path: Path) -> None:
    reg = Registry(approval=lambda req: True)
    for fn in notes_tools(tmp_path):
        reg.register(fn)
    result = reg.dispatch("write_note", '{"name": "neu.txt", "text": "Inhalt"}')
    assert result.is_error is False
    assert (tmp_path / "neu.txt").read_text(encoding="utf-8") == "Inhalt"


def test_r17_search_notes_names_file_and_line(registry: Registry, tmp_path: Path) -> None:
    notes = tmp_path / "notes2"
    notes.mkdir()
    (notes / "a.txt").write_text("Zeile eins\nKursstart im Mai\n", encoding="utf-8")
    for fn in notes_tools(notes):
        registry.register(fn)
    result = registry.dispatch("search_notes", '{"wort": "Kursstart"}')
    assert result.is_error is False
    assert "a.txt" in result.text
    assert "2" in result.text


def test_write_tools_set_matches_spec() -> None:
    """§4.3 nennt vier freigabepflichtige Wirkungen; `run_skill_script` kam mit ST9 (R118)."""
    assert {"write_note", "memory_write", "run_skill_script"} == WRITE_TOOLS


def test_memory_write_is_a_write_tool(tmp_path: Path) -> None:
    wiki = Wiki(tmp_path / "wiki")
    tools = memory_tools(wiki)
    namen = {t.name: t.writes for t in tools}
    assert namen["memory_write"] is True
    assert namen["memory_search"] is False
    assert namen["memory_read"] is False
    assert namen["memory_lint"] is False


def test_r15_write_note_gets_the_txt_extension(tmp_path: Path) -> None:
    """Eine geschriebene Notiz trägt `.txt`, sonst findet `list_notes` sie nicht (R15–R17)."""
    from skillagent.builtin import notes_tools
    from skillagent.tools import Registry

    registry = Registry(approval=lambda req: True)
    registry.add_all(notes_tools(tmp_path))
    registry.dispatch("write_note", {"name": "pruefung", "text": "inhalt"})
    assert (tmp_path / "pruefung.txt").read_text() == "inhalt"
    assert "pruefung.txt" in registry.dispatch("list_notes", {}).text
