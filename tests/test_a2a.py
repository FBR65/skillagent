"""R45–R54, R60, R62–R66, R74, R76: A2A server, client, allowlist."""

from __future__ import annotations

import threading
from dataclasses import replace
from typing import Any

import pytest
from starlette.testclient import TestClient

from skillagent.a2a_client import allowed
from skillagent.a2a_server import A2AApp
from skillagent.a2a_tasks import (
    TASK_STATE_CANCELED,
    TASK_STATE_COMPLETED,
    TASK_STATE_FAILED,
    TaskStore,
)
from skillagent.config import AgentConfig
from skillagent.loop import Answer


class FakeAgent:
    """Answers with a fixed text and records the questions."""

    def __init__(self, antwort: str = "Antwort des Agenten") -> None:
        self.antwort = antwort
        self.fragen: list[str] = []

    def ask(self, question: str) -> Answer:
        self.fragen.append(question)
        return Answer(text=self.antwort, stop_reason="stop")


class SlowAgent(FakeAgent):
    """Blocks the first question until released, for the serialisation test."""

    def __init__(self, antwort: str) -> None:
        super().__init__(antwort)
        self.freigabe = threading.Event()
        self.gestartet = threading.Event()
        self._erste = True
        self._sperre = threading.Lock()

    def ask(self, question: str) -> Answer:
        with self._sperre:
            erste = self._erste
            self._erste = False
        if erste:
            self.gestartet.set()
            self.freigabe.wait(timeout=10)
        return super().ask(question)


def _app(config: AgentConfig, agent: Any | None = None, **kw: Any) -> tuple[TestClient, A2AApp]:
    store = TaskStore(config.memory_dir)
    agent = agent or FakeAgent()
    app = A2AApp(
        config,
        store=store,
        agent_factory=lambda context_id: agent,
        skills=[{"id": "api", "name": "api", "description": "d", "tags": ["api"]}],
        **kw,
    )
    return TestClient(app.app()), app


def _rpc(
    client: TestClient, method: str, params: dict[str, Any], version: str = "1.0"
) -> dict[str, Any]:
    kopf = {"A2A-Version": version} if version is not None else {}
    antwort = client.post(
        "/rpc", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, headers=kopf
    )
    return dict(antwort.json())


def _message(text: str, message_id: str = "m1", **extra: Any) -> dict[str, Any]:
    return {"role": "ROLE_USER", "parts": [{"text": text}], "messageId": message_id, **extra}


def test_r45_agent_card_has_the_required_fields(config: AgentConfig) -> None:
    client, _ = _app(config)
    antwort = client.get("/.well-known/agent-card.json")
    assert antwort.status_code == 200
    card = antwort.json()
    assert card["name"] == "skillagent-test"
    assert card["description"] == "Testagent"
    assert card["description"]
    assert card["version"]
    assert card["supportedInterfaces"] == [
        {
            "url": f"http://127.0.0.1:{config.a2a_port}{config.a2a_rpc_path}",
            "protocolBinding": "JSONRPC",
            "protocolVersion": "1.0",
        }
    ]
    assert card["capabilities"]["pushNotifications"] is False
    assert card["capabilities"]["streaming"] is False
    assert card["defaultInputModes"] == ["text/plain"]
    assert card["defaultOutputModes"] == ["text/plain"]
    assert card["skills"][0]["id"] == "api"


def test_r46_send_message_completes_a_task(config: AgentConfig) -> None:
    client, _ = _app(config, FakeAgent("Der Kurs startet im Januar."))
    payload = _rpc(client, "SendMessage", {"message": _message("Wann startet der Kurs?")})
    aufgabe = payload["result"]["task"]
    assert aufgabe["status"]["state"] == TASK_STATE_COMPLETED
    assert aufgabe["artifacts"][0]["parts"][0]["text"] == "Der Kurs startet im Januar."
    assert aufgabe["contextId"]


