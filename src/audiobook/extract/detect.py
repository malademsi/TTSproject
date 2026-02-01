"""Détection PDF numérique vs PDF scanné.

On échantillonne une dizaine de pages réparties dans le document : si la
moyenne de caractères par page est trop faible, le PDF est considéré comme
scanné (image sans couche de texte) et devra passer par l'OCR.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pymupdf

from audiobook.config import DETECT_SAMPLE_PAGES, SCANNED_MIN_CHARS_PER_PAGE
from audiobook.errors import CorruptPdfError, PasswordRequiredError
from audiobook.logging_utils import get_logger

LOGGER = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class DetectionResult:
    """Résultat de la détection numérique / scanné."""

    is_scanned: bool
    average_chars: float
    sampled_pages: int
    total_pages: int

    def __str__(self) -> str:
        kind = "scanné (OCR requis)" if self.is_scanned else "numérique"
        return (
            f"{kind} : {self.average_chars:.0f} caractères/page en moyenne "
            f"({self.sampled_pages} page(s) échantillonnée(s) sur {self.total_pages})"
        )


def sample_page_indices(total_pages: int, sample_pages: int = DETECT_SAMPLE_PAGES) -> list[int]:
    """Retourne des indices de pages régulièrement répartis (0-based, triés)."""
    if total_pages <= 0:
        return []
    count = min(sample_pages, total_pages)
    if count <= 1:
        return [0]
    step = (total_pages - 1) / (count - 1)
    return sorted({round(index * step) for index in range(count)})


def detect_document(
    pdf_path: Path,
    sample_pages: int = DETECT_SAMPLE_PAGES,
    min_chars: int = SCANNED_MIN_CHARS_PER_PAGE,
) -> DetectionResult:
    """Détermine si le PDF est numérique ou scanné."""
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF introuvable : {pdf_path}")

    try:
        with pymupdf.open(pdf_path) as document:
            if document.needs_pass:
                raise PasswordRequiredError(
                    "Le PDF est protégé par mot de passe. "
                    "Déchiffrez-le au préalable (par exemple avec qpdf)."
                )
            total_pages = document.page_count
            indices = sample_page_indices(total_pages, sample_pages)
            counts: list[int] = []
            for index in indices:
                text = document[index].get_text("text") or ""
                counts.append(len(text.strip()))
    except PasswordRequiredError:
        raise
    except Exception as exc:  # PyMuPDF lève des exceptions variées
        raise CorruptPdfError(f"PDF illisible ({pdf_path.name}) : {exc}") from exc

    average = sum(counts) / len(counts) if counts else 0.0
    result = DetectionResult(
        is_scanned=average < min_chars,
        average_chars=average,
        sampled_pages=len(indices),
        total_pages=total_pages,
    )
    LOGGER.info("Detection PDF : %s", result)
    return result


def is_scanned(pdf_path: Path) -> bool:
    """Raccourci : le PDF est-il scanné ?"""
    return detect_document(pdf_path).is_scanned
