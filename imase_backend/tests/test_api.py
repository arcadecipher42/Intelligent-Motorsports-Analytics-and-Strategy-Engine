import re
from pathlib import Path

import pytest

Q = {"season": 2025}
RACE = {"season": 2025, "raceId": "silverstone"}


def test_health_and_status(client):
    assert client.get("/health").json()["status"] == "ok"
    st = client.get("/api/v1/status").json()
    assert st["dataSource"] == "synthetic" and st["racesWithLaps"] > 0


def test_catalogue(client):
    assert 2025 in client.get("/api/v1/seasons").json()
    races = client.get("/api/v1/races", params=Q).json()
    assert {"silverstone", "monza"} <= {r["id"] for r in races}
    r = next(x for x in races if x["id"] == "silverstone")
    assert r["dataSource"] == "synthetic" and r["totalLaps"] == 52 and 18 < r["pitLaneLossSec"] < 23 and r["pitLossSource"] == "estimated"
    d = client.get("/api/v1/drivers", params=Q).json()
    assert {"ver", "nor"} <= {x["id"] for x in d} and "skillOffsetSec" in d[0]
    assert client.get("/api/v1/sessions").json() == ["Race"]


def test_singapore_alias(client):
    assert client.get("/api/v1/races/singapore/live-state", params={**Q, "lap": 5}).status_code == 200


def test_live_state_and_laps(client):
    j = client.get("/api/v1/races/silverstone/live-state", params={**Q, "lap": 15}).json()
    assert j["currentLap"] == 15 and j["isSimulatedDemo"] is True and "replay" in j["lastUpdatedLabel"].lower()
    assert j["standings"][0]["position"] == 1 and all(0 <= j["safetyCarProbabilityPct"] <= 100 for _ in [0])
    laps = client.get("/api/v1/races/silverstone/laps", params={**Q, "driverId": "ver", "upToLap": 3}).json()
    assert [l["lap"] for l in laps["laps"]] == [1, 2, 3]


def test_telemetry_and_tyre_and_safety_car(client):
    t = client.get("/api/v1/telemetry/compare", params={**RACE, "driverA": "ver", "driverB": "nor"}).json()
    assert len(t["traces"]) > 50 and "speed" in t["channelsAvailable"] and len(t["circuitRadar"]) == 5
    y = client.get("/api/v1/predictions/tyre-degradation", params={**RACE, "driverId": "ver", "compound": "MEDIUM", "tyreAge": 14}).json()
    assert y["forecastBasis"].startswith("neural") and y["modelsUsed"] == ["lstm", "gru"]
    fut = [p for p in y["series"] if p["observedLapSec"] is None and p["lstmForecastSec"] is not None]
    assert 10 <= len(fut) <= 14 and all(p["confidenceLowSec"] <= p["lstmForecastSec"] <= p["confidenceHighSec"] for p in fut)
    assert all(p["tyreAge"] > y["currentTyreAge"] for p in fut)  # forecast only covers laps after the known history
    assert y["currentTyreAge"] <= 14  # never "knows" more than the requested age
    sc = client.get("/api/v1/predictions/safety-car", params=RACE).json()
    assert sc["windowLaps"] == 5 and len(sc["points"]) == 52 and all(0 <= p["probabilityPct"] <= 100 for p in sc["points"])


def strategy_body(**over):
    b = dict(raceId="silverstone", driverId="ver", currentLap=20, totalLaps=52, currentPosition=3, currentCompound="MEDIUM", tyreAge=14,
             plannedPitLap=24, targetNextCompound="HARD", pitLaneLossSec=20.4, plannedStops=1, safetyCarScenario="NONE",
             gapAheadSec=1.6, gapBehindSec=2.1, competitorTyreAge=16, competitorCompound="MEDIUM", recentLapSec=89.5, season=2025)
    b.update(over)
    return b


def test_strategy_recalculates_when_inputs_change(client):
    a = client.post("/api/v1/strategy/evaluate", json=strategy_body()).json()
    b = client.post("/api/v1/strategy/evaluate", json=strategy_body(safetyCarScenario="SC")).json()
    c = client.post("/api/v1/strategy/evaluate", json=strategy_body(plannedPitLap=30, targetNextCompound="SOFT")).json()
    assert a["statusBadge"] != b["statusBadge"] == "SC OPPORTUNITY"
    assert c["stintPlan"][-1]["compound"] == "SOFT" and a["stintPlan"][-1]["compound"] == "HARD"
    assert a["assumptions"] and a["disclaimer"] and a["dataSource"] == "synthetic"
    assert a["undercut"]["competitorCode"] != "—"  # rival taken from the stored race at the current lap


def test_replay_and_counterfactual(client):
    r = client.get("/api/v1/simulation/silverstone/replay", params=Q).json()
    assert len(r["snapshots"]) == 52 and all(e["lap"] <= 10 for e in r["snapshots"][9]["events"])
    cf = client.post("/api/v1/simulation/silverstone/counterfactual",
                     json={"season": 2025, "driverId": "ver", "hypotheticalPitLap": 22, "hypotheticalCompound": "HARD"}).json()
    assert cf["isHypothetical"] is True and cf["lapByLapPosition"]


def test_model_performance(client):
    p = client.get("/api/v1/models/performance").json()
    assert p["anyTrained"] and {t["id"] for t in p["tyreModels"]} == {"lstm", "gru", "baseline"}
    assert all(t["status"] == "Demo model" and t["dataSource"] == "synthetic" for t in p["tyreModels"])
    assert p["safetyCar"]["featureImportance"] and p["safetyCar"]["candidates"]
    assert "SYNTHETIC" in p["safetyCar"]["message"]