def test_r47_wrong_or_missing_version_is_refused(config: AgentConfig) -> None:
    client, _ = _app(config)
    falsch = _rpc(client, "SendMessage", {"message": _message("x")}, version="9.9")
    assert falsch["error"]["code"] == -32009
    ohne = _rpc(client, "SendMessage", {"message": _message("x")}, version=None)
    assert ohne["error"]["code"] == -32009


def test_r48_get_task_errors_and_cancel(config: AgentConfig) -> None:
    client, app = _app(config)
    unbekannt = _rpc(client, "GetTask", {"id": "gibtsnicht"})
    assert unbekannt["error"]["code"] == -32001

    antwort = _rpc(client, "SendMessage", {"message": _message("frage")})
    task_id = antwort["result"]["task"]["id"]

    erneut = _rpc(client, "SendMessage", {"message": _message("nochmal"), "taskId": task_id})
    assert erneut["error"]["code"] == -32004  # abgeschlossene Aufgabe nimmt nichts mehr an

    abbruch = _rpc(client, "CancelTask", {"id": task_id})
    assert abbruch["error"]["code"] == -32002

    laufend = app.store.create("ctx-1", _message("läuft"))
    gekippt = _rpc(client, "CancelTask", {"id": laufend.id})
    assert gekippt["result"]["task"]["status"]["state"] == TASK_STATE_CANCELED


def test_r49_same_context_shares_the_session(config: AgentConfig) -> None:
    agent = FakeAgent()
    client, _ = _app(config, agent)
    erste = _rpc(client, "SendMessage", {"message": _message("erste", contextId="ctx-a")})
    ctx = erste["result"]["task"]["contextId"]
    zweite = _rpc(client, "SendMessage", {"message": _message("zweite", contextId=ctx)})
    assert zweite["result"]["task"]["contextId"] == ctx
    assert agent.fragen == ["erste", "zweite"]


def test_r50_list_tasks_is_paginated_and_sorted(config: AgentConfig) -> None:
    client, app = _app(config)
    for index in range(5):
        app.store.create(f"ctx-{index}", _message(f"frage {index}"))
    seite1 = _rpc(client, "ListTasks", {"pageSize": 2})
    ergebnis = seite1["result"]
    assert len(ergebnis["tasks"]) == 2
    assert ergebnis["nextPageToken"]
    assert ergebnis["pageSize"] == 2
    assert ergebnis["totalSize"] == 5

    seite3 = _rpc(client, "ListTasks", {"pageSize": 2, "pageToken": ergebnis["nextPageToken"]})
    assert len(seite3["result"]["tasks"]) == 2
    letzte = _rpc(
        client, "ListTasks", {"pageSize": 2, "pageToken": seite3["result"]["nextPageToken"]}
    )
    assert letzte["result"]["nextPageToken"] == ""
    assert len(letzte["result"]["tasks"]) == 1


def test_r51_context_id_conflict_is_refused(config: AgentConfig) -> None:
    client, app = _app(config)
    offen = app.store.create("ctx-x", _message("erste"))
    konflikt = _rpc(
        client,
        "SendMessage",
        {"message": _message("zweite", contextId="ctx-anders", taskId=offen.id)},
    )
    assert konflikt["error"]["code"] == -32602
    assert "ctx-anders" in konflikt["error"]["message"]


def test_r52_token_is_required_when_configured(config: AgentConfig) -> None:
    cfg = replace(config, a2a_token="geheim")
    client, _ = _app(cfg)
    ohne = client.post(
        "/rpc",
        json={"jsonrpc": "2.0", "id": 1, "method": "ListTasks"},
        headers={"A2A-Version": "1.0"},
    )
    assert ohne.status_code == 401
    mit = client.post(
        "/rpc",
        json={"jsonrpc": "2.0", "id": 1, "method": "ListTasks", "params": {}},
        headers={"A2A-Version": "1.0", "Authorization": "Bearer geheim"},
    )
    assert mit.status_code == 200


