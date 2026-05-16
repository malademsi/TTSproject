"""Tests de la détection des en-têtes, pieds de page et numéros de page."""

from __future__ import annotations

from pathlib import Path

from audiobook.clean.headers import (
    find_page_number_blocks,
    find_running_blocks,
    normalize_for_matching,
    remove_headers_and_footers,
)
from audiobook.extract.pdf_text import extract_pages
from tests.helpers import make_block, make_page


def test_normalize_for_matching() -> None:
    assert normalize_for_matching("Page 12") == "page"
    assert normalize_for_matching("Le Jardin des Mots") == "le jardin des mots"
    assert normalize_for_matching("  Tome   II  ") == "tome ii"
    assert normalize_for_matching("") == ""


def test_repeated_header_is_detected() -> None:
    pages = [
        make_page(
            page_no,
            [
                make_block("Le Jardin des Mots", top=40, page_no=page_no),
                make_block("Texte de la page", top=100, page_no=page_no),
                make_block(str(page_no), top=790, page_no=page_no),
            ],
        )
        for page_no in range(1, 6)
    ]
    running = find_running_blocks(pages)
    assert (1, 0) in running
    assert (5, 0) in running
    assert (3, 1) not in running


def test_lone_title_is_not_a_running_header() -> None:
    pages = [
        make_page(1, [make_block("Le Jardin des Mots", top=40), make_block("Texte", top=100)]),
        make_page(2, [make_block("Texte", top=100)]),
        make_page(3, [make_block("Texte", top=100)]),
    ]
    running = find_running_blocks(pages)
    assert (1, 0) not in running


def test_page_numbers_are_detected() -> None:
    pages = [
        make_page(
            page_no,
            [
                make_block("Texte", top=100, page_no=page_no),
                make_block(str(page_no), top=790, font_size=9, page_no=page_no),
            ],
        )
        for page_no in range(1, 4)
    ]
    numbers = find_page_number_blocks(pages, body_size=11.0)
    assert numbers == {(1, 1), (2, 1), (3, 1)}


def test_roman_page_number_is_detected() -> None:
    pages = [
        make_page(1, [make_block("Texte", top=100), make_block("xii", top=790, font_size=9)]),
    ]
    assert find_page_number_blocks(pages, body_size=11.0) == {(1, 1)}


def test_body_number_is_not_removed() -> None:
    pages = [make_page(1, [make_block("12", top=300, font_size=11)])]
    assert find_page_number_blocks(pages, body_size=11.0) == set()


def test_remove_headers_and_footers(headers_pdf: Path) -> None:
    pages = extract_pages(headers_pdf)
    cleaned, stats = remove_headers_and_footers(pages)
    assert stats.running_titles > 0
    assert stats.page_numbers > 0
    text = "\n".join(page.text for page in cleaned)
    assert text.count("Recueil de poèmes et de prose") == 1  # seul le sous-titre de couverture reste
    assert "Chapitre I" in text
    # le titre de couverture reste (il n'est pas répété), mais plus l'en-tête
    assert text.count("Le Jardin des Mots") == 1


def test_remove_keeps_body_text() -> None:
    pages = [make_page(1, [make_block("Le corps du texte", top=100)])]
    cleaned, stats = remove_headers_and_footers(pages)
    assert stats.running_titles == 0
    assert cleaned[0].text == "Le corps du texte"
