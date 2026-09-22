"""Tests du pool de synthèse parallèle (voix Piper réelle)."""

from __future__ import annotations

import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pytest

from audiobook.config import PROJECT_ROOT
from audiobook.tts.parallel import init_worker, synthesize_task

VOICE = "fr_FR-siwis-medium"
needs_voice = pytest.mark.skipif(
    not (PROJECT_ROOT / "data" / "voices" / f"{VOICE}.onnx").exists(),
    reason="voix Piper absente",
)
needs_piper = pytest.mark.skipif(
    not __import__("importlib").util.find_spec("piper"), reason="piper-tts absent"
)


@needs_piper
@needs_voice
def test_parallel_tasks_produce_wav_files(tmp_path: Path) -> None:
    """Deux segments synthétisés en parallèle donnent deux WAV valides."""
    voices_dir = str(PROJECT_ROOT / "data" / "voices")
    tasks = [
        ("Le premier segment du test parallèle.", VOICE, str(tmp_path / "a.wav")),
        ("Le deuxième segment du test parallèle.", VOICE, str(tmp_path / "b.wav")),
    ]
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(
        max_workers=2,
        mp_context=context,
        initializer=init_worker,
        initargs=(voices_dir, VOICE, 1.0),
    ) as pool:
        futures = [pool.submit(synthesize_task, task) for task in tasks]
        results = [future.result(timeout=120) for future in futures]

    for path, error in results:
        assert error == ""
        assert Path(path).stat().st_size > 1000


def test_parallel_task_without_engine_reports_error(tmp_path: Path) -> None:
    """Sans initialiseur, la tâche renvoie une erreur au lieu de planter."""
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=1, mp_context=context) as pool:
        path, error = pool.submit(
            synthesize_task, ("Bonjour.", VOICE, str(tmp_path / "absent.wav"))
        ).result(timeout=120)
    assert error == "moteur non initialisé"
    assert not Path(path).exists()
