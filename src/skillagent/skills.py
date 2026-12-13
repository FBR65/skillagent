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

from skillagent.format_check import namen_aus_format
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


KURZFORM_MAX = 800
"""Obergrenze der Kurzfassung aus `skill_load` in Zeichen (R149)."""

KURZFORM_SCHLUSS = "Nicht zitieren."
"""Letzte Zeile der Kurzfassung (R149)."""


def _kurzform_text(
    kopf: list[str],
    abschnitte: list[tuple[str, str]],
    schwanz: list[str],
    grenze: int,
) -> str:
    """Setze Kopf, Abschnitte und Schlusszeilen zusammen; `grenze` kürzt die Abschnitte (R149)."""
    bloecke = list(kopf)
    for titel, inhalt in abschnitte:
        if len(inhalt) > grenze:
            inhalt = inhalt[:grenze].rstrip() + "…"
        bloecke.append(f"## {titel}\n{inhalt}")
    bloecke.extend(schwanz)
    return "\n\n".join(bloecke)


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
    format: str = "skiLL.Md"
    words: list[str] = field(default_factory=list)
    has_scripts: bool = False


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


SCRIPTS_HINWEIS = (
    "Dieser Skill enthält Programme unter scripts/. Starten nur über run_skill_script, und nur "
    "wenn die Sandbox freigeschaltet ist (run.enabled); dann im Container ohne Netz (R115, R118)."
)
"""Hinweis in `skill_load`, wenn ein Skill ausführbare Dateien mitbringt (R115, R117).

Frühere Fassung behauptete, der Agent starte keine Programme. Seit ST9 ist das falsch, sobald
`run.enabled` gilt — der Hinweis darf dem Werkzeug nicht widersprechen (N6).
"""

NAME_RULES = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
"""Agent Skills: nur `a-z0-9-`, kein `-` am Rand, kein `--` (R113)."""

FUELLWOERTER = frozenset(
    {
        "aber",
        "alle",
        "auch",
        "auf",
        "aus",
        "bei",
        "das",
        "dem",
        "den",
        "der",
        "des",
        "die",
        "ein",
        "eine",
        "einer",
        "für",
        "ist",
        "mit",
        "nach",
        "nicht",
        "nur",
        "oder",
        "sind",
        "über",
        "und",
        "von",
        "werden",
        "wird",
        "zu",
        "a",
        "an",
        "and",
        "any",
        "are",
        "for",
        "from",
        "in",
        "into",
        "is",
        "it",
        "of",
        "on",
        "or",
        "skill",
        "skills",
        "that",
        "the",
        "their",
        "this",
        "to",
        "use",
        "used",
        "uses",
        "when",
        "whenever",
        "with",
        "work",
        "working",
        "works",
    }
)
"""Häufige Füllwörter der `description`; sie dürfen keinen Hinweis auslösen (R114)."""


def _woerter(text: str) -> list[str]:
    """Trefferwörter aus Name und Beschreibung, ohne Füllwörter (R114)."""
    roh = re.split(r"[^a-z0-9äöüß]+", text.casefold())
    woerter = [w for w in roh if len(w) >= 3 and w not in FUELLWOERTER and not w.isdigit()]
    gesehen: list[str] = []
    for wort in woerter:
        if wort not in gesehen:
            gesehen.append(wort)
    return gesehen


def _passt(wort: str, suche: str) -> bool:
    """Trifft `wort` den Text? Ein abschließendes `s` wird zusätzlich ohne `s` geprüft (R114)."""
    if not wort:
        return False
    if wort in suche:
        return True
    return wort.endswith("s") and len(wort) > 3 and wort[:-1] in suche


