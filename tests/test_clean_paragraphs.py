"""Tests de la fusion des lignes en paragraphes."""

from __future__ import annotations

from audiobook.clean.common import block_to_lines
from audiobook.clean.paragraphs import merge_paragraphs
from audiobook.models import Page
from tests.helpers import make_blocks


def _paragraphs(specs: list[tuple[str, float, float, float]], **kwargs: float) -> list[str]:
    blocks = make_blocks(specs)
    lines = block_to_lines([Page(number=1, width=595.0, height=842.0, blocks=blocks)])
    result = merge_paragraphs(lines, **kwargs)
    return [paragraph.text for paragraph in result]


def test_lines_are_merged_in_one_paragraph() -> None:
    specs = [
        ("Il était une fois dans un jardin", 100.0, 60.0, 11.0),
        ("oublié par les saisons, un petit", 116.0, 60.0, 11.0),
        ("garde ramassait les mots.", 132.0, 60.0, 11.0),
    ]
    assert _paragraphs(specs, body_size=11.0, body_left=60.0, line_gap=4.0) == [
        "Il était une fois dans un jardin oublié par les saisons, un petit garde ramassait les mots."
    ]


def test_vertical_gap_starts_a_new_paragraph() -> None:
    specs = [
        ("Première phrase.", 100.0, 60.0, 11.0),
        ("Deuxième phrase.", 140.0, 60.0, 11.0),
    ]
    assert _paragraphs(specs, body_size=11.0, body_left=60.0, line_gap=4.0) == [
        "Première phrase.",
        "Deuxième phrase.",
    ]


def test_indentation_starts_a_new_paragraph() -> None:
    specs = [
        ("Fin de paragraphe.", 100.0, 60.0, 11.0),
        ("Début indenté.", 116.0, 80.0, 11.0),
    ]
    assert _paragraphs(specs, body_size=11.0, body_left=60.0, line_gap=4.0) == [
        "Fin de paragraphe.",
        "Début indenté.",
    ]


def test_dialogue_starts_a_new_paragraph() -> None:
    specs = [
        ("Il demanda gentiment.", 100.0, 60.0, 11.0),
        ("— Tu viens ?", 116.0, 60.0, 11.0),
        ("— Bientôt.", 132.0, 60.0, 11.0),
    ]
    assert _paragraphs(specs, body_size=11.0, body_left=60.0, line_gap=4.0) == [
        "Il demanda gentiment.",
        "— Tu viens ?",
        "— Bientôt.",
    ]


def test_bigger_font_starts_a_new_paragraph() -> None:
    specs = [
        ("Un titre", 100.0, 60.0, 18.0),
        ("Le texte qui suit.", 130.0, 60.0, 11.0),
    ]
    assert _paragraphs(specs, body_size=11.0, body_left=60.0, line_gap=4.0) == [
        "Un titre",
        "Le texte qui suit.",
    ]


def test_chapter_heading_starts_a_new_paragraph() -> None:
    specs = [
        ("La fin du chapitre précédent.", 100.0, 60.0, 11.0),
        ("Chapitre II", 116.0, 60.0, 11.0),
        ("Le début du nouveau chapitre.", 132.0, 60.0, 11.0),
    ]
    assert _paragraphs(specs, body_size=11.0, body_left=60.0, line_gap=4.0) == [
        "La fin du chapitre précédent.",
        "Chapitre II",
        "Le début du nouveau chapitre.",
    ]


def test_empty_document_gives_no_paragraph() -> None:
    assert _paragraphs([], body_size=11.0, body_left=60.0, line_gap=4.0) == []
