"""Production des fichiers finaux : M4B avec chapitres et MP3 par chapitre."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from audiobook.audio.assemble import ChapterAudio, _concat_entry
from audiobook.errors import AudiobookError, MissingToolError
from audiobook.logging_utils import get_logger

LOGGER = get_logger(__name__)

#: Débit audio par défaut (suffisant pour la parole).
DEFAULT_BITRATE = "64k"

#: Fréquence d'échantillonnage de sortie.
SAMPLE_RATE = 22050


class M4BError(AudiobookError):
    """Erreur pendant la production du M4B."""


@dataclass(slots=True)
class AudioOutput:
    """Fichier final produit."""

    path: Path
    duration: float
    kind: str

    def __str__(self) -> str:
        """Affichage lisible."""
        return f"{self.path} ({self.kind}, {self.duration:.1f} s)"


def _require_ffmpeg() -> str:
    """Vérifie la présence de ffmpeg."""
    executable = shutil.which("ffmpeg")
    if executable is None:
        raise MissingToolError("ffmpeg", "Installez-le : sudo apt install ffmpeg")
    return executable


def _run(command: Sequence[str], description: str) -> None:
    """Exécute une commande ffmpeg avec un message d'erreur lisible."""
    LOGGER.debug("ffmpeg : %s", " ".join(command))
    result = subprocess.run(command, capture_output=True, text=False)
    if result.returncode != 0:
        message = result.stderr.decode("utf-8", errors="replace").strip()
        tail = "\n".join(message.splitlines()[-8:])
        raise M4BError(f"{description} : {tail or 'échec ffmpeg'}")


def escape_metadata(value: str) -> str:
    """Échappe une valeur pour un fichier ffmetadata."""
    return (
        value.replace("\\", "\\\\")
        .replace("=", "\\=")
        .replace(";", "\\;")
        .replace("#", "\\#")
        .replace("\n", "\\\n")
    )


def build_ffmetadata(
    chapters: Sequence[ChapterAudio],
    *,
    title: str = "",
    author: str = "",
    album: str = "",
    genre: str = "Audiobook",
    comment: str = "",
) -> str:
    """Construit le contenu d'un fichier ffmetadata (métadonnées + chapitres)."""
    lines = [";FFMETADATA1"]
    if title:
        lines.append(f"title={escape_metadata(title)}")
    if author:
        lines.append(f"artist={escape_metadata(author)}")
        lines.append(f"album_artist={escape_metadata(author)}")
    if album:
        lines.append(f"album={escape_metadata(album)}")
    if genre:
        lines.append(f"genre={escape_metadata(genre)}")
    if comment:
        lines.append(f"comment={escape_metadata(comment)}")
    for chapter in chapters:
        start_ms = round(chapter.start * 1000)
        end_ms = round(chapter.end * 1000)
        lines += [
            "[CHAPTER]",
            "TIMEBASE=1/1000",
            f"START={start_ms}",
            f"END={end_ms}",
            f"title={escape_metadata(chapter.title or f'Chapitre {chapter.number}')}",
        ]
    return "\n".join(lines) + "\n"


def extract_cover(pdf_path: Path, output_path: Path, *, page: int = 0, dpi: int = 150) -> Path | None:
    """Extrait la première page du PDF comme couverture JPEG."""
    try:
        import pymupdf
    except ImportError:  # pragma: no cover - dépendance du projet
        LOGGER.warning("PyMuPDF absent : pas de couverture.")
        return None
    try:
        document = pymupdf.open(pdf_path)
    except Exception as error:
        LOGGER.warning("Couverture impossible (%s) : %s", pdf_path, error)
        return None
    try:
        if document.page_count == 0:
            return None
        output_path.parent.mkdir(parents=True, exist_ok=True)
        pixmap = document[page].get_pixmap(dpi=dpi)
        pixmap.save(str(output_path), jpg_quality=88)
        return output_path
    except Exception as error:
        LOGGER.warning("Couverture impossible : %s", error)
        return None
    finally:
        document.close()


def build_m4b(
    chapters: Sequence[ChapterAudio],
    output_path: Path,
    *,
    title: str = "",
    author: str = "",
    cover: Path | None = None,
    bitrate: str = DEFAULT_BITRATE,
    sample_rate: int = SAMPLE_RATE,
) -> AudioOutput:
    """Produit un M4B (AAC mono) avec chapitres et métadonnées."""
    if not chapters:
        raise M4BError("Aucun chapitre à assembler.")
    ffmpeg = _require_ffmpeg()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="audiobook-m4b-") as tmp:
        tmp_dir = Path(tmp)
        list_path = tmp_dir / "liste.txt"
        list_path.write_text(
            "\n".join(_concat_entry(chapter.path) for chapter in chapters) + "\n"
        )
        metadata_path = tmp_dir / "meta.txt"
        metadata_path.write_text(
            build_ffmetadata(chapters, title=title or output_path.stem, author=author)
        )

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
        metadata_index = 1
        if cover is not None and Path(cover).exists():
            command += ["-i", str(cover)]
            metadata_index = 2
        command += ["-i", str(metadata_path)]

        command += ["-map", "0:a"]
        if cover is not None and Path(cover).exists():
            command += [
                "-map",
                f"{metadata_index - 1}:v",
                "-c:v",
                "copy",
                "-disposition:v",
                "attached_pic",
            ]
        command += [
            "-map_metadata",
            str(metadata_index),
            "-map_chapters",
            str(metadata_index),
            "-c:a",
            "aac",
            "-b:a",
            bitrate,
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            "-movflags",
            "+faststart",
            "-f",
            "mp4",
            str(output_path),
        ]
        _run(command, "Production du M4B")

    duration = max(chapter.end for chapter in chapters) if chapters else 0.0
    return AudioOutput(path=output_path, duration=duration, kind="m4b")


def build_mp3_chapters(
    chapters: Sequence[ChapterAudio],
    output_dir: Path,
    *,
    title: str = "",
    author: str = "",
    bitrate: str = "64k",
) -> list[AudioOutput]:
    """Produit un MP3 par chapitre."""
    ffmpeg = _require_ffmpeg()
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    outputs: list[AudioOutput] = []
    for chapter in chapters:
        target = output_dir / f"chapitre_{chapter.number:02d}.mp3"
        command = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(chapter.path),
            "-c:a",
            "libmp3lame",
            "-b:a",
            bitrate,
            "-ac",
            "1",
            "-metadata",
            f"title={chapter.title or f'Chapitre {chapter.number}'}",
            "-metadata",
            f"album={title or 'Livre audio'}",
            "-metadata",
            f"artist={author}" if author else "artist=Inconnu",
            "-metadata",
            f"track={chapter.number}",
            str(target),
        ]
        _run(command, f"Production du MP3 du chapitre {chapter.number}")
        outputs.append(
            AudioOutput(path=target, duration=chapter.duration, kind="mp3")
        )
    return outputs