@pytest.mark.parametrize("method,url,kwargs,code", [
    ("get", "/api/v1/races/nowhere/live-state", {"params": Q}, 404),
    ("get", "/api/v1/races", {"params": {}}, 422),
    ("get", "/api/v1/predictions/tyre-degradation", {"params": {**RACE, "driverId": "ver", "compound": "PURPLE", "tyreAge": 5}}, 422),
    ("get", "/api/v1/predictions/tyre-degradation", {"params": {**RACE, "driverId": "ver", "compound": "WET", "tyreAge": 5}}, 409),
    ("get", "/api/v1/predictions/tyre-degradation", {"params": {**RACE, "driverId": "zzz", "compound": "SOFT", "tyreAge": 5}}, 404),
    ("get", "/api/v1/races/silverstone/live-state", {"params": {**Q, "session": "Qualifying"}}, 404),
    ("post", "/api/v1/strategy/evaluate", {"json": {"raceId": "silverstone"}}, 422),
    ("post", "/api/v1/strategy/evaluate", {"json": strategy_body(currentLap=50)}, 409),
    ("post", "/api/v1/simulation/silverstone/counterfactual", {"json": {"season": 2025, "driverId": "ver", "hypotheticalPitLap": 1, "hypotheticalCompound": "HARD"}}, 422),
])
def test_error_handling(client, method, url, kwargs, code):
    r = getattr(client, method)(url, **kwargs)
    assert r.status_code == code
    assert "detail" in r.json()


def test_cors_headers(client):
    r = client.options("/api/v1/races", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_websocket_streams_replay_and_supports_seek(client):
    with client.websocket_connect("/ws/live/silverstone?season=2025&intervalMs=200&startLap=50") as ws:
        a = ws.receive_json()
        assert a["type"] == "state" and a["mode"] == "historical-replay" and a["data"]["currentLap"] == 50
        assert a["data"]["isSimulatedDemo"] is True
        b = ws.receive_json()
        assert b["data"]["currentLap"] == 51
    with client.websocket_connect("/ws/live/nowhere?season=2025") as ws:
        assert ws.receive_json()["type"] == "error"


def test_admin_jobs_run_in_background(client):
    # seeding while synthetic data exists is allowed; job completes quickly for a single season
    r = client.post("/api/v1/admin/seed-demo", json={"seasons": [2020], "seed": 5, "train": False})
    assert r.status_code == 200
    jid = r.json()["id"]
    import time
    for _ in range(60):
        j = client.get(f"/api/v1/admin/jobs/{jid}").json()
        if j["status"] in ("done", "failed"):
            break
        time.sleep(0.5)
    assert j["status"] == "done", j


# ------------------------------------------------------------------ contract with the real frontend types
TS = Path(__file__).resolve().parents[2] / "imase_fe" / "src" / "types" / "motorsport.ts"


def ts_fields(name):
    src = TS.read_text()
    body = re.search(r"export interface %s \{(.*?)\n\}" % name, src, re.S).group(1)
    return [m_.group(1) for m_ in re.finditer(r"^  (\w+)(\??):", body, re.M) if not m_.group(2)]


@pytest.mark.skipif(not TS.exists(), reason="frontend types file not found next to the backend")
def test_responses_contain_every_field_the_frontend_types_require(client):
    def check(iface, obj):
        missing = [f for f in ts_fields(iface) if f not in obj]
        assert not missing, f"{iface} missing {missing}"

    race = client.get("/api/v1/races", params=Q).json()[0]; check("RaceWeekend", race)
    drv = client.get("/api/v1/drivers", params=Q).json()[0]; check("DriverProfile", drv)
    live = client.get("/api/v1/races/silverstone/live-state", params={**Q, "lap": 20}).json()
    check("LiveRaceState", live); check("TimingTowerEntry", live["standings"][0]); check("StintRecord", live["standings"][0]["stints"][0])
    check("RaceEventItem", live["events"][0])
    tele = client.get("/api/v1/telemetry/compare", params={**RACE, "driverA": "ver", "driverB": "nor"}).json()
    check("DriverTelemetryComparison", tele); check("TelemetryTracePoint", tele["traces"][0]); check("SectorComparison", tele["sectors"][0])
    check("CircuitSkillMetric", tele["circuitRadar"][0]); check("DriverLapProgression", tele["lapProgression"][0])
    ty = client.get("/api/v1/predictions/tyre-degradation", params={**RACE, "driverId": "ver", "compound": "MEDIUM", "tyreAge": 14}).json()
    check("TyreAnalyticsBundle", ty); check("TyrePredictionPoint", ty["series"][0]); check("CompoundCurvePoint", ty["compoundComparison"][0])
    st = client.post("/api/v1/strategy/evaluate", json=strategy_body()).json()
    check("StrategyEvaluationResult", st); check("StrategyAlternative", st["alternatives"][0]); check("UndercutOvercutMetric", st["undercut"])
    check("StrategyTimelineStint", st["stintPlan"][0])
    rp = client.get("/api/v1/simulation/silverstone/replay", params=Q).json()["snapshots"][5]; check("ReplayLapSnapshot", rp)
    cf = client.post("/api/v1/simulation/silverstone/counterfactual", json={"season": 2025, "driverId": "ver", "hypotheticalPitLap": 22, "hypotheticalCompound": "HARD"}).json()
    check("CounterfactualResult", cf)
    perf = client.get("/api/v1/models/performance").json()
    check("TyreModelMetrics", perf["tyreModels"][0]); check("SafetyCarModelMetrics", perf["safetyCar"])
