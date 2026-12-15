"""Background job runner for long tasks (ingestion, demo seeding, model training)."""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from typing import Callable

from sqlalchemy import select

from app.db import models as m
from app.db import session as dbs
from app.services.errors import ServiceError

log = logging.getLogger(__name__)
_lock = threading.Lock()


def create_job(kind: str, params: dict) -> int:
    with _lock:
        with dbs.session_scope() as db:
            running = db.scalar(select(m.JobRun).where(m.JobRun.kind == kind, m.JobRun.status.in_(["queued", "running"])))
            if running is not None:
                raise ServiceError(f"A '{kind}' job is already {running.status} (id {running.id}).", 409, "job_running")
            job = m.JobRun(kind=kind, status="queued", params=params)
            db.add(job)
            db.flush()
            return job.id


def run_job(job_id: int, fn: Callable[..., dict], **kwargs) -> None:
    """Execute ``fn(db, progress=..., **kwargs)`` in its own session; record outcome."""
    def progress(msg: str) -> None:
        log.info("[job %s] %s", job_id, msg)
        with dbs.session_scope() as db:
            job = db.get(m.JobRun, job_id)
            lines = (job.progress or "").splitlines()[-30:] + [msg]
            job.progress = "\n".join(lines)

    with dbs.session_scope() as db:
        db.get(m.JobRun, job_id).status = "running"
    try:
        with dbs.session_scope() as db:
            result = fn(db, progress=progress, **kwargs)
        status, msg = "done", f"Finished: {result}"
    except Exception as exc:  # noqa: BLE001
        log.exception("job %s failed", job_id)
        status, msg = "failed", f"FAILED: {exc}"
    with dbs.session_scope() as db:
        job = db.get(m.JobRun, job_id)
        job.status = status
        job.finished_at = datetime.now(timezone.utc)
        job.progress = ((job.progress or "") + "\n" + msg).strip()
