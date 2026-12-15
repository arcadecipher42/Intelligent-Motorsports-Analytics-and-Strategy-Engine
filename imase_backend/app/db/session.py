from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.db.models import Base, SchemaInfo

SCHEMA_VERSION = "1"


def make_engine(url: str | None = None) -> Engine:
    url = url or settings.database_url
    kwargs: dict = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if ":memory:" in url or url == "sqlite://":
            kwargs["poolclass"] = StaticPool
    engine = create_engine(url, future=True, **kwargs)

    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _pragmas(dbapi_conn, _):  # noqa: ANN001
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            cur.close()

    return engine


engine: Engine | None = None
SessionLocal: sessionmaker[Session] | None = None


def init_engine(url: str | None = None) -> Engine:
    """(Re)initialise the global engine and create the schema if needed."""
    global engine, SessionLocal
    if url is None:
        settings.ensure_dirs()
    engine = make_engine(url)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    init_schema(engine)
    return engine


def init_schema(eng: Engine) -> None:
    """Reliable schema initialisation: create missing tables and record a schema version.

    A schema-version mismatch raises instead of silently running against an old layout.
    Use Alembic if you later need in-place upgrades.
    """
    Base.metadata.create_all(eng)
    with Session(eng) as s:
        row = s.get(SchemaInfo, "version")
        if row is None:
            s.add(SchemaInfo(key="version", value=SCHEMA_VERSION))
            s.commit()
        elif row.value != SCHEMA_VERSION:
            raise RuntimeError(
                f"Database schema version {row.value} != expected {SCHEMA_VERSION}. "
                "Delete data/imase.db and re-ingest, or add a migration."
            )


def get_db() -> Iterator[Session]:
    if SessionLocal is None:
        init_engine()
    assert SessionLocal is not None
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    if SessionLocal is None:
        init_engine()
    assert SessionLocal is not None
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
