"""R57: CLI tables, R32 wiring into the agent, skill command edge cases."""

from __future__ import annotations

from pathlib import Path

import pytest

from skillagent import cli
from skillagent.config import AgentConfig
from skillagent.loop import SKILL_HINT_TEMPLATE
from skillagent.skills import SkillLibrary, skills_tools
from skillagent.tools import Registry

from .test_skills import DANGEROUS_SKILL, SCHEMA_SKILL, _write


@pytest.fixture
def korpus(config: AgentConfig, tmp_path: Path) -> Path:
    """Two skills below the configured skills directory."""
    _write(config.skills_dir / "a" / "SKILL.md", SCHEMA_SKILL)
    _write(config.skills_dir / "b" / "SKILL.md", DANGEROUS_SKILL)
    _write(config.skills_dir / "kaputt" / "SKILL.md", "# ohne Frontmatter\n")
    return config.skills_dir


def test_cli_skills_list_prints_a_table(
    korpus: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    config = cli.load_config(cli=None, toml_path=None, env={"SKILLAGENT_SKILLS_DIR": str(korpus)})
    monkeypatch.setattr(cli, "load_config", lambda **kwargs: config)
    code = cli.main(["skills", "list"])
    aus = capsys.readouterr()
    assert code == 0
    assert "Skill" in aus.out and "Beschreibung" in aus.out and "Trigger" in aus.out
    assert "api-design-rest" in aus.out
    assert "db-migration" in aus.out
    assert "Warnung:" in aus.err


def test_cli_tools_list_marks_writing_tools(
    korpus: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    config = cli.load_config(cli=None, toml_path=None, env={"SKILLAGENT_SKILLS_DIR": str(korpus)})
    monkeypatch.setattr(cli, "load_config", lambda **kwargs: config)
    code = cli.main(["tools"])
    aus = capsys.readouterr()
    assert code == 0
    assert "write_note" in aus.out and "schreibt" in aus.out
    assert "list_notes" in aus.out and "liest" in aus.out
    assert "skill_load" in aus.out


def test_cli_skills_without_subcommand_and_without_target(
    korpus: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    config = cli.load_config(cli=None, toml_path=None, env={"SKILLAGENT_SKILLS_DIR": str(korpus)})
    monkeypatch.setattr(cli, "load_config", lambda **kwargs: config)
    assert cli.main(["skills"]) == 2
    assert cli.main(["skills", "sync"]) == 2
    assert "Aufruf: skillagent skills sync" in capsys.readouterr().err


def test_cli_skills_list_on_empty_corpus(
    config: AgentConfig, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "load_config", lambda **kwargs: config)
    assert cli.main(["skills", "list"]) == 0
    assert "Keine Skills" in capsys.readouterr().out


def test_cli_skills_sync_reports_failure(
    config: AgentConfig, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "load_config", lambda **kwargs: config)

    def kaputt(url: str, ziel: Path) -> str:
        raise RuntimeError("kein Git-Verzeichnis")

    monkeypatch.setattr(cli, "sync_corpus", kaputt)
    assert cli.main(["skills", "sync", "https://example.org/x"]) == 1
    assert "Sync fehlgeschlagen" in capsys.readouterr().err


def test_agent_sets_the_skill_hint_from_the_question(config: AgentConfig, korpus: Path) -> None:
    agent = cli.build_agent(config, "s-hint")
    assert agent.skills is not None
    assert agent.skill_hint == ""
    from skillagent.llm import LLMResponse

    from .conftest import ScriptedClient

    agent.client = ScriptedClient([LLMResponse(content="ok")])  # type: ignore[assignment]
    agent.ask("Wir brauchen eine REST API")
    assert SKILL_HINT_TEMPLATE.format(namen="api-design-rest") in agent.system_prompt()
    assert "skill_load" in agent.system_prompt()

    agent.ask("Wetter und Sonne")
    assert "Verfügbare Skills" not in agent.system_prompt()


def test_skill_hint_is_absent_without_a_library(config: AgentConfig) -> None:
    agent = cli.build_agent(config, "s-ohne")
    agent.skills = None
    assert "Verfügbare Skills" not in agent.system_prompt()


def test_library_warns_on_missing_directory(tmp_path: Path) -> None:
    library = SkillLibrary(tmp_path / "gibtsnicht")
    assert library.load() == []
    assert any("fehlt" in w for w in library.warnings())


def test_library_warns_on_broken_registry(tmp_path: Path) -> None:
    (tmp_path / "registry.json").write_text("{kein json", encoding="utf-8")
    library = SkillLibrary(tmp_path)
    assert library.load() == []
    assert any("kein JSON" in w for w in library.warnings())


def test_skills_tools_state_is_per_registry(tmp_path: Path) -> None:
    _write(tmp_path / "a" / "SKILL.md", SCHEMA_SKILL)
    library = SkillLibrary(tmp_path)
    library.load()
    erste = Registry()
    erste.add_all(skills_tools(library))
    zweite = Registry()
    zweite.add_all(skills_tools(library))
    # Seit ST11 liefert skill_load die Kurzfassung (R149); der Volltext kommt über full=true (R150).
    kurz = erste.dispatch("skill_load", '{"name": "api-design-rest"}').text
    assert "api-design-rest" in kurz and "Nicht zitieren." in kurz
    assert (
        "REST-API entwerfen"
        in zweite.dispatch("skill_load", '{"name": "api-design-rest", "full": true}').text
    )
