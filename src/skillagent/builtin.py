"""Built-in tools: notes and wiki memory.

The docstrings of the inner functions are the descriptions the model sees, so they are
written for the model and not in imperative mood (SPEC R10). `D401` is therefore
ignored for this file in pyproject.toml.
"""

from __future__ import annotations

from pathlib import Path

from skillagent.tools import Tool, tool
from skillagent.wiki import Wiki, WikiError


def _note_path(notes_dir: Path, name: str) -> Path:
    """Resolve a note name inside `notes_dir`, ignoring any path part (R15).

    `list_notes` und `search_notes` arbeiten auf `*.txt` (R16, R17). Damit eine geschriebene
    Notiz wieder gefunden wird, bekommt sie dieselbe Endung.
    """
    sicher = Path(name).name
    if not sicher.endswith(".txt"):
        sicher = f"{sicher}.txt"
    return notes_dir / sicher


def notes_tools(notes_dir: Path) -> list[Tool]:
    """`list_notes`, `read_note`, `search_notes`, `write_note` (R15, R16, R17)."""
    wurzel = Path(notes_dir)

    def list_notes() -> str:
        """Lists the file names of every .txt note.

        Call this first when you need to know which notes exist.
        """
        namen = sorted(p.name for p in wurzel.glob("*.txt")) if wurzel.exists() else []
        if not namen:
            return f"Das Notizverzeichnis {wurzel} enthält keine .txt-Datei."
        return "\n".join(namen)

    def read_note(name: str) -> str:
        """Returns the full text of one note.

        Pass a file name exactly as list_notes returned it.
        """
        path = _note_path(wurzel, name)
        if not path.exists():
            vorhanden = ", ".join(sorted(p.name for p in wurzel.glob("*.txt"))) or "keine"
            raise FileNotFoundError(
                f"Keine Notiz namens {path.name}. Vorhanden: {vorhanden}. "
                f"Rufe list_notes für gültige Namen auf."
            )
        return path.read_text(encoding="utf-8")

    def search_notes(wort: str) -> str:
        """Finds notes that contain a word.

        Returns file name and line number for each hit.
        """
        treffer: list[str] = []
        for path in sorted(wurzel.glob("*.txt")) if wurzel.exists() else []:
            inhalt = path.read_text(encoding="utf-8")
            for nummer, line in enumerate(inhalt.splitlines(), start=1):
                if wort.casefold() in line.casefold():
                    treffer.append(f"{path.name}:{nummer}: {line.strip()}")
        if not treffer:
            return f"Kein Treffer für {wort!r}."
        return "\n".join(treffer)

    def write_note(name: str, text: str) -> str:
        """Writes text into a note inside the notes folder. Needs human approval."""
        path = _note_path(wurzel, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return f"{path.name} geschrieben ({len(text)} Zeichen)."

    return [
        tool()(list_notes),
        tool()(read_note),
        tool()(search_notes),
        tool(writes=True)(write_note),
    ]


def memory_tools(wiki: Wiki) -> list[Tool]:
    """`memory_search`, `memory_read`, `memory_lint`, `memory_write` (R23, R24, R67, R68)."""
    speicher = wiki

    def memory_search(query: str, limit: int = 5) -> str:
        """Searches the wiki for a word.

        Returns page, line number and the matching line for every hit.
        """
        treffer = speicher.search(query, limit=limit)
        if not treffer:
            bekannt = ", ".join(speicher.pages()) or "keine"
            return f"Kein Treffer für {query!r}. Vorhandene Seiten: {bekannt}"
        return "\n".join(f"{t.page}:{t.line}: {t.text}" for t in treffer)

    def memory_read(page: str) -> str:
        """Returns the full text of one wiki page.

        The frontmatter and the links of the page are included.
        """
        return speicher.read(page)

    def memory_lint() -> str:
        """Checks the wiki for pages without inbound links, broken links and missing frontmatter."""
        bericht = speicher.lint()
        zeilen = [
            f"{schluessel}: {', '.join(werte) if werte else 'keine'}"
            for schluessel, werte in bericht.items()
        ]
        return "\n".join(zeilen)

    def memory_write(page: str, text: str, links: list[str] | None = None) -> str:
        """Creates or updates a wiki page. Needs human approval.

        A new page needs at least one link to an existing page.
        """
        try:
            name = speicher.write(page, text, links=list(links or []))
        except WikiError as exc:
            raise ValueError(str(exc)) from exc
        return f"Seite {name} geschrieben."

    return [
        tool()(memory_search),
        tool()(memory_read),
        tool()(memory_lint),
        tool(writes=True)(memory_write),
    ]
