"""Ausführung fremder Programme in einem Container (R118–R126, R139–R143).

Ein Weg: `Sandbox.run()`. Kein `eval`, keine Shell, kein Hostpfad außer einem privaten
Arbeitsordner, der nach dem Lauf wieder verschwindet.
"""

from __future__ import annotations

import hashlib
import os
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from skillagent.memory import ToolLogger
from skillagent.tools import Tool

CONTAINER_OUT = "/out"
CONTAINER_SKILL = "/skill"
MAX_DEPTH_DEFAULT = 4


class SandboxError(Exception):
    """Der Lauf wurde abgelehnt, bevor ein Programm startete."""


@dataclass(frozen=True)
class SandboxPolicy:
    """Grenzen eines Sandboxlaufs; kommt aus `[run]` (R118–R143)."""

    enabled: bool = False
    image: str = ""
    programs: tuple[str, ...] = ("python3", "node", "bash", "sh")
    timeout_s: float = 120.0
    queue_deadline_s: float = 30.0
    budget_s: float = 1800.0
    max_output_bytes: int = 65536
    max_parallel: int = 2
    out_dir: Path = Path("./out")
    out_max_bytes: int = 268435456
    out_max_files: int = 200
    out_depth: int = MAX_DEPTH_DEFAULT
    partial_ok: bool = False


@dataclass
class RunResult:
    """Ergebnis eines Laufs, wie das Modell es sieht."""

    run_id: str
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    container_id: str
    stop_reason: str = "ok"
    artifacts: list[dict[str, Any]] = field(default_factory=list)
    rejected: list[dict[str, Any]] = field(default_factory=list)
    text: str = ""


Runner = Callable[..., subprocess.CompletedProcess[str]]


def _kuerze(text: str, grenze: int) -> str:
    """Schneidet eine Ausgabe und sagt es (R121)."""
    if len(text) <= grenze:
        return text
    return text[:grenze] + f"\n… gekürzt bei {grenze} Bytes"


def build_command(
    policy: SandboxPolicy,
    skill_dir: Path,
    program: str,
    args: Sequence[str],
    *,
    tmp_path: Path,
) -> list[str]:
    """Baut die Podman-Zeile; reine Funktion, damit sie prüfbar ist (R119, R120)."""
    return [
        "podman",
        "run",
        "--rm",
        "--network",
        "none",
        "--read-only",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--userns",
        "keep-id",
        "--pids-limit",
        "128",
        "--memory",
        "512m",
        "--cpus",
        "1",
        "--tmpfs",
        "/tmp:rw,size=32m",
        "--ulimit",
        "nofile=256:256",
        "-v",
        f"{Path(skill_dir).resolve()}:{CONTAINER_SKILL}:ro",
        "-v",
        f"{Path(tmp_path).resolve()}:{CONTAINER_OUT}:rw",
        "-w",
        CONTAINER_SKILL,
        policy.image,
        program,
        *args,
    ]


def _pruefe_pfad(root: Path, relativ: str, *, depth: int) -> str | None:
    """Prüft einen Ausgabepfad; `None` heißt zulässig, sonst der Grund (R140)."""
    if not relativ or relativ.startswith("/") or "\\" in relativ:
        return "absoluter oder leerer Pfad"
    teile = [teil for teil in Path(relativ).parts if teil not in ("", ".")]
    if any(teil == ".." for teil in teile):
        return "Pfad mit '..'"
    if len(teile) > depth:
        return f"Pfad zu tief ({len(teile)} > {depth})"
    return None


