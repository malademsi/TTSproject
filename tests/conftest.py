"""Fixtures partagées pour les tests."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"

SIMPLE_PDF = FIXTURES / "numerique_simple.pdf"
HEADERS_PDF = FIXTURES / "numerique_en_tetes.pdf"
SECOND_LAYOUT_PDF = FIXTURES / "numerique_mise_en_page_2.pdf"
SCANNED_PDF = FIXTURES / "scanne.pdf"


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isole le dossier de données du projet dans un répertoire temporaire."""
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("AUDIOBOOK_DATA_DIR", str(data_dir))
    return data_dir


@pytest.fixture
def simple_pdf() -> Path:
    """PDF numérique simple."""
    return SIMPLE_PDF


@pytest.fixture
def headers_pdf() -> Path:
    """PDF numérique avec en-têtes / pieds de page / notes."""
    return HEADERS_PDF


@pytest.fixture
def scanned_pdf() -> Path:
    """PDF image sans couche de texte."""
    return SCANNED_PDF


@pytest.fixture
def second_layout_pdf() -> Path:
    """PDF avec une autre mise en page (retraits, signets, table des matières)."""
    return SECOND_LAYOUT_PDF


@pytest.fixture
def in_tmp_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Se place dans un répertoire temporaire."""
    monkeypatch.chdir(tmp_path)
    os.environ.setdefault("AUDIOBOOK_DATA_DIR", str(tmp_path / "data"))
    return tmp_path
