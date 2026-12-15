"""Fill the database with SYNTHETIC demo races (clearly labelled data_source='synthetic').

For trying the app offline. Real data, once ingested, always takes precedence over synthetic data.

  python scripts/seed_demo.py --seasons 2023 2024 2025 2026 --train
"""
import argparse
import json

from _common import bootstrap, dbs

from app.ingestion.synthetic import seed_demo
from app.ml import training


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seasons", type=int, nargs="+", default=[2022, 2023, 2024, 2025, 2026])
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--train", action="store_true", help="also train demo models on the synthetic data")
    ap.add_argument("--epochs", type=int, default=60)
    a = ap.parse_args()
    bootstrap()
    with dbs.session_scope() as db:
        out = seed_demo(db, a.seasons, a.seed, print)
        if a.train:
            out["training"] = training.train_all(db, "all", a.epochs, True, print)
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
