"""Driver comparison from stored telemetry (fastest lap of each driver) and lap data.

Only channels that exist in the source are returned. Brake is boolean in the F1 feed, so ``brake`` is the
share (0-100) of samples in each distance bin with the brake applied.
"""
from __future__ import annotations

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import models as m
from app.services import catalog
from app.services.errors import DataUnavailable


def _channel(ch: dict, name: str, grid: np.ndarray):
    if name not in ch:
        return None
    return np.interp(grid, np.asarray(ch["distance"], float), np.asarray(ch[name], float))


def _brake_zones(speed: np.ndarray, brake: np.ndarray, thr: float = 20.0):
    on = brake > thr
    starts = np.where(on & ~np.r_[False, on[:-1]])[0]
    ends = np.where(~on & np.r_[False, on[:-1]])[0]
    return starts, ends


def _driver_metrics(ch: dict) -> dict[str, float]:
    """Telemetry-derived skill proxies (see ``notes`` in the response for definitions)."""
    out: dict[str, float] = {}
    sp = np.asarray(ch.get("speed", []), float)
    if sp.size:
        out["top_speed"] = float(sp.max())
        mid = sp[(sp >= 150) & (sp <= 250)]
        if mid.size:
            out["mid_corner_speed"] = float(mid.mean())
    if sp.size and "brake" in ch:
        br = np.asarray(ch["brake"], float)
        starts, ends = _brake_zones(sp, br)
        if len(starts):
            out["brake_entry_speed"] = float(np.mean(sp[starts]))
        th = np.asarray(ch.get("throttle", []), float)
        if th.size and len(ends):
            out["exit_throttle"] = float(np.mean([th[e:e + 8].mean() for e in ends if e + 8 <= len(th)] or [np.nan]))
    return out


