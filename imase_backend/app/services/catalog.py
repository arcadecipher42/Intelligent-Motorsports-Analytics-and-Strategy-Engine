"""Catalogue queries: seasons, races, drivers, circuit profiles. Always scoped to the effective data
source, so synthetic demo data never mixes with real data."""
from __future__ import annotations

from typing import Optional

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db import models as m
from app.processing.source import effective_source
from app.services.errors import NotFound

# The frontend historically used 'singapore'; Jolpica's circuitId is 'marina_bay'.
RACE_ALIASES = {"singapore": "marina_bay", "sao_paulo": "interlagos", "brazil": "interlagos"}


def resolve_race(db: Session, season: int, race_id: str) -> m.Race:
    slug = RACE_ALIASES.get(race_id, race_id)
    src = effective_source(db)
    race = db.scalar(select(m.Race).where(m.Race.season_year == season, m.Race.slug == slug, m.Race.data_source == src))
    if race is None:
        # fall back to the nearest ingested season for the same circuit rather than failing the UI
        raise NotFound(f"No race '{race_id}' for season {season} in the {src} dataset.")
    return race


def seasons(db: Session) -> list[int]:
    src = effective_source(db)
    rows = db.scalars(select(m.Race.season_year).where(m.Race.data_source == src).distinct().order_by(m.Race.season_year.desc()))
    return list(rows)


def circuit_profiles(db: Session) -> dict[int, dict]:
    """abrasion / overtaking difficulty / SC base probability per circuit id (all derived from data)."""
    src = effective_source(db)
    out: dict[int, dict] = {}
    # --- abrasion: mean (circuit slope / global median slope) across compounds
    cs = list(db.scalars(select(m.CompoundStat)))
    by_comp: dict[str, list[float]] = {}
    for c in cs:
        by_comp.setdefault(c.compound, []).append(c.deg_slope_sec)
    med = {k: float(np.median(v)) for k, v in by_comp.items() if v}
    idx: dict[int, list[float]] = {}
    for c in cs:
        if c.compound in med and med[c.compound] > 0 and c.compound in ("SOFT", "MEDIUM", "HARD"):
            idx.setdefault(c.circuit_id, []).append(c.deg_slope_sec / med[c.compound])
    wear = {cid: float(np.mean(v)) for cid, v in idx.items() if v}
    if len(wear) >= 3:
        lo, hi = np.quantile(list(wear.values()), [1 / 3, 2 / 3])
    else:
        lo, hi = 0.93, 1.07
    # --- overtaking: grid vs finish rank correlation
    races = list(db.scalars(select(m.Race).where(m.Race.data_source == src)))
    res = db.execute(select(m.RaceResult.race_id, m.RaceResult.grid, m.RaceResult.position)
                     .join(m.Race, m.Race.id == m.RaceResult.race_id).where(m.Race.data_source == src,
                                                                           m.RaceResult.position.isnot(None),
                                                                           m.RaceResult.grid.isnot(None),
                                                                           m.RaceResult.grid > 0)).all()
    by_race: dict[int, list[tuple[int, int]]] = {}
    for rid, g, p in res:
        by_race.setdefault(rid, []).append((g, p))
    corr_by_circuit: dict[int, list[float]] = {}
    race_circuit = {r.id: r.circuit_id for r in races}
    for rid, pairs in by_race.items():
        if len(pairs) >= 8 and rid in race_circuit:
            g = np.argsort(np.argsort([a for a, _ in pairs]))
            p = np.argsort(np.argsort([b for _, b in pairs]))
            if g.std() > 0 and p.std() > 0:
                corr_by_circuit.setdefault(race_circuit[rid], []).append(float(np.corrcoef(g, p)[0, 1]))
    # --- SC base probability: share of the circuit's races containing a Safety Car
    sc_races = {r for (r,) in db.execute(select(m.RaceEvent.race_id).where(m.RaceEvent.event_type == "SC").distinct())}
    per_circ: dict[int, list[bool]] = {}
    for r in races:
        if r.has_laps:
            per_circ.setdefault(r.circuit_id, []).append(r.id in sc_races)
    for c in db.scalars(select(m.Circuit)):
        w = wear.get(c.id)
        ab = "Medium" if w is None else ("High" if w > hi else "Low" if w < lo else "Medium")
        cs_ = corr_by_circuit.get(c.id)
        if cs_:
            r_ = float(np.mean(cs_))
            ot = "High" if r_ > 0.75 else "Medium" if r_ > 0.55 else "Low"
        else:
            ot = "Medium"
        flags = per_circ.get(c.id)
        out[c.id] = {"abrasion": ab, "overtaking": ot, "sc_prob": float(np.mean(flags)) if flags else 0.0}
    return out


