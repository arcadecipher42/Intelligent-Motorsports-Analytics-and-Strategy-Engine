"""Tyre analytics: observed stint laps + LSTM/GRU/baseline forecasts for a historical stint."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db import models as m
from app.ml import datasets as ds
from app.ml import registry, tyre
from app.services import catalog
from app.services.errors import DataUnavailable, NotFound
from app.services.strategy_service import COMPOUNDS, build_context
from app.strategy import engine


def _models(db: Session):
    out = {}
    for k in ("lstm", "gru"):
        meta = registry.active(db, f"tyre_{k}")
        loaded = registry.load_seq(meta) if meta else None
        if loaded:
            out[k] = (loaded[0], loaded[1], meta)
    meta = registry.active(db, "tyre_baseline")
    base = registry.load_baseline(meta) if meta else None
    return out, base


def _clean_laps(rows: list[m.Lap]) -> list[m.Lap]:
    return [r for r in rows if r.lap_time_sec is not None and r.is_accurate and not r.deleted and not r.is_pit_in
            and not r.is_pit_out and r.lap_number > 1 and str(r.track_status) == "1" and r.tyre_age is not None]


def compound_comparison(ctx: engine.StrategyContext, max_age: int = 30) -> list[dict]:
    pts = []
    for age in range(1, max_age + 1):
        pt = {"tyre_age": age}
        for comp, key in (("SOFT", "soft"), ("MEDIUM", "medium"), ("HARD", "hard"), ("INTER", "inter")):
            pt[key] = round(engine.lap_time(ctx, comp, age, age), 3) if comp in ctx.tyres else None
        pts.append(pt)
    return pts


def get_analytics(db: Session, season: int, race_id: str, driver_id: str, compound: str, tyre_age: int) -> dict:
    race = catalog.resolve_race(db, season, race_id)
    driver = catalog.get_driver(db, driver_id)
    if compound not in COMPOUNDS:
        raise NotFound(f"Unknown compound {compound}")
    ctx = build_context(db, race, driver.id)
    if compound not in ctx.tyres:
        raise DataUnavailable(f"No tyre statistics for {compound} at this circuit or globally.", "insufficient_tyre_data")
    models, baseline = _models(db)
    if not models:
        raise DataUnavailable("Tyre models are not trained yet. POST /api/v1/admin/train (or run scripts/train_models.py).",
                              "models_not_trained")
    W, H = settings.tyre_window_laps, settings.tyre_horizon_laps
    notes: list[str] = []

    # ---- locate the driver's stint on this compound
    stints = list(db.scalars(select(m.TyreStint).where(m.TyreStint.race_id == race.id, m.TyreStint.driver_id == driver.id,
                                                       m.TyreStint.compound == compound).order_by(m.TyreStint.stint_number)))
    stint = max(stints, key=lambda s: s.end_lap - s.start_lap) if stints else None
    laps: list[m.Lap] = []
    if stint:
        laps = list(db.scalars(select(m.Lap).where(m.Lap.race_id == race.id, m.Lap.driver_id == driver.id,
                                                   m.Lap.stint == stint.stint_number).order_by(m.Lap.lap_number)))
    known = [r for r in laps if r.tyre_age is not None and r.tyre_age <= tyre_age]  # only what is known by `tyre_age`
    clean = _clean_laps(known)

    basis, used = "parametric", []
    forecast: dict[str, np.ndarray | None] = {"lstm": None, "gru": None, "base": None}
    anchor = None
    cur_age = int(known[-1].tyre_age) if known else tyre_age  # latest lap known by the requested age (clean or not)
    last_age = cur_age  # age of the last *clean* observed lap (set below when a window is available)
    if stint and len(clean) >= W:
        lap_nos = np.array([r.lap_number for r in clean])
        ages = np.array([r.tyre_age for r in clean], dtype=float)
        lts = np.array([r.lap_time_sec for r in clean], dtype=float)
        temps = [r.track_temp_c for r in clean if r.track_temp_c is not None]
        seq, st, fut, anchor = ds.make_window(lap_nos, ages, lts, race.total_laps, compound,
                                              float(np.mean(temps)) if temps else None, len(clean) - 1, W, H)
        td = ds.TyreData(seq[None], st[None], fut[None], np.zeros((1, H), np.float32), np.ones((1, H), bool),
                         np.array([anchor], np.float32), pd.DataFrame())
        for k, (mdl, extra, meta) in models.items():
            forecast[k] = anchor + tyre.predict_deltas(mdl, td)[0]
        if baseline is not None:
            forecast["base"] = anchor + baseline.predict(td)[0]
        basis, used = "neural forecast anchored on the last observed laps of this stint", list(models)
        last_age = int(ages[-1])
        bands = {k: models[k][1].get("residual_q") for k in models}
    else:
        notes.append("Fewer than %d clean laps are available for this compound in this race, so the neural models "
                     "(which need a lap history) were not used; the curve is the parametric tyre model." % W)
        bands = {}

    lap_ref = clean[-1].lap_number if clean else tyre_age
    observed = {r.tyre_age: r for r in clean}
    series: list[dict] = []
    fut_ages = [last_age + h for h in range(1, H + 1)]

    # baseline line over observed ages: least-squares fit of the observed laps
    if len(clean) >= 3:
        a_, b_ = np.polyfit([r.tyre_age for r in clean], [r.lap_time_sec for r in clean], 1)
    else:
        a_ = b_ = None
    actual_future = {r.tyre_age: r for r in _clean_laps([r for r in laps if r.tyre_age and r.tyre_age > last_age])}
    first_age = min(observed) if observed else max(1, last_age)
    for age in range(1, cur_age + 1):
        if age in observed:
            obs = observed[age].lap_time_sec
            base = float(a_ * age + b_) if a_ is not None else obs
        else:
            obs = None
            base = float(a_ * age + b_) if a_ is not None else round(engine.lap_time(ctx, compound, age, lap_ref), 3)
        end = age == last_age and obs is not None
        series.append({"lap": age, "tyre_age": age, "observed_lap_sec": round(obs, 3) if obs is not None else None,
                       "lstm_forecast_sec": round(obs, 3) if end else None, "gru_forecast_sec": round(obs, 3) if end else None,
                       "confidence_low_sec": None, "confidence_high_sec": None, "baseline_deg_sec": round(base, 3),
                       "actual_lap_sec": None})
    for i, age in enumerate(fut_ages):
        if age <= cur_age:  # already in the past at the requested age: never present it as a forecast
            continue
        if forecast["lstm"] is not None or forecast["gru"] is not None:
            l_ = forecast["lstm"][i] if forecast["lstm"] is not None else None
            g_ = forecast["gru"][i] if forecast["gru"] is not None else None
            central = l_ if l_ is not None else g_
            rq = (bands.get("lstm") or bands.get("gru") or {})
            lo = central + rq["lo"][i] if rq else None
            hi = central + rq["hi"][i] if rq else None
            bl = forecast["base"][i] if forecast["base"] is not None else float(a_ * age + b_)
        else:  # parametric
            central = engine.lap_time(ctx, compound, age, lap_ref + (age - last_age))
            l_ = g_ = None
            lo = hi = None
            bl = central
        a_row = actual_future.get(age)
        series.append({"lap": age, "tyre_age": age, "observed_lap_sec": None,
                       "lstm_forecast_sec": round(float(l_), 3) if l_ is not None else None,
                       "gru_forecast_sec": round(float(g_), 3) if g_ is not None else None,
                       "confidence_low_sec": round(float(lo), 3) if lo is not None else None,
                       "confidence_high_sec": round(float(hi), 3) if hi is not None else None,
                       "baseline_deg_sec": round(float(bl), 3),
                       "actual_lap_sec": round(a_row.lap_time_sec, 3) if a_row else None})
        if forecast["lstm"] is None and forecast["gru"] is None:
            series[-1]["lstm_forecast_sec"] = series[-1]["gru_forecast_sec"] = round(float(central), 3)

    def slope_and_avg(key: str):
        pts = [(p["tyre_age"], p[key]) for p in series if p["observed_lap_sec"] is None and p[key] is not None and p["tyre_age"] > last_age]
        if len(pts) < 2:
            return 0.0, 0.0
        x, y = zip(*pts)
        raw = float(np.polyfit(x, y, 1)[0])
        return round(raw + settings.fuel_effect_sec_per_lap, 3), round(float(np.mean(y[:5])), 3)

    l_slope, l_avg = slope_and_avg("lstm_forecast_sec")
    g_slope, g_avg = slope_and_avg("gru_forecast_sec")
    cp = ctx.tyres[compound]
    cliff = int(round(cp.cliff_age)) if cp.cliff_age else last_age + H
    if cp.cliff_source == "extrapolated":
        notes.append("Cliff lap is extrapolated from observed stint lengths (no clear cliff in the data for this compound/circuit).")
    if stint is not None and cur_age < tyre_age:
        notes.append(f"Requested tyre age {tyre_age} exceeds the longest {compound} stint this driver ran in this race "
                     f"({cur_age} laps known), so history and forecast are anchored at age {cur_age}.")
    notes.append("Slopes are the forecast trend plus the assumed fuel effect (≈ degradation per lap).")
    if forecast["lstm"] is not None or forecast["gru"] is not None:
        notes.append("Confidence band = 95% empirical residual interval from validation races (not a model-internal uncertainty).")
    if stint is None:
        notes.append(f"{driver.code} did not run {compound} in this race, so there is no observed history to forecast from.")

    db.add(m.PredictionHistory(kind="tyre", race_id=race.id, driver_id=driver.id, model_key="tyre_lstm" if used else None,
                               request={"compound": compound, "tyre_age": tyre_age},
                               response_summary={"basis": basis, "next5_lstm": l_avg, "cliff": cliff}))
    db.commit()
    return {
        "driver_id": driver.id, "compound": compound, "current_stint_number": stint.stint_number if stint else 0,
        "current_tyre_age": int(cur_age), "cliff_lap_estimate": cliff, "lstm_deg_slope_sec_per_lap": l_slope,
        "gru_deg_slope_sec_per_lap": g_slope, "lstm_next5_avg_sec": l_avg, "gru_next5_avg_sec": g_avg,
        "series": series, "compound_comparison": compound_comparison(ctx), "data_source": race.data_source,
        "forecast_basis": basis, "models_used": used, "notes": notes,
    }
