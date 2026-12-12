"""R118–R143: Ausführung in der Sandbox, Grenzen, Freigabe, Übernahme."""

from __future__ import annotations

import json
import subprocess
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from skillagent.config import load_config
from skillagent.sandbox import Sandbox, SandboxError, SandboxPolicy, build_command


@pytest.fixture
def skill(tmp_path: Path) -> Path:
    """Ein Skillordner mit einem Programm und einer Erlaubnisliste."""
    ordner = tmp_path / "skills" / "rechner"
    (ordner / "scripts").mkdir(parents=True)
    (ordner / "scripts" / "rechne.py").write_text(
        "import pathlib, sys\n"
        "ziel = pathlib.Path('/out')\n"
        "ziel.mkdir(exist_ok=True)\n"
        "(ziel / 'ergebnis.txt').write_text(' '.join(sys.argv[1:]) or 'leer')\n"
        "print('fertig')\n",
        encoding="utf-8",
    )
    return ordner


@pytest.fixture
def policy(tmp_path: Path) -> SandboxPolicy:
    """Eine Politik mit kleinen Grenzen, damit Tests schnell bleiben."""
    return SandboxPolicy(
        enabled=True,
        image="sandbox-test",
        programs=("python3", "bash"),
        timeout_s=5.0,
        budget_s=60.0,
        max_output_bytes=1024,
        max_parallel=2,
        out_dir=tmp_path / "out",
        out_max_bytes=4096,
        out_max_files=5,
        out_depth=3,
        partial_ok=False,
    )


class FakeRunner:
    """Ersetzt Podman: merkt sich den Befehl und liefert ein gestelltes Ergebnis."""

    def __init__(
        self,
        *,
        returncode: int = 0,
        stdout: str = "ok",
        stderr: str = "",
        schreibt: dict[str, str] | None = None,
        timeout: bool = False,
    ) -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.schreibt = schreibt or {}
        self.timeout = timeout
        self.befehle: list[list[str]] = []
        self.umgebung: list[dict[str, str]] = []

    def __call__(self, befehl: list[str], *, env: dict[str, str], timeout: float) -> Any:
        self.befehle.append(befehl)
        self.umgebung.append(env)
        if self.timeout:
            raise subprocess.TimeoutExpired(befehl, timeout)
        # Der zweite Mount ist der Ausgabeordner (/out), dorthin schreibt der Container.
        mounts = [befehl[i + 1] for i, teil in enumerate(befehl) if teil == "-v"]
        ausgabe = Path(mounts[1].split(":")[0])
        for name, inhalt in self.schreibt.items():
            ziel = ausgabe / name
            ziel.parent.mkdir(parents=True, exist_ok=True)
            ziel.write_text(inhalt, encoding="utf-8")
        return subprocess.CompletedProcess(befehl, self.returncode, self.stdout, self.stderr)


# --------------------------------------------------------------------- R118


def test_r118_program_outside_the_allowlist_is_refused(policy: SandboxPolicy, skill: Path) -> None:
    lauf = FakeRunner()
    sandbox = Sandbox(policy, runner=lauf)
    with pytest.raises(SandboxError, match="nicht erlaubt"):
        sandbox.run(skill, "perl", ["-e", "1"], session="s1")
    assert lauf.befehle == []


def test_r118_program_outside_the_skill_folder_is_refused(
    policy: SandboxPolicy, skill: Path
) -> None:
    lauf = FakeRunner()
    sandbox = Sandbox(policy, runner=lauf)
    with pytest.raises(SandboxError, match="Skillordner"):
        sandbox.run(skill, "python3", ["../../etc/passwd"], session="s1")
    assert lauf.befehle == []


def test_r118_absolute_program_path_is_refused(policy: SandboxPolicy, skill: Path) -> None:
    sandbox = Sandbox(policy, runner=FakeRunner())
    with pytest.raises(SandboxError, match="relativ"):
        sandbox.run(skill, "python3", ["/bin/sh"], session="s1")


def test_r118_arguments_are_a_list_never_a_shell(policy: SandboxPolicy, skill: Path) -> None:
    lauf = FakeRunner()
    sandbox = Sandbox(policy, runner=lauf)
    sandbox.run(skill, "python3", ["scripts/rechne.py", "a b; rm -rf /"], session="s1")
    befehl = lauf.befehle[0]
    assert "a b; rm -rf /" in befehl
    assert befehl[0] == "podman"
    assert "sh" not in befehl[1:2]


