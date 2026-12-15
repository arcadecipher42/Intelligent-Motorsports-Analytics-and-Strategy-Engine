"""Model registry: metadata in the database, artifacts on disk, lazy in-process loading."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db import models as m
from app.ml import safety_car as sc
from app.ml import tyre

_cache: dict[tuple[str, float], Any] = {}


def register(db: Session, *, key: str, family: str, name: str, architecture: str, status: str, data_source: str,
             metrics: dict, params: dict, artifact_path: Optional[str], n_train: int, n_val: int, n_test: int,
             message: str = "") -> m.ModelMetadata:
    db.execute(update(m.ModelMetadata).where(m.ModelMetadata.key == key).values(is_active=False))
    row = m.ModelMetadata(key=key, family=family, name=name, architecture=architecture, status=status,
                          data_source=data_source, is_active=True, metrics=metrics, params=params,
                          artifact_path=artifact_path, n_train=n_train, n_val=n_val, n_test=n_test,
                          trained_at=datetime.now(timezone.utc), message=message)
    db.add(row)
    db.flush()
    return row


def active(db: Session, key: str) -> Optional[m.ModelMetadata]:
    return db.scalar(select(m.ModelMetadata).where(m.ModelMetadata.key == key, m.ModelMetadata.is_active.is_(True))
                     .order_by(m.ModelMetadata.id.desc()))


def active_family(db: Session, family: str) -> list[m.ModelMetadata]:
    return list(db.scalars(select(m.ModelMetadata).where(m.ModelMetadata.family == family,
                                                         m.ModelMetadata.is_active.is_(True))))


def _cached(path: str, loader):
    mt = os.path.getmtime(path)
    k = (path, mt)
    if k not in _cache:
        for old in [c for c in _cache if c[0] == path]:
            _cache.pop(old, None)
        _cache[k] = loader(Path(path))
    return _cache[k]


def load_seq(meta: m.ModelMetadata):
    return _cached(meta.artifact_path, tyre.load_seq_model) if meta.artifact_path and os.path.exists(meta.artifact_path) else None


def load_baseline(meta: m.ModelMetadata):
    return _cached(meta.artifact_path, tyre.load_baseline) if meta.artifact_path and os.path.exists(meta.artifact_path) else None


def load_sc(meta: m.ModelMetadata):
    return _cached(meta.artifact_path, sc.load) if meta.artifact_path and os.path.exists(meta.artifact_path) else None


def clear_cache() -> None:
    _cache.clear()
