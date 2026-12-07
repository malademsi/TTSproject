"""Interface en ligne de commande.

Commandes :
    extract   extrait le texte d'un PDF (pages + blocs) au format JSON
    clean     nettoie le texte et l'enregistre (chapitres + book.json)
    normalize normalise un texte français pour la synthèse vocale
    tts-test  synthétise un texte de test (WAV)
    build     produit le livre audio complet (M4B)
    ui        lance l'interface Gradio
    doctor    diagnostic des dépendances système
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
from pathlib import Path
from typing import Any

from audiobook.config import book_id_for, get_config
from audiobook.errors import AudiobookError
from audiobook.logging_utils import get_logger, setup_logging

LOGGER = get_logger(__name__)


def _cmd_extract(args: argparse.Namespace) -> int:
    """Extraction du texte d'un PDF vers un JSON de pages/blocs."""
    from audiobook.extract.detect import detect_document
    from audiobook.extract.ocr import ensure_text_layer
    from audiobook.extract.pdf_text import document_metadata, extract_pages

    config = get_config()
    config.ensure_dirs()

    pdf_path = Path(args.pdf).expanduser().resolve()
    if not pdf_path.exists():
        LOGGER.error("PDF introuvable : %s", pdf_path)
        return 2

    book_id = args.book_id or book_id_for(pdf_path)
    book_dir = config.book_dir(book_id)
    book_dir.mkdir(parents=True, exist_ok=True)

    detection = detect_document(pdf_path)
    text_pdf = ensure_text_layer(pdf_path, book_dir)

    pages = extract_pages(text_pdf)
    metadata = document_metadata(pdf_path)
    title = metadata.get("title") or pdf_path.stem
    author = metadata.get("author") or ""

    payload: dict[str, Any] = {
        "book_id": book_id,
        "title": title,
        "author": author,
        "source_pdf": str(pdf_path),
        "text_pdf": str(text_pdf),
        "is_scanned": detection.is_scanned,
        "metadata": metadata,
        "pages": [page.to_dict() for page in pages],
    }

    output_path = Path(args.output) if args.output else book_dir / "extracted.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    LOGGER.info(
        "Extraction terminée : %d page(s) -> %s",
        len(pages),
        output_path,
    )
    print(f"{book_id} : {len(pages)} page(s) extraites -> {output_path}")
    return 0


def _parse_pages(value: str | None) -> set[int]:
    """Parse une liste de numéros de page (« 1,4-6 »)."""
    pages: set[int] = set()
    if not value:
        return pages
    for part in value.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start, _, end = part.partition("-")
            try:
                pages.update(range(int(start), int(end) + 1))
            except ValueError:
                LOGGER.warning("Intervalle de pages ignoré : %s", part)
            continue
        try:
            pages.add(int(part))
        except ValueError:
            LOGGER.warning("Numéro de page ignoré : %s", part)
    return pages


def _cmd_clean(args: argparse.Namespace) -> int:
    """Nettoie le texte d'un PDF et enregistre les chapitres sur disque."""
    from audiobook.clean import clean_document, save_clean_result
    from audiobook.extract.detect import detect_document
    from audiobook.extract.ocr import ensure_text_layer
    from audiobook.extract.pdf_text import document_metadata, document_toc, extract_pages

    config = get_config()
    config.ensure_dirs()

    pdf_path = Path(args.pdf).expanduser().resolve()
    if not pdf_path.exists():
        LOGGER.error("PDF introuvable : %s", pdf_path)
        return 2

    book_id = args.book_id or book_id_for(pdf_path)
    book_dir = config.book_dir(book_id)
    book_dir.mkdir(parents=True, exist_ok=True)

    detection = detect_document(pdf_path)
    text_pdf = ensure_text_layer(pdf_path, book_dir)
    pages = extract_pages(text_pdf)
    toc = document_toc(text_pdf)
    metadata = document_metadata(pdf_path)
    title = metadata.get("title") or pdf_path.stem
    author = metadata.get("author") or ""

    result = clean_document(
        pages,
        toc=toc,
        footnote_mode=args.footnotes,
        excluded_pages=_parse_pages(args.exclude_pages),
    )
    book_path = save_clean_result(
        book_id,
        result.chapters,
        result.report,
        title=title,
        author=author,
        source_pdf=str(pdf_path),
        metadata=metadata,
        config=config,
    )

    report = result.report
    print(
        f"{book_id} : {report.chapter_count} chapitre(s), "
        f"{report.paragraph_count} paragraphe(s), "
        f"{report.running_titles_removed} en-tête(s), "
        f"{report.page_numbers_removed} numéro(s) de page, "
        f"{report.footnotes_removed} note(s), "
        f"{report.hyphens_joined} césure(s) recollée(s) -> {book_path}"
    )
    print(
        f"Texte : {report.input_characters} -> {report.output_characters} caractères "
        f"({report.characters_removed} retirés avec les en-têtes/pieds/notes), "
        f"{report.empty_pages} page(s) sans texte"
    )
    if detection.is_scanned:
        print("PDF détecté comme scanné : le texte provient de l'OCR.")
    for warning in report.warnings:
        print(f"Avertissement : {warning}")
    return 0