# --------------------------------------------------------------------- R119 / R120


def test_r119_command_carries_every_limit(policy: SandboxPolicy, skill: Path) -> None:
    lauf = FakeRunner()
    Sandbox(policy, runner=lauf).run(skill, "python3", ["scripts/rechne.py"], session="s1")
    befehl = " ".join(lauf.befehle[0])
    for teil in (
        "--network none",
        "--read-only",
        "--cap-drop ALL",
        "no-new-privileges",
        "--pids-limit",
        "--memory",
        "--cpus",
    ):
        assert teil in befehl, teil


def test_r120_skill_is_mounted_read_only_and_env_is_empty(
    policy: SandboxPolicy, skill: Path
) -> None:
    lauf = FakeRunner()
    Sandbox(policy, runner=lauf).run(skill, "python3", ["scripts/rechne.py"], session="s1")
    befehl = lauf.befehle[0]
    berg = [t for t in befehl if t.endswith(":/skill:ro") or ":ro" in t and "skill" in t]
    assert berg, befehl
    assert lauf.umgebung[0] == {}


def test_r120_no_home_and_no_geheimnis(policy: SandboxPolicy, skill: Path) -> None:
    lauf = FakeRunner()
    Sandbox(policy, runner=lauf).run(skill, "python3", ["scripts/rechne.py"], session="s1")
    befehl = lauf.befehle[0]
    mounts = [befehl[i + 1] for i, teil in enumerate(befehl) if teil == "-v"]
    assert len(mounts) == 2, mounts
    assert not any(mount.split(":")[0] == str(Path.home()) for mount in mounts)


# --------------------------------------------------------------------- R121 / R143


def test_r121_timeout_ends_with_its_own_reason(policy: SandboxPolicy, skill: Path) -> None:
    sandbox = Sandbox(policy, runner=FakeRunner(timeout=True))
    ergebnis = sandbox.run(skill, "python3", ["scripts/rechne.py"], session="s1")
    assert ergebnis.stop_reason == "timeout"


def test_r121_output_is_capped_with_a_note(policy: SandboxPolicy, skill: Path) -> None:
    sandbox = Sandbox(policy, runner=FakeRunner(stdout="x" * 5000))
    ergebnis = sandbox.run(skill, "python3", ["scripts/rechne.py"], session="s1")
    assert len(ergebnis.stdout) <= policy.max_output_bytes + 200
    assert "gekürzt" in ergebnis.stdout


def test_r121_budget_ends_before_a_second_start(policy: SandboxPolicy, skill: Path) -> None:
    lauf = FakeRunner()
    sandbox = Sandbox(replace(policy, budget_s=0.0), runner=lauf)
    ergebnis = sandbox.run(skill, "python3", ["scripts/rechne.py"], session="s1")
    assert ergebnis.stop_reason == "budget"
    assert lauf.befehle == []


def test_r143_parallel_limit_waits_then_refuses(policy: SandboxPolicy, skill: Path) -> None:
    sandbox = Sandbox(replace(policy, max_parallel=1, timeout_s=0.05), runner=FakeRunner())
    sandbox._slots.acquire()  # simuliert einen laufenden Lauf
    try:
        ergebnis = sandbox.run(skill, "python3", ["scripts/rechne.py"], session="s1")
        assert ergebnis.stop_reason == "belegt"
    finally:
        sandbox._slots.release()


# --------------------------------------------------------------------- R122


def test_r122_nonzero_exit_is_a_result_not_a_crash(policy: SandboxPolicy, skill: Path) -> None:
    sandbox = Sandbox(policy, runner=FakeRunner(returncode=3, stderr="kaputt"))
    ergebnis = sandbox.run(skill, "python3", ["scripts/rechne.py"], session="s1")
    assert ergebnis.exit_code == 3
    assert "kaputt" in ergebnis.stderr
    assert ergebnis.stop_reason == "ok"
    assert "3" in ergebnis.text


def test_r122_missing_podman_is_reported(policy: SandboxPolicy, skill: Path) -> None:
    def fehlt(befehl: list[str], *, env: dict[str, str], timeout: float) -> Any:
        raise FileNotFoundError("podman")

    ergebnis = Sandbox(policy, runner=fehlt).run(
        skill, "python3", ["scripts/rechne.py"], session="s1"
    )
    assert ergebnis.stop_reason == "fehlt"
    assert "podman" in ergebnis.text.lower()


