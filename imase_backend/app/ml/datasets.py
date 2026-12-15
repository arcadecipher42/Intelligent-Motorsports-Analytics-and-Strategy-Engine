"""Leakage-safe dataset construction for the tyre and Safety Car models.

Leakage rules
-------------
* Tyre windows: inputs use only laps <= t of a stint; targets are laps t+1..t+H of the *same* stint.
  Lap times are expressed relative to an *anchor* computed from the last 3 laps of the window (causal).
  No normalisation statistic is fitted on the data (fixed constants only).
* Safety Car rows: every feature at lap L uses laps <= L only. The circuit prior uses only races that
  occurred *strictly earlier* (season, round) than the race being described.
* Splits are chronological by race (season, round), never random.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.core.config import settings
from app.ingestion.transform import classify_track_status
from app.processing import stats

COMPOUNDS = ["SOFT", "MEDIUM", "HARD", "INTER", "WET"]
AGE_SCALE = 40.0
TEMP_REF = 35.0


# ============================================================================ tyre windows
@dataclass
class TyreData:
    x_seq: np.ndarray  # (N, W, 3): lap-minus-anchor [s], age/40, fuel fraction
    x_static: np.ndarray  # (N, 6): compound one-hot (5) + scaled track temp
    x_fut: np.ndarray  # (N, H, 2): future age/40, future fuel fraction
    y: np.ndarray  # (N, H): lap time minus anchor [s] (0 where masked)
    mask: np.ndarray  # (N, H) bool
    anchor: np.ndarray  # (N,)
    meta: pd.DataFrame = field(default_factory=pd.DataFrame)

    def __len__(self) -> int:
        return len(self.anchor)

    def subset(self, idx: np.ndarray) -> "TyreData":
        return TyreData(self.x_seq[idx], self.x_static[idx], self.x_fut[idx], self.y[idx], self.mask[idx],
                        self.anchor[idx], self.meta.iloc[idx].reset_index(drop=True))


def static_vector(compound: str, track_temp: float | None) -> np.ndarray:
    v = np.zeros(len(COMPOUNDS) + 1, dtype=np.float32)
    if compound in COMPOUNDS:
        v[COMPOUNDS.index(compound)] = 1.0
    t = TEMP_REF if track_temp is None or np.isnan(track_temp) else float(track_temp)
    v[-1] = (t - TEMP_REF) / 10.0
    return v


def make_window(lap_nos, ages, lts, total_laps: int, compound: str, track_temp, t: int, W: int, H: int):
    """Inputs for a window ending at index ``t`` of one stint's clean-lap arrays."""
    sl = slice(t - W + 1, t + 1)
    lt_w = np.asarray(lts[sl], dtype=np.float32)
    anchor = float(np.mean(lt_w[-3:]))
    seq = np.stack(
        [lt_w - anchor, np.asarray(ages[sl], dtype=np.float32) / AGE_SCALE,
         np.asarray(lap_nos[sl], dtype=np.float32) / max(total_laps, 1)], axis=1)
    hs = np.arange(1, H + 1, dtype=np.float32)
    fut = np.stack([(ages[t] + hs) / AGE_SCALE, (lap_nos[t] + hs) / max(total_laps, 1)], axis=1).astype(np.float32)
    return seq, static_vector(compound, track_temp), fut, anchor


