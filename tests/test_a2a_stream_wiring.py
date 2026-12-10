"""R72: `serve` announces streaming only after ST6 is built."""

from __future__ import annotations

from typing import Any

import pytest

from skillagent import cli
from skillagent.config import AgentConfig


def test_serve_enables_streaming_in_the_card(config: AgentConfig) -> None:
    gesehen: dict[str, Any] = {}

    def fake_run(app: Any, host: str, port: int) -> None:
        gesehen["app"] = app

    assert cli._serve(config, runner=fake_run) == 0

    from starlette.testclient import TestClient

    karte = TestClient(gesehen["app"]).get("/.well-known/agent-card.json").json()
    assert karte["capabilities"]["streaming"] is True
    assert karte["capabilities"]["pushNotifications"] is False


def test_a2a_app_without_streaming_flag_stays_false(config: AgentConfig) -> None:
    from skillagent.a2a_server import A2AApp
    from skillagent.a2a_tasks import TaskStore

    app = A2AApp(config, store=TaskStore(config.memory_dir), agent_factory=lambda ctx: None)
    assert app.card()["capabilities"]["streaming"] is False


@pytest.mark.integration
def test_streaming_reaches_a_real_answer(tmp_path: Any) -> None:
    """Der Strom endet mit einer echten Modellantwort (Profil local)."""
    import httpx

    from skillagent.a2a_server import A2AApp
    from skillagent.a2a_tasks import TaskStore
    from skillagent.config import load_config

    from .support.a2a_runner import RunningApp

    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "kurs.txt").write_text("Der Kurs startet am 12. Januar 2027.", encoding="utf-8")
    config = load_config(
        env={"SKILLAGENT_NOTES_DIR": str(notes), "SKILLAGENT_MEMORY_DIR": str(tmp_path / "mem")}
    )

    def build(port: int) -> Any:
        from dataclasses import replace

        cfg = replace(config, a2a_port=port)
        return A2AApp(
            cfg,
            store=TaskStore(cfg.memory_dir),
            agent_factory=lambda ctx: cli.build_agent(cfg, ctx),
            skills=[],
            streaming=True,
        ).app()

    with RunningApp(factory=build) as laufend:
        antwort = httpx.post(
            f"{laufend.base_url}/rpc",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "SendStreamingMessage",
                "params": {"message": {"role": "ROLE_USER",
                                       "parts": [{"text": "Wann startet der Kurs?"}]}},
            },
            headers={"A2A-Version": "1.0", "Accept": "text/event-stream"},
            timeout=180.0,
        )
    assert "text/event-stream" in antwort.headers["content-type"]
    assert "Januar" in antwort.text or "2027" in antwort.text
    assert "TASK_STATE_COMPLETED" in antwort.text