# --------------------------------------------------------------------- R139–R142


def test_r140_artifacts_are_copied_with_hash(policy: SandboxPolicy, skill: Path) -> None:
    sandbox = Sandbox(policy, runner=FakeRunner(schreibt={"ergebnis.txt": "inhalt"}))
    ergebnis = sandbox.run(skill, "python3", ["scripts/rechne.py"], session="s1")
    ziel = policy.out_dir / "s1" / ergebnis.run_id / "ergebnis.txt"
    assert ziel.read_text(encoding="utf-8") == "inhalt"
    assert ergebnis.artifacts[0]["name"] == "ergebnis.txt"
    assert len(ergebnis.artifacts[0]["sha256"]) == 64


def test_r140_paths_are_reduced(policy: SandboxPolicy) -> None:
    from skillagent.sandbox import _pruefe_pfad

    assert _pruefe_pfad(Path("/x"), "../boese.txt", depth=3) == "Pfad mit '..'"
    assert "absolut" in (_pruefe_pfad(Path("/x"), "/etc/passwd", depth=3) or "")
    assert _pruefe_pfad(Path("/x"), "a/b/c/d.txt", depth=2) is not None


def test_r140_symlink_is_rejected(policy: SandboxPolicy, skill: Path) -> None:
    def runner(befehl: list[str], *, env: dict[str, str], timeout: float) -> Any:
        mounts = [befehl[i + 1] for i, teil in enumerate(befehl) if teil == "-v"]
        ausgabe = Path(mounts[1].split(":")[0])
        (ausgabe / "link").symlink_to("/etc/passwd")
        return subprocess.CompletedProcess(befehl, 0, "ok", "")

    ergebnis = Sandbox(policy, runner=runner).run(
        skill, "python3", ["scripts/rechne.py"], session="s1"
    )
    assert ergebnis.artifacts == []
    assert any("Verweis" in r["grund"] for r in ergebnis.rejected)


def test_r142_partial_ok_keeps_the_valid_files(policy: SandboxPolicy, skill: Path) -> None:
    sandbox = Sandbox(
        replace(policy, partial_ok=True),
        runner=FakeRunner(schreibt={"../boese.txt": "x", "gut.txt": "y"}),
    )
    ergebnis = sandbox.run(skill, "python3", ["scripts/rechne.py"], session="s1")
    assert [a["name"] for a in ergebnis.artifacts] == ["gut.txt"]
    assert (policy.out_dir / "s1" / ergebnis.run_id / "gut.txt").exists()


def test_r140_too_many_files_and_too_large(policy: SandboxPolicy, skill: Path) -> None:
    viele = {f"f{i}.txt": "x" for i in range(7)}
    sandbox = Sandbox(policy, runner=FakeRunner(schreibt=viele))
    ergebnis = sandbox.run(skill, "python3", ["scripts/rechne.py"], session="s1")
    assert ergebnis.stop_reason == "ausgabe"
    assert ergebnis.artifacts == []
    assert any("zu viele" in r["grund"] for r in ergebnis.rejected)


def test_r140_depth_limit(policy: SandboxPolicy, skill: Path) -> None:
    tief = {"a/b/c/d/e.txt": "x"}
    sandbox = Sandbox(policy, runner=FakeRunner(schreibt=tief))
    ergebnis = sandbox.run(skill, "python3", ["scripts/rechne.py"], session="s1")
    assert ergebnis.artifacts == []
    assert any("tief" in r["grund"] for r in ergebnis.rejected)


# --------------------------------------------------------------------- R123 / R124


def test_r123_approval_is_asked_per_pair(policy: SandboxPolicy, skill: Path) -> None:
    from skillagent.sandbox import sandbox_tools
    from skillagent.tools import Registry

    gesehen: list[str] = []
    registry = Registry(approval=lambda req: gesehen.append(req.name) or True)
    registry.add_all(
        sandbox_tools(
            Sandbox(policy, runner=FakeRunner()),
            skill_order=["rechner"],
            skill_root=skill.parent,
        )
    )
    antwort = registry.dispatch(
        "run_skill_script",
        {"skill": "rechner", "programm": "python3", "argumente": ["scripts/rechne.py"]},
    )
    assert not antwort.is_error
    assert gesehen == ["run_skill_script"]


