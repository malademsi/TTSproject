"""Orchestration du nettoyage : pages brutes -> chapitres de paragraphes propres.

Ordre des opérations (documenté dans le README) :

1. suppression des en-têtes, pieds de page et numéros de page ;
2. traitement des notes de bas de page (ignorées par défaut) ;
3. recollage des césures ;
4. fusion des lignes en paragraphes ;
5. détection des chapitres et des sections à exclure.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from audiobook.clean.chapters import build_chapters, detect_headings
from audiobook.clean.common import block_to_lines, body_font_size, body_left_margin, line_gap
from audiobook.clean.footnotes import DEFAULT_FOOTNOTE_MODE, Footnote, extract_footnotes
from audiobook.clean.headers import remove_headers_and_footers
from audiobook.clean.hyphen import join_hyphenated
from audiobook.clean.paragraphs import merge_paragraphs
from audiobook.logging_utils import get_logger
from audiobook.models import Chapter, Page, TocEntry

LOGGER = get_logger(__name__)


@dataclass(slots=True)
class CleanReport:
    """Rapport de qualité du nettoyage."""

    running_titles_removed: int = 0
    page_numbers_removed: int = 0
    footnotes_removed: int = 0
    hyphens_joined: int = 0
    characters_removed: int = 0
    input_characters: int = 0
    output_characters: int = 0
    empty_pages: int = 0
    paragraph_count: int = 0
    chapter_count: int = 0
    front_matter_pages: list[int] = field(default_factory=list)
    excluded_chapters: list[int] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        """Sérialise le rapport."""
        return {
            "running_titles_removed": self.running_titles_removed,
            "page_numbers_removed": self.page_numbers_removed,
            "footnotes_removed": self.footnotes_removed,
            "hyphens_joined": self.hyphens_joined,
            "characters_removed": self.characters_removed,
            "input_characters": self.input_characters,
            "output_characters": self.output_characters,
            "empty_pages": self.empty_pages,
            "paragraph_count": self.paragraph_count,
            "chapter_count": self.chapter_count,
            "front_matter_pages": list(self.front_matter_pages),
            "excluded_chapters": list(self.excluded_chapters),
            "warnings": list(self.warnings),
        }


@dataclass(slots=True)
class CleanResult:
    """Résultat du nettoyage."""

    chapters: list[Chapter]
    report: CleanReport


def clean_document(
    pages: list[Page],
    toc: list[TocEntry] | None = None,
    footnote_mode: str = DEFAULT_FOOTNOTE_MODE,
    excluded_pages: set[int] | None = None,
) -> CleanResult:
    """Nettoie les pages extraites et les découpe en chapitres."""
    report = CleanReport()
    report.input_characters = sum(page.char_count for page in pages)
    report.empty_pages = sum(1 for page in pages if not page.text.strip())

    body_size = body_font_size(pages)

    # 1. les notes de bas de page sont identifiées avant les en-têtes : une note
    #    répétée en bas de page ne doit pas être confondue avec un pied de page.
    cleaned_pages, footnotes, _note_text = extract_footnotes(
        pages, mode=footnote_mode, body_size=body_size
    )
    report.footnotes_removed = len(footnotes)

    # 2. en-têtes, pieds de page et numéros de page
    cleaned_pages, removal_stats = remove_headers_and_footers(cleaned_pages)
    report.running_titles_removed = removal_stats.running_titles
    report.page_numbers_removed = removal_stats.page_numbers
    report.characters_removed += removal_stats.characters_removed

    # 3. césures
    lines = block_to_lines(cleaned_pages)
    report.hyphens_joined = join_hyphenated(lines)

    # 4. paragraphes
    paragraphs = merge_paragraphs(
        lines,
        body_size=body_size,
        body_left=body_left_margin(cleaned_pages, body_size),
        line_gap=line_gap(cleaned_pages),
    )
    report.paragraph_count = len(paragraphs)

    # 5. chapitres
    headings = detect_headings(paragraphs, toc, body_size)
    build = build_chapters(paragraphs, headings, excluded_pages=excluded_pages)
    chapters = build.chapters
    report.front_matter_pages = build.front_matter_pages

    if footnote_mode == "end_of_chapter" and chapters:
        chapters = _append_footnotes_to_chapters(chapters, footnotes)

    report.chapter_count = len(chapters)
    report.output_characters = sum(chapter.char_count for chapter in chapters)
    report.excluded_chapters = [chapter.number for chapter in chapters if chapter.excluded]
    if report.empty_pages:
        report.warnings.append(f"{report.empty_pages} page(s) sans texte détectée(s)")
    for chapter in chapters:
        if chapter.excluded:
            continue
        if not chapter.paragraphs:
            report.warnings.append(f"Chapitre {chapter.number} vide ({chapter.title!r})")
        elif chapter.char_count < 300:
            report.warnings.append(
                f"Chapitre {chapter.number} très court ({chapter.char_count} caractères) : "
                "vérifiez la détection des titres"
            )
        elif chapter.char_count > 150_000:
            report.warnings.append(
                f"Chapitre {chapter.number} très long ({chapter.char_count} caractères) : "
                "un titre a peut-être été manqué"
            )

    LOGGER.info(
        "Nettoyage : %d chapitre(s), %d paragraphe(s), %d en-tête(s), %d numéro(s) de page, "
        "%d note(s), %d césure(s) recollée(s)",
        report.chapter_count,
        report.paragraph_count,
        report.running_titles_removed,
        report.page_numbers_removed,
        report.footnotes_removed,
        report.hyphens_joined,
    )
    return CleanResult(chapters=chapters, report=report)


def _append_footnotes_to_chapters(
    chapters: list[Chapter], footnotes: Sequence[Footnote]
) -> list[Chapter]:
    """Déplace les notes à la fin du chapitre correspondant."""
    for chapter in chapters:
        notes = [note for note in footnotes if chapter.start_page <= note.page_no <= chapter.end_page]
        if notes:
            chapter.paragraphs.extend(note.render() for note in notes)
    return chapters