def race_to_weekend(db: Session, race: m.Race, prof: Optional[dict] = None) -> dict:
    prof = prof or circuit_profiles(db).get(race.circuit_id, {})
    circ = race.circuit
    length = circ.length_km or 0.0
    pit = race.pit_loss_sec
    src = race.pit_loss_source
    if pit is None:
        # circuit-level median of estimated losses from other races, else the documented default
        ests = [r.pit_loss_sec for r in db.scalars(select(m.Race).where(m.Race.circuit_id == race.circuit_id,
                                                                      m.Race.pit_loss_sec.isnot(None)))]
        pit, src = (float(np.median(ests)), "estimated") if ests else (settings.default_pit_loss_sec, "default")
    return {
        "id": race.slug, "season": race.season_year, "round": race.round, "grand_prix": race.grand_prix,
        "circuit_name": circ.name, "country": circ.country, "total_laps": race.total_laps,
        "circuit_length_km": round(length, 3), "race_distance_km": round(length * race.total_laps, 3),
        "pit_lane_loss_sec": round(float(pit), 2), "base_lap_time_sec": round(race.base_lap_sec or 0.0, 3),
        "abrasion_level": prof.get("abrasion", "Medium"), "overtaking_difficulty": prof.get("overtaking", "Medium"),
        "safety_car_base_prob": round(prof.get("sc_prob", 0.0), 3), "data_source": race.data_source,
        "has_lap_data": bool(race.has_laps), "pit_loss_source": src,
    }


def list_races(db: Session, season: int) -> list[dict]:
    src = effective_source(db)
    races = list(db.scalars(select(m.Race).where(m.Race.season_year == season, m.Race.data_source == src)
                            .order_by(m.Race.round)))
    prof = circuit_profiles(db)
    return [race_to_weekend(db, r, prof.get(r.circuit_id)) for r in races]


def driver_team(db: Session, driver_id: str, season: Optional[int] = None) -> tuple[str, str]:
    q = (select(m.Constructor.name, m.Constructor.color).select_from(m.RaceResult)
         .join(m.Constructor, m.Constructor.id == m.RaceResult.constructor_id)
         .join(m.Race, m.Race.id == m.RaceResult.race_id).where(m.RaceResult.driver_id == driver_id))
    if season is not None:
        q2 = q.where(m.Race.season_year == season).order_by(m.Race.round.desc()).limit(1)
        row = db.execute(q2).first()
        if row:
            return row[0], row[1]
    row = db.execute(q.order_by(m.Race.season_year.desc(), m.Race.round.desc()).limit(1)).first()
    return (row[0], row[1]) if row else ("Unknown", "#8A93A2")


def driver_profile(db: Session, d: m.Driver, season: Optional[int] = None) -> dict:
    st = db.get(m.DriverStat, d.id)
    team, color = driver_team(db, d.id, season)
    return {"id": d.id, "code": d.code, "number": d.number or 0, "name": d.name, "team": team, "team_color": color,
            "skill_offset_sec": round(st.skill_offset_sec, 3) if st else 0.0,
            "tyre_management_factor": round(st.tyre_mgmt_factor, 3) if st else 1.0,
            "aggression_index": round(st.aggression_index, 2) if st else 0.85}


def get_driver(db: Session, driver_id: str) -> m.Driver:
    d = db.get(m.Driver, driver_id.lower())
    if d is None:
        raise NotFound(f"Unknown driver '{driver_id}'.")
    return d


def list_drivers(db: Session, season: Optional[int] = None) -> list[dict]:
    src = effective_source(db)
    q = (select(m.Driver).join(m.RaceResult, m.RaceResult.driver_id == m.Driver.id)
         .join(m.Race, m.Race.id == m.RaceResult.race_id).where(m.Race.data_source == src))
    if season is not None:
        q = q.where(m.Race.season_year == season)
    drivers = list(db.scalars(q.distinct()))
    out = [driver_profile(db, d, season) for d in drivers]
    # strongest pace first (stable and meaningful ordering for the UI)
    out.sort(key=lambda d: (d["skill_offset_sec"], d["code"]))
    return out
