"""Pure transforms from FastF1-shaped DataFrames into database-ready row dicts.

Kept free of FastF1 imports so they can be tested with hand-built DataFrames.
Only columns actually present in the source are used; missing values stay NULL
(nothing is imputed or fabricated at ingestion time).
"""
from __future__ import annotations

import math
from typing import Any, Optional

import numpy as np
import pandas as pd

COMPOUND_MAP = {
    "SOFT": "SOFT",
    "MEDIUM": "MEDIUM",
    "HARD": "HARD",
    "INTERMEDIATE": "INTER",
    "INTER": "INTER",
    "WET": "WET",
}


def norm_compound(value: Any) -> Optional[str]:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    return COMPOUND_MAP.get(str(value).strip().upper())


def td_sec(value: Any) -> Optional[float]:
    """Timedelta / NaT / number -> seconds (float) or None."""
    if value is None or value is pd.NaT:
        return None
    try:
        if isinstance(value, (pd.Timedelta, np.timedelta64)):
            v = pd.Timedelta(value).total_seconds()
        else:
            v = float(value)
    except (TypeError, ValueError):
        return None
    return None if (v is None or math.isnan(v)) else float(v)


def _bool(value: Any, default: bool = False) -> bool:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return default
    try:
        if value is pd.NA or value is pd.NaT:
            return default
    except Exception:  # noqa: BLE001
        pass
    return bool(value)


def _int(value: Any) -> Optional[int]:
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else int(f)