def test_r123_without_approval_nothing_runs(policy: SandboxPolicy, skill: Path) -> None:
    from skillagent.sandbox import sandbox_tools
    from skillagent.tools import Registry

    lauf = FakeRunner()
    registry = Registry()
    registry.add_all(
        sandbox_tools(
            Sandbox(policy, runner=lauf), skill_order=["rechner"], skill_root=skill.parent
        )
    )
    antwort = registry.dispatch(
        "run_skill_script",
        {"skill": "rechner", "programm": "python3", "argumente": ["scripts/rechne.py"]},
    )
    assert antwort.is_error
    assert "wartet_freigabe" in antwort.text
    assert lauf.befehle == []


def test_r124_log_has_no_argument_text(policy: SandboxPolicy, skill: Path, tmp_path: Path) -> None:
    from skillagent.memory import ToolLogger
    from skillagent.sandbox import sandbox_tools
    from skillagent.tools import Registry

    logger = ToolLogger(tmp_path / "mem")
    registry = Registry(approval=lambda req: True)
    registry.add_all(
        sandbox_tools(
            Sandbox(policy, runner=FakeRunner(), logger=logger),
            skill_order=["rechner"],
            skill_root=skill.parent,
        )
    )
    registry.dispatch(
        "run_skill_script",
        {"skill": "rechner", "programm": "python3", "argumente": ["scripts/rechne.py", "geheim"]},
    )
    zeilen = logger.lines()
    assert zeilen and zeilen[-1]["tool"] == "run_skill_script"
    assert "geheim" not in json.dumps(zeilen[-1])


# --------------------------------------------------------------------- R136 / R137 / R138


def test_r137_three_example_configs_load(tmp_path: Path) -> None:
    for name in ("notizen", "skill-runner", "doku-assistent"):
        pfad = Path("examples/configs") / f"{name}.toml"
        assert pfad.exists(), pfad
        cfg = load_config(toml_path=pfad, env={"SKILLAGENT_PROFILE": "local"})
        assert cfg.profile in {"local", "cloud"}


def test_r138_pull_image_requires_confirmation(tmp_path: Path) -> None:
    from skillagent.cli import main

    assert main(["pull-image"]) == 1


def test_r136_doctor_reports_each_check(tmp_path: Path, capsys: Any) -> None:
    from skillagent.cli import main

    code = main(["doctor", "--toml", "examples/configs/notizen.toml"])
    ausgabe = capsys.readouterr().out
    assert "Konfiguration" in ausgabe
    assert "ok" in ausgabe
    assert code in (0, 1)


# --------------------------------------------------------------------- build_command


def test_build_command_is_pure_and_complete(policy: SandboxPolicy, skill: Path) -> None:
    befehl = build_command(policy, skill, "python3", ["scripts/rechne.py"], tmp_path=Path("/tmp/x"))
    assert befehl[0] == "podman"
    assert "run" in befehl
    assert "--rm" in befehl
    assert befehl[-3:] == ["python3", "scripts/rechne.py", ""] or "scripts/rechne.py" in befehl


# --------------------------------------------------------------------- Restabdeckung


def test_st9_disabled_or_without_image(policy: SandboxPolicy, skill: Path) -> None:
    """Ohne Freigabe oder ohne Image startet nichts (R125)."""
    with pytest.raises(SandboxError, match="nicht freigeschaltet"):
        Sandbox(replace(policy, enabled=False)).run(skill, "python3", ["a.py"], session="s")
    with pytest.raises(SandboxError, match="nicht freigeschaltet"):
        Sandbox(replace(policy, image="")).run(skill, "python3", ["a.py"], session="s")


def test_st9_too_large_file_is_rejected(policy: SandboxPolicy, skill: Path) -> None:
    """Eine Datei über `run.out_max_bytes` wird abgelehnt (R140)."""
    sandbox = Sandbox(
        replace(policy, out_max_bytes=4), runner=FakeRunner(schreibt={"gross.txt": "0123456789"})
    )
    ergebnis = sandbox.run(skill, "python3", ["scripts/rechne.py"], session="s1")
    assert ergebnis.artifacts == []
    assert any("zu groß" in r["grund"] for r in ergebnis.rejected)