def build_tyre_windows(laps: pd.DataFrame, W: int | None = None, H: int | None = None) -> TyreData:
    """Build forecasting windows from lap data (``laps`` = stats.load_laps_df output)."""
    W = W or settings.tyre_window_laps
    H = H or settings.tyre_horizon_laps
    clean = laps[stats.clean_mask(laps)]
    xs, xst, xf, ys, ms, an, meta = [], [], [], [], [], [], []
    for (rid, did, stint), g in clean.groupby(["race_id", "driver_id", "stint"]):
        if g["compound"].nunique() != 1 or len(g) < W:
            continue
        g = g.sort_values("lap_number")
        lap_nos = g["lap_number"].to_numpy()
        ages = g["tyre_age"].to_numpy(dtype=float)
        lts = g["lap_time_sec"].to_numpy(dtype=float)
        temp = g["track_temp_c"].mean()
        comp, total = g["compound"].iloc[0], int(g["total_laps"].iloc[0])
        lap_idx = {int(l): i for i, l in enumerate(lap_nos)}
        season, rnd = int(g["season_year"].iloc[0]), int(g["round"].iloc[0])
        for t in range(W - 1, len(g)):
            seq, st, fut, anchor = make_window(lap_nos, ages, lts, total, comp, temp, t, W, H)
            y = np.zeros(H, dtype=np.float32)
            mk = np.zeros(H, dtype=bool)
            for h in range(1, H + 1):
                j = lap_idx.get(int(lap_nos[t]) + h)
                if j is not None:
                    y[h - 1] = lts[j] - anchor
                    mk[h - 1] = True
            if not mk.any():
                continue
            xs.append(seq); xst.append(st); xf.append(fut); ys.append(y); ms.append(mk); an.append(anchor)
            meta.append({"race_id": int(rid), "season": season, "round": rnd, "driver_id": did,
                         "compound": comp, "age": float(ages[t]), "lap": int(lap_nos[t])})
    if not xs:
        return TyreData(np.zeros((0, W, 3), np.float32), np.zeros((0, 6), np.float32),
                        np.zeros((0, H, 2), np.float32), np.zeros((0, H), np.float32),
                        np.zeros((0, H), bool), np.zeros(0, np.float32), pd.DataFrame())
    return TyreData(np.stack(xs), np.stack(xst), np.stack(xf), np.stack(ys), np.stack(ms),
                    np.asarray(an, np.float32), pd.DataFrame(meta))


def chronological_split(meta: pd.DataFrame, fractions=(0.70, 0.15, 0.15)):
    """Split row indices by whole races ordered by (season, round). Returns train/val/test index arrays."""
    races = (meta[["race_id", "season", "round"]].drop_duplicates().sort_values(["season", "round"])["race_id"].tolist())
    n = len(races)
    if n < 3:
        raise ValueError(f"Need at least 3 races for a chronological split, have {n}")
    n_tr = max(1, int(round(n * fractions[0])))
    n_va = max(1, int(round(n * fractions[1])))
    if n_tr + n_va >= n:
        n_tr, n_va = n - 2, 1
    tr, va = set(races[:n_tr]), set(races[n_tr:n_tr + n_va])
    rid = meta["race_id"].to_numpy()
    idx = np.arange(len(meta))
    return (idx[np.isin(rid, list(tr))], idx[np.isin(rid, list(va))],
            idx[~np.isin(rid, list(tr | va))])


# ============================================================================ Safety Car rows
SC_FEATURES = [
    "lap_frac", "lap_number", "laps_remaining", "is_start_phase", "mean_tyre_age", "max_tyre_age",
    "old_tyre_share", "pit_activity_last3", "yellow_share_last3", "position_churn", "track_temp_c",
    "rain_now", "circuit_sc_prior", "circuit_vsc_prior",
]


def race_neutralisation_by_lap(laps: pd.DataFrame) -> dict[int, dict[int, str]]:
    """race_id -> {lap -> GREEN|YELLOW|VSC|SC|RED} (state when at least half the field shows it)."""
    out: dict[int, dict[int, str]] = {}
    for rid, g in laps.groupby("race_id"):
        d: dict[int, str] = {}
        for lap, gg in g.groupby("lap_number"):
            cls = gg["status_class"]
            n = len(cls)
            state = "GREEN"
            for st in ("RED", "SC", "VSC", "YELLOW"):
                if (cls == st).sum() >= max(2, n * 0.5):
                    state = st
                    break
            d[int(lap)] = state
        out[int(rid)] = d
    return out


