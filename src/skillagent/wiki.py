"""Long-term memory as an interlinked markdown wiki."""

from __future__ import annotations

import datetime as dt
import functools
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

LINK = re.compile(r"\[\[([^\]|]+)(?:\|[^\]]*)?\]\]")
REQUIRED_FRONTMATTER = ("title", "created", "updated")


INDEX_GEKUERZT = (
    "… Index gekürzt (run.wiki_index_budget); weitere Seiten über memory_search.\n"
)
"""Zeile, die im Prompt steht, wenn der Index nicht vollständig passt (R25)."""

SCHREIBSPERRE = threading.Lock()
"""Das Wiki ist eine Ablage für alle Sitzungen; Schreibvorgänge laufen nacheinander (R109)."""


def _mit_sperre(fn: Any) -> Any:
    """Serialisiert einen Schreibvorgang prozessweit (R109)."""

    @functools.wraps(fn)
    def huelle(self: Any, *args: Any, **kwargs: Any) -> Any:
        with SCHREIBSPERRE:
            return fn(self, *args, **kwargs)

    return huelle


class WikiError(Exception):
    """The wiki refused an operation."""


@dataclass
class SearchHit:
    """One search hit."""

    page: str
    line: int
    text: str


def _slug(text: str) -> str:
    """Normalise a page name."""
    sauber = re.sub(r"[^a-z0-9._-]+", "-", text.strip().lower()).strip("-")
    if not sauber or not any(zeichen.isalnum() for zeichen in sauber):
        raise WikiError(f"Ungültiger Seitenname: {text!r}")
    return sauber


def _split_frontmatter(text: str) -> tuple[dict[str, object] | None, str]:
    """Split YAML frontmatter from the body."""
    if not text.startswith("---\n"):
        return None, text
    ende = text.find("\n---\n", 4)
    if ende == -1:
        return None, text
    kopf = text[4:ende]
    try:
        geladen = yaml.safe_load(kopf) or {}
    except yaml.YAMLError:
        return None, text
    return (geladen if isinstance(geladen, dict) else None), text[ende + 5 :]


