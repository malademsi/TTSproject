"""Pipeline complet : extraction → nettoyage → normalisation → TTS → assemblage.

Chaque étape est **reprenable** : les segments déjà synthétisés (même texte,
même moteur, même voix) ne sont pas régénérés. Corriger un paragraphe ne
régénère donc que les segments concernés.

Exemple :

    from audiobook.pipeline import run
    result = run("livre.pdf", progress=lambda etape, pct, msg: print(etape, pct, msg))
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from audiobook.audio.assemble import AssembledBook, assemble_book, wav_duration
from audiobook.audio.m4b import AudioOutput, build_m4b, build_mp3_chapters, extract_cover
from audiobook.clean.writer import chapter_file_name, save_clean_result
from audiobook.config import Config, book_id_for, get_config
from audiobook.db import Database, open_database
from audiobook.errors import AudiobookError, MissingToolError
from audiobook.extract.loader import ExtractedBook, extract_book
from audiobook.logging_utils import get_logger
from audiobook.models import STATUS_DONE, STATUS_FAILED, Book, Chapter, Segment
from audiobook.normalize import count_number_tokens, normalize
from audiobook.tts.base import TTSEngine
from audiobook.tts.piper_engine import PiperEngine
from audiobook.tts.segmenter import segment_chapter_detailed

LOGGER = get_logger(__name__)

#: Ordre des étapes du pipeline.
STEP_ORDER: tuple[str, ...] = ("extract", "clean", "normalize", "tts", "assemble", "m4b")

#: Poids relatif de chaque étape (pour la progression globale).
_STEP_WEIGHTS: dict[str, int] = {
    "extract": 10,
    "clean": 15,
    "normalize": 5,
    "tts": 55,
    "assemble": 10,
    "m4b": 5,
}

#: Signature du rappel de progression : (étape, pourcentage global, message).
ProgressCallback = Callable[[str, float, str], None]

@dataclass(slots=True)
class PipelineResult:
    """Résultat d'une exécution du pipeline."""

    book_id: str
    chapters: int = 0
    segments: int = 0
    done: int = 0
    failed: int = 0
    outputs: list[AudioOutput] = field(default_factory=list)
    assembled: AssembledBook | None = None
    numbers_normalized: int = 0
    elapsed: float = 0.0
    warnings: list[str] = field(default_factory=list)

    @property
    def duration(self) -> float:
        """Durée totale de l'audio produit (secondes)."""
        return self.assembled.total_duration if self.assembled else 0.0


def _step_base(step: str) -> float:
    """Pourcentage global au début d'une étape."""
    total = sum(_STEP_WEIGHTS.values())
    before = sum(weight for name, weight in _STEP_WEIGHTS.items() if name != step and _before(name, step))
    return 100.0 * before / total


def _before(name: str, step: str) -> bool:
    """`name` précède-t-il `step` dans le pipeline ?"""
    try:
        return STEP_ORDER.index(name) < STEP_ORDER.index(step)
    except ValueError:
        return False


class _Reporter:
    """Diffuse la progression globale (0–100 %)."""

    def __init__(self, callback: ProgressCallback | None) -> None:
        self.callback = callback

    def step(self, name: str, fraction: float, message: str = "") -> None:
        """Signale l'avancement dans une étape (fraction 0–1)."""
        if self.callback is None:
            return
        fraction = max(0.0, min(1.0, fraction))
        base = _step_base(name)
        weight = 100.0 * _STEP_WEIGHTS[name] / sum(_STEP_WEIGHTS.values())
        percent = min(100.0, base + weight * fraction)
        try:
            self.callback(name, percent, message)
        except Exception:
            LOGGER.debug("Rappel de progression en échec", exc_info=True)


