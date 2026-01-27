"""Tests de l'extraction du texte (PyMuPDF)."""

from __future__ import annotations

from pathlib import Path

import pytest

from audiobook.extract.pdf_text import document_metadata, extract_pages
from audiobook.models import Block, Book, Chapter, Page


def test_pages_are_extracted(simple_pdf: Path) -> None:
    pages = extract_pages(simple_pdf)
    assert len(pages) == 6
    assert [page.number for page in pages] == [1, 2, 3, 4, 5, 6]
    assert pages[0].width > 0 and pages[0].height > 0


def test_text_order_is_preserved(simple_pdf: Path) -> None:
    pages = extract_pages(simple_pdf)
    full_text = "\n".join(page.text for page in pages)
    positions = [
        full_text.index("Chapitre I"),
        full_text.index("Chapitre II"),
        full_text.index("Chapitre III"),
    ]
    assert positions == sorted(positions)
    assert "Le Jardin des Mots" in pages[0].text


def test_blocks_carry_layout_metadata(simple_pdf: Path) -> None:
    pages = extract_pages(simple_pdf)
    blocks = [block for page in pages for block in page.blocks]
    assert blocks
    assert all(block.page_no >= 1 for block in blocks)
    assert all(block.bbox[2] >= block.bbox[0] for block in blocks)
    assert any(block.font_size > 20 for block in blocks)  # titre de couverture
    assert all(block.font_size > 0 for block in blocks)


def test_headers_pdf_contains_repeated_elements(headers_pdf: Path) -> None:
    pages = extract_pages(headers_pdf)
    texts = [page.text for page in pages]
    assert sum("Le Jardin des Mots" in text for text in texts) >= 4
    assert any("dictionnare" in text for text in texts)  # note de bas de page


def test_document_metadata_is_readable(simple_pdf: Path) -> None:
    metadata = document_metadata(simple_pdf)
    assert isinstance(metadata, dict)


def test_missing_pdf_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        extract_pages(tmp_path / "absent.pdf")


def test_models_round_trip() -> None:
    block = Block(
        text="Bonjour",
        bbox=(1.0, 2.0, 3.0, 4.0),
        font_size=11.0,
        bold=True,
        page_no=2,
    )
    page = Page(number=2, width=595.0, height=842.0, blocks=[block])
    restored_page = Page.from_dict(page.to_dict())
    assert restored_page.blocks[0].text == "Bonjour"
    assert restored_page.blocks[0].bold is True
    assert restored_page.blocks[0].bbox == (1.0, 2.0, 3.0, 4.0)

    chapter = Chapter(number=1, title="Chapitre I", start_page=1, end_page=2, paragraphs=["a", "b"])
    assert Chapter.from_dict(chapter.to_dict()).paragraphs == ["a", "b"]

    book = Book(id="livre-1", title="Titre", author="Auteur", pages=[page], chapters=[chapter])
    restored = Book.from_dict(book.to_dict(include_pages=True))
    assert restored.id == "livre-1"
    assert restored.pages[0].number == 2
    assert restored.chapters[0].title == "Chapitre I"
