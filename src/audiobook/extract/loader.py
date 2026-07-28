"""Chargement d'un PDF : détection, OCR éventuel, pages, signets, métadonnées."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from audiobook.config import book_id_for
from audiobook.errors import AudiobookError
from audiobook.extract.detect import DetectionResult, detect_document
from audiobook.extract.ocr import ensure_text_layer
from audiobook.extract.pdf_text import document_metadata, document_toc, extract_pages
from audiobook.models import Page, TocEntry


@dataclass(slots=True)
class ExtractedBook:
    """Résultat de l'extraction d'un PDF."""

    book_id: str
    pdf_path: Path
    text_pdf: Path
    pages: list[Page] = field(default_factory=list)
    toc: list[TocEntry] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    detection: DetectionResult | None = None

    @property
    def is_scanned(self) -> bool:
        """Le PDF était-il scanné (texte issu de l'OCR) ?"""
        return bool(self.detection and self.detection.is_scanned)

    @property
    def title(self) -> str:
        """Titre du livre (métadonnée ou nom du fichier)."""
        return str(self.metadata.get("title") or self.pdf_path.stem)

    @property
    def author(self) -> str:
        """Auteur du livre (métadonnée ou vide)."""
        return str(self.metadata.get("author") or "")


def extract_book(
    pdf_path: Path | str,
    book_dir: Path,
    *,
    book_id: str | None = None,
) -> ExtractedBook:
    """Extrait un PDF : détection numérique/scanné, OCR si nécessaire, pages."""
    path = Path(pdf_path).expanduser().resolve()
    if not path.exists():
        raise AudiobookError(f"PDF introuvable : {path}")

    book_dir = Path(book_dir)
    book_dir.mkdir(parents=True, exist_ok=True)
    identifier = book_id or book_id_for(path)

    detection = detect_document(path)
    text_pdf = ensure_text_layer(path, book_dir)
    pages = extract_pages(text_pdf)
    toc = document_toc(text_pdf)
    metadata = document_metadata(path)

    return ExtractedBook(
        book_id=identifier,
        pdf_path=path,
        text_pdf=Path(text_pdf),
        pages=pages,
        toc=toc,
        metadata=metadata,
        detection=detection,
    )
