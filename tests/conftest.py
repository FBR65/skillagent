"""Shared fixtures."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from skillagent.config import AgentConfig
from skillagent.llm import LLMResponse, ToolCall
from skillagent.memory import SessionStore, ToolLogger
from skillagent.tools import Registry
from skillagent.wiki import Wiki


class ScriptedClient:
    """A client that replays prepared answers and records the requests."""

    def __init__(self, answers: Sequence[LLMResponse]) -> None:
        self._answers = list(answers)
        self.requests: list[dict[str, Any]] = []

    def complete(
        self, messages: Sequence[dict[str, Any]], tools: Sequence[dict[str, Any]] = ()
    ) -> LLMResponse:
        self.requests.append({"messages": [dict(m) for m in messages], "tools": list(tools)})
        if not self._answers:
            return LLMResponse(content="fertig", finish_reason="stop")
        return self._answers.pop(0)


def call(name: str, arguments: str = "{}", call_id: str | None = None) -> ToolCall:
    """Shorthand for one tool call."""
    return ToolCall(id=call_id or f"call_{name}", name=name, arguments=arguments)


@pytest.fixture
def config(tmp_path: Path) -> AgentConfig:
    """A configuration rooted in the test's temporary directory."""
    notes = tmp_path / "notes"
    notes.mkdir()
    return AgentConfig(
        profile="local",
        base_url="http://127.0.0.1:9/v1",
        api_key="",
        model="test-modell",
        max_tokens=256,
        max_turns=4,
        temperature=0.0,
        notes_dir=notes,
        skills_dir=tmp_path / "skills",
        memory_dir=tmp_path / "memory",
        wiki_index_budget=6000,
        a2a_name="skillagent-test",
        a2a_description="Testagent",
        a2a_host="127.0.0.1",
        a2a_port=8787,
        a2a_rpc_path="/rpc",
        a2a_token="",
        a2a_max_body_bytes=1048576,
        a2a_peers=(),
    )


@pytest.fixture
def wiki(config: AgentConfig) -> Wiki:
    """An empty wiki."""
    return Wiki(config.memory_dir / "wiki", index_budget=config.wiki_index_budget)


@pytest.fixture
def store(config: AgentConfig) -> SessionStore:
    """A session store."""
    return SessionStore(config.memory_dir)


@pytest.fixture
def tool_log(config: AgentConfig) -> ToolLogger:
    """A tool log."""
    return ToolLogger(config.memory_dir)


@pytest.fixture
def registry() -> Registry:
    """An empty registry without an approval callback."""
    return Registry()
