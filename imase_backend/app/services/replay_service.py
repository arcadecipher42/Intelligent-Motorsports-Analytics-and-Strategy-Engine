"""Historical replay, live-style state and hypothetical (counterfactual) pit strategies.

Leak-free by construction: ``snapshot_at`` receives only laps/events with lap <= L, and the replay
builder filters its input to ``lap_number <= L`` before every call. Counterfactuals are computed
separately and are always marked hypothetical.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db import models as m
from app.ingestion.transform import classify_track_status
from app.processing import stats
from app.processing.events import fmt_clock
from app.services import catalog
from app.services.errors import DataUnavailable, NotFound
from app.services.strategy_service import build_context
from app.strategy import engine

TRACK = {"GREEN", "YELLOW", "VSC", "SC", "RED"}
SESSIONS_AVAILABLE = ("Race",)


def _lap_df(db: Session, race: m.Race) -> pd.DataFrame:
    rows = db.execute(select(
        m.Lap.driver_id, m.Lap.lap_number, m.Lap.position, m.Lap.lap_time_sec, m.Lap.sector1_sec, m.Lap.sector2_sec,
        m.Lap.sector3_sec, m.Lap.elapsed_sec, m.Lap.compound, m.Lap.tyre_age, m.Lap.stint, m.Lap.is_pit_in,
        m.Lap.is_pit_out, m.Lap.track_status, m.Lap.is_accurate, m.Lap.deleted, m.Lap.air_temp_c, m.Lap.track_temp_c,
        m.Lap.humidity_pct, m.Lap.rainfall).where(m.Lap.race_id == race.id)).all()
    df = pd.DataFrame(rows, columns=["driver_id", "lap_number", "position", "lap_time_sec", "sector1_sec", "sector2_sec",
                                     "sector3_sec", "elapsed_sec", "compound", "tyre_age", "stint", "is_pit_in",
                                     "is_pit_out", "track_status", "is_accurate", "deleted", "air_temp_c", "track_temp_c",
                                     "humidity_pct", "rainfall"])
    for c in ("is_pit_in", "is_pit_out", "is_accurate", "deleted"):
        df[c] = df[c].astype(bool)
    df["status_class"] = df["track_status"].map(classify_track_status)
    return df


class RaceContext:
    """Static (non-temporal) race facts: driver identities, grid, events."""

    def __init__(self, db: Session, race: m.Race):
        self.race = race
        self.drivers = {d.id: d for d in db.scalars(select(m.Driver))}
        self.team: dict[str, tuple[str, str]] = {}
        for res in db.scalars(select(m.RaceResult).where(m.RaceResult.race_id == race.id)):
            c = db.get(m.Constructor, res.constructor_id)
            self.team[res.driver_id] = (c.name, c.color)
        self.grid = {r.driver_id: r.grid for r in db.scalars(select(m.RaceResult).where(m.RaceResult.race_id == race.id))}
        self.events = [dict(id=f"ev-{e.id}", lap=e.lap, timestamp=e.clock or "--:--:--", type=e.event_type,
                            severity=e.severity, title=e.title, detail=e.detail, driver_code=e.driver_code)
                       for e in db.scalars(select(m.RaceEvent).where(m.RaceEvent.race_id == race.id).order_by(m.RaceEvent.lap, m.RaceEvent.id))]


def _track_state(rows: pd.DataFrame) -> str:
    n = len(rows)
    for st in ("RED", "SC", "VSC", "YELLOW"):
        if (rows["status_class"] == st).sum() >= max(1, n * 0.5):
            return st
    return "GREEN"


def snapshot_at(ctx: RaceContext, laps_upto: pd.DataFrame, lap: int) -> dict:
    """State after ``lap``. ``laps_upto`` MUST contain only laps <= lap (asserted)."""
    assert laps_upto.empty or int(laps_upto["lap_number"].max()) <= lap, "future laps passed into snapshot"
    now = laps_upto[laps_upto["lap_number"] == lap].copy()
    if now.empty:
        return {"lap": lap, "track_status": "GREEN", "standings": [], "events": []}
    now = now.sort_values(["position", "elapsed_sec"], na_position="last")
    now["pos_f"] = range(1, len(now) + 1)
    leader_t = now["elapsed_sec"].iloc[0]
    standings, prev_t = [], None
    for _, r in now.iterrows():
        did = r["driver_id"]
        drv = ctx.drivers[did]
        hist = laps_upto[laps_upto["driver_id"] == did]
        clean = hist[hist["lap_time_sec"].notna() & hist["is_accurate"] & ~hist["deleted"]]
        last = r["lap_time_sec"] if pd.notna(r["lap_time_sec"]) else (clean["lap_time_sec"].iloc[-1] if len(clean) else 0.0)
        best = float(clean["lap_time_sec"].min()) if len(clean) else 0.0
        stints = []
        for sn, g in hist.dropna(subset=["stint"]).groupby("stint"):
            comp = g["compound"].dropna()
            if comp.empty:
                continue
            cg = g[g["lap_time_sec"].notna() & ~g["is_pit_in"] & ~g["is_pit_out"] & (g["track_status"].astype(str) == "1") & g["tyre_age"].notna()]
            deg = 0.0
            if len(cg) >= 4 and cg["tyre_age"].nunique() >= 4:
                deg = float(np.polyfit(cg["tyre_age"].astype(float), (cg["lap_time_sec"] + settings.fuel_effect_sec_per_lap * (cg["lap_number"] - 1)).astype(float), 1)[0])
            stints.append({"stint_number": int(sn), "compound": comp.mode().iloc[0], "start_lap": int(g["lap_number"].min()),
                           "end_lap": int(g["lap_number"].max()), "laps": int(len(g)),
                           "avg_lap_sec": round(float(cg["lap_time_sec"].mean()), 3) if len(cg) else round(float(last), 3),
                           "degradation_per_lap_sec": round(deg, 3)})
        elapsed = r["elapsed_sec"]
        standings.append({
            "position": int(r["pos_f"]), "start_position": int(ctx.grid.get(did) or r["pos_f"]), "driver_id": did,
            "code": drv.code, "name": drv.name, "team": ctx.team.get(did, ("Unknown", "#8A93A2"))[0],
            "team_color": ctx.team.get(did, ("Unknown", "#8A93A2"))[1],
            "gap_to_leader_sec": round(float(elapsed - leader_t), 3) if pd.notna(elapsed) and pd.notna(leader_t) else 0.0,
            "interval_ahead_sec": round(float(elapsed - prev_t), 3) if prev_t is not None and pd.notna(elapsed) else 0.0,
            "last_lap_sec": round(float(last), 3), "best_lap_sec": round(best, 3),
            "sector1_sec": round(float(r["sector1_sec"]), 3) if pd.notna(r["sector1_sec"]) else 0.0,
            "sector2_sec": round(float(r["sector2_sec"]), 3) if pd.notna(r["sector2_sec"]) else 0.0,
            "sector3_sec": round(float(r["sector3_sec"]), 3) if pd.notna(r["sector3_sec"]) else 0.0,
            "compound": r["compound"] if pd.notna(r["compound"]) else "MEDIUM",
            "tyre_age": int(r["tyre_age"]) if pd.notna(r["tyre_age"]) else 0,
            "pit_stops": int(hist["is_pit_in"].sum()), "in_pit": bool(r["is_pit_in"]), "stints": stints})
        prev_t = elapsed
    events = [e for e in ctx.events if e["lap"] <= lap]
    return {"lap": lap, "track_status": _track_state(now), "standings": standings, "events": list(reversed(events))[:40]}


def build_replay(db: Session, season: int, race_id: str) -> dict:
    race = catalog.resolve_race(db, season, race_id)
    if not race.has_laps:
        raise DataUnavailable("This race has no lap data to replay.", "no_lap_data")
    df = _lap_df(db, race)
    ctx = RaceContext(db, race)
    total = int(df["lap_number"].max())
    snaps = [snapshot_at(ctx, df[df["lap_number"] <= lap], lap) for lap in range(1, total + 1)]
    return {"race_id": race.slug, "season": race.season_year, "total_laps": total, "data_source": race.data_source, "snapshots": snaps}


class ReplaySession:
    """Loads a race once so many lap states can be produced cheaply (REST calls and the WebSocket)."""

    def __init__(self, db: Session, season: int, race_id: str, session: str = "Race"):
        if session not in SESSIONS_AVAILABLE:
            raise NotFound(f"Only the Race session is ingested (requested {session}).", "session_unavailable")
        self.race = catalog.resolve_race(db, season, race_id)
        if not self.race.has_laps:
            raise DataUnavailable("This race has no lap data yet.", "no_lap_data")
        self.session = session
        self.df = _lap_df(db, self.race)
        self.ctx = RaceContext(db, self.race)
        self.total = int(self.df["lap_number"].max())
        prof = catalog.circuit_profiles(db).get(self.race.circuit_id, {})
        self.base_sc = round(prof.get("sc_prob", 0.0) * 100)
        self.sc_by_lap: dict[int, float] = {}
        try:  # model probabilities (each lap uses only information up to that lap)
            from app.services import safety_service
            fc = safety_service.forecast(db, season, race_id)
            self.sc_by_lap = {p["lap"]: p["probability_pct"] for p in fc["points"]}
        except Exception:  # noqa: BLE001 - optional enrichment
            pass

    def default_lap(self) -> int:
        return max(2, round(self.total * 0.42))

    def state(self, lap: int) -> dict:
        lap = max(1, min(self.total, lap))
        upto = self.df[self.df["lap_number"] <= lap]
        snap = snapshot_at(self.ctx, upto, lap)
        now = upto[upto["lap_number"] == lap]
        recent = upto[upto["lap_number"] > lap - 5]

        def avg(col):
            v = now[col].dropna()
            return float(v.mean()) if len(v) else 0.0

        rain = recent["rainfall"].dropna()
        r = self.race
        return {
            "race_id": r.slug, "season": r.season_year, "session": self.session, "current_lap": lap, "total_laps": self.total,
            "track_status": snap["track_status"], "air_temp_c": round(avg("air_temp_c"), 1),
            "track_temp_c": round(avg("track_temp_c"), 1), "humidity_pct": round(avg("humidity_pct"), 1),
            "rain_probability_pct": round(float(rain.astype(float).mean()) * 100, 1) if len(rain) else 0.0,
            "safety_car_probability_pct": float(self.sc_by_lap.get(lap, self.base_sc)),
            "standings": snap["standings"], "events": snap["events"],
            "last_updated_label": f"Historical replay · lap {lap}/{self.total} · {r.data_source} data",
            "is_simulated_demo": r.data_source == "synthetic", "data_source": r.data_source,
        }


def live_state(db: Session, season: int, race_id: str, lap: int | None = None, session: str = "Race") -> dict:
    rs = ReplaySession(db, season, race_id, session)
    return rs.state(lap if lap else rs.default_lap())


# ------------------------------------------------------------------ counterfactual
def counterfactual(db: Session, season: int, race_id: str, driver_id: str, pit_lap: int, compound: str) -> dict:
    race = catalog.resolve_race(db, season, race_id)
    driver = catalog.get_driver(db, driver_id)
    if not race.has_laps:
        raise DataUnavailable("This race has no lap data yet.", "no_lap_data")
    df = _lap_df(db, race)
    mine = df[df["driver_id"] == driver.id].sort_values("lap_number")
    if mine.empty:
        raise NotFound(f"{driver.code} has no laps in this race.")
    n = int(mine["lap_number"].max())
    if not 2 <= pit_lap <= n - 2:
        raise DataUnavailable(f"Pit lap must be between 2 and {n - 2} for {driver.code}.", "invalid_pit_lap")
    ctx = build_context(db, race, driver.id)
    if compound not in ctx.tyres:
        raise DataUnavailable(f"No tyre statistics for {compound}.", "insufficient_tyre_data")
    status = {int(r.lap_number): r.status_class for r in mine.itertuples()}

    def loss_at(lap: int) -> float:
        st = status.get(lap, "GREEN")
        ratio = ctx.sc_ratio if st == "SC" else ctx.vsc_ratio if st == "VSC" else 1.0
        return ctx.pit_loss * ratio

    # actual strategy as run
    pits = [int(x) for x in mine.loc[mine["is_pit_in"], "lap_number"] if x < n]
    stint_comps = [c for c in mine.dropna(subset=["stint", "compound"]).groupby("stint")["compound"].agg(lambda s: s.mode().iloc[0])]
    if not stint_comps:
        raise DataUnavailable("Tyre compounds are unknown for this driver (lap data lacks tyre information).", "no_tyre_data")
    start_c, after = stint_comps[0], stint_comps[1:]
    if any(c not in ctx.tyres for c in stint_comps):
        raise DataUnavailable("Some compounds in the actual strategy have no fitted tyre statistics.", "insufficient_tyre_data")
    after = (after + [stint_comps[-1]] * len(pits))[: len(pits)]
    t_act, cum_act = engine.strategy_total(ctx, n, start_c, pits, after, [loss_at(p) for p in pits])
    t_hyp, cum_hyp = engine.strategy_total(ctx, n, start_c, [pit_lap], [compound], [loss_at(pit_lap)])
    delta_cum = np.asarray(cum_hyp) - np.asarray(cum_act)

    actual_cum = mine.set_index("lap_number")["elapsed_sec"]
    others = df[df["driver_id"] != driver.id].pivot(index="lap_number", columns="driver_id", values="elapsed_sec")
    pts = []
    for lap in range(1, n + 1):
        if lap not in actual_cum.index or pd.isna(actual_cum[lap]):
            continue
        ours_base = float(actual_cum[lap])
        ours_sim = ours_base + float(delta_cum[lap - 1])
        peers = others.loc[lap].dropna() if lap in others.index else pd.Series(dtype=float)
        base_pos = int((peers < ours_base).sum()) + 1
        sim_pos = int((peers < ours_sim).sum()) + 1
        pts.append({"lap": lap, "baseline_pos": base_pos, "simulated_pos": sim_pos})
    if not pts:
        raise DataUnavailable("No elapsed-time data available to rank positions.", "no_elapsed_time")
    base_total = float(actual_cum.dropna().iloc[-1])
    sim_total = base_total + float(delta_cum[-1])
    d_t = sim_total - base_total
    bp, sp = pts[-1]["baseline_pos"], pts[-1]["simulated_pos"]
    summary = (f"Pitting {driver.code} once on lap {pit_lap} for {compound} (instead of the actual strategy: "
               f"{' → '.join([start_c] + after)} with stops on {pits or 'none'}) changes modelled race time by {d_t:+.1f}s "
               f"and finishing position from P{bp} to P{sp}.")
    return {
        "baseline_finish_pos": bp, "simulated_finish_pos": sp, "baseline_total_time_sec": round(base_total, 2),
        "simulated_total_time_sec": round(sim_total, 2), "time_delta_sec": round(d_t, 2), "lap_by_lap_position": pts,
        "summary": summary, "is_hypothetical": True,
        "assumptions": [
            "Time change = modelled hypothetical strategy minus modelled actual strategy, added to the driver's real race time.",
            "All other drivers' real lap times are unchanged: no traffic, no blocking, no reaction to the new strategy.",
            "Pit-lane loss uses the actual track status on the stop lap (SC/VSC discounts only if it really was neutralised).",
            f"Data: {race.data_source}. This is a hypothetical simulation, not a historical result.",
        ],
    }
