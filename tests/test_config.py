"""R01–R03: configuration precedence and key resolution."""

from __future__ import annotations

from pathlib import Path

import pytest

from skillagent.config import ConfigError, load_config


def test_r01_cli_beats_env_beats_toml_beats_profile(tmp_path: Path) -> None:
    toml = tmp_path / "skillagent.toml"
    toml.write_text('model = "aus-toml"\nmax_turns = 7\n', encoding="utf-8")
    env = {"SKILLAGENT_MODEL": "aus-env", "OPENAI_API_KEY": "env-schluessel"}
    cfg = load_config(cli={"model": "aus-cli"}, toml_path=toml, env=env)
    assert cfg.model == "aus-cli"
    assert cfg.max_turns == 7  # aus der TOML, nicht der Profilvorgabe 12
    assert cfg.api_key == "env-schluessel"

    cfg2 = load_config(toml_path=toml, env=env)
    assert cfg2.model == "aus-env"

    cfg3 = load_config(toml_path=None, env={})
    assert cfg3.model == "Nemotron-3.5-Bolt-E4B"
    assert cfg3.max_turns == 12


def test_r01_key_resolution_openai_key_beats_profile_variable() -> None:
    cfg = load_config(
        cli={"profile": "cloud"},
        env={"OPENAI_API_KEY": "generisch", "OLLAMA_API_KEY": "profil"},
    )
    assert cfg.api_key == "generisch"

    cfg2 = load_config(cli={"profile": "cloud"}, env={"OLLAMA_API_KEY": "profil"})
    assert cfg2.api_key == "profil"
    assert cfg2.base_url == "https://ollama.com/v1"


def test_r02_missing_key_in_cloud_profile_names_both_variables() -> None:
    with pytest.raises(ConfigError) as err:
        load_config(cli={"profile": "cloud"}, env={})
    text = str(err.value)
    assert "OLLAMA_API_KEY" in text
    assert "OPENAI_API_KEY" in text


def test_r02_local_profile_runs_without_key() -> None:
    cfg = load_config(env={})
    assert cfg.profile == "local"
    assert cfg.api_key == ""
    assert cfg.base_url == "http://127.0.0.1:8080/v1"


def test_r03_unknown_toml_key_lists_valid_keys(tmp_path: Path) -> None:
    toml = tmp_path / "skillagent.toml"
    toml.write_text('modelx = "tippfehler"\n', encoding="utf-8")
    with pytest.raises(ConfigError) as err:
        load_config(toml_path=toml, env={})
    text = str(err.value)
    assert "modelx" in text
    assert "max_turns" in text
    assert "notes_dir" in text
