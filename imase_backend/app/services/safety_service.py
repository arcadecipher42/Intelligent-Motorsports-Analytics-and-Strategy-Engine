"""Safety Car / VSC onset probabilities per lap for a historical race (features use only laps <= L)."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db import models as m
from app.ml import datasets as ds
from app.ml import registry
from app.ml import safety_car as sc
from app.processing import stats
from app.services import catalog
from app.services.errors import DataUnavailable


def primary_models(db: Session, tag: str):
    cands = [md for md in registry.active_family(db, "safety_car") if md.key.startswith(f"{tag}_")]
    if not cands:
        return None
    prim = [md for md in cands if md.metrics.get("is_primary")]
    return (prim or cands)[0]


_ROWS_CACHE: dict[tuple, "object"] = {}


def lap_rows_for_race(db: Session, race) -> "object":
    """Safety Car feature rows for one race. Building them scans every stored lap (circuit priors need the
    earlier races), so the result is cached per (engine, race, data source, number of stored laps); any
    ingestion changes the lap count and therefore invalidates the entry."""
    n_laps = db.scalar(select(func.count()).select_from(m.Lap)) or 0
    key = (id(db.get_bind()), race.id, race.data_source, int(n_laps))
    if key in _ROWS_CACHE:
        return _ROWS_CACHE[key]
    laps = stats.load_laps_df(db, race.data_source)
    if laps.empty:
        return None
    rows = ds.build_sc_rows(laps, for_training=False)
    out = rows[rows["race_id"] == race.id].sort_values("lap").reset_index(drop=True)
    if len(_ROWS_CACHE) > 64:
        _ROWS_CACHE.clear()
    _ROWS_CACHE[key] = out
    return out


def forecast(db: Session, season: int, race_id: str) -> dict:
    race = catalog.resolve_race(db, season, race_id)
    if not race.has_laps:
        raise DataUnavailable("This race has no lap data yet.", "no_lap_data")
    sc_meta = primary_models(db, "sc")
    if sc_meta is None:
        raise DataUnavailable("Safety Car models are not trained yet.", "models_not_trained")
    rows = lap_rows_for_race(db, race)
    if rows is None or rows.empty:
        raise DataUnavailable("No lap rows for this race.", "no_lap_data")
    sc_bundle = registry.load_sc(sc_meta)
    if sc_bundle is None:
        raise DataUnavailable("Safety Car model artifact is missing on disk; retrain.", "models_not_trained")
    p_sc = sc.predict_proba(sc_bundle, rows)
    vsc_meta = primary_models(db, "vsc")
    vsc_bundle = registry.load_sc(vsc_meta) if vsc_meta else None
    p_vsc = sc.predict_proba(vsc_bundle, rows) if vsc_bundle else None
    pts = [{"lap": int(lap), "probability_pct": round(float(a) * 100, 1),
            "vsc_pct": round(float(p_vsc[i]) * 100, 1) if p_vsc is not None else 0.0}
           for i, (lap, a) in enumerate(zip(rows["lap"], p_sc))]
    out = {"race_id": race.slug, "season": race.season_year, "window_laps": settings.safety_car_window_laps,
           "model_key": sc_meta.key, "data_source": race.data_source, "points": pts}
    if p_vsc is None:
        out["note"] = ("Probability that a Safety Car starts within the next N laps given information available at that lap "
                       "(not the exact lap). No VSC model is trained (too few VSC events), so vscPct is 0 and means 'unavailable'.")
    return out
