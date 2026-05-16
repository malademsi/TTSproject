"""Détection et suppression des en-têtes, pieds de page et numéros de page.

Un en-tête est un bloc qui se répète sur beaucoup de pages, à la même
position verticale, avec un texte identique ou ne différant que par un
nombre (« Le Jardin des Mots » / « Page 12 »).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from audiobook.clean.common import HEADER_ZONE_RATIO, body_font_size
from audiobook.models import Block, Page

#: Motif d'un numéro de page isolé (chiffres, chiffres romains, « - 12 - », « page 12 »).
PAGE_NUMBER_PATTERN = re.compile(
    r"^(?:[-–—\s]*)?(?:\d{1,4}|[ivxlcdm]{1,7}|page\s+\d{1,4})(?:\s*[-–—\s]*)?$",
    re.IGNORECASE,
)

#: Un numéro de page isolé ne doit pas dépasser cette taille de police (x corps).
PAGE_NUMBER_MAX_SIZE_RATIO = 1.15


@dataclass(slots=True)
class RemovalStats:
    """Compteurs de suppression."""

    running_titles: int = 0
    page_numbers: int = 0
    characters_removed: int = 0


def normalize_for_matching(text: str) -> str:
    """Normalise un texte pour comparer des en-têtes (casse, chiffres, ponctuation)."""
    lowered = text.lower()
    without_digits = re.sub(r"\d+", " ", lowered)
    without_punctuation = re.sub(r"[^\w\s]", " ", without_digits, flags=re.UNICODE)
    return re.sub(r"\s+", " ", without_punctuation).strip()


def _zone_key(block: Block, page: Page) -> tuple[float, float]:
    """Position relative du bloc dans la page (indépendante du format)."""
    height = page.height or 1.0
    width = page.width or 1.0
    return (round(block.top / height, 2), round(block.left / width, 2))


def find_running_blocks(
    pages: list[Page],
    min_ratio: float = 0.4,
    min_occurrences: int = 3,
) -> set[tuple[int, int]]:
    """Retourne les couples (numéro de page, index de bloc) des en-têtes/pieds répétés."""
    total_pages = len(pages)
    if total_pages == 0:
        return set()

    occurrences: dict[tuple[tuple[float, float], str], set[int]] = {}
    for page in pages:
        for block in page.blocks:
            if not block.text.strip():
                continue
            if not (
                _is_top_zone(block, page)
                or _is_bottom_zone(block, page)
            ):
                continue
            key = (_zone_key(block, page), normalize_for_matching(block.text))
            if not key[1]:
                continue
            occurrences.setdefault(key, set()).add(page.number)

    threshold = max(min_occurrences, int(total_pages * min_ratio))
    repeated: set[tuple[int, int]] = set()
    for (zone, _text), page_numbers in occurrences.items():
        if len(page_numbers) < threshold:
            continue
        for page in pages:
            if page.number not in page_numbers:
                continue
            for index, block in enumerate(page.blocks):
                if not block.text.strip():
                    continue
                if (_zone_key(block, page), normalize_for_matching(block.text)) == (zone, _text):
                    repeated.add((page.number, index))
    return repeated


def _is_top_zone(block: Block, page: Page, ratio: float = HEADER_ZONE_RATIO) -> bool:
    """Le bloc est-il proche du bord supérieur ?"""
    height = page.height or 1.0
    return block.top <= height * ratio


def _is_bottom_zone(block: Block, page: Page, ratio: float = HEADER_ZONE_RATIO) -> bool:
    """Le bloc est-il proche du bord inférieur ?"""
    height = page.height or 1.0
    return block.bottom >= height * (1 - ratio)


def find_page_number_blocks(pages: list[Page], body_size: float | None = None) -> set[tuple[int, int]]:
    """Repère les numéros de page isolés (en bas de page, en petit corps)."""
    size = body_size if body_size is not None else body_font_size(pages)
    found: set[tuple[int, int]] = set()
    for page in pages:
        for index, block in enumerate(page.blocks):
            text = block.text.strip()
            if not text or not PAGE_NUMBER_PATTERN.match(text):
                continue
            if not _is_bottom_zone(block, page) and not _is_top_zone(block, page):
                continue
            if block.font_size > size * PAGE_NUMBER_MAX_SIZE_RATIO:
                continue
            found.add((page.number, index))
    return found


def remove_headers_and_footers(
    pages: list[Page],
    min_ratio: float = 0.4,
    min_occurrences: int = 3,
) -> tuple[list[Page], RemovalStats]:
    """Retourne les pages nettoyées des en-têtes, pieds de page et numéros de page."""
    size = body_font_size(pages)
    running = find_running_blocks(pages, min_ratio=min_ratio, min_occurrences=min_occurrences)
    numbers = find_page_number_blocks(pages, size)
    removed_indexes = running | numbers

    stats = RemovalStats(
        running_titles=len(running - numbers),
        page_numbers=len(numbers),
    )
    cleaned: list[Page] = []
    for page in pages:
        kept = [
            block
            for index, block in enumerate(page.blocks)
            if (page.number, index) not in removed_indexes
        ]
        stats.characters_removed += sum(
            len(block.text) for index, block in enumerate(page.blocks) if (page.number, index) in removed_indexes
        )
        cleaned.append(
            Page(
                number=page.number,
                width=page.width,
                height=page.height,
                blocks=kept,
            )
        )
    return cleaned, stats
