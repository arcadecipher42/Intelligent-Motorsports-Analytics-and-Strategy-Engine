"""Model performance payload: reads stored (measured) evaluation results only."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.config import settings
from app.ml import registry
from app.services.safety_service import primary_models

TYRE_IDS = (("lstm", "LSTM Sequence Forecaster"), ("gru", "GRU Temporal Regressor"), ("baseline", "Baseline Ridge Regression"))


def _tyre(db: Session, mid: str, default_name: str) -> dict:
    md = registry.active(db, f"tyre_{mid}")
    if md is None:
        return {"id": mid, "name": default_name, "architecture": "—", "status": "Not trained", "mae_sec": 0.0, "rmse_sec": 0.0,
                "r2_score": 0.0, "inference_latency_ms": 0.0, "training_samples": "—", "last_validated": "—",
                "horizon_errors": [], "data_source": None, "trained": False,
                "message": "Not trained yet. Run scripts/train_models.py or POST /api/v1/admin/train."}
    mt = md.metrics
    return {
        "id": mid, "name": md.name, "architecture": md.architecture, "status": md.status,
        "mae_sec": round(mt.get("mae") or 0.0, 4), "rmse_sec": round(mt.get("rmse") or 0.0, 4), "r2_score": round(mt.get("r2") or 0.0, 4),
        "inference_latency_ms": round(mt.get("latency_ms") or 0.0, 3),
        "training_samples": f"{md.n_train + md.n_val + md.n_test:,} windows ({md.n_train:,} train / {md.n_val:,} val / {md.n_test:,} test), {md.data_source} data",
        "last_validated": md.trained_at.strftime("%Y-%m-%d %H:%M UTC") + " · chronological held-out races" if md.trained_at else "—",
        "horizon_errors": [{"horizon_lap": f"+{h['horizon']} Lap{'s' if h['horizon'] > 1 else ''}", "mae": round(h["mae"], 4), "rmse": round(h["rmse"], 4)}
                           for h in mt.get("horizons", []) if h.get("mae") is not None],
        "data_source": md.data_source, "trained": True,
        "message": (f"Errors are on lap-time change vs the last observed laps; naive 'no change' MAE on the same test set = "
                    f"{mt.get('persistence_mae', float('nan')):.3f}s. {md.message}"),
    }


def _sc(db: Session, tag: str, label: str) -> dict | None:
    md = primary_models(db, tag)
    if md is None:
        return None
    cands = []
    for c in (x for x in registry.active_family(db, "safety_car") if x.key.startswith(f"{tag}_")):
        t = c.metrics.get("test", {})
        cands.append({"algorithm": c.key[len(tag) + 1:], "name": c.name.split("— ")[-1], "roc_auc": t.get("roc_auc"),
                      "pr_auc": t.get("pr_auc"), "f1": t.get("f1"), "recall": t.get("recall"), "precision": t.get("precision"),
                      "is_primary": bool(c.metrics.get("is_primary")), "reliable": t.get("reliable", False)})
    t, cm = md.metrics.get("test", {}), md.metrics.get("test", {}).get("confusion", {})
    reliable = t.get("reliable", False)
    msg = md.message
    if not reliable:
        msg = (f"Warning: only {t.get('n_pos', 0)} positive laps in the test races — metrics are not statistically meaningful. "
               + msg)
    if md.data_source == "synthetic":
        msg += " Trained on SYNTHETIC demo data: Safety Car timing in it is random, so near-chance scores are expected."
    return {
        "name": md.name, "status": md.status, "precision": round(t.get("precision", 0.0), 4), "recall": round(t.get("recall", 0.0), 4),
        "f1_score": round(t.get("f1", 0.0), 4), "roc_auc": round(t.get("roc_auc") or 0.0, 4), "roc_curve": t.get("roc_curve", []),
        "confusion_matrix": {"tp": cm.get("tp", 0), "fp": cm.get("fp", 0), "fn": cm.get("fn", 0), "tn": cm.get("tn", 0)},
        "accuracy": round(t.get("accuracy", 0.0), 4), "pr_auc": round(t.get("pr_auc") or 0.0, 4),
        "threshold": round(t.get("threshold", 0.5), 4), "positive_rate": round(t.get("positive_rate", 0.0), 4),
        "feature_importance": md.metrics.get("importance", [])[:12], "data_source": md.data_source, "trained": True,
        "target": label, "window_laps": md.params.get("window", settings.safety_car_window_laps), "candidates": cands, "message": msg,
    }


def performance(db: Session) -> dict:
    tyre_models = [_tyre(db, mid, name) for mid, name in TYRE_IDS]
    sc_ = _sc(db, "sc", "SC")
    vsc = _sc(db, "vsc", "VSC")
    if sc_ is None:
        sc_ = {"name": "Safety Car Risk Classifier", "status": "Not trained", "precision": 0.0, "recall": 0.0, "f1_score": 0.0,
               "roc_auc": 0.0, "roc_curve": [], "confusion_matrix": {"tp": 0, "fp": 0, "fn": 0, "tn": 0}, "trained": False,
               "message": "Not trained yet.", "target": "SC", "window_laps": settings.safety_car_window_laps}
    trained = [t for t in [*tyre_models, sc_, vsc] if t and t.get("trained")]
    sources = {t.get("data_source") for t in trained if t.get("data_source")}
    # "synthetic" if any trained model used simulated data; "real" only when every trained model used real data.
    overall = "synthetic" if "synthetic" in sources else ("real" if sources == {"real"} else None)
    return {"tyre_models": tyre_models, "safety_car": sc_, "vsc": vsc, "data_source": overall,
            "any_trained": bool(trained)}
