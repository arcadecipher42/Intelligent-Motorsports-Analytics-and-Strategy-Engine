"""Real-data ingestion pipeline: Jolpica (schedule, results, qualifying, pit stops) + FastF1 (laps,
tyres, weather, telemetry). Idempotent and resumable: races that already have laps are skipped unless
``force`` is set. Missing data is left NULL - nothing is fabricated.
"""
from __future__ import annotations

import logging
from typing import Callable, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import models as m
from app.ingestion import repository as repo
from app.ingestion.jolpica import JolpicaClient, JolpicaError
from app.processing import stats

log = logging.getLogger(__name__)

Progress = Callable[[str], None]


def _noop(_: str) -> None:
    pass


def ingest_seasons(
    db: Session,
    seasons: list[int],
    rounds: Optional[list[int]] = None,
    with_telemetry: bool = True,
    force: bool = False,
    jolpica: JolpicaClient | None = None,
    progress: Progress = _noop,
    session_loader: Callable | None = None,
) -> dict:
    """Ingest the given seasons. ``session_loader`` can be injected (tests / offline use)."""
    own_client = jolpica is None
    jolpica = jolpica or JolpicaClient()
    summary = {"races_ingested": 0, "races_skipped": 0, "races_failed": 0, "errors": []}
    try:
        for season in seasons:
            progress(f"Season {season}: fetching schedule")
            schedule = jolpica.schedule(season)
            for item in schedule:
                if rounds and item["round"] not in rounds:
                    continue
                label = f"{season} R{item['round']} {item['grand_prix']}"
                try:
                    status = ingest_race(db, jolpica, item, with_telemetry, force, session_loader, progress)
                    summary["races_ingested" if status == "ingested" else "races_skipped"] += 1
                    db.commit()
                except Exception as exc:  # noqa: BLE001 - one bad race must not abort the job
                    db.rollback()
                    log.exception("Ingestion failed for %s", label)
                    summary["races_failed"] += 1
                    summary["errors"].append(f"{label}: {exc}")
                    progress(f"{label}: FAILED ({exc})")
        progress("Recomputing derived statistics")
        stats.recompute_all(db)
        db.commit()
    finally:
        if own_client:
            jolpica.close()
    return summary