def run(
    pdf_path: Path | str | None = None,
    *,
    book_id: str | None = None,
    from_step: str = "extract",
    steps: Sequence[str] | None = None,
    voice: str | None = None,
    progress: ProgressCallback | None = None,
    config: Config | None = None,
    output_format: str = "m4b",
    cover: bool = True,
    footnote_mode: str = "ignore",
    excluded_pages: set[int] | None = None,
    engine: TTSEngine | None = None,
    workers: int | None = None,
) -> PipelineResult:
    """Exécute le pipeline pour un PDF (ou un livre déjà connu).

    `from_step` relance à partir d'une étape (`extract`, `clean`, `normalize`,
    `tts`, `assemble`, `m4b`). Les étapes antérieures à `tts` sont toujours
    recalculées lorsqu'elles sont sélectionnées (elles sont rapides) ; pour
    reprendre uniquement la synthèse, utiliser `from_step="tts"`.
    """
    started = time.monotonic()
    settings = config or get_config()
    settings.ensure_dirs()
    result = PipelineResult(book_id=book_id or "")
    reporter = _Reporter(progress)

    if steps is None:
        if from_step not in STEP_ORDER:
            raise ValueError(
                f"Étape inconnue : {from_step!r} (attendu : {', '.join(STEP_ORDER)})"
            )
        selected = list(STEP_ORDER[STEP_ORDER.index(from_step) :])
    else:
        unknown = [step for step in steps if step not in STEP_ORDER]
        if unknown:
            raise ValueError(f"Étape(s) inconnue(s) : {', '.join(unknown)}")
        selected = list(steps)

    tts_engine: TTSEngine = engine or PiperEngine(
        voices_dir=settings.voices_dir, default_voice=voice or settings.default_voice
    )

    if any(step in selected for step in ("assemble", "m4b")):
        from audiobook.audio.assemble import ensure_ffmpeg

        ensure_ffmpeg()
    if "tts" in selected and engine is None:
        from audiobook.tts.piper_engine import piper_available

        if not piper_available():
            raise MissingToolError(
                "piper-tts", "Installation : pip install -e '.[tts]'"
            )

    database = open_database(settings.db_path)
    try:
        resolved = _resolve_source(pdf_path, book_id, database)
        result.book_id = book_id or book_id_for(resolved)
        book_id = result.book_id

        chapters: list[Chapter] | None = None
        extracted: ExtractedBook | None = None

        if "extract" in selected or "clean" in selected:
            reporter.step("extract", 0.0, "Extraction du PDF")
            extracted = extract_book(resolved, settings.book_dir(book_id), book_id=book_id)
            if "extract" in selected:
                _write_extracted(extracted, settings.book_dir(book_id) / "extracted.json")
                database.upsert_book(
                    _book_from_extracted(extracted)
                )
            reporter.step("extract", 1.0, f"{len(extracted.pages)} page(s) extraites")

        if "clean" in selected:
            from audiobook.clean import clean_document

            assert extracted is not None
            reporter.step("clean", 0.0, "Nettoyage du texte")
            cleaned = clean_document(
                extracted.pages,
                toc=extracted.toc,
                footnote_mode=footnote_mode,
                excluded_pages=excluded_pages or set(),
            )
            chapters = cleaned.chapters
            save_clean_result(
                book_id,
                chapters,
                cleaned.report,
                title=extracted.title,
                author=extracted.author,
                source_pdf=str(extracted.pdf_path),
                metadata=extracted.metadata,
                config=settings,
            )
            database.upsert_book(_book_from_extracted(extracted))
            database.delete_chapters(book_id)
            for chapter in chapters:
                database.upsert_chapter(book_id, chapter)
            result.warnings.extend(cleaned.report.warnings)
            reporter.step("clean", 1.0, f"{len(chapters)} chapitre(s)")

        if chapters is None and any(
            step in selected for step in ("normalize", "tts", "assemble", "m4b")
        ):
            chapters = _load_chapters(settings, book_id, database)

        prepared: list[Segment] = []
        active_voice = voice or settings.default_voice
        if "normalize" in selected:
            reporter.step("normalize", 0.0, "Normalisation française")
            chapters, converted = _normalize_chapters(settings, book_id, chapters or [])
            result.numbers_normalized += converted
            prepared = _prepare_segments(
                settings,
                book_id,
                chapters,
                database,
                voice=active_voice,
                engine_name=tts_engine.name,
                reporter=reporter,
            )
            reporter.step("normalize", 1.0, "Texte normalisé")

        if "tts" in selected:
            if not prepared:
                prepared = _prepare_segments(
                    settings,
                    book_id,
                    chapters or [],
                    database,
                    voice=active_voice,
                    engine_name=tts_engine.name,
                    reporter=None,
                )
            _synthesize(
                settings,
                book_id,
                prepared,
                database,
                voice=active_voice,
                engine=tts_engine,
                reporter=reporter,
                result=result,
                workers=workers if workers is not None else settings.tts_workers,
            )

        assembled: AssembledBook | None = None
        if "assemble" in selected or "m4b" in selected:
            reporter.step("assemble", 0.0, "Assemblage des chapitres")
            assembled = _assemble(settings, book_id, database, result)
            result.assembled = assembled
            reporter.step("assemble", 1.0, f"{len(assembled.chapters)} chapitre(s) audio")

        if "m4b" in selected:
            reporter.step("m4b", 0.0, "Production du fichier final")
            assert assembled is not None
            outputs = _produce_outputs(
                settings,
                book_id,
                database,
                assembled,
                output_format=output_format,
                cover=cover,
            )
            result.outputs = outputs
            reporter.step("m4b", 1.0, "Fichier final prêt")

        summary = database.summary(book_id)
        result.segments = summary["segments"]
        result.done = summary["done"]
        result.failed = summary["failed"]
        result.chapters = len(assembled.chapters) if assembled else len(chapters or [])
        if result.failed:
            result.warnings.append(f"{result.failed} segment(s) en échec.")
    finally:
        database.close()

    result.elapsed = time.monotonic() - started
    return result


