"""Fusion des lignes en paragraphes.

On s'appuie sur la géométrie : un nouveau paragraphe commence quand

* l'espace vertical entre deux lignes est nettement plus grand que l'interligne
  médian du document ;
* la ligne est en retrait (début de paragraphe indenté) ;
* la ligne commence un dialogue (tiret cadratin) ;
* le document change de page et la ligne précédente terminait une phrase.

À l'inverse, une ligne qui ne se termine pas par une ponctuation forte et
suivie d'une minuscule appartient à la même phrase : elle reste dans le
paragraphe courant.
"""

from __future__ import annotations

from dataclasses import dataclass

from audiobook.clean.common import (
    Line,
    ends_with_sentence_terminator,
    matches_title_pattern,
    starts_new_dialogue,
)

#: Facteur au-delà duquel l'espace vertical signale un nouveau paragraphe.
PARAGRAPH_GAP_RATIO = 1.35

#: Retrait (en points) au-delà duquel une ligne est considérée comme début de paragraphe.
INDENT_THRESHOLD = 2.5

#: Écart de police au-delà duquel une ligne est un titre (donc son propre paragraphe).
HEADING_SIZE_RATIO = 1.15


@dataclass(slots=True)
class Paragraph:
    """Un paragraphe reconstruit."""

    text: str
    page_no: int
    font_size: float = 0.0
    bold: bool = False
    left: float = 0.0
    top: float = 0.0
    line_count: int = 0

    @property
    def is_empty(self) -> bool:
        """Le paragraphe est-il vide ?"""
        return not self.text.strip()


def _is_heading(line: Line, body_size: float) -> bool:
    """La ligne a-t-elle une taille de police de titre ?"""
    return body_size > 0 and line.font_size >= body_size * HEADING_SIZE_RATIO


def starts_new_paragraph(
    previous: Line | None,
    current: Line,
    *,
    body_size: float,
    body_left: float,
    line_gap: float,
) -> bool:
    """Le paragraphe courant commence-t-il un nouveau paragraphe ?"""
    if previous is None:
        return True
    if _is_heading(current, body_size) or _is_heading(previous, body_size):
        return True
    # un titre (chapitre, prologue…) est seul dans son paragraphe
    if matches_title_pattern(current.text) or matches_title_pattern(previous.text):
        return True
    if starts_new_dialogue(current.text):
        return True
    if current.left > body_left + INDENT_THRESHOLD:
        return True
    if current.page_no != previous.page_no:
        # à un changement de page, seul le contexte textuel permet de trancher
        if ends_with_sentence_terminator(previous.text):
            return True
        # un numéro de page ou un filet isolé ne continue pas le paragraphe
        if len(previous.text.strip()) <= 4:
            return True
        return body_size > 0 and previous.font_size < body_size - 0.5
    gap = current.top - previous.bottom
    return gap > line_gap * PARAGRAPH_GAP_RATIO


def merge_paragraphs(
    lines: list[Line],
    *,
    body_size: float,
    body_left: float = 0.0,
    line_gap: float = 12.0,
) -> list[Paragraph]:
    """Fusionne les lignes en paragraphes."""
    paragraphs: list[Paragraph] = []
    current_lines: list[Line] = []
    previous: Line | None = None

    def flush() -> None:
        nonlocal current_lines
        if not current_lines:
            return
        text = " ".join(line.text.strip() for line in current_lines if line.text.strip())
        text = " ".join(text.split())
        paragraphs.append(
            Paragraph(
                text=text,
                page_no=current_lines[0].page_no,
                font_size=max(line.font_size for line in current_lines),
                bold=any(line.bold for line in current_lines),
                left=min(line.left for line in current_lines),
                top=min(line.top for line in current_lines),
                line_count=len(current_lines),
            )
        )
        current_lines = []

    for line in lines:
        if line.consumed or not line.text.strip():
            continue
        if starts_new_paragraph(
            previous,
            line,
            body_size=body_size,
            body_left=body_left,
            line_gap=line_gap,
        ):
            flush()
            current_lines = [line]
        else:
            current_lines.append(line)
        previous = line

    flush()
    return paragraphs
