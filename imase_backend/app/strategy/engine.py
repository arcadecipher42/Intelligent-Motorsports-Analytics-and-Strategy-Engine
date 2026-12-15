"""Pit-stop strategy engine (pure functions; no database access).

Lap-time model (all parameters supplied by ``StrategyContext``, fitted from data in processing.stats):

    t(lap, compound, age) = base + driver_offset + compound_offset
                            + deg_slope * tyre_mgmt * age + cliff(age) - fuel * (lap - 1)
    cliff(age) = coeff * (age - cliff_age)^1.5   for age > cliff_age

Undercut/overcut success probabilities are normal-CDF estimates using the lap-time noise sigma measured
from the data. Everything is an *estimate* from a simplified model (no traffic, no rival strategies).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Optional

DRY = ("SOFT", "MEDIUM", "HARD")
ADVANCE_LAPS = 2  # laps the rival is assumed to wait before responding to an undercut
AVG_INTERVAL_FALLBACK = 1.8  # s between cars, used only when standings are unavailable


class StrategyDataError(ValueError):
    """Raised when the data needed for an honest estimate is missing."""


@dataclass
class TyreParams:
    deg: float
    offset: float
    cliff_age: float
    cliff_coeff: float
    cliff_source: str = "extrapolated"
    n_stints: int = 0
    scope: str = "circuit"  # circuit | global


@dataclass
class RivalInfo:
    code: str
    name: str
    color: str
    tyre_age: int
    compound: str
    offset: float = 0.0
    tyre_mgmt: float = 1.0
    assumed: bool = False


@dataclass
class StrategyContext:
    base_lap: float
    driver_offset: float
    tyre_mgmt: float
    fuel: float
    tyres: dict[str, TyreParams]
    pit_loss: float
    pit_loss_source: str
    sc_ratio: float
    vsc_ratio: float
    ratio_source: str
    sigma: float
    sigma_source: str
    overtaking_difficulty: str = "Medium"
    avg_interval: float = AVG_INTERVAL_FALLBACK
    data_source: str = "real"
    notes: list[str] = field(default_factory=list)


def _p(ctx: StrategyContext, comp: str) -> TyreParams:
    if comp not in ctx.tyres:
        raise StrategyDataError(
            f"No fitted tyre data for compound {comp} at this circuit or globally "
            f"(available: {', '.join(sorted(ctx.tyres)) or 'none'}).")
    return ctx.tyres[comp]


def lap_time(ctx: StrategyContext, comp: str, age: float, lap: int, tyre_mgmt: Optional[float] = None,
             driver_offset: Optional[float] = None) -> float:
    p = _p(ctx, comp)
    tm = ctx.tyre_mgmt if tyre_mgmt is None else tyre_mgmt
    off = ctx.driver_offset if driver_offset is None else driver_offset
    cliff = p.cliff_coeff * (age - p.cliff_age) ** 1.5 if p.cliff_age is not None and age > p.cliff_age else 0.0
    return ctx.base_lap + off + p.offset + p.deg * tm * age + cliff - ctx.fuel * (lap - 1)


def remaining_time(ctx: StrategyContext, cur_lap: int, total: int, comp: str, age: int, pit_laps: list[int],
                   comps_after: list[str], first_loss: float, other_loss: Optional[float] = None) -> float:
    """Sum of lap times for laps cur_lap+1..total with stops at ``pit_laps`` (stop lap pays the loss and
    starts the next compound at age 1)."""
    other_loss = ctx.pit_loss if other_loss is None else other_loss
    total_s, c, a, k = 0.0, comp, age, 0
    for lap in range(cur_lap + 1, total + 1):
        if k < len(pit_laps) and lap == pit_laps[k]:
            total_s += first_loss if k == 0 else other_loss
            c = comps_after[k] if k < len(comps_after) else c
            a = 1
            k += 1
        else:
            a += 1
        total_s += lap_time(ctx, c, a, lap)
    return total_s


def _phi(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def evaluate(ctx: StrategyContext, inp, rival_ahead: Optional[RivalInfo], rival_behind: Optional[RivalInfo],
             historical: Optional[list[dict]] = None) -> dict:
    """``inp`` is a StrategySimulationInput. Returns kwargs for StrategyEvaluationResult (snake_case)."""
    cur, total = inp.current_lap, inp.total_laps
    if total - cur < 3:
        raise StrategyDataError("Fewer than 3 laps remain; a pit-stop analysis is not meaningful.")
    cmp_now, cmp_next = inp.current_compound, inp.target_next_compound
    now_p, next_p = _p(ctx, cmp_now), _p(ctx, cmp_next)
    loss_green = inp.pit_lane_loss_sec
    ratio = {"NONE": 1.0, "SC": ctx.sc_ratio, "VSC": ctx.vsc_ratio}[inp.safety_car_scenario]
    eff_loss = round(loss_green * ratio, 2)
    remaining = max(1, total - cur)
    lo = min(total - 2, cur + 1)
    hi = max(lo, total - 3)

    def first_loss(lap: int) -> float:
        return eff_loss if lap <= cur + 2 else loss_green

    def rt(pits, comps):
        return remaining_time(ctx, cur, total, cmp_now, inp.tyre_age, pits, comps, first_loss(pits[0]) if pits else 0.0, loss_green)

    best_t, opt = math.inf, min(hi, max(lo, inp.planned_pit_lap))
    for cand in range(lo, hi + 1):
        t = rt([cand], [cmp_next])
        if t < best_t:
            best_t, opt = t, cand
    win_start = max(cur + 1, opt - 2)
    win_end = min(total - 2, opt + 2)

    deg_now = round(now_p.deg * ctx.tyre_mgmt, 3)
    cliff_age = now_p.cliff_age if now_p.cliff_age is not None else inp.tyre_age + 99
    laps_to_cliff = cliff_age - inp.tyre_age

    badge = "MONITOR"
    if inp.safety_car_scenario != "NONE" and remaining > 6:
        badge = "SC OPPORTUNITY"
    elif opt <= cur + 1 or laps_to_cliff <= 1.5:
        badge = "BOX THIS LAP"
    elif opt - cur > 6:
        badge = "EXTEND STINT"
    elif remaining <= 4:
        badge = "HOLD"

    # ---- user's planned 5-lap average
    s, comp, age = 0.0, cmp_now, inp.tyre_age
    for i in range(1, 6):
        lap = min(total, cur + i)
        if lap == inp.planned_pit_lap:
            comp, age = cmp_next, 1
        else:
            age += 1
        s += lap_time(ctx, comp, age, lap)
    fut5 = round(s / 5, 3)

    # ---- alternatives
    early = max(cur + 1, opt - 3)
    delayed = min(total - 2, opt + 4)
    avail = set(ctx.tyres)
    hard_c = "HARD" if "HARD" in avail else cmp_next
    med_c = "MEDIUM" if "MEDIUM" in avail else cmp_next
    soft_c = "SOFT" if "SOFT" in avail else cmp_next
    one_stop_lap = min(total - 3, opt + 1)

    two_best, two_laps, two_comps = math.inf, [early, min(total - 2, early + 6)], [cmp_next, soft_c if cmp_next != soft_c else med_c]
    if remaining > 14:
        for l1 in range(cur + 1, max(cur + 2, total - 12), 2):
            for l2 in range(l1 + 8, total - 3, 2):
                t = rt([l1, l2], two_comps)
                if t < two_best:
                    two_best, two_laps = t, [l1, l2]
    two_t = rt(two_laps, two_comps)

    raw = [
        ("standard", f"Standard Optimal ({cmp_now[0]}→{cmp_next[0]})", "Standard", [opt], [cmp_next], rt([opt], [cmp_next]), "LOW",
         f"Pits on lap {opt}, the lap that minimises modelled remaining race time (pit loss {eff_loss if opt <= cur + 2 else loss_green:.1f}s)."),
        ("early", f"Early Stop ({cmp_now[0]}→{cmp_next[0]})", "Early", [early], [cmp_next], rt([early], [cmp_next]), "MEDIUM",
         f"Stops {opt - early} laps before the modelled optimum; defends against an undercut, costs stint length."),
        ("delayed", f"Delayed Extension ({cmp_now[0]}→{cmp_next[0]})", "Delayed", [delayed], [cmp_next], rt([delayed], [cmp_next]),
         "HIGH" if laps_to_cliff < 5 else "MEDIUM",
         f"Runs to lap {delayed}; tyre age then {inp.tyre_age + delayed - cur} vs modelled cliff ~{cliff_age:.0f}."),
        ("one-stop", f"One-Stop ({cmp_now[0]}→{hard_c[0]})", "One-Stop", [one_stop_lap], [hard_c], rt([one_stop_lap], [hard_c]), "LOW",
         f"Single stop onto {hard_c} to the flag; one pit-lane visit ({loss_green:.1f}s)."),
        ("two-stop", f"Two-Stop ({cmp_now[0]}→{two_comps[0][0]}→{two_comps[1][0]})", "Two-Stop", two_laps, two_comps, two_t, "HIGH",
         f"Two extra stops (laps {two_laps[0]}, {two_laps[1]}); "
         + ("track position is hard to regain here." if ctx.overtaking_difficulty == "High" else "relies on on-track pace advantage.")),
        ("undercut", f"Immediate Undercut (Lap {cur + 1})", "Undercut", [cur + 1], [cmp_next], rt([cur + 1], [cmp_next]), "MEDIUM",
         f"Stops next lap to use fresh {cmp_next} against the car ahead (gap {inp.gap_ahead_sec:.2f}s)."),
        ("overcut", f"Overcut (Lap {min(total - 2, cur + 4)})", "Overcut", [min(total - 2, cur + 4)], [cmp_next],
         rt([min(total - 2, cur + 4)], [cmp_next]), "HIGH" if laps_to_cliff < 4 else "MEDIUM",
         "Stays out while rivals stop, relying on tyre life and clean air."),
    ]
    tmin = min(r[5] for r in raw)
    gap_b = max(inp.gap_behind_sec, 0.0)
    alts = []
    for id_, name, cat, laps_, comps, t, rk, summ in raw:
        delta = round(t - tmin, 2)
        lost = 0 if delta <= gap_b else 1 + int((delta - gap_b) / max(ctx.avg_interval, 0.5))
        alts.append({"id": id_, "name": name, "category": cat, "pit_laps": laps_, "compounds": comps,
                     "estimated_remaining_race_time_sec": round(t, 2), "delta_to_optimal_sec": delta,
                     "projected_finish_pos": max(1, inp.current_position + lost), "risk": rk, "summary": summ})
    alts.sort(key=lambda a: a["delta_to_optimal_sec"])

    # ---- undercut vs car ahead
    assumed_notes: list[str] = []
    ra = rival_ahead or RivalInfo("—", "No car ahead" if inp.current_position == 1 else "Car ahead", "#8A93A2",
                                  inp.competitor_tyre_age, inp.competitor_compound, assumed=True)
    ra_off = ra.offset
    n = ADVANCE_LAPS
    g_us = 0.0
    first_diff = 0.0
    for i in range(1, n + 1):
        rival_t = lap_time(ctx, ra.compound if ra.compound in ctx.tyres else cmp_now, ra.tyre_age + i, cur + i, ra.tyre_mgmt, ra_off)
        ours_t = lap_time(ctx, cmp_next, i, cur + i)  # fresh tyre (lap-1 in the model)
        if i == 1:
            first_diff = rival_t - ours_t
        g_us += rival_t - ours_t
    sig_u = max(ctx.sigma, 0.05) * math.sqrt(2 * n)
    margin_u = g_us - inp.gap_ahead_sec
    p_under = _phi(margin_u / sig_u) if inp.current_position > 1 else 0.0

    # ---- overcut (our position vs the car behind): we stay out to the optimum, they stop now
    rb = rival_behind or RivalInfo("—", "Car behind", "#8A93A2", inp.behind_tyre_age or inp.tyre_age,
                                   inp.behind_compound or cmp_now, assumed=True)
    cand_oc = max(cur + 2, min(total - 2, opt if opt > cur + 1 else cur + 4))
    k = max(1, cand_oc - cur - 1)
    threat, first_oc = 0.0, 0.0
    for i in range(1, k + 1):
        ours_old = lap_time(ctx, cmp_now, inp.tyre_age + i, cur + i)
        rival_new = lap_time(ctx, cmp_next, i, cur + i, rb.tyre_mgmt, rb.offset)
        if i == 1:
            first_oc = ours_old - rival_new
        threat += ours_old - rival_new
    margin_o = (max(inp.gap_behind_sec, 0.0)) - threat
    sig_o = max(ctx.sigma, 0.05) * math.sqrt(2 * k)
    p_hold = _phi(margin_o / sig_o)

    risk = "LOW"
    if laps_to_cliff < 2 or p_hold < 0.30:
        risk = "HIGH"
    elif inp.safety_car_scenario != "NONE" or p_hold < 0.60 or (inp.current_position > 1 and inp.gap_ahead_sec < 1.0):
        risk = "MEDIUM"

    # ---- future pace curves
    horizon = min(14, remaining)
    curve = []
    sa, oc, oa, uc, ua = inp.tyre_age, cmp_now, inp.tyre_age, cmp_now, inp.tyre_age
    for i in range(1, horizon + 1):
        lap = cur + i
        sa += 1
        if lap == opt:
            oc, oa = cmp_next, 1
        else:
            oa += 1
        if lap == inp.planned_pit_lap:
            uc, ua = cmp_next, 1
        else:
            ua += 1
        curve.append({
            "lap": lap, "stay_out_sec": round(lap_time(ctx, cmp_now, sa, lap), 3),
            "pit_optimal_sec": round(lap_time(ctx, oc, oa, lap) + (eff_loss if lap == opt and opt <= cur + 2 else (loss_green if lap == opt else 0)) * 0.15, 3),
            "user_planned_sec": round(lap_time(ctx, uc, ua, lap) + (loss_green * 0.15 if lap == inp.planned_pit_lap else 0), 3)})

    # ---- stint plan
    stint_start = max(1, cur - inp.tyre_age + 1)
    plan = []
    hist = historical or []
    for h in hist:
        plan.append({"label": h["label"], "compound": h["compound"], "start_lap": h["start_lap"], "end_lap": h["end_lap"], "is_historical": True})
    if not hist and stint_start > 1:
        plan.append({"label": "Earlier stint(s) (compound unknown)", "compound": cmp_now, "start_lap": 1,
                     "end_lap": stint_start - 1, "is_historical": True})
    plan.append({"label": "Current stint", "compound": cmp_now, "start_lap": stint_start, "end_lap": inp.planned_pit_lap, "is_historical": False})
    if inp.planned_stops == 2 and inp.planned_pit_lap < total - 8:
        best2, l2 = math.inf, min(total - 3, inp.planned_pit_lap + 8)
        c3 = soft_c if cmp_next != soft_c else med_c
        for cand in range(inp.planned_pit_lap + 6, total - 3):
            t = remaining_time(ctx, cur, total, cmp_now, inp.tyre_age, [inp.planned_pit_lap, cand], [cmp_next, c3], loss_green, loss_green)
            if t < best2:
                best2, l2 = t, cand
        plan.append({"label": "Second stint (projected)", "compound": cmp_next, "start_lap": inp.planned_pit_lap + 1, "end_lap": l2, "is_historical": False})
        plan.append({"label": "Final stint (projected)", "compound": c3, "start_lap": l2 + 1, "end_lap": total, "is_historical": False})
    else:
        plan.append({"label": "Final stint (projected)", "compound": cmp_next, "start_lap": inp.planned_pit_lap + 1, "end_lap": total, "is_historical": False})

    # ---- explanation + assumptions
    if inp.safety_car_scenario != "NONE":
        explanation = (f"Under {inp.safety_car_scenario} the pit-lane loss is modelled at {eff_loss:.1f}s instead of {loss_green:.1f}s "
                       f"(ratio {ratio:.2f}, {ctx.ratio_source}). Stopping immediately onto {cmp_next} gives the lowest modelled remaining time.")
    else:
        explanation = (f"{cmp_now} (age {inp.tyre_age}) is losing about {deg_now:.3f}s/lap"
                       + (f", with a modelled cliff near tyre age {cliff_age:.0f} ({now_p.cliff_source})" if now_p.cliff_age else "")
                       + f". Modelled remaining race time is minimised by stopping on lap {opt} (window L{win_start}–L{win_end}) onto {cmp_next}.")
    assumptions = [
        f"Fuel burn modelled as {ctx.fuel:.3f}s/lap faster (assumption; it cannot be separated from tyre wear within a stint).",
        f"Base lap {ctx.base_lap:.2f}s (field median, reference compound, fresh tyre, lap-1 fuel); driver offset {ctx.driver_offset:+.3f}s; tyre-management factor {ctx.tyre_mgmt:.2f}.",
        f"{cmp_now}: {now_p.deg:.3f}s/lap wear ({now_p.scope}-level fit, {now_p.n_stints} stints); cliff at age {now_p.cliff_age:.0f} ({now_p.cliff_source})." if now_p.cliff_age else f"{cmp_now}: {now_p.deg:.3f}s/lap wear ({now_p.scope}-level fit).",
        f"{cmp_next}: {next_p.deg:.3f}s/lap wear, pace offset {next_p.offset:+.2f}s vs MEDIUM ({next_p.scope}-level fit, cliff {next_p.cliff_source}).",
        f"Pit-lane time loss {loss_green:.1f}s ({ctx.pit_loss_source}); {inp.safety_car_scenario} scenario -> {eff_loss:.1f}s ({ctx.ratio_source}).",
        f"Lap-time noise σ = {ctx.sigma:.3f}s ({ctx.sigma_source}) is used for the undercut/overcut probabilities.",
        f"Undercut assumes the car ahead responds after {ADVANCE_LAPS} laps; no traffic, safety-car or rival-strategy changes are modelled.",
    ]
    if ra.assumed:
        assumptions.append("Car ahead's identity was not provided; its tyre state comes from the request inputs.")
    if rb.assumed:
        assumptions.append("Car behind's tyre state was not provided; it is assumed equal to the driver's own compound and age.")
    assumptions.extend(ctx.notes)

    def pos_delta_under():
        return 1 if (p_under > 0.5 and inp.current_position > 1) else 0

    return {
        "recommended_window_start": win_start, "recommended_window_end": win_end, "optimal_pit_lap": opt,
        "status_badge": badge, "current_deg_per_lap_sec": deg_now, "strategy_risk": risk,
        "estimated_future5_lap_avg_sec": fut5, "explanation": explanation, "assumptions": assumptions,
        "alternatives": alts,
        "undercut": {
            "type": "UNDERCUT", "competitor_code": ra.code, "competitor_name": ra.name, "competitor_team_color": ra.color,
            "competitor_tyre_age": ra.tyre_age, "competitor_compound": ra.compound if ra.compound in ("SOFT", "MEDIUM", "HARD", "INTER", "WET") else cmp_now,
            "estimated_pace_diff_sec": round(first_diff, 2), "candidate_pit_lap": cur + 1,
            "potential_position_delta": pos_delta_under(), "estimated_time_advantage_sec": round(margin_u, 2),
            "success_probability_pct": round(100 * p_under, 1),
            "explanation": (f"Pitting on lap {cur + 1} gives ~{first_diff:+.2f}s/lap on fresh {cmp_next} versus {ra.code}'s {ra.tyre_age}-lap {ra.compound}; "
                            f"over {n} laps that is {g_us:+.2f}s against a {inp.gap_ahead_sec:.2f}s gap (margin {margin_u:+.2f}s, σ {sig_u:.2f}s).")
            if inp.current_position > 1 else "Race leader: there is no car ahead to undercut.",
        },
        "overcut": {
            "type": "OVERCUT", "competitor_code": rb.code, "competitor_name": rb.name, "competitor_team_color": rb.color,
            "competitor_tyre_age": rb.tyre_age, "competitor_compound": rb.compound if rb.compound in ("SOFT", "MEDIUM", "HARD", "INTER", "WET") else cmp_now,
            "estimated_pace_diff_sec": round(first_oc, 2), "candidate_pit_lap": cand_oc,
            "potential_position_delta": 0 if p_hold >= 0.5 else -1, "estimated_time_advantage_sec": round(margin_o, 2),
            "success_probability_pct": round(100 * p_hold, 1),
            "explanation": (f"If {rb.code} stops now and we stay out until lap {cand_oc}, their fresh-tyre advantage totals {threat:+.2f}s "
                            f"against a {inp.gap_behind_sec:.2f}s gap (margin {margin_o:+.2f}s); probability we keep the place ≈ {100 * p_hold:.0f}%."),
        },
        "stint_plan": plan, "candidate_pit_laps": sorted({early, opt, delayed}),
        "historical_pit_laps": [h["end_lap"] for h in hist] if hist else ([stint_start - 1] if stint_start > 1 else []),
        "future_pace_curve": curve,
    }


def strategy_total(ctx: StrategyContext, total: int, start_comp: str, pit_laps: list[int], comps_after: list[str],
                   losses: list[float]) -> tuple[float, list[float]]:
    """Whole-race modelled time from lap 1 (age 0, lap-1 fuel) and the cumulative time after each lap.
    ``losses[k]`` is the pit-lane loss paid at ``pit_laps[k]`` (already scaled for SC/VSC if relevant)."""
    cum, t, c, a, k = [], 0.0, start_comp, 0, 0
    for lap in range(1, total + 1):
        if k < len(pit_laps) and lap == pit_laps[k]:
            t += losses[k]
            c = comps_after[k] if k < len(comps_after) else c
            a = 1
            k += 1
        else:
            a += 1
        t += lap_time(ctx, c, a, lap)
        cum.append(t)
    return t, cum
