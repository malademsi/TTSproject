"""Base de données SQLite : état des livres, chapitres et segments.

La base permet la **reprise** : un segment dont le hash (texte + moteur + voix)
n'a pas changé et qui est marqué `done` n'est pas régénéré.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from audiobook.logging_utils import get_logger
from audiobook.models import (
    STATUS_DONE,
    STATUS_FAILED,
    STATUS_PENDING,
    Book,
    Chapter,
    Segment,
)

LOGGER = get_logger(__name__)

#: Version du schéma (pour les migrations futures).
SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE IF NOT EXISTS books (
    id          TEXT PRIMARY KEY,
    title       TEXT NOT NULL DEFAULT '',
    author      TEXT NOT NULL DEFAULT '',
    source_pdf  TEXT NOT NULL DEFAULT '',
    is_scanned  INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chapters (
    book_id     TEXT NOT NULL,
    number      INTEGER NOT NULL,
    title       TEXT NOT NULL DEFAULT '',
    start_page  INTEGER NOT NULL DEFAULT 0,
    end_page    INTEGER NOT NULL DEFAULT 0,
    excluded    INTEGER NOT NULL DEFAULT 0,
    text_hash   TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (book_id, number)
);

CREATE TABLE IF NOT EXISTS segments (
    book_id         TEXT NOT NULL,
    chapter_number  INTEGER NOT NULL,
    idx             INTEGER NOT NULL,
    text            TEXT NOT NULL,
    text_hash       TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending',
    audio_path      TEXT NOT NULL DEFAULT '',
    error           TEXT NOT NULL DEFAULT '',
    attempts        INTEGER NOT NULL DEFAULT 0,
    engine          TEXT NOT NULL DEFAULT '',
    voice           TEXT NOT NULL DEFAULT '',
    starts_paragraph INTEGER NOT NULL DEFAULT 0,
    duration        REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (book_id, chapter_number, idx)
);

CREATE INDEX IF NOT EXISTS idx_segments_status ON segments (book_id, status);
CREATE INDEX IF NOT EXISTS idx_chapters_book ON chapters (book_id, number);
"""


def _now() -> str:
    """Horodatage ISO UTC."""
    return datetime.now(UTC).isoformat(timespec="seconds")


