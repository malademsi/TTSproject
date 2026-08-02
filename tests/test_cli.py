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
    assert len(payload["pages"]) == 4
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


def test_clean_command_writes_chapters(headers_pdf: Path) -> None:
    exit_code = main(["clean", str(headers_pdf)])
    assert exit_code == 0

    config = get_config()
    books = list(config.books_dir.glob("*/book.json"))
    assert len(books) == 1
    data = json.loads(books[0].read_text(encoding="utf-8"))
    assert [chapter["title"] for chapter in data["chapters"]] == ["Chapitre I", "Chapitre II"]

    text_dir = books[0].parent / "text"
    assert (text_dir / "chapitre_01.txt").exists()
    content = (text_dir / "chapitre_01.txt").read_text(encoding="utf-8")
    assert "Le Jardin des Mots" not in content
    assert "considération" in content


def test_clean_command_excludes_pages(simple_pdf: Path) -> None:
    exit_code = main(["clean", str(simple_pdf), "--exclude-pages", "1"])
    assert exit_code == 0

    config = get_config()
    books = list(config.books_dir.glob("*/book.json"))
    data = json.loads(books[0].read_text(encoding="utf-8"))
    assert all(chapter["start_page"] != 1 for chapter in data["chapters"])


def test_clean_missing_pdf_returns_error(tmp_path: Path) -> None:
    exit_code = main(["clean", str(tmp_path / "absent.pdf")])
    assert exit_code == 2


def test_normalize_command_writes_output(tmp_path: Path) -> None:
    source = tmp_path / "texte.txt"
    source.write_text("Louis XIV acheta 3,5 kg de pommes.", encoding="utf-8")
    output = tmp_path / "texte.norm.txt"
    exit_code = main(["normalize", str(source), "--output", str(output)])
    assert exit_code == 0
    assert output.read_text(encoding="utf-8") == (
        "Louis quatorze acheta trois virgule cinq kilogrammes de pommes."
    )


def test_normalize_command_missing_file(tmp_path: Path) -> None:
    exit_code = main(["normalize", str(tmp_path / "absent.txt")])
    assert exit_code == 2


def test_build_without_voice_returns_error(simple_pdf: Path) -> None:
    """Sans voix Piper, le pipeline s'arrête proprement."""
    exit_code = main(["build", str(simple_pdf)])
    assert exit_code == 2


def test_build_unknown_source_returns_error(tmp_path: Path) -> None:
    exit_code = main(["build", "livre-inconnu"])
    assert exit_code == 2


def test_tts_test_without_voice_returns_error(tmp_path: Path) -> None:
    """Sans modèle de voix local, la commande le signale."""
    exit_code = main(["tts-test", "Bonjour", "--output", str(tmp_path / "essai.wav")])
    assert exit_code == 2
