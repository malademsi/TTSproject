"""Constructeurs de blocs/pages pour les tests."""

from __future__ import annotations

from audiobook.models import Block, Page

PAGE_HEIGHT = 842.0
PAGE_WIDTH = 595.0
BODY_LEFT = 60.0


def make_block(
    text: str,
    *,
    top: float = 100.0,
    height: float = 12.0,
    left: float = BODY_LEFT,
    font_size: float = 11.0,
    page_no: int = 1,
    bold: bool = False,
    superscript: bool = False,
    block_no: int = 0,
    line_no: int = 0,
) -> Block:
    """Construit un bloc."""
    return Block(
        text=text,
        bbox=(left, top, left + 400.0, top + height),
        font_size=font_size,
        bold=bold,
        superscript=superscript,
        block_no=block_no,
        line_no=line_no,
        page_no=page_no,
    )


def make_page(
    number: int,
    blocks: list[Block],
    *,
    height: float = PAGE_HEIGHT,
    width: float = PAGE_WIDTH,
) -> Page:
    """Construit une page."""
    return Page(number=number, width=width, height=height, blocks=blocks)


def make_body_page(
    number: int,
    texts: list[str],
    *,
    top: float = 100.0,
    leading: float = 16.0,
    font_size: float = 11.0,
    left: float = BODY_LEFT,
    height: float = PAGE_HEIGHT,
) -> Page:
    """Construit une page à partir d'une liste de lignes espacées régulièrement."""
    blocks = [
        make_block(
            text,
            top=top + index * leading,
            font_size=font_size,
            page_no=number,
            left=left,
            line_no=index,
        )
        for index, text in enumerate(texts)
    ]
    return make_page(number, blocks, height=height)


def make_blocks(
    specs: list[tuple[str, float, float, float]],
    *,
    page_no: int = 1,
) -> list[Block]:
    """Construit des blocs à partir de (texte, haut, gauche, taille de police)."""
    return [
        make_block(
            text,
            top=top,
            left=left,
            font_size=font_size,
            page_no=page_no,
            line_no=index,
        )
        for index, (text, top, left, font_size) in enumerate(specs)
    ]
