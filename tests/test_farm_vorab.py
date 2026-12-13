"""OST6: `--farm` lädt den Orchestrator-Skill vorab (E21)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from skillagent.config import load_config
from skillagent.loop import Agent
from skillagent.memory import SessionStore, ToolLogger
from skillagent.skills import SkillLibrary
from skillagent.tools import Registry
from skillagent.wiki import Wiki


class _Client:
    """Antwortet immer dasselbe."""

    def complete(self, messages: Any, tools: Any) -> Any:
        """Eine leere Antwort, ohne Werkzeuge."""

        class Antwort:
            content = "Fertig."
            tool_calls: list[Any] = []

        return Antwort()


def _agent(tmp_path: Path, *, vorab: tuple[str, ...]) -> Agent:
    skills_dir = Path(__file__).parents[1] / "skills"
    lib = SkillLibrary(skills_dir)
    lib.load()
    config = load_config(toml_path=skills_dir.parent / "examples" / "configs" / "notizen.toml")
    return Agent(
        config,
        Registry(),
        _Client(),  # type: ignore[arg-type]
        Wiki(tmp_path / "wiki"),
        session="pruefung",
        store=SessionStore(tmp_path),
        tool_logger=ToolLogger(tmp_path),
        skills=lib,
        vorab=vorab,
    )


def test_e21_vorab_geladener_skill_steht_im_prompt(tmp_path: Path) -> None:
    """Der vorab geladene Skill bringt seine Regeln in den Systemprompt."""
    agent = _agent(tmp_path, vorab=("farm-orchestrator",))
    prompt = agent.system_prompt()
    assert "Auftrag" in prompt
    assert "Lücken" in prompt
    # Die Werkzeugliste nennt farm_dispatch, sobald die Werkzeuge eingetragen sind;
    # hier ist das Register leer, deshalb steht der Name nur im Kurztext des Skills.
    assert "farm-orchestrator" in prompt


def test_e21_ohne_vorab_kein_skilltext(tmp_path: Path) -> None:
    """Ohne `--farm` bleibt der Prompt ohne den Orchestrator-Skill."""
    agent = _agent(tmp_path, vorab=())
    prompt = agent.system_prompt()
    assert "Lücken" not in prompt


def test_e21_pflichtabschnitte_greifen_ohne_skill_load(tmp_path: Path) -> None:
    """Die Formprüfung greift, weil der Skill als geladen gilt (R153)."""
    agent = _agent(tmp_path, vorab=("farm-orchestrator",))
    fehlend = agent._fehlende_abschnitte("Nur Fließtext, keine Gliederung.", ["farm-orchestrator"])
    assert fehlend == ["Auftrag", "Teile", "Ergebnis", "Lücken"]
    gut = "# Auftrag\nx\n# Teile\ny\n# Ergebnis\nz\n# Lücken\nkeine"
    assert agent._fehlende_abschnitte(gut, ["farm-orchestrator"]) == []


def test_e20_arbeiter_hat_a2a_send_orchestrator_nicht(
    tmp_path: Path, monkeypatch: Any
) -> None:
    """Ohne `--farm` darf ein Arbeiter `a2a_send` haben, mit `--farm` nicht (E21, §12)."""
    from skillagent import cli

    skills_dir = Path(__file__).parents[1] / "skills"
    cfg = skills_dir.parent / "examples" / "configs" / "notizen.toml"
    config = load_config(toml_path=cfg)

    monkeypatch.setattr(cli, "confirm", lambda *a, **k: True)
    ohne = cli.build_agent(config, "pruefung", None)
    assert "a2a_send" in ohne.registry.names()
    assert "farm_dispatch" not in ohne.registry.names()

    farm_pfad = tmp_path / "farm.toml"
    farm_pfad.write_text(
        """
[farm]
max_depth = 3

[[agent]]
name = "a0"
url = "http://127.0.0.1:1"
token = "t"
skills = ["s"]
""",
        encoding="utf-8",
    )
    mit = cli.build_agent(config, "pruefung", str(farm_pfad))
    assert "a2a_send" not in mit.registry.names()
    assert "farm_dispatch" in mit.registry.names()
    assert "farm_agents" in mit.registry.names()
