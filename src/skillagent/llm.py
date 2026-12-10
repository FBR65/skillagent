"""OpenAI-compatible chat client."""

from __future__ import annotations

import json
import time
from collections.abc import Iterable, Iterator, Sequence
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
class StreamPiece:
    """Ein Stück aus dem Strom: Text jetzt, Werkzeuge am Ende (R95)."""

    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str | None = None


@dataclass
class LLMResponse:
    """One assistant turn."""

    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str = "stop"


def iter_sse(lines: Iterable[str]) -> Iterator[dict[str, Any]]:
    """Lies `data:`-Zeilen eines SSE-Stroms und liefere die JSON-Rümpfe (R95)."""
    for zeile in lines:
        if not zeile.startswith("data:"):
            continue
        roh = zeile[len("data:") :].strip()
        if not roh:
            continue
        if roh == "[DONE]":
            return
        try:
            rumpf = json.loads(roh)
        except ValueError as exc:
            raise LLMError(f"Stromzeile ist kein JSON: {_excerpt(roh)}") from exc
        if isinstance(rumpf, dict):
            yield rumpf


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

    def stream(
        self,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]] = (),
    ) -> Iterator[StreamPiece]:
        """Sendet den Auftrag mit `stream: true` und liefert Stücke (R95)."""
        body = build_request(
            model=self.model,
            messages=messages,
            tools=tools,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )
        body["stream"] = True
        puffer: dict[int, dict[str, str]] = {}
        with self._client.stream(
            "POST", f"{self.base_url}/chat/completions", json=body
        ) as response:
            if response.status_code >= 400:
                response.read()
                text = _excerpt(response.text)
                if response.status_code == 429:
                    raise LLMError(f"HTTP 429: {text}")
                if "tools" in text.lower() or "tool_choice" in text.lower():
                    raise LLMError(
                        f"HTTP {response.status_code}: Endpunkt unterstützt keine "
                        f"Werkzeugaufrufe für das Modell {self.model!r}. Antwort: {text}"
                    )
                raise LLMError(f"HTTP {response.status_code}: {text}")
            for rumpf in iter_sse(response.iter_lines()):
                try:
                    choice = rumpf["choices"][0]
                except (KeyError, IndexError):
                    continue
                delta = choice.get("delta") or {}
                for roh in delta.get("tool_calls") or []:
                    platz = puffer.setdefault(
                        int(roh.get("index") or 0), {"id": "", "name": "", "arguments": ""}
                    )
                    platz["id"] = str(roh.get("id") or platz["id"])
                    funktion = roh.get("function") or {}
                    platz["name"] = str(funktion.get("name") or platz["name"])
                    platz["arguments"] += str(funktion.get("arguments") or "")
                text = str(delta.get("content") or "")
                ende = choice.get("finish_reason")
                if text:
                    yield StreamPiece(text=text, finish_reason=ende)
                elif ende:
                    yield StreamPiece(finish_reason=ende)
        if puffer:
            yield StreamPiece(
                tool_calls=[
                    ToolCall(id=teil["id"], name=teil["name"], arguments=teil["arguments"])
                    for _, teil in sorted(puffer.items())
                ],
                finish_reason="tool_calls",
            )
