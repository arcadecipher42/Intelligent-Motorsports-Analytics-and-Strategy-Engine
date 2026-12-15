"""SQLAlchemy ORM models.

Every race carries a ``data_source`` column ("real" | "synthetic") so synthetic demo
data can never be mistaken for real F1 data anywhere downstream.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class SchemaInfo(Base):
    __tablename__ = "schema_info"
    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str] = mapped_column(String(200))


class Season(Base):
    __tablename__ = "seasons"
    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    races: Mapped[list["Race"]] = relationship(back_populates="season", cascade="all, delete-orphan")


class Circuit(Base):
    __tablename__ = "circuits"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    country: Mapped[str] = mapped_column(String(80), default="")
    length_km: Mapped[Optional[float]] = mapped_column(Float, nullable=True)


class Constructor(Base):
    __tablename__ = "constructors"
    id: Mapped[str] = mapped_column(String(60), primary_key=True)  # jolpica constructorId
    name: Mapped[str] = mapped_column(String(80))
    color: Mapped[str] = mapped_column(String(9), default="#8A93A2")  # cosmetic UI colour


class Driver(Base):
    __tablename__ = "drivers"
    id: Mapped[str] = mapped_column(String(10), primary_key=True)  # lower-case 3-letter code
    code: Mapped[str] = mapped_column(String(10))
    number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    name: Mapped[str] = mapped_column(String(120))
    nationality: Mapped[str] = mapped_column(String(60), default="")


class Race(Base):
    __tablename__ = "races"
    __table_args__ = (UniqueConstraint("season_year", "slug", name="uq_race_season_slug"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    season_year: Mapped[int] = mapped_column(ForeignKey("seasons.year"), index=True)
    round: Mapped[int] = mapped_column(Integer)
    slug: Mapped[str] = mapped_column(String(60))
    grand_prix: Mapped[str] = mapped_column(String(120))
    circuit_id: Mapped[int] = mapped_column(ForeignKey("circuits.id"))
    date: Mapped[Optional[str]] = mapped_column(String(12), nullable=True)
    total_laps: Mapped[int] = mapped_column(Integer, default=0)
    data_source: Mapped[str] = mapped_column(String(12), default="real")
    has_laps: Mapped[bool] = mapped_column(Boolean, default=False)

    # Derived from lap data by processing.stats (NULL until computed)
    pit_loss_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pit_loss_source: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    base_lap_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    season: Mapped[Season] = relationship(back_populates="races")
    circuit: Mapped[Circuit] = relationship()


class RaceResult(Base):
    __tablename__ = "race_results"
    __table_args__ = (UniqueConstraint("race_id", "driver_id", name="uq_result_race_driver"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    race_id: Mapped[int] = mapped_column(ForeignKey("races.id", ondelete="CASCADE"), index=True)
    driver_id: Mapped[str] = mapped_column(ForeignKey("drivers.id"))
    constructor_id: Mapped[str] = mapped_column(ForeignKey("constructors.id"))
    grid: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    position: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(60), default="")
    points: Mapped[float] = mapped_column(Float, default=0.0)
    laps_completed: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_time_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)


class QualifyingResult(Base):
    __tablename__ = "qualifying_results"
    __table_args__ = (UniqueConstraint("race_id", "driver_id", name="uq_quali_race_driver"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    race_id: Mapped[int] = mapped_column(ForeignKey("races.id", ondelete="CASCADE"), index=True)
    driver_id: Mapped[str] = mapped_column(ForeignKey("drivers.id"))
    position: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    q1_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    q2_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    q3_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)


class Lap(Base):
    __tablename__ = "laps"
    __table_args__ = (
        UniqueConstraint("race_id", "driver_id", "lap_number", name="uq_lap"),
        CheckConstraint("lap_number >= 1", name="ck_lap_positive"),
        Index("ix_laps_race_lap", "race_id", "lap_number"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    race_id: Mapped[int] = mapped_column(ForeignKey("races.id", ondelete="CASCADE"))
    driver_id: Mapped[str] = mapped_column(ForeignKey("drivers.id"))
    lap_number: Mapped[int] = mapped_column(Integer)
    position: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    lap_time_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sector1_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sector2_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sector3_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    elapsed_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # end of lap, from race start
    compound: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    tyre_age: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # laps on this set (incl. this one)
    stint: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_pit_in: Mapped[bool] = mapped_column(Boolean, default=False)
    is_pit_out: Mapped[bool] = mapped_column(Boolean, default=False)
    track_status: Mapped[str] = mapped_column(String(12), default="1")  # FastF1 codes: 1 green 2 yellow 4 SC 5 red 6/7 VSC
    is_accurate: Mapped[bool] = mapped_column(Boolean, default=True)
    deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    air_temp_c: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    track_temp_c: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    humidity_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rainfall: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)


class PitStop(Base):
    __tablename__ = "pit_stops"
    __table_args__ = (UniqueConstraint("race_id", "driver_id", "stop_number", name="uq_pit"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    race_id: Mapped[int] = mapped_column(ForeignKey("races.id", ondelete="CASCADE"), index=True)
    driver_id: Mapped[str] = mapped_column(ForeignKey("drivers.id"))
    stop_number: Mapped[int] = mapped_column(Integer)
    lap: Mapped[int] = mapped_column(Integer)
    duration_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # pit-lane time


class TyreStint(Base):
    __tablename__ = "tyre_stints"
    __table_args__ = (UniqueConstraint("race_id", "driver_id", "stint_number", name="uq_stint"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    race_id: Mapped[int] = mapped_column(ForeignKey("races.id", ondelete="CASCADE"), index=True)
    driver_id: Mapped[str] = mapped_column(ForeignKey("drivers.id"))
    stint_number: Mapped[int] = mapped_column(Integer)
    compound: Mapped[str] = mapped_column(String(10))
    start_lap: Mapped[int] = mapped_column(Integer)
    end_lap: Mapped[int] = mapped_column(Integer)
    start_tyre_age: Mapped[int] = mapped_column(Integer, default=0)  # >0 for used sets


class TelemetryLap(Base):
    """Resampled telemetry for one lap (channels as JSON arrays; only fields present in the source)."""

    __tablename__ = "telemetry_laps"
    __table_args__ = (UniqueConstraint("race_id", "driver_id", "lap_number", name="uq_telemetry"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    race_id: Mapped[int] = mapped_column(ForeignKey("races.id", ondelete="CASCADE"), index=True)
    driver_id: Mapped[str] = mapped_column(ForeignKey("drivers.id"))
    lap_number: Mapped[int] = mapped_column(Integer)
    lap_time_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    channels: Mapped[dict[str, Any]] = mapped_column(JSON)  # distance, speed, throttle, brake, rpm, gear, drs


class RaceEvent(Base):
    __tablename__ = "race_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    race_id: Mapped[int] = mapped_column(ForeignKey("races.id", ondelete="CASCADE"), index=True)
    lap: Mapped[int] = mapped_column(Integer)
    event_type: Mapped[str] = mapped_column(String(20))  # PIT OVERTAKE SC VSC FASTEST_LAP TRACK_STATUS WEATHER
    severity: Mapped[str] = mapped_column(String(10), default="info")
    title: Mapped[str] = mapped_column(String(200))
    detail: Mapped[str] = mapped_column(Text, default="")
    driver_code: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    clock: Mapped[Optional[str]] = mapped_column(String(12), nullable=True)


class DriverStat(Base):
    """Data-derived driver characteristics used by the strategy engine."""

    __tablename__ = "driver_stats"
    driver_id: Mapped[str] = mapped_column(ForeignKey("drivers.id"), primary_key=True)
    skill_offset_sec: Mapped[float] = mapped_column(Float, default=0.0)  # <0 = faster than field median
    tyre_mgmt_factor: Mapped[float] = mapped_column(Float, default=1.0)  # <1 = gentler on tyres
    aggression_index: Mapped[float] = mapped_column(Float, default=0.85)
    n_races: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CompoundStat(Base):
    """Per circuit × compound degradation statistics fitted from stints (see processing/stats.py)."""

    __tablename__ = "compound_stats"
    __table_args__ = (UniqueConstraint("circuit_id", "compound", name="uq_compound_circuit"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    circuit_id: Mapped[int] = mapped_column(ForeignKey("circuits.id"))
    compound: Mapped[str] = mapped_column(String(10))
    deg_slope_sec: Mapped[float] = mapped_column(Float)  # fuel-corrected sec / lap of tyre age
    pace_offset_sec: Mapped[float] = mapped_column(Float)  # vs the circuit's reference compound
    p90_stint_laps: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    cliff_age: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # tyre age where wear turns non-linear
    cliff_coeff: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # penalty = coeff*(age-cliff)^1.5
    cliff_source: Mapped[str] = mapped_column(String(14), default="extrapolated")  # observed | extrapolated
    n_stints: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ModelMetadata(Base):
    __tablename__ = "model_metadata"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(60), index=True)  # e.g. tyre_lstm, sc_random_forest
    family: Mapped[str] = mapped_column(String(20))  # tyre | safety_car
    name: Mapped[str] = mapped_column(String(120))
    architecture: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(20), default="Not trained")  # Not trained | Training | Trained model | Failed
    data_source: Mapped[str] = mapped_column(String(12), default="real")  # data the model was trained on
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    artifact_path: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    n_train: Mapped[int] = mapped_column(Integer, default=0)
    n_val: Mapped[int] = mapped_column(Integer, default=0)
    n_test: Mapped[int] = mapped_column(Integer, default=0)
    trained_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    message: Mapped[str] = mapped_column(Text, default="")


class PredictionHistory(Base):
    __tablename__ = "prediction_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    kind: Mapped[str] = mapped_column(String(30), index=True)
    race_id: Mapped[Optional[int]] = mapped_column(ForeignKey("races.id", ondelete="SET NULL"), nullable=True)
    driver_id: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    model_key: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    request: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    response_summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class JobRun(Base):
    """Background job tracking (ingestion / training)."""

    __tablename__ = "job_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(15), default="queued")  # queued running done failed
    params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    progress: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
