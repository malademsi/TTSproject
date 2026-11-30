"""OCR d'un PDF scanné via OCRmyPDF (Tesseract `fra`).

Le PDF original n'est jamais modifié : l'OCR produit une copie annotée dans
le dossier de travail du livre, que l'on ré-extrait ensuite avec `pdf_text`.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from audiobook.config import OCR_LANGUAGE
from audiobook.errors import MissingToolError, OcrError
from audiobook.logging_utils import get_logger

LOGGER = get_logger(__name__)

_INSTALL_HINT = (
    "Installation : `sudo apt install tesseract-ocr tesseract-ocr-fra ocrmypdf` "
    "(Debian/Ubuntu) ou `brew install tesseract ocrmypdf` (macOS)."
)


def ocrmypdf_available() -> bool:
    """ocrmypdf est-il installé ?"""
    return shutil.which("ocrmypdf") is not None


def tesseract_languages() -> list[str]:
    """Langues Tesseract disponibles."""
    if shutil.which("tesseract") is None:
        return []
    try:
        result = subprocess.run(
            ["tesseract", "--list-langs"],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):  # pragma: no cover - cas rare
        return []
    lines = result.stdout.splitlines()
    return [line.strip() for line in lines[1:] if line.strip()]


def run_ocr(
    input_pdf: Path,
    output_pdf: Path,
    language: str = OCR_LANGUAGE,
    timeout: int = 3600,
) -> Path:
    """Lance OCRmyPDF sur `input_pdf` et écrit le résultat dans `output_pdf`."""
    input_pdf = Path(input_pdf)
    output_pdf = Path(output_pdf)
    if not ocrmypdf_available():
        raise MissingToolError("ocrmypdf", _INSTALL_HINT)

    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "ocrmypdf",
        "--language",
        language,
        "--skip-text",
        "--quiet",
        "--optimize",
        "0",
        str(input_pdf),
        str(output_pdf),
    ]
    LOGGER.info("OCR : %s -> %s", input_pdf.name, output_pdf.name)
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise OcrError(f"OCR interrompu après {timeout}s") from exc

    if result.returncode != 0:
        details = (result.stderr or result.stdout or "").strip()
        raise OcrError(
            f"Échec de l'OCR (code {result.returncode}) : {details}\n{_INSTALL_HINT}"
        )
    if not output_pdf.exists():
        raise OcrError("OCR terminé mais fichier de sortie absent")
    return output_pdf


def ensure_text_layer(
    source_pdf: Path,
    work_dir: Path,
    language: str = OCR_LANGUAGE,
) -> Path:
    """Retourne un PDF avec couche de texte : OCR si nécessaire, sinon l'original.

    Le PDF source n'est jamais modifié.
    """
    from audiobook.extract.detect import detect_document  # import local : évite un cycle

    source_pdf = Path(source_pdf)
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    detection = detect_document(source_pdf)
    if not detection.is_scanned:
        return source_pdf

    target = work_dir / f"{source_pdf.stem}_ocr.pdf"
    if target.exists():
        LOGGER.info("PDF OCR déjà présent : %s", target.name)
        return target
    return run_ocr(source_pdf, target, language=language)
