"""Synthèse parallèle : un processus Piper par travailleur.

Le pool est créé avec le contexte `spawn` : chaque processus charge la voix une
fois (initialiseur) puis synthétise ses segments, sans état partagé avec le
processus principal (base SQLite, progression, etc.).
"""

from __future__ import annotations

from pathlib import Path

from audiobook.logging_utils import get_logger
from audiobook.tts.piper_engine import PiperEngine

LOGGER = get_logger(__name__)

#: Moteur chargé dans chaque processus travailleur.
_ENGINE: PiperEngine | None = None


def init_worker(voices_dir: str, voice: str, length_scale: float) -> None:
    """Initialise le moteur d'un processus travailleur."""
    global _ENGINE
    _ENGINE = PiperEngine(
        voices_dir=Path(voices_dir),
        default_voice=voice,
        length_scale=length_scale,
    )
    # un échec de chargement doit apparaître dans la tâche, pas dans l'init
    try:
        _ENGINE.warm_up(voice)
    except Exception:
        LOGGER.warning("Chargement de la voix impossible dans un travailleur", exc_info=True)


def synthesize_task(task: tuple[str, str, str]) -> tuple[str, str]:
    """Synthétise un segment et écrit le WAV.

    `task` = (texte, voix, chemin de sortie). Renvoie (chemin, erreur).
    """
    text, voice, output_path = task
    if _ENGINE is None:  # pragma: no cover - initialiseur toujours appelé
        return output_path, "moteur non initialisé"
    try:
        data = _ENGINE.synthesize_with_retries(text, voice)
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return output_path, ""
    except Exception as error:
        return output_path, str(error)
