"""SYNTHETIC DEMO DATA GENERATOR.

This produces *simulated* races (tagged ``data_source='synthetic'``) so the whole stack - processing,
ML, strategy engine, API and frontend - can be run end-to-end when real F1 data has not been ingested
(e.g. no network). It is never run automatically, never overwrites a real race, and everything built
from it is labelled synthetic in the API. Real analytics always take precedence once real data exists.

The generating process (compound pace, wear, cliff, fuel burn, pit loss, SC periods, noise) uses *hidden*
parameters. The pipeline has to recover them from laps, exactly as it would from real data.
"""
from __future__ import annotations

import logging
from typing import Optional

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import models as m
from app.ingestion import repository as repo
from app.processing import stats

log = logging.getLogger(__name__)

# (code, number, name, constructor_id, constructor name, colour, skill offset, tyre mgmt)
DRIVERS = [
    ("VER", 1, "Max Verstappen", "red_bull", "Red Bull Racing", "#3671C6", -0.22, 0.92),
    ("NOR", 4, "Lando Norris", "mclaren", "McLaren", "#FF8000", -0.18, 0.94),
    ("LEC", 16, "Charles Leclerc", "ferrari", "Ferrari", "#E8002D", -0.16, 0.96),
    ("PIA", 81, "Oscar Piastri", "mclaren", "McLaren", "#FF8000", -0.11, 0.95),
    ("HAM", 44, "Lewis Hamilton", "ferrari", "Ferrari", "#E8002D", -0.12, 0.91),
    ("RUS", 63, "George Russell", "mercedes", "Mercedes", "#27F4D2", -0.07, 0.97),
    ("SAI", 55, "Carlos Sainz", "williams", "Williams", "#64C4FF", 0.08, 0.94),
    ("ANT", 12, "Kimi Antonelli", "mercedes", "Mercedes", "#27F4D2", 0.04, 1.01),
    ("ALO", 14, "Fernando Alonso", "aston_martin", "Aston Martin", "#229971", 0.14, 0.93),
    ("GAS", 10, "Pierre Gasly", "alpine", "Alpine", "#0093CC", 0.28, 1.00),
    ("TSU", 22, "Yuki Tsunoda", "rb", "Racing Bulls", "#6692FF", 0.31, 1.03),
    ("ALB", 23, "Alex Albon", "williams", "Williams", "#64C4FF", 0.24, 0.96),
]

# slug, round, name, circuit name, country, laps, length km, base lap, pit loss, abrasion mult, p(SC)
CIRCUITS = [
    ("bahrain", 1, "Bahrain Grand Prix", "Bahrain International Circuit", "Bahrain", 57, 5.412, 93.4, 22.8, 1.15, 0.26),
    ("suzuka", 4, "Japanese Grand Prix", "Suzuka International Racing Course", "Japan", 53, 5.807, 91.9, 22.1, 1.15, 0.36),
    ("silverstone", 12, "British Grand Prix", "Silverstone Circuit", "United Kingdom", 52, 5.891, 88.65, 20.4, 1.15, 0.34),
    ("spa", 14, "Belgian Grand Prix", "Circuit de Spa-Francorchamps", "Belgium", 44, 7.004, 105.8, 21.6, 1.0, 0.42),
    ("monza", 16, "Italian Grand Prix", "Autodromo Nazionale Monza", "Italy", 53, 5.793, 82.1, 23.9, 0.85, 0.31),
    ("marina_bay", 18, "Singapore Grand Prix", "Marina Bay Street Circuit", "Singapore", 62, 4.94, 96.3, 27.4, 1.0, 0.72),
    ("interlagos", 21, "São Paulo Grand Prix", "Autódromo José Carlos Pace", "Brazil", 71, 4.309, 72.4, 21.2, 1.0, 0.54),
]

# HIDDEN ground truth used only to generate the data
_TRUE = {
    "SOFT": {"off": -0.70, "deg": 0.085, "cliff": 17},
    "MEDIUM": {"off": 0.0, "deg": 0.052, "cliff": 27},
    "HARD": {"off": 0.45, "deg": 0.032, "cliff": 40},
}
_FUEL = 0.032
_POINTS = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1]