class Wiki:
    """`index.md`, `log.md` and `pages/<slug>.md` (R23–R27, R67, R68)."""

    def __init__(self, root: Path, index_budget: int = 6000) -> None:
        """Open (or create on first write) the wiki below `<root>`."""
        self.root = Path(root)
        self.index_budget = index_budget
        self.pages_dir = self.root / "pages"
        self.index_path = self.root / "index.md"
        self.log_path = self.root / "log.md"

    # ------------------------------------------------------------------ lesen

    def pages(self) -> list[str]:
        """Existing page slugs, sorted."""
        if not self.pages_dir.exists():
            return []
        return sorted(path.stem for path in self.pages_dir.glob("*.md"))

    def index_text(self) -> str:
        """`index.md`, cut at the last complete line above the budget (R25)."""
        if not self.index_path.exists():
            return ""
        text = self.index_path.read_text(encoding="utf-8")
        if len(text) <= self.index_budget:
            return text
        gekuerzt: list[str] = []
        laenge = 0
        for line in text.splitlines(keepends=True):
            if laenge + len(line) > self.index_budget:
                break
            gekuerzt.append(line)
            laenge += len(line)
        # Der Rest verschwindet aus dem Prompt; ohne diesen Satz bliebe es unbemerkt (R25).
        gekuerzt.append(INDEX_GEKUERZT.format(anzahl=len(text.splitlines()) - len(gekuerzt)))
        return "".join(gekuerzt)

    def read(self, slug: str) -> str:
        """Full page text including frontmatter (R67)."""
        name = _slug(slug)
        path = self.pages_dir / f"{name}.md"
        if not path.exists():
            vorhanden = ", ".join(self.pages()) or "keine"
            raise WikiError(f"Keine Seite namens {name}. Vorhanden: {vorhanden}")
        return path.read_text(encoding="utf-8")

    def search(self, query: str, limit: int = 5) -> list[SearchHit]:
        """Case-insensitive search, one hit per page (first matching body line) (R26)."""
        needle = query.casefold()
        treffer: list[SearchHit] = []
        for slug in self.pages():
            text = (self.pages_dir / f"{slug}.md").read_text(encoding="utf-8")
            _kopf, body = _split_frontmatter(text)
            versatz = text[: len(text) - len(body)].count("\n")
            for nummer, line in enumerate(body.splitlines(), start=versatz + 1):
                if needle in line.casefold():
                    treffer.append(SearchHit(page=slug, line=nummer, text=line.strip()))
                    break
            if len(treffer) >= limit:
                return treffer
        return treffer

    def lint(self) -> dict[str, list[str]]:
        """Orphans, broken links, pages without frontmatter (R68)."""
        seiten = self.pages()
        bekannt = set(seiten)
        eingehend: dict[str, int] = dict.fromkeys(seiten, 0)
        gebrochen: list[str] = []
        ohne_frontmatter: list[str] = []
        for slug in seiten:
            text = (self.pages_dir / f"{slug}.md").read_text(encoding="utf-8")
            kopf, body = _split_frontmatter(text)
            if kopf is None or any(feld not in kopf for feld in REQUIRED_FRONTMATTER):
                ohne_frontmatter.append(slug)
            for ziel in LINK.findall(body):
                ziel_slug = _slug(ziel)
                if ziel_slug in bekannt:
                    eingehend[ziel_slug] += 1
                elif slug not in gebrochen:
                    gebrochen.append(slug)
        waisen = [slug for slug, zahl in eingehend.items() if zahl == 0 and len(seiten) > 1]
        return {
            "ohne_eingehenden_verweis": waisen,
            "gebrochene_verweise": gebrochen,
            "ohne_frontmatter": ohne_frontmatter,
        }

    # ---------------------------------------------------------------- schreiben

    @_mit_sperre
    def write(
        self,
        slug: str,
        text: str,
        *,
        links: list[str],
        tags: list[str] | None = None,
    ) -> str:
        """Create or update a page; `links` must name existing pages (R23, R24)."""
        name = _slug(slug)
        bekannt = set(self.pages())
        neu = name not in bekannt
        if neu and bekannt and not links:
            raise WikiError(
                "Neue Seite braucht mindestens einen Verweis auf eine bestehende Seite "
                f"(links=[...]). Vorhanden: {', '.join(sorted(bekannt))}"
            )
        for ziel in links:
            ziel_slug = _slug(ziel)
            if ziel_slug not in bekannt:
                raise WikiError(
                    f"Unbekannte Seite im Verweis: {ziel_slug}. Vorhanden: "
                    f"{', '.join(sorted(bekannt)) or 'keine'}"
                )

        heute = dt.date.today().isoformat()
        seite = self.pages_dir / f"{name}.md"
        created = heute
        vorhandener_text = ""
        if seite.exists():
            alt_kopf, alt_body = _split_frontmatter(seite.read_text(encoding="utf-8"))
            if alt_kopf and alt_kopf.get("created"):
                created = str(alt_kopf["created"])
            vorhandener_text = alt_body

        verweise = list(dict.fromkeys(links))
        for ziel in verweise:
            if f"[[{ziel}]]" not in vorhandener_text:
                text = f"{text}\n\nSiehe [[{ziel}]]."

        kopf = yaml.safe_dump(
            {
                "title": name,
                "created": created,
                "updated": heute,
                "tags": tags or [],
            },
            allow_unicode=True,
            sort_keys=False,
        ).strip()
        inhalt = f"---\n{kopf}\n---\n\n{text.strip()}\n"
        self.pages_dir.mkdir(parents=True, exist_ok=True)
        seite.write_text(inhalt, encoding="utf-8")
        self._update_index(name, text)
        self._append_log("write" if neu else "update", name)
        return name

    def _update_index(self, slug: str, text: str) -> None:
        """Keep `index.md` as an alphabetical one-line catalogue (R23)."""
        zeile = f"- [[{slug}]] — {self._one_line(text)}"
        kopf = "# Wiki Index\n"
        eintraege: list[str] = []
        if self.index_path.exists():
            for vorhandene in self.index_path.read_text(encoding="utf-8").splitlines():
                if vorhandene.startswith("- [[") and f"[[{slug}]]" not in vorhandene:
                    eintraege.append(vorhandene)
        eintraege.append(zeile)
        eintraege.sort(key=lambda z: z.lower())
        self.index_path.write_text(kopf + "\n" + "\n".join(eintraege) + "\n", encoding="utf-8")

    def _append_log(self, action: str, slug: str) -> None:
        """Append one line to `log.md`."""
        stamp = dt.date.today().isoformat()
        kopf = (
            "# Wiki Log\n\n> Chronologisches Protokoll, append-only.\n"
            "> Format: `## [YYYY-MM-DD] action | subject`\n\n"
        )
        if not self.log_path.exists():
            self.log_path.write_text(kopf, encoding="utf-8")
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"## [{stamp}] {action} | {slug}\n")

    @staticmethod
    def _one_line(text: str, limit: int = 100) -> str:
        """First sentence of the page as the index summary."""
        satz = " ".join(text.strip().split())
        if len(satz) > limit:
            satz = satz[: limit - 1].rstrip() + "…"
        return satz
