"""Derived statistics fitted from stored lap data.

Everything the strategy engine needs (tyre degradation per compound/circuit, compound pace offsets,
driver pace/tyre-management factors, pit-lane loss, SC pit discounts, lap-time noise) is *estimated
from the database* here - nothing is hard-coded except the documented assumptions in ``settings``.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db import models as m
from app.ingestion.transform import classify_track_status
from app.processing.source import effective_source, set_meta

log = logging.getLogger(__name__)

DRY = ("SOFT", "MEDIUM", "HARD")
MIN_STINT_LAPS = 6
OUTLIER_FACTOR = 1.07  # laps slower than 107% of the driver's median clean lap are treated as outliers


# ---------------------------------------------------------------------------- loading
def load_laps_df(db: Session, source: Optional[str] = None, race_ids: Optional[list[int]] = None) -> pd.DataFrame:
    source = source or effective_source(db)
    q = (
        select(
            m.Lap.race_id, m.Lap.driver_id, m.Lap.lap_number, m.Lap.position, m.Lap.lap_time_sec,
            m.Lap.sector1_sec, m.Lap.sector2_sec, m.Lap.sector3_sec, m.Lap.elapsed_sec,
            m.Lap.compound, m.Lap.tyre_age, m.Lap.stint, m.Lap.is_pit_in, m.Lap.is_pit_out,
            m.Lap.track_status, m.Lap.is_accurate, m.Lap.deleted, m.Lap.air_temp_c,
            m.Lap.track_temp_c, m.Lap.humidity_pct, m.Lap.rainfall,
            m.Race.season_year, m.Race.round, m.Race.circuit_id, m.Race.total_laps,
        )
        .join(m.Race, m.Race.id == m.Lap.race_id)
        .where(m.Race.data_source == source)
    )
    if race_ids is not None:
        q = q.where(m.Lap.race_id.in_(race_ids))
    df = pd.read_sql(q, db.connection())
    for c in ("is_pit_in", "is_pit_out", "is_accurate", "deleted"):
        df[c] = df[c].astype(bool)
    df["status_class"] = df["track_status"].map(classify_track_status)
    return df


def clean_mask(df: pd.DataFrame) -> pd.Series:
    """Representative flying laps: timed, accurate, not deleted, green flag, not in/out lap, not lap 1,
    with a known dry-or-wet compound, and not an outlier versus the driver's own median."""
    base = (
        df["lap_time_sec"].notna()
        & df["is_accurate"]
        & ~df["deleted"]
        & ~df["is_pit_in"]
        & ~df["is_pit_out"]
        & (df["lap_number"] > 1)
        & (df["track_status"].astype(str) == "1")
        & df["compound"].notna()
        & df["tyre_age"].notna()
    )
    med = df[base].groupby(["race_id", "driver_id"])["lap_time_sec"].transform("median")
    ok = pd.Series(False, index=df.index)
    ok.loc[base[base].index] = df.loc[base, "lap_time_sec"] <= OUTLIER_FACTOR * med
    return ok


def add_corrected(df: pd.DataFrame) -> pd.DataFrame:
    """Add ``corrected`` = lap time normalised to lap-1 fuel load (assumed fuel effect per lap)."""
    df = df.copy()
    df["corrected"] = df["lap_time_sec"] + settings.fuel_effect_sec_per_lap * (df["lap_number"] - 1)
    return df


# ---------------------------------------------------------------------------- stint fits
EARLY_LAPS = 12  # slope/intercept are fitted on the first N clean laps of a stint (pre-cliff wear phase)


