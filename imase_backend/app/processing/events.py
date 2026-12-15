"""Derive race events from lap data (so real and synthetic races share one code path)."""
from __future__ import annotations

from typing import Optional

import pandas as pd

from app.ingestion.transform import classify_track_status


def fmt_clock(seconds: Optional[float]) -> str:
    if seconds is None or pd.isna(seconds):
        return "--:--:--"
    s = max(0, int(seconds))
    return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:{s % 60:02d}"


def build_events(
    laps: pd.DataFrame,
    pit_durations: dict[tuple[str, int], float] | None = None,
    extra_events: list[dict] | None = None,
) -> list[dict]:
    """``laps`` needs: driver_code, lap_number, position, lap_time_sec, compound, is_pit_in,
    track_status, elapsed_sec, is_accurate, deleted. Returns event dicts (no race_id).

    Events only use information at/before the lap they are stamped with.
    """
    if laps is None or laps.empty:
        return []
    pit_durations = pit_durations or {}
    laps = laps.sort_values(["lap_number", "driver_code"]).reset_index(drop=True)
    clock_by_lap = laps.groupby("lap_number")["elapsed_sec"].min().to_dict()
    events: list[dict] = []

    # ---- Safety Car / VSC / Red flag periods (from lap track status) ----
    status_by_lap: dict[int, str] = {}
    for lap_no, g in laps.groupby("lap_number"):
        classes = g["track_status"].map(classify_track_status)
        n = len(classes)
        for st in ("RED", "SC", "VSC"):
            if (classes == st).sum() >= max(2, n * 0.5):
                status_by_lap[int(lap_no)] = st
                break
        else:
            status_by_lap[int(lap_no)] = "YELLOW" if (classes == "YELLOW").sum() >= max(2, n * 0.5) else "GREEN"

    prev = "GREEN"
    for lap_no in sorted(status_by_lap):
        cur = status_by_lap[lap_no]
        if cur != prev:
            if cur == "SC":
                ev = ("SC", "critical", "Safety Car deployed", f"Safety Car period begins on lap {lap_no}.")
            elif cur == "VSC":
                ev = ("VSC", "warning", "Virtual Safety Car", f"VSC period begins on lap {lap_no}.")
            elif cur == "RED":
                ev = ("TRACK_STATUS", "critical", "Red flag", f"Session stopped on lap {lap_no}.")
            elif cur == "YELLOW":
                ev = ("TRACK_STATUS", "warning", "Yellow flag", f"Yellow flag conditions on lap {lap_no}.")
            else:
                ev = ("TRACK_STATUS", "positive", "Green flag", f"Racing resumes on lap {lap_no}.")
            events.append(_ev(lap_no, clock_by_lap, *ev))
        prev = cur

    # ---- Pit stops ----
    for code, g in laps.groupby("driver_code"):
        g = g.sort_values("lap_number").reset_index(drop=True)
        for i, row in g[g["is_pit_in"]].iterrows():
            nxt = g.loc[i + 1] if i + 1 < len(g) else None
            comp = nxt["compound"] if nxt is not None and pd.notna(nxt["compound"]) else None
            dur = pit_durations.get((code, int(row["lap_number"])))
            detail = f"Pit-lane time {dur:.1f}s." if dur else "Pit-lane time not available."
            title = f"{code} pits" + (f" for {comp}" if comp else "")
            events.append(_ev(int(row["lap_number"]), clock_by_lap, "PIT", "info", title, detail, code))

    # ---- Fastest laps ----
    valid = laps[(laps["lap_time_sec"].notna()) & (laps["is_accurate"]) & (~laps["deleted"])]
    best = float("inf")
    for lap_no, g in valid.groupby("lap_number"):
        row = g.loc[g["lap_time_sec"].idxmin()]
        if row["lap_time_sec"] < best - 1e-6:
            best = float(row["lap_time_sec"])
            if lap_no >= 3:
                events.append(
                    _ev(
                        int(lap_no),
                        clock_by_lap,
                        "FASTEST_LAP",
                        "positive",
                        f"Fastest lap — {row['driver_code']}",
                        f"{best:.3f}s on lap {int(lap_no)}.",
                        row["driver_code"],
                    )
                )

    # ---- Overtakes (position swaps between consecutive laps, neither car pitting) ----
    pos = laps.pivot(index="driver_code", columns="lap_number", values="position")
    pit = laps.pivot(index="driver_code", columns="lap_number", values="is_pit_in").fillna(False)
    out_ = laps.pivot(index="driver_code", columns="lap_number", values="is_pit_out").fillna(False)
    lap_cols = sorted(pos.columns)
    for a, b in zip(lap_cols[:-1], lap_cols[1:]):
        if status_by_lap.get(b) in ("SC", "RED") or status_by_lap.get(a) in ("SC", "RED"):
            continue
        for code in pos.index:
            pa, pb = pos.at[code, a], pos.at[code, b]
            if pd.isna(pa) or pd.isna(pb) or pb >= pa:
                continue
            if any(bool(x.at[code, c]) for x in (pit, out_) for c in (a, b) if code in x.index):
                continue
            # who did we pass: the car that was at position pb on lap a and is now behind us
            victims = [
                v for v in pos.index
                if v != code and pos.at[v, a] == pb and pd.notna(pos.at[v, b]) and pos.at[v, b] > pb
            ]
            if len(victims) != 1:
                continue
            v = victims[0]
            if any(bool(x.at[v, c]) for x in (pit, out_) for c in (a, b) if v in x.index):
                continue
            events.append(
                _ev(
                    int(b),
                    clock_by_lap,
                    "OVERTAKE",
                    "positive",
                    f"{code} passes {v}",
                    f"Position change P{int(pa)}→P{int(pb)} (derived from lap-end positions).",
                    code,
                )
            )

    # ---- Weather: rain onset ----
    if "rainfall" in laps.columns and laps["rainfall"].notna().any():
        rain = laps.groupby("lap_number")["rainfall"].apply(lambda s: bool(s.dropna().mean() > 0.5) if s.notna().any() else False)
        was = False
        for lap_no, now in rain.items():
            if now and not was:
                events.append(_ev(int(lap_no), clock_by_lap, "WEATHER", "warning", "Rain detected", "Rainfall flagged by the weather feed.", None))
            was = bool(now)

    for e in extra_events or []:
        if not any(x["event_type"] == e["event_type"] and x["lap"] == e["lap"] for x in events):
            events.append(e)

    events.sort(key=lambda e: (e["lap"], e["event_type"]))
    return events


def _ev(lap: int, clocks: dict, etype: str, severity: str, title: str, detail: str, code: Optional[str] = None) -> dict:
    return {
        "lap": int(lap),
        "event_type": etype,
        "severity": severity,
        "title": title,
        "detail": detail,
        "driver_code": code,
        "clock": fmt_clock(clocks.get(lap)),
    }
