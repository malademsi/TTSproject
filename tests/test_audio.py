"""Tests de l'assemblage audio et de la production M4B (ffmpeg)."""

from __future__ import annotations

import shutil
import subprocess
import wave
from pathlib import Path

import pytest

from audiobook.audio.assemble import (
    PARAGRAPH_SILENCE_MS,
    SENTENCE_SILENCE_MS,
    assemble_chapter,
    silence_wav,
    wav_duration,
)
from audiobook.audio.m4b import (
    build_ffmetadata,
    build_m4b,
    escape_metadata,
    extract_cover,
)
from audiobook.models import Segment

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None, reason="ffmpeg absent"
)


def _tone(path: Path, seconds: float = 0.2, sample_rate: int = 22050) -> Path:
    """Écrit un WAV de test (sinusoïde douce)."""
    import math
    import struct

    frames = int(sample_rate * seconds)
    payload = b"".join(
        struct.pack("<h", int(2000 * math.sin(2 * math.pi * 220 * index / sample_rate)))
        for index in range(frames)
    )
    buffer = path.open("wb")
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(payload)
    return path


def _segment(index: int, path: Path, *, starts_paragraph: bool) -> Segment:
    return Segment(
        index=index,
        chapter_number=1,
        text="Test.",
        audio_path=str(path),
        starts_paragraph=starts_paragraph,
    )


def test_silence_has_expected_duration(tmp_path: Path) -> None:
    """Le silence a la durée demandée."""
    path = tmp_path / "silence.wav"
    path.write_bytes(silence_wav(700))
    assert wav_duration(path) == pytest.approx(0.7, abs=0.001)


def test_metadata_escapes_special_characters() -> None:
    """Les caractères spéciaux sont échappés pour ffmetadata."""
    assert escape_metadata("a=b;c#d\\e") == "a\\=b\\;c\\#d\\\\e"


def test_metadata_contains_chapters() -> None:
    """Le fichier ffmetadata contient les bornes et titres des chapitres."""
    from audiobook.audio.assemble import ChapterAudio

    chapters = [
        ChapterAudio(number=1, title="Chapitre I", path=Path("a.wav"), start=0.0, end=12.5),
        ChapterAudio(number=2, title="Chapitre II", path=Path("b.wav"), start=12.5, end=30.0),
    ]
    content = build_ffmetadata(chapters, title="Livre", author="Auteur")
    assert ";FFMETADATA1" in content
    assert "title=Livre" in content
    assert "artist=Auteur" in content
    assert content.count("[CHAPTER]") == 2
    assert "START=0" in content
    assert "END=12500" in content
    assert "title=Chapitre II" in content


def test_assemble_chapter_inserts_silences(tmp_path: Path) -> None:
    """Les segments sont séparés par les silences prévus."""
    first = _tone(tmp_path / "un.wav")
    second = _tone(tmp_path / "deux.wav")
    segments = [
        _segment(0, first, starts_paragraph=True),
        _segment(1, second, starts_paragraph=False),
        _segment(2, second, starts_paragraph=True),
    ]
    output = assemble_chapter(
        segments, tmp_path / "chapitre.wav", intro_silence_ms=500, normalize=False
    )
    # 0,5 s + 0,2 + 0,25 + 0,2 + 0,7 + 0,2
    expected = 0.5 + 0.2 * 3 + (SENTENCE_SILENCE_MS + PARAGRAPH_SILENCE_MS) / 1000
    assert wav_duration(output) == pytest.approx(expected, abs=0.05)


def test_assemble_chapter_without_segments(tmp_path: Path) -> None:
    """Un chapitre sans audio est refusé clairement."""
    from audiobook.audio.assemble import AudioAssemblyError

    with pytest.raises(AudioAssemblyError):
        assemble_chapter([], tmp_path / "vide.wav")


@pytest.mark.skipif(shutil.which("ffprobe") is None, reason="ffprobe absent")
def test_m4b_has_chapters(tmp_path: Path) -> None:
    """Le M4B produit contient les chapitres attendus."""
    from audiobook.audio.assemble import ChapterAudio

    first = _tone(tmp_path / "un.wav", 0.3)
    second = _tone(tmp_path / "deux.wav", 0.3)
    chapters = [
        ChapterAudio(number=1, title="Chapitre I", path=first, start=0.0, end=0.3),
        ChapterAudio(number=2, title="Chapitre II", path=second, start=0.3, end=0.6),
    ]
    output = tmp_path / "livre.m4b"
    result = build_m4b(chapters, output, title="Mon livre", author="Auteur")
    assert result.path.exists() and result.path.stat().st_size > 1000

    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "chapter=start_time:chapter_tags=title",
            "-of",
            "default=noprint_wrappers=1",
            str(output),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert probe.returncode == 0
    assert probe.stdout.count("TAG:title=") == 2
    assert "Chapitre II" in probe.stdout


def test_extract_cover(simple_pdf: Path, tmp_path: Path) -> None:
    """La couverture est extraite de la première page du PDF."""
    cover = extract_cover(simple_pdf, tmp_path / "cover.jpg")
    assert cover is not None
    assert cover.exists() and cover.stat().st_size > 500
