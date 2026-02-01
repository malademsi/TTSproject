"""Tests de la détection numérique / scanné."""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest

from audiobook.errors import CorruptPdfError, PasswordRequiredError
from audiobook.extract.detect import detect_document, sample_page_indices


def test_sample_page_indices_are_spread() -> None:
    indices = sample_page_indices(300, 10)
    assert len(indices) == 10
    assert indices[0] == 0
    assert indices[-1] == 299
    assert indices == sorted(indices)
    assert all(0 <= index < 300 for index in indices)


def test_sample_page_indices_small_documents() -> None:
    assert sample_page_indices(0, 10) == []
    assert sample_page_indices(1, 10) == [0]
    assert sample_page_indices(3, 10) == [0, 1, 2]


def test_numeric_pdf_is_not_scanned(simple_pdf: Path) -> None:
    result = detect_document(simple_pdf)
    assert result.is_scanned is False
    assert result.total_pages == 6
    assert result.average_chars > 50


def test_scanned_pdf_is_detected(scanned_pdf: Path) -> None:
    result = detect_document(scanned_pdf)
    assert result.is_scanned is True
    assert result.average_chars < 50


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        detect_document(tmp_path / "absent.pdf")


def test_corrupted_pdf_raises(tmp_path: Path) -> None:
    broken = tmp_path / "casse.pdf"
    broken.write_bytes(b"%PDF-1.7\nceci n'est pas un pdf")
    with pytest.raises(CorruptPdfError):
        detect_document(broken)


def test_encrypted_pdf_raises_password_error(tmp_path: Path) -> None:
    encrypted = tmp_path / "chiffre.pdf"
    document = pymupdf.open()
    document.new_page()
    document.save(
        encrypted,
        encryption=pymupdf.PDF_ENCRYPT_AES_256,  # type: ignore[attr-defined]
        owner_pw="secret",
        user_pw="secret",
    )
    document.close()
    with pytest.raises(PasswordRequiredError):
        detect_document(encrypted)
