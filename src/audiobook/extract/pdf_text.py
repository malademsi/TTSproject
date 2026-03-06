"""Extraction du texte avec PyMuPDF : blocs, position, taille et style de police.

L'unité de travail est la *ligne* (`Block`) : elle porte sa boîte englobante,
sa taille de police, son style (gras/italique) et son numéro de ligne, ce qui
suffit ensuite au nettoyage (en-têtes, césures, paragraphes).
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pymupdf

from audiobook.errors import CorruptPdfError, PasswordRequiredError
from audiobook.logging_utils import get_logger
from audiobook.models import Block, Page, TocEntry

LOGGER = get_logger(__name__)

#: Bits de style dans `span["flags"]` (PyMuPDF).
_FLAG_ITALIC = 1 << 1
_FLAG_BOLD = 1 << 4
_FLAG_SUPERSCRIPT = 1 << 0


def open_document(pdf_path: Path) -> pymupdf.Document:
    """Ouvre un PDF en vérifiant qu'il n'est ni protégé ni corrompu."""
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF introuvable : {pdf_path}")
    try:
        document = pymupdf.open(pdf_path)
    except Exception as exc:  # PyMuPDF lève des exceptions variées
        raise CorruptPdfError(f"PDF illisible ({pdf_path.name}) : {exc}") from exc
    if document.needs_pass:
        document.close()
        raise PasswordRequiredError(
            "Le PDF est protégé par mot de passe. "
            "Déchiffrez-le au préalable (par exemple avec qpdf)."
        )
    return document


def _span_font_name(spans: list[dict[str, Any]]) -> str:
    """Nom de police dominant d'une ligne."""
    names = [str(span.get("font", "")) for span in spans if str(span.get("text", "")).strip()]
    if not names:
        return ""
    return max(set(names), key=names.count)


def _spans_to_block(
    spans: list[dict[str, Any]],
    bbox: tuple[float, float, float, float],
    block_no: int,
    line_no: int,
    page_no: int,
) -> Block | None:
    """Convertit les spans d'une ligne en `Block` (None si la ligne est vide)."""
    text = "".join(str(span.get("text", "")) for span in spans)
    if not text.strip():
        return None
    sizes = [float(span.get("size", 0.0)) for span in spans if str(span.get("text", "")).strip()]
    flags = [int(span.get("flags", 0)) for span in spans if str(span.get("text", "")).strip()]
    font_name = _span_font_name(spans)
    bold = any(flag & _FLAG_BOLD for flag in flags) or "bold" in font_name.lower()
    italic = any(flag & _FLAG_ITALIC for flag in flags) or "italic" in font_name.lower()
    superscript = any(flag & _FLAG_SUPERSCRIPT for flag in flags)
    return Block(
        text=text,
        bbox=(float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])),
        font_size=max(sizes) if sizes else 0.0,
        bold=bold,
        italic=italic,
        superscript=superscript,
        block_no=block_no,
        line_no=line_no,
        page_no=page_no,
        font_name=font_name,
    )


def iter_page_blocks(page: pymupdf.Page) -> Iterator[Block]:
    """Parcourt les lignes de texte d'une page dans l'ordre de lecture."""
    data = page.get_text("dict")
    block_no = 0
    for raw_block in data.get("blocks", []):
        if int(raw_block.get("type", 0)) != 0:
            continue  # bloc image : sans texte
        for line_no, raw_line in enumerate(raw_block.get("lines", [])):
            spans = list(raw_line.get("spans", []))
            bbox = tuple(float(value) for value in raw_line.get("bbox", (0, 0, 0, 0)))
            block = _spans_to_block(spans, bbox, block_no, line_no, page.number + 1)  # type: ignore[arg-type]
            if block is not None:
                yield block
        block_no += 1


def extract_pages(pdf_path: Path) -> list[Page]:
    """Extrait toutes les pages d'un PDF sous forme de `Page`."""
    document = open_document(Path(pdf_path))
    pages: list[Page] = []
    try:
        for index in range(document.page_count):
            page = document[index]
            blocks = list(iter_page_blocks(page))
            pages.append(
                Page(
                    number=index + 1,
                    width=float(page.rect.width),
                    height=float(page.rect.height),
                    blocks=blocks,
                )
            )
    finally:
        document.close()
    LOGGER.info(
        "Extraction : %d page(s), %d ligne(s) de texte",
        len(pages),
        sum(len(page.blocks) for page in pages),
    )
    return pages


def page_text(page: Page) -> str:
    """Texte brut d'une page (une ligne par ligne de texte)."""
    return "\n".join(block.text for block in page.blocks)


def document_metadata(pdf_path: Path) -> dict[str, Any]:
    """Métadonnées du PDF (titre, auteur, sujet...)."""
    document = open_document(Path(pdf_path))
    try:
        metadata = dict(document.metadata or {})
    finally:
        document.close()
    return {key: value for key, value in metadata.items() if value}


def document_toc(pdf_path: Path) -> list[TocEntry]:
    """Signets du PDF (table des matières interne)."""
    document = open_document(Path(pdf_path))
    try:
        raw_toc = document.get_toc(simple=True) or []
    finally:
        document.close()
    entries: list[TocEntry] = []
    for item in raw_toc:
        if len(item) < 3:
            continue
        level, title, page = int(item[0]), str(item[1]), int(item[2])
        if page < 1:
            continue
        entries.append(TocEntry(level=level, title=title, page=page))
    return entries