def _float(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def transform_laps(laps: pd.DataFrame, weather: pd.DataFrame | None = None) -> list[dict]:
    """FastF1 ``session.laps`` -> list of lap row dicts (driver_code, lap_number, ...).

    ``weather`` (optional) must be row-aligned with ``laps`` (as returned by
    ``laps.get_weather_data()``).
    """
    if laps is None or len(laps) == 0:
        return []
    laps = laps.reset_index(drop=True)
    if weather is not None and len(weather) == len(laps):
        weather = weather.reset_index(drop=True)
    else:
        weather = None

    # Race start reference: earliest start of lap 1 across drivers (session clock, seconds).
    t0: Optional[float] = None
    if "LapStartTime" in laps.columns and "LapNumber" in laps.columns:
        starts = [td_sec(v) for v in laps.loc[laps["LapNumber"] == 1, "LapStartTime"]]
        starts = [s for s in starts if s is not None]
        if starts:
            t0 = min(starts)

    rows: list[dict] = []
    cum: dict[str, float] = {}
    laps_sorted = laps.sort_values(["Driver", "LapNumber"]) if "Driver" in laps.columns else laps
    for idx, r in laps_sorted.iterrows():
        code = str(r["Driver"]).upper()
        lap_no = _int(r.get("LapNumber"))
        if lap_no is None or lap_no < 1:
            continue
        lt = td_sec(r.get("LapTime"))
        end_clock = td_sec(r.get("Time"))
        if end_clock is not None and t0 is not None:
            elapsed = end_clock - t0
        else:
            cum[code] = cum.get(code, 0.0) + (lt or 0.0)
            elapsed = cum[code] if lt is not None else None
        ts = str(r.get("TrackStatus", "1") or "1")
        row = {
            "driver_code": code,
            "lap_number": lap_no,
            "position": _int(r.get("Position")),
            "lap_time_sec": lt,
            "sector1_sec": td_sec(r.get("Sector1Time")),
            "sector2_sec": td_sec(r.get("Sector2Time")),
            "sector3_sec": td_sec(r.get("Sector3Time")),
            "elapsed_sec": elapsed,
            "compound": norm_compound(r.get("Compound")),
            "tyre_age": _int(r.get("TyreLife")),
            "stint": _int(r.get("Stint")),
            "is_pit_in": td_sec(r.get("PitInTime")) is not None,
            "is_pit_out": td_sec(r.get("PitOutTime")) is not None,
            "track_status": ts,
            "is_accurate": _bool(r.get("IsAccurate"), default=True),
            "deleted": _bool(r.get("Deleted"), default=False),
            "air_temp_c": None,
            "track_temp_c": None,
            "humidity_pct": None,
            "rainfall": None,
        }
        if weather is not None:
            w = weather.loc[idx]
            row["air_temp_c"] = _float(w.get("AirTemp"))
            row["track_temp_c"] = _float(w.get("TrackTemp"))
            row["humidity_pct"] = _float(w.get("Humidity"))
            rf = w.get("Rainfall")
            row["rainfall"] = None if rf is None or (isinstance(rf, float) and math.isnan(rf)) else bool(rf)
        rows.append(row)
    return rows


def derive_stints(lap_rows: list[dict]) -> list[dict]:
    """Group lap rows into tyre stints (driver_code, stint_number, compound, start/end lap)."""
    df = pd.DataFrame(lap_rows)
    if df.empty or "stint" not in df.columns:
        return []
    df = df.dropna(subset=["stint"])
    out = []
    for (code, stint), g in df.groupby(["driver_code", "stint"]):
        comps = g["compound"].dropna()
        if comps.empty:
            continue
        compound = comps.mode().iloc[0]
        first_age = g.sort_values("lap_number")["tyre_age"].dropna()
        start_age = int(first_age.iloc[0]) - 1 if len(first_age) else 0
        out.append(
            {
                "driver_code": code,
                "stint_number": int(stint),
                "compound": compound,
                "start_lap": int(g["lap_number"].min()),
                "end_lap": int(g["lap_number"].max()),
                "start_tyre_age": max(0, start_age),
            }
        )
    return out


def resample_car_data(car: pd.DataFrame, n_points: int = 200) -> dict[str, list]:
    """Resample FastF1 car data (needs a ``Distance`` column) onto a regular distance grid.

    Only channels present in ``car`` are returned. Brake is boolean in the source, so
    ``brake`` here is the share (0-100) of the source samples in each bin with the brake applied.
    """
    if car is None or len(car) < 10 or "Distance" not in car.columns:
        return {}
    d = pd.to_numeric(car["Distance"], errors="coerce").to_numpy(dtype=float)
    ok = ~np.isnan(d)
    d = d[ok]
    if len(d) < 10 or d.max() <= 0:
        return {}
    # strictly increasing distance
    order = np.argsort(d, kind="stable")
    d = d[order]
    grid = np.linspace(0.0, float(d.max()), n_points)
    out: dict[str, list] = {"distance": [round(float(x), 1) for x in grid]}

    def col(name: str) -> Optional[np.ndarray]:
        if name not in car.columns:
            return None
        return pd.to_numeric(car[name].astype(float), errors="coerce").to_numpy(dtype=float)[ok][order]

    sp = col("Speed")
    if sp is not None:
        out["speed"] = [round(float(x), 1) for x in np.interp(grid, d, np.nan_to_num(sp))]
    th = col("Throttle")
    if th is not None:
        out["throttle"] = [round(float(x), 1) for x in np.clip(np.interp(grid, d, np.nan_to_num(th)), 0, 100)]
    rpm = col("RPM")
    if rpm is not None:
        out["rpm"] = [round(float(x)) for x in np.interp(grid, d, np.nan_to_num(rpm))]
    gear = col("nGear")
    if gear is not None:
        out["gear"] = [int(round(float(x))) for x in np.interp(grid, d, np.nan_to_num(gear))]
    drs = col("DRS")
    if drs is not None:
        idxs = np.clip(np.searchsorted(d, grid), 0, len(d) - 1)
        out["drs"] = [int(drs[i]) if not np.isnan(drs[i]) else 0 for i in idxs]
    br = col("Brake")
    if br is not None:
        bins = np.clip(np.searchsorted(grid, d, side="right") - 1, 0, n_points - 1)
        sums = np.bincount(bins, weights=np.nan_to_num(br), minlength=n_points)
        cnts = np.maximum(np.bincount(bins, minlength=n_points), 1)
        out["brake"] = [round(float(x) * 100, 1) for x in sums / cnts]
    return out


def classify_track_status(code_string: str) -> str:
    """FastF1 ``TrackStatus`` (e.g. '1', '12', '124') -> GREEN | YELLOW | VSC | SC | RED.

    Worst status within the lap wins: RED > SC > VSC > YELLOW > GREEN.
    """
    s = str(code_string or "1")
    if "5" in s:
        return "RED"
    if "4" in s:
        return "SC"
    if "6" in s or "7" in s:
        return "VSC"
    if "2" in s:
        return "YELLOW"
    return "GREEN"


def is_neutralised(code_string: str) -> bool:
    return classify_track_status(code_string) in ("SC", "VSC", "RED")
