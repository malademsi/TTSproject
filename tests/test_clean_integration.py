"""Tests d'intégration du nettoyage sur les PDF de test."""

from __future__ import annotations

from pathlib import Path

from audiobook.clean import clean_document
from audiobook.clean.cleaner import CleanResult
from audiobook.extract.pdf_text import document_toc, extract_pages


def _clean(pdf: Path) -> CleanResult:
    return clean_document(extract_pages(pdf), toc=document_toc(pdf))


def test_headers_and_page_numbers_are_removed(headers_pdf: Path) -> None:
    result = _clean(headers_pdf)
    full_text = "\n".join(
        paragraph for chapter in result.chapters for paragraph in chapter.paragraphs
    )
    assert "Recueil de poèmes et de prose" not in full_text
    assert "Le Jardin des Mots" not in full_text  # en-tête répété
    assert "dictionnare" not in full_text  # note de bas de page
    assert "Chapitre I" in full_text


def test_hyphenation_is_repaired(headers_pdf: Path) -> None:
    result = _clean(headers_pdf)
    full_text = "\n".join(
        paragraph for chapter in result.chapters for paragraph in chapter.paragraphs
    )
    assert "considération" in full_text
    assert "consi-\ndération" not in full_text
    assert "consi- " not in full_text


def test_real_hyphens_are_kept(headers_pdf: Path) -> None:
    result = _clean(headers_pdf)
    full_text = "\n".join(
        paragraph for chapter in result.chapters for paragraph in chapter.paragraphs
    )
    assert "Aujourd'hui" in full_text


def test_chapters_are_detected(simple_pdf: Path) -> None:
    result = _clean(simple_pdf)
    titles = [chapter.title for chapter in result.chapters]
    assert titles == ["Chapitre I", "Chapitre II", "Chapitre III"]
    assert result.report.front_matter_pages == [1]


def test_chapters_are_detected_with_bookmarks(second_layout_pdf: Path) -> None:
    result = _clean(second_layout_pdf)
    titles = [chapter.title for chapter in result.chapters]
    assert titles == ["Table des matières", "Chapitre I", "Chapitre II"]
    assert result.chapters[0].excluded is True
    assert result.chapters[1].excluded is False
    assert all(chapter.source == "signets" for chapter in result.chapters)


def test_dialogue_lines_are_separate_paragraphs(headers_pdf: Path) -> None:
    result = _clean(headers_pdf)
    paragraphs = [p for chapter in result.chapters for p in chapter.paragraphs]
    assert "— Tu les as encore ramassés ? demanda la vieille femme du pont." in paragraphs
    assert "— Ji, madame, répondit-il. Même ceux que personne ne veut." in paragraphs


def test_report_counts(headers_pdf: Path) -> None:
    result = _clean(headers_pdf)
    report = result.report
    assert report.running_titles_removed > 0
    assert report.page_numbers_removed > 0
    assert report.footnotes_removed > 0
    assert report.hyphens_joined == 1
    assert report.chapter_count == len(result.chapters)
    assert report.input_characters > 0
    assert report.output_characters > 0
    assert report.characters_removed > 0
    assert report.empty_pages == 0


def test_excluded_pages_are_honoured(headers_pdf: Path) -> None:
    pages = extract_pages(headers_pdf)
    result = clean_document(pages, toc=document_toc(headers_pdf), excluded_pages={3})
    assert all(chapter.start_page != 3 for chapter in result.chapters)
