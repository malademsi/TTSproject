"""Tests de la détection des chapitres et des sections à exclure."""

from __future__ import annotations

from audiobook.clean.chapters import (
    build_chapters,
    detect_headings,
    is_excluded_section,
    matches_title_pattern,
    normalize_title,
)
from audiobook.clean.paragraphs import Paragraph
from audiobook.models import TocEntry


def _paragraphs() -> list[Paragraph]:
    return [
        Paragraph(text="Le Jardin des Mots", page_no=1, font_size=28.0),
        Paragraph(text="Chapitre I", page_no=2, font_size=11.0),
        Paragraph(text="Il était une fois.", page_no=2, font_size=11.0),
        Paragraph(text="Chapitre II", page_no=3, font_size=11.0),
        Paragraph(text="Le jardin changea.", page_no=3, font_size=11.0),
    ]


def test_normalize_title() -> None:
    assert normalize_title("  Chapitre I. ") == "chapitre i"
    assert normalize_title("« Prologue »") == "prologue"


def test_matches_title_pattern() -> None:
    assert matches_title_pattern("Chapitre 3")
    assert matches_title_pattern("Chapitre XII")
    assert matches_title_pattern("PARTIE II")
    assert matches_title_pattern("Prologue")
    assert matches_title_pattern("Épilogue")
    assert matches_title_pattern("IV")
    assert not matches_title_pattern("Il était une fois dans un jardin")
    assert not matches_title_pattern("")


def test_is_excluded_section() -> None:
    assert is_excluded_section("Table des matières")
    assert is_excluded_section("Sommaire")
    assert is_excluded_section("Index")
    assert is_excluded_section("Mentions légales")
    assert is_excluded_section("Bibliographie")
    assert not is_excluded_section("Chapitre I")


def test_patterns_detect_chapters() -> None:
    headings = detect_headings(_paragraphs(), toc=None, body_size=11.0)
    titles = [heading.title for heading in headings]
    assert "Chapitre I" in titles
    assert "Chapitre II" in titles


def test_toc_has_priority() -> None:
    toc = [
        TocEntry(level=1, title="Premier chapitre", page=2),
        TocEntry(level=1, title="Second chapitre", page=3),
    ]
    headings = detect_headings(_paragraphs(), toc=toc, body_size=11.0)
    assert headings[0].source == "signets"
    assert headings[0].title == "Premier chapitre"


def test_big_font_is_used_without_pattern() -> None:
    paragraphs = [
        Paragraph(text="Une très grande police", page_no=1, font_size=20.0),
        Paragraph(text="Du texte ordinaire.", page_no=1, font_size=11.0),
        Paragraph(text="Encore un titre.", page_no=2, font_size=20.0),
        Paragraph(text="Du texte ordinaire.", page_no=2, font_size=11.0),
    ]
    headings = detect_headings(paragraphs, toc=None, body_size=11.0)
    assert len(headings) == 2
    assert all(heading.source == "police" for heading in headings)


def test_build_chapters_splits_paragraphs() -> None:
    paragraphs = _paragraphs()
    headings = detect_headings(paragraphs, toc=None, body_size=11.0)
    build = build_chapters(paragraphs, headings)
    titles = [chapter.title for chapter in build.chapters]
    assert "Chapitre I" in titles
    assert "Chapitre II" in titles
    assert build.front_matter_pages == [1]
    first = next(chapter for chapter in build.chapters if chapter.title == "Chapitre I")
    assert "Il était une fois." in first.paragraphs


def test_excluded_section_is_flagged() -> None:
    paragraphs = [
        Paragraph(text="Table des matières", page_no=1, font_size=11.0),
        Paragraph(text="Chapitre I", page_no=2, font_size=11.0),
        Paragraph(text="Il était une fois.", page_no=2, font_size=11.0),
    ]
    toc = [
        TocEntry(level=1, title="Table des matières", page=1),
        TocEntry(level=1, title="Chapitre I", page=2),
    ]
    headings = detect_headings(paragraphs, toc=toc, body_size=11.0)
    build = build_chapters(paragraphs, headings)
    excluded = [chapter for chapter in build.chapters if chapter.excluded]
    assert len(excluded) == 1
    assert excluded[0].title == "Table des matières"


def test_no_heading_gives_a_single_chapter() -> None:
    paragraphs = [Paragraph(text="Un seul bloc de texte.", page_no=1, font_size=11.0)]
    build = build_chapters(paragraphs, [])
    assert len(build.chapters) == 1
    assert build.chapters[0].source == "document"
