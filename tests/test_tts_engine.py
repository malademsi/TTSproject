"""Tests de l'interface TTS et du moteur Piper."""

from __future__ import annotations

import wave
from pathlib import Path

import pytest

from audiobook.tts.base import TTSEngine
from audiobook.tts.piper_engine import PiperEngine, VoiceNotFoundError


class _FlakyEngine(TTSEngine):
    """Moteur qui échoue un nombre de fois donné."""

    name = "flaky"

    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.calls = 0

    def synthesize(self, text: str, voice: str | None = None) -> bytes:
        """Échoue tant que le compteur n'est pas épuisé."""
        self.calls += 1
        if self.calls <= self.failures:
            raise RuntimeError("échec volontaire")
        return b"OK"

    def list_voices(self) -> list[str]:
        """Voix factices."""
        return ["fake"]


class _BrokenEngine(TTSEngine):
    """Moteur qui échoue toujours."""

    name = "broken"

    def synthesize(self, text: str, voice: str | None = None) -> bytes:
        """Échoue toujours."""
        raise RuntimeError("échec systématique")

    def list_voices(self) -> list[str]:
        """Aucune voix."""
        return []


def test_retries_then_succeeds() -> None:
    """Un segment qui échoue est réessayé."""
    engine = _FlakyEngine(failures=2)
    assert engine.synthesize_with_retries("Bonjour.") == b"OK"
    assert engine.calls == 3


def test_raises_after_the_attempts() -> None:
    """Après les tentatives, l'erreur est propagée."""
    engine = _BrokenEngine()
    with pytest.raises(RuntimeError):
        engine.synthesize_with_retries("Bonjour.", attempts=3)


def test_wav_bytes_builds_a_valid_header() -> None:
    """Les octets produits sont un WAV valide."""
    data = TTSEngine.wav_bytes(b"\x00\x01" * 100, 22050)
    with wave.open(__import__("io").BytesIO(data), "rb") as wav_file:
        assert wav_file.getframerate() == 22050
        assert wav_file.getnchannels() == 1
        assert wav_file.getsampwidth() == 2
        assert wav_file.getnframes() == 100


def test_voices_are_listed(tmp_path: Path) -> None:
    """Les voix locales et les alternatives sont annoncées."""
    (tmp_path / "fr_FR-test-medium.onnx").write_bytes(b"fake")
    engine = PiperEngine(voices_dir=tmp_path)
    voices = engine.list_voices()
    assert "fr_FR-test-medium" in voices
    assert "fr_FR-siwis-medium" in voices


def test_missing_voice_raises(tmp_path: Path) -> None:
    """Une voix absente est signalée clairement."""
    engine = PiperEngine(voices_dir=tmp_path, default_voice="fr_FR-absent-medium")
    assert not engine.is_voice_available()
    with pytest.raises(VoiceNotFoundError):
        engine.voice_path()


def _voices_dir() -> Path:
    """Dossier des voix du projet (hors dossier de données isolé des tests)."""
    from audiobook.config import PROJECT_ROOT

    return PROJECT_ROOT / "data" / "voices"


def _voice_model() -> Path:
    """Chemin du modèle de voix local (s'il est installé)."""
    return _voices_dir() / "fr_FR-siwis-medium.onnx"


@pytest.mark.skipif(not _voice_model().exists(), reason="voix Piper non téléchargée")
def test_synthesis_produces_audio() -> None:
    """La synthèse produit un WAV lisible (test d'intégration)."""
    engine = PiperEngine(voices_dir=_voices_dir())
    data = engine.synthesize("Bonjour, ceci est un test.")
    assert data[:4] == b"RIFF"
    with wave.open(__import__("io").BytesIO(data), "rb") as wav_file:
        assert wav_file.getnframes() > 0
        assert wav_file.getframerate() == 22050


@pytest.mark.skipif(not _voice_model().exists(), reason="voix Piper non téléchargée")
def test_synthesis_to_file(tmp_path: Path) -> None:
    """La synthèse peut écrire directement un fichier WAV."""
    engine = PiperEngine(voices_dir=_voices_dir())
    path = engine.synthesize_to_file("Bonjour.", tmp_path / "essai.wav")
    assert path.exists()
    assert path.stat().st_size > 1000
