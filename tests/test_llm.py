"""R05–R09: request shape, answer parsing, error handling."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from skillagent.llm import ChatClient, LLMError, build_request, parse_response

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_notes",
            "description": "Lists the notes.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    }
]


def test_r05_request_contains_the_exact_fields() -> None:
    req = build_request(
        model="m",
        messages=[{"role": "user", "content": "hallo"}],
        tools=TOOLS,
        temperature=0.0,
        max_tokens=256,
    )
    assert set(req) == {"model", "messages", "temperature", "max_tokens", "tools", "tool_choice"}
    assert req["model"] == "m"
    assert req["max_tokens"] == 256
    assert req["tool_choice"] == "auto"
    assert req["tools"] == TOOLS


def test_r05_request_without_tools_has_no_tools_key() -> None:
    req = build_request(model="m", messages=[], tools=[], temperature=0.5, max_tokens=10)
    assert "tools" not in req
    assert "tool_choice" not in req


def test_r06_parse_content_and_tool_calls() -> None:
    payload = {
        "choices": [
            {
                "finish_reason": "tool_calls",
                "message": {
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "type": "function",
                            "function": {"name": "read_note", "arguments": '{"name": "a.txt"}'},
                        }
                    ],
                },
            }
        ]
    }
    resp = parse_response(payload)
    assert resp.finish_reason == "tool_calls"
    assert resp.content == ""
    assert len(resp.tool_calls) == 1
    assert resp.tool_calls[0].id == "call_1"
    assert resp.tool_calls[0].name == "read_note"
    assert json.loads(resp.tool_calls[0].arguments) == {"name": "a.txt"}


def test_r06_plain_answer() -> None:
    payload = {"choices": [{"finish_reason": "stop", "message": {"content": "Antwort"}}]}
    resp = parse_response(payload)
    assert resp.content == "Antwort"
    assert resp.tool_calls == []
    assert resp.finish_reason == "stop"


def _client(handler: Any) -> ChatClient:
    return ChatClient(
        base_url="http://test/v1",
        api_key="geheim-1234",
        model="m",
        max_tokens=64,
        transport=httpx.MockTransport(handler),
    )


def test_r08_retries_once_on_429_then_raises() -> None:
    seen: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(1)
        return httpx.Response(429, json={"error": {"message": "zu schnell"}})

    with pytest.raises(LLMError) as err:
        _client(handler).complete([{"role": "user", "content": "x"}])
    assert len(seen) == 2  # ein Wiederholungsversuch
    text = str(err.value)
    assert "429" in text
    assert "geheim-1234" not in text


def test_r08_second_attempt_succeeds() -> None:
    answers = [
        httpx.Response(429, json={"error": "zu schnell"}),
        httpx.Response(
            200, json={"choices": [{"finish_reason": "stop", "message": {"content": "ok"}}]}
        ),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        return answers.pop(0)

    assert _client(handler).complete([{"role": "user", "content": "x"}]).content == "ok"


def test_r09_tools_unsupported_names_model_and_hint() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": {"message": "unsupported parameter: tools"}})

    with pytest.raises(LLMError) as err:
        _client(handler).complete([{"role": "user", "content": "x"}], TOOLS)
    text = str(err.value)
    assert "Werkzeugaufrufe" in text
    assert "m" in text
