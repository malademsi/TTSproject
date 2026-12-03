"""Logique de l'interface (indépendante de Gradio, donc testable)."""

from __future__ import annotations

import hashlib
import shutil
from dataclasses import dataclass
from pathlib import Path

import yaml

from audiobook.clean.writer import chapter_file_name
from audiobook.config import Config, get_config
from audiobook.db import open_database
from audiobook.logging_utils import get_logger
from audiobook.models import Chapter
from audiobook.normalize import normalize
from audiobook.pipeline import STEP_ORDER, run
from audiobook.tts.piper_engine import PiperEngine

LOGGER = get_logger(__name__)

#: Dossier des PDF importés (copies stables, indépendantes des fichiers temporaires).
LIBRARY_DIR = "library"

#: Dossier des aperçus audio.
PREVIEW_DIR = "previews"

#: Bornes de vitesse proposées (1.0 = normal).
MIN_SPEED = 0.5
MAX_SPEED = 2.0


@dataclass(slots=True)
class BookSummary:
    """Livre affiché dans la bibliothèque."""

    book_id: str
    title: str
    author: str
    chapters: int
    duration: float = 0.0
    output: str = ""


def safe_name(name: str) -> str:
    """Nom de fichier sans caractère problématique."""
    keep = "-_.() "
    cleaned = "".join(char if char.isalnum() or char in keep else "_" for char in name)
    return cleaned.strip(" ._") or "livre.pdf"


def import_pdf(pdf_path: Path | str, config: Config | None = None) -> str:
    """Importe un PDF : copie stable, extraction et nettoyage.

    Renvoie l'identifiant du livre.
    """
    settings = config or get_config()
    settings.ensure_dirs()
    source = Path(pdf_path).expanduser().resolve()
    if not source.exists():
        raise FileNotFoundError(f"PDF introuvable : {source}")

    digest = hashlib.sha1(source.read_bytes()).hexdigest()[:8]
    library = settings.data_dir / LIBRARY_DIR
    library.mkdir(parents=True, exist_ok=True)
    target = library / f"{source.stem}-{digest}{source.suffix.lower() or '.pdf'}"
    if source != target:
        shutil.copy2(source, target)

    result = run(target, steps=["extract", "clean"], config=settings)
    LOGGER.info("Livre importé : %s (%s)", result.book_id, target.name)
    return result.book_id


def chapter_rows(book_id: str, config: Config | None = None) -> list[list[object]]:
    """Lignes du tableau des chapitres : numéro, titre, pages, exclu."""
    settings = config or get_config()
    with open_database(settings.db_path) as database:
        chapters = database.get_chapters(book_id)
    return [
        [
            chapter.number,
            chapter.title or f"Chapitre {chapter.number}",
            f"{chapter.start_page}–{chapter.end_page}",
            chapter.excluded,
        ]
        for chapter in chapters
    ]


def _chapter_path(config: Config, book_id: str, number: int, *, normalized: bool = False) -> Path:
    """Chemin du fichier texte d'un chapitre."""
    suffix = ".norm.txt" if normalized else ".txt"
    return config.book_text_dir(book_id) / f"chapitre_{number:02d}{suffix}"


def chapter_texts(
    book_id: str, number: int, config: Config | None = None
) -> tuple[str, str]:
    """Texte nettoyé et texte normalisé d'un chapitre (avant / après)."""
    settings = config or get_config()
    raw_path = _chapter_path(settings, book_id, number)
    if not raw_path.exists():
        return "", ""
    raw = raw_path.read_text(encoding="utf-8")
    norm_path = _chapter_path(settings, book_id, number, normalized=True)
    normalized = (
        norm_path.read_text(encoding="utf-8") if norm_path.exists() else normalize(raw)
    )
    return raw, normalized


def save_chapter_text(
    book_id: str,
    number: int,
    text: str,
    config: Config | None = None,
) -> str:
    """Enregistre le texte corrigé et renvoie sa normalisation.

    Le fichier `.txt` est la source de vérité : le prochain traitement ne
    régénérera que les segments dont le texte a changé.
    """
    settings = config or get_config()
    raw_path = _chapter_path(settings, book_id, number)
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(text, encoding="utf-8")

    paragraphs = [block.strip() for block in text.split("\n\n") if block.strip()]
    normalized = "\n\n".join(normalize(paragraph) for paragraph in paragraphs)
    _chapter_path(settings, book_id, number, normalized=True).write_text(
        normalized, encoding="utf-8"
    )

    with open_database(settings.db_path) as database:
        chapters = {chapter.number: chapter for chapter in database.get_chapters(book_id)}
        chapter = chapters.get(number) or Chapter(number=number)
        chapter.paragraphs = paragraphs
        database.upsert_chapter(book_id, chapter)
    LOGGER.info("Chapitre %d enregistré (%d paragraphe(s))", number, len(paragraphs))
    return normalized


