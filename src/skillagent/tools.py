"""Tool registry: schema from type hints, dispatch, approval gate."""

from __future__ import annotations

import inspect
import json
import typing
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

WRITE_TOOLS: frozenset[str] = frozenset({"write_note", "memory_write", "run_skill_script"})

PENDING_APPROVAL = "wartet_freigabe"

_JSON_TYPES: dict[Any, str] = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
    list: "array",
    dict: "object",
}


class ToolDefinitionError(Exception):
    """A tool cannot be registered as written."""


class ToolArgumentError(Exception):
    """The model sent arguments that are not usable."""


@dataclass
class ToolResult:
    """What the model sees as a tool answer."""

    text: str
    is_error: bool = False


@dataclass
class ToolRequest:
    """One tool call, as presented to a human for approval."""

    name: str
    args: dict[str, Any]
    wirkung: str


ApprovalFn = Callable[[ToolRequest], bool]


@dataclass
class Tool:
    """A registered tool."""

    name: str
    description: str
    parameters: dict[str, Any]
    fn: Callable[..., Any]
    writes: bool = False
    extra: dict[str, Any] = field(default_factory=dict)

    def spec(self) -> dict[str, Any]:
        """Return the `tools` entry the model sees."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


def _json_type(annotation: Any) -> str:
    """Map a Python annotation onto a JSON-Schema type."""
    if annotation in _JSON_TYPES:
        return _JSON_TYPES[annotation]
    origin = typing.get_origin(annotation)
    if origin in (list, tuple, set):
        return "array"
    if origin is dict:
        return "object"
    return "string"


def _schema(fn: Callable[..., Any]) -> dict[str, Any]:
    """Derive the JSON Schema of a tool function (R10, R11)."""
    signature = inspect.signature(fn)
    hints = typing.get_type_hints(fn)
    properties: dict[str, Any] = {}
    required: list[str] = []
    for name, parameter in signature.parameters.items():
        annotation = hints.get(name, parameter.annotation)
        if annotation is inspect.Parameter.empty:
            raise ToolDefinitionError(
                f"Parameter {name!r} von {getattr(fn, '__name__', '?')} braucht einen Typhinweis"
            )
        entry: dict[str, Any] = {"type": _json_type(annotation)}
        if parameter.default is not inspect.Parameter.empty:
            entry["default"] = parameter.default
        else:
            required.append(name)
        properties[name] = entry
    return {"type": "object", "properties": properties, "required": required}


def tool(*, writes: bool = False) -> Callable[[Callable[..., Any]], Tool]:
    """Declare a function as a tool (R10, R11, R75)."""

    def decorate(fn: Callable[..., Any]) -> Tool:
        name = getattr(fn, "__name__", "tool")
        description = (inspect.getdoc(fn) or "").split("\n\n")[0].strip()
        try:
            parameters = _schema(fn)
        except ToolDefinitionError as exc:
            raise ToolDefinitionError(f"{name}: {exc}") from exc
        return Tool(
            name=name,
            description=description,
            parameters=parameters,
            fn=fn,
            writes=writes,
        )

    return decorate


def parse_arguments(raw: str | dict[str, Any] | None) -> dict[str, Any]:
    """Parse the model's argument string (R07)."""
    if raw is None or raw == "":
        return {}
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ToolArgumentError(
            f"Argumente sind kein JSON ({exc.msg}). Schicke ein JSON-Objekt, "
            f'zum Beispiel {{"name": "plan.txt"}}.'
        ) from exc
    if not isinstance(parsed, dict):
        raise ToolArgumentError("Argumente sind kein JSON-Objekt.")
    return parsed


class Registry:
    """Holds the tools of one agent."""

    def __init__(self, approval: ApprovalFn | None = None) -> None:
        """Keep the approval callback; without it, writing tools stay pending (N4)."""
        self._tools: dict[str, Tool] = {}
        self._approval = approval

    def register(self, item: Tool | Callable[..., Any]) -> None:
        """Register a tool; a writing tool must be in `WRITE_TOOLS` (R75)."""
        registered = item if isinstance(item, Tool) else tool()(item)
        if registered.writes and registered.name not in WRITE_TOOLS:
            erlaubt = ", ".join(sorted(WRITE_TOOLS))
            raise ToolDefinitionError(
                f"Werkzeug {registered.name!r} schreibt, steht aber nicht in der "
                f"Freigabeliste. Erlaubt sind: {erlaubt}."
            )
        self._tools[registered.name] = registered

    def add_all(self, items: list[Tool] | list[Callable[..., Any]]) -> None:
        """Register several tools at once."""
        for item in items:
            self.register(item)

    def names(self) -> list[str]:
        """Return the registered names in insertion order."""
        return list(self._tools)

    def specs(self) -> list[dict[str, Any]]:
        """Return the `tools` payload for the model."""
        return [tool_item.spec() for tool_item in self._tools.values()]

    def get(self, name: str) -> Tool:
        """One tool by name."""
        return self._tools[name]

    def dispatch(self, name: str, raw_arguments: str | dict[str, Any] | None) -> ToolResult:
        """Execute one tool call (R12, R13, R14, R16)."""
        entry = self._tools.get(name)
        if entry is None:
            verfuegbar = ", ".join(self._tools) or "keine"
            return ToolResult(
                f"Unbekanntes Werkzeug: {name}. Verfügbar: {verfuegbar}. "
                f"Wähle eines dieser Werkzeuge.",
                is_error=True,
            )
        try:
            args = parse_arguments(raw_arguments)
        except ToolArgumentError as exc:
            return ToolResult(str(exc), is_error=True)

        fehlend = [p for p in entry.parameters.get("required", []) if p not in args]
        if fehlend:
            namen = ", ".join(fehlend)
            return ToolResult(
                f"Fehlende Argumente für {name}: {namen}. "
                f"Erwartet: {json.dumps(entry.parameters, ensure_ascii=False)}",
                is_error=True,
            )

        if entry.writes and not self._approved(entry, args):
            return ToolResult(
                f"{PENDING_APPROVAL}: Werkzeug {name} schreibt, aber es gab keine Freigabe. "
                f"Ohne Freigabe bleibt die Wirkung aus.",
                is_error=True,
            )

        try:
            ergebnis = entry.fn(**args)
        except Exception as exc:  # noqa: BLE001 - the model must see every failure
            return ToolResult(
                f"{type(exc).__name__}: {exc}. Prüfe die Argumente und versuche es erneut "
                f"oder nutze ein anderes Werkzeug.",
                is_error=True,
            )
        return ToolResult(str(ergebnis))

    def _approved(self, entry: Tool, args: dict[str, Any]) -> bool:
        """Ask the human via the injected callback (N4, §4.3)."""
        if self._approval is None:
            return False
        return bool(
            self._approval(ToolRequest(name=entry.name, args=args, wirkung=_wirkung(entry, args)))
        )


def _wirkung(entry: Tool, args: dict[str, Any]) -> str:
    """One German sentence that names the effect."""
    beschreibung = ", ".join(f"{k}={v!r}" for k, v in args.items()) or "ohne Argumente"
    return f"{entry.name} schreibt ({beschreibung})"
