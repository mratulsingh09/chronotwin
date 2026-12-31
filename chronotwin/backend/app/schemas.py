"""Pydantic schemas for telemetry and API requests/responses."""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class AppMode(str, Enum):
    LIVE = "LIVE"
    REPLAY = "REPLAY"
    SIMULATOR = "SIMULATOR"


class ZoneStatus(str, Enum):
    NORMAL = "NORMAL"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


# ── Telemetry ────────────────────────────────────────────────────────────────

class TrackTelemetry(BaseModel):
    id: int
    x: float
    z: float
    vx: float
    vz: float
    occluded: bool


class ZoneTelemetry(BaseModel):
    id: str
    label: str
    count: int
    density: float = Field(description="people/m²")
    status: ZoneStatus
    inflow: float = Field(description="EMA-smoothed net inflow rate (people/s)")
    ttc: Optional[float] = Field(None, description="Time-to-congestion in seconds (estimate)")
    confidence: float = Field(ge=0.0, le=1.0, description="Forecast confidence [0,1]")


class TelemetryPacket(BaseModel):
    v: int = 1
    ts: float = Field(description="Unix timestamp seconds")
    mode: AppMode
    tracks: list[TrackTelemetry]
    zones: list[ZoneTelemetry]


# ── Requests ─────────────────────────────────────────────────────────────────

class ModeRequest(BaseModel):
    mode: AppMode


class SurgeRequest(BaseModel):
    gate_id: str
    intensity: float = Field(ge=0.0, le=1.0, description="Surge intensity 0-1")
    duration: float = Field(gt=0.0, description="Duration in seconds")


# ── Responses ────────────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str = "ok"
    mode: AppMode
    version: str = "0.1.0"


class MetricsResponse(BaseModel):
    detection_fps: float
    broadcast_fps: float
    pipeline_latency_ms: float
    active_tracks: int
    connected_clients: int
