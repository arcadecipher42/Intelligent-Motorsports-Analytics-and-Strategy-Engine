"""Tyre lap-time forecasting: LSTM, GRU (PyTorch) and a Ridge baseline (scikit-learn).

All models forecast, for horizons h=1..H laps ahead, the lap time *relative to an anchor* (mean of the
last 3 observed laps). Inputs: the last W laps (time-vs-anchor, tyre age, race progress), compound and
track temperature, plus the *known* future tyre age and race progress. Training uses masked loss, so
windows near the end of a stint contribute only the horizons that exist.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import torch
from sklearn.linear_model import Ridge
from torch import nn

from app.core.config import settings
from app.ml.datasets import TyreData

log = logging.getLogger(__name__)

HORIZONS_REPORTED = (1, 3, 5, 10)


class SeqForecaster(nn.Module):
    def __init__(self, kind: str, window: int, horizon: int, hidden: int = 48, layers: int = 2, dropout: float = 0.1):
        super().__init__()
        self.kind, self.window, self.horizon, self.hidden = kind, window, horizon, hidden
        rnn_cls = nn.LSTM if kind == "lstm" else nn.GRU
        self.rnn = rnn_cls(3, hidden, num_layers=layers, batch_first=True, dropout=dropout if layers > 1 else 0.0)
        self.head = nn.Sequential(
            nn.Linear(hidden + 6 + horizon * 2, 96), nn.ReLU(), nn.Dropout(dropout), nn.Linear(96, horizon))

    def forward(self, seq, static, fut):
        out, _ = self.rnn(seq)
        z = torch.cat([out[:, -1, :], static, fut.flatten(1)], dim=1)
        return self.head(z)


def _tensors(d: TyreData):
    return (torch.from_numpy(d.x_seq), torch.from_numpy(d.x_static), torch.from_numpy(d.x_fut),
            torch.from_numpy(d.y), torch.from_numpy(d.mask.astype(np.float32)))


def masked_metrics(pred: np.ndarray, d: TyreData) -> dict[str, Any]:
    """MAE/RMSE/R² on anchor-relative lap-time change, plus per-horizon errors, over masked targets."""
    m = d.mask
    err = (pred - d.y)[m]
    y = d.y[m]
    mae = float(np.mean(np.abs(err))) if err.size else float("nan")
    rmse = float(np.sqrt(np.mean(err**2))) if err.size else float("nan")
    ss_tot = float(np.sum((y - y.mean()) ** 2)) if y.size else 0.0
    r2 = float(1.0 - np.sum(err**2) / ss_tot) if ss_tot > 0 else float("nan")
    hz = []
    for h in HORIZONS_REPORTED:
        if h > pred.shape[1]:
            continue
        mh = m[:, h - 1]
        e = (pred[:, h - 1] - d.y[:, h - 1])[mh]
        hz.append({"horizon": h, "mae": float(np.mean(np.abs(e))) if e.size else None,
                   "rmse": float(np.sqrt(np.mean(e**2))) if e.size else None, "n": int(mh.sum())})
    return {"mae": mae, "rmse": rmse, "r2": r2, "n_targets": int(m.sum()), "horizons": hz}


def persistence_mae(d: TyreData) -> float:
    """Reference: predict 'no change from the anchor' (delta = 0)."""
    m = d.mask
    return float(np.mean(np.abs(d.y[m]))) if m.any() else float("nan")


@dataclass
class TrainResult:
    model: Any
    history: list[dict]
    val_residual_q: dict[str, list[float]]  # per-horizon 2.5% / 97.5% residual quantiles (validation set)


def train_seq_model(kind: str, train: TyreData, val: TyreData, epochs: int = 80, lr: float = 3e-3,
                    batch: int = 128, patience: int = 12, seed: int | None = None) -> TrainResult:
    seed = settings.random_seed if seed is None else seed
    torch.manual_seed(seed)
    np.random.seed(seed)
    torch.set_num_threads(max(1, min(2, torch.get_num_threads())))
    W, H = train.x_seq.shape[1], train.y.shape[1]
    model = SeqForecaster(kind, W, H)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.ReduceLROnPlateau(opt, factor=0.5, patience=4)
    tr, va = _tensors(train), _tensors(val)
    n = len(train)
    best, best_state, bad, hist = float("inf"), None, 0, []

    def loss_fn(pred, y, mk):
        return (nn.functional.smooth_l1_loss(pred, y, reduction="none", beta=0.25) * mk).sum() / mk.sum().clamp(min=1)

    for ep in range(1, epochs + 1):
        model.train()
        perm = torch.randperm(n)
        tot = 0.0
        for i in range(0, n, batch):
            ix = perm[i:i + batch]
            opt.zero_grad()
            loss = loss_fn(model(tr[0][ix], tr[1][ix], tr[2][ix]), tr[3][ix], tr[4][ix])
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            opt.step()
            tot += float(loss.detach()) * len(ix)
        model.eval()
        with torch.no_grad():
            vloss = float(loss_fn(model(va[0], va[1], va[2]), va[3], va[4]))
        sched.step(vloss)
        hist.append({"epoch": ep, "train_loss": tot / n, "val_loss": vloss})
        if vloss < best - 1e-5:
            best, bad = vloss, 0
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
        else:
            bad += 1
            if bad >= patience:
                break
    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()
    pred_val = predict_deltas(model, val)
    q = _residual_quantiles(pred_val, val)
    return TrainResult(model, hist, q)


def _residual_quantiles(pred: np.ndarray, d: TyreData) -> dict[str, list[float]]:
    lo, hi = [], []
    for h in range(pred.shape[1]):
        r = (d.y[:, h] - pred[:, h])[d.mask[:, h]]
        if r.size >= 10:
            lo.append(float(np.quantile(r, 0.025)))
            hi.append(float(np.quantile(r, 0.975)))
        else:
            lo.append(float("nan"))
            hi.append(float("nan"))
    # fill gaps by carrying the last known value forward (monotone widening is typical)
    for arr in (lo, hi):
        last = next((v for v in arr if not np.isnan(v)), 0.0)
        for i, v in enumerate(arr):
            if np.isnan(v):
                arr[i] = last
            else:
                last = v
    return {"lo": lo, "hi": hi}


@torch.no_grad()
def predict_deltas(model: SeqForecaster, d: TyreData) -> np.ndarray:
    model.eval()
    seq, st, fut, _, _ = _tensors(d)
    return model(seq, st, fut).numpy()


# ---------------------------------------------------------------- baseline (Ridge per horizon)
def _ridge_features(d: TyreData, h: int) -> np.ndarray:
    age_h = d.x_fut[:, h, 0] * 40.0
    fuel_h = d.x_fut[:, h, 1]
    last_age = d.x_seq[:, -1, 1] * 40.0
    dl = d.x_seq[:, :, 0]
    slope_in = (dl[:, -1] - dl[:, 0]) / max(dl.shape[1] - 1, 1)
    comp = d.x_static[:, :5]
    return np.column_stack([age_h - last_age, fuel_h - d.x_seq[:, -1, 2], (age_h - last_age) ** 2,
                            slope_in, comp * (age_h - last_age)[:, None], comp, d.x_static[:, 5]])


class RidgeBaseline:
    """Linear model: lap-time change vs tyre-age/fuel progress, one Ridge per horizon (L2)."""

    def __init__(self, alpha: float = 1.0):
        self.alpha = alpha
        self.models: list[Ridge | None] = []

    def fit(self, d: TyreData) -> "RidgeBaseline":
        H = d.y.shape[1]
        self.models = []
        for h in range(H):
            mk = d.mask[:, h]
            if mk.sum() < 20:
                self.models.append(None)
                continue
            self.models.append(Ridge(alpha=self.alpha).fit(_ridge_features(d.subset(np.where(mk)[0]), h), d.y[mk, h]))
        return self

    def predict(self, d: TyreData) -> np.ndarray:
        H = d.y.shape[1]
        out = np.zeros((len(d), H), dtype=np.float32)
        last_ok = None
        for h in range(H):
            m = self.models[h]
            if m is None:
                if last_ok is not None:
                    out[:, h] = out[:, h - 1]
                continue
            out[:, h] = m.predict(_ridge_features(d, h))
            last_ok = h
        return out


def fit_baseline(train: TyreData, val: TyreData) -> tuple[RidgeBaseline, float]:
    best, best_a, best_err = None, 1.0, float("inf")
    for a in (0.1, 1.0, 10.0, 100.0):
        mdl = RidgeBaseline(a).fit(train)
        err = masked_metrics(mdl.predict(val), val)["mae"]
        if err < best_err:
            best, best_a, best_err = mdl, a, err
    return best, best_a  # type: ignore[return-value]


# ---------------------------------------------------------------- persistence
def save_seq_model(model: SeqForecaster, path: Path, extra: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"state": model.state_dict(), "kind": model.kind, "window": model.window,
                "horizon": model.horizon, "hidden": model.hidden, "extra": extra}, path)


def load_seq_model(path: Path) -> tuple[SeqForecaster, dict]:
    ck = torch.load(path, map_location="cpu", weights_only=False)
    m = SeqForecaster(ck["kind"], ck["window"], ck["horizon"], hidden=ck["hidden"])
    m.load_state_dict(ck["state"])
    m.eval()
    return m, ck.get("extra", {})


def save_baseline(model: RidgeBaseline, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, path)


def load_baseline(path: Path) -> RidgeBaseline:
    return joblib.load(path)


def measure_latency_ms(model: SeqForecaster | RidgeBaseline, d: TyreData, n: int = 50) -> float:
    n = min(n, len(d))
    if n == 0:
        return float("nan")
    one = [d.subset(np.array([i])) for i in range(n)]
    t0 = time.perf_counter()
    for x in one:
        if isinstance(model, SeqForecaster):
            predict_deltas(model, x)
        else:
            model.predict(x)
    return (time.perf_counter() - t0) / n * 1000.0