def seed_demo(db: Session, seasons: list[int] | None = None, seed: int = 42, progress=lambda _: None) -> dict:
    """Generate synthetic races for ``seasons`` and compute derived statistics."""
    seasons = seasons or [2022, 2023, 2024, 2025, 2026]
    rng_master = np.random.default_rng(seed)
    created = skipped = 0

    for code, number, name, cid, cname, color, _, _ in DRIVERS:
        repo.upsert_constructor(db, cid, cname, color)
        repo.upsert_driver(db, code, name, number)
    db.flush()

    for season in seasons:
        for (slug, rnd, gp, cname, country, laps, length, base, pit, abr, p_sc) in CIRCUITS:
            existing = db.scalar(select(m.Race).where(m.Race.season_year == season, m.Race.slug == slug))
            if existing is not None and existing.data_source == "real":
                skipped += 1
                progress(f"{season} {gp}: real data present, not overwritten")
                continue
            rng = np.random.default_rng(int(rng_master.integers(0, 2**31 - 1)))
            circuit = repo.upsert_circuit(db, slug, cname, country, length)
            race = repo.upsert_race(db, season, rnd, slug, gp, circuit, f"{season}-01-01", "synthetic", laps)
            repo.clear_race_data(db, race.id)
            _generate_race(db, rng, race, laps, length, base, pit, abr, p_sc)
            created += 1
            progress(f"{season} {gp}: synthetic race generated")
    db.flush()
    out = stats.recompute_all(db)
    return {"races_created": created, "races_skipped": skipped, **out}


