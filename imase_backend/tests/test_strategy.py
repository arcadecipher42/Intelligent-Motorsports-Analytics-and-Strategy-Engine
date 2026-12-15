import pytest

from app.schemas.api import StrategySimulationInput
from app.strategy import engine as e


def make_ctx(**over):
    base = dict(
        base_lap=90.0, driver_offset=0.0, tyre_mgmt=1.0, fuel=0.03,
        tyres={"SOFT": e.TyreParams(0.09, -0.7, 15, 0.12, "observed"), "MEDIUM": e.TyreParams(0.05, 0.0, 25, 0.12, "observed"),
               "HARD": e.TyreParams(0.03, 0.45, 38, 0.12, "observed")},
        pit_loss=21.0, pit_loss_source="estimated", sc_ratio=0.55, vsc_ratio=0.7, ratio_source="test", sigma=0.2, sigma_source="test")
    base.update(over)
    return e.StrategyContext(**base)


def make_inp(**over):
    d = dict(race_id="x", driver_id="ver", current_lap=20, total_laps=52, current_position=3, current_compound="MEDIUM", tyre_age=14,
             planned_pit_lap=26, target_next_compound="HARD", pit_lane_loss_sec=21.0, planned_stops=1, safety_car_scenario="NONE",
             gap_ahead_sec=1.5, gap_behind_sec=2.0, competitor_tyre_age=16, competitor_compound="MEDIUM", recent_lap_sec=90.0)
    d.update(over)
    return StrategySimulationInput(**d)


def run(ctx=None, **over):
    return e.evaluate(ctx or make_ctx(), make_inp(**over), None, None)


def test_pit_window_is_ordered_and_inside_race():
    r = run()
    assert 20 < r["recommended_window_start"] <= r["optimal_pit_lap"] <= r["recommended_window_end"] <= 50


def test_higher_wear_moves_the_stop_earlier():
    slow = make_ctx(tyres={**make_ctx().tyres, "MEDIUM": e.TyreParams(0.05, 0.0, 25, 0.12)})
    fast_wear = make_ctx(tyres={**make_ctx().tyres, "MEDIUM": e.TyreParams(0.12, 0.0, 18, 0.12)})
    assert run(fast_wear)["optimal_pit_lap"] <= run(slow)["optimal_pit_lap"]


def test_safety_car_reduces_effective_pit_loss_and_flags_opportunity():
    r = run(safety_car_scenario="SC")
    assert r["status_badge"] == "SC OPPORTUNITY" and "SC" in r["explanation"] and "11.6" in r["explanation"]  # 21 * 0.55
    green = run()
    sc_best = min(a["estimated_remaining_race_time_sec"] for a in r["alternatives"])
    assert sc_best < min(a["estimated_remaining_race_time_sec"] for a in green["alternatives"])


def test_changing_planned_pit_lap_changes_user_curve_only():
    a, b = run(planned_pit_lap=24), run(planned_pit_lap=30)
    assert a["optimal_pit_lap"] == b["optimal_pit_lap"]
    assert [p["user_planned_sec"] for p in a["future_pace_curve"]] != [p["user_planned_sec"] for p in b["future_pace_curve"]]
    assert a["estimated_future5_lap_avg_sec"] != b["estimated_future5_lap_avg_sec"]


def test_probabilities_are_bounded_and_monotone_in_gap():
    small = run(gap_ahead_sec=0.5)["undercut"]["success_probability_pct"]
    big = run(gap_ahead_sec=6.0)["undercut"]["success_probability_pct"]
    assert 0 <= big <= small <= 100
    hold_close = run(gap_behind_sec=0.4)["overcut"]["success_probability_pct"]
    hold_far = run(gap_behind_sec=8.0)["overcut"]["success_probability_pct"]
    assert hold_close <= hold_far


def test_race_leader_has_no_undercut_target():
    r = run(current_position=1, gap_ahead_sec=0.0)
    assert r["undercut"]["success_probability_pct"] == 0.0 and "leader" in r["undercut"]["explanation"].lower()


def test_alternatives_sorted_best_first_and_standard_is_optimal_single_stop():
    r = run()
    deltas = [a["delta_to_optimal_sec"] for a in r["alternatives"]]
    assert deltas == sorted(deltas) and deltas[0] == 0.0
    std = next(a for a in r["alternatives"] if a["id"] == "standard")
    early = next(a for a in r["alternatives"] if a["id"] == "early")
    delayed = next(a for a in r["alternatives"] if a["id"] == "delayed")
    assert std["estimated_remaining_race_time_sec"] <= min(early["estimated_remaining_race_time_sec"], delayed["estimated_remaining_race_time_sec"])


def test_missing_compound_data_is_an_error_not_a_guess():
    ctx = make_ctx(tyres={"MEDIUM": make_ctx().tyres["MEDIUM"]})
    with pytest.raises(e.StrategyDataError):
        e.evaluate(ctx, make_inp(target_next_compound="HARD"), None, None)
    with pytest.raises(e.StrategyDataError):
        run(current_lap=50)  # < 3 laps left


def test_assumptions_are_stated():
    a = " ".join(run()["assumptions"])
    assert "pit-lane time loss" in a.lower() and "σ" in a and "fuel" in a.lower()


def test_whole_race_model_matches_sum_of_laps():
    ctx = make_ctx()
    total, cum = e.strategy_total(ctx, 10, "MEDIUM", [5], ["HARD"], [20.0])
    assert cum[-1] == pytest.approx(total) and len(cum) == 10
    no_stop, _ = e.strategy_total(ctx, 10, "MEDIUM", [], [], [])
    assert total > no_stop - 5  # one stop costs the pit loss, partly repaid by fresh tyres