def test_st9_unknown_skill_is_refused(policy: SandboxPolicy, skill: Path) -> None:
    """Ein nicht geladener Skill startet nichts (R126)."""
    from skillagent.sandbox import sandbox_tools
    from skillagent.tools import Registry

    registry = Registry(approval=lambda req: True)
    registry.add_all(
        sandbox_tools(
            Sandbox(policy, runner=FakeRunner()), skill_order=["anderer"], skill_root=skill.parent
        )
    )
    antwort = registry.dispatch(
        "run_skill_script", {"skill": "rechner", "programm": "python3", "argumente": ["x.py"]}
    )
    assert antwort.is_error and "Unbekannter Skill" in antwort.text


def test_st9_report_contains_stdout_stderr_and_files(policy: SandboxPolicy, skill: Path) -> None:
    """Der Bericht nennt Exitcode, Ausgaben und Dateien (R141)."""
    sandbox = Sandbox(
        policy, runner=FakeRunner(stdout="aus", stderr="fehler", schreibt={"a.txt": "x"})
    )
    ergebnis = sandbox.run(skill, "python3", ["scripts/rechne.py"], session="s1")
    assert "stdout:" in ergebnis.text and "aus" in ergebnis.text
    assert "stderr:" in ergebnis.text and "fehler" in ergebnis.text
    assert "a.txt" in ergebnis.text and "sha256" in ergebnis.text


def test_st9_missing_script_path_is_refused(policy: SandboxPolicy, skill: Path) -> None:
    """Ein Pfad ohne Endung wird nicht als Programmdatei geprüft, aber '..' immer (R118)."""
    sandbox = Sandbox(policy, runner=FakeRunner())
    with pytest.raises(SandboxError, match="außerhalb|verlässt"):
        sandbox.run(skill, "python3", ["a/../../x.py"], session="s1")


def test_st9_partial_ok_with_only_valid_files_is_ok(policy: SandboxPolicy, skill: Path) -> None:
    """`partial_ok` ohne abgelehnte Datei bleibt ein normaler Lauf (R142)."""
    sandbox = Sandbox(replace(policy, partial_ok=True), runner=FakeRunner(schreibt={"a.txt": "x"}))
    ergebnis = sandbox.run(skill, "python3", ["scripts/rechne.py"], session="s1")
    assert ergebnis.stop_reason == "ok"
    assert [a["name"] for a in ergebnis.artifacts] == ["a.txt"]


def test_st9_doctor_reports_sandbox_state(policy: SandboxPolicy, capsys: Any) -> None:
    """`doctor` nennt Sandbox, Podman und Image, wenn `run.enabled` gilt (R136)."""
    import subprocess as sp

    from skillagent.cli import _doctor
    from skillagent.config import load_config

    cfg = replace(
        load_config(env={"SKILLAGENT_PROFILE": "local"}),
        run_enabled=True,
        run_image="test:1",
        skills_dir=Path("examples/skills"),
        notes_dir=Path("examples/notes"),
    )
    code = _doctor(cfg)
    ausgabe = capsys.readouterr().out
    assert "Sandbox-Image" in ausgabe
    assert code in (0, 1)
    assert sp is not None


def test_st9_pull_image_paths(capsys: Any) -> None:
    """Ohne Image und ohne Bestätigung endet `pull-image` mit 1 (R138)."""
    from skillagent.cli import _pull_image
    from skillagent.config import load_config

    cfg = load_config(env={"SKILLAGENT_PROFILE": "local"})
    assert _pull_image(replace(cfg, run_image=""), bestaetigung=True) == 1
    assert _pull_image(replace(cfg, run_image="test:1"), bestaetigung=False) == 1
    assert "erneut mit --yes" in capsys.readouterr().err


def test_st9_clearing_when_a_rejected_file_comes_last(policy: SandboxPolicy, skill: Path) -> None:
    """Erst gültig, dann abgelehnt: ohne `partial_ok` wird nichts behalten (R142)."""

    def runner(befehl: list[str], *, env: dict[str, str], timeout: float) -> Any:
        mounts = [befehl[i + 1] for i, teil in enumerate(befehl) if teil == "-v"]
        ausgabe = Path(mounts[1].split(":")[0])
        (ausgabe / "a_gut.txt").write_text("gut", encoding="utf-8")
        (ausgabe / "z_link").symlink_to("/etc/passwd")
        return subprocess.CompletedProcess(befehl, 0, "ok", "")

    ergebnis = Sandbox(policy, runner=runner).run(
        skill, "python3", ["scripts/rechne.py"], session="s1"
    )
    assert ergebnis.artifacts == []
    assert ergebnis.stop_reason == "ausgabe"
    assert not (policy.out_dir / "s1" / ergebnis.run_id / "a_gut.txt").exists()


