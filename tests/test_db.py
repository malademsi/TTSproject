"""Tests de la base SQLite (livres, chapitres, segments)."""

from __future__ import annotations

from pathlib import Path

from audiobook.db import Database, open_database
from audiobook.models import STATUS_DONE, STATUS_FAILED, STATUS_PENDING, Book, Chapter, Segment


def _book() -> Book:
    return Book(id="livre-1234", title="Le Jardin", author="A. Auteur", source_pdf="/tmp/x.pdf")


def _segments() -> list[Segment]:
    return [
        Segment(index=0, chapter_number=1, text="Premier.", starts_paragraph=True),
        Segment(index=1, chapter_number=1, text="Second.", starts_paragraph=False),
        Segment(index=0, chapter_number=2, text="Autre.", starts_paragraph=True),
    ]


def test_book_roundtrip(tmp_path: Path) -> None:
    """Un livre est relu tel qu'il a été enregistré."""
    with Database(tmp_path / "db.sqlite3") as database:
        database.upsert_book(_book())
        assert database.get_book("livre-1234") == _book()
        assert [book.id for book in database.list_books()] == ["livre-1234"]


def test_book_upsert_is_idempotent(tmp_path: Path) -> None:
    """Réenregistrer un livre ne crée pas de doublon."""
    with Database(tmp_path / "db.sqlite3") as database:
        database.upsert_book(_book())
        database.upsert_book(_book())
        assert len(database.list_books()) == 1


def test_chapters_roundtrip(tmp_path: Path) -> None:
    """Les chapitres sont relus avec leurs métadonnées."""
    with Database(tmp_path / "db.sqlite3") as database:
        database.upsert_book(_book())
        chapter = Chapter(number=1, title="Chapitre I", start_page=1, end_page=4, paragraphs=["a"])
        database.upsert_chapter("livre-1234", chapter)
        chapters = database.get_chapters("livre-1234")
        assert len(chapters) == 1
        assert chapters[0].title == "Chapitre I"
        assert chapters[0].start_page == 1


def test_segments_roundtrip_and_summary(tmp_path: Path) -> None:
    """Les segments, leurs statuts et le résumé sont cohérents."""
    with Database(tmp_path / "db.sqlite3") as database:
        database.upsert_book(_book())
        for segment in _segments():
            database.upsert_segment("livre-1234", segment, "piper", "voix")
        database.mark_segment_done("livre-1234", 1, 0, "audio/0.wav", duration=1.5)
        database.mark_segment_failed("livre-1234", 1, 1, "erreur", attempts=3)

        segments = database.get_segments("livre-1234")
        assert [segment.status for segment in segments] == [
            STATUS_DONE,
            STATUS_FAILED,
            STATUS_PENDING,
        ]
        assert segments[0].duration == 1.5
        assert segments[1].attempts == 3
        assert database.summary("livre-1234") == {
            "book_id": "livre-1234",
            "segments": 3,
            "done": 1,
            "pending": 1,
            "failed": 1,
        }


def test_segment_upsert_preserves_position(tmp_path: Path) -> None:
    """Mettre à jour un segment ne le duplique pas."""
    with Database(tmp_path / "db.sqlite3") as database:
        database.upsert_book(_book())
        segment = _segments()[0]
        database.upsert_segment("livre-1234", segment, "piper", "voix")
        segment.text = "Premier modifié."
        database.upsert_segment("livre-1234", segment, "piper", "voix")
        stored = database.get_segments("livre-1234")
        assert len(stored) == 1
        assert stored[0].text == "Premier modifié."


def test_delete_segment_and_book_chapters(tmp_path: Path) -> None:
    """Suppression ciblée d'un segment et des chapitres."""
    with Database(tmp_path / "db.sqlite3") as database:
        database.upsert_book(_book())
        for segment in _segments():
            database.upsert_segment("livre-1234", segment, "piper", "voix")
        database.delete_segment("livre-1234", 1, 1)
        assert [segment.index for segment in database.get_segments("livre-1234", 1)] == [0]

        database.upsert_chapter("livre-1234", Chapter(number=1))
        database.delete_chapters("livre-1234")
        assert database.get_chapters("livre-1234") == []


def test_open_database_creates_file(tmp_path: Path) -> None:
    """La base et son dossier sont créés au besoin."""
    path = tmp_path / "sous" / "dossier" / "db.sqlite3"
    with open_database(path) as database:
        database.upsert_book(_book())
    assert path.exists()
