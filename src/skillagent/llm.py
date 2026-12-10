"""OpenAI-compatible chat client."""

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import httpx


class LLMError(Exception):
    """The endpoint answered with an error or an unusable payload."""


@dataclass
class ToolCall:
    """One requested tool call."""

    id: str
    name: str
    arguments: str


@dataclass
class LLMResponse:
    """One assistant turn."""

    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str = "stop"


def build_request(
    *,
    model: str,
    messages: Sequence[dict[str, Any]],
    tools: Sequence[dict[str, Any]],
    temperature: float,
    max_tokens: int,
) -> dict[str, Any]:
    """Build the `/chat/completions` payload (R05)."""
    request: dict[str, Any] = {
        "model": model,
        "messages": list(messages),
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if tools:
        request["tools"] = list(tools)
        request["tool_choice"] = "auto"
    return request


def parse_response(payload: dict[str, Any]) -> LLMResponse:
    """Turn a `/chat/completions` answer into an `LLMResponse` (R06)."""
    try:
        choice = payload["choices"][0]
    except (KeyError, IndexError) as exc:
        raise LLMError(f"Antwort ohne choices: {str(payload)[:200]}") from exc
    message = choice.get("message") or {}
    calls: list[ToolCall] = []
    for raw in message.get("tool_calls") or []:
        function = raw.get("function") or {}
        calls.append(
            ToolCall(
                id=str(raw.get("id") or ""),
                name=str(function.get("name") or ""),
                arguments=str(function.get("arguments") or ""),
            )
        )
    return LLMResponse(
        content=str(message.get("content") or ""),
        tool_calls=calls,
        finish_reason=str(choice.get("finish_reason") or "stop"),
    )


def _excerpt(text: str, limit: int = 200) -> str:
    """Shorten a body for an error message."""
    flat = " ".join(text.split())
    return flat[:limit]


class ChatClient:
    """Minimal client for any OpenAI-compatible endpoint."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        model: str,
        max_tokens: int = 4096,
        temperature: float = 0.2,
        timeout: float = 120.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        """Store the endpoint and build the HTTP client (the key stays private, N5)."""
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.timeout = timeout
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        self._client = httpx.Client(timeout=timeout, headers=headers, transport=transport)

    def __repr__(self) -> str:
        """Never print the key (N5)."""
        return f"ChatClient(base_url={self.base_url!r}, model={self.model!r})"

    def complete(
        self,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]] = (),
    ) -> LLMResponse:
        """Send one request and return the parsed answer (R08, R09)."""
        body = build_request(
            model=self.model,
            messages=messages,
            tools=tools,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )
        attempt = 0
        while True:
            attempt += 1
            response = self._client.post(f"{self.base_url}/chat/completions", json=body)
            if response.status_code == 429:
                if attempt == 1:
                    time.sleep(1.0)
                    continue
                raise LLMError(
                    f"HTTP 429 nach einem Wiederholungsversuch: {_excerpt(response.text)}"
                )
            if response.status_code >= 400:
                text = _excerpt(response.text)
                if "tools" in text.lower() or "tool_choice" in text.lower():
                    raise LLMError(
                        f"HTTP {response.status_code}: Endpunkt unterstützt keine "
                        f"Werkzeugaufrufe für das Modell {self.model!r}. Antwort: {text}"
                    )
                raise LLMError(f"HTTP {response.status_code}: {text}")
            try:
                payload = response.json()
            except ValueError as exc:
                raise LLMError(f"Antwort ist kein JSON: {_excerpt(response.text)}") from exc
            return parse_response(payload)
