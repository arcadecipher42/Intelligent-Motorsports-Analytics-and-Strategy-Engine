"""Shared fixtures. A single synthetic-seeded, model-trained in-memory database is built once per run."""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.config import settings  # noqa: E402
from app.db import session as dbs  # noqa: E402

SEASONS = [2023, 2024, 2025, 2026]


@pytest.fixture(scope="session")
def demo_env():
    tmp = Path(tempfile.mkdtemp(prefix="imase_models_"))
    settings.model_dir = tmp
    dbs.init_engine("sqlite://")
    from app.ingestion.synthetic import seed_demo
    from app.ml import training

    with dbs.session_scope() as db:
        seed_demo(db, SEASONS, seed=11)
        training.train_all(db, "all", epochs=15, allow_synthetic=True)
    return tmp


@pytest.fixture()
def db(demo_env):
    with dbs.session_scope() as s:
        yield s


@pytest.fixture(scope="session")
def client(demo_env):
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture()
def empty_db():
    """A separate, empty in-memory database (the global engine is restored afterwards)."""
    from app.db.session import make_engine, init_schema
    from sqlalchemy.orm import Session

    eng = make_engine("sqlite://")
    init_schema(eng)
    with Session(eng) as s:
        yield s
