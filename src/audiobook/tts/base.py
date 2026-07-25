"""Interface commune des moteurs de synthèse vocale.

Un moteur interchangeable ne dépend que de cette interface : on peut remplacer
Piper par un autre moteur en changeant une seule ligne de configuration.
"""

from __future__ import annotations

import io
import wave
from abc import ABC, abstractmethod

from audiobook.logging_utils import get_logger

LOGGER = get_logger(__name__)

#: Nombre de tentatives (une initiale + deux reprises) pour un segment.
DEFAULT_ATTEMPTS = 3


class TTSEngine(ABC):
    """Interface d'un moteur de synthèse vocale."""

    #: Nom du moteur (pour l'affichage et le hachage des segments).
    name: str = "tts"

    #: Fréquence d'échantillonnage de la sortie audio.
    sample_rate: int = 22050

    @abstractmethod
    def synthesize(self, text: str, voice: str | None = None) -> bytes:
        """Synthétise un texte et renvoie les données audio (WAV)."""

    @abstractmethod
    def list_voices(self) -> list[str]:
        """Renvoie la liste des voix disponibles."""

    def synthesize_with_retries(
        self,
        text: str,
        voice: str | None = None,
        attempts: int = DEFAULT_ATTEMPTS,
    ) -> bytes:
        """Synthétise un texte en réessayant en cas d'échec.

        Au bout de `attempts` tentatives, l'erreur est propagée : c'est
        l'appelant (le pipeline) qui marque le segment en échec sans interrompre
        la production du livre.
        """
        last_error: Exception | None = None
        for attempt in range(1, attempts + 1):
            try:
                return self.synthesize(text, voice)
            except Exception as error:
                last_error = error
                LOGGER.warning(
                    "Synthèse en échec (tentative %d/%d) : %s",
                    attempt,
                    attempts,
                    error,
                )
        assert last_error is not None
        raise last_error

    @staticmethod
    def wav_bytes(
        pcm: bytes,
        sample_rate: int,
        channels: int = 1,
        sample_width: int = 2,
    ) -> bytes:
        """Construit un fichier WAV à partir de données PCM 16 bits."""
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav_file:
            wav_file.setnchannels(channels)
            wav_file.setsampwidth(sample_width)
            wav_file.setframerate(sample_rate)
            wav_file.writeframes(pcm)
        return buffer.getvalue()
