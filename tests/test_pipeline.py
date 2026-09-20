"""Tests du pipeline complet (avec un moteur TTS factice)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from audiobook.db import open_database
from audiobook.pipeline import run
from audiobook.tts.base import TTSEngine


class FakeEngine(TTSEngine):
    """Moteur TTS déterministe pour les tests (sans Piper)."""

    name = "fake"
    sample_rate = 22050

    def __init__(self, seconds: float = 0.15) -> None:
        self.seconds = seconds
        self.calls: list[str] = []

    def synthesize(self, text: str, voice: str | None = None) -> bytes:
        frames = int(self.sample_rate * self.seconds)
        self.calls.append(text)
        return self.wav_bytes(b"\x01\x00" * frames, self.sample_rate)

    def list_voices(self) -> list[str]:
        return ["fake"]


needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None, reason="ffmpeg absent"
)


@needs_ffmpeg
def test_pipeline_produces_m4b(simple_pdf: Path) -> None:
    """Un PDF simple donne un M4B avec chapitres et tous les segments."""
    engine = FakeEngine()
    result = run(simple_pdf, engine=engine, cover=False)

    assert result.chapters == 3
    assert result.segments == len(engine.calls) > 0
    assert result.done == result.segments
    assert result.failed == 0
    assert result.duration > 0
    assert len(result.outputs) == 1
    output = result.outputs[0]
    assert output.path.exists()
    assert output.path.suffix == ".m4b"
    assert output.path.stat().st_size > 1000


@needs_ffmpeg
def test_pipeline_resume_does_not_regenerate(simple_pdf: Path) -> None:
    """Relancer ne régenère aucun segment."""
    first = FakeEngine()
    run(simple_pdf, engine=first)
    second = FakeEngine()
    result = run(simple_pdf, engine=second)

    assert second.calls == []
    assert result.done == result.segments
    assert result.failed == 0


@needs_ffmpeg
def test_pipeline_editing_one_paragraph_regenerates_one_segment(simple_pdf: Path) -> None:
    """Corriger un paragraphe du texte nettoyé ne régenère que son segment."""
    run(simple_pdf, engine=FakeEngine())
    with open_database(_db_path()) as database:
        book_id = database.list_books()[0].id
    chapters = Path(_db_path()).parent / "books" / book_id / "text" / "chapitre_01.txt"
    text = chapters.read_text(encoding="utf-8")
    assert "jardin" in text
    chapters.write_text(text.replace("jardin", "verger", 1), encoding="utf-8")

    engine = FakeEngine()
    result = run(simple_pdf, engine=engine, from_step="normalize")
    assert len(engine.calls) == 1
    assert "verger" in engine.calls[0]
    assert result.done == result.segments


@needs_ffmpeg
def test_pipeline_mp3_output(simple_pdf: Path) -> None:
    """La sortie MP3 produit un fichier par chapitre."""
    engine = FakeEngine()
    result = run(simple_pdf, engine=engine, output_format="mp3", from_step="extract")
    assert len(result.outputs) == result.chapters
    assert all(output.path.suffix == ".mp3" for output in result.outputs)
    assert all(output.path.exists() for output in result.outputs)


@needs_ffmpeg
def test_pipeline_marks_failed_segments(simple_pdf: Path) -> None:
    """Un segment en échec est marqué sans interrompre le livre."""

    class FlakyEngine(FakeEngine):
        """Échoue trois fois (toutes les tentatives) pour le deuxième segment."""

        def __init__(self) -> None:
            super().__init__()
            self.attempts = 0

        def synthesize(self, text: str, voice: str | None = None) -> bytes:
            self.attempts += 1
            if 3 < self.attempts <= 6:
                raise RuntimeError("panne simulée")
            return super().synthesize(text, voice)

    result = run(simple_pdf, engine=FlakyEngine())
    assert result.failed == 1
    assert result.done >= 1
    assert result.warnings


def _db_path() -> Path:
    from audiobook.config import get_config

    return get_config().db_path


def test_pipeline_requires_a_source() -> None:
    """Sans PDF ni identifiant, une erreur claire est levée."""
    from audiobook.errors import AudiobookError

    with pytest.raises(AudiobookError):
        run()


def test_pipeline_rejects_unknown_step(simple_pdf: Path) -> None:
    """Une étape inconnue est refusée."""
    with pytest.raises(ValueError):
        run(simple_pdf, from_step="inconnue")


def test_pipeline_from_step_uses_database(simple_pdf: Path) -> None:
    """Reprendre au TTS d'un livre inconnu échoue proprement."""
    from audiobook.errors import AudiobookError

    with pytest.raises(AudiobookError):
        run(book_id="inconnu", from_step="tts")


@needs_ffmpeg
def test_pipeline_reports_normalized_numbers(simple_pdf: Path) -> None:
    """Le rapport indique combien de nombres ont été convertis en lettres."""
    result = run(simple_pdf, engine=FakeEngine(), cover=False)
    assert result.numbers_normalized >= 3


@needs_ffmpeg
def test_pipeline_workers_with_other_engine_stays_sequential(simple_pdf: Path) -> None:
    """Un moteur non-Piper n'est jamais envoyé au pool de processus."""
    engine = FakeEngine()
    result = run(simple_pdf, engine=engine, cover=False, workers=4)
    assert result.done == result.segments == len(engine.calls)
