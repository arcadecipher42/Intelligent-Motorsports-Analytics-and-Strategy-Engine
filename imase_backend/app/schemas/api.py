"""Pydantic response/request models. They mirror ``src/types/motorsport.ts`` in the frontend
(camelCase on the wire, snake_case in Python)."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

TyreCompound = Literal["SOFT", "MEDIUM", "HARD", "INTER", "WET"]
SessionType = Literal["Race", "Sprint", "Qualifying", "FP3"]
TrackStatus = Literal["GREEN", "YELLOW", "VSC", "SC", "RED"]
StrategyRisk = Literal["LOW", "MEDIUM", "HIGH"]
StrategyStatusBadge = Literal["MONITOR", "BOX THIS LAP", "EXTEND STINT", "SC OPPORTUNITY", "HOLD"]
ModelStatus = Literal["Demo model", "Trained model", "Not trained"]
SafetyCarScenario = Literal["NONE", "VSC", "SC"]
DataSource = Literal["real", "synthetic", "mixed"]


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


# ------------------------------------------------------------------ catalogue
class RaceWeekend(CamelModel):
    id: str
    season: int
    round: int
    grand_prix: str
    circuit_name: str
    country: str
    total_laps: int
    circuit_length_km: float
    race_distance_km: float
    pit_lane_loss_sec: float
    base_lap_time_sec: float
    abrasion_level: Literal["Low", "Medium", "High"]
    overtaking_difficulty: Literal["Low", "Medium", "High"]
    safety_car_base_prob: float
    # --- additions (ignored by the existing frontend types) ---
    data_source: DataSource = "real"
    has_lap_data: bool = False
    pit_loss_source: Optional[str] = None  # "estimated" | "default"


class DriverProfile(CamelModel):
    id: str
    code: str
    number: int
    name: str
    team: str
    team_color: str
    skill_offset_sec: float
    tyre_management_factor: float
    aggression_index: float


# ------------------------------------------------------------------ live / replay
class StintRecord(CamelModel):
    stint_number: int
    compound: TyreCompound
    start_lap: int
    end_lap: int
    laps: int
    avg_lap_sec: float
    degradation_per_lap_sec: float


class TimingTowerEntry(CamelModel):
    position: int
    start_position: int
    driver_id: str
    code: str
    name: str
    team: str
    team_color: str
    gap_to_leader_sec: float
    interval_ahead_sec: float
    last_lap_sec: float
    best_lap_sec: float
    sector1_sec: float
    sector2_sec: float
    sector3_sec: float
    compound: TyreCompound
    tyre_age: int
    pit_stops: int
    in_pit: bool
    stints: list[StintRecord]


class RaceEventItem(CamelModel):
    id: str
    lap: int
    timestamp: str
    type: Literal["PIT", "OVERTAKE", "SC", "VSC", "FASTEST_LAP", "TRACK_STATUS", "WEATHER"]
    severity: Literal["info", "warning", "critical", "positive"]
    title: str
    detail: str
    driver_code: Optional[str] = None


class LiveRaceState(CamelModel):
    race_id: str
    season: int
    session: SessionType
    current_lap: int
    total_laps: int
    track_status: TrackStatus
    air_temp_c: float
    track_temp_c: float
    humidity_pct: float
    rain_probability_pct: float
    safety_car_probability_pct: float
    standings: list[TimingTowerEntry]
    events: list[RaceEventItem]
    last_updated_label: str
    is_simulated_demo: bool
    data_source: DataSource = "real"
    mode: Literal["historical-replay"] = "historical-replay"


class ReplayLapSnapshot(CamelModel):
    lap: int
    track_status: TrackStatus
    standings: list[TimingTowerEntry]
    events: list[RaceEventItem]


class ReplayResponse(CamelModel):
    race_id: str
    season: int
    total_laps: int
    data_source: DataSource
    snapshots: list[ReplayLapSnapshot]


class CounterfactualRequest(CamelModel):
    season: int
    driver_id: str
    hypothetical_pit_lap: int = Field(ge=2)
    hypothetical_compound: TyreCompound


class LapPositionPoint(CamelModel):
    lap: int
    baseline_pos: int
    simulated_pos: int


class CounterfactualResult(CamelModel):
    baseline_finish_pos: int
    simulated_finish_pos: int
    baseline_total_time_sec: float
    simulated_total_time_sec: float
    time_delta_sec: float
    lap_by_lap_position: list[LapPositionPoint]
    summary: str
    assumptions: list[str] = []
    is_hypothetical: bool = True  # never historical data


# ------------------------------------------------------------------ tyre analytics
class TyrePredictionPoint(CamelModel):
    lap: int
    tyre_age: int
    observed_lap_sec: Optional[float]
    lstm_forecast_sec: Optional[float]
    gru_forecast_sec: Optional[float]
    confidence_low_sec: Optional[float]
    confidence_high_sec: Optional[float]
    baseline_deg_sec: float
    actual_lap_sec: Optional[float] = None  # hindsight: what actually happened (historical stints only)


class CompoundCurvePoint(CamelModel):
    tyre_age: int
    soft: Optional[float] = Field(None, alias="SOFT")
    medium: Optional[float] = Field(None, alias="MEDIUM")
    hard: Optional[float] = Field(None, alias="HARD")
    inter: Optional[float] = Field(None, alias="INTER")


class TyreAnalyticsBundle(CamelModel):
    driver_id: str
    compound: TyreCompound
    current_stint_number: int
    current_tyre_age: int
    cliff_lap_estimate: int
    lstm_deg_slope_sec_per_lap: float
    gru_deg_slope_sec_per_lap: float
    lstm_next5_avg_sec: float
    gru_next5_avg_sec: float
    series: list[TyrePredictionPoint]
    compound_comparison: list[CompoundCurvePoint]
    # --- additions ---
    data_source: DataSource = "real"
    forecast_basis: str = ""  # explains what the forecast is anchored on
    models_used: list[str] = []
    notes: list[str] = []


class SafetyCarLapProbability(CamelModel):
    lap: int
    probability_pct: float
    vsc_pct: float


class SafetyCarForecast(CamelModel):
    race_id: str
    season: int
    window_laps: int
    model_key: Optional[str]
    data_source: DataSource
    points: list[SafetyCarLapProbability]
    note: str = (
        "Probability that a Safety Car (or VSC) period starts within the next N laps given "
        "information available at that lap. It does not predict the exact lap."
    )


# ------------------------------------------------------------------ strategy
class StrategySimulationInput(CamelModel):
    race_id: str
    driver_id: str
    current_lap: int
    total_laps: int
    current_position: int
    current_compound: TyreCompound
    tyre_age: int
    planned_pit_lap: int
    target_next_compound: TyreCompound
    pit_lane_loss_sec: float
    planned_stops: Literal[1, 2]
    safety_car_scenario: SafetyCarScenario
    gap_ahead_sec: float
    gap_behind_sec: float
    competitor_tyre_age: int
    competitor_compound: TyreCompound
    recent_lap_sec: float
    # --- optional additions (older frontends omit them) ---
    season: Optional[int] = None
    ahead_driver_id: Optional[str] = None
    behind_driver_id: Optional[str] = None
    behind_tyre_age: Optional[int] = None
    behind_compound: Optional[TyreCompound] = None


class StrategyAlternative(CamelModel):
    id: str
    name: str
    category: Literal["Early", "Standard", "Delayed", "One-Stop", "Two-Stop", "Undercut", "Overcut"]
    pit_laps: list[int]
    compounds: list[TyreCompound]
    estimated_remaining_race_time_sec: float
    delta_to_optimal_sec: float
    projected_finish_pos: int
    risk: StrategyRisk
    summary: str


class UndercutOvercutMetric(CamelModel):
    type: Literal["UNDERCUT", "OVERCUT"]
    competitor_code: str
    competitor_name: str
    competitor_team_color: str
    competitor_tyre_age: int
    competitor_compound: TyreCompound
    estimated_pace_diff_sec: float
    candidate_pit_lap: int
    potential_position_delta: int
    estimated_time_advantage_sec: float
    success_probability_pct: float
    explanation: str


class StrategyTimelineStint(CamelModel):
    label: str
    compound: TyreCompound
    start_lap: int
    end_lap: int
    is_historical: bool


class FuturePacePoint(CamelModel):
    lap: int
    stay_out_sec: float
    pit_optimal_sec: float
    user_planned_sec: float


class StrategyEvaluationResult(CamelModel):
    recommended_window_start: int
    recommended_window_end: int
    optimal_pit_lap: int
    status_badge: StrategyStatusBadge
    current_deg_per_lap_sec: float
    strategy_risk: StrategyRisk
    estimated_future5_lap_avg_sec: float
    explanation: str
    assumptions: list[str]
    alternatives: list[StrategyAlternative]
    undercut: UndercutOvercutMetric
    overcut: UndercutOvercutMetric
    stint_plan: list[StrategyTimelineStint]
    candidate_pit_laps: list[int]
    historical_pit_laps: list[int]
    future_pace_curve: list[FuturePacePoint]
    # --- additions ---
    data_source: DataSource = "real"
    parameter_basis: str = ""
    disclaimer: str = "Estimates from a simplified model; not guaranteed outcomes."


# ------------------------------------------------------------------ telemetry
class TelemetryTracePoint(CamelModel):
    distance_m: float
    speed_kph_a: float
    speed_kph_b: float
    throttle_pct_a: float
    throttle_pct_b: float
    brake_pct_a: float
    brake_pct_b: float
    gear_a: int
    gear_b: int
    rpm_a: Optional[float] = None
    rpm_b: Optional[float] = None
    drs_a: Optional[int] = None
    drs_b: Optional[int] = None


class DriverLapProgression(CamelModel):
    lap: int
    lap_time_a: Optional[float]
    lap_time_b: Optional[float]
    delta_sec: Optional[float]


class SectorComparison(CamelModel):
    sector: str
    driver_a_sec: float
    driver_b_sec: float
    delta_sec: float


class CircuitSkillMetric(CamelModel):
    axis: str
    driver_a: float
    driver_b: float


class DriverTelemetryComparison(CamelModel):
    driver_a: DriverProfile
    driver_b: DriverProfile
    best_lap_a: float
    best_lap_b: float
    top_speed_a: float
    top_speed_b: float
    avg_throttle_a: float
    avg_throttle_b: float
    traces: list[TelemetryTracePoint]
    lap_progression: list[DriverLapProgression]
    sectors: list[SectorComparison]
    circuit_radar: list[CircuitSkillMetric]
    # --- additions ---
    data_source: DataSource = "real"
    telemetry_lap_a: Optional[int] = None
    telemetry_lap_b: Optional[int] = None
    channels_available: list[str] = []
    notes: list[str] = []


# ------------------------------------------------------------------ model performance
class HorizonError(CamelModel):
    horizon_lap: str
    mae: float
    rmse: float


class TyreModelMetrics(CamelModel):
    id: Literal["lstm", "gru", "baseline"]
    name: str
    architecture: str
    status: ModelStatus
    mae_sec: float
    rmse_sec: float
    r2_score: float
    inference_latency_ms: float
    training_samples: str
    last_validated: str
    horizon_errors: list[HorizonError]
    # --- additions ---
    data_source: Optional[DataSource] = None
    trained: bool = False
    message: str = ""


class RocPoint(CamelModel):
    fpr: float
    tpr: float


class ConfusionMatrix(CamelModel):
    tp: int
    fp: int
    fn: int
    tn: int


class FeatureImportance(CamelModel):
    feature: str
    importance: float


class SafetyCarModelMetrics(CamelModel):
    name: str
    status: ModelStatus
    precision: float
    recall: float
    f1_score: float
    roc_auc: float
    roc_curve: list[RocPoint]
    confusion_matrix: ConfusionMatrix
    # --- additions ---
    accuracy: float = 0.0
    pr_auc: float = 0.0
    threshold: float = 0.5
    positive_rate: float = 0.0
    feature_importance: list[FeatureImportance] = []
    data_source: Optional[DataSource] = None
    trained: bool = False
    target: str = "SC"
    window_laps: int = 5
    candidates: list[dict] = []
    message: str = ""


class ModelPerformanceResponse(CamelModel):
    tyre_models: list[TyreModelMetrics]
    safety_car: SafetyCarModelMetrics
    vsc: Optional[SafetyCarModelMetrics] = None
    any_trained: bool = False
    data_source: Optional[DataSource] = None


# ------------------------------------------------------------------ admin
class JobOut(CamelModel):
    id: int
    kind: str
    status: str
    progress: str
    params: dict


class IngestRequest(BaseModel):
    seasons: list[int]
    rounds: Optional[list[int]] = None
    with_telemetry: bool = True
    force: bool = False


class SeedRequest(BaseModel):
    seasons: list[int] = [2022, 2023, 2024, 2025, 2026]
    seed: int = 42
    train: bool = False


class TrainRequest(BaseModel):
    kind: Literal["all", "tyre", "safety_car"] = "all"
    epochs: int = 80
    allow_synthetic: bool = False