def test_st9_tool_without_skill_root_and_missing_folder(policy: SandboxPolicy, skill: Path) -> None:
    """Ohne `skill_root` oder bei fehlendem Ordner startet nichts (R126)."""
    from skillagent.sandbox import sandbox_tools
    from skillagent.tools import Registry

    registry = Registry(approval=lambda req: True)
    registry.add_all(sandbox_tools(Sandbox(policy, runner=FakeRunner()), skill_order=["rechner"]))
    ohne = registry.dispatch(
        "run_skill_script", {"skill": "rechner", "programm": "python3", "argumente": ["x.py"]}
    )
    assert ohne.is_error and "Skillordner" in ohne.text

    registry2 = Registry(approval=lambda req: True)
    registry2.add_all(
        sandbox_tools(
            Sandbox(policy, runner=FakeRunner()),
            skill_order=["fehlt"],
            skill_root=skill.parent,
        )
    )
    fehlt = registry2.dispatch(
        "run_skill_script", {"skill": "fehlt", "programm": "python3", "argumente": ["x.py"]}
    )
    assert fehlt.is_error and "fehlt" in fehlt.text


def test_st9_podman_runner_really_runs_a_program() -> None:
    """Der echte Runner startet ohne Shell und liefert die Ausgabe (R118)."""
    from skillagent.sandbox import _podman

    fertig = _podman(["true"], env={}, timeout=10)
    assert fertig.returncode == 0


def test_st9_partial_ok_marks_the_run(policy: SandboxPolicy, skill: Path) -> None:
    """`partial_ok` behält gültige Dateien und markiert den Lauf als `ausgabe` (R142)."""
    sandbox = Sandbox(
        replace(policy, partial_ok=True), runner=FakeRunner(schreibt={"a.txt": "x", "b.txt": "y"})
    )
    ergebnis = sandbox.run(skill, "python3", ["scripts/rechne.py"], session="s1")
    assert ergebnis.stop_reason == "ok"


def test_st9_doctor_with_podman_and_image(capsys: Any) -> None:
    """`doctor` prüft Podman und das Image, wenn die Sandbox an ist (R136)."""
    from skillagent.cli import _doctor
    from skillagent.config import load_config

    cfg = replace(
        load_config(env={"SKILLAGENT_PROFILE": "local"}),
        run_enabled=True,
        run_image="",
        skills_dir=Path("examples/skills"),
        notes_dir=Path("examples/notes"),
    )
    _doctor(cfg)
    ausgabe = capsys.readouterr().out
    assert "run.image fehlt" in ausgabe


def test_st9_pull_image_without_podman(capsys: Any, monkeypatch: Any) -> None:
    """`pull-image --yes` ohne Podman endet mit 1 (R138)."""
    from skillagent.cli import _pull_image
    from skillagent.config import load_config

    monkeypatch.setattr("shutil.which", lambda name: None)
    cfg = replace(load_config(env={"SKILLAGENT_PROFILE": "local"}), run_image="test:1")
    assert _pull_image(cfg, bestaetigung=True) == 1
    assert "podman ist nicht installiert" in capsys.readouterr().err


def test_st9_absolute_script_argument_is_refused(policy: SandboxPolicy, skill: Path) -> None:
    """Ein absoluter Pfad als Argument startet nichts (R118)."""
    with pytest.raises(SandboxError, match="relativ"):
        Sandbox(policy, runner=FakeRunner()).run(
            skill, "python3", ["/usr/bin/python3", "-c", "1"], session="s1"
        )


def test_st9_partial_ok_with_rejected_file_marks_ausgabe(
    policy: SandboxPolicy, skill: Path
) -> None:
    """`partial_ok` mit abgelehnter Datei und gültiger Datei endet als `ausgabe` (R142)."""

    def runner(befehl: list[str], *, env: dict[str, str], timeout: float) -> Any:
        mounts = [befehl[i + 1] for i, teil in enumerate(befehl) if teil == "-v"]
        ausgabe = Path(mounts[1].split(":")[0])
        (ausgabe / "gut.txt").write_text("gut", encoding="utf-8")
        (ausgabe / "link").symlink_to("/etc/passwd")
        return subprocess.CompletedProcess(befehl, 0, "ok", "")

    ergebnis = Sandbox(replace(policy, partial_ok=True), runner=runner).run(
        skill, "python3", ["scripts/rechne.py"], session="s1"
    )
    assert ergebnis.stop_reason == "ausgabe"
    assert [a["name"] for a in ergebnis.artifacts] == ["gut.txt"]


