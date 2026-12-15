"""Train the tyre (LSTM/GRU) and Safety Car (LR/RF/GB) models on stored data and register the results.

Trains on REAL data only unless --allow-synthetic is passed (models are then labelled "Demo model").

  python scripts/train_models.py --kind all --epochs 80
"""
import argparse
import json

from _common import bootstrap, dbs

from app.ml import training


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kind", choices=["all", "tyre", "safety_car"], default="all")
    ap.add_argument("--epochs", type=int, default=80)
    ap.add_argument("--allow-synthetic", action="store_true")
    a = ap.parse_args()
    bootstrap()
    with dbs.session_scope() as db:
        out = training.train_all(db, a.kind, a.epochs, a.allow_synthetic, print)
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
