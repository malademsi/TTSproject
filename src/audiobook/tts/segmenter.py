"""Découpage des chapitres en segments de synthèse.

Un segment contient une à quelques phrases (200 à 400 caractères maximum).
On ne coupe jamais au milieu d'une phrase, ni au milieu d'un tour de dialogue.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from audiobook.logging_utils import get_logger
from audiobook.models import Chapter

LOGGER = get_logger(__name__)

#: Taille cible maximale d'un segment (caractères).
MAX_SEGMENT_CHARS = 350

#: Taille cible minimale d'un segment (caractères) : en dessous, on regroupe.
MIN_SEGMENT_CHARS = 60

#: Fin de phrase (point, point d'exclamation, point d'interrogation, points de
#: suspension) suivie d'une espace.
_SENTENCE_END = re.compile(r"(?<=[.!?…])[ \t]+")

#: Points de coupe possibles à l'intérieur d'une phrase trop longue.
_CLAUSE_BREAK = re.compile(r"(?<=[,;:])[ \t]+")

#: Espaces (simples ou insécables).
_SPACES = re.compile(r"[ \t\u00a0\u202f]+")

#: Préfixe d'un tour de dialogue.
_DIALOGUE_PREFIX = "—"


def split_sentences(text: str) -> list[str]:
    """Découpe un paragraphe en phrases."""
    cleaned = _SPACES.sub(" ", text).strip()
    if not cleaned:
        return []
    return [part.strip() for part in _SENTENCE_END.split(cleaned) if part.strip()]


def _split_long_sentence(sentence: str, max_chars: int) -> list[str]:
    """Coupe une phrase trop longue aux commas, puis entre les mots."""
    if len(sentence) <= max_chars:
        return [sentence]

    parts: list[str] = []
    current = ""
    for clause in _CLAUSE_BREAK.split(sentence):
        candidate = f"{current} {clause}".strip() if current else clause
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if current:
            parts.append(current)
            current = ""
        # la clause est encore trop longue : on coupe entre les mots
        words = clause.split(" ")
        buffer = ""
        for word in words:
            candidate = f"{buffer} {word}".strip() if buffer else word
            if len(candidate) > max_chars and buffer:
                parts.append(buffer)
                buffer = word
            else:
                buffer = candidate
        if buffer:
            current = buffer
    if current:
        parts.append(current)
    return parts


def _split_block(block: str, max_chars: int) -> list[str]:
    """Découpe un bloc (paragraphe) en fragments de taille maximale."""
    fragments: list[str] = []
    for sentence in split_sentences(block):
        fragments.extend(_split_long_sentence(sentence, max_chars))
    return fragments


def _is_dialogue(block: str) -> bool:
    """Le bloc est-il un tour de dialogue ?"""
    return block.lstrip().startswith(_DIALOGUE_PREFIX)


def segment_text(
    text: str,
    *,
    max_chars: int = MAX_SEGMENT_CHARS,
    min_chars: int = MIN_SEGMENT_CHARS,
) -> list[str]:
    """Découpe un texte (chapitre) en segments de synthèse.

    Les tours de dialogue ne sont pas coupés tant qu'ils tiennent dans la
    taille maximale.
    """
    blocks = [block.strip() for block in re.split(r"\n\s*\n", text) if block.strip()]
    if not blocks:
        return []

    segments: list[str] = []
    current = ""

    def flush() -> None:
        nonlocal current
        if current:
            segments.append(current)
            current = ""

    for block in blocks:
        dialogue = _is_dialogue(block)
        if dialogue and len(block) > max_chars:
            # un tour de dialogue trop long est coupé aux fins de phrase
            pieces = _split_block(block, max_chars)
            for index, piece in enumerate(pieces):
                if index > 0:
                    piece = piece.lstrip("—").strip()
                if not piece:
                    continue
                if current and len(current) + len(piece) + 1 > max_chars:
                    flush()
                current = f"{current} {piece}".strip() if current else piece
            continue

        if len(block) > max_chars:
            for piece in _split_block(block, max_chars):
                if current and len(current) + len(piece) + 1 > max_chars:
                    flush()
                current = f"{current} {piece}".strip() if current else piece
            continue

        if current and len(current) + len(block) + 1 > max_chars:
            flush()
        current = f"{current} {block}".strip() if current else block

        # on ne regroupe pas indéfiniment : un segment doit rester lisible
        if len(current) >= min_chars and (dialogue or current.endswith((".", "!", "?", "…"))):
            flush()

    flush()
    return segments


def segment_paragraphs(
    paragraphs: Sequence[str],
    *,
    max_chars: int = MAX_SEGMENT_CHARS,
    min_chars: int = MIN_SEGMENT_CHARS,
) -> list[str]:
    """Découpe une liste de paragraphes en segments."""
    return segment_text("\n\n".join(paragraphs), max_chars=max_chars, min_chars=min_chars)


def segment_chapter(
    chapter: Chapter,
    *,
    max_chars: int = MAX_SEGMENT_CHARS,
    min_chars: int = MIN_SEGMENT_CHARS,
) -> list[str]:
    """Découpe un chapitre (`Chapter`) en segments."""
    return segment_paragraphs(chapter.paragraphs, max_chars=max_chars, min_chars=min_chars)
