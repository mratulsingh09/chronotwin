"""Application configuration via pydantic-settings."""
from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_host: str = "0.0.0.0"
    app_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://localhost:3000"
    log_level: str = "INFO"

    # Vision
    detection_fps: float = 5.0
    confidence_threshold: float = 0.45
    nms_threshold: float = 0.45
    model_path: str = "yolov8n.onnx"

    # Tracker
    max_age: int = 30
    min_hits: int = 3
    distance_gate: float = 5.0

    # Zones
    warning_density: float = 2.0
    critical_density: float = 4.0
    ema_alpha: float = 0.3

    # Mode
    default_mode: str = "REPLAY"
    data_dir: str = "../data"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