def _generate_race(db: Session, rng: np.random.Generator, race: m.Race, laps: int, length_km: float,
                   base: float, pit_loss: float, abr: float, p_sc: float) -> None:
    n = len(DRIVERS)
    grid_order = np.argsort([d[6] + rng.normal(0, 0.25) for d in DRIVERS])  # grid slot -> driver idx
    grid_of = {int(drv): slot + 1 for slot, drv in enumerate(grid_order)}

    # --- neutralisation periods
    status = {lap: "1" for lap in range(1, laps + 1)}
    periods: list[tuple[int, int, str]] = []
    if rng.random() < min(0.95, p_sc * 1.35):
        # onset mixture: start-phase incidents are common in real racing, the rest is spread over the race
        start = int(rng.integers(2, 7)) if rng.random() < 0.35 else int(rng.integers(5, max(6, laps - 10)))
        kind = "4" if rng.random() < 0.8 else "6"
        length = int(rng.integers(3, 6)) if kind == "4" else int(rng.integers(2, 4))
        periods.append((start, min(laps - 2, start + length), kind))
        for lap in range(start, min(laps - 2, start + length) + 1):
            status[lap] = kind
    if rng.random() < 0.25:  # a second, shorter VSC
        s2 = int(rng.integers(4, max(5, laps - 6)))
        if all(status[l] == "1" for l in range(s2, min(laps, s2 + 2) + 1)):
            for lap in range(s2, min(laps, s2 + 2) + 1):
                status[lap] = "6"
    yellow_laps = set(int(x) for x in rng.integers(3, laps - 2, size=int(rng.integers(0, 3))))
    for yl in yellow_laps:
        if status[yl] == "1":
            status[yl] = "2"
    sc_start = periods[0][0] if periods else None

    track_temp0 = float(rng.uniform(26, 44))
    air0 = track_temp0 - float(rng.uniform(8, 13))

    # --- strategies
    plans = []
    for i in range(n):
        two = rng.random() < 0.3
        pool = ["SOFT", "MEDIUM", "HARD"]
        first = str(rng.choice(pool, p=[0.3, 0.5, 0.2]))
        comps = [first]
        for _ in range(2 if two else 1):
            comps.append(str(rng.choice([c for c in pool if c != comps[-1]])))
        stops = sorted(
            [int(laps * rng.uniform(0.22, 0.34)), int(laps * rng.uniform(0.55, 0.72))] if two
            else [int(laps * rng.uniform(0.30, 0.56))]
        )
        if sc_start and rng.random() < 0.45 and 8 <= sc_start <= laps - 12:
            stops[0] = sc_start  # opportunistic stop under SC
            stops = sorted(set(stops))
            comps = comps[: len(stops) + 1]
        plans.append((comps, stops))

    retire_lap = {i: int(rng.integers(8, laps - 3)) for i in range(n) if rng.random() < 0.05}

    rows: list[dict] = []
    elapsed = {i: 0.3 * (grid_of[i] - 1) for i in range(n)}
    pit_logs: list[tuple[int, int, float]] = []
    for i, (code, _, _, _, _, _, skill, tm) in enumerate(DRIVERS):
        comps, stops = plans[i]
        stint, age, ci = 1, 0, 0
        for lap in range(1, laps + 1):
            if lap > retire_lap.get(i, laps + 1):
                break
            comp = comps[ci]
            age += 1
            st = status[lap]
            tr = _TRUE[comp]
            if st in ("4", "6"):
                t = base * (1.38 if st == "4" else 1.26) + rng.normal(0, 0.25)
            else:
                cliff_age = tr["cliff"] / abr
                cliff = ((age - cliff_age) ** 1.5) * 0.12 if age > cliff_age else 0.0
                t = (base + skill + tr["off"] + tr["deg"] * abr * tm * age + cliff
                     - _FUEL * (lap - 1) + rng.normal(0, 0.17))
                if st == "2":
                    t += 0.6
            if lap == 1:
                t += 4.5 + 0.22 * (grid_of[i] - 1)
            is_in = lap in stops and lap < laps
            is_out = (lap - 1) in stops and lap > 1
            if is_in or is_out:
                ratio = 1.0 if st == "1" or st == "2" else (0.55 if st == "4" else 0.70)
                t += 0.5 * pit_loss * ratio
            elapsed[i] += t
            s1, s2 = t * 0.31 + rng.normal(0, 0.05), t * 0.39 + rng.normal(0, 0.05)
            rows.append({
                "driver_code": code, "lap_number": lap, "position": None, "lap_time_sec": round(float(t), 3),
                "sector1_sec": round(float(s1), 3), "sector2_sec": round(float(s2), 3),
                "sector3_sec": round(float(t - s1 - s2), 3), "elapsed_sec": round(float(elapsed[i]), 3),
                "compound": comp, "tyre_age": age, "stint": stint, "is_pit_in": is_in, "is_pit_out": is_out,
                "track_status": st, "is_accurate": True, "deleted": False,
                "air_temp_c": round(air0 + rng.normal(0, 0.15), 1),
                "track_temp_c": round(track_temp0 + 3 * np.sin(lap / laps * np.pi) + rng.normal(0, 0.2), 1),
                "humidity_pct": round(float(rng.uniform(40, 60)), 1), "rainfall": False,
            })
            if is_in:
                pit_logs.append((i, lap, float(pit_loss * (1.0 if st in ("1", "2") else 0.6) + 2.0 + rng.normal(0, 0.4))))
                stint += 1
                age = 0
                ci += 1

    # positions per lap by cumulative time
    by_lap: dict[int, list[dict]] = {}
    for r in rows:
        by_lap.setdefault(r["lap_number"], []).append(r)
    for lap, rs in by_lap.items():
        for pos, r in enumerate(sorted(rs, key=lambda x: x["elapsed_sec"]), start=1):
            r["position"] = pos

    repo.save_laps(db, race, rows)
    for i, lap, dur in pit_logs:
        db.add(m.PitStop(race_id=race.id, driver_id=DRIVERS[i][0].lower(), stop_number=sum(
            1 for j, l, _ in pit_logs if j == i and l <= lap), lap=lap, duration_sec=round(dur, 3)))

    # results (final ranking: more laps first, then elapsed)
    last_lap = {i: max(r["lap_number"] for r in rows if r["driver_code"] == DRIVERS[i][0]) for i in range(n)}
    ranking = sorted(range(n), key=lambda i: (-last_lap[i], elapsed[i]))
    for rank, i in enumerate(ranking, start=1):
        code, _, _, cid, _, _, _, _ = DRIVERS[i]
        retired = last_lap[i] < laps - 1
        db.add(m.RaceResult(
            race_id=race.id, driver_id=code.lower(), constructor_id=cid, grid=grid_of[i],
            position=None if retired else rank, status="Retired" if retired else "Finished",
            points=float(_POINTS[rank - 1]) if rank <= 10 and not retired else 0.0,
            laps_completed=last_lap[i], total_time_sec=None if retired else round(elapsed[i], 3)))
        db.add(m.QualifyingResult(race_id=race.id, driver_id=code.lower(), position=grid_of[i],
                                  q3_sec=round(base - 1.4 + 0.12 * (grid_of[i] - 1) + float(rng.normal(0, 0.03)), 3)))
    db.flush()

    # telemetry for each driver's fastest clean lap (synthetic channels)
    fast: dict[int, dict] = {}
    for r in rows:
        if r["track_status"] == "1" and not r["is_pit_in"] and not r["is_pit_out"] and r["lap_number"] > 1:
            i = [d[0] for d in DRIVERS].index(r["driver_code"])
            if i not in fast or r["lap_time_sec"] < fast[i]["lap_time_sec"]:
                fast[i] = r
    for i, r in fast.items():
        ch = _synth_telemetry(rng, length_km * 1000.0, i, DRIVERS[i][6], race.id)
        db.add(m.TelemetryLap(race_id=race.id, driver_id=DRIVERS[i][0].lower(), lap_number=r["lap_number"],
                              lap_time_sec=r["lap_time_sec"], channels=ch))
    repo.save_events(db, race)
    db.flush()


