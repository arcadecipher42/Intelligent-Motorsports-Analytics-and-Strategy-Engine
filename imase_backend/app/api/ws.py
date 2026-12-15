"""WebSocket: streams a historical race lap by lap as live-style updates.

Used only where it adds value: the Live Race page can subscribe instead of polling. The data is a replay
of stored laps (never real-time F1 timing) and is labelled as such in every message.
"""
from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from app.db import session as dbs
from app.schemas.api import LiveRaceState
from app.services import replay_service
from app.services.errors import ServiceError

log = logging.getLogger(__name__)
router = APIRouter()


def _open(season: int, race_id: str):
    with dbs.session_scope() as db:
        return replay_service.ReplaySession(db, season, race_id)


@router.websocket("/ws/live/{race_id}")
async def live_ws(ws: WebSocket, race_id: str, season: int, intervalMs: int = 2500, startLap: int = 0):
    await ws.accept()
    try:
        rs = await run_in_threadpool(_open, season, race_id)
    except ServiceError as exc:
        await ws.send_json({"type": "error", "code": exc.code, "detail": str(exc)})
        await ws.close(code=1008)
        return
    interval = max(200, min(intervalMs, 30000)) / 1000.0
    lap = startLap if startLap > 0 else rs.default_lap()
    paused = False
    try:
        while lap <= rs.total:
            if not paused:
                state = LiveRaceState.model_validate(rs.state(lap)).model_dump(by_alias=True, mode="json")
                await ws.send_json({"type": "state", "mode": "historical-replay", "data": state})
                lap += 1
            try:  # allow the client to pause/resume/seek while we wait for the next tick
                msg = await asyncio.wait_for(ws.receive_json(), timeout=interval)
                action = msg.get("action")
                paused = True if action == "pause" else False if action == "resume" else paused
                if action == "seek" and isinstance(msg.get("lap"), int):
                    lap = max(1, min(rs.total, msg["lap"]))
            except asyncio.TimeoutError:
                pass
        await ws.send_json({"type": "complete", "detail": "Replay finished (final lap reached)."})
        await ws.close()
    except WebSocketDisconnect:
        log.info("live websocket client disconnected")
