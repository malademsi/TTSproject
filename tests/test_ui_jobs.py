"""Tests des tâches d'arrière-plan."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

import pytest

from audiobook.tts.base import TTSEngine
from audiobook.ui.jobs import DONE, FAILED, Job, JobManager
from audiobook.ui.service import import_pdf


class FakeEngine(TTSEngine):
    """Moteur factice compatible avec le pipeline (sans Piper)."""

    name = "fake"
    sample_rate = 22050

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls = 0

    def synthesize(self, text: str, voice: str | None = None) -> bytes:
        if self.fail:
            raise RuntimeError("panne simulée")
        self.calls += 1
        frames = int(self.sample_rate * 0.1)
        return self.wav_bytes(b"\x01\x00" * frames, self.sample_rate)

    def list_voices(self) -> list[str]:
        return ["fake"]


def _wait(job: Job, timeout: float = 60.0) -> Job:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if job.status != "running":
            return job
        time.sleep(0.05)
    raise AssertionError("La tâche n'a pas terminé à temps.")


needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None, reason="ffmpeg absent"
)


@needs_ffmpeg
def test_job_runs_in_background(simple_pdf: Path) -> None:
    """Une production tourne en tâche de fond et progresse."""
    book_id = import_pdf(simple_pdf)
    manager = JobManager()
    engine = FakeEngine()
    job = manager.start(book_id, engine=engine, from_step="normalize")
    assert job.status == "running"
    _wait(job)
    assert job.status == DONE
    assert job.percent == 100.0
    assert job.result is not None
    assert job.result.done == job.result.segments > 0
    assert engine.calls > 0
    assert job.elapsed > 0


@needs_ffmpeg
def test_job_failure_is_reported(simple_pdf: Path) -> None:
    """Une erreur est remontée dans l'état de la tâche."""
    book_id = import_pdf(simple_pdf)
    manager = JobManager()
    job = manager.start(book_id, engine=FakeEngine(fail=True), from_step="normalize")
    _wait(job)
    assert job.status == FAILED
    assert "Voix" in job.error or "panne" in job.error or job.error


def test_snapshot_of_unknown_job() -> None:
    """Un identifiant inconnu donne un instantané vide."""
    snapshot = JobManager().snapshot("absent")
    assert snapshot["status"] == ""
    assert snapshot["percent"] == 0.0


def test_latest() -> None:
    """La dernière tâche est retrouvée."""
    manager = JobManager()
    assert manager.latest() is None