def _synth_telemetry(rng: np.random.Generator, length_m: float, idx: int, skill: float, race_id: int) -> dict:
    """Synthetic telemetry channels (labelled demo data) with circuit-shaped corners."""
    n = 200
    frac = np.linspace(0, 1, n)
    crng = np.random.default_rng(race_id * 7919)  # circuit-specific corner layout, shared by drivers
    n_corners = int(crng.integers(5, 9))
    centers = np.sort(crng.uniform(0.05, 0.97, n_corners))
    depth = crng.uniform(90, 190, n_corners)
    width = crng.uniform(0.012, 0.03, n_corners)
    base = 285 + 18 * np.sin(frac * 2 * np.pi * 3) + 10 * np.cos(frac * 2 * np.pi * 7)
    dip = np.zeros(n)
    brake = np.zeros(n)
    for c, d, w in zip(centers, depth, width):
        dip += d * np.exp(-((frac - c) / w) ** 2)
        brake += np.exp(-((frac - (c - 1.2 * w)) / (0.6 * w)) ** 2)
    style = np.sin(frac * 17 + idx) * 3.0 - skill * 12.0
    speed = np.clip(base - dip + style + rng.normal(0, 0.8, n), 70, 340)
    brake_pct = np.clip(brake * 95, 0, 100)
    throttle = np.where(brake_pct > 12, np.clip(14 - brake_pct * 0.14, 0, 14), np.clip(speed / 320 * 105, 25, 100))
    gear = np.clip(np.round(speed / 41), 2, 8).astype(int)
    rpm = np.clip(5500 + speed * 22 - (8 - gear) * 150, 4000, 12500)
    drs = np.where((speed > 300) & (brake_pct < 5), 12, 0)
    return {
        "distance": [round(float(x), 1) for x in frac * length_m],
        "speed": [round(float(x), 1) for x in speed],
        "throttle": [round(float(x), 1) for x in throttle],
        "brake": [round(float(x), 1) for x in brake_pct],
        "rpm": [int(x) for x in rpm],
        "gear": [int(x) for x in gear],
        "drs": [int(x) for x in drs],
    }
