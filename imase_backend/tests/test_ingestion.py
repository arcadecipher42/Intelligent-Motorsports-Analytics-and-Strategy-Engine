import json

import httpx
import numpy as np
import pandas as pd
import pytest

from app.ingestion import jolpica as j
from app.ingestion import transform as t

RESULTS = {"MRData": {"RaceTable": {"Races": [{"Results": [
    {"number": "1", "position": "1", "points": "25", "grid": "2", "laps": "52", "status": "Finished",
     "Time": {"millis": "5400123", "time": "1:30:00.123"},
     "Driver": {"driverId": "max_verstappen", "permanentNumber": "33", "code": "VER", "givenName": "Max", "familyName": "Verstappen", "nationality": "Dutch"},
     "Constructor": {"constructorId": "red_bull", "name": "Red Bull"}},
    {"number": "4", "position": "20", "points": "0", "grid": "0", "laps": "10", "status": "Engine",
     "Driver": {"driverId": "x", "givenName": "A", "familyName": "Nobody"}, "Constructor": {"constructorId": "haas", "name": "Haas"}},
]}]}}}


def test_parse_time_str():
    assert j.parse_time_str("1:27.123") == pytest.approx(87.123)
    assert j.parse_time_str("22.345") == pytest.approx(22.345)
    assert j.parse_time_str("1:02:03.4") == pytest.approx(3723.4)
    assert j.parse_time_str("") is None and j.parse_time_str(None) is None and j.parse_time_str("abc") is None


def test_parse_results_handles_missing_fields():
    rows = j.parse_results(RESULTS)
    assert rows[0]["driver_code"] == "VER" and rows[0]["position"] == 1 and rows[0]["total_time_sec"] == pytest.approx(5400.123)
    assert rows[0]["number"] == 33
    assert rows[1]["driver_code"] == "NOB"  # derived from family name when the feed has no code
    assert rows[1]["total_time_sec"] is None and rows[1]["grid"] == 0


def test_parse_schedule_pitstops_laps():
    sched = {"MRData": {"RaceTable": {"Races": [{"season": "2024", "round": "3", "raceName": "Australian Grand Prix", "date": "2024-03-24",
             "Circuit": {"circuitId": "albert_park", "circuitName": "Albert Park", "Location": {"country": "Australia"}}}]}}}
    assert j.parse_schedule(sched)[0]["circuit_slug"] == "albert_park"
    pits = {"MRData": {"RaceTable": {"Races": [{"PitStops": [{"driverId": "a", "stop": "1", "lap": "17", "duration": "23.456"}]}]}}}
    assert j.parse_pitstops(pits)[0] == {"jolpica_driver_id": "a", "stop_number": 1, "lap": 17, "duration_sec": 23.456}
    laps = {"MRData": {"RaceTable": {"Races": [{"Laps": [{"number": "1", "Timings": [{"driverId": "a", "position": "1", "time": "1:31.0"}]}]}]}}}
    assert j.parse_laps(laps)[0]["time_sec"] == pytest.approx(91.0)
    assert j.parse_results({}) == []


def test_client_caches_and_retries(tmp_path):
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(200, json=RESULTS)

    c = j.JolpicaClient(base_url="http://x/f1", cache_dir=tmp_path, min_interval_sec=0, transport=httpx.MockTransport(handler))
    assert c.results(2024, 1)[0]["driver_code"] == "VER"
    assert calls["n"] == 2  # one retry after the 429
    c.results(2024, 1)
    assert calls["n"] == 2  # second call served from the on-disk cache
    c.close()


def test_client_raises_on_404(tmp_path):
    c = j.JolpicaClient(base_url="http://x/f1", cache_dir=tmp_path, min_interval_sec=0,
                        transport=httpx.MockTransport(lambda r: httpx.Response(404)))
    with pytest.raises(j.JolpicaError):
        c.schedule(1900)


def _laps_df():
    td = pd.to_timedelta
    return pd.DataFrame({
        "Driver": ["VER", "VER", "VER"], "LapNumber": [1.0, 2.0, 3.0],
        "LapTime": [td(95.0, "s"), td(90.5, "s"), pd.NaT], "Sector1Time": [td(30, "s")] * 3,
        "Sector2Time": [td(35, "s")] * 3, "Sector3Time": [td(30, "s")] * 3,
        "Compound": ["SOFT", "SOFT", "INTERMEDIATE"], "TyreLife": [1.0, 2.0, 1.0], "Stint": [1.0, 1.0, 2.0],
        "PitInTime": [pd.NaT, pd.NaT, pd.NaT], "PitOutTime": [pd.NaT, pd.NaT, td(1, "s")],
        "TrackStatus": ["1", "124", "1"], "Position": [1.0, 1.0, np.nan], "IsAccurate": [True, True, False],
        "Deleted": [False, None, False], "LapStartTime": [td(100, "s"), td(195, "s"), td(285.5, "s")],
        "Time": [td(195, "s"), td(285.5, "s"), td(380, "s")],
    })


def test_transform_laps_never_imputes():
    rows = t.transform_laps(_laps_df())
    assert [r["lap_number"] for r in rows] == [1, 2, 3]
    assert rows[0]["lap_time_sec"] == pytest.approx(95.0) and rows[2]["lap_time_sec"] is None  # NaT stays NULL
    assert rows[2]["compound"] == "INTER" and rows[2]["position"] is None and rows[2]["is_pit_out"] is True
    assert rows[1]["track_status"] == "124" and rows[1]["deleted"] is False
    assert rows[0]["elapsed_sec"] == pytest.approx(95.0)  # session clock minus race start (lap-1 start)
    assert rows[0]["air_temp_c"] is None  # no weather supplied -> NULL, not invented


def test_derive_stints_and_status_classification():
    st = t.derive_stints(t.transform_laps(_laps_df()))
    assert {s["stint_number"] for s in st} == {1, 2}
    assert t.classify_track_status("1") == "GREEN" and t.classify_track_status("12") == "YELLOW"
    assert t.classify_track_status("124") == "SC" and t.classify_track_status("67") == "VSC" and t.classify_track_status("5") == "RED"


def test_resample_uses_only_available_channels():
    n = 300
    car = pd.DataFrame({"Distance": np.linspace(0, 5000, n), "Speed": np.linspace(100, 300, n), "Brake": [False] * 150 + [True] * 150})
    ch = t.resample_car_data(car, 50)
    assert set(ch) == {"distance", "speed", "brake"}  # no throttle/rpm/gear/drs invented
    assert len(ch["distance"]) == 50 and ch["brake"][0] == 0.0 and ch["brake"][-1] == 100.0
    assert t.resample_car_data(pd.DataFrame({"Speed": [1, 2]})) == {}
