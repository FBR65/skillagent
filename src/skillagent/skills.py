"""Skills from the skiLL.Md format (SKILL.md with YAML frontmatter)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from skillagent.tools import Tool, tool

REQUIRED_SECTIONS: tuple[str, ...] = (
    "Purpose",
    "When to use",
    "When NOT to use",
    "Inputs required",
    "Workflow",
    "Rules",
    "Anti-patterns",
    "Failure conditions",
    "Validation checklist",
    "Output format",
    "Security considerations",
    "Agent execution notes",
    "Example",
)

WARNING_PREFIX = (
    "Achtung: dieser Skill ist als gefährlich oder prüfungspflichtig markiert. "
    "Lies ihn vollständig und frage vor jeder Wirkung nach."
)


class SkillFormatError(Exception):
    """A SKILL.md does not follow the schema."""


@dataclass
class Skill:
    """One parsed SKILL.md."""

    name: str
    description: str
    version: str = ""
    path: Path = Path()
    tags: list[str] = field(default_factory=list)
    triggers: list[str] = field(default_factory=list)
    dangerous: bool = False
    requires_review: bool = False
    permissions: dict[str, Any] = field(default_factory=dict)
    sections: dict[str, str] = field(default_factory=dict)
    body: str = ""
    frontmatter: dict[str, Any] = field(default_factory=dict)


def _split(text: str, path: Path) -> tuple[dict[str, Any], str]:
    """Split frontmatter from the body (R29)."""
    if not text.startswith("---"):
        raise SkillFormatError(f"{path}: kein YAML-Frontmatter am Dateianfang")
    teile = text.split("---", 2)
    if len(teile) < 3:
        raise SkillFormatError(f"{path}: Frontmatter ist nicht geschlossen")
    try:
        kopf = yaml.safe_load(teile[1]) or {}
    except yaml.YAMLError as exc:
        raise SkillFormatError(f"{path}: Frontmatter ist kein YAML ({exc})") from exc
    if not isinstance(kopf, dict):
        raise SkillFormatError(f"{path}: Frontmatter ist keine Zuordnung")
    return kopf, teile[2]


def _sections(body: str) -> dict[str, str]:
    """Split the body at `## <title>` headings."""
    gefunden: dict[str, str] = {}
    aktuell: str | None = None
    puffer: list[str] = []
    for line in body.splitlines():
        treffer = re.match(r"^##\s+(.+?)\s*$", line)
        if treffer:
            if aktuell is not None:
                gefunden[aktuell] = "\n".join(puffer).strip()
            aktuell = treffer.group(1)
            puffer = []
        elif aktuell is not None:
            puffer.append(line)
    if aktuell is not None:
        gefunden[aktuell] = "\n".join(puffer).strip()
    return gefunden


def _string_list(value: Any) -> list[str]:
    """Normalise a frontmatter list."""
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    return [str(item) for item in value]


def parse_skill(path: Path) -> Skill:
    """Parse one SKILL.md (R28, R29)."""
    pfad = Path(path)
    text = pfad.read_text(encoding="utf-8")
    kopf, body = _split(text, pfad)
    name = str(kopf.get("name") or "").strip()
    if not name:
        raise SkillFormatError(f"{pfad}: Feld 'name' fehlt im Frontmatter")
    abschnitte = _sections(body)
    fehlend = [teil for teil in REQUIRED_SECTIONS if teil not in abschnitte]
    if fehlend:
        raise SkillFormatError(f"{pfad}: Pflichtabschnitte fehlen: {', '.join(fehlend)}")
    return Skill(
        name=name,
        description=str(kopf.get("description") or "").strip(),
        version=str(kopf.get("version") or ""),
        path=pfad,
        tags=_string_list(kopf.get("tags")),
        triggers=_string_list(kopf.get("triggers")),
        dangerous=bool(kopf.get("dangerous", False)),
        requires_review=bool(kopf.get("requires_review", False)),
        permissions=kopf.get("permissions") or {},
        sections=abschnitte,
        body=body,
        frontmatter=kopf,
    )


class SkillLibrary:
    """The skill corpus below one directory (R30–R34)."""

    def __init__(self, root: Path) -> None:
        """Remember the corpus root; nothing is read yet."""
        self.root = Path(root)
        self._skills: dict[str, Skill] = {}
        self._warnings: list[str] = []
        self._loaded = False

    def load(self) -> list[Skill]:
        """Read every SKILL.md, then the registry; skip broken files with a warning."""
        self._skills = {}
        self._warnings = []
        if not self.root.exists():
            self._warnings.append(f"Skill-Verzeichnis fehlt: {self.root}")
            self._loaded = True
            return []
        for path in sorted(self.root.rglob("SKILL.md")):
            try:
                skill = parse_skill(path)
            except SkillFormatError as exc:
                self._warnings.append(f"übersprungen: {exc}")
                continue
            self._skills[skill.name] = skill
        self._read_registry()
        self._loaded = True
        return [self._skills[name] for name in self.names()]

    def _read_registry(self) -> None:
        """Add registry entries that have no SKILL.md yet and warn about the rest (R30)."""
        registry_path = self.root / "registry.json"
        if not registry_path.exists():
            return
        try:
            daten = json.loads(registry_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            self._warnings.append(f"registry.json ist kein JSON: {exc}")
            return
        for eintrag in daten.get("skills", []):
            name = str(eintrag.get("name") or "?")
            relativ = Path(str(eintrag.get("path") or ""))
            datei = self.root / relativ / "SKILL.md"
            if name in self._skills:
                continue
            if datei.exists():
                try:
                    self._skills[name] = parse_skill(datei)
                except SkillFormatError as exc:
                    self._warnings.append(f"übersprungen: {exc}")
                continue
            self._warnings.append(
                f"registry.json nennt {name}, aber {relativ}/SKILL.md fehlt (Pfad: {datei})"
            )

    def warnings(self) -> list[str]:
        """Problems found while loading, in German."""
        return list(self._warnings)

    def names(self) -> list[str]:
        """Loaded skill names, sorted."""
        return sorted(self._skills)

    def get(self, name: str) -> Skill:
        """One skill by name; raises `KeyError` if unknown."""
        return self._skills[name]

    def hint(self, text: str, limit: int = 5) -> list[str]:
        """Names whose tags or triggers match the text (R32)."""
        suche = text.casefold()
        if not suche.strip():
            return []
        treffer: list[str] = []
        for name in self.names():
            skill = self._skills[name]
            woerter = [w.casefold() for w in skill.triggers + skill.tags]
            if any(wort and wort in suche for wort in woerter):
                treffer.append(name)
            if len(treffer) >= limit:
                break
        return treffer

    def catalogue(self) -> str:
        """`Name — Beschreibung — Trigger` for every skill (R31)."""
        zeilen = []
        for name in self.names():
            skill = self._skills[name]
            zeilen.append(f"{name} — {skill.description} — {', '.join(skill.triggers)}")
        return "\n".join(zeilen)

    def load_text(self, name: str) -> str:
        """Full SKILL.md text, prefixed with a warning line when needed (R34)."""
        skill = self._skills[name]
        text = skill.path.read_text(encoding="utf-8")
        if skill.dangerous or skill.requires_review:
            return f"{WARNING_PREFIX}\n\n{text}"
        return text


def skills_tools(library: SkillLibrary) -> list[Tool]:
    """`skill_list` and `skill_load`; `skill_load` answers once per registry (R33)."""
    bereits_geladen: set[str] = set()
    katalog = library

    def skill_list() -> str:
        """Lists every available skill with a one-line description and its triggers."""
        text = katalog.catalogue()
        if not text:
            return "Keine Skills im Korpus."
        return text

    def skill_load(name: str) -> str:
        """Returns the full text of one skill so its workflow and rules can be followed."""
        if name in bereits_geladen:
            return f"bereits geladen: {name}. Der Text steht schon im Gespräch."
        try:
            text = katalog.load_text(name)
        except KeyError:
            vorhanden = ", ".join(katalog.names()) or "keine"
            raise ValueError(
                f"Unbekannter Skill: {name}. Vorhanden: {vorhanden}. "
                f"Rufe skill_list für gültige Namen auf."
            ) from None
        bereits_geladen.add(name)
        return text

    return [tool()(skill_list), tool()(skill_load)]


def sync_corpus(url: str, skills_dir: Path) -> str:
    """Clone or update the corpus with `git` (R56)."""
    ziel = Path(skills_dir)
    if not ziel.exists():
        ziel.parent.mkdir(parents=True, exist_ok=True)
        _git(["clone", "--quiet", url, str(ziel)])
        return f"geklont nach {ziel}"
    if not (ziel / ".git").exists():
        raise RuntimeError(
            f"{ziel} ist kein Git-Verzeichnis. Lösche es oder wähle ein anderes Ziel."
        )
    status = _git(["-C", str(ziel), "status", "--porcelain"])
    if status.strip():
        raise RuntimeError(
            f"{ziel} hat lokale Änderungen. Sichere oder verwerfe sie, dann sync erneut."
        )
    _git(["-C", str(ziel), "pull", "--quiet", "--ff-only"])
    return f"aktualisiert in {ziel}"


def _git(args: list[str]) -> str:
    """Run one git command without a shell (N3)."""
    if shutil.which("git") is None:
        raise RuntimeError("git ist nicht installiert")
    ergebnis = subprocess.run(  # noqa: S603 - fixed argument list, no shell
        ["git", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if ergebnis.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} fehlgeschlagen: {ergebnis.stderr.strip()}")
    return ergebnis.stdout
