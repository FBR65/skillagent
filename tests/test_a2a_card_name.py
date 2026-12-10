"""R45/R72: Kartenname und Beschreibung kommen aus der Konfiguration."""

from __future__ import annotations

from typing import Any

from skillagent.a2a_server import A2AApp
from skillagent.a2a_tasks import TaskStore
from skillagent.config import AgentConfig, load_config


def _karte(config: AgentConfig) -> dict[str, Any]:
    app = A2AApp(config, store=TaskStore(config.memory_dir), agent_factory=lambda ctx: None)
    return app.card()


def test_card_name_and_description_come_from_config(config: AgentConfig) -> None:
    karte = _karte(config)
    assert karte["name"] == "skillagent-test"
    assert karte["description"] == "Testagent"
    assert karte["name"] != config.a2a_host


def test_card_name_from_toml(tmp_path: Any) -> None:
    toml = tmp_path / "agent.toml"
    toml.write_text(
        '[a2a]\nname = "recherche-agent"\ndescription = "Sucht Quellen."\n', encoding="utf-8"
    )
    cfg = load_config(env={}, toml_path=toml)
    karte = _karte(cfg)
    assert karte["name"] == "recherche-agent"
    assert karte["description"] == "Sucht Quellen."


def test_card_name_from_environment(tmp_path: Any) -> None:
    cfg = load_config(
        env={
            "SKILLAGENT_A2A_NAME": "aus-der-umgebung",
            "SKILLAGENT_MEMORY_DIR": str(tmp_path),
        }
    )
    assert cfg.a2a_name == "aus-der-umgebung"
    assert _karte(cfg)["name"] == "aus-der-umgebung"


def test_default_name_is_stable(tmp_path: Any) -> None:
    cfg = load_config(env={"SKILLAGENT_MEMORY_DIR": str(tmp_path)})
    assert cfg.a2a_name == "skillagent"
    assert cfg.a2a_description
