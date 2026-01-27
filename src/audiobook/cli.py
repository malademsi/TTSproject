"""Interface en ligne de commande.

Commandes :
    extract   extrait le texte d'un PDF (pages + blocs) au format JSON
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
