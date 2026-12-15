"""Recompute derived statistics (tyre slopes, pit loss, driver factors, noise) from stored laps.

  python scripts/recompute_stats.py
"""
import json

from _common import bootstrap, dbs

from app.processing import stats


def main() -> None:
    bootstrap()
    with dbs.session_scope() as db:
        out = stats.recompute_all(db)
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
