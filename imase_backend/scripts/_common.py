"""Shared bootstrap for the command-line scripts: makes ``app`` importable and opens the database."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.logging import setup_logging  # noqa: E402
from app.db import session as dbs  # noqa: E402


def bootstrap() -> None:
    setup_logging()
    if dbs.engine is None:
        dbs.init_engine()
