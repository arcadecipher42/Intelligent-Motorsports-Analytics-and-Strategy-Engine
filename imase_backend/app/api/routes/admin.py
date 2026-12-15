"""Admin endpoints: ingestion, demo seeding and training run as background jobs."""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import models as m
from app.db.session import get_db
from app.ingestion import pipeline
from app.ingestion.synthetic import seed_demo
from app.ml import training
from app.schemas import api as s
from app.services import jobs
from app.services.errors import NotFound

router = APIRouter(prefix="/admin", tags=["admin"])


def _ingest(db, progress, **kw):
    return pipeline.ingest_seasons(db, progress=progress, **kw)


def _seed(db, progress, seasons, seed, train):
    out = seed_demo(db, seasons, seed, progress)
    if train:
        out["training"] = training.train_all(db, "all", 60, True, progress)
    return out


def _train(db, progress, kind, epochs, allow_synthetic):
    return training.train_all(db, kind, epochs, allow_synthetic, progress)


@router.post("/ingest", response_model=s.JobOut)
def ingest(body: s.IngestRequest, bg: BackgroundTasks):
    """Ingest real data (Jolpica + FastF1). Needs internet access to those services."""
    jid = jobs.create_job("ingest", body.model_dump())
    bg.add_task(jobs.run_job, jid, _ingest, seasons=body.seasons, rounds=body.rounds, with_telemetry=body.with_telemetry, force=body.force)
    return _out(jid)


@router.post("/seed-demo", response_model=s.JobOut)
def seed(body: s.SeedRequest, bg: BackgroundTasks):
    """Generate clearly-labelled SYNTHETIC demo races (never overwrites real data)."""
    jid = jobs.create_job("seed", body.model_dump())
    bg.add_task(jobs.run_job, jid, _seed, seasons=body.seasons, seed=body.seed, train=body.train)
    return _out(jid)


@router.post("/train", response_model=s.JobOut)
def train(body: s.TrainRequest, bg: BackgroundTasks):
    jid = jobs.create_job("train", body.model_dump())
    bg.add_task(jobs.run_job, jid, _train, kind=body.kind, epochs=body.epochs, allow_synthetic=body.allow_synthetic)
    return _out(jid)


@router.get("/jobs", response_model=list[s.JobOut])
def list_jobs(db: Session = Depends(get_db)):
    return [s.JobOut.model_validate(j) for j in db.scalars(select(m.JobRun).order_by(m.JobRun.id.desc()).limit(20))]


@router.get("/jobs/{job_id}", response_model=s.JobOut)
def job(job_id: int, db: Session = Depends(get_db)):
    j = db.get(m.JobRun, job_id)
    if j is None:
        raise NotFound(f"Job {job_id} not found")
    return j


def _out(jid: int) -> s.JobOut:
    from app.db import session as dbs
    with dbs.session_scope() as db:
        return s.JobOut.model_validate(db.get(m.JobRun, jid))