def _cmd_normalize(args: argparse.Namespace) -> int:
    """Normalise un texte français pour la synthèse vocale."""
    from audiobook.normalize import normalize

    if args.text == "-":
        raw = sys.stdin.read()
    else:
        path = Path(args.text).expanduser()
        if not path.exists():
            LOGGER.error("Fichier introuvable : %s", path)
            return 2
        raw = path.read_text(encoding="utf-8")

    result = normalize(raw)
    if args.output:
        output = Path(args.output).expanduser()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(result, encoding="utf-8")
        LOGGER.info("Texte normalisé -> %s", output)
    else:
        print(result)
    return 0


def _cmd_tts_test(args: argparse.Namespace) -> int:
    """Synthétise un texte de test et écrit un WAV."""
    from audiobook.tts.piper_engine import PiperEngine

    config = get_config()
    engine = PiperEngine(voices_dir=config.voices_dir, default_voice=config.default_voice)
    voice = args.voice or config.default_voice
    if not engine.is_voice_available(voice):
        LOGGER.error(
            "Voix « %s » absente de %s. Téléchargement : python -m audiobook download-voice %s",
            voice,
            config.voices_dir,
            voice,
        )
        return 2

    output = Path(args.output).expanduser() if args.output else config.data_dir / "tts_test.wav"
    engine.synthesize_to_file(args.text, output, voice)
    LOGGER.info("Audio de test : %s", output)
    print(f"{output}")
    return 0


def _cmd_download_voice(args: argparse.Namespace) -> int:
    """Télécharge un modèle de voix Piper."""
    from audiobook.tts.piper_engine import PiperEngine

    config = get_config()
    engine = PiperEngine(voices_dir=config.voices_dir)
    try:
        path = engine.download_voice(args.voice, force=args.force)
    except Exception as error:
        LOGGER.error("Téléchargement impossible : %s", error)
        return 1
    print(f"{args.voice} -> {path}")
    return 0


def _cmd_build(args: argparse.Namespace) -> int:
    """Produit le livre audio complet (extraction -> M4B)."""
    from audiobook.pipeline import run

    source = Path(args.source).expanduser()
    pdf_path: Path | None = None
    book_id: str | None = None
    if source.exists():
        pdf_path = source
    else:
        book_id = args.source

    steps = args.steps.split(",") if args.steps else None

    def progress(step: str, percent: float, message: str) -> None:
        label = f"{percent:5.1f}% {step:<9}"
        if sys.stdout.isatty():
            sys.stdout.write(f"\r{label} {message[:70]:<70}")
            if percent >= 100:
                sys.stdout.write("\n")
            sys.stdout.flush()
        elif message:
            LOGGER.info("%s %s", label, message)

    try:
        result = run(
            pdf_path,
            book_id=book_id,
            from_step=args.from_step,
            steps=steps,
            voice=args.voice,
            progress=progress,
            output_format=args.format,
            cover=not args.no_cover,
            footnote_mode=args.footnotes,
            excluded_pages=_parse_pages(args.exclude_pages),
            workers=args.workers,
        )
    except AudiobookError as error:
        LOGGER.error("%s", error)
        return 2

    for warning in result.warnings:
        LOGGER.warning("%s", warning)
    print(
        f"{result.book_id} : {result.chapters} chapitre(s), "
        f"{result.done}/{result.segments} segment(s), "
        f"{result.duration / 60:.1f} min en {result.elapsed:.0f} s"
    )
    if result.numbers_normalized:
        print(f"{result.numbers_normalized} nombre(s) converti(s) en lettres")
    if result.failed:
        print(f"{result.failed} segment(s) en échec : relancez avec --from-step tts.")
    for output in result.outputs:
        print(f"{output.kind.upper()} : {output.path}")
    return 0 if not result.failed else 1


