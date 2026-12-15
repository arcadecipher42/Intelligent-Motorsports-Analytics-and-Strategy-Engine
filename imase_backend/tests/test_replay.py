import json

import pandas as pd
import pytest

from app.services import replay_service as rs
from app.services import catalog


@pytest.fixture()
def session(db):
    return rs.ReplaySession(db, 2025, "silverstone")


def test_snapshot_uses_only_data_up_to_that_lap(db, session):
    """Deleting every future lap and event must not change the snapshot (no leakage)."""
    lap = 20
    full = session.state(lap)
    ctx = rs.RaceContext(db, session.race)
    ctx.events = [e for e in ctx.events if e["lap"] <= lap]  # remove future events too
    truncated = rs.snapshot_at(ctx, session.df[session.df["lap_number"] <= lap].copy(), lap)
    assert json.dumps(truncated["standings"], sort_keys=True, default=str) == json.dumps(full["standings"], sort_keys=True, default=str)
    assert all(e["lap"] <= lap for e in full["events"])


def test_snapshot_refuses_future_laps(db, session):
    ctx = rs.RaceContext(db, session.race)
    with pytest.raises(AssertionError):
        rs.snapshot_at(ctx, session.df, 5)


def test_best_lap_and_pit_count_never_use_future(session):
    early = session.state(10)["standings"]
    late = session.state(45)["standings"]
    by_code = {s["code"]: s for s in late}
    for s in early:
        l = by_code.get(s["code"])
        if l:  # best lap can only improve, pit stops only increase, as the race unfolds
            assert l["best_lap_sec"] <= s["best_lap_sec"] + 1e-9
            assert l["pit_stops"] >= s["pit_stops"]


def test_replay_positions_are_consistent(db):
    out = rs.build_replay(db, 2025, "silverstone")
    assert out["total_laps"] == len(out["snapshots"]) == 52
    snap = out["snapshots"][29]
    pos = [s["position"] for s in snap["standings"]]
    assert pos == list(range(1, len(pos) + 1))
    gaps = [s["gap_to_leader_sec"] for s in snap["standings"]]
    assert gaps[0] == 0.0 and gaps == sorted(gaps)
    assert snap["standings"][0]["interval_ahead_sec"] == 0.0


def test_counterfactual_is_hypothetical_and_separate(db):
    before = len(rs.RaceContext(db, rs.catalog.resolve_race(db, 2025, "silverstone")).events)
    cf = rs.counterfactual(db, 2025, "silverstone", "ver", 22, "HARD")
    assert cf["is_hypothetical"] is True and any("hypothetical" in a.lower() for a in cf["assumptions"])
    after = len(rs.RaceContext(db, rs.catalog.resolve_race(db, 2025, "silverstone")).events)
    assert before == after  # nothing written into historical data
    laps = cf["lap_by_lap_position"]
    # before the hypothetical stop the two timelines are identical in time terms -> same position
    assert all(p["baseline_pos"] == p["simulated_pos"] for p in laps if p["lap"] < 15)
    assert cf["time_delta_sec"] == pytest.approx(cf["simulated_total_time_sec"] - cf["baseline_total_time_sec"], abs=0.02)


def test_counterfactual_validates_input(db):
    from app.services.errors import DataUnavailable
    with pytest.raises(DataUnavailable):
        rs.counterfactual(db, 2025, "silverstone", "ver", 1, "HARD")
    with pytest.raises(DataUnavailable):
        rs.counterfactual(db, 2025, "silverstone", "ver", 22, "WET")


def test_only_race_session_is_available(db):
    from app.services.errors import NotFound
    with pytest.raises(NotFound):
        rs.live_state(db, 2025, "silverstone", 10, "Qualifying")
