"""Two config branches: an mcp entry that is no table, and a non-list servers value."""

from __future__ import annotations

from pathlib import Path

import pytest

from skillagent.config import ConfigError, load_config


def test_mcp_entry_must_be_a_table(tmp_path: Path) -> None:
    toml = tmp_path / "c.toml"
    toml.write_text('[mcp]\nservers = ["nur ein Name"]\n', encoding="utf-8")
    with pytest.raises(ConfigError) as err:
        load_config(toml_path=toml, env={})
    assert "Tabelle" in str(err.value)


def test_mcp_servers_must_be_a_list(tmp_path: Path) -> None:
    toml = tmp_path / "c.toml"
    toml.write_text('[mcp]\nservers = "keine Liste"\n', encoding="utf-8")
    with pytest.raises(ConfigError) as err:
        load_config(toml_path=toml, env={})
    assert "Liste" in str(err.value)
