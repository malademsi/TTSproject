"""Écriture du résultat du nettoyage sur disque.

Pour chaque livre nettoyé on produit :

* `data/books/<book_id>/text/chapitre_XX.txt` : le texte d'un chapitre par
  fichier (un paragraphe par ligne vide) ;
* `data/books/<book_id>/book.json` : la structure du livre (chapitres, pages,
  rapport de nettoyage) sans le texte lui-même, qui reste dans les fichiers
  `.txt`.

L'écriture est idempotente : relancer le nettoyage réécrit les fichiers et
supprime les chapitres devenus obsolètes.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from audiobook.clean.cleaner import CleanReport
from audiobook.config import Config, get_config
from audiobook.logging_utils import get_logger
from audiobook.models import Chapter

LOGGER = get_logger(__name__)

#: Nom du fichier décrivant la structure du livre.
BOOK_FILE_NAME = "book.json"

#: Gabarit du nom d'un fichier de chapitre.
CHAPTER_FILE_TEMPLATE = "chapitre_{number:02d}.txt"


def chapter_file_name(number: int) -> str:
    """Nom du fichier texte d'un chapitre."""
    return CHAPTER_FILE_TEMPLATE.format(number=number)


def chapter_payload(chapter: Chapter) -> dict[str, Any]:
    """Décrit un chapitre dans `book.json` (sans le texte)."""
    return {
        "number": chapter.number,
        "title": chapter.title,
        "start_page": chapter.start_page,
        "end_page": chapter.end_page,
        "source": chapter.source,
        "excluded": chapter.excluded,
        "excluded_reason": chapter.excluded_reason,
        "text_file": chapter_file_name(chapter.number),
        "paragraph_count": len(chapter.paragraphs),
        "char_count": chapter.char_count,
    }


def save_clean_result(
    book_id: str,
    chapters: Sequence[Chapter],
    report: CleanReport,
    *,
    title: str = "",
    author: str = "",
    source_pdf: str = "",
    metadata: dict[str, Any] | None = None,
    config: Config | None = None,
) -> Path:
    """Écrit les chapitres et la structure du livre.

    Renvoie le chemin de `book.json`.
    """
    config = config or get_config()
    text_dir = config.book_text_dir(book_id)
    text_dir.mkdir(parents=True, exist_ok=True)

    written: set[str] = set()
    for chapter in chapters:
        name = chapter_file_name(chapter.number)
        written.add(name)
        (text_dir / name).write_text(chapter.text + "\n", encoding="utf-8")

    # un nettoyage différent peut produire moins de chapitres : on nettoie
    for obsolete in text_dir.glob("chapitre_*.txt"):
        if obsolete.name not in written:
            obsolete.unlink()

    book_path = config.book_dir(book_id) / BOOK_FILE_NAME
    book_path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "id": book_id,
        "title": title,
        "author": author,
        "source_pdf": source_pdf,
        "metadata": metadata or {},
        "chapters": [chapter_payload(chapter) for chapter in chapters],
        "report": report.to_dict(),
    }
    book_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    LOGGER.info(
        "Livre enregistré : %d chapitre(s) -> %s",
        len(chapters),
        book_path,
    )
    return book_path