def _resolve_source(
    pdf_path: Path | str | None, book_id: str | None, database: Database
) -> Path:
    """Retrouve le PDF source (argument ou base de données)."""
    if pdf_path is not None:
        path = Path(pdf_path).expanduser().resolve()
        if not path.exists():
            raise AudiobookError(f"PDF introuvable : {path}")
        return path
    if book_id:
        book = database.get_book(book_id)
        if book and book.source_pdf:
            path = Path(book.source_pdf).expanduser().resolve()
            if path.exists():
                return path
        raise AudiobookError(
            f"Livre « {book_id} » introuvable ou PDF source déplacé : indiquez le PDF."
        )
    raise AudiobookError("Indiquez un PDF ou un identifiant de livre.")


def _book_from_extracted(extracted: ExtractedBook) -> Book:
    """Construit un `Book` minimal depuis l'extraction."""
    return Book(
        id=extracted.book_id,
        title=extracted.title,
        author=extracted.author,
        source_pdf=str(extracted.pdf_path),
        is_scanned=extracted.is_scanned,
        metadata=extracted.metadata,
    )


def _write_extracted(extracted: ExtractedBook, path: Path) -> None:
    """Écrit le JSON d'extraction (pages + blocs)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "book_id": extracted.book_id,
        "title": extracted.title,
        "author": extracted.author,
        "source_pdf": str(extracted.pdf_path),
        "text_pdf": str(extracted.text_pdf),
        "is_scanned": extracted.is_scanned,
        "metadata": extracted.metadata,
        "pages": [page.to_dict() for page in extracted.pages],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _load_chapters(config: Config, book_id: str, database: Database) -> list[Chapter]:
    """Recharge les chapitres (base + fichiers texte) pour reprendre plus loin."""
    chapters = database.get_chapters(book_id)
    if not chapters:
        raise AudiobookError(
            "Aucun chapitre connu : lancez d'abord le nettoyage "
            "(python -m audiobook clean <pdf> ou from_step='clean')."
        )
    for chapter in chapters:
        path = config.book_text_dir(book_id) / chapter_file_name(chapter.number)
        if path.exists():
            chapter.paragraphs = [
                block.strip()
                for block in path.read_text(encoding="utf-8").split("\n\n")
                if block.strip()
            ]
    return chapters


def _normalize_chapters(
    config: Config, book_id: str, chapters: Sequence[Chapter]
) -> tuple[list[Chapter], int]:
    """Normalise chaque paragraphe et écrit le texte normalisé pour relecture.

    Renvoie aussi le nombre de groupes de chiffres convertis en toutes lettres.
    """
    text_dir = config.book_text_dir(book_id)
    text_dir.mkdir(parents=True, exist_ok=True)
    normalized: list[Chapter] = []
    converted = 0
    for chapter in chapters:
        if chapter.excluded:
            normalized.append(chapter)
            continue
        paragraphs = [normalize(paragraph) for paragraph in chapter.paragraphs]
        converted += max(
            0,
            count_number_tokens(chapter.text)
            - count_number_tokens("\n\n".join(paragraphs)),
        )
        chapter = Chapter(
            number=chapter.number,
            title=chapter.title,
            start_page=chapter.start_page,
            end_page=chapter.end_page,
            paragraphs=paragraphs,
            source=chapter.source,
            excluded=chapter.excluded,
            excluded_reason=chapter.excluded_reason,
        )
        target = text_dir / f"chapitre_{chapter.number:02d}.norm.txt"
        target.write_text(chapter.text, encoding="utf-8")
        normalized.append(chapter)
    return normalized, converted


def _segment_audio_path(config: Config, book_id: str, chapter: int, index: int) -> Path:
    """Chemin du WAV d'un segment."""
    return config.book_segments_dir(book_id) / f"chap{chapter:02d}_{index:04d}.wav"