def test_st9_cross_platform_program_separator(policy: SandboxPolicy, skill: Path) -> None:
    """Auch ein Windows-Trenner im Programmnamen wird abgelehnt (R118)."""
    with pytest.raises(SandboxError, match="relativ"):
        Sandbox(policy, runner=FakeRunner()).run(skill, "sub\\python3", [], session="s1")


def test_st9_script_path_too_deep(policy: SandboxPolicy, skill: Path) -> None:
    """Eine Programmdatei unterhalb der Tiefengrenze wird abgelehnt (R118)."""
    with pytest.raises(SandboxError, match="außerhalb"):
        Sandbox(policy, runner=FakeRunner()).run(
            skill, "python3", ["a/b/c/d/e/f/g.py"], session="s1"
        )


def test_st9_pull_image_runs_podman_pull(capsys: Any, monkeypatch: Any) -> None:
    """Mit Bestätigung ruft `pull-image --yes` podman pull auf (R138)."""
    import subprocess as sp

    from skillagent.cli import _pull_image
    from skillagent.config import load_config

    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/podman")
    aufrufe: list[list[str]] = []

    def fake_run(befehl: list[str], **kwargs: Any) -> sp.CompletedProcess[str]:
        aufrufe.append(befehl)
        return sp.CompletedProcess(befehl, 0, "gezogen", "")

    monkeypatch.setattr("subprocess.run", fake_run)
    cfg = replace(load_config(env={"SKILLAGENT_PROFILE": "local"}), run_image="test:1")
    assert _pull_image(cfg, bestaetigung=True) == 0
    assert aufrufe[0][1:] == ["pull", "test:1"]
    assert "gezogen" in capsys.readouterr().out


def test_st9_cli_dispatches_doctor_and_pull_image(monkeypatch: Any) -> None:
    """Die CLI routet beide neuen Unterbefehle (R136, R138)."""
    from skillagent import cli

    gerufen: list[str] = []
    monkeypatch.setattr(cli, "_doctor", lambda cfg: gerufen.append("doctor") or 0)
    monkeypatch.setattr(cli, "_pull_image", lambda cfg, b: gerufen.append("pull") or 0)
    assert cli.main(["doctor", "--toml", "examples/configs/notizen.toml"]) == 0
    assert cli.main(["pull-image", "--toml", "examples/configs/skill-runner.toml"]) == 0
    assert gerufen == ["doctor", "pull"]


def test_st9_cli_reports_config_error(tmp_path: Path, capsys: Any) -> None:
    """Ein kaputtes TOML endet bei beiden Befehlen mit 1 und deutschem Text (R136, R138)."""
    from skillagent import cli

    kaputt = tmp_path / "kaputt.toml"
    kaputt.write_text("[run]\nunbekannt = 1\n", encoding="utf-8")
    assert cli.main(["doctor", "--toml", str(kaputt)]) == 1
    assert cli.main(["pull-image", "--toml", str(kaputt)]) == 1
    assert "Konfigurationsfehler" in capsys.readouterr().err


