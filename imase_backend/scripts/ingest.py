"""Ingest real F1 data (Jolpica + FastF1) into the database. Requires internet access.

python scripts/ingest.py --seasons 2023 2024
python scripts/ingest.py --seasons 2024 --rounds 1 2 3 --no-telemetry
"""

import argparse
import json

from _common import bootstrap, dbs

from app.ingestion import pipeline


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--seasons", type=int, nargs="+", required=True)
    ap.add_argument("--rounds", type=int, nargs="*", default=None)
    ap.add_argument(
        "--no-telemetry",
        action="store_true",
        help="skip FastF1 car-data download (faster)",
    )
    ap.add_argument(
        "--jolpica-only",
        action="store_true",
        help="skip FastF1 entirely (no tyre compounds/weather/telemetry; no F1 account prompt)",
    )
    ap.add_argument(
        "--force", action="store_true", help="re-ingest races that are already stored"
    )
    a = ap.parse_args()
    bootstrap()
    loader = None
    if a.jolpica_only:

        def loader(*_args, **_kw):
            raise RuntimeError("FastF1 skipped (--jolpica-only)")

    with dbs.session_scope() as db:
        out = pipeline.ingest_seasons(
            db,
            a.seasons,
            a.rounds or None,
            not a.no_telemetry,
            a.force,
            progress=print,
            session_loader=loader,
        )
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
