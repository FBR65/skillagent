"""A2A in the agent and in the CLI: a2a_send tool, `serve`, real end-to-end."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from starlette.testclient import TestClient

from skillagent import cli
from skillagent.a2a_client import A2AClient
from skillagent.a2a_tasks import TASK_STATE_COMPLETED, TaskStore
from skillagent.config import AgentConfig, ConfigError
from skillagent.llm import LLMResponse
from skillagent.loop import Answer

from .conftest import ScriptedClient, call
from .support.a2a_runner import RunningApp


class EchoAgent:
    """Answers with a fixed text."""

    def ask(self, question: str) -> Answer:
        """Answer."""
        return Answer(text="echote Antwort")


def test_build_agent_registers_a2a_send(config: AgentConfig) -> None:
    agent = cli.build_agent(config, "a2a-tool")
    assert "a2a_send" in agent.registry.names()
    assert agent.registry.get("a2a_send").writes is False


def test_serve_builds_an_app_with_card_and_skills(
    config: AgentConfig, capsys: pytest.CaptureFixture[str]
) -> None:
    from .test_skills import SCHEMA_SKILL, _write

    _write(config.skills_dir / "api" / "SKILL.md", SCHEMA_SKILL)
    gesehen: dict[str, Any] = {}

    def fake_run(app: Any, host: str, port: int) -> None:
        gesehen["app"] = app
        gesehen["host"] = host
        gesehen["port"] = port

    assert cli._serve(config, runner=fake_run) == 0
    assert gesehen["host"] == "127.0.0.1"
    aus = capsys.readouterr().out
    assert "A2A-Server" in aus and "Agent-Card" in aus
    client = TestClient(gesehen["app"])
    card = client.get("/.well-known/agent-card.json").json()
    assert card["skills"][0]["id"] == "api-design-rest"


def test_serve_reports_config_errors(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def kaputt(**kwargs: object) -> AgentConfig:
        raise ConfigError("kein Schlüssel")

    monkeypatch.setattr(cli, "load_config", kaputt)
    assert cli.main(["serve"]) == 1
    assert "Konfigurationsfehler" in capsys.readouterr().err


@pytest.mark.integration
def test_real_agent_answers_over_a2a(tmp_path: Any) -> None:
    """Ende-zu-Ende: echter Port, echter Agent, echte Modellantwort."""
    from skillagent.a2a_server import A2AApp
    from skillagent.config import load_config

    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "kurs.txt").write_text("Der Kurs startet am 12. Januar 2027.", encoding="utf-8")
    config = load_config(
        env={"SKILLAGENT_NOTES_DIR": str(notes), "SKILLAGENT_MEMORY_DIR": str(tmp_path / "mem")}
    )
    store = TaskStore(config.memory_dir / "real")

    def build(port: int) -> Any:
        cfg = replace(config, a2a_port=port)
        return A2AApp(
            cfg,
            store=store,
            agent_factory=lambda ctx: cli.build_agent(cfg, f"a2a-{ctx}"),
            skills=[],
        ).app()

    with RunningApp(factory=build) as laufend:
        client = A2AClient(laufend.base_url)
        ergebnis = client.send("Wann startet der Kurs?")
        client.close()
    assert ergebnis.state == TASK_STATE_COMPLETED
    assert "Januar" in ergebnis.text or "2027" in ergebnis.text


def test_agent_uses_the_a2a_tool_through_the_loop(config: AgentConfig) -> None:
    def build(port: int) -> Any:
        from skillagent.a2a_server import A2AApp

        cfg = replace(config, a2a_port=port)
        return A2AApp(
            cfg,
            store=TaskStore(config.memory_dir / "peer"),
            agent_factory=lambda ctx: EchoAgent(),
            skills=[],
        ).app()

    with RunningApp(factory=build) as laufend:
        cfg = replace(config, a2a_peers=(laufend.base_url,))
        agent = cli.build_agent(cfg, "loop-a2a")
        agent.client = ScriptedClient(
            [
                LLMResponse(
                    tool_calls=[
                        call(
                            "a2a_send",
                            f'{{"url": "{laufend.base_url}", "text": "Wie geht es?"}}',
                        )
                    ],
                    finish_reason="tool_calls",
                ),
                LLMResponse(content="Der Partner sagt: echote Antwort", finish_reason="stop"),
            ]
        )  # type: ignore[assignment]
        antwort = agent.ask("Frage den Partner")
    assert "Partner" in antwort.text
    client = agent.client
    assert isinstance(client, ScriptedClient)
    tool = [m for m in client.requests[1]["messages"] if m.get("role") == "tool"]
    assert tool and "echote Antwort" in tool[0]["content"]
