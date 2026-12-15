"""Central configuration, loaded from environment variables (and an optional .env file)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parents[2]


def _split(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


@dataclass
class Settings:
    app_name: str = "IMASE Backend"
    api_prefix: str = "/api/v1"
    environment: str = field(default_factory=lambda: os.getenv("IMASE_ENV", "development"))

    data_dir: Path = field(default_factory=lambda: Path(os.getenv("IMASE_DATA_DIR", BASE_DIR / "data")))
    database_url: str = field(default_factory=lambda: os.getenv("DATABASE_URL", ""))
    model_dir: Path = field(default_factory=lambda: Path(os.getenv("IMASE_MODEL_DIR", "")))
    fastf1_cache_dir: Path = field(default_factory=lambda: Path(os.getenv("FASTF1_CACHE_DIR", "")))
    http_cache_dir: Path = field(default_factory=lambda: Path(os.getenv("HTTP_CACHE_DIR", "")))

    cors_origins: list[str] = field(
        default_factory=lambda: _split(
            os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
        )
    )

    jolpica_base_url: str = field(
        default_factory=lambda: os.getenv("JOLPICA_BASE_URL", "https://api.jolpi.ca/ergast/f1")
    )
    jolpica_min_interval_sec: float = field(
        default_factory=lambda: float(os.getenv("JOLPICA_MIN_INTERVAL_SEC", "0.6"))
    )
    http_timeout_sec: float = field(default_factory=lambda: float(os.getenv("HTTP_TIMEOUT_SEC", "30")))

    # ---- Modelling assumptions (documented in README, surfaced in API "assumptions") ----
    # Fuel burn makes a car faster by roughly this much per lap. It cannot be separated from
    # tyre wear within a single stint, so it is an explicit assumption rather than a fit.
    fuel_effect_sec_per_lap: float = field(
        default_factory=lambda: float(os.getenv("FUEL_EFFECT_SEC_PER_LAP", "0.03"))
    )
    # Window (laps ahead) used for the Safety Car classifier label.
    safety_car_window_laps: int = field(default_factory=lambda: int(os.getenv("SC_WINDOW_LAPS", "5")))
    # Tyre-model forecast horizon and encoder window.
    tyre_horizon_laps: int = 14
    tyre_window_laps: int = 5
    # Used only where no cliff can be observed in the data (flagged "extrapolated" in the API).
    default_cliff_coeff: float = 0.12
    default_sc_pit_ratio: float = 0.55
    default_vsc_pit_ratio: float = 0.70
    # Default pit-lane loss if it cannot be estimated from data (clearly labelled when used).
    default_pit_loss_sec: float = 21.0

    random_seed: int = field(default_factory=lambda: int(os.getenv("IMASE_SEED", "42")))

    def __post_init__(self) -> None:
        self.data_dir = Path(self.data_dir)
        if not self.database_url:
            self.database_url = f"sqlite:///{self.data_dir / 'imase.db'}"
        if not str(self.model_dir) or str(self.model_dir) == ".":
            self.model_dir = self.data_dir / "models"
        if not str(self.fastf1_cache_dir) or str(self.fastf1_cache_dir) == ".":
            self.fastf1_cache_dir = self.data_dir / "cache" / "fastf1"
        if not str(self.http_cache_dir) or str(self.http_cache_dir) == ".":
            self.http_cache_dir = self.data_dir / "cache" / "http"

    def ensure_dirs(self) -> None:
        for p in (self.data_dir, self.model_dir, self.fastf1_cache_dir, self.http_cache_dir):
            Path(p).mkdir(parents=True, exist_ok=True)


settings = Settings()