def compare(db: Session, season: int, race_id: str, a_id: str, b_id: str) -> dict:
    race = catalog.resolve_race(db, season, race_id)
    da, dbb = catalog.get_driver(db, a_id), catalog.get_driver(db, b_id)
    tel = {t.driver_id: t for t in db.scalars(select(m.TelemetryLap).where(m.TelemetryLap.race_id == race.id))}
    if da.id not in tel or dbb.id not in tel:
        missing = [d.code for d in (da, dbb) if d.id not in tel]
        raise DataUnavailable(f"No telemetry stored for {', '.join(missing)} in this race.", "no_telemetry")
    ta, tb = tel[da.id], tel[dbb.id]
    ca, cb = ta.channels, tb.channels
    top = min(max(ca["distance"]), max(cb["distance"]))
    n = 111
    grid = np.linspace(0, top, n)
    common = [c for c in ("speed", "throttle", "brake", "gear", "rpm", "drs") if c in ca and c in cb]
    if "speed" not in common:
        raise DataUnavailable("Telemetry has no speed channel.", "no_telemetry")
    A = {c: _channel(ca, c, grid) for c in common}
    B = {c: _channel(cb, c, grid) for c in common}
    zeros = np.zeros(n)
    traces = []
    for i in range(n):
        traces.append({
            "distance_m": round(float(grid[i]), 1),
            "speed_kph_a": round(float(A["speed"][i]), 1), "speed_kph_b": round(float(B["speed"][i]), 1),
            "throttle_pct_a": round(float(A.get("throttle", zeros)[i]), 1), "throttle_pct_b": round(float(B.get("throttle", zeros)[i]), 1),
            "brake_pct_a": round(float(A.get("brake", zeros)[i]), 1), "brake_pct_b": round(float(B.get("brake", zeros)[i]), 1),
            "gear_a": int(round(float(A.get("gear", zeros)[i]))), "gear_b": int(round(float(B.get("gear", zeros)[i]))),
            "rpm_a": round(float(A["rpm"][i])) if "rpm" in A else None, "rpm_b": round(float(B["rpm"][i])) if "rpm" in B else None,
            "drs_a": int(round(float(A["drs"][i]))) if "drs" in A else None, "drs_b": int(round(float(B["drs"][i]))) if "drs" in B else None,
        })

    laps = list(db.scalars(select(m.Lap).where(m.Lap.race_id == race.id, m.Lap.driver_id.in_([da.id, dbb.id]))))
    by = {da.id: {}, dbb.id: {}}
    for r in laps:
        by[r.driver_id][r.lap_number] = r

    def valid(r):
        return (r.lap_time_sec is not None and r.is_accurate and not r.deleted and not r.is_pit_in and not r.is_pit_out and r.lap_number > 1)

    def best(did):
        v = [r.lap_time_sec for r in by[did].values() if valid(r)]
        return min(v) if v else (ta.lap_time_sec if did == da.id else tb.lap_time_sec)

    progression = []
    for lap in sorted(set(by[da.id]) & set(by[dbb.id])):
        x, y = by[da.id][lap].lap_time_sec, by[dbb.id][lap].lap_time_sec
        progression.append({"lap": lap, "lap_time_a": x, "lap_time_b": y,
                            "delta_sec": round(x - y, 3) if x is not None and y is not None else None})

    sectors = []
    for idx, label in enumerate(("sector1_sec", "sector2_sec", "sector3_sec"), start=1):
        def bs(did):
            v = [getattr(r, label) for r in by[did].values() if valid(r) and getattr(r, label) is not None]
            return min(v) if v else None
        sa, sb = bs(da.id), bs(dbb.id)
        if sa is not None and sb is not None:
            sectors.append({"sector": f"Sector {idx}", "driver_a_sec": round(sa, 3), "driver_b_sec": round(sb, 3),
                            "delta_sec": round(sa - sb, 3)})

    # ---- radar: telemetry proxies scaled to the field's best in this race (higher = better), + tyre mgmt
    field = {d: _driver_metrics(t.channels) for d, t in tel.items()}
    best_of = {k: max((v[k] for v in field.values() if k in v), default=None)
               for k in ("top_speed", "mid_corner_speed", "brake_entry_speed", "exit_throttle")}

    def score(did, key):
        v, mx = field.get(did, {}).get(key), best_of[key]
        # 100 = best in the field; every 1% below the best costs 10 points (so small gaps stay visible)
        return round(max(0.0, 100.0 - 10.0 * (100.0 * (mx - v) / mx)), 1) if v is not None and mx else 0.0

    def tyre_pres(d):
        st = db.get(m.DriverStat, d.id)
        return round(float(np.clip(100 * (1 - (st.tyre_mgmt_factor - 0.7) / 0.6), 0, 100)), 1) if st else 0.0

    radar = [
        {"axis": "High-Speed Corners", "driver_a": score(da.id, "mid_corner_speed"), "driver_b": score(dbb.id, "mid_corner_speed")},
        {"axis": "Braking Stability", "driver_a": score(da.id, "brake_entry_speed"), "driver_b": score(dbb.id, "brake_entry_speed")},
        {"axis": "Traction Exit", "driver_a": score(da.id, "exit_throttle"), "driver_b": score(dbb.id, "exit_throttle")},
        {"axis": "Tyre Preservation", "driver_a": tyre_pres(da), "driver_b": tyre_pres(dbb)},
        {"axis": "Straight-Line Eff.", "driver_a": score(da.id, "top_speed"), "driver_b": score(dbb.id, "top_speed")},
    ]
    notes = [
        f"Traces are each driver's fastest lap (lap {ta.lap_number} vs lap {tb.lap_number}), aligned by distance.",
        "Brake is on/off in the source: brake % is the share of samples with the brake applied per distance bin.",
        "Radar axes are proxies scaled to the best driver in this race: mid-speed corner speed, speed at brake onset, "
        "throttle after brake release, top speed. 100 = best in the field; each 1% below the best costs 10 points. "
        "Tyre Preservation comes from the fitted tyre-management factor.",
    ]
    return {
        "driver_a": catalog.driver_profile(db, da, season), "driver_b": catalog.driver_profile(db, dbb, season),
        "best_lap_a": round(best(da.id), 3), "best_lap_b": round(best(dbb.id), 3),
        "top_speed_a": round(float(A["speed"].max()), 1), "top_speed_b": round(float(B["speed"].max()), 1),
        "avg_throttle_a": round(float(A["throttle"].mean()), 1) if "throttle" in A else 0.0,
        "avg_throttle_b": round(float(B["throttle"].mean()), 1) if "throttle" in B else 0.0,
        "traces": traces, "lap_progression": progression, "sectors": sectors, "circuit_radar": radar,
        "data_source": race.data_source, "telemetry_lap_a": ta.lap_number, "telemetry_lap_b": tb.lap_number,
        "channels_available": common, "notes": notes,
    }
