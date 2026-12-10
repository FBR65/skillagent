"""R18–R21: the loop."""

from __future__ import annotations

from pathlib import Path

from skillagent.builtin import notes_tools
from skillagent.config import AgentConfig
from skillagent.llm import LLMResponse
from skillagent.loop import Agent, build_system_prompt
from skillagent.memory import SessionStore, ToolLogger
from skillagent.tools import Registry
from skillagent.wiki import Wiki

from .conftest import ScriptedClient, call


def _agent(config: AgentConfig, answers: list[LLMResponse], **kw: object) -> tuple[Agent, Registry]:
    registry = Registry(approval=lambda req: True)
    for fn in notes_tools(config.notes_dir):
        registry.register(fn)
    wiki = Wiki(config.memory_dir / "wiki")
    agent = Agent(
        config,
        registry,
        ScriptedClient(answers),  # type: ignore[arg-type]
        wiki,
        store=SessionStore(config.memory_dir),
        tool_logger=ToolLogger(config.memory_dir),
        **kw,  # type: ignore[arg-type]
    )
    return agent, registry


def test_r18_two_tool_calls_in_one_turn(config: AgentConfig) -> None:
    (config.notes_dir / "plan.txt").write_text("Kursstart im Mai", encoding="utf-8")
    answers = [
        LLMResponse(
            tool_calls=[
                call("list_notes", "{}", "call_a"),
                call("read_note", '{"name": "plan.txt"}', "call_b"),
            ],
            finish_reason="tool_calls",
        ),
        LLMResponse(content="Der Kurs startet im Mai.", finish_reason="stop"),
    ]
    agent, _ = _agent(config, answers)
    answer = agent.ask("Wann startet der Kurs?")
    assert answer.stop_reason == "stop"
    assert answer.text == "Der Kurs startet im Mai."

    client = agent.client
    assert isinstance(client, ScriptedClient)
    zweite = client.requests[1]["messages"]
    ids = [m.get("tool_call_id") for m in zweite if m.get("role") == "tool"]
    assert ids == ["call_a", "call_b"]
    assert any(
        "Kursstart im Mai" in str(m.get("content")) for m in zweite if m.get("role") == "tool"
    )


def test_r19_stops_after_max_turns(config: AgentConfig) -> None:
    immer = [LLMResponse(tool_calls=[call("list_notes", "{}")], finish_reason="tool_calls")] * 10
    agent, _ = _agent(config, immer)
    answer = agent.ask("frage")
    assert answer.stop_reason == "max_turns"
    assert "Nach 4 Schritten abgebrochen" in answer.text
    client = agent.client
    assert isinstance(client, ScriptedClient)
    assert len(client.requests) == config.max_turns


def test_r19_text_follows_configured_max_turns(config: AgentConfig) -> None:
    from dataclasses import replace

    cfg = replace(config, max_turns=3)
    immer = [LLMResponse(tool_calls=[call("list_notes", "{}")], finish_reason="tool_calls")] * 10
    agent, _ = _agent(cfg, immer)
    answer = agent.ask("frage")
    assert "Nach 3 Schritten abgebrochen" in answer.text
    assert "12" not in answer.text


def test_r20_tool_log_has_one_line_per_call(config: AgentConfig) -> None:
    (config.notes_dir / "a.txt").write_text("x", encoding="utf-8")
    answers = [
        LLMResponse(
            tool_calls=[call("read_note", '{"name": "a.txt"}')], finish_reason="tool_calls"
        ),
        LLMResponse(content="ok", finish_reason="stop"),
    ]
    agent, _ = _agent(config, answers)
    agent.ask("lies a")
    log = ToolLogger(config.memory_dir)
    zeilen = log.lines()
    assert len(zeilen) == 1
    assert set(zeilen[0]) == {"session", "tool", "args_hash", "ok", "ms"}
    assert zeilen[0]["tool"] == "read_note"
    assert zeilen[0]["ok"] is True


def test_r21_system_prompt_order_and_golden_text() -> None:
    prompt = build_system_prompt(
        role_text="ROLLE",
        skill_hint="SKILLS: api-design-rest",
        wiki_index="# Wiki Index\n- [[urlaub]] — Reise",
        tool_names=["list_notes", "read_note"],
    )
    assert prompt == (
        "ROLLE\n\nSKILLS: api-design-rest\n\n# Wiki Index\n- [[urlaub]] — Reise\n\n"
        "Werkzeuge: list_notes, read_note"
    )
    ohne_hinweis = build_system_prompt(
        role_text="ROLLE", skill_hint="", wiki_index="", tool_names=["list_notes"]
    )
    assert ohne_hinweis == "ROLLE\n\nWerkzeuge: list_notes"


def test_r21_prompt_reaches_the_client(config: AgentConfig, tmp_path: Path) -> None:
    wiki = Wiki(config.memory_dir / "wiki")
    wiki.write("start", "Seite", links=[], tags=["meta"])
    agent, _ = _agent(config, [LLMResponse(content="ok")])
    agent.ask("frage")
    client = agent.client
    assert isinstance(client, ScriptedClient)
    system = client.requests[0]["messages"][0]
    assert system["role"] == "system"
    assert "Werkzeuge:" in system["content"]