def _cmd_ui(args: argparse.Namespace) -> int:
    """Lance l'interface Gradio."""
    try:
        from audiobook.ui.app import launch
    except ImportError:
        LOGGER.error(
            "Gradio n'est pas installé. Installez l'extra : pip install -e '.[ui]'"
        )
        return 2
    launch(
        host=args.host,
        port=args.port,
        share=args.share,
        open_browser=not args.no_browser,
    )
    return 0


def _module_available(name: str) -> bool:
    """Le module Python est-il importable ?"""
    import importlib.util

    return importlib.util.find_spec(name) is not None


def _tool_status(name: str, command: list[str], hint: str = "") -> tuple[bool, str]:
    """Vérifie la présence d'un outil système et renvoie son détail."""
    if shutil.which(name) is None:
        return False, hint or f"{name} absent"
    try:
        import subprocess

        result = subprocess.run(command, capture_output=True, text=True, check=False, timeout=20)
        first_line = (result.stdout or result.stderr or "").strip().splitlines()
        return True, first_line[0] if first_line else "installé"
    except (OSError, subprocess.SubprocessError):  # pragma: no cover - cas rare
        return True, "installé"


def _cmd_doctor(args: argparse.Namespace) -> int:
    """Diagnostic des dépendances système."""
    config = get_config()
    lines: list[str] = ["Diagnostic audiobook", "=" * 40]
    ok = True

    lines.append(f"Python              : {sys.version.split()[0]}")
    lines.append(f"Dossier de données  : {config.data_dir}")

    checks = [
        ("ffmpeg", ["ffmpeg", "-version"], "sudo apt install ffmpeg / brew install ffmpeg"),
        ("tesseract", ["tesseract", "--version"], "sudo apt install tesseract-ocr tesseract-ocr-fra"),
        ("ocrmypdf", ["ocrmypdf", "--version"], "sudo apt install ocrmypdf"),
    ]
    for name, command, hint in checks:
        present, detail = _tool_status(name, command, hint)
        status = "OK  " if present else "MANQUE"
        lines.append(f"{status} {name:<17} : {detail}")
        if not present:
            ok = False

    from audiobook.extract.ocr import tesseract_languages

    languages = tesseract_languages()
    if languages:
        has_fr = config.ocr_language in languages
        lines.append(
            f"{'OK  ' if has_fr else 'MANQUE'} tesseract {'fra':<12} : "
            f"langue '{config.ocr_language}' {'disponible' if has_fr else 'absente'}"
        )
        ok = ok and has_fr

    from audiobook.tts.piper_engine import piper_available

    for module, install in (
        ("piper-tts", "pip install -e '.[tts]'"),
        ("gradio", "pip install -e '.[ui]'"),
    ):
        available = piper_available() if module == "piper-tts" else _module_available("gradio")
        installer = "OK  " if available else "INFO"
        detail = "installé" if available else f"absent ({install})"
        lines.append(f"{installer} {module:<17} : {detail}")

    voices = sorted(config.voices_dir.glob("*.onnx")) if config.voices_dir.exists() else []
    lines.append(f"{'OK  ' if voices else 'INFO'} voix Piper        : {len(voices)} modèle(s) localisés")
    for voice in voices:
        lines.append(f"      - {voice.stem}")
    if not voices:
        lines.append(f"      Téléchargement : python -m audiobook download-voice {config.default_voice}")

    print("\n".join(lines))
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    """Construit le parseur d'arguments."""
    parser = argparse.ArgumentParser(
        prog="audiobook",
        description="Convertisseur PDF -> livre audio M4B (français, local).",
    )
    parser.add_argument("--verbose", "-v", action="store_true", help="Journalisation détaillée")
    subparsers = parser.add_subparsers(dest="command", required=True)

    extract = subparsers.add_parser("extract", help="Extraire le texte d'un PDF")
    extract.add_argument("pdf", help="Chemin du PDF source")
    extract.add_argument("--output", "-o", help="Fichier JSON de sortie")
    extract.add_argument("--book-id", help="Identifiant du livre (défaut : automatique)")
    extract.set_defaults(func=_cmd_extract)

    clean = subparsers.add_parser("clean", help="Nettoyer le texte et enregistrer les chapitres")
    clean.add_argument("pdf", help="Chemin du PDF source")
    clean.add_argument("--book-id", help="Identifiant du livre (défaut : automatique)")
    clean.add_argument(
        "--footnotes",
        choices=["ignore", "inline", "end_of_chapter"],
        default="ignore",
        help="Traitement des notes de bas de page (défaut : ignore)",
    )
    clean.add_argument(
        "--exclude-pages",
        help="Pages à exclure du texte, ex. « 1,2,4-6 »",
    )
    clean.set_defaults(func=_cmd_clean)

    normalize_parser = subparsers.add_parser(
        "normalize", help="Normaliser un texte français pour la TTS"
    )
    normalize_parser.add_argument(
        "text", help="Fichier à normaliser (« - » pour l'entrée standard)"
    )
    normalize_parser.add_argument("--output", "-o", help="Fichier de sortie (défaut : stdout)")
    normalize_parser.set_defaults(func=_cmd_normalize)

    tts_test = subparsers.add_parser("tts-test", help="Synthétiser un texte de test (WAV)")
    tts_test.add_argument("text", help="Texte à synthétiser")
    tts_test.add_argument("--voice", help="Voix Piper (défaut : fr_FR-siwis-medium)")
    tts_test.add_argument("--output", "-o", help="Fichier WAV de sortie")
    tts_test.set_defaults(func=_cmd_tts_test)

    download_voice = subparsers.add_parser(
        "download-voice", help="Télécharger une voix Piper dans data/voices"
    )
    download_voice.add_argument("voice", help="Nom de la voix, ex. fr_FR-siwis-medium")
    download_voice.add_argument("--force", action="store_true", help="Retélécharger")
    download_voice.set_defaults(func=_cmd_download_voice)

    build = subparsers.add_parser("build", help="Produire le livre audio complet (M4B)")
    build.add_argument("source", help="PDF source ou identifiant de livre")
    build.add_argument("--voice", help="Voix Piper (défaut : fr_FR-siwis-medium)")
    build.add_argument(
        "--format",
        choices=["m4b", "mp3", "both"],
        default="m4b",
        help="Format de sortie (défaut : m4b)",
    )
    build.add_argument(
        "--from-step",
        choices=["extract", "clean", "normalize", "tts", "assemble", "m4b"],
        default="extract",
        help="Reprendre à partir d'une étape (défaut : extract)",
    )
    build.add_argument("--steps", help="Étapes à exécuter, ex. « tts,assemble,m4b »")
    build.add_argument("--no-cover", action="store_true", help="Ne pas extraire la couverture")
    build.add_argument(
        "--workers",
        type=int,
        help="Processus de synthèse en parallèle (défaut : min(2, cœurs disponibles))",
    )
    build.add_argument(
        "--footnotes",
        choices=["ignore", "inline", "end_of_chapter"],
        default="ignore",
        help="Traitement des notes de bas de page (défaut : ignore)",
    )
    build.add_argument("--exclude-pages", help="Pages à exclure, ex. « 1,2,4-6 »")
    build.set_defaults(func=_cmd_build)

    ui = subparsers.add_parser("ui", help="Lancer l'interface Gradio")
    ui.add_argument("--host", default="127.0.0.1", help="Adresse d'écoute")
    ui.add_argument("--port", type=int, default=7860, help="Port (défaut : 7860)")
    ui.add_argument("--share", action="store_true", help="Partager via un lien public")
    ui.add_argument("--no-browser", action="store_true", help="Ne pas ouvrir le navigateur")
    ui.set_defaults(func=_cmd_ui)

    doctor = subparsers.add_parser("doctor", help="Diagnostic des dépendances système")
    doctor.set_defaults(func=_cmd_doctor)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Point d'entrée de la CLI."""
    parser = build_parser()
    args = parser.parse_args(argv)
    setup_logging(logging.DEBUG if args.verbose else logging.INFO)
    try:
        return int(args.func(args))
    except AudiobookError as error:
        LOGGER.error("%s", error)
        return 1
    except KeyboardInterrupt:  # pragma: no cover - interaction utilisateur
        LOGGER.warning("Interrompu par l'utilisateur")
        return 130


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
