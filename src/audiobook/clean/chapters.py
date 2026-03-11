"""Détection de la structure du livre : chapitres et sections à exclure.

Priorité de détection :
1. les signets du PDF (`doc.get_toc()`) ;
2. les blocs en grande police (titres) ;
3. les motifs textuels (« Chapitre 3 », « PARTIE II », « Prologue »...).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from audiobook.clean.common import MAX_HEADING_LENGTH, matches_title_pattern
from audiobook.clean.paragraphs import Paragraph
from audiobook.logging_utils import get_logger
from audiobook.models import Chapter, TocEntry

LOGGER = get_logger(__name__)

#: Sections exclues par défaut (front matter, annexes administratives).
EXCLUDED_SECTION_KEYWORDS: tuple[str, ...] = (
    "table des matières",
    "table des matieres",
    "sommaire",
    "index",
    "mentions légales",
    "mentions legales",
    "remerciements",
    "bibliographie",
    "copyright",
    "notice d'auteur",
    "avertissement",
    "crédits",
    "credits",
    "isbn",
)

#: Ratio de taille de police au-delà duquel un paragraphe est un titre.
HEADING_SIZE_RATIO = 1.2


@dataclass(slots=True)
class Heading:
    """Un titre de chapitre détecté."""

    title: str
    page_no: int
    source: str  # signets | police | motif
    paragraph_index: int = -1


def normalize_title(text: str) -> str:
    """Normalise un titre pour la comparaison (casse, espaces, ponctuation)."""
    lowered = re.sub(r"\s+", " ", text.strip().lower())
    return lowered.strip(" .:;-—–«»\"'")


def is_excluded_section(title: str) -> bool:
    """La section doit-elle être exclue du livre audio ?"""
    lowered = normalize_title(title)
    return any(keyword in lowered for keyword in EXCLUDED_SECTION_KEYWORDS)


def _headings_from_paragraphs(
    paragraphs: list[Paragraph],
    body_size: float,
) -> list[Heading]:
    """Titres détectés par la taille de police ou les motifs textuels."""
    headings: list[Heading] = []
    for index, paragraph in enumerate(paragraphs):
        text = paragraph.text.strip()
        if not text or len(text) > MAX_HEADING_LENGTH:
            continue
        big_font = body_size > 0 and paragraph.font_size >= body_size * HEADING_SIZE_RATIO
        pattern = matches_title_pattern(text)
        if big_font:
            headings.append(
                Heading(title=text, page_no=paragraph.page_no, source="police", paragraph_index=index)
            )
        elif pattern:
            headings.append(
                Heading(title=text, page_no=paragraph.page_no, source="motif", paragraph_index=index)
            )
    return headings


def _first_paragraph_index_on_page(paragraphs: list[Paragraph], page_no: int) -> int:
    """Index du premier paragraphe d'une page (-1 si la page est vide)."""
    for index, paragraph in enumerate(paragraphs):
        if paragraph.page_no >= page_no:
            return index
    return -1


def _headings_from_toc(
    toc: list[TocEntry],
    paragraphs: list[Paragraph],
) -> list[Heading]:
    """Titres déduits des signets du PDF."""
    if not toc:
        return []
    shallowest = min(entry.level for entry in toc)
    headings: list[Heading] = []
    for entry in toc:
        if entry.level != shallowest:
            continue
        index = _first_paragraph_index_on_page(paragraphs, entry.page)
        if index < 0:
            continue
        # on privilégie le paragraphe dont le texte ressemble au signet
        wanted = normalize_title(entry.title)
        for candidate in range(index, min(index + 4, len(paragraphs))):
            if normalize_title(paragraphs[candidate].text) == wanted:
                index = candidate
                break
        headings.append(
            Heading(title=entry.title.strip(), page_no=entry.page, source="signets", paragraph_index=index)
        )
    return headings


def detect_headings(
    paragraphs: list[Paragraph],
    toc: list[TocEntry] | None = None,
    body_size: float = 0.0,
) -> list[Heading]:
    """Détecte les titres de chapitre selon l'ordre de priorité du plan.

    1. les signets du PDF ;
    2. les motifs textuels (« Chapitre 3 », « PARTIE II », « Prologue »...) ;
    3. les blocs en grande police (titres sans motif textuel).
    """
    toc_headings = _headings_from_toc(toc or [], paragraphs)
    if len(toc_headings) >= 2:
        return _deduplicate(toc_headings)

    candidates = _headings_from_paragraphs(paragraphs, body_size)
    pattern_headings = [heading for heading in candidates if heading.source == "motif"]
    font_headings = [heading for heading in candidates if heading.source == "police"]

    if len(pattern_headings) >= 2:
        return _deduplicate(pattern_headings)
    if len(font_headings) >= 2:
        return _deduplicate(font_headings)
    return _deduplicate(pattern_headings + font_headings)


def _deduplicate(headings: list[Heading]) -> list[Heading]:
    """Trie les titres et supprime les doublons (même paragraphe ou même page)."""
    seen: set[tuple[int, int]] = set()
    unique: list[Heading] = []
    for heading in sorted(headings, key=lambda item: (item.paragraph_index, item.page_no)):
        key = (heading.paragraph_index, heading.page_no)
        if key in seen:
            continue
        seen.add(key)
        unique.append(heading)
    LOGGER.debug("%d titre(s) détecté(s)", len(unique))
    return unique


@dataclass(slots=True)
class ChapterBuild:
    """Résultat du découpage en chapitres."""

    chapters: list[Chapter]
    front_matter_pages: list[int]


def build_chapters(
    paragraphs: list[Paragraph],
    headings: list[Heading],
    *,
    excluded_pages: set[int] | None = None,
) -> ChapterBuild:
    """Découpe les paragraphes en chapitres.

    Les paragraphes situés avant le premier titre forment les « pages liminaires »
    (couverture, table des matières) : ils sont signalés comme exclus.
    """
    excluded_pages = excluded_pages or set()
    chapters: list[Chapter] = []

    if not headings:
        kept = [
            paragraph
            for paragraph in paragraphs
            if paragraph.text.strip() and paragraph.page_no not in excluded_pages
        ]
        if kept:
            chapters.append(
                Chapter(
                    number=1,
                    title="",
                    start_page=kept[0].page_no,
                    end_page=kept[-1].page_no,
                    paragraphs=[paragraph.text for paragraph in kept],
                    source="document",
                )
            )
        return ChapterBuild(chapters=chapters, front_matter_pages=[])

    front_pages = sorted(
        {
            paragraph.page_no
            for paragraph in paragraphs[: headings[0].paragraph_index]
            if paragraph.text.strip()
        }
    )

    for position, heading in enumerate(headings):
        start = heading.paragraph_index
        end = headings[position + 1].paragraph_index if position + 1 < len(headings) else len(paragraphs)
        slice_paragraphs = [
            paragraph
            for paragraph in paragraphs[start:end]
            if paragraph.text.strip() and paragraph.page_no not in excluded_pages
        ]
        if not slice_paragraphs:
            continue
        excluded = is_excluded_section(heading.title)
        chapters.append(
            Chapter(
                number=len(chapters) + 1,
                title=heading.title.strip(),
                start_page=slice_paragraphs[0].page_no,
                end_page=slice_paragraphs[-1].page_no,
                paragraphs=[paragraph.text for paragraph in slice_paragraphs],
                source=heading.source,
                excluded=excluded,
                excluded_reason="section exclue par défaut" if excluded else "",
            )
        )
    return ChapterBuild(chapters=chapters, front_matter_pages=front_pages)
