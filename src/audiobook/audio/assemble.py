"""Assemblage des segments audio en chapitres.

Chaque chapitre est produit dans un WAV mono 22 050 Hz, avec de courts
silences : 1,5 s en début de chapitre, 700 ms entre paragraphes et 250 ms
entre deux segments d'un même paragraphe. Le volume est normalisé
(`loudnorm`, cible -18 LUFS) pour homogénéiser les chapitres.
"""

from __future__ import annotations

import io
import shutil
import subprocess
import tempfile
import wave
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from audiobook.errors import AudiobookError, MissingToolError
from audiobook.logging_utils import get_logger
from audiobook.models import Segment

LOGGER = get_logger(__name__)

#: Silences par défaut (millisecondes).
INTRO_SILENCE_MS = 1500
SENTENCE_SILENCE_MS = 250
PARAGRAPH_SILENCE_MS = 700

#: Fréquence d'échantillonnage de travail.
SAMPLE_RATE = 22050

#: Cible de normalisation (LUFS).
LOUDNESS_TARGET = -18.0


class AudioAssemblyError(AudiobookError):
    """Erreur pendant l'assemblage audio."""


@dataclass(slots=True)
class ChapterAudio:
    """Un chapitre assemblé."""

    number: int
    title: str
    path: Path
    start: float = 0.0
    end: float = 0.0

    @property
    def duration(self) -> float:
        """Durée du chapitre en secondes."""
        return max(0.0, self.end - self.start)


@dataclass(slots=True)
class AssembledBook:
    """Ensemble des chapitres assemblés."""

    chapters: list[ChapterAudio] = field(default_factory=list)
    total_duration: float = 0.0


def _require_ffmpeg() -> str:
    """Vérifie la présence de ffmpeg."""
    executable = shutil.which("ffmpeg")
    if executable is None:
        raise MissingToolError("ffmpeg", "Installez-le : sudo apt install ffmpeg")
    return executable


def ensure_ffmpeg() -> None:
    """Vérifie ffmpeg avant de lancer un long traitement."""
    _require_ffmpeg()


def _run(command: Sequence[str], description: str) -> None:
    """Exécute une commande ffmpeg et lève une erreur lisible en cas d'échec."""
    LOGGER.debug("ffmpeg : %s", " ".join(command))
    result = subprocess.run(command, capture_output=True, text=False)
    if result.returncode != 0:
        message = result.stderr.decode("utf-8", errors="replace").strip()
        tail = "\n".join(message.splitlines()[-8:])
        raise AudioAssemblyError(f"{description} : {tail or 'échec ffmpeg'}")


def silence_wav(
    duration_ms: int,
    *,
    sample_rate: int = SAMPLE_RATE,
    channels: int = 1,
    sample_width: int = 2,
) -> bytes:
    """Fabrique un WAV de silence de la durée demandée."""
    if duration_ms < 0:
        raise ValueError("La durée du silence doit être positive.")
    frames = round(sample_rate * duration_ms / 1000.0)
    payload = b"\x00" * (frames * channels * sample_width)
    return _wav_bytes(payload, sample_rate, channels, sample_width)


def _wav_bytes(payload: bytes, sample_rate: int, channels: int, sample_width: int) -> bytes:
    """Construit un WAV à partir d'un flux PCM brut."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(channels)
        wav_file.setsampwidth(sample_width)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(payload)
    return buffer.getvalue()


def wav_duration(path: Path) -> float:
    """Durée d'un fichier WAV en secondes."""
    with wave.open(str(path), "rb") as wav_file:
        frames = wav_file.getnframes()
        rate = wav_file.getframerate() or SAMPLE_RATE
    return frames / float(rate)


def _write_file(path: Path, data: bytes) -> Path:
    """Écrit un fichier binaire (et crée le dossier parent)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _concat_entry(path: Path) -> str:
    """Ligne du fichier de concaténation ffmpeg (apostrophes échappées)."""
    escaped = str(path).replace("'", "'\\''")
    return f"file '{escaped}'"


def _gap_ms(segment: Segment, previous: Segment | None) -> int:
    """Silence à insérer avant un segment."""
    if previous is None:
        return 0
    if segment.starts_paragraph:
        return PARAGRAPH_SILENCE_MS
    return SENTENCE_SILENCE_MS


def assemble_chapter(
    segments: Sequence[Segment],
    output_path: Path,
    *,
    intro_silence_ms: int = INTRO_SILENCE_MS,
    normalize: bool = True,
    sample_rate: int = SAMPLE_RATE,
) -> Path:
    """Assemble les segments d'un chapitre en un WAV normalisé."""
    ffmpeg = _require_ffmpeg()
    usable = [segment for segment in segments if segment.audio_path and Path(segment.audio_path).exists()]
    missing = len(segments) - len(usable)
    if missing:
        LOGGER.warning("%d segment(s) sans audio ignoré(s) dans le chapitre", missing)
    if not usable:
        raise AudioAssemblyError("Aucun segment audio disponible pour ce chapitre.")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="audiobook-assemble-") as tmp:
        tmp_dir = Path(tmp)
        intro_path = _write_file(
            tmp_dir / "intro.wav", silence_wav(intro_silence_ms, sample_rate=sample_rate)
        )
        sentence_path = _write_file(
            tmp_dir / "sentence.wav", silence_wav(SENTENCE_SILENCE_MS, sample_rate=sample_rate)
        )
        paragraph_path = _write_file(
            tmp_dir / "paragraph.wav", silence_wav(PARAGRAPH_SILENCE_MS, sample_rate=sample_rate)
        )

        entries: list[Path] = []
        if intro_silence_ms > 0:
            entries.append(intro_path)

        previous: Segment | None = None
        for segment in usable:
            if previous is not None:
                gap = _gap_ms(segment, previous)
                if gap > 0:
                    entries.append(paragraph_path if segment.starts_paragraph else sentence_path)
            entries.append(Path(segment.audio_path))
            previous = segment

        list_path = tmp_dir / "liste.txt"
        list_path.write_text("\n".join(_concat_entry(path) for path in entries) + "\n")

        command = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_path),
        ]
        if normalize:
            command += ["-af", f"loudnorm=I={LOUDNESS_TARGET}:TP=-1.5:LRA=11"]
        command += [
            "-ar",
            str(sample_rate),
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(output_path),
        ]
        _run(command, "Assemblage du chapitre")
    return output_path


def assemble_book(
    chapters: Sequence[tuple[int, str, Sequence[Segment]]],
    output_dir: Path,
    *,
    intro_silence_ms: int = INTRO_SILENCE_MS,
    normalize: bool = True,
) -> AssembledBook:
    """Assemble tous les chapitres d'un livre.

    `chapters` contient des triplets (numéro, titre, segments).
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    result = AssembledBook()
    cursor = 0.0

    for number, title, segments in chapters:
        ordered = sorted(segments, key=lambda segment: segment.index)
        if not ordered:
            LOGGER.warning("Chapitre %d vide, ignoré", number)
            continue
        target = output_dir / f"chapitre_{number:02d}.wav"
        assemble_chapter(
            ordered,
            target,
            intro_silence_ms=intro_silence_ms,
            normalize=normalize,
        )
        duration = wav_duration(target)
        chapter = ChapterAudio(
            number=number,
            title=title,
            path=target,
            start=cursor,
            end=cursor + duration,
        )
        result.chapters.append(chapter)
        cursor += duration

    result.total_duration = cursor
    return result
