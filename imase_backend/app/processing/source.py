"""Which data source is "live" for analytics: real data always wins over synthetic demo data."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import models as m


def effective_source(db: Session) -> str:
    """'real' if any real race has lap data, else 'synthetic' if any synthetic race has, else 'real'."""
    real = db.scalar(select(func.count()).select_from(m.Race).where(m.Race.data_source == "real", m.Race.has_laps))
    if real:
        return "real"
    syn = db.scalar(select(func.count()).select_from(m.Race).where(m.Race.data_source == "synthetic", m.Race.has_laps))
    return "synthetic" if syn else "real"


def get_meta(db: Session, key: str) -> str | None:
    row = db.get(m.SchemaInfo, key)
    return row.value if row else None


def set_meta(db: Session, key: str, value: str) -> None:
    row = db.get(m.SchemaInfo, key)
    if row is None:
        db.add(m.SchemaInfo(key=key, value=value))
    else:
        row.value = value
