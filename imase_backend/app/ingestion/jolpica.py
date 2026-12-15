"""Jolpica-F1 (Ergast-compatible) client + pure parsers.

The client is throttled (Jolpica enforces burst/sustained rate limits), retries on 429/5xx with
back-off, and caches every response on disk so re-runs never hit the API twice.
The parsers are pure functions over the JSON payload so they can be unit-tested offline.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Optional

import httpx

from app.core.config import settings

log = logging.getLogger(__name__)


class JolpicaError(RuntimeError):
    pass


def parse_time_str(value: Optional[str]) -> Optional[float]:
    """'1:27.123' -> 87.123 ; '22.345' -> 22.345 ; '1:02:03.4' -> 3723.4 ; invalid -> None."""
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    m = re.fullmatch(r"(?:(\d+):)?(?:(\d+):)?(\d+(?:\.\d+)?)", s)
    if not m:
        return None
    a, b, c = m.groups()
    if a is not None and b is not None:  # h:m:s
        return int(a) * 3600 + int(b) * 60 + float(c)
    if a is not None:  # m:s
        return int(a) * 60 + float(c)
    return float(c)


class JolpicaClient:
    def __init__(
        self,
        base_url: str | None = None,
        cache_dir: Path | None = None,
        min_interval_sec: float | None = None,
        timeout: float | None = None,
        max_retries: int = 5,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = (base_url or settings.jolpica_base_url).rstrip("/")
        self.cache_dir = Path(cache_dir or settings.http_cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.min_interval = settings.jolpica_min_interval_sec if min_interval_sec is None else min_interval_sec
        self.max_retries = max_retries
        self._last_call = 0.0
        self._client = httpx.Client(timeout=timeout or settings.http_timeout_sec, transport=transport)

    def close(self) -> None:
        self._client.close()

    # -- low level ---------------------------------------------------------------
    def _cache_path(self, url: str) -> Path:
        return self.cache_dir / (hashlib.sha1(url.encode()).hexdigest() + ".json")

    def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self.base_url}/{path.lstrip('/')}"
        if params:
            url += "?" + "&".join(f"{k}={v}" for k, v in sorted(params.items()))
        cp = self._cache_path(url)
        if cp.exists():
            try:
                return json.loads(cp.read_text())
            except json.JSONDecodeError:
                cp.unlink(missing_ok=True)

        delay = 2.0
        for attempt in range(1, self.max_retries + 1):
            wait = self.min_interval - (time.monotonic() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.monotonic()
            try:
                resp = self._client.get(url, headers={"Accept": "application/json"})
            except httpx.HTTPError as exc:
                log.warning("Jolpica request error (%s) attempt %d/%d", exc, attempt, self.max_retries)
                time.sleep(delay)
                delay *= 2
                continue
            if resp.status_code == 200:
                try:
                    data = resp.json()
                except ValueError as exc:
                    raise JolpicaError(f"Invalid JSON from {url}") from exc
                cp.write_text(json.dumps(data))
                return data
            if resp.status_code in (429, 500, 502, 503, 504):
                retry_after = resp.headers.get("Retry-After")
                sleep_for = float(retry_after) if retry_after and retry_after.isdigit() else delay
                log.warning("Jolpica %s -> HTTP %s, sleeping %.1fs", url, resp.status_code, sleep_for)
                time.sleep(sleep_for)
                delay *= 2
                continue
            raise JolpicaError(f"HTTP {resp.status_code} for {url}")
        raise JolpicaError(f"Gave up after {self.max_retries} attempts: {url}")

    # -- endpoints ---------------------------------------------------------------
    def schedule(self, season: int) -> list[dict]:
        data = self.get(f"{season}.json", {"limit": 100})
        return parse_schedule(data)

    def results(self, season: int, rnd: int) -> list[dict]:
        return parse_results(self.get(f"{season}/{rnd}/results.json", {"limit": 100}))

    def qualifying(self, season: int, rnd: int) -> list[dict]:
        return parse_qualifying(self.get(f"{season}/{rnd}/qualifying.json", {"limit": 100}))

    def pitstops(self, season: int, rnd: int) -> list[dict]:
        return parse_pitstops(self.get(f"{season}/{rnd}/pitstops.json", {"limit": 100}))

    def laps(self, season: int, rnd: int) -> list[dict]:
        """All lap timings (paginated). Returns flat rows: driver_id, lap, position, time_sec."""
        rows: list[dict] = []
        offset, limit = 0, 100
        while True:
            data = self.get(f"{season}/{rnd}/laps.json", {"limit": limit, "offset": offset})
            rows.extend(parse_laps(data))
            total = int(data.get("MRData", {}).get("total", 0) or 0)
            offset += limit
            if offset >= total:
                break
        return rows


# ------------------------------------------------------------------ parsers
def _mr(data: dict) -> dict:
    return data.get("MRData", {}) if isinstance(data, dict) else {}


def _driver_code(d: dict) -> str:
    code = d.get("code")
    if code:
        return str(code).upper()
    fam = re.sub(r"[^A-Za-z]", "", d.get("familyName", "XXX"))
    return (fam[:3] or "XXX").upper()


def parse_schedule(data: dict) -> list[dict]:
    out = []
    for r in _mr(data).get("RaceTable", {}).get("Races", []):
        circ = r.get("Circuit", {})
        out.append(
            {
                "season": int(r["season"]),
                "round": int(r["round"]),
                "grand_prix": r.get("raceName", ""),
                "date": r.get("date"),
                "circuit_slug": circ.get("circuitId", ""),
                "circuit_name": circ.get("circuitName", ""),
                "country": circ.get("Location", {}).get("country", ""),
            }
        )
    return out


def parse_results(data: dict) -> list[dict]:
    races = _mr(data).get("RaceTable", {}).get("Races", [])
    if not races:
        return []
    out = []
    for r in races[0].get("Results", []):
        d, c = r.get("Driver", {}), r.get("Constructor", {})
        pos = r.get("position")
        t = r.get("Time", {})
        out.append(
            {
                "driver_code": _driver_code(d),
                "jolpica_driver_id": d.get("driverId"),
                "driver_name": f"{d.get('givenName', '')} {d.get('familyName', '')}".strip(),
                "nationality": d.get("nationality", ""),
                "number": int(d["permanentNumber"]) if str(d.get("permanentNumber", "")).isdigit() else (
                    int(r["number"]) if str(r.get("number", "")).isdigit() else None
                ),
                "constructor_id": c.get("constructorId", ""),
                "constructor_name": c.get("name", ""),
                "grid": int(r["grid"]) if str(r.get("grid", "")).isdigit() else None,
                "position": int(pos) if pos and str(pos).isdigit() else None,
                "status": r.get("status", ""),
                "points": float(r.get("points", 0) or 0),
                "laps": int(r["laps"]) if str(r.get("laps", "")).isdigit() else None,
                "total_time_sec": (float(t["millis"]) / 1000.0) if str(t.get("millis", "")).isdigit() else None,
            }
        )
    return out


def parse_qualifying(data: dict) -> list[dict]:
    races = _mr(data).get("RaceTable", {}).get("Races", [])
    if not races:
        return []
    out = []
    for q in races[0].get("QualifyingResults", []):
        d = q.get("Driver", {})
        out.append(
            {
                "driver_code": _driver_code(d),
                "position": int(q["position"]) if str(q.get("position", "")).isdigit() else None,
                "q1_sec": parse_time_str(q.get("Q1")),
                "q2_sec": parse_time_str(q.get("Q2")),
                "q3_sec": parse_time_str(q.get("Q3")),
            }
        )
    return out


def parse_pitstops(data: dict) -> list[dict]:
    """Pit stops carry only Jolpica's ``driverId``; callers map it to codes via the results list."""
    races = _mr(data).get("RaceTable", {}).get("Races", [])
    if not races:
        return []
    return [
        {
            "jolpica_driver_id": p.get("driverId"),
            "stop_number": int(p.get("stop", 0)),
            "lap": int(p.get("lap", 0)),
            "duration_sec": parse_time_str(p.get("duration")),
        }
        for p in races[0].get("PitStops", [])
    ]


def parse_laps(data: dict) -> list[dict]:
    races = _mr(data).get("RaceTable", {}).get("Races", [])
    if not races:
        return []
    rows = []
    for lap in races[0].get("Laps", []):
        n = int(lap["number"])
        for t in lap.get("Timings", []):
            rows.append(
                {
                    "jolpica_driver_id": t.get("driverId"),
                    "lap": n,
                    "position": int(t["position"]) if str(t.get("position", "")).isdigit() else None,
                    "time_sec": parse_time_str(t.get("time")),
                }
            )
    return rows
