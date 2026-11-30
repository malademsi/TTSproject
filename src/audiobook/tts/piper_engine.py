"""Moteur de synthèse vocale Piper (voix française locale).

Les modèles de voix sont stockés dans `data/voices/` (configurable) et téléchargés
une seule fois. Le moteur ne fait aucun appel réseau à l'exécution.
"""

from __future__ import annotations

import re
import wave
from pathlib import Path
from typing import Any

from audiobook.config import ALTERNATIVE_VOICES, DEFAULT_VOICE, get_config
from audiobook.errors import AudiobookError, MissingToolError
from audiobook.logging_utils import get_logger
from audiobook.tts.base import TTSEngine

LOGGER = get_logger(__name__)

#: Extension des modèles de voix Piper.
VOICE_SUFFIX = ".onnx"

#: Séparateur de phrases (pour insérer les pauses entre les phrases).
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?…])\s+")


def piper_available() -> bool:
    """Le paquet `piper-tts` est-il installé ?"""
    try:
        import piper  # noqa: F401 - test d'import
    except ImportError:
        return False
    return True


class VoiceNotFoundError(AudiobookError):
    """Le modèle de voix demandé est absent du dossier local."""


class PiperEngine(TTSEngine):
    """Synthèse vocale locale avec Piper."""

    name = "piper"

    def __init__(
        self,
        voices_dir: Path | None = None,
        *,
        default_voice: str = DEFAULT_VOICE,
        length_scale: float = 1.0,
        noise_scale: float | None = None,
        sentence_silence: float = 0.0,
    ) -> None:
        """Crée le moteur.

        `length_scale` contrôle la vitesse (1.0 = normal, < 1 = plus rapide).
        `sentence_silence` est la pause (en secondes) insérée entre les phrases.
        """
        self.voices_dir = Path(voices_dir) if voices_dir else get_config().voices_dir
        self.default_voice = default_voice
        self.length_scale = length_scale
        self.noise_scale = noise_scale
        self.sentence_silence = sentence_silence
        self._voices: dict[str, object] = {}

    # ------------------------------------------------------------------ voix

    def list_voices(self) -> list[str]:
        """Voix disponibles (modèles locaux) et alternatives proposées."""
        local = sorted(
            path.stem for path in self.voices_dir.glob(f"*{VOICE_SUFFIX}") if path.is_file()
        )
        voices = list(local)
        for voice in ALTERNATIVE_VOICES:
            if voice not in voices:
                voices.append(voice)
        return voices

    def voice_path(self, voice: str | None = None) -> Path:
        """Chemin du modèle d'une voix."""
        name = voice or self.default_voice
        path = self.voices_dir / f"{name}{VOICE_SUFFIX}"
        if not path.exists():
            raise VoiceNotFoundError(
                f"Voix « {name} » absente de {self.voices_dir}. "
                f"Téléchargement : python -m audiobook download-voice {name}"
            )
        return path

    def is_voice_available(self, voice: str | None = None) -> bool:
        """La voix est-elle déjà téléchargée ?"""
        try:
            self.voice_path(voice)
        except VoiceNotFoundError:
            return False
        return True

    def download_voice(self, voice: str, force: bool = False) -> Path:
        """Télécharge un modèle de voix (une seule fois par défaut)."""
        from piper.download_voices import download_voice as piper_download

        self.voices_dir.mkdir(parents=True, exist_ok=True)
        LOGGER.info("Téléchargement de la voix %s…", voice)
        piper_download(voice, self.voices_dir, force_redownload=force)
        return self.voice_path(voice)

    def warm_up(self, voice: str | None = None) -> None:
        """Charge le modèle en mémoire (utile dans un processus travailleur)."""
        self._load_voice(voice)

    def _load_voice(self, voice: str | None = None) -> Any:
        """Charge (et met en cache) le modèle Piper."""
        name = voice or self.default_voice
        cached = self._voices.get(name)
        if cached is not None:
            return cached
        try:
            from piper import PiperVoice
        except ImportError as exc:
            raise MissingToolError(
                "piper-tts", "Installation : pip install -e '.[tts]'"
            ) from exc

        model_path = self.voice_path(name)
        config_path = model_path.with_suffix(model_path.suffix + ".json")
        if not config_path.exists():
            raise VoiceNotFoundError(
                f"Configuration de voix absente : {config_path}. "
                f"Relancez le téléchargement de la voix {name}."
            )
        LOGGER.info("Chargement de la voix %s", name)
        loaded = PiperVoice.load(str(model_path), str(config_path))
        self._voices[name] = loaded
        return loaded

    # -------------------------------------------------------------- synthèse

    def synthesize(self, text: str, voice: str | None = None) -> bytes:
        """Synthétise un texte et renvoie un WAV (octets)."""
        if not text.strip():
            return b""
        loaded = self._load_voice(voice)
        pcm = self._synthesize_pcm(str(text), loaded)
        sample_rate = int(getattr(loaded.config, "sample_rate", self.sample_rate))
        return self.wav_bytes(pcm, sample_rate)

    def synthesize_to_file(self, text: str, path: Path, voice: str | None = None) -> Path:
        """Synthétise un texte et écrit le WAV sur disque."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(self.synthesize(text, voice))
        return path

    def _synthesize_pcm(self, text: str, loaded: Any) -> bytes:
        """Synthétise et renvoie les données PCM 16 bits."""
        from piper.config import SynthesisConfig

        syn_config = SynthesisConfig(
            length_scale=self.length_scale,
            noise_scale=self.noise_scale,
        )
        chunks = list(loaded.synthesize(text, syn_config))
        if not chunks:
            return b""
        pcm = b"".join(chunk.audio_int16_bytes for chunk in chunks)
        if self.sentence_silence > 0:
            pcm += self._silence(len(pcm), chunks[0].sample_rate)
        return pcm

    def _silence(self, pcm_length: int, sample_rate: int) -> bytes:
        """Silence de fin (bytes) proportionnel à la pause demandée."""
        silence_samples = int(sample_rate * self.sentence_silence)
        return b"\x00" * (silence_samples * 2)


def write_wav(path: Path, data: bytes) -> Path:
    """Écrit des octets WAV sur disque (utilitaire de test)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def read_wav_info(path: Path) -> dict[str, int | float]:
    """Lit les informations d'un fichier WAV (durée, fréquence...)."""
    with wave.open(str(path), "rb") as wav_file:
        frames = wav_file.getnframes()
        rate = wav_file.getframerate()
    return {
        "frames": frames,
        "sample_rate": rate,
        "channels": 1,
        "duration": round(frames / rate, 3) if rate else 0,
    }
