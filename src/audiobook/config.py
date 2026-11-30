"""Configuration globale : chemins, voix par défaut, paramètres de traitement.

Les chemins peuvent être redirigés via la variable d'environnement
`AUDIOBOOK_DATA_DIR` (utile pour les tests et pour un usage « portable »).
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

#: Racine du dépôt (src/audiobook/config.py -> src/audiobook -> src -> racine).
PROJECT_ROOT = Path(__file__).resolve().parents[2]

#: Voix Piper par défaut (français féminin, medium).
DEFAULT_VOICE = "fr_FR-siwis-medium"

#: Voix alternatives proposées dans l'interface.
ALTERNATIVE_VOICES: tuple[str, ...] = (
    "fr_FR-siwis-medium",
    "fr_FR-tom-medium",
    "fr_FR-upmc-medium",
)

#: Langue Tesseract pour l'OCR.
OCR_LANGUAGE = "fra"

#: Seuil de caractères moyens par page en dessous duquel un PDF est « scanné ».
SCANNED_MIN_CHARS_PER_PAGE = 50

#: Nombre de pages échantillonnées pour détecter un PDF scanné.
DETECT_SAMPLE_PAGES = 10


@dataclass(frozen=True)
class Config:
    """Chemins et paramètres de l'application."""

    data_dir: Path
    books_dir: Path
    lexicon_path: Path
    voices_dir: Path
    db_path: Path
    default_voice: str
    ocr_language: str
    tts_workers: int = 1

    def book_dir(self, book_id: str) -> Path:
        """Dossier de travail d'un livre."""
        return self.books_dir / book_id

    def book_text_dir(self, book_id: str) -> Path:
        """Dossier des textes nettoyés d'un livre."""
        return self.book_dir(book_id) / "text"

    def book_audio_dir(self, book_id: str) -> Path:
        """Dossier des segments audio d'un livre."""
        return self.book_dir(book_id) / "audio"

    def book_segments_dir(self, book_id: str) -> Path:
        """Dossier des segments audio individuels d'un livre."""
        return self.book_audio_dir(book_id) / "segments"

    def book_output_dir(self, book_id: str) -> Path:
        """Dossier des fichiers finaux (m4b / mp3)."""
        return self.book_dir(book_id) / "output"

    def ensure_dirs(self) -> None:
        """Crée les dossiers nécessaires."""
        for path in (
            self.data_dir,
            self.books_dir,
            self.voices_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)


def get_config() -> Config:
    """Retourne la configuration courante (chemins résolus)."""
    data_dir = Path(os.environ.get("AUDIOBOOK_DATA_DIR", PROJECT_ROOT / "data")).expanduser()
    return Config(
        data_dir=data_dir,
        books_dir=data_dir / "books",
        lexicon_path=data_dir / "lexicon.yaml",
        voices_dir=data_dir / "voices",
        db_path=data_dir / "audiobook.sqlite3",
        default_voice=DEFAULT_VOICE,
        ocr_language=OCR_LANGUAGE,
        tts_workers=int(
            os.environ.get("AUDIOBOOK_TTS_WORKERS", min(2, os.cpu_count() or 1))
        ),
    )


def slugify(value: str, max_length: int = 40) -> str:
    """Transforme un texte en identifiant utilisable dans un chemin."""
    cleaned = "".join(char if char.isalnum() else "-" for char in value.lower())
    parts = [part for part in cleaned.split("-") if part]
    slug = "-".join(parts)[:max_length].strip("-")
    return slug or "livre"


def book_id_for(pdf_path: Path) -> str:
    """Identifiant stable et unique d'un livre, dérivé de son chemin.

    Le même PDF donne toujours le même identifiant (reprise possible) ;
    deux PDF homonymes dans des dossiers différents ont des identifiants
    distincts (empreinte du chemin absolu).
    """
    pdf_path = Path(pdf_path).expanduser().resolve()
    digest = hashlib.sha1(str(pdf_path).encode("utf-8")).hexdigest()[:8]
    return f"{slugify(pdf_path.stem)}-{digest}"
