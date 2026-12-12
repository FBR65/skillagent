"""R22–R27, R61, R67, R68: session transcript, wiki, tool-log rotation."""

from __future__ import annotations

from pathlib import Path

import pytest

from skillagent.memory import SessionStore, ToolLogger
from skillagent.wiki import Wiki, WikiError


def test_r22_session_is_persisted_and_replayed(tmp_path: Path) -> None:
    store = SessionStore(tmp_path)
    store.append("s1", {"role": "user", "content": "hallo"})
    store.append("s1", {"role": "assistant", "content": "antwort"})
    datei = tmp_path / "sessions" / "s1.jsonl"
    assert datei.exists()
    assert len(datei.read_text(encoding="utf-8").strip().splitlines()) == 2
    assert store.messages("s1") == [
        {"role": "user", "content": "hallo"},
        {"role": "assistant", "content": "antwort"},
    ]
    assert store.messages("unbekannt") == []


def test_r27_empty_wiki_starts_empty_and_first_write_creates_files(tmp_path: Path) -> None:
    wiki = Wiki(tmp_path / "wiki")
    assert wiki.index_text() == ""
    assert wiki.pages() == []
    # die erste Seite eines leeren Wikis darf ohne Verweis entstehen (R24, Ausnahme)
    wiki.write("erste", "Text der ersten Seite", links=[])
    assert (tmp_path / "wiki" / "index.md").exists()
    assert (tmp_path / "wiki" / "log.md").exists()

    # ab der zweiten Seite gilt die Verweisregel
    with pytest.raises(WikiError):
        wiki.write("zweit", "x", links=[])


def test_r23_write_creates_page_index_entry_and_log(tmp_path: Path) -> None:
    wiki = Wiki(tmp_path / "wiki")
    wiki.write("reisen", "Reisen allgemein", links=[])
    wiki.write("urlaub-2026", "Sommerurlaub in Italien", links=["reisen"], tags=["urlaub"])

    seite = tmp_path / "wiki" / "pages" / "urlaub-2026.md"
    text = seite.read_text(encoding="utf-8")
    assert text.startswith("---\n")
    assert "title: urlaub-2026" in text
    assert "created: " in text and "updated: " in text
    assert "[[reisen]]" in text

    index = (tmp_path / "wiki" / "index.md").read_text(encoding="utf-8")
    zeilen = [z for z in index.splitlines() if z.startswith("- [[")]
    assert len(zeilen) == 2
    assert zeilen == sorted(zeilen)  # alphabetisch
    assert "[[urlaub-2026]] — Sommerurlaub in Italien" in index

    log = (tmp_path / "wiki" / "log.md").read_text(encoding="utf-8")
    assert "write | urlaub-2026" in log

    # zweiter Schreibvorgang aktualisiert, ohne created zu verlieren
    alt = "created: "
    created_vorher = [z for z in text.splitlines() if z.startswith(alt)][0]
    wiki.write("urlaub-2026", "Neu: Juli", links=["reisen"])
    neu = seite.read_text(encoding="utf-8")
    assert created_vorher in neu
    assert "Neu: Juli" in neu
    assert "update | urlaub-2026" in (tmp_path / "wiki" / "log.md").read_text(encoding="utf-8")


def test_r24_new_page_needs_a_link_to_an_existing_page(tmp_path: Path) -> None:
    wiki = Wiki(tmp_path / "wiki")
    wiki.write("start", "erste Seite", links=[])
    with pytest.raises(WikiError) as err:
        wiki.write("ohne", "kein Verweis", links=[])
    assert "mindestens einen Verweis" in str(err.value)
    assert not (tmp_path / "wiki" / "pages" / "ohne.md").exists()

    with pytest.raises(WikiError) as err2:
        wiki.write("mit", "verweist daneben", links=["gibtsnicht"])
    assert "gibtsnicht" in str(err2.value)


def test_r25_index_is_cut_at_a_complete_line(tmp_path: Path) -> None:
    """Gekürzt wird an einer ganzen Zeile; der Rest wird mit einem Hinweis angekündigt (R25)."""
    wiki = Wiki(tmp_path / "wiki", index_budget=30)
    wiki.write("a", "erste", links=[])
    wiki.write("b", "zweite", links=["a"])
    text = wiki.index_text()
    inhalt = [z for z in text.splitlines() if not z.startswith("… Index gekürzt")]
    assert len("\n".join(inhalt)) <= 30
    assert "[[b]]" not in text
    assert "[[a]]" in text
    assert "Index gekürzt" in text


def test_r26_search_is_casefold_and_reports_line(tmp_path: Path) -> None:
    wiki = Wiki(tmp_path / "wiki")
    wiki.write("urlaub", "Urlaub planen", links=[])
    wiki.write("urlaubsreif", "wir sind urlaubsreif", links=["urlaub"])
    treffer = wiki.search("urlaub")
    assert len(treffer) == 2
    assert {t.page for t in treffer} == {"urlaub", "urlaubsreif"}
    assert all(t.line >= 1 for t in treffer)
    assert wiki.search("urlaub", limit=1) == treffer[:1]
    assert wiki.search("nichtsda") == []


def test_r67_read_returns_page_and_lists_known_pages(tmp_path: Path) -> None:
    wiki = Wiki(tmp_path / "wiki")
    wiki.write("start", "Inhalt", links=[])
    text = wiki.read("start")
    assert "title: start" in text
    assert "Inhalt" in text
    with pytest.raises(WikiError) as err:
        wiki.read("fehlt")
    assert "start" in str(err.value)


def test_r68_lint_reports_orphans_broken_links_and_frontmatter(tmp_path: Path) -> None:
    wiki = Wiki(tmp_path / "wiki")
    wiki.write("a", "A", links=[])
    wiki.write("b", "B verweist auf a", links=["a"])
    seite = tmp_path / "wiki" / "pages" / "kaputt.md"
    seite.write_text("# ohne Frontmatter\n[[fehlt]]\n", encoding="utf-8")

    bericht = wiki.lint()
    assert set(bericht) == {"ohne_eingehenden_verweis", "gebrochene_verweise", "ohne_frontmatter"}
    assert "a" not in bericht["ohne_eingehenden_verweis"]
    assert (
        bericht["gebrochene_verweise"] == ["kaputt"] or "kaputt" in bericht["gebrochene_verweise"]
    )
    assert "kaputt" in bericht["ohne_frontmatter"]


def test_r61_tool_log_rotates(tmp_path: Path) -> None:
    log = ToolLogger(tmp_path, max_bytes=200)
    for i in range(6):
        log.log(session="s", tool="list_notes", args={"i": i}, ok=True, ms=i)
    assert (tmp_path / "tools.log").exists()
    assert (tmp_path / "tools.log.1").exists()
    assert len(log.lines()) >= 1
    gedreht = (tmp_path / "tools.log.1").stat().st_size
    assert 0 < gedreht <= 200  # rotiert, bevor die Grenze überschritten wird