def circuit_priors(races: pd.DataFrame, nb: dict[int, dict[int, str]]) -> dict[int, tuple[float, float]]:
    """For each race: (SC prior, VSC prior) from strictly earlier races at the same circuit, else from all
    earlier races, else a neutral 0.3 / 0.2 (flagged assumption)."""
    races = races.sort_values(["season_year", "round"]).reset_index(drop=True)
    had_sc = {int(r): any(s == "SC" for s in nb[int(r)].values()) for r in races["race_id"] if int(r) in nb}
    had_vsc = {int(r): any(s == "VSC" for s in nb[int(r)].values()) for r in races["race_id"] if int(r) in nb}
    out = {}
    for i, row in races.iterrows():
        rid, cid = int(row["race_id"]), int(row["circuit_id"])
        prev = races.iloc[:i]
        same = prev[prev["circuit_id"] == cid]["race_id"].astype(int).tolist()
        pool = same if same else prev["race_id"].astype(int).tolist()
        if pool:
            out[rid] = (float(np.mean([had_sc.get(p, False) for p in pool])),
                        float(np.mean([had_vsc.get(p, False) for p in pool])))
        else:
            out[rid] = (0.3, 0.2)
    return out


def build_sc_rows(laps: pd.DataFrame, window: int | None = None, for_training: bool = True) -> pd.DataFrame:
    """One row per (race, lap) with features available at that lap and the future-window labels.

    ``for_training`` drops laps already under neutralisation (onset is the prediction target) and laps
    whose look-ahead window is cut short by the end of the race.
    """
    window = window or settings.safety_car_window_laps
    if laps.empty:
        return pd.DataFrame()
    nb = race_neutralisation_by_lap(laps)
    races = laps.drop_duplicates("race_id")[["race_id", "season_year", "round", "circuit_id", "total_laps"]]
    priors = circuit_priors(races, nb)
    rows = []
    for rid, g in laps.groupby("race_id"):
        rid = int(rid)
        total = int(g["total_laps"].iloc[0]) or int(g["lap_number"].max())
        states = nb[rid]
        g = g.sort_values(["lap_number", "driver_id"])
        pos = g.pivot(index="driver_id", columns="lap_number", values="position")
        by_lap = {int(l): gg for l, gg in g.groupby("lap_number")}
        sc_prior, vsc_prior = priors.get(rid, (0.3, 0.2))
        for lap in sorted(by_lap):
            gg = by_lap[lap]
            if for_training and (states.get(lap, "GREEN") in ("SC", "VSC", "RED") or lap + window > total):
                continue
            recent = [by_lap[l] for l in range(max(1, lap - 2), lap + 1) if l in by_lap]
            rec = pd.concat(recent)
            ages = gg["tyre_age"].dropna()
            churn = 0.0
            if lap > 1 and lap in pos.columns and (lap - 1) in pos.columns:
                both = pos[[lap - 1, lap]].dropna()
                churn = float((both[lap] - both[lap - 1]).abs().mean()) if len(both) else 0.0
            future = [states.get(l, "GREEN") for l in range(lap + 1, lap + window + 1)]
            rows.append({
                "race_id": rid, "season": int(g["season_year"].iloc[0]), "round": int(g["round"].iloc[0]),
                "lap": lap, "lap_frac": lap / total, "lap_number": lap, "laps_remaining": total - lap,
                "is_start_phase": int(lap <= 3),
                "mean_tyre_age": float(ages.mean()) if len(ages) else np.nan,
                "max_tyre_age": float(ages.max()) if len(ages) else np.nan,
                "old_tyre_share": float((ages > 20).mean()) if len(ages) else np.nan,
                "pit_activity_last3": float(rec["is_pit_in"].sum()),
                "yellow_share_last3": float((rec["status_class"] == "YELLOW").mean()),
                "position_churn": churn,
                "track_temp_c": float(gg["track_temp_c"].mean()) if gg["track_temp_c"].notna().any() else np.nan,
                "rain_now": float(gg["rainfall"].fillna(False).astype(float).mean()) if "rainfall" in gg else 0.0,
                "circuit_sc_prior": sc_prior, "circuit_vsc_prior": vsc_prior,
                "y_sc": int(any(s == "SC" for s in future) and states.get(lap, "GREEN") != "SC"),
                "y_vsc": int(any(s == "VSC" for s in future) and states.get(lap, "GREEN") != "VSC"),
                "state_now": states.get(lap, "GREEN"),
            })
    return pd.DataFrame(rows)