class Sandbox:
    """Führt Programme in einem Container aus und übernimmt ihre Dateien (R118–R142)."""

    def __init__(
        self,
        policy: SandboxPolicy,
        *,
        runner: Runner | None = None,
        logger: ToolLogger | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Hält die Politik, den Runner und die Sperre für `run.max_parallel`."""
        self.policy = policy
        self._runner: Runner = runner or _podman
        self._logger = logger
        self._clock = clock
        self._slots = threading.BoundedSemaphore(max(1, policy.max_parallel))
        self._budget: dict[str, float] = {}
        self._guard = threading.Lock()

    # ------------------------------------------------------------------ öffentlich

    def run(
        self,
        skill_dir: Path,
        program: str,
        args: Sequence[str],
        *,
        session: str,
    ) -> RunResult:
        """Startet ein Programm; Ablehnungen werfen `SandboxError` (R118, R126)."""
        if not self.policy.enabled or not self.policy.image:
            raise SandboxError(
                "Ausführung ist nicht freigeschaltet. Setze run.enabled und run.image."
            )
        if "/" in program or "\\" in program:
            raise SandboxError(f"Programm {program!r} muss relativ und ohne Pfad angegeben werden.")
        if program not in self.policy.programs:
            raise SandboxError(
                f"Programm {program!r} ist nicht erlaubt. Erlaubt: "
                f"{', '.join(self.policy.programs)}"
            )

        for arg in args:
            if not ("/" in arg or arg.endswith((".py", ".sh", ".mjs", ".js"))):
                continue
            if arg.startswith("/"):
                raise SandboxError(f"Pfad {arg!r} muss relativ sein.")
            if ".." in Path(arg).parts:
                raise SandboxError(f"Pfad {arg!r} verlässt den Skillordner.")
            if arg in {a for a in args if a.endswith((".py", ".sh", ".mjs", ".js"))}:
                geprueft = _pruefe_pfad(Path(skill_dir), arg, depth=self.policy.out_depth + 2)
                if geprueft:
                    raise SandboxError(
                        f"Programmdatei {arg!r} liegt außerhalb des Skillordners: {geprueft}"
                    )

        run_id = f"{int(self._clock())}-{secrets.token_hex(3)}"
        if not self._budget_ok(session):
            return RunResult(
                run_id=run_id,
                exit_code=-1,
                stdout="",
                stderr="",
                duration_ms=0,
                container_id="",
                stop_reason="budget",
                text="Das Zeitbudget dieser Sitzung ist aufgebraucht; es wurde nichts gestartet.",
            )
        if not self._slots.acquire(timeout=self.policy.queue_deadline_s):
            return RunResult(
                run_id=run_id,
                exit_code=-1,
                stdout="",
                stderr="",
                duration_ms=0,
                container_id="",
                stop_reason="belegt",
                text=(
                    f"Es laufen bereits {self.policy.max_parallel} Läufe. "
                    "Warte und versuche es erneut."
                ),
            )
        try:
            return self._run_locked(skill_dir, program, args, session=session, run_id=run_id)
        finally:
            self._slots.release()

    # ------------------------------------------------------------------ innen

    def _budget_ok(self, session: str) -> bool:
        """Prüft und verbraucht das Sitzungsbudget (R121)."""
        with self._guard:
            verbraucht = self._budget.get(session, 0.0)
            return verbraucht < self.policy.budget_s

    def _verbrauche(self, session: str, sekunden: float) -> None:
        """Bucht die Laufzeit auf das Sitzungsbudget."""
        with self._guard:
            self._budget[session] = self._budget.get(session, 0.0) + sekunden

    def _run_locked(
        self,
        skill_dir: Path,
        program: str,
        args: Sequence[str],
        *,
        session: str,
        run_id: str,
    ) -> RunResult:
        """Führt den Lauf aus, ohne die Nebenläufigkeitssperre erneut zu nehmen."""
        arbeitsordner = Path(tempfile.mkdtemp(prefix="skillagent-run-"))
        befehl = build_command(self.policy, skill_dir, program, args, tmp_path=arbeitsordner)
        start = self._clock()
        try:
            fertig = self._runner(befehl, env={}, timeout=self.policy.timeout_s)
        except subprocess.TimeoutExpired:
            self._verbrauche(session, self.policy.timeout_s)
            self._protokoll(session, skill_dir, program, args, -1, self.policy.timeout_s * 1000)
            return RunResult(
                run_id=run_id,
                exit_code=-1,
                stdout="",
                stderr="",
                duration_ms=int(self.policy.timeout_s * 1000),
                container_id="",
                stop_reason="timeout",
                text=f"Der Lauf wurde nach {self.policy.timeout_s:.0f} s beendet.",
            )
        except FileNotFoundError as exc:
            self._protokoll(session, skill_dir, program, args, -1, 0)
            return RunResult(
                run_id=run_id,
                exit_code=-1,
                stdout="",
                stderr=str(exc),
                duration_ms=0,
                container_id="",
                stop_reason="fehlt",
                text=f"Podman ist nicht verfügbar: {exc}. Ohne Container wird nichts ausgeführt.",
            )
        dauer = self._clock() - start
        self._verbrauche(session, dauer)
        self._protokoll(session, skill_dir, program, args, fertig.returncode, dauer * 1000)

        artifacts, rejected = self._uebernehmen(arbeitsordner, session=session, run_id=run_id)
        self._raeume(arbeitsordner)
        stop = "ausgabe" if rejected and not self.policy.partial_ok else "ok"
        if rejected and self.policy.partial_ok and artifacts:
            stop = "ausgabe"
        ergebnis = RunResult(
            run_id=run_id,
            exit_code=fertig.returncode,
            stdout=_kuerze(fertig.stdout or "", self.policy.max_output_bytes),
            stderr=_kuerze(fertig.stderr or "", self.policy.max_output_bytes),
            duration_ms=int(dauer * 1000),
            container_id="podman",
            stop_reason=stop,
            artifacts=artifacts,
            rejected=rejected,
        )
        ergebnis.text = self._bericht(ergebnis, program)
        return ergebnis

    def _uebernehmen(
        self, arbeitsordner: Path, *, session: str, run_id: str
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Prüft und kopiert die Dateien aus `/out` (R140–R142)."""
        artifacts: list[dict[str, Any]] = []
        rejected: list[dict[str, Any]] = []
        dateien = sorted(p for p in arbeitsordner.rglob("*") if p.is_file())
        ziel = self.policy.out_dir / session / run_id
        if len(dateien) > self.policy.out_max_files:
            return artifacts, [
                {"name": str(p.relative_to(arbeitsordner)), "grund": "zu viele Dateien"}
                for p in dateien
            ]
        for pfad in dateien:
            relativ = str(pfad.relative_to(arbeitsordner)).replace(os.sep, "/")
            grund = _pruefe_pfad(arbeitsordner, relativ, depth=self.policy.out_depth)
            if grund is None and pfad.stat().st_size > self.policy.out_max_bytes:
                grund = f"zu groß ({pfad.stat().st_size} Bytes)"
            if grund is None and pfad.is_symlink():
                grund = "symbolischer Verweis"
            if grund:
                rejected.append({"name": relativ, "grund": grund})
                continue
            if self.policy.partial_ok or not rejected:
                ziel.mkdir(parents=True, exist_ok=True)
                zielpfad = ziel / relativ
                zielpfad.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(pfad, zielpfad)
                artifacts.append(
                    {
                        "name": relativ,
                        "size": pfad.stat().st_size,
                        "sha256": hashlib.sha256(pfad.read_bytes()).hexdigest(),
                        "path": str(zielpfad),
                    }
                )
        if rejected and not self.policy.partial_ok:
            # Nichts wurde übernommen; eine halbe Ablage wäre schlimmer als keine.
            for eintrag in artifacts:
                Path(eintrag["path"]).unlink(missing_ok=True)
            return [], rejected
        return artifacts, rejected

    def _raeume(self, arbeitsordner: Path) -> None:
        """Entfernt den privaten Arbeitsordner."""
        shutil.rmtree(arbeitsordner, ignore_errors=True)

    def _protokoll(
        self,
        session: str,
        skill_dir: Path,
        program: str,
        args: Sequence[str],
        exit_code: int,
        ms: float,
    ) -> None:
        """Schreibt einen Eintrag ohne Argumenttexte (R124)."""
        if self._logger is None:
            return
        self._logger.log(
            session=session,
            tool="run_skill_script",
            args={
                "skill": Path(skill_dir).name,
                "programm": program,
                "argumente": len(args),
            },
            ok=exit_code == 0,
            ms=int(ms),
        )

    def _bericht(self, ergebnis: RunResult, program: str) -> str:
        """Baut den Text, den das Modell sieht (R122, R141)."""
        zeilen = [
            f"Lauf {ergebnis.run_id} mit {program}: Exitcode {ergebnis.exit_code}, "
            f"{ergebnis.duration_ms} ms."
        ]
        if ergebnis.stdout.strip():
            zeilen.append(f"stdout:\n{ergebnis.stdout.strip()}")
        if ergebnis.stderr.strip():
            zeilen.append(f"stderr:\n{ergebnis.stderr.strip()}")
        if ergebnis.artifacts:
            zeilen.append("Übernommene Dateien:")
            for eintrag in ergebnis.artifacts:
                kurz = str(eintrag["sha256"])[:12]
                zeilen.append(f"- {eintrag['name']} ({eintrag['size']} Bytes, sha256 {kurz}…)")
        if ergebnis.rejected:
            zeilen.append("Abgelehnte Dateien:")
            for eintrag in ergebnis.rejected:
                zeilen.append(f"- {eintrag['name']}: {eintrag['grund']}")
        if ergebnis.stop_reason == "ausgabe":
            zeilen.append("Es wurde nichts oder nur ein Teil übernommen (run.partial_ok).")
        return "\n".join(zeilen)


def _podman(
    befehl: list[str], *, env: dict[str, str], timeout: float
) -> subprocess.CompletedProcess[str]:
    """Startet Podman ohne Shell und ohne durchgereichte Umgebung (R118, R120)."""
    return subprocess.run(  # noqa: S603 - Argumentliste, keine Shell
        befehl,
        capture_output=True,
        text=True,
        timeout=timeout,
        env=dict(env),
        shell=False,
        check=False,
    )


def sandbox_tools(
    sandbox: Sandbox,
    *,
    skill_order: Sequence[str],
    skill_root: Path | None = None,
    skill_dirs: dict[str, Path] | None = None,
) -> list[Tool]:
    """`run_skill_script` als einziges Werkzeug dieser Art (R118, R123)."""

    def run_skill_script(skill: str, programm: str, argumente: list[str]) -> str:
        """Run a script of a loaded skill inside a container without network.

        Pass the skill name, the interpreter and the script path relative to the skill
        folder. Results are copied into the output folder.
        """
        if skill not in skill_order:
            raise SandboxError(
                f"Unbekannter Skill {skill!r}. Geladen: {', '.join(skill_order) or 'keine'}."
            )
        if skill_root is None:
            raise SandboxError("Ohne Skillordner kann kein Programm gestartet werden.")
        # Der Ordnername ist nicht der Skillname (R112): erst die gemeldete Zuordnung,
        # dann der Ordnername, zuletzt der Name selbst.
        ordner: Path | None = None
        if skill_dirs and skill in skill_dirs:
            ordner = Path(skill_dirs[skill])
        else:
            kandidat = Path(skill_root) / skill
            if kandidat.is_dir():
                ordner = kandidat
            else:
                for eintrag in sorted(Path(skill_root).iterdir()):
                    if eintrag.is_dir() and (eintrag / "SKILL.md").exists():
                        ordner = eintrag
                        break
        if ordner is None or not ordner.is_dir():
            raise SandboxError(f"Skillordner fehlt: {Path(skill_root) / skill}")
        ergebnis = sandbox.run(ordner, programm, list(argumente), session="cli")
        return ergebnis.text

    werkzeug = Tool(
        name="run_skill_script",
        description=(
            "Runs a script of a loaded skill inside a container: no network, read-only skill "
            "folder, output files are copied to the output folder."
        ),
        parameters={
            "type": "object",
            "properties": {
                "skill": {"type": "string"},
                "programm": {"type": "string"},
                "argumente": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["skill", "programm", "argumente"],
        },
        fn=run_skill_script,
        writes=True,
    )
    return [werkzeug]