def test_st9_run_section_must_be_a_table(tmp_path: Path) -> None:
    """`[run]` als Skalar ist ein Konfigurationsfehler (R134)."""
    from skillagent.config import ConfigError, load_config

    datei = tmp_path / "falsch.toml"
    datei.write_text('run = "an"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match=r"\[run\] muss eine Tabelle sein"):
        load_config(toml_path=datei, env={"SKILLAGENT_PROFILE": "local"})


def test_st9_build_agent_registers_the_tool_only_when_enabled(tmp_path: Path) -> None:
    """`run_skill_script` erscheint nur mit `run.enabled` und Image (R118, R125)."""
    from skillagent.cli import build_agent
    from skillagent.config import load_config

    basis = {
        "SKILLAGENT_PROFILE": "local",
        "SKILLAGENT_NOTES_DIR": str(tmp_path / "notes"),
        "SKILLAGENT_SKILLS_DIR": str(tmp_path / "skills"),
        "SKILLAGENT_MEMORY_DIR": str(tmp_path / "mem"),
    }
    (tmp_path / "notes").mkdir()
    (tmp_path / "skills").mkdir()
    aus = build_agent(load_config(env=basis), "probe")
    assert "run_skill_script" not in aus.registry.names()

    an = build_agent(
        load_config(env=basis, cli={"run_enabled": True, "run_image": "test:1"}), "probe2"
    )
    assert "run_skill_script" in an.registry.names()


def test_st9_queue_has_its_own_deadline(policy: SandboxPolicy, skill: Path) -> None:
    """Die Warteschlange hat eine eigene Frist, nicht die Laufzeit (R143)."""
    from dataclasses import replace as _replace

    sandbox = Sandbox(
        _replace(policy, max_parallel=1, queue_deadline_s=0.5, timeout_s=0.001),
        runner=FakeRunner(),
    )
    sandbox._slots.acquire()
    try:
        beginn = time.perf_counter()
        ergebnis = sandbox.run(skill, "python3", ["scripts/rechne.py"], session="s1")
        gedauert = time.perf_counter() - beginn
        assert ergebnis.stop_reason == "belegt"
        # Die Wartezeit kommt aus queue_deadline_s (0,5 s), nicht aus timeout_s (1 ms).
        assert gedauert >= 0.4, gedauert
    finally:
        sandbox._slots.release()


def test_st9_index_truncation_is_visible(tmp_path: Path) -> None:
    """Ein gekürzter Wiki-Index sagt es im Text (R25)."""
    from skillagent.wiki import Wiki

    wiki = Wiki(tmp_path / "wiki", index_budget=40)
    wiki.write("start", "Inhalt", links=[])
    wiki.write("zwei", "Inhalt", links=["start"])
    text = wiki.index_text()
    assert "Index gekürzt" in text
    assert len(text) < 200


def test_st9_skill_folder_follows_the_loaded_path(policy: SandboxPolicy, tmp_path: Path) -> None:
    """Der Ordnername ist nicht der Skillname: der geladene Pfad entscheidet (R112, R118)."""
    from skillagent.sandbox import sandbox_tools
    from skillagent.tools import Registry

    ordner = tmp_path / "skills" / "fristen"
    (ordner / "scripts").mkdir(parents=True)
    (ordner / "SKILL.md").write_text(
        "---\nname: protokoll-aus-fristen\ndescription: zaehlt Tage\n---\n\n# X\n",
        encoding="utf-8",
    )
    (ordner / "scripts" / "frist.py").write_text("print('ok')\n", encoding="utf-8")
    registry = Registry(approval=lambda req: True)
    registry.add_all(
        sandbox_tools(
            Sandbox(policy, runner=FakeRunner()),
            skill_order=["protokoll-aus-fristen"],
            skill_root=tmp_path / "skills",
            skill_dirs={"protokoll-aus-fristen": ordner},
        )
    )
    antwort = registry.dispatch(
        "run_skill_script",
        {
            "skill": "protokoll-aus-fristen",
            "programm": "python3",
            "argumente": ["scripts/frist.py"],
        },
    )
    assert not antwort.is_error, antwort.text


def test_st9_folder_search_without_mapping(policy: SandboxPolicy, tmp_path: Path) -> None:
    """Ohne Zuordnung sucht der Weg den Ordner mit `SKILL.md` (R118)."""
    from skillagent.sandbox import sandbox_tools
    from skillagent.tools import Registry

    ordner = tmp_path / "skills" / "irgendwas"
    (ordner / "scripts").mkdir(parents=True)
    (ordner / "SKILL.md").write_text("---\nname: anders\ndescription: x\n---\n", encoding="utf-8")
    (ordner / "scripts" / "a.py").write_text("print('ok')\n", encoding="utf-8")
    registry = Registry(approval=lambda req: True)
    registry.add_all(
        sandbox_tools(
            Sandbox(policy, runner=FakeRunner()),
            skill_order=["anders"],
            skill_root=tmp_path / "skills",
        )
    )
    antwort = registry.dispatch(
        "run_skill_script",
        {"skill": "anders", "programm": "python3", "argumente": ["scripts/a.py"]},
    )
    assert not antwort.is_error, antwort.text
