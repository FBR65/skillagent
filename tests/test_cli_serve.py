"""CLI serve path: the uvicorn wrapper and the main dispatch."""

from __future__ import annotations

from typing import Any

import pytest

from skillagent import cli
from skillagent.config import AgentConfig


def test_uvicorn_run_delegates(monkeypatch: pytest.MonkeyPatch) -> None:
    import uvicorn

    gesehen: dict[str, Any] = {}

    def fake_run(app: Any, **kw: Any) -> None:
        gesehen["app"] = app
        gesehen.update(kw)

    monkeypatch.setattr(uvicorn, "run", fake_run)
    cli._uvicorn_run("APP", "127.0.0.1", 8787)
    assert gesehen["app"] == "APP"
    assert gesehen["host"] == "127.0.0.1"
    assert gesehen["port"] == 8787


def test_main_dispatches_serve(config: AgentConfig, monkeypatch: pytest.MonkeyPatch) -> None:
    gesehen: list[dict[str, Any]] = []

    monkeypatch.setattr(cli, "load_config", lambda **kwargs: config)
    monkeypatch.setattr(
        cli, "_serve", lambda cfg, **kwargs: gesehen.append({"cfg": cfg, **kwargs}) or 0
    )
    assert cli.main(["serve"]) == 0
    assert gesehen and gesehen[0]["cfg"] is config
    assert gesehen[0]["mcp"] is False