def _prepare_segments(
    config: Config,
    book_id: str,
    chapters: Sequence[Chapter],
    database: Database,
    *,
    voice: str,
    engine_name: str = "piper",
    reporter: _Reporter | None = None,
) -> list[Segment]:
    """Crée / met à jour les segments et conserve ceux déjà synthétisés."""
    segments_dir = config.book_segments_dir(book_id)
    segments_dir.mkdir(parents=True, exist_ok=True)

    prepared: list[Segment] = []
    for position, chapter in enumerate(chapters):
        if chapter.excluded:
            database.delete_segments(book_id, chapter.number)
            continue
        details = segment_chapter_detailed(chapter)
        existing = {segment.index: segment for segment in database.get_segments(book_id, chapter.number)}
        kept = set()
        for index, detail in enumerate(details):
            segment = Segment(
                index=index,
                chapter_number=chapter.number,
                text=detail.text,
                starts_paragraph=detail.starts_paragraph,
            )
            segment.text_hash = segment.compute_hash(engine_name, voice)
            previous = existing.get(index)
            audio_path = _segment_audio_path(config, book_id, chapter.number, index)
            if (
                previous is not None
                and previous.text_hash == segment.text_hash
                and previous.status == STATUS_DONE
                and Path(previous.audio_path or audio_path).exists()
            ):
                segment.status = previous.status
                segment.audio_path = previous.audio_path or str(audio_path)
                segment.attempts = previous.attempts
                segment.duration = previous.duration
            database.upsert_segment(book_id, segment, engine_name, voice)
            kept.add(index)
            prepared.append(segment)
        for index in existing.keys() - kept:
            database.delete_segment(book_id, chapter.number, index)
        if reporter is not None:
            reporter.step(
                "normalize",
                0.5 + 0.5 * (position + 1) / max(1, len(chapters)),
                f"Chapitre {chapter.number} : {len(details)} segment(s)",
            )
    return prepared


def _synthesize(
    config: Config,
    book_id: str,
    prepared: Sequence[Segment],
    database: Database,
    *,
    voice: str,
    engine: TTSEngine,
    reporter: _Reporter,
    result: PipelineResult,
    workers: int = 1,
) -> None:
    """Synthétise les segments non encore produits."""
    if isinstance(engine, PiperEngine) and not engine.is_voice_available(voice):
        raise AudiobookError(
            f"Voix « {voice} » absente de {config.voices_dir}. "
            f"Téléchargement : python -m audiobook download-voice {voice}"
        )

    todo = [
        segment
        for segment in prepared
        if not (
            segment.status == STATUS_DONE
            and segment.audio_path
            and Path(segment.audio_path).exists()
        )
    ]
    total = len(todo)
    LOGGER.info(
        "Synthèse : %d segment(s) à produire, %d déjà prêt(s)",
        total,
        len(prepared) - total,
    )
    if total >= 8 and workers > 1 and isinstance(engine, PiperEngine):
        LOGGER.info("Synthèse parallèle : %d processus", workers)
        _synthesize_parallel(
            config,
            book_id,
            todo,
            database,
            voice=voice,
            engine=engine,
            reporter=reporter,
            workers=workers,
        )
        return
    for position, segment in enumerate(todo):
        target = _segment_audio_path(config, book_id, segment.chapter_number, segment.index)
        try:
            data = engine.synthesize_with_retries(segment.text, voice)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            duration = wav_duration(target)
            database.mark_segment_done(
                book_id,
                segment.chapter_number,
                segment.index,
                str(target),
                duration=duration,
            )
            segment.status = STATUS_DONE
            segment.audio_path = str(target)
        except Exception as error:
            LOGGER.warning(
                "Segment %d.%d en échec : %s",
                segment.chapter_number,
                segment.index,
                error,
            )
            database.mark_segment_failed(
                book_id, segment.chapter_number, segment.index, str(error)
            )
            segment.status = STATUS_FAILED
            segment.error = str(error)
        reporter.step(
            "tts",
            (position + 1) / max(1, total),
            f"Segment {position + 1}/{total}",
        )
    if not todo:
        reporter.step("tts", 1.0, "Segments déjà synthétisés")