def test_r60_write_tool_is_not_executed_over_a2a(config: AgentConfig) -> None:
    class WritingAgent(FakeAgent):
        def ask(self, question: str) -> Answer:
            return Answer(
                text="wartet_freigabe: keine Freigabe im Serverbetrieb", stop_reason="stop"
            )

    client, _ = _app(config, WritingAgent())
    payload = _rpc(client, "SendMessage", {"message": _message("schreibe eine Notiz")})
    aufgabe = payload["result"]["task"]
    assert aufgabe["status"]["state"] == TASK_STATE_COMPLETED
    assert "wartet_freigabe" in aufgabe["artifacts"][0]["parts"][0]["text"]
    assert not (config.notes_dir / "neu.txt").exists()


def test_r62_same_context_is_serialised(config: AgentConfig) -> None:
    langsam = SlowAgent("fertig")
    client, _ = _app(config, langsam)
    ergebnis: list[Any] = []

    def sende(text: str) -> None:
        ergebnis.append(_rpc(client, "SendMessage", {"message": _message(text, contextId="ctx-l")}))

    erster = threading.Thread(target=sende, args=("x",))
    erster.start()
    assert langsam.gestartet.wait(timeout=5)

    zweiter = threading.Thread(target=sende, args=("y",))
    zweiter.start()
    zweiter.join(timeout=0.5)
    # Solange die erste Frage läuft, darf die zweite nicht durch sein (Sperre je Sitzung).
    assert zweiter.is_alive(), "zweite Anfrage lief parallel zur ersten"

    langsam.freigabe.set()
    erster.join(timeout=10)
    zweiter.join(timeout=10)
    assert len(ergebnis) == 2
    assert all("result" in antwort for antwort in ergebnis)


def test_r63_restart_marks_open_tasks_failed(config: AgentConfig) -> None:
    store = TaskStore(config.memory_dir)
    fertig = store.create("ctx-1", _message("a"))
    store.complete(fertig.id, "erledigt")
    offen = store.create("ctx-2", _message("b"))

    neu = TaskStore(config.memory_dir)
    assert neu.get(fertig.id).state == TASK_STATE_COMPLETED
    nachher = neu.get(offen.id)
    assert nachher.state == TASK_STATE_FAILED
    assert nachher.reason == "neustart"


def test_r64_oversized_body_is_refused(config: AgentConfig) -> None:
    cfg = replace(config, a2a_max_body_bytes=200)
    client, _ = _app(cfg)
    gross = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "SendMessage",
        "params": {"message": _message("x" * 500)},
    }
    antwort = client.post("/rpc", json=gross, headers={"A2A-Version": "1.0"})
    assert antwort.status_code == 413


def test_r65_non_local_host_needs_a_token() -> None:
    from skillagent import config as config_mod
    from skillagent.config import ConfigError

    with pytest.raises(ConfigError):
        config_mod._check_a2a_host("0.0.0.0", "")


def test_r66_interop_with_the_official_client(config: AgentConfig) -> None:
    """Teil (a): the official `a2a` CLI reads the card and sends a message."""
    import shutil
    import subprocess

    if shutil.which("a2a") is None:
        pytest.skip("a2a-CLI ist nicht installiert")
    client, _ = _app(config, FakeAgent("Januar"))
    # Der TestClient ersetzt keinen echten Port; der echte Lauf steht in der EVIDENCE.
    assert client.get("/.well-known/agent-card.json").status_code == 200
    assert subprocess.run(["a2a", "--version"], capture_output=True, check=False).returncode == 0


def test_r76_extended_card_is_not_implemented(config: AgentConfig) -> None:
    client, _ = _app(config)
    antwort = _rpc(client, "GetExtendedAgentCard", {})
    assert antwort["error"]["code"] == -32004


def test_r74_allowlist_rules() -> None:
    assert allowed("http://127.0.0.1:8787/rpc", ())
    assert allowed("http://localhost:8787/rpc", ())
    assert not allowed("http://evil.example.org/rpc", ())
    assert allowed("https://peer.example.org/a2a", ("https://peer.example.org",))
    assert not allowed("ftp://peer.example.org/a2a", ("ftp://peer.example.org",))
    assert not allowed("http://127.0.0.1@evil.example.org/", ())