def set_chapter_excluded(
    book_id: str, number: int, excluded: bool, config: Config | None = None
) -> None:
    """Exclut (ou réintègre) un chapitre de la production."""
    settings = config or get_config()
    with open_database(settings.db_path) as database:
        chapters = {chapter.number: chapter for chapter in database.get_chapters(book_id)}
        chapter = chapters.get(number)
        if chapter is None:
            raise ValueError(f"Chapitre inconnu : {number}")
        chapter.excluded = excluded
        database.upsert_chapter(book_id, chapter)
        if excluded:
            database.delete_segments(book_id, number)


def recap(book_id: str, config: Config | None = None) -> dict[str, int]:
    """État de la synthèse d'un livre."""
    settings = config or get_config()
    with open_database(settings.db_path) as database:
        return database.summary(book_id)


def failed_segments(book_id: str, config: Config | None = None) -> list[list[object]]:
    """Segments en échec (chapitre, index, erreur)."""
    settings = config or get_config()
    with open_database(settings.db_path) as database:
        segments = database.get_segments(book_id)
    return [
        [segment.chapter_number, segment.index, segment.error]
        for segment in segments
        if segment.status == "failed"
    ]


def list_library(config: Config | None = None) -> list[BookSummary]:
    """Livres déjà traités, avec leur fichier final s'il existe."""
    settings = config or get_config()
    with open_database(settings.db_path) as database:
        books = database.list_books()
    summaries: list[BookSummary] = []
    for book in books:
        outputs = sorted(settings.book_output_dir(book.id).glob(f"{book.id}.*"))
        summaries.append(
            BookSummary(
                book_id=book.id,
                title=book.title or book.id,
                author=book.author,
                chapters=len(database_chapters(book.id, settings)),
                output=str(outputs[0]) if outputs else "",
            )
        )
    return summaries


def database_chapters(book_id: str, config: Config) -> list[Chapter]:
    """Chapitres d'un livre (lecture base, fichier fermé immédiatement)."""
    with open_database(config.db_path) as database:
        return database.get_chapters(book_id)


def voices(config: Config | None = None) -> list[str]:
    """Voix proposées dans l'interface."""
    settings = config or get_config()
    return PiperEngine(voices_dir=settings.voices_dir).list_voices()


def preview_audio(
    book_id: str,
    number: int,
    voice: str,
    speed: float = 1.0,
    config: Config | None = None,
) -> Path:
    """Synthétise le premier paragraphe d'un chapitre (aperçu)."""
    settings = config or get_config()
    speed = max(MIN_SPEED, min(MAX_SPEED, float(speed)))
    _, normalized = chapter_texts(book_id, number, settings)
    paragraphs = [block for block in normalized.split("\n\n") if block.strip()]
    text = paragraphs[0] if paragraphs else ""
    if not text:
        raise ValueError("Chapitre vide : rien à lire.")

    engine = PiperEngine(
        voices_dir=settings.voices_dir,
        default_voice=voice,
        length_scale=1.0 / speed,
    )
    if not engine.is_voice_available(voice):
        raise ValueError(
            f"Voix « {voice} » absente. Téléchargez-la : "
            f"python -m audiobook download-voice {voice}"
        )
    preview_dir = settings.data_dir / PREVIEW_DIR
    preview_dir.mkdir(parents=True, exist_ok=True)
    target = preview_dir / f"{book_id}-{number:02d}-{voice}-{speed:.2f}.wav"
    engine.synthesize_to_file(text, target, voice)
    return target


def lexicon_entries(config: Config | None = None) -> list[list[str]]:
    """Entrées du lexique (mot, réécriture)."""
    settings = config or get_config()
    path = settings.lexicon_path
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        return []
    return [[str(source), str(target)] for source, target in data.items() if target is not None]


def save_lexicon_entries(
    entries: list[list[str]] | None, config: Config | None = None
) -> int:
    """Enregistre le lexique et renvoie le nombre d'entrées valides."""
    settings = config or get_config()
    data: dict[str, str] = {}
    for entry in entries or []:
        if not entry or len(entry) < 2:
            continue
        source = str(entry[0] or "").strip()
        target = str(entry[1] or "").strip()
        if source and target:
            data[source] = target
    settings.lexicon_path.parent.mkdir(parents=True, exist_ok=True)
    settings.lexicon_path.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return len(data)


def steps_since(step: str) -> list[str]:
    """Étapes du pipeline à partir de `step`."""
    return list(STEP_ORDER[STEP_ORDER.index(step) :])


def chapter_file(book_id: str, number: int) -> str:
    """Nom du fichier texte d'un chapitre (compatibilité)."""
    return chapter_file_name(number)
