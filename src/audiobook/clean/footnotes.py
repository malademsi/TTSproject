"""Détection et traitement des notes de bas de page.

Une note est un bloc :
* situé dans le tiers bas de la page ;
* composé dans un corps plus petit que le corps de texte ;
* commençant par un appel numéroté (« 1 », « 2) », « * »).

Trois modes de traitement :
* ``ignore``       (défaut) : la note et son appel sont retirés du texte ;
* ``end_of_chapter``: la note est déplacée à la fin du chapitre ;
* ``inline``       : le texte de la note est inséré à la place de l'appel.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from audiobook.clean.common import in_footnote_zone
from audiobook.logging_utils import get_logger
from audiobook.models import Block, Page

LOGGER = get_logger(__name__)

#: Modes de traitement des notes.
FOOTNOTE_MODES: tuple[str, ...] = ("ignore", "end_of_chapter", "inline")
DEFAULT_FOOTNOTE_MODE = "ignore"

#: Appel de note en début de note.
_MARKER = re.compile(r"^\s*(\d{1,3}[.)]?|[a-z][.)]|[*†‡])\s+")

#: Corps de police maximal d'une note (multiplicateur du corps de texte).
FOOTNOTE_SIZE_RATIO = 0.95


@dataclass(slots=True)
class Footnote:
    """Une note de bas de page détectée."""

    page_no: int
    marker: str
    text: str
    order: int = 0
    position: tuple[int, int] = (0, 0)

    def render(self) -> str:
        """Texte de la note, appel compris."""
        return f"{self.marker} {self.text}".strip()


def _is_footnote_block(block: Block, page: Page, body_size: float) -> bool:
    """Le bloc ressemble-t-il à une note de bas de page ?"""
    text = block.text.strip()
    if not text or not _MARKER.match(text):
        return False
    if body_size > 0 and block.font_size > body_size * FOOTNOTE_SIZE_RATIO:
        return False
    return in_footnote_zone(block, page.height)


def detect_footnotes(pages: list[Page], body_size: float) -> list[Footnote]:
    """Détecte les notes de bas de page."""
    footnotes: list[Footnote] = []
    order = 0
    for page in pages:
        for index, block in enumerate(page.blocks):
            if not _is_footnote_block(block, page, body_size):
                continue
            match = _MARKER.match(block.text.strip())
            marker = match.group(1) if match else ""
            text = block.text.strip()[len(marker) :].strip()
            footnotes.append(
                Footnote(
                    page_no=page.number,
                    marker=marker,
                    text=text,
                    order=order,
                    position=(page.number, index),
                )
            )
            order += 1
    LOGGER.debug("%d note(s) de bas de page détectée(s)", len(footnotes))
    return footnotes


def _match_note(callout: str, candidates: list[Footnote]) -> Footnote | None:
    """Associe un appel de note à la note correspondante."""
    number = callout.strip().rstrip(".)")
    for note in candidates:
        if note.marker.rstrip(".)") == number:
            return note
    return candidates[0] if candidates else None


def extract_footnotes(
    pages: list[Page],
    mode: str = DEFAULT_FOOTNOTE_MODE,
    body_size: float = 0.0,
) -> tuple[list[Page], list[Footnote], dict[int, str]]:
    """Applique le mode de traitement choisi aux notes de bas de page.

    Retourne (pages nettoyées, notes détectées, texte de note par page).
    """
    if mode not in FOOTNOTE_MODES:
        raise ValueError(f"Mode de notes inconnu : {mode}")

    footnotes = detect_footnotes(pages, body_size)
    footnote_positions = {note.position for note in footnotes}
    notes_by_page: dict[int, list[Footnote]] = {}
    for note in footnotes:
        notes_by_page.setdefault(note.page_no, []).append(note)

    inline_text: dict[int, str] = {}
    cleaned: list[Page] = []

    for page in pages:
        kept: list[Block] = []
        for index, block in enumerate(page.blocks):
            position = (page.number, index)
            if position in footnote_positions:
                continue
            if block.superscript and block.text.strip():
                # appel de note : on le retire du texte
                if mode == "inline":
                    matched = _match_note(block.text, notes_by_page.get(page.number, []))
                    if matched is not None:
                        kept.append(
                            Block(
                                text=f" ({matched.text})",
                                bbox=block.bbox,
                                font_size=block.font_size,
                                bold=block.bold,
                                italic=block.italic,
                                block_no=block.block_no,
                                line_no=block.line_no,
                                page_no=block.page_no,
                                font_name=block.font_name,
                            )
                        )
                        inline_text[page.number] = matched.text
                continue
            kept.append(block)
        cleaned.append(
            Page(number=page.number, width=page.width, height=page.height, blocks=kept)
        )

    if mode == "end_of_chapter":
        for note in footnotes:
            inline_text.setdefault(note.page_no, "")
    return cleaned, footnotes, inline_text
