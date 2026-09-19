"""Gestion des tâches longues en arrière-plan (pour l'interface)."""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from audiobook.config import Config, get_config
from audiobook.logging_utils import get_logger
from audiobook.pipeline import PipelineResult, run
from audiobook.tts.base import TTSEngine
from audiobook.tts.piper_engine import PiperEngine

LOGGER = get_logger(__name__)

#: Statuts d'une tâche.
RUNNING = "running"
DONE = "done"
FAILED = "failed"


@dataclass(slots=True)
class Job:
    """État d'une tâche de production."""

    id: str
    book_id: str
    status: str = RUNNING
    percent: float = 0.0
    message: str = ""
    started: float = field(default_factory=time.monotonic)
    finished: float | None = None
    error: str = ""
    result: PipelineResult | None = None

    @property
    def elapsed(self) -> float:
        """Durée écoulée (ou totale) en secondes."""
        end = self.finished if self.finished is not None else time.monotonic()
        return max(0.0, end - self.started)

    @property
    def remaining(self) -> float | None:
        """Estimation du temps restant (secondes)."""
        if self.status != RUNNING or self.percent <= 1.0:
            return None
        total = self.elapsed * 100.0 / self.percent
        return max(0.0, total - self.elapsed)


class JobManager:
    """Démarre et suit les productions en arrière-plan."""

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._order: list[str] = []
        self._lock = threading.Lock()

    def start(
        self,
        book_id: str,
        *,
        voice: str | None = None,
        speed: float = 1.0,
        from_step: str = "normalize",
        output_format: str = "m4b",
        config: Config | None = None,
        engine: TTSEngine | None = None,
    ) -> Job:
        """Lance une production et renvoie la tâche créée."""
        settings = config or get_config()
        job = Job(id=uuid.uuid4().hex[:8], book_id=book_id)
        with self._lock:
            self._jobs[job.id] = job
            self._order.append(job.id)

        tts_engine = engine or PiperEngine(
            voices_dir=settings.voices_dir,
            default_voice=voice or settings.default_voice,
            length_scale=1.0 / max(0.5, min(2.0, float(speed))),
        )

        def on_progress(step: str, percent: float, message: str) -> None:
            job.percent = percent
            job.message = f"{step} — {message}" if message else step

        def target() -> None:
            try:
                result = run(
                    book_id=book_id,
                    from_step=from_step,
                    voice=voice,
                    progress=on_progress,
                    config=settings,
                    output_format=output_format,
                    engine=tts_engine,
                )
                job.result = result
                job.percent = 100.0
                job.status = DONE
                job.message = "Production terminée"
            except Exception as error:
                LOGGER.exception("Production en échec")
                job.status = FAILED
                job.error = str(error)
                job.message = f"Échec : {error}"
            finally:
                job.finished = time.monotonic()

        threading.Thread(target=target, name=f"audiobook-job-{job.id}", daemon=True).start()
        return job

    def get(self, job_id: str | None) -> Job | None:
        """État d'une tâche."""
        if not job_id:
            return None
        with self._lock:
            return self._jobs.get(job_id)

    def latest(self, book_id: str | None = None) -> Job | None:
        """Dernière tâche (éventuellement pour un livre donné)."""
        with self._lock:
            for job_id in reversed(self._order):
                job = self._jobs[job_id]
                if book_id is None or job.book_id == book_id:
                    return job
        return None

    def snapshot(self, job_id: str | None) -> dict[str, Any]:
        """Instantané sérialisable pour l'interface."""
        job = self.get(job_id)
        if job is None:
            return {
                "status": "",
                "percent": 0.0,
                "message": "",
                "elapsed": 0.0,
                "remaining": None,
                "error": "",
                "book_id": "",
            }
        remaining = job.remaining
        return {
            "status": job.status,
            "percent": round(job.percent, 1),
            "message": job.message,
            "elapsed": round(job.elapsed, 1),
            "remaining": round(remaining, 1) if remaining is not None else None,
            "error": job.error,
            "book_id": job.book_id,
        }