def _parse_tolerant(pfad: Path, kopf: dict[str, Any], body: str) -> Skill:
    """Liest ein SKILL.md nach der Agent-Skills-Spezifikation (R113)."""
    name = str(kopf.get("name") or "").strip()
    if len(name) > 64:
        raise SkillFormatError(f"{pfad}: 'name' ist länger als 64 Zeichen")
    if not NAME_RULES.match(name):
        raise SkillFormatError(
            f"{pfad}: 'name' darf nur a-z0-9 enthalten, ohne Bindestrich am Rand "
            f"und ohne doppelten Bindestrich: {name!r}"
        )
    beschreibung = str(kopf.get("description") or "").strip()
    if len(beschreibung) > 1024:
        raise SkillFormatError(f"{pfad}: 'description' ist länger als 1024 Zeichen")
    ordner = pfad.parent
    return Skill(
        name=name,
        description=beschreibung,
        version=str((kopf.get("metadata") or {}).get("version") or ""),
        path=pfad,
        tags=_string_list(kopf.get("tags")),
        triggers=_string_list(kopf.get("triggers")),
        dangerous=bool(kopf.get("dangerous", False)),
        requires_review=bool(kopf.get("requires_review", False)),
        permissions=kopf.get("permissions") or {},
        sections=_sections(body),
        body=body,
        frontmatter=kopf,
        format="agent-skills",
        words=_woerter(f"{name} {beschreibung}"),
        has_scripts=(ordner / "scripts").is_dir(),
    )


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
        # Kein strenger Rumpf: der tolerante Leser übernimmt, wenn name und description
        # vollständig sind (R112, R113). Fehlt auch das, gilt der strenge Fehler.
        if str(kopf.get("description") or "").strip():
            return _parse_tolerant(pfad, kopf, body)
        raise SkillFormatError(
            f"{pfad}: Pflichtabschnitte fehlen: {', '.join(fehlend)}; "
            f"auch 'description' fehlt, damit der tolerante Leser greifen könnte"
        )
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
        format="skiLL.Md",
        words=_woerter(
            " ".join(
                [name, str(kopf.get("description") or "")] + _string_list(kopf.get("triggers"))
            )
        ),
        has_scripts=(pfad.parent / "scripts").is_dir(),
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
            woerter = [w.casefold() for w in skill.triggers + skill.tags + skill.words]
            if any(_passt(wort, suche) for wort in woerter):
                treffer.append(name)
            if len(treffer) >= limit:
                break
        return treffer

    def catalogue(self) -> str:
        """`Name — Beschreibung — Trigger` for every skill (R31)."""
        zeilen = []
        for name in self.names():
            skill = self._skills[name]
            programme = "ja" if skill.has_scripts else "nein"
            zeilen.append(f"{name} — {skill.format} — scripts: {programme} — {skill.description}")
        return "\n".join(zeilen)

    def load_text(self, name: str) -> str:
        """Full SKILL.md text, prefixed with a warning line when needed (R34, R115)."""
        skill = self._skills[name]
        text = skill.path.read_text(encoding="utf-8")
        if skill.has_scripts:
            text = f"{text.rstrip()}\n\n{SCRIPTS_HINWEIS}\n"
        if skill.dangerous or skill.requires_review:
            return f"{WARNING_PREFIX}\n\n{text}"
        return text

    def required_sections(self, name: str) -> list[str]:
        """Namen aus `Output format`, die die Antwort als Überschrift tragen muss (R153)."""
        skill = self._skills[name]
        return namen_aus_format(skill.sections.get("Output format", ""))

    def short_text(self, name: str) -> str:
        """Kurzfassung für `skill_load`: Kopf, Ausgabeabschnitte, Hinweis, Schluss (R149–R151)."""
        skill = self._skills[name]
        kopf = [
            f"{skill.name} — {skill.description}",
            f"Version: {skill.version or '—'} | Format: {skill.format}",
        ]
        abschnitte: list[tuple[str, str]] = []
        for titel in ("When to use", "Output format"):
            inhalt = skill.sections.get(titel, "").strip()
            if inhalt:
                abschnitte.append((titel, inhalt))
        if not skill.sections.get("Output format", "").strip():
            abschnitte.append(("Output format", "kein Output format angegeben."))
        schwanz = [KURZFORM_SCHLUSS]
        if skill.has_scripts:
            schwanz.insert(0, SCRIPTS_HINWEIS)
        else:
            schwanz.insert(
                0, "Dieser Skill bringt keine Programme mit: nichts über run_skill_script starten."
            )
        if skill.dangerous or skill.requires_review:
            schwanz.insert(0, WARNING_PREFIX)
        return _kurzform_text(kopf, abschnitte, schwanz, KURZFORM_MAX)


def skills_tools(library: SkillLibrary) -> list[Tool]:
    """`skill_list` and `skill_load`; `skill_load` answers once per registry (R33)."""
    bereits_geladen: set[tuple[str, bool]] = set()
    katalog = library

    def skill_list() -> str:
        """Lists every available skill with a one-line description and its triggers."""
        text = katalog.catalogue()
        if not text:
            return "Keine Skills im Korpus."
        return text

    def skill_load(name: str, full: bool = False) -> str:
        """Short form of a skill: when to use, output format. Full text if a rule is missing."""
        schluessel = (name, full)
        if schluessel in bereits_geladen:
            return f"bereits geladen: {name}. Der Text steht schon im Gespräch."
        try:
            text = katalog.load_text(name) if full else katalog.short_text(name)
        except KeyError:
            vorhanden = ", ".join(katalog.names()) or "keine"
            raise ValueError(
                f"Unbekannter Skill: {name}. Vorhanden: {vorhanden}. "
                f"Rufe skill_list für gültige Namen auf."
            ) from None
        bereits_geladen.add(schluessel)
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
