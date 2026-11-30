"""Exceptions du projet.

Décision de conception (documentée dans le README) : toutes les erreurs
"utilisateur" (PDF protégé, PDF corrompu, outil système manquant) dérivent
d'`AudiobookError` afin que la CLI puisse les afficher proprement.
"""

from __future__ import annotations


class AudiobookError(Exception):
    """Erreur attendue, affichable telle quelle à l'utilisateur."""


class PasswordRequiredError(AudiobookError):
    """Le PDF est protégé par mot de passe."""


class CorruptPdfError(AudiobookError):
    """Le PDF est illisible ou corrompu."""


class MissingToolError(AudiobookError):
    """Un outil système nécessaire est absent (ffmpeg, tesseract, ocrmypdf...)."""

    def __init__(self, tool: str, hint: str = "") -> None:
        message = f"Outil requis absent : {tool}"
        if hint:
            message = f"{message}. {hint}"
        super().__init__(message)
        self.tool = tool
        self.hint = hint


class EngineError(AudiobookError):
    """Erreur du moteur TTS."""


class OcrError(AudiobookError):
    """Erreur pendant l'OCR (outil, langue manquante, échec)."""
