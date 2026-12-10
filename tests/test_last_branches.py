"""Last uncovered branches: config coercions, open frontmatter, empty note search."""

from __future__ import annotations

from pathlib import Path

import pytest

from skillagent.builtin import notes_tools
from skillagent.config import ConfigError, load_config
from skillagent.tools import Registry
from skillagent.wiki import Wiki


def test_config_temperature_must_be_a_number(tmp_path: Path) -> None:
    toml = tmp_path / "c.toml"
    toml.write_text('temperature = "warm"\n', encoding="utf-8")
    with pytest.raises(ConfigError) as err:
        load_config(toml_path=toml, env={})
    assert "temperature" in str(err.value)


def test_config_a2a_must_be_a_table(tmp_path: Path) -> None:
    toml = tmp_path / "c.toml"
    toml.write_text("a2a = 5\n", encoding="utf-8")
    with pytest.raises(ConfigError) as err:
        load_config(toml_path=toml, env={})
    assert "[a2a]" in str(err.value)


def test_config_takes_the_generic_key_for_a_profile_without_one() -> None:
    cfg = load_config(env={"OPENAI_API_KEY": "generisch"})
    assert cfg.profile == "local"
    assert cfg.api_key == "generisch"


def test_wiki_page_with_open_frontmatter_is_unreadable(tmp_path: Path) -> None:
    wiki = Wiki(tmp_path / "wiki")
    wiki.write("start", "Inhalt", links=[])
    (tmp_path / "wiki" / "pages" / "start.md").write_text("---\ntitle: start\nText\n", "utf-8")
    assert "start" in wiki.lint()["ohne_frontmatter"]


def test_search_notes_without_hit(tmp_path: Path) -> None:
    notes = tmp_path / "notes3"
    notes.mkdir()
    (notes / "a.txt").write_text("nichts", encoding="utf-8")
    reg = Registry()
    reg.add_all(notes_tools(notes))
    result = reg.dispatch("search_notes", '{"wort": "fehlt"}')
    assert result.is_error is False
    assert "Kein Treffer" in result.text


def test_list_notes_on_empty_folder(tmp_path: Path) -> None:
    notes = tmp_path / "leer"
    notes.mkdir()
    reg = Registry()
    reg.add_all(notes_tools(notes))
    result = reg.dispatch("list_notes", "{}")
    assert result.is_error is False
    assert "keine .txt-Datei" in result.text
