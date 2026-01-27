"""Tests de la CLI."""

from __future__ import annotations

import json
from pathlib import Path

from audiobook.cli import main
from audiobook.config import get_config


def test_extract_command_writes_json(simple_pdf: Path, tmp_path: Path) -> None:
    output = tmp_path / "extracted.json"
    exit_code = main(["extract", str(simple_pdf), "--output", str(output)])
    assert exit_code == 0
    assert output.exists()

    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["is_scanned"] is False
    assert len(payload["pages"]) == 6
    assert payload["pages"][0]["blocks"]
    assert payload["source_pdf"] == str(simple_pdf)


def test_extract_command_uses_data_dir(simple_pdf: Path) -> None:
    exit_code = main(["extract", str(simple_pdf)])
    assert exit_code == 0
    config = get_config()
    books = list(config.books_dir.glob("*/extracted.json"))
    assert len(books) == 1


def test_extract_missing_pdf_returns_error(tmp_path: Path) -> None:
    exit_code = main(["extract", str(tmp_path / "absent.pdf")])
    assert exit_code == 2


def test_doctor_runs() -> None:
    exit_code = main(["doctor"])
    assert exit_code in (0, 1)
