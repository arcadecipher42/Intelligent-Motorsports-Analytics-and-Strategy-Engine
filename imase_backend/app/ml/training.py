"""Training orchestration: builds datasets, trains, evaluates on held-out (chronologically later)
races, saves artifacts and stores *measured* metrics. Nothing here hard-codes a metric."""
from __future__ import annotations

import logging
from typing import Callable

import numpy as np
from sqlalchemy.orm import Session

from app.core.config import settings
from app.ml import datasets as ds
from app.ml import registry
from app.ml import safety_car as sc
from app.ml import tyre
from app.processing import stats
from app.processing.source import effective_source

log = logging.getLogger(__name__)
Progress = Callable[[str], None]


class TrainingError(RuntimeError):
    pass


def _status_for(source: str) -> str:
    return "Trained model" if source == "real" else "Demo model"


def _check_source(db: Session, allow_synthetic: bool) -> str:
    source = effective_source(db)
    if source == "synthetic" and not allow_synthetic:
        raise TrainingError(
            "Only synthetic demo data is in the database. Ingest real data first, or pass "
            "allow_synthetic=true to train clearly-labelled demo models.")
    return source


def train_tyre_models(db: Session, epochs: int = 80, allow_synthetic: bool = False,
                      progress: Progress = lambda _: None) -> dict:
    source = _check_source(db, allow_synthetic)
    laps = stats.load_laps_df(db, source)
    if laps.empty:
        raise TrainingError("No lap data available. Ingest data first.")
    progress("Building tyre windows")
    data = ds.build_tyre_windows(laps)
    if len(data) < 200:
        raise TrainingError(f"Only {len(data)} training windows available; need more lap data (>= 200).")
    tr_i, va_i, te_i = ds.chronological_split(data.meta)
    train, val, test = data.subset(tr_i), data.subset(va_i), data.subset(te_i)
    if len(test) == 0 or len(val) == 0:
        raise TrainingError("Chronological split produced an empty validation or test set.")
    n_races = int(data.meta["race_id"].nunique())
    persistence = tyre.persistence_mae(test)
    out: dict = {"source": source, "windows": len(data), "races": n_races}

    for kind, label, arch in (
        ("lstm", "LSTM Sequence Forecaster", f"2-layer LSTM (48 hidden) over last {settings.tyre_window_laps} laps + known future tyre age/fuel covariates"),
        ("gru", "GRU Temporal Regressor", f"2-layer GRU (48 hidden) over last {settings.tyre_window_laps} laps + known future tyre age/fuel covariates"),
    ):
        progress(f"Training {kind.upper()} ({len(train)} train / {len(val)} val windows)")
        res = tyre.train_seq_model(kind, train, val, epochs=epochs)
        met = tyre.masked_metrics(tyre.predict_deltas(res.model, test), test)
        latency = tyre.measure_latency_ms(res.model, test)
        path = settings.model_dir / f"tyre_{kind}.pt"
        tyre.save_seq_model(res.model, path, {"residual_q": res.val_residual_q,
                                              "window": settings.tyre_window_laps, "horizon": settings.tyre_horizon_laps})
        registry.register(
            db, key=f"tyre_{kind}", family="tyre", name=label, architecture=arch, status=_status_for(source),
            data_source=source,
            metrics={**met, "persistence_mae": persistence, "latency_ms": latency,
                     "epochs_run": len(res.history), "best_val_loss": min(h["val_loss"] for h in res.history),
                     "residual_q": res.val_residual_q},
            params={"window": settings.tyre_window_laps, "horizon": settings.tyre_horizon_laps, "hidden": 48,
                    "seed": settings.random_seed, "fuel_effect": settings.fuel_effect_sec_per_lap},
            artifact_path=str(path), n_train=len(train), n_val=len(val), n_test=len(test),
            message=f"{n_races} races, chronological 70/15/15 split")
        out[kind] = {"mae": met["mae"], "rmse": met["rmse"], "r2": met["r2"]}

    progress("Fitting Ridge baseline")
    base, alpha = tyre.fit_baseline(train, val)
    met = tyre.masked_metrics(base.predict(test), test)
    path = settings.model_dir / "tyre_baseline.joblib"
    tyre.save_baseline(base, path)
    registry.register(
        db, key="tyre_baseline", family="tyre", name="Baseline Ridge Regression",
        architecture="L2 linear regression per horizon (tyre-age/fuel progress, compound, track temp)",
        status=_status_for(source), data_source=source,
        metrics={**met, "persistence_mae": persistence, "latency_ms": tyre.measure_latency_ms(base, test)},
        params={"alpha": alpha}, artifact_path=str(path), n_train=len(train), n_val=len(val), n_test=len(test),
        message="Reference model for the neural forecasters")
    out["baseline"] = {"mae": met["mae"], "rmse": met["rmse"], "r2": met["r2"]}
    out["persistence_mae"] = persistence
    registry.clear_cache()
    return out


def train_safety_car_models(db: Session, allow_synthetic: bool = False,
                            progress: Progress = lambda _: None) -> dict:
    source = _check_source(db, allow_synthetic)
    laps = stats.load_laps_df(db, source)
    if laps.empty:
        raise TrainingError("No lap data available. Ingest data first.")
    progress("Building Safety Car feature rows")
    rows = ds.build_sc_rows(laps, for_training=True)
    if rows.empty or rows["race_id"].nunique() < 6:
        raise TrainingError("Need lap data from at least 6 races to train Safety Car models.")
    out: dict = {"source": source, "rows": len(rows), "races": int(rows["race_id"].nunique())}
    window = settings.safety_car_window_laps
    for target, tag, label in (("y_sc", "sc", "Safety Car"), ("y_vsc", "vsc", "Virtual Safety Car")):
        if rows[target].sum() < 5:
            out[tag] = {"skipped": f"only {int(rows[target].sum())} positive laps"}
            progress(f"{label}: too few positive examples, skipped")
            continue
        progress(f"Training {label} classifiers")
        res = sc.train_target(rows, target, settings.model_dir, tag)
        for r in res["results"]:
            registry.register(
                db, key=f"{tag}_{r['algorithm']}", family="safety_car",
                name=f"{label} Risk — {r['name']}",
                architecture=f"{r['name']} on {len(sc.SC_FEATURES)} lap-level features; label: {label} starts within next {window} laps",
                status=_status_for(source), data_source=source,
                metrics={"test": r["test"], "val": r["val"], "importance": r["importance"],
                         "is_primary": r["algorithm"] == res["primary"], "split": res["split"]},
                params={"target": target, "window": window, "threshold": r["threshold"],
                        "class_weight": "balanced"},
                artifact_path=r["artifact_path"], n_train=res["n_train"], n_val=res["n_val"], n_test=res["n_test"],
                message="Threshold chosen on validation races; metrics are on later (test) races")
        out[tag] = {"primary": res["primary"],
                    "test": {r["algorithm"]: {k: r["test"][k] for k in ("roc_auc", "pr_auc", "f1")} for r in res["results"]}}
    registry.clear_cache()
    return out


def train_all(db: Session, kind: str = "all", epochs: int = 80, allow_synthetic: bool = False,
              progress: Progress = lambda _: None) -> dict:
    result: dict = {}
    if kind in ("all", "tyre"):
        result["tyre"] = train_tyre_models(db, epochs, allow_synthetic, progress)
    if kind in ("all", "safety_car"):
        result["safety_car"] = train_safety_car_models(db, allow_synthetic, progress)
    return result
