"""Prediction, strategy and model-performance endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas import api as s
from app.services import model_service, safety_service, strategy_service, tyre_service

router = APIRouter()


@router.get("/predictions/tyre-degradation", response_model=s.TyreAnalyticsBundle, tags=["predictions"])
def tyre_degradation(season: int, race_id: str = Query(..., alias="raceId"), driver_id: str = Query(..., alias="driverId"),
                     compound: s.TyreCompound = Query(...), tyre_age: int = Query(..., alias="tyreAge", ge=1, le=80),
                     db: Session = Depends(get_db)):
    """Observed laps up to ``tyreAge`` plus LSTM/GRU/baseline forecasts for the next laps of that stint."""
    return tyre_service.get_analytics(db, season, race_id, driver_id, compound, tyre_age)


@router.get("/predictions/safety-car", response_model=s.SafetyCarForecast, tags=["predictions"])
def safety_car(season: int, race_id: str = Query(..., alias="raceId"), db: Session = Depends(get_db)):
    """P(Safety Car / VSC starts within the next N laps) per lap, from information available at that lap."""
    return safety_service.forecast(db, season, race_id)


@router.post("/strategy/evaluate", response_model=s.StrategyEvaluationResult, tags=["strategy"])
def strategy_evaluate(body: s.StrategySimulationInput, db: Session = Depends(get_db)):
    """Recalculates pit window, alternatives and undercut/overcut odds for the supplied race conditions."""
    return strategy_service.evaluate(db, body)


@router.get("/models/performance", response_model=s.ModelPerformanceResponse, tags=["models"])
def model_performance(db: Session = Depends(get_db)):
    """Measured (held-out) evaluation results. Untrained models are reported as such, never as fake numbers."""
    return model_service.performance(db)