def fit_stints(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Fit corrected lap time vs tyre age on the early (near-linear) part of each stint.

    Returns (stints, lap_resid): per-stint fits, and every clean lap's residual against its stint's
    early-life line (used afterwards to locate/size the tyre cliff).
    """
    d = df[clean_mask(df)]
    rows, res_rows = [], []
    for (rid, did, stint), g in d.groupby(["race_id", "driver_id", "stint"]):
        if len(g) < MIN_STINT_LAPS or g["compound"].nunique() != 1:
            continue
        g = g.sort_values("tyre_age")
        early = g.head(EARLY_LAPS)
        if len(early) < MIN_STINT_LAPS or early["tyre_age"].nunique() < MIN_STINT_LAPS - 1:
            continue
        slope, icpt = np.polyfit(early["tyre_age"].astype(float), early["corrected"].astype(float), 1)
        resid = early["corrected"] - (icpt + slope * early["tyre_age"])
        comp, cid = g["compound"].iloc[0], g["circuit_id"].iloc[0]
        rows.append({
            "race_id": rid, "driver_id": did, "stint": stint, "compound": comp, "circuit_id": cid,
            "slope": float(slope), "intercept": float(icpt), "n": len(early), "mean_age": float(early["tyre_age"].mean()),
            "rstd": float(resid.std(ddof=2)) if len(early) > 3 else np.nan,
        })
        late = g.iloc[EARLY_LAPS:]
        for age, corr in zip(late["tyre_age"], late["corrected"]):
            res_rows.append({"circuit_id": cid, "compound": comp, "age": float(age),
                             "res": float(corr - (icpt + slope * age))})
    return pd.DataFrame(rows), pd.DataFrame(res_rows)


def estimate_cliff(res: pd.DataFrame, cid: int, comp: str) -> tuple[Optional[float], Optional[float]]:
    """Locate the tyre age where mean excess time over the early-life line first exceeds 0.25 s, and fit
    penalty = c*(age-cliff)^1.5 on the laps beyond it. Returns (None, None) if no cliff is observable."""
    if res.empty:
        return None, None
    g = res[(res["circuit_id"] == cid) & (res["compound"] == comp)]
    if len(g) < 12:
        return None, None
    by = g.groupby(g["age"].round().astype(int))["res"].agg(["mean", "count"])
    by = by[by["count"] >= 3]
    hit = by[by["mean"] > 0.25]
    if hit.empty:
        return None, None
    cliff = float(hit.index.min() - 1)
    beyond = g[g["age"] > cliff]
    x = (beyond["age"] - cliff) ** 1.5
    if len(beyond) < 5 or float((x**2).sum()) <= 0:
        return None, None
    c = float((beyond["res"] * x).sum() / (x**2).sum())
    return cliff, float(np.clip(c, 0.01, 0.5))


def _shrink(local: float, n: int, prior: float, k: float = 5.0) -> float:
    return (n * local + k * prior) / (n + k)


# ---------------------------------------------------------------------------- main entry
def recompute_all(db: Session) -> dict:
    """Recompute compound stats, driver stats, race base laps and global scalars."""
    source = effective_source(db)
    df = load_laps_df(db, source)
    if df.empty:
        return {"source": source, "stints": 0}
    df = add_corrected(df)
    stints, lap_res = fit_stints(df)
    if stints.empty:
        log.warning("No fit-able stints (need >=%d clean laps on one compound)", MIN_STINT_LAPS)
        return {"source": source, "stints": 0}

    now = datetime.now(timezone.utc)
    # ---- global (all-circuit) per-compound slope and reference-compound pace offsets
    glob_slope = stints.groupby("compound")["slope"].median().to_dict()

    # pace offset vs MEDIUM: compare fitted intercept (age 0) of two compounds for same driver & race
    offs: dict[tuple[int, str], list[float]] = {}
    piv = stints.groupby(["race_id", "driver_id", "compound"])["intercept"].mean().unstack("compound")
    ref = "MEDIUM" if "MEDIUM" in piv.columns else None
    glob_off: dict[str, float] = {}
    if ref:
        race_circuit = stints.drop_duplicates("race_id").set_index("race_id")["circuit_id"].to_dict()
        for comp in piv.columns:
            if comp == ref:
                continue
            both = piv[[comp, ref]].dropna()
            for (rid, _), row in both.iterrows():
                offs.setdefault((race_circuit[rid], comp), []).append(float(row[comp] - row[ref]))
        for comp in piv.columns:
            vals = [v for (cid, c), lst in offs.items() if c == comp for v in lst]
            glob_off[comp] = float(np.median(vals)) if vals else float("nan")
        glob_off[ref] = 0.0

    # ---- compound stats per circuit
    tstints = pd.read_sql(
        select(m.TyreStint.race_id, m.TyreStint.driver_id, m.TyreStint.compound, m.TyreStint.start_lap,
               m.TyreStint.end_lap, m.TyreStint.start_tyre_age, m.Race.circuit_id)
        .join(m.Race, m.Race.id == m.TyreStint.race_id).where(m.Race.data_source == source),
        db.connection(),
    )
    tstints["len"] = tstints["end_lap"] - tstints["start_lap"] + 1 + tstints["start_tyre_age"]
    db.query(m.CompoundStat).delete()
    n_cs = 0
    for (cid, comp), g in stints.groupby(["circuit_id", "compound"]):
        local = float(np.median(g["slope"]))
        slope = _shrink(local, len(g), glob_slope.get(comp, local))
        local_off = offs.get((cid, comp))
        if comp == ref:
            off = 0.0
        elif local_off:
            off = _shrink(float(np.median(local_off)), len(local_off), glob_off.get(comp, 0.0) if not np.isnan(glob_off.get(comp, np.nan)) else float(np.median(local_off)))
        elif comp in glob_off and not np.isnan(glob_off[comp]):
            off = glob_off[comp]
        else:
            continue  # no honest estimate of this compound's pace -> leave it out
        lens = tstints[(tstints["circuit_id"] == cid) & (tstints["compound"] == comp)]["len"]
        p90 = float(np.percentile(lens, 90)) if len(lens) >= 3 else None
        c_age, c_coeff = estimate_cliff(lap_res, int(cid), comp)
        if c_age is None:  # no cliff observed -> keep an explicit, flagged extrapolation beyond observed stints
            c_age, c_coeff, c_src = p90, settings.default_cliff_coeff, "extrapolated"
        else:
            c_src = "observed"
        db.add(m.CompoundStat(circuit_id=int(cid), compound=comp, deg_slope_sec=max(0.0, slope),
                              pace_offset_sec=off, p90_stint_laps=p90, cliff_age=c_age, cliff_coeff=c_coeff,
                              cliff_source=c_src, n_stints=int(len(g)), updated_at=now))
        n_cs += 1
    db.flush()
    cstat = {(s.circuit_id, s.compound): s for s in db.scalars(select(m.CompoundStat))}

    # ---- residual pace per lap (for race base lap, driver offsets, noise)
    d = df[clean_mask(df)].copy()

    def comp_term(r_circ: int, comp: str) -> Optional[tuple[float, float]]:
        s = cstat.get((r_circ, comp))
        return (s.deg_slope_sec, s.pace_offset_sec) if s else None

    sl, of = [], []
    for cid, comp in zip(d["circuit_id"], d["compound"]):
        t = comp_term(int(cid), comp)
        sl.append(t[0] if t else np.nan)
        of.append(t[1] if t else np.nan)
    d["slope"], d["offset"] = sl, of
    d = d.dropna(subset=["slope", "offset"])
    d["resid"] = d["corrected"] - d["slope"] * d["tyre_age"] - d["offset"]

    # race base lap = field median of residual pace (reference compound, fresh tyre, lap-1 fuel)
    for rid, g in d.groupby("race_id"):
        race = db.get(m.Race, int(rid))
        if race is not None:
            race.base_lap_sec = float(g["resid"].median())

    # ---- driver stats
    d["race_med"] = d.groupby("race_id")["resid"].transform("median")
    d["rel"] = d["resid"] - d["race_med"]
    per_race = d.groupby(["driver_id", "race_id"])["rel"].median().reset_index()
    skill = per_race.groupby("driver_id")["rel"].agg(["mean", "count"])

    stints["circ_slope"] = [cstat[(int(c), comp)].deg_slope_sec if (int(c), comp) in cstat else np.nan
                            for c, comp in zip(stints["circuit_id"], stints["compound"])]
    stints["ratio"] = stints["slope"].clip(lower=0.0) / stints["circ_slope"].replace(0, np.nan)
    ratio = stints.dropna(subset=["ratio"]).groupby("driver_id")["ratio"].agg(["median", "count"])

    ev = pd.read_sql(
        select(m.RaceEvent.race_id, m.RaceEvent.driver_code).join(m.Race, m.Race.id == m.RaceEvent.race_id)
        .where(m.RaceEvent.event_type == "OVERTAKE", m.Race.data_source == source), db.connection())
    n_races_by_driver = d.groupby("driver_id")["race_id"].nunique()
    ot = (ev.groupby("driver_code").size() if not ev.empty else pd.Series(dtype=float))
    ot.index = [str(i).lower() for i in ot.index]
    ot_rate = (ot / n_races_by_driver).dropna()
    ot_rank = ot_rate.rank(pct=True) if len(ot_rate) > 1 else pd.Series(dtype=float)

    db.query(m.DriverStat).delete()
    for did in skill.index:
        n = int(skill.loc[did, "count"])
        sk = float(skill.loc[did, "mean"]) * n / (n + 1.0)
        if did in ratio.index:
            tm = _shrink(float(ratio.loc[did, "median"]), int(ratio.loc[did, "count"]), 1.0)
        else:
            tm = 1.0
        ag = 0.70 + 0.30 * float(ot_rank.get(did, 0.5))
        db.add(m.DriverStat(driver_id=did, skill_offset_sec=sk, tyre_mgmt_factor=float(np.clip(tm, 0.7, 1.3)),
                            aggression_index=ag, n_races=n, updated_at=now))
    db.flush()

    # ---- global scalars: lap-time noise
    rs = stints.dropna(subset=["rstd"])
    sigma = float(np.sqrt(np.average(rs["rstd"] ** 2, weights=rs["n"]))) if len(rs) else float("nan")
    if np.isfinite(sigma):
        set_meta(db, "sigma_lap_sec", f"{sigma:.4f}")
    _pit_ratios(db, df)
    for race in db.scalars(select(m.Race).where(m.Race.data_source == source, m.Race.has_laps)):
        finalise_race(db, race, df)
    db.flush()
    return {"source": source, "stints": int(len(stints)), "compound_stats": n_cs, "drivers": int(len(skill))}


# ---------------------------------------------------------------------------- pit-lane loss
def _stop_losses(df: pd.DataFrame) -> pd.DataFrame:
    """Time lost per stop = (in-lap + out-lap) minus the median lap time of cars that did *not* pit on
    those same laps. Using same-lap field pace makes the figure valid under SC/VSC as well as green."""
    d = df.reset_index(drop=True)
    stay = d[~d["is_pit_in"] & ~d["is_pit_out"] & d["lap_time_sec"].notna() & d["is_accurate"]]
    grp = stay.groupby(["race_id", "lap_number"])["lap_time_sec"]
    ref = grp.median()[grp.count() >= 5]
    by = d.set_index(["race_id", "driver_id", "lap_number"])["lap_time_sec"]
    stat = d.set_index(["race_id", "driver_id", "lap_number"])["status_class"]
    rows = []
    for r in d.loc[d["is_pit_in"], ["race_id", "driver_id", "lap_number"]].itertuples(index=False):
        k_in, k_out = (r.race_id, r.driver_id, r.lap_number), (r.race_id, r.driver_id, r.lap_number + 1)
        if k_out not in by.index or (r.race_id, r.lap_number) not in ref.index or (r.race_id, r.lap_number + 1) not in ref.index:
            continue
        tin, tout = by.get(k_in), by.get(k_out)
        if pd.isna(tin) or pd.isna(tout):
            continue
        loss = (tin - ref[(r.race_id, r.lap_number)]) + (tout - ref[(r.race_id, r.lap_number + 1)])
        rows.append({"race_id": r.race_id, "driver_id": r.driver_id, "lap": int(r.lap_number), "loss": float(loss),
                     "status": stat.get(k_in), "status_out": stat.get(k_out)})
    return pd.DataFrame(rows)


def _pit_ratios(db: Session, df: pd.DataFrame) -> None:
    """Global ratio of pit-lane loss under SC/VSC vs green, estimated from data (when enough stops)."""
    loss = _stop_losses(df)
    if loss.empty:
        return
    green = loss[(loss["status"] == "GREEN") & (loss["status_out"] == "GREEN")]["loss"]
    green = green[(green > 5) & (green < 60)]
    if len(green) < 10:
        return
    g_med = float(green.median())
    for st in ("SC", "VSC"):
        sub = loss[loss["status"] == st]["loss"]
        sub = sub[(sub > -10) & (sub < 60)]
        if len(sub) >= 5:
            set_meta(db, f"pit_ratio_{st}", f"{float(np.clip(sub.median() / g_med, 0.1, 1.0)):.3f}")


def finalise_race(db: Session, race: m.Race, df: Optional[pd.DataFrame] = None) -> None:
    """Estimate the race's green-flag pit-lane loss from its own stops."""
    if df is None:
        df = add_corrected(load_laps_df(db, race.data_source, [race.id]))
    else:
        df = df[df["race_id"] == race.id]
    if df.empty:
        return
    loss = _stop_losses(df)
    if not loss.empty:
        g = loss[(loss["status"] == "GREEN") & (loss["status_out"] == "GREEN") & (loss["loss"] > 5) & (loss["loss"] < 60)]["loss"]
        if len(g) >= 3:
            race.pit_loss_sec = float(g.median())
            race.pit_loss_source = "estimated"
            return
    race.pit_loss_sec = None
    race.pit_loss_source = "default"