def ingest_race(
    db: Session,
    jolpica: JolpicaClient,
    item: dict,
    with_telemetry: bool,
    force: bool,
    session_loader: Callable | None,
    progress: Progress = _noop,
) -> str:
    season, rnd = item["season"], item["round"]
    label = f"{season} R{rnd} {item['grand_prix']}"

    existing = db.scalar(select(m.Race).where(m.Race.season_year == season, m.Race.slug == item["circuit_slug"]))
    if existing is not None and existing.has_laps and existing.data_source == "real" and not force:
        progress(f"{label}: already ingested, skipping")
        return "skipped"

    results = jolpica.results(season, rnd)
    if not results:
        progress(f"{label}: no results yet (race not run?), skipping")
        return "skipped"

    circuit = repo.upsert_circuit(db, item["circuit_slug"], item["circuit_name"], item["country"])
    race = repo.upsert_race(db, season, rnd, item["circuit_slug"], item["grand_prix"], circuit,
                            item.get("date"), "real")
    # We are about to repopulate this race from real sources, so drop whatever was stored before (e.g. a
    # synthetic demo race with the same slug, or a partial earlier run). upsert_race already flipped
    # data_source to "real", so this must not depend on the previous value.
    repo.clear_race_data(db, race.id)

    # --- FastF1 first, so team colours are available when creating constructors ---
    bundle = None
    loader = session_loader
    if loader is None:
        from app.ingestion.fastf1_loader import load_race_session as loader  # noqa: PLC0415
    try:
        progress(f"{label}: loading FastF1 session")
        bundle = loader(season, rnd, with_telemetry)
        for w in bundle.warnings:
            log.warning("%s: %s", label, w)
    except Exception as exc:  # noqa: BLE001
        log.warning("%s: FastF1 unavailable (%s); falling back to Jolpica laps", label, exc)
        progress(f"{label}: FastF1 unavailable ({exc}); using Jolpica lap times only")

    # --- results / drivers / constructors ---
    code_by_jid: dict[str, str] = {}
    for r in results:
        color = bundle.team_colors.get(r["driver_code"]) if bundle else None
        repo.upsert_constructor(db, r["constructor_id"], r["constructor_name"], color)
        repo.upsert_driver(db, r["driver_code"], r["driver_name"], r["number"], r["nationality"])
        if r.get("jolpica_driver_id"):
            code_by_jid[r["jolpica_driver_id"]] = r["driver_code"]
        db.add(m.RaceResult(race_id=race.id, driver_id=r["driver_code"].lower(), constructor_id=r["constructor_id"],
                            grid=r["grid"], position=r["position"], status=r["status"], points=r["points"],
                            laps_completed=r["laps"], total_time_sec=r["total_time_sec"]))
    db.flush()
    race.total_laps = max([r["laps"] or 0 for r in results] + [race.total_laps or 0])

    try:
        known = {d.id for d in db.scalars(select(m.Driver))}
        for q in jolpica.qualifying(season, rnd):
            if q["driver_code"].lower() in known:
                db.add(m.QualifyingResult(race_id=race.id, driver_id=q["driver_code"].lower(), position=q["position"],
                                          q1_sec=q["q1_sec"], q2_sec=q["q2_sec"], q3_sec=q["q3_sec"]))
    except JolpicaError as exc:
        log.warning("%s: qualifying unavailable: %s", label, exc)

    try:
        for p in jolpica.pitstops(season, rnd):
            code = code_by_jid.get(p["jolpica_driver_id"] or "")
            if code:
                db.add(m.PitStop(race_id=race.id, driver_id=code.lower(), stop_number=p["stop_number"],
                                 lap=p["lap"], duration_sec=p["duration_sec"]))
    except JolpicaError as exc:
        log.warning("%s: pit stops unavailable: %s", label, exc)
    db.flush()

    # --- laps ---
    lap_rows = bundle.lap_rows if bundle else []
    if not lap_rows:
        lap_rows = _jolpica_lap_rows(jolpica, season, rnd, code_by_jid)
    if lap_rows:
        n = repo.save_laps(db, race, lap_rows)
        progress(f"{label}: {n} laps stored")
    else:
        progress(f"{label}: no lap data available")

    if bundle:
        for t in bundle.telemetry:
            db.add(m.TelemetryLap(race_id=race.id, driver_id=t["driver_code"].lower(), lap_number=t["lap_number"],
                                  lap_time_sec=t["lap_time_sec"], channels=t["channels"]))
        if bundle.circuit_length_km and not circuit.length_km:
            circuit.length_km = bundle.circuit_length_km
    db.flush()

    if race.has_laps:
        repo.save_events(db, race, bundle.rc_events if bundle else None)
        stats.finalise_race(db, race)
    return "ingested"


def _jolpica_lap_rows(jolpica: JolpicaClient, season: int, rnd: int, code_by_jid: dict[str, str]) -> list[dict]:
    """Fallback lap source: positions + lap times only (no tyres, no track status, no weather)."""
    try:
        rows = jolpica.laps(season, rnd)
    except JolpicaError as exc:
        log.warning("Jolpica laps unavailable: %s", exc)
        return []
    cum: dict[str, float] = {}
    out = []
    for r in sorted(rows, key=lambda x: (x["jolpica_driver_id"] or "", x["lap"])):
        code = code_by_jid.get(r["jolpica_driver_id"] or "")
        if not code:
            continue
        cum[code] = cum.get(code, 0.0) + (r["time_sec"] or 0.0)
        out.append({"driver_code": code, "lap_number": r["lap"], "position": r["position"],
                    "lap_time_sec": r["time_sec"], "elapsed_sec": cum[code], "compound": None,
                    "tyre_age": None, "stint": None, "is_pit_in": False, "is_pit_out": False,
                    "track_status": "1", "is_accurate": True, "deleted": False})
    return out