def _synthesize_parallel(
    config: Config,
    book_id: str,
    todo: Sequence[Segment],
    database: Database,
    *,
    voice: str,
    engine: PiperEngine,
    reporter: _Reporter,
    workers: int,
) -> None:
    """Synthétise les segments dans un pool de processus."""
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor, as_completed

    from audiobook.tts.parallel import init_worker, synthesize_task

    tasks = [
        (
            segment.text,
            voice,
            str(_segment_audio_path(config, book_id, segment.chapter_number, segment.index)),
        )
        for segment in todo
    ]
    context = multiprocessing.get_context("spawn")
    total = len(todo)
    with ProcessPoolExecutor(
        max_workers=max(2, workers),
        mp_context=context,
        initializer=init_worker,
        initargs=(str(config.voices_dir), voice, engine.length_scale),
    ) as pool:
        futures = {
            pool.submit(synthesize_task, task): segment
            for task, segment in zip(tasks, todo, strict=True)
        }
        for position, future in enumerate(as_completed(futures)):
            segment = futures[future]
            try:
                output_path, error = future.result(timeout=600)
            except Exception as exc:
                output_path = tasks[position][2]
                error = str(exc)
            if error:
                LOGGER.warning(
                    "Segment %d.%d en échec : %s",
                    segment.chapter_number,
                    segment.index,
                    error,
                )
                database.mark_segment_failed(
                    book_id, segment.chapter_number, segment.index, error
                )
            else:
                path = Path(output_path)
                try:
                    duration = wav_duration(path)
                except Exception:
                    duration = 0.0
                database.mark_segment_done(
                    book_id,
                    segment.chapter_number,
                    segment.index,
                    str(path),
                    duration=duration,
                )
            reporter.step(
                "tts",
                (position + 1) / max(1, total),
                f"Segment {position + 1}/{total}",
            )


def _assemble(
    config: Config,
    book_id: str,
    database: Database,
    result: PipelineResult,
) -> AssembledBook:
    """Assemble les chapitres à partir des segments prêts."""
    chapters = database.get_chapters(book_id)
    payload: list[tuple[int, str, list[Segment]]] = []
    for chapter in chapters:
        if chapter.excluded:
            continue
        segments = database.get_segments(book_id, chapter.number)
        done = [segment for segment in segments if segment.status == STATUS_DONE]
        if len(done) < len(segments):
            result.warnings.append(
                f"Chapitre {chapter.number} : {len(segments) - len(done)} segment(s) manquant(s)."
            )
        payload.append((chapter.number, chapter.title, done))
    assembled = assemble_book(payload, config.book_audio_dir(book_id) / "chapitres")
    return assembled


def _produce_outputs(
    config: Config,
    book_id: str,
    database: Database,
    assembled: AssembledBook,
    *,
    output_format: str,
    cover: bool,
) -> list[AudioOutput]:
    """Produit le M4B et/ou les MP3 par chapitre."""
    book = database.get_book(book_id)
    title = book.title if book else book_id
    author = book.author if book else ""
    pdf = Path(book.source_pdf) if book and book.source_pdf else None

    output_dir = config.book_output_dir(book_id)
    output_dir.mkdir(parents=True, exist_ok=True)

    cover_path: Path | None = None
    if cover and pdf is not None and pdf.exists():
        cover_path = extract_cover(pdf, config.book_dir(book_id) / "cover.jpg")

    outputs: list[AudioOutput] = []
    if output_format in ("m4b", "both"):
        outputs.append(
            build_m4b(
                assembled.chapters,
                output_dir / f"{book_id}.m4b",
                title=title,
                author=author,
                cover=cover_path,
            )
        )
    if output_format in ("mp3", "both"):
        outputs.extend(
            build_mp3_chapters(
                assembled.chapters,
                output_dir / "mp3",
                title=title,
                author=author,
            )
        )
    return outputs
