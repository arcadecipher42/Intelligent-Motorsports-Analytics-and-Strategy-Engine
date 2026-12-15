"""Read-only data endpoints (races, drivers, laps, telemetry, replay, live state)."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import models as m
from app.db.session import get_db
from app.processing.source import effective_source
from app.schemas import api as s
from app.services import catalog, replay_service, telemetry_service

router = APIRouter()


@router.get("/seasons", response_model=list[int], tags=["catalogue"])
def seasons(db: Session = Depends(get_db)):
    return catalog.seasons(db)


@router.get("/sessions", response_model=list[str], tags=["catalogue"])
def sessions():
    return list(replay_service.SESSIONS_AVAILABLE)


@router.get("/races", response_model=list[s.RaceWeekend], tags=["catalogue"])
def races(season: int, db: Session = Depends(get_db)):
    return catalog.list_races(db, season)


@router.get("/drivers", response_model=list[s.DriverProfile], tags=["catalogue"])
def drivers(season: Optional[int] = None, db: Session = Depends(get_db)):
    return catalog.list_drivers(db, season)


@router.get("/races/{race_id}/live-state", response_model=s.LiveRaceState, tags=["live"])
def live_state(race_id: str, season: int, lap: Optional[int] = None, session: str = "Race", db: Session = Depends(get_db)):
    """State of the race after ``lap`` (default ~42% distance). Historical replay, never live FIA timing."""
    return replay_service.live_state(db, season, race_id, lap, session)


@router.get("/races/{race_id}/laps", tags=["laps"])
def laps(race_id: str, season: int, driver_id: Optional[str] = Query(None, alias="driverId"),
         up_to_lap: Optional[int] = Query(None, alias="upToLap"), db: Session = Depends(get_db)):
    """Raw lap rows (optionally one driver / up to a lap)."""
    race = catalog.resolve_race(db, season, race_id)
    q = select(m.Lap).where(m.Lap.race_id == race.id)
    if driver_id:
        q = q.where(m.Lap.driver_id == driver_id.lower())
    if up_to_lap:
        q = q.where(m.Lap.lap_number <= up_to_lap)
    rows = db.scalars(q.order_by(m.Lap.driver_id, m.Lap.lap_number)).all()
    return {"raceId": race.slug, "season": race.season_year, "dataSource": race.data_source, "laps": [
        {"driverId": r.driver_id, "lap": r.lap_number, "position": r.position, "lapTimeSec": r.lap_time_sec,
         "sector1Sec": r.sector1_sec, "sector2Sec": r.sector2_sec, "sector3Sec": r.sector3_sec, "compound": r.compound,
         "tyreAge": r.tyre_age, "stint": r.stint, "pitIn": r.is_pit_in, "pitOut": r.is_pit_out, "trackStatus": r.track_status}
        for r in rows]}


@router.get("/telemetry/compare", response_model=s.DriverTelemetryComparison, tags=["telemetry"])
def telemetry_compare(season: int, race_id: str = Query(..., alias="raceId"), driver_a: str = Query(..., alias="driverA"),
                      driver_b: str = Query(..., alias="driverB"), db: Session = Depends(get_db)):
    return telemetry_service.compare(db, season, race_id, driver_a, driver_b)


@router.get("/simulation/{race_id}/replay", response_model=s.ReplayResponse, tags=["simulation"])
def replay(race_id: str, season: int, db: Session = Depends(get_db)):
    """Lap-by-lap replay; snapshot L contains only information available at the end of lap L."""
    return replay_service.build_replay(db, season, race_id)


@router.post("/simulation/{race_id}/counterfactual", response_model=s.CounterfactualResult, tags=["simulation"])
def counterfactual(race_id: str, body: s.CounterfactualRequest, db: Session = Depends(get_db)):
    """Hypothetical single-stop strategy vs. the strategy actually run (never mixed into historical data)."""
    return replay_service.counterfactual(db, body.season, race_id, body.driver_id, body.hypothetical_pit_lap,
                                         body.hypothetical_compound)


@router.get("/status", tags=["meta"])
def status(db: Session = Depends(get_db)):
    from sqlalchemy import func
    src = effective_source(db)
    cnt = lambda T: db.scalar(select(func.count()).select_from(T))  # noqa: E731
    return {"dataSource": src, "races": cnt(m.Race), "racesWithLaps": db.scalar(select(func.count()).select_from(m.Race).where(m.Race.has_laps)),
            "laps": cnt(m.Lap), "drivers": cnt(m.Driver), "telemetryLaps": cnt(m.TelemetryLap),
            "modelsTrained": db.scalar(select(func.count()).select_from(m.ModelMetadata).where(m.ModelMetadata.is_active.is_(True))),
            "note": "dataSource is 'synthetic' only when no real race has laps; synthetic data is demo-only."}
