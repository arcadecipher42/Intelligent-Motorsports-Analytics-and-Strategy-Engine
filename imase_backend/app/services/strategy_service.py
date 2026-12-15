"""Builds a StrategyContext from the database and runs the engine."""
from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db import models as m
from app.ml import registry
from app.processing.source import effective_source, get_meta
from app.schemas.api import StrategySimulationInput
from app.services import catalog
from app.services.errors import DataUnavailable
from app.strategy import engine

COMPOUNDS = ("SOFT", "MEDIUM", "HARD", "INTER", "WET")


def build_context(db: Session, race: m.Race, driver_id: str) -> engine.StrategyContext:
    stats = {c.compound: c for c in db.scalars(select(m.CompoundStat).where(m.CompoundStat.circuit_id == race.circuit_id))}
    glob: dict[str, list[m.CompoundStat]] = {}
    for c in db.scalars(select(m.CompoundStat)):
        glob.setdefault(c.compound, []).append(c)
    tyres: dict[str, engine.TyreParams] = {}
    for comp in COMPOUNDS:
        if comp in stats:
            c = stats[comp]
            tyres[comp] = engine.TyreParams(c.deg_slope_sec, c.pace_offset_sec, c.cliff_age, c.cliff_coeff or settings.default_cliff_coeff,
                                            c.cliff_source, c.n_stints, "circuit")
        elif comp in glob:
            g = glob[comp]
            ages = [x.cliff_age for x in g if x.cliff_age]
            tyres[comp] = engine.TyreParams(float(np.median([x.deg_slope_sec for x in g])), float(np.median([x.pace_offset_sec for x in g])),
                                            float(np.median(ages)) if ages else None, settings.default_cliff_coeff, "extrapolated",
                                            sum(x.n_stints for x in g), "global")
    if not tyres:
        raise DataUnavailable("No tyre statistics yet. Ingest (or seed) data and run `scripts/recompute_stats.py`.", "no_stats")

    ds = db.get(m.DriverStat, driver_id.lower())
    sigma = get_meta(db, "sigma_lap_sec")
    ratio_sc, ratio_vsc = get_meta(db, "pit_ratio_SC"), get_meta(db, "pit_ratio_VSC")
    prof = catalog.circuit_profiles(db).get(race.circuit_id, {})
    wk = catalog.race_to_weekend(db, race, prof)
    notes = []
    if ds is None:
        notes.append(f"No driver statistics for {driver_id}; neutral pace offset and tyre-management factor were used.")
    return engine.StrategyContext(
        base_lap=race.base_lap_sec or wk["base_lap_time_sec"], driver_offset=ds.skill_offset_sec if ds else 0.0,
        tyre_mgmt=ds.tyre_mgmt_factor if ds else 1.0, fuel=settings.fuel_effect_sec_per_lap, tyres=tyres,
        pit_loss=wk["pit_lane_loss_sec"], pit_loss_source=wk["pit_loss_source"] or "default",
        sc_ratio=float(ratio_sc) if ratio_sc else settings.default_sc_pit_ratio,
        vsc_ratio=float(ratio_vsc) if ratio_vsc else settings.default_vsc_pit_ratio,
        ratio_source=("estimated from stops under neutralisation" if ratio_sc else "default assumption — too few SC stops in data"),
        sigma=float(sigma) if sigma else 0.35, sigma_source="measured from stint residuals" if sigma else "default assumption",
        overtaking_difficulty=wk["overtaking_difficulty"], data_source=race.data_source, notes=notes)


def _rival(db: Session, race: m.Race, lap: int, position: int, kind: str, inp: StrategySimulationInput) -> Optional[engine.RivalInfo]:
    """Rival ahead/behind from real lap data at the current lap (no future information)."""
    explicit = inp.ahead_driver_id if kind == "ahead" else inp.behind_driver_id
    row = None
    if explicit:
        row = db.scalar(select(m.Lap).where(m.Lap.race_id == race.id, m.Lap.driver_id == explicit.lower(),
                                            m.Lap.lap_number == lap))
    elif race.has_laps:
        target = position - 1 if kind == "ahead" else position + 1
        if target >= 1:
            row = db.scalar(select(m.Lap).where(m.Lap.race_id == race.id, m.Lap.lap_number == lap, m.Lap.position == target))
    if row is None:
        return None
    drv = db.get(m.Driver, row.driver_id)
    st = db.get(m.DriverStat, row.driver_id)
    _, color = catalog.driver_team(db, row.driver_id, race.season_year)
    comp = row.compound or (inp.competitor_compound if kind == "ahead" else inp.behind_compound or inp.current_compound)
    age = row.tyre_age or (inp.competitor_tyre_age if kind == "ahead" else inp.behind_tyre_age or inp.tyre_age)
    return engine.RivalInfo(drv.code, drv.name, color, int(age), comp, st.skill_offset_sec if st else 0.0,
                            st.tyre_mgmt_factor if st else 1.0)


def _historical_stints(db: Session, race: m.Race, driver_id: str, current_lap: int) -> list[dict]:
    rows = db.scalars(select(m.TyreStint).where(m.TyreStint.race_id == race.id, m.TyreStint.driver_id == driver_id.lower(),
                                                m.TyreStint.end_lap < current_lap).order_by(m.TyreStint.stint_number))
    return [{"label": f"Stint {s.stint_number} (completed)", "compound": s.compound, "start_lap": s.start_lap,
             "end_lap": s.end_lap} for s in rows]


def evaluate(db: Session, inp: StrategySimulationInput) -> dict:
    season = inp.season or (db.scalar(select(m.Race.season_year).where(m.Race.slug == catalog.RACE_ALIASES.get(inp.race_id, inp.race_id))
                                      .order_by(m.Race.season_year.desc())))
    if season is None:
        season = max(catalog.seasons(db) or [0])
    race = catalog.resolve_race(db, season, inp.race_id)
    catalog.get_driver(db, inp.driver_id)
    ctx = build_context(db, race, inp.driver_id)
    ra = _rival(db, race, inp.current_lap, inp.current_position, "ahead", inp) if inp.current_position > 1 else None
    rb = _rival(db, race, inp.current_lap, inp.current_position, "behind", inp)
    if ra and ra.code in (None, ""):
        ra = None
    try:
        result = engine.evaluate(ctx, inp, ra, rb, _historical_stints(db, race, inp.driver_id, inp.current_lap))
    except engine.StrategyDataError as exc:
        raise DataUnavailable(str(exc), "insufficient_tyre_data") from exc
    result["data_source"] = race.data_source
    result["parameter_basis"] = (f"Fitted from {race.data_source} lap data; pit loss {ctx.pit_loss:.1f}s ({ctx.pit_loss_source}).")
    db.add(m.PredictionHistory(kind="strategy", race_id=race.id, driver_id=inp.driver_id.lower(),
                               request=inp.model_dump(mode="json"),
                               response_summary={"optimal_pit_lap": result["optimal_pit_lap"], "badge": result["status_badge"],
                                                 "risk": result["strategy_risk"]}))
    db.commit()
    return result
