"""FastF1 session loading. This module is the only place that imports ``fastf1``.

Everything it returns is plain Python (dicts / lists) so the rest of the pipeline - and the tests -
never depend on FastF1 itself.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

from app.core.config import settings
from app.ingestion.transform import resample_car_data, transform_laps, td_sec

log = logging.getLogger(__name__)


@dataclass
class SessionBundle:
    lap_rows: list[dict] = field(default_factory=list)
    team_colors: dict[str, str] = field(default_factory=dict)  # driver code -> hex
    telemetry: list[dict] = field(default_factory=list)  # {driver_code, lap_number, lap_time_sec, channels}
    rc_events: list[dict] = field(default_factory=list)
    circuit_length_km: Optional[float] = None
    warnings: list[str] = field(default_factory=list)


def _pick_driver_laps(laps, code: str):
    if hasattr(laps, "pick_drivers"):
        return laps.pick_drivers(code)
    return laps.pick_driver(code)  # FastF1 < 3.1


def load_race_session(season: int, rnd: int, with_telemetry: bool = True) -> SessionBundle:
    import fastf1  # imported lazily: heavy, and unavailable in some test environments

    settings.ensure_dirs()
    fastf1.Cache.enable_cache(str(settings.fastf1_cache_dir))
    session = fastf1.get_session(season, rnd, "R")
    session.load(laps=True, telemetry=with_telemetry, weather=True, messages=True)

    bundle = SessionBundle()
    laps = session.laps
    weather = None
    try:
        weather = laps.get_weather_data()
    except Exception as exc:  # noqa: BLE001
        bundle.warnings.append(f"weather unavailable: {exc}")
    bundle.lap_rows = transform_laps(pd.DataFrame(laps), weather)

    # team colours (cosmetic)
    try:
        res = session.results
        for _, r in res.iterrows():
            col = r.get("TeamColor")
            if isinstance(col, str) and col:
                bundle.team_colors[str(r["Abbreviation"]).upper()] = "#" + col.lstrip("#")
    except Exception as exc:  # noqa: BLE001
        bundle.warnings.append(f"team colours unavailable: {exc}")

    # race-control events (extra context; lap-derived SC/VSC events are canonical)
    try:
        rc = session.race_control_messages
        bundle.rc_events = _rc_to_events(rc, bundle.lap_rows)
    except Exception as exc:  # noqa: BLE001
        bundle.warnings.append(f"race control messages unavailable: {exc}")

    # telemetry: fastest accurate lap of each driver
    if with_telemetry:
        for code in sorted({r["driver_code"] for r in bundle.lap_rows}):
            try:
                dl = _pick_driver_laps(laps, code)
                fl = dl.pick_fastest()
                if fl is None or (hasattr(fl, "empty") and fl.empty):
                    continue
                car = fl.get_car_data().add_distance()
                ch = resample_car_data(pd.DataFrame(car))
                if not ch:
                    continue
                bundle.telemetry.append(
                    {
                        "driver_code": code,
                        "lap_number": int(fl["LapNumber"]),
                        "lap_time_sec": td_sec(fl["LapTime"]),
                        "channels": ch,
                    }
                )
            except Exception as exc:  # noqa: BLE001
                bundle.warnings.append(f"telemetry {code}: {exc}")
        lengths = [max(t["channels"]["distance"]) for t in bundle.telemetry if t["channels"].get("distance")]
        if lengths:
            # integrated-speed distance of a flying lap ~ circuit length (small error vs official figure)
            bundle.circuit_length_km = round(float(pd.Series(lengths).median()) / 1000.0, 3)
    return bundle


def _rc_to_events(rc: pd.DataFrame, lap_rows: list[dict]) -> list[dict]:
    if rc is None or len(rc) == 0:
        return []
    out = []
    for _, r in rc.iterrows():
        cat = str(r.get("Category", ""))
        msg = str(r.get("Message", ""))
        flag = str(r.get("Flag", "") or "")
        lap = r.get("Lap")
        if lap is None or pd.isna(lap):
            continue
        lap = int(lap)
        if lap < 1:
            continue
        if cat == "SafetyCar" and "DEPLOYED" in str(r.get("Status", "")).upper():
            vsc = "VIRTUAL" in msg.upper()
            out.append({"lap": lap, "event_type": "VSC" if vsc else "SC",
                        "severity": "warning" if vsc else "critical", "title": msg.title(),
                        "detail": "Race control message.", "driver_code": None, "clock": None})
        elif flag.upper() == "RED":
            out.append({"lap": lap, "event_type": "TRACK_STATUS", "severity": "critical",
                        "title": "Red flag", "detail": msg, "driver_code": None, "clock": None})
    return out