class Database:
    """Base SQLite de l'application."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.path)
        self._connection.row_factory = sqlite3.Row
        self._connection.executescript(_SCHEMA)
        self._connection.commit()

    def close(self) -> None:
        """Ferme la connexion."""
        self._connection.close()

    def __enter__(self) -> Database:
        """Usage contextuel."""
        return self

    def __exit__(self, *exc: object) -> None:
        """Ferme la connexion en sortie."""
        self.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Transaction (commit / rollback)."""
        try:
            yield self._connection
        except Exception:
            self._connection.rollback()
            raise
        self._connection.commit()

    # --------------------------------------------------------------- livres

    def upsert_book(self, book: Book) -> None:
        """Crée ou met à jour un livre."""
        now = _now()
        with self.transaction() as connection:
            connection.execute(
                """
                INSERT INTO books (id, title, author, source_pdf, is_scanned, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title = excluded.title,
                    author = excluded.author,
                    source_pdf = excluded.source_pdf,
                    is_scanned = excluded.is_scanned,
                    updated_at = excluded.updated_at
                """,
                (
                    book.id,
                    book.title,
                    book.author,
                    book.source_pdf,
                    int(book.is_scanned),
                    now,
                    now,
                ),
            )

    def get_book(self, book_id: str) -> Book | None:
        """Lit un livre."""
        row = self._connection.execute(
            "SELECT * FROM books WHERE id = ?", (book_id,)
        ).fetchone()
        if row is None:
            return None
        return Book(
            id=row["id"],
            title=row["title"],
            author=row["author"],
            source_pdf=row["source_pdf"],
            is_scanned=bool(row["is_scanned"]),
        )

    def list_books(self) -> list[Book]:
        """Liste les livres connus."""
        rows = self._connection.execute("SELECT * FROM books ORDER BY updated_at DESC").fetchall()
        return [
            Book(
                id=row["id"],
                title=row["title"],
                author=row["author"],
                source_pdf=row["source_pdf"],
                is_scanned=bool(row["is_scanned"]),
            )
            for row in rows
        ]

    # ------------------------------------------------------------ chapitres

    def upsert_chapter(self, book_id: str, chapter: Chapter, text_hash: str = "") -> None:
        """Crée ou met à jour un chapitre."""
        with self.transaction() as connection:
            connection.execute(
                """
                INSERT INTO chapters (book_id, number, title, start_page, end_page, excluded, text_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(book_id, number) DO UPDATE SET
                    title = excluded.title,
                    start_page = excluded.start_page,
                    end_page = excluded.end_page,
                    excluded = excluded.excluded,
                    text_hash = excluded.text_hash
                """,
                (
                    book_id,
                    chapter.number,
                    chapter.title,
                    chapter.start_page,
                    chapter.end_page,
                    int(chapter.excluded),
                    text_hash,
                ),
            )

    def get_chapters(self, book_id: str) -> list[Chapter]:
        """Liste les chapitres d'un livre."""
        rows = self._connection.execute(
            "SELECT * FROM chapters WHERE book_id = ? ORDER BY number", (book_id,)
        ).fetchall()
        return [
            Chapter(
                number=row["number"],
                title=row["title"],
                start_page=row["start_page"],
                end_page=row["end_page"],
                excluded=bool(row["excluded"]),
            )
            for row in rows
        ]

    def delete_chapters(self, book_id: str) -> None:
        """Supprime les chapitres d'un livre (nouvelle segmentation)."""
        with self.transaction() as connection:
            connection.execute("DELETE FROM chapters WHERE book_id = ?", (book_id,))

    # ------------------------------------------------------------- segments

    def upsert_segment(self, book_id: str, segment: Segment, engine: str, voice: str) -> None:
        """Crée ou met à jour un segment."""
        with self.transaction() as connection:
            connection.execute(
                """
                INSERT INTO segments (
                    book_id, chapter_number, idx, text, text_hash, status, audio_path,
                    error, attempts, engine, voice, starts_paragraph, duration
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(book_id, chapter_number, idx) DO UPDATE SET
                    text = excluded.text,
                    text_hash = excluded.text_hash,
                    status = excluded.status,
                    audio_path = excluded.audio_path,
                    error = excluded.error,
                    attempts = excluded.attempts,
                    engine = excluded.engine,
                    voice = excluded.voice,
                    starts_paragraph = excluded.starts_paragraph,
                    duration = excluded.duration
                """,
                (
                    book_id,
                    segment.chapter_number,
                    segment.index,
                    segment.text,
                    segment.text_hash,
                    segment.status,
                    segment.audio_path,
                    segment.error,
                    segment.attempts,
                    engine,
                    voice,
                    int(segment.starts_paragraph),
                    segment.duration,
                ),
            )

    def get_segments(self, book_id: str, chapter_number: int | None = None) -> list[Segment]:
        """Liste les segments (d'un chapitre ou d'un livre)."""
        if chapter_number is None:
            rows = self._connection.execute(
                "SELECT * FROM segments WHERE book_id = ? ORDER BY chapter_number, idx",
                (book_id,),
            ).fetchall()
        else:
            rows = self._connection.execute(
                "SELECT * FROM segments WHERE book_id = ? AND chapter_number = ? ORDER BY idx",
                (book_id, chapter_number),
            ).fetchall()
        return [self._row_to_segment(row) for row in rows]

    def get_segment(self, book_id: str, chapter_number: int, index: int) -> Segment | None:
        """Lit un segment."""
        row = self._connection.execute(
            "SELECT * FROM segments WHERE book_id = ? AND chapter_number = ? AND idx = ?",
            (book_id, chapter_number, index),
        ).fetchone()
        if row is None:
            return None
        return self._row_to_segment(row)

    def delete_segments(self, book_id: str, chapter_number: int | None = None) -> None:
        """Supprime les segments (d'un chapitre ou d'un livre)."""
        with self.transaction() as connection:
            if chapter_number is None:
                connection.execute("DELETE FROM segments WHERE book_id = ?", (book_id,))
            else:
                connection.execute(
                    "DELETE FROM segments WHERE book_id = ? AND chapter_number = ?",
                    (book_id, chapter_number),
                )

    def delete_segment(self, book_id: str, chapter_number: int, index: int) -> None:
        """Supprime un segment (texte raccourci ou chapitre exclu)."""
        with self.transaction() as connection:
            connection.execute(
                "DELETE FROM segments WHERE book_id = ? AND chapter_number = ? AND idx = ?",
                (book_id, chapter_number, index),
            )

    def mark_segment_done(
        self,
        book_id: str,
        chapter_number: int,
        index: int,
        audio_path: str,
        duration: float = 0.0,
        attempts: int = 0,
    ) -> None:
        """Marque un segment comme synthétisé."""
        with self.transaction() as connection:
            connection.execute(
                """
                UPDATE segments SET status = ?, audio_path = ?, error = '', attempts = ?,
                    duration = ?
                WHERE book_id = ? AND chapter_number = ? AND idx = ?
                """,
                (
                    STATUS_DONE,
                    audio_path,
                    attempts,
                    duration,
                    book_id,
                    chapter_number,
                    index,
                ),
            )

    def mark_segment_failed(
        self, book_id: str, chapter_number: int, index: int, error: str, attempts: int = 0
    ) -> None:
        """Marque un segment en échec (le livre continue)."""
        with self.transaction() as connection:
            connection.execute(
                """
                UPDATE segments SET status = ?, error = ?, attempts = ?
                WHERE book_id = ? AND chapter_number = ? AND idx = ?
                """,
                (STATUS_FAILED, error, attempts, book_id, chapter_number, index),
            )

    def count_segments(self, book_id: str, status: str | None = None) -> dict[str, int]:
        """Compte les segments par statut."""
        if status is None:
            rows = self._connection.execute(
                "SELECT status, COUNT(*) AS total FROM segments WHERE book_id = ? GROUP BY status",
                (book_id,),
            ).fetchall()
        else:
            rows = self._connection.execute(
                "SELECT status, COUNT(*) AS total FROM segments WHERE book_id = ? AND status = ?",
                (book_id, status),
            ).fetchall()
        return {row["status"]: int(row["total"]) for row in rows}

    def summary(self, book_id: str) -> dict[str, Any]:
        """Résumé de l'état d'un livre."""
        counts = self.count_segments(book_id)
        total = sum(counts.values())
        return {
            "book_id": book_id,
            "segments": total,
            "done": counts.get(STATUS_DONE, 0),
            "pending": counts.get(STATUS_PENDING, 0),
            "failed": counts.get(STATUS_FAILED, 0),
        }

    @staticmethod
    def _row_to_segment(row: sqlite3.Row) -> Segment:
        """Convertit une ligne SQL en `Segment`."""
        return Segment(
            index=int(row["idx"]),
            chapter_number=int(row["chapter_number"]),
            text=str(row["text"]),
            status=str(row["status"]),
            audio_path=str(row["audio_path"]),
            text_hash=str(row["text_hash"]),
            error=str(row["error"]),
            attempts=int(row["attempts"]),
            starts_paragraph=bool(row["starts_paragraph"]),
            duration=float(row["duration"]),
        )


def open_database(path: Path) -> Database:
    """Ouvre (et crée au besoin) la base."""
    return Database(path)


def segments_ready(segments: Iterable[Segment]) -> Sequence[Segment]:
    """Ne garde que les segments prêts (status `done`)."""
    return [segment for segment in segments if segment.status == STATUS_DONE]
