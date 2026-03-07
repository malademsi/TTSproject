"""Utilitaires partagés par les modules de nettoyage.

Décision de conception (documentée dans le README) : ce module regroupe les
helpers geometry/typographie utilisés par `headers`, `paragraphs`, `footnotes`
et `chapters`, afin d'éviter des imports croisés entre eux.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from itertools import pairwise

from audiobook.models import Block, Page

#: Fraction haute/basse de la page considérée comme zone d'en-tête / pied.
HEADER_ZONE_RATIO = 0.10

#: Fraction basse de la page où peuvent se trouver les notes de bas de page.
FOOTNOTE_ZONE_RATIO = 0.30

#: Ponctuation forte : marque la fin d'une phrase.
STRONG_TERMINATORS = (".", "!", "?", "»", "…", ":", ";", '"')

#: Ponctuation forte « vraiment » de fin de phrase (pas les deux-points).
SENTENCE_END = (".", "!", "?", "…", "»")

#: Motifs de titres de chapitre (partagés par `paragraphs` et `chapters`).
TITLE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^chapitre\s+([0-9]+|[ivxlcdm]+)\s*$", re.IGNORECASE),
    re.compile(r"^chapitre\s+([0-9]+|[ivxlcdm]+|[a-z])\b", re.IGNORECASE),
    re.compile(r"^partie\s+([0-9]+|[ivxlcdm]+)\s*$", re.IGNORECASE),
    re.compile(r"^partie\s+[A-ZÉÈÀÂÊÎÔÛÇ][\w'’-]{0,20}\s*$"),
    re.compile(
        r"^(prologue|épilogue|epilogue|préface|preface|avant-propos|introduction|"
        r"conclusion|annexe|appendice|épode|epode)\s*$",
        re.IGNORECASE,
    ),
    re.compile(r"^[IVXLC]{1,7}\.?$"),
)

#: Longueur maximale d'un titre de chapitre.
MAX_HEADING_LENGTH = 120


def matches_title_pattern(text: str) -> bool:
    """Le texte correspond-il à un motif de titre de chapitre ?"""
    stripped = text.strip()
    if not stripped or len(stripped) > MAX_HEADING_LENGTH:
        return False
    return any(pattern.match(stripped) for pattern in TITLE_PATTERNS)


@dataclass(slots=True)
class Line:
    """Une ligne de texte (un bloc) enrichie des informations de mise en page."""

    text: str
    page_no: int
    left: float
    top: float
    bottom: float
    font_size: float
    bold: bool = False
    italic: bool = False
    superscript: bool = False
    consumed: bool = False

    @classmethod
    def from_block(cls, block: Block) -> Line:
        """Construit une ligne à partir d'un bloc extrait."""
        return cls(
            text=block.text,
            page_no=block.page_no,
            left=block.left,
            top=block.top,
            bottom=block.bottom,
            font_size=block.font_size,
            bold=block.bold,
            italic=block.italic,
            superscript=block.superscript,
        )


@dataclass(slots=True)
class TextStats:
    """Statistiques de mise en page d'un document."""

    body_font_size: float = 10.0
    body_left: float = 0.0
    line_gap: float = 12.0
    counts: dict[str, int] = field(default_factory=dict)


def body_font_size(pages: list[Page]) -> float:
    """Taille de police du corps de texte (mode pondéré par le nombre de caractères)."""
    weights: Counter[float] = Counter()
    for page in pages:
        for block in page.blocks:
            length = len(block.text.strip())
            if length:
                weights[round(block.font_size * 2) / 2] += length
    if not weights:
        return 10.0
    return weights.most_common(1)[0][0]


def body_left_margin(pages: list[Page], font_size: float) -> float:
    """Marge gauche du corps de texte (valeur la plus fréquente)."""
    lefts: Counter[float] = Counter()
    for page in pages:
        for block in page.blocks:
            if abs(block.font_size - font_size) < 0.6 and block.text.strip():
                lefts[round(block.left)] += 1
    if not lefts:
        return 0.0
    return float(lefts.most_common(1)[0][0])


def line_gap(pages: list[Page]) -> float:
    """Écart vertical typique entre deux lignes (mode des écarts observés).

    Le mode est plus robuste que la médiane : quelques écarts atypiques
    (titre, saut de page, numéro de page) ne doivent pas fausser l'interligne.
    """
    gaps: list[float] = []
    for page in pages:
        blocks = [block for block in page.blocks if block.text.strip()]
        for previous, current in pairwise(blocks):
            gap = current.top - previous.bottom
            if gap > 0:
                gaps.append(gap)
    if not gaps:
        return 12.0
    rounded = [round(gap * 2) / 2 for gap in gaps]
    counts = Counter(rounded)
    mode, occurrences = counts.most_common(1)[0]
    if occurrences >= 2:
        return mode
    gaps.sort()
    return gaps[len(gaps) // 2]


def in_top_zone(block: Block, page_height: float, ratio: float = HEADER_ZONE_RATIO) -> bool:
    """Le bloc est-il dans la zone d'en-tête ?"""
    if page_height <= 0:
        return False
    return block.top <= page_height * ratio


def in_bottom_zone(block: Block, page_height: float, ratio: float = HEADER_ZONE_RATIO) -> bool:
    """Le bloc est-il dans la zone de pied de page ?"""
    if page_height <= 0:
        return False
    return block.bottom >= page_height * (1 - ratio)


def in_footnote_zone(block: Block, page_height: float, ratio: float = FOOTNOTE_ZONE_RATIO) -> bool:
    """Le bloc est-il dans la zone des notes de bas de page ?"""
    if page_height <= 0:
        return False
    return block.bottom >= page_height * (1 - ratio)


def ends_with_sentence_terminator(text: str) -> bool:
    """La ligne se termine-t-elle par une ponctuation forte ?"""
    stripped = text.rstrip()
    if not stripped:
        return False
    if stripped.endswith("...") or stripped.endswith("…"):
        return True
    return stripped[-1] in SENTENCE_END


def starts_new_dialogue(text: str) -> bool:
    """La ligne commence-t-elle un nouveau dialogue (tiret cadratin) ?"""
    stripped = text.lstrip()
    return stripped.startswith("—") or stripped.startswith("– ")


def block_to_lines(pages: list[Page]) -> list[Line]:
    """Convertit les pages en liste de lignes."""
    lines: list[Line] = []
    for page in pages:
        for block in page.blocks:
            if not block.text.strip():
                continue
            lines.append(Line.from_block(block))
    return lines


def join_text_lines(texts: list[str]) -> str:
    """Recolle des lignes en respectant la typographie française."""
    result = ""
    for text in texts:
        text = text.strip()
        if not text:
            continue
        if not result:
            result = text
            continue
        if result.endswith(("« ", "«")) or text.startswith(("» ", "»", "?", "!", ",", ";", "»")):
            result += text
        else:
            result += " " + text
    return re.sub(r"\s{2,}", " ", result).strip()
