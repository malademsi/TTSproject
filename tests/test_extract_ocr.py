"""Tests de l'OCR (OCRmyPDF / Tesseract)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from audiobook.errors import MissingToolError
from audiobook.extract.ocr import ensure_text_layer, ocrmypdf_available, run_ocr

requires_ocr = pytest.mark.skipif(
    not ocrmypdf_available(),
    reason="ocrmypdf n'est pas installé sur cette machine",
)


def test_ocr_tools_are_detected() -> None:
    # Le test ne doit pas échouer si les outils sont absents : on vérifie
    # seulement la cohérence de la détection.
    assert isinstance(ocrmypdf_available(), bool)
    if not ocrmypdf_available():
        with pytest.raises(MissingToolError):
            run_ocr(Path("a.pdf"), Path("b.pdf"))


@requires_ocr
def test_ocr_produces_a_text_layer(scanned_pdf: Path, tmp_path: Path) -> None:
    output = tmp_path / "ocr.pdf"
    run_ocr(scanned_pdf, output, language="fra")
    assert output.exists()

    from audiobook.extract.pdf_text import extract_pages

    pages = extract_pages(output)
    text = "\n".join(page.text for page in pages)
    assert "Jardin" in text


@requires_ocr
def test_ensure_text_layer_keeps_numeric_pdf(simple_pdf: Path, tmp_path: Path) -> None:
    result = ensure_text_layer(simple_pdf, tmp_path)
    assert result == simple_pdf


@requires_ocr
def test_ensure_text_layer_runs_ocr_for_scanned(scanned_pdf: Path, tmp_path: Path) -> None:
    result = ensure_text_layer(scanned_pdf, tmp_path)
    assert result != scanned_pdf
    assert result.exists()
    assert shutil.which("ocrmypdf") is not None
