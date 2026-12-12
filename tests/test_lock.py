"""R146: eine Ablage, ein Prozess."""

from __future__ import annotations

from pathlib import Path

import pytest

from skillagent.lock import LockError, MemoryLock


def test_r146_second_process_is_refused(tmp_path: Path) -> None:
    """Zwei Sperren auf derselben Ablage: die zweite scheitert mit deutschem Text."""
    erste = MemoryLock(tmp_path / "mem")
    erste.acquire()
    try:
        zweite = MemoryLock(tmp_path / "mem")
        with pytest.raises(LockError, match="bereits von einem anderen Prozess"):
            zweite.acquire()
    finally:
        erste.release()


def test_r146_lock_is_released(tmp_path: Path) -> None:
    """Nach `release` darf der nächste Prozess sperren."""
    with MemoryLock(tmp_path / "mem") as erste:
        assert erste.path.exists()
    with MemoryLock(tmp_path / "mem") as zweite:
        assert zweite.path.exists()


def test_r146_serve_and_chat_refuse_a_second_instance(
    tmp_path: Path, capsys: object, monkeypatch: object
) -> None:
    """`serve` endet mit 1, wenn die Ablage belegt ist (R146)."""
    from skillagent import cli

    ablage = tmp_path / "mem"
    datei = tmp_path / "agent.toml"
    datei.write_text(f'memory_dir = "{ablage}"\nskills_dir = "./skills"\n', encoding="utf-8")

    def kein_server(*args: object, **kwargs: object) -> None:
        raise AssertionError("ohne Sperre wurde ein Server gestartet")

    monkeypatch.setattr("uvicorn.run", kein_server)
    sperre = MemoryLock(ablage)
    sperre.acquire()
    try:
        code = cli.main(["serve", "--config", str(datei)])
    finally:
        sperre.release()
    assert code == 1
    assert "bereits von einem anderen Prozess" in capsys.readouterr().err


def test_r146_release_is_idempotent(tmp_path: Path) -> None:
    """Zweimal `release` ist kein Fehler (R146)."""
    sperre = MemoryLock(tmp_path / "mem")
    sperre.release()
    sperre.acquire()
    sperre.release()
    sperre.release()


def test_r146_chat_refuses_a_second_instance(tmp_path: Path, capsys: object) -> None:
    """Auch der Chat-Weg endet mit 1, wenn die Ablage belegt ist (R146)."""
    from skillagent import cli
    from skillagent.config import load_config

    ablage = tmp_path / "mem"
    datei = tmp_path / "agent.toml"
    datei.write_text(f'memory_dir = "{ablage}"\nskills_dir = "./skills"\n', encoding="utf-8")
    sperre = MemoryLock(ablage)
    sperre.acquire()
    try:
        code = cli.main(["--config", str(datei), "--once", "hallo"])
    finally:
        sperre.release()
    assert code == 1
    assert "bereits" in capsys.readouterr().err
    assert load_config(toml_path=datei, env={"SKILLAGENT_PROFILE": "local"}).memory_dir == ablage
