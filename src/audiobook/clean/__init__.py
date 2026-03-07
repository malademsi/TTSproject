"""Nettoyage du texte extrait : en-têtes, césures, paragraphes, notes, chapitres."""

from __future__ import annotations

from audiobook.clean.cleaner import CleanReport, CleanResult, clean_document
from audiobook.clean.writer import save_clean_result

__all__ = ["CleanReport", "CleanResult", "clean_document", "save_clean_result"]
