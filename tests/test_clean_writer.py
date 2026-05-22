"""Tests de l'écriture du résultat du nettoyage sur disque."""

from __future__ import annotations

import json
from pathlib import Path

from audiobook.clean.cleaner import CleanReport
from audiobook.clean.writer import chapter_file_name, save_clean_result
from audiobook.config import Config
from audiobook.models import Chapter


def _config(tmp_path: Path) -> Config:
    return Config(
        data_dir=tmp_path,
        books_dir=tmp_path / "books",
        lexicon_path=tmp_path / "lexicon.yaml",
        voices_dir=tmp_path / "voices",
        db_path=tmp_path / "audiobook.sqlite3",
        default_voice="fr_FR-siwis-medium",
        ocr_language="fra",
    )


def _chapters() -> list[Chapter]:
    return [
        Chapter(
            number=1,
            title="Chapitre I",
            start_page=1,
            end_page=2,
            paragraphs=["Premier paragraphe.", "Second paragraphe."],
            source="motif",
        ),
        Chapter(
            number=2,
            title="Table des matières",
            start_page=3,
            end_page=3,
            paragraphs=["Sommaire..."],
            source="signets",
            excluded=True,
            excluded_reason="section exclue par défaut",
        ),
    ]


def test_chapters_are_written_as_text_files(tmp_path: Path) -> None:
    config = _config(tmp_path)
    book_path = save_clean_result("livre-1", _chapters(), CleanReport(), config=config)

    text_dir = config.book_text_dir("livre-1")
    assert (text_dir / "chapitre_01.txt").exists()
    assert (text_dir / "chapitre_02.txt").exists()
    assert (text_dir / "chapitre_01.txt").read_text(encoding="utf-8").startswith(
        "Premier paragraphe."
    )
    assert book_path == config.book_dir("livre-1") / "book.json"


def test_book_json_describes_the_structure(tmp_path: Path) -> None:
    config = _config(tmp_path)
    book_path = save_clean_result(
        "livre-1",
        _chapters(),
        CleanReport(chapter_count=2, hyphens_joined=3),
        title="Le Jardin des Mots",
        author="Un auteur",
        source_pdf="/tmp/livre.pdf",
        config=config,
    )
    data = json.loads(book_path.read_text(encoding="utf-8"))
    assert data["title"] == "Le Jardin des Mots"
    assert data["author"] == "Un auteur"
    assert len(data["chapters"]) == 2
    assert data["chapters"][0]["text_file"] == "chapitre_01.txt"
    assert data["chapters"][0]["char_count"] > 0
    assert data["chapters"][1]["excluded"] is True
    assert data["report"]["hyphens_joined"] == 3


def test_obsolete_chapter_files_are_removed(tmp_path: Path) -> None:
    config = _config(tmp_path)
    save_clean_result("livre-1", _chapters(), CleanReport(), config=config)
    save_clean_result("livre-1", _chapters()[:1], CleanReport(), config=config)
    text_dir = config.book_text_dir("livre-1")
    assert (text_dir / "chapitre_01.txt").exists()
    assert not (text_dir / "chapitre_02.txt").exists()


def test_chapter_file_name() -> None:
    assert chapter_file_name(1) == "chapitre_01.txt"
    assert chapter_file_name(12) == "chapitre_12.txt"
