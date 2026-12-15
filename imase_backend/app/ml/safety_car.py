"""Safety Car / VSC onset classifiers: Logistic Regression, Random Forest, Gradient Boosting.

Target: "a Safety Car (or VSC) period *starts* within the next N laps" - a probability, never an exact
lap. Class imbalance is handled with balanced class weights (sample weights for Gradient Boosting) and
the decision threshold is chosen on the validation races (max F1), not on the test races.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score, precision_recall_curve,
                             precision_score, recall_score, roc_auc_score, roc_curve)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.utils.class_weight import compute_sample_weight

from app.core.config import settings
from app.ml.datasets import SC_FEATURES

log = logging.getLogger(__name__)

ALGORITHMS = {
    "logistic_regression": "Logistic Regression",
    "random_forest": "Random Forest",
    "gradient_boosting": "Gradient Boosting",
}


def _make(algo: str):
    seed = settings.random_seed
    if algo == "logistic_regression":
        return Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler()),
                         ("clf", LogisticRegression(class_weight="balanced", max_iter=1000, C=0.5))])
    if algo == "random_forest":
        return Pipeline([("imp", SimpleImputer(strategy="median")),
                         ("clf", RandomForestClassifier(n_estimators=300, max_depth=6, min_samples_leaf=5,
                                                        class_weight="balanced_subsample", random_state=seed, n_jobs=2))])
    return Pipeline([("imp", SimpleImputer(strategy="median")),
                     ("clf", GradientBoostingClassifier(n_estimators=150, max_depth=3, learning_rate=0.05,
                                                        subsample=0.8, random_state=seed))])


def split_rows(rows: pd.DataFrame, fractions=(0.70, 0.15, 0.15)):
    races = rows[["race_id", "season", "round"]].drop_duplicates().sort_values(["season", "round"])["race_id"].tolist()
    n = len(races)
    if n < 3:
        raise ValueError(f"Need at least 3 races for a chronological split, have {n}")
    n_tr = max(1, int(round(n * fractions[0])))
    n_va = max(1, int(round(n * fractions[1])))
    if n_tr + n_va >= n:
        n_tr, n_va = n - 2, 1
    tr, va = races[:n_tr], races[n_tr:n_tr + n_va]
    te = races[n_tr + n_va:]
    return (rows[rows["race_id"].isin(tr)], rows[rows["race_id"].isin(va)], rows[rows["race_id"].isin(te)],
            {"train_races": len(tr), "val_races": len(va), "test_races": len(te)})


def prior_shift(y_train: np.ndarray) -> float:
    """log(n_pos/n_neg). Balanced class weights inflate predicted odds by n_neg/n_pos; adding this to the
    logit undoes the re-weighting so probabilities reflect the real base rate."""
    pos = max(float(np.sum(y_train)), 1.0)
    neg = max(float(len(y_train) - np.sum(y_train)), 1.0)
    return float(np.log(pos / neg))


def correct(p: np.ndarray, shift: float) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    return 1.0 / (1.0 + np.exp(-(np.log(p / (1 - p)) + shift)))


def _best_threshold(y: np.ndarray, p: np.ndarray) -> float:
    if y.sum() == 0 or y.sum() == len(y):
        return 0.5
    prec, rec, thr = precision_recall_curve(y, p)
    f1 = 2 * prec[:-1] * rec[:-1] / np.maximum(prec[:-1] + rec[:-1], 1e-12)
    return float(thr[int(np.argmax(f1))]) if len(thr) else 0.5


def evaluate(y: np.ndarray, p: np.ndarray, thr: float) -> dict[str, Any]:
    pred = (p >= thr).astype(int)
    out: dict[str, Any] = {
        "n": int(len(y)), "n_pos": int(y.sum()), "positive_rate": float(y.mean()) if len(y) else 0.0,
        "threshold": float(thr), "reliable": bool(y.sum() >= 5), "accuracy": float((pred == y).mean()) if len(y) else float("nan"),
        "precision": float(precision_score(y, pred, zero_division=0)),
        "recall": float(recall_score(y, pred, zero_division=0)),
        "f1": float(f1_score(y, pred, zero_division=0)),
    }
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    out["confusion"] = {"tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn)}
    if 0 < y.sum() < len(y):
        out["roc_auc"] = float(roc_auc_score(y, p))
        out["pr_auc"] = float(average_precision_score(y, p))
        fpr, tpr, _ = roc_curve(y, p)
        grid = np.linspace(0, 1, 21)
        out["roc_curve"] = [{"fpr": float(f), "tpr": float(t)} for f, t in zip(grid, np.interp(grid, fpr, tpr))]
    else:
        out["roc_auc"] = out["pr_auc"] = None
        out["roc_curve"] = []
    return out


def feature_importance(pipe: Pipeline, features: list[str]) -> list[dict]:
    clf = pipe.named_steps["clf"]
    if hasattr(clf, "feature_importances_"):
        imp = np.asarray(clf.feature_importances_, dtype=float)
    else:
        imp = np.abs(np.asarray(clf.coef_, dtype=float).ravel())
    s = imp.sum()
    imp = imp / s if s > 0 else imp
    return sorted(({"feature": f, "importance": float(v)} for f, v in zip(features, imp)),
                  key=lambda d: -d["importance"])


def train_target(rows: pd.DataFrame, target: str, out_dir: Path, tag: str) -> dict[str, Any]:
    """Train the three candidates for one target ('y_sc' | 'y_vsc'). Returns a result dict."""
    train, val, test, split = split_rows(rows)
    if train[target].nunique() < 2:
        raise ValueError(f"Training set has a single class for {target}; need both positive and negative laps")
    Xtr, ytr = train[SC_FEATURES], train[target].to_numpy()
    Xva, yva = val[SC_FEATURES], val[target].to_numpy()
    Xte, yte = test[SC_FEATURES], test[target].to_numpy()
    results = []
    shift = prior_shift(ytr)
    for algo in ALGORITHMS:
        pipe = _make(algo)
        if algo == "gradient_boosting":
            pipe.fit(Xtr, ytr, clf__sample_weight=compute_sample_weight("balanced", ytr))
        else:
            pipe.fit(Xtr, ytr)
        pva = correct(pipe.predict_proba(Xva)[:, 1], shift)
        pte = correct(pipe.predict_proba(Xte)[:, 1], shift)
        thr = _best_threshold(yva, pva)
        test_m, val_m = evaluate(yte, pte, thr), evaluate(yva, pva, thr)
        path = out_dir / f"sc_{tag}_{algo}.joblib"
        out_dir.mkdir(parents=True, exist_ok=True)
        joblib.dump({"model": pipe, "features": SC_FEATURES, "threshold": thr, "target": target, "prior_shift": shift,
                     "window": settings.safety_car_window_laps}, path)
        results.append({"algorithm": algo, "name": ALGORITHMS[algo], "test": test_m, "val": val_m,
                        "importance": feature_importance(pipe, SC_FEATURES), "threshold": thr,
                        "artifact_path": str(path)})
    # primary = best validation PR-AUC (robust to imbalance); fall back to val F1
    def score(r):
        return (r["val"]["pr_auc"] if r["val"]["pr_auc"] is not None else -1.0, r["val"]["f1"])
    primary = max(results, key=score)
    return {"results": results, "primary": primary["algorithm"], "split": split,
            "n_train": int(len(train)), "n_val": int(len(val)), "n_test": int(len(test))}


def load(path: str | Path) -> dict:
    return joblib.load(path)


def predict_proba(bundle: dict, rows: pd.DataFrame) -> np.ndarray:
    return correct(bundle["model"].predict_proba(rows[bundle["features"]])[:, 1], bundle.get("prior_shift", 0.0))
