"""Production-shaped worker process entry point."""

from __future__ import annotations

import logging
import os
from pathlib import Path

os.environ.setdefault("MKL_THREADING_LAYER", "SEQUENTIAL")
from experiments.compute_resources import install_default_thread_env

install_default_thread_env()

from backend.app.application.registry import build_registry
from backend.app.application.service import JobService
from backend.app.infrastructure.adjustments import AdjustmentRepository
from backend.app.infrastructure.user_state_database import favorites_db_path
from backend.app.infrastructure.queue import create_task_queue
from backend.app.infrastructure.repository import create_job_repository
from backend.app.infrastructure.worker_session import worker_session


logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("site-modeling-worker")


def run_forever() -> None:
    repository = create_job_repository(os.getenv("DATABASE_URL", "sqlite://:memory:"))
    queue = create_task_queue(os.getenv("REDIS_URL", ""))
    service = JobService(repository=repository, queue=queue, registry=build_registry(),
                         adjustments=AdjustmentRepository(favorites_db_path()))
    with worker_session(service, Path(os.getenv("EXPERIMENT_OUTPUT_ROOT", "outputs"))):
        logger.info("worker started")
        while True:
            try:
                service.execute_next_job(timeout=5)
            except Exception:
                logger.exception("worker failed while processing queued jobs")


if __name__ == "__main__":
    run_forever()
