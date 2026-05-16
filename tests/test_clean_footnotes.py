"""Tests de la détection des notes de bas de page."""

from __future__ import annotations

import pytest

from audiobook.clean.footnotes import detect_footnotes, extract_footnotes
from audiobook.models import Page
from tests.helpers import make_blocks


def _page_with_note(number: int = 1) -> Page:
    blocks = make_blocks(
        [
            ("Le corps du texte.", 100.0, 60.0, 11.0),
            ("1 Le mot dictionnare figure dans les dictionnaires.", 755.0, 60.0, 8.0),
        ],
        page_no=number,
    )
    return Page(number=number, width=595.0, height=842.0, blocks=blocks)


def test_footnote_is_detected() -> None:
    footnotes = detect_footnotes([_page_with_note()], body_size=11.0)
    assert len(footnotes) == 1
    assert footnotes[0].marker == "1"
    assert footnotes[0].text.startswith("Le mot dictionnare")


def test_body_text_is_not_a_footnote() -> None:
    blocks = make_blocks([("1 Le premier paragraphe du texte.", 300.0, 60.0, 11.0)])
    page = Page(number=1, width=595.0, height=842.0, blocks=blocks)
    assert detect_footnotes([page], body_size=11.0) == []


def test_same_size_at_bottom_is_not_a_footnote() -> None:
    blocks = make_blocks([("1 Un paragraphe du texte.", 755.0, 60.0, 11.0)])
    page = Page(number=1, width=595.0, height=842.0, blocks=blocks)
    assert detect_footnotes([page], body_size=11.0) == []


def test_ignore_mode_removes_the_note() -> None:
    pages, footnotes, _ = extract_footnotes([_page_with_note()], mode="ignore", body_size=11.0)
    assert len(footnotes) == 1
    assert "dictionnare" not in pages[0].text
    assert "Le corps du texte." in pages[0].text


def test_callout_is_removed_in_ignore_mode() -> None:
    blocks = make_blocks(
        [
            ("Le corps du texte", 100.0, 60.0, 11.0),
            ("1", 100.0, 200.0, 8.0),
            ("1 Le mot dictionnare.", 755.0, 60.0, 8.0),
        ]
    )
    blocks[1].superscript = True
    page = Page(number=1, width=595.0, height=842.0, blocks=blocks)
    pages, _footnotes, _ = extract_footnotes([page], mode="ignore", body_size=11.0)
    assert pages[0].text.strip() == "Le corps du texte"


def test_inline_mode_inserts_the_note_text() -> None:
    blocks = make_blocks(
        [
            ("Le corps du texte", 100.0, 60.0, 11.0),
            ("1", 100.0, 200.0, 8.0),
            ("1 Le mot dictionnare.", 755.0, 60.0, 8.0),
        ]
    )
    page = Page(number=1, width=595.0, height=842.0, blocks=blocks)
    blocks[1].superscript = True
    pages, _footnotes, inline = extract_footnotes([page], mode="inline", body_size=11.0)
    assert "Le mot dictionnare." in pages[0].text
    assert inline[1] == "Le mot dictionnare."


def test_unknown_mode_raises() -> None:
    with pytest.raises(ValueError):
        extract_footnotes([_page_with_note()], mode="unknown", body_size=11.0)
