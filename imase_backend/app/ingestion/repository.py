"""Database write helpers shared by the real-data pipeline and the synthetic seeder."""
from __future__ import annotations

import logging
from typing import Iterable, Optional

import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db import models as m
from app.ingestion.transform import derive_stints
from app.processing.events import build_events

log = logging.getLogger(__name__)

# Cosmetic UI colours only (never used for analytics). Real runs prefer FastF1's TeamColor.
FALLBACK_TEAM_COLORS = {
    "red_bull": "#3671C6", "mclaren": "#FF8000", "ferrari": "#E8002D", "mercedes": "#27F4D2",
    "aston_martin": "#229971", "alpine": "#0093CC", "williams": "#64C4FF", "rb": "#6692FF",
    "alphatauri": "#6692FF", "haas": "#B6BABD", "sauber": "#52E252", "alfa": "#C92D4B",
    "kick_sauber": "#52E252", "racing_point": "#F596C8", "renault": "#FFF500",
}


def ensure_season(db: Session, year: int) -> m.Season:
    s = db.get(m.Season, year)
    if s is None:
        s = m.Season(year=year)
        db.add(s)
        db.flush()
    return s


def upsert_circuit(db: Session, slug: str, name: str, country: str, length_km: Optional[float] = None) -> m.Circuit:
    c = db.scalar(select(m.Circuit).where(m.Circuit.slug == slug))
    if c is None:
        c = m.Circuit(slug=slug, name=name, country=country, length_km=length_km)
        db.add(c)
        db.flush()
    else:
        c.name = name or c.name
        c.country = country or c.country
        if length_km:
            c.length_km = length_km
    return c


def upsert_race(db: Session, season: int, rnd: int, slug: str, grand_prix: str, circuit: m.Circuit,
                date: Optional[str], data_source: str, total_laps: int = 0) -> m.Race:
    ensure_season(db, season)
    r = db.scalar(select(m.Race).where(m.Race.season_year == season, m.Race.slug == slug))
    if r is None:
        r = m.Race(season_year=season, round=rnd, slug=slug, grand_prix=grand_prix, circuit_id=circuit.id,
                   date=date, data_source=data_source, total_laps=total_laps)
        db.add(r)
        db.flush()
    else:
        r.round, r.grand_prix, r.circuit_id, r.date = rnd, grand_prix, circuit.id, date
        r.data_source = data_source
        if total_laps:
            r.total_laps = total_laps
    return r


def upsert_driver(db: Session, code: str, name: str, number: Optional[int], nationality: str = "") -> m.Driver:
    did = code.lower()
    d = db.get(m.Driver, did)
    if d is None:
        d = m.Driver(id=did, code=code.upper(), name=name, number=number, nationality=nationality)
        db.add(d)
        db.flush()
    else:
        d.name = name or d.name
        d.number = number if number is not None else d.number
        d.nationality = nationality or d.nationality
    return d


def upsert_constructor(db: Session, cid: str, name: str, color: Optional[str] = None) -> m.Constructor:
    c = db.get(m.Constructor, cid)
    col = color if color else FALLBACK_TEAM_COLORS.get(cid, "#8A93A2")
    if col and not col.startswith("#"):
        col = "#" + col
    if c is None:
        c = m.Constructor(id=cid, name=name, color=col)
        db.add(c)
        db.flush()
    else:
        c.name = name or c.name
        if color:
            c.color = col
    return c


def clear_race_data(db: Session, race_id: int, keep_results: bool = False) -> None:
    tables = [m.Lap, m.PitStop, m.TyreStint, m.TelemetryLap, m.RaceEvent]
    if not keep_results:
        tables += [m.RaceResult, m.QualifyingResult]
    for t in tables:
        db.execute(delete(t).where(t.race_id == race_id))
    db.flush()


def save_laps(db: Session, race: m.Race, lap_rows: Iterable[dict]) -> int:
    """Insert laps (+ derived stints + events) for a race. Rows use ``driver_code``."""
    rows = [r for r in lap_rows if r.get("driver_code")]
    if not rows:
        return 0
    known = {d.id for d in db.scalars(select(m.Driver))}
    kept = []
    for r in rows:
        did = r["driver_code"].lower()
        if did not in known:
            log.warning("Skipping laps for unknown driver %s", r["driver_code"])
            continue
        kept.append(r)
    db.execute(delete(m.Lap).where(m.Lap.race_id == race.id))
    db.execute(delete(m.TyreStint).where(m.TyreStint.race_id == race.id))
    db.bulk_insert_mappings(
        m.Lap,
        [
            {
                "race_id": race.id, "driver_id": r["driver_code"].lower(), "lap_number": r["lap_number"],
                "position": r.get("position"), "lap_time_sec": r.get("lap_time_sec"),
                "sector1_sec": r.get("sector1_sec"), "sector2_sec": r.get("sector2_sec"),
                "sector3_sec": r.get("sector3_sec"), "elapsed_sec": r.get("elapsed_sec"),
                "compound": r.get("compound"), "tyre_age": r.get("tyre_age"), "stint": r.get("stint"),
                "is_pit_in": bool(r.get("is_pit_in")), "is_pit_out": bool(r.get("is_pit_out")),
                "track_status": r.get("track_status", "1"), "is_accurate": bool(r.get("is_accurate", True)),
                "deleted": bool(r.get("deleted", False)), "air_temp_c": r.get("air_temp_c"),
                "track_temp_c": r.get("track_temp_c"), "humidity_pct": r.get("humidity_pct"),
                "rainfall": r.get("rainfall"),
            }
            for r in kept
        ],
    )
    for s in derive_stints(kept):
        db.add(m.TyreStint(race_id=race.id, driver_id=s["driver_code"].lower(), stint_number=s["stint_number"],
                           compound=s["compound"], start_lap=s["start_lap"], end_lap=s["end_lap"],
                           start_tyre_age=s["start_tyre_age"]))
    race.has_laps = True
    race.total_laps = max(race.total_laps or 0, max(r["lap_number"] for r in kept))
    db.flush()
    return len(kept)


def save_events(db: Session, race: m.Race, extra_events: Optional[list[dict]] = None) -> int:
    """Build + store events from the race's stored laps and pit stops."""
    db.execute(delete(m.RaceEvent).where(m.RaceEvent.race_id == race.id))
    laps = pd.read_sql(
        select(m.Lap.driver_id, m.Lap.lap_number, m.Lap.position, m.Lap.lap_time_sec, m.Lap.compound,
               m.Lap.is_pit_in, m.Lap.is_pit_out, m.Lap.track_status, m.Lap.elapsed_sec, m.Lap.is_accurate,
               m.Lap.deleted, m.Lap.rainfall).where(m.Lap.race_id == race.id),
        db.connection(),
    )
    if laps.empty:
        return 0
    laps["driver_code"] = laps["driver_id"].str.upper()
    for c in ("is_pit_in", "is_pit_out", "is_accurate", "deleted"):
        laps[c] = laps[c].astype(bool)
    pits = {(p.driver_id.upper(), p.lap): p.duration_sec
            for p in db.scalars(select(m.PitStop).where(m.PitStop.race_id == race.id)) if p.duration_sec}
    events = build_events(laps, pits, extra_events)
    for e in events:
        db.add(m.RaceEvent(race_id=race.id, lap=e["lap"], event_type=e["event_type"], severity=e["severity"],
                           title=e["title"], detail=e["detail"], driver_code=e["driver_code"], clock=e["clock"]))
    db.flush()
    return len(events)
