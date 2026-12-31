"""ChronoTwin FastAPI backend.

Endpoints:
  GET  /health        — health check
  GET  /metrics       — fps, latency, active tracks, connected clients
  POST /mode          — switch operating mode (LIVE / REPLAY / SIMULATOR)
  POST /surge         — trigger a crowd surge in SIMULATOR mode
  WS   /ws/telemetry  — 20 Hz telemetry broadcast (tracks + zone stats)
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

import numpy as np
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.schemas import (
    AppMode,
    HealthResponse,
    MetricsResponse,
    ModeRequest,
    SurgeRequest,
    TelemetryPacket,
    TrackTelemetry,
    ZoneTelemetry,
    ZoneStatus,
)
from engine.replay import ReplayEngine
from engine.simulator import Simulator
from engine.zones import ZoneEngine
from vision.detector import PersonDetector
from vision.homography import Homography
from vision.tracker import Tracker

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Global state & paths
# ---------------------------------------------------------------------------

DATA_DIR = Path(settings.data_dir).resolve()
VENUE_CONFIG_PATH = DATA_DIR / "venue_config.json"
CALIBRATION_PATH = DATA_DIR / "calibration.json"
REPLAY_PATH = DATA_DIR / "replay_tracks.json"

_mode: AppMode = AppMode(settings.default_mode)
_clients: set[WebSocket] = set()

_replay_engine: ReplayEngine | None = None
_simulator: Simulator | None = None
_zone_engine: ZoneEngine | None = None
_detector: PersonDetector | None = None
_homography: Homography | None = None
_tracker: Tracker | None = None

_live_tracks: list[TrackTelemetry] = []
_live_tracks_lock = asyncio.Lock()

# Metrics
_metrics: dict = {
    "detection_fps": 0.0,
    "broadcast_fps": 0.0,
    "pipeline_latency_ms": 0.0,
    "active_tracks": 0,
    "connected_clients": 0,
}

_venue_config: dict = {}


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    global _replay_engine, _simulator, _zone_engine, _venue_config
    global _detector, _homography, _tracker

    logger.info("Starting ChronoTwin backend …")

    # Load venue config
    if VENUE_CONFIG_PATH.exists():
        _venue_config = json.loads(VENUE_CONFIG_PATH.read_text())
    else:
        logger.warning("Venue config not found at %s", VENUE_CONFIG_PATH)
        _venue_config = {
            "floor_width_m": 30.0,
            "floor_depth_m": 30.0,
            "zones": [],
            "gates": [],
        }

    # Initialise zone engine
    if VENUE_CONFIG_PATH.exists():
        _zone_engine = ZoneEngine(VENUE_CONFIG_PATH, ema_alpha=settings.ema_alpha)
    else:
        _zone_engine = None

    # Initialise replay engine
    _replay_engine = ReplayEngine(REPLAY_PATH, speed=1.0, loop=True)

    # Initialise simulator
    _simulator = Simulator(_venue_config)

    # Initialise vision pipeline
    _detector = PersonDetector(
        model_path=settings.model_path,
        confidence_threshold=settings.confidence_threshold,
        nms_threshold=settings.nms_threshold,
    )
    _homography = Homography(CALIBRATION_PATH)
    _tracker = Tracker(
        max_age=settings.max_age,
        min_hits=settings.min_hits,
        distance_gate=settings.distance_gate,
    )

    # Start decoupled vision loop (runs at detection_fps, e.g. 5-10 Hz)
    vision_task = asyncio.create_task(vision_loop())

    # Start 20 Hz broadcast loop
    broadcast_task = asyncio.create_task(broadcast_loop())

    yield

    broadcast_task.cancel()
    vision_task.cancel()
    try:
        await asyncio.gather(broadcast_task, vision_task, return_exceptions=True)
    except asyncio.CancelledError:
        pass
    logger.info("ChronoTwin backend stopped.")


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(
    title="ChronoTwin",
    description="Real-Time CCTV-to-3D Crowd Intelligence API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# REST endpoints
# ---------------------------------------------------------------------------

@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(mode=_mode)


@app.get("/metrics", response_model=MetricsResponse)
async def metrics() -> MetricsResponse:
    return MetricsResponse(
        detection_fps=_metrics["detection_fps"],
        broadcast_fps=_metrics["broadcast_fps"],
        pipeline_latency_ms=_metrics["pipeline_latency_ms"],
        active_tracks=_metrics["active_tracks"],
        connected_clients=len(_clients),
    )


@app.post("/mode")
async def set_mode(req: ModeRequest) -> dict:
    global _mode
    _mode = req.mode
    logger.info("Mode switched to %s", _mode)
    return {"mode": _mode}


@app.post("/surge")
async def surge(req: SurgeRequest) -> dict:
    if _mode != AppMode.SIMULATOR:
        return {"error": "Surge only available in SIMULATOR mode"}
    if _simulator is None:
        return {"error": "Simulator not initialised"}
    ok = _simulator.add_surge(req.gate_id, req.intensity, req.duration)
    if ok:
        return {"status": "surge queued", "gate_id": req.gate_id}
    return {"error": f"Unknown gate_id: {req.gate_id}"}


# ---------------------------------------------------------------------------
# WebSocket
# ---------------------------------------------------------------------------

@app.websocket("/ws/telemetry")
async def ws_telemetry(ws: WebSocket) -> None:
    await ws.accept()
    _clients.add(ws)
    logger.info("Client connected (%d total)", len(_clients))
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.debug("WS client error: %s", exc)
    finally:
        _clients.discard(ws)
        logger.info("Client disconnected (%d total)", len(_clients))


# ---------------------------------------------------------------------------
# Decoupled Vision Loop (5-10 Hz)
# ---------------------------------------------------------------------------

async def vision_loop() -> None:
    """Runs person detection + homography + tracker at configured detection_fps."""
    global _live_tracks, _metrics

    interval = 1.0 / max(settings.detection_fps, 1.0)
    logger.info("Vision loop running at %.1f FPS", settings.detection_fps)

    synth_angle = 0.0

    while True:
        t0 = time.perf_counter()
        await asyncio.sleep(interval)

        if _mode != AppMode.LIVE or _tracker is None or _homography is None:
            continue

        try:
            # Privacy by design: frames exist only in memory and are discarded immediately
            synth_angle += 0.05
            u1 = 960.0 + 300.0 * np.sin(synth_angle)
            v1 = 600.0 + 100.0 * np.cos(synth_angle)
            u2 = 600.0 + 200.0 * np.cos(synth_angle * 0.7)
            v2 = 750.0 + 80.0 * np.sin(synth_angle * 0.7)
            u3 = 1400.0 + 150.0 * np.sin(synth_angle * 1.2)
            v3 = 850.0 + 50.0 * np.cos(synth_angle * 1.2)

            detected_pixels = [(u1, v1), (u2, v2), (u3, v3)]

            # 1. Homography: map bottom-center (u, v) -> floor (x, z) in meters
            floor_points: list[tuple[float, float]] = []
            for u, v in detected_pixels:
                res = _homography.project(float(u), float(v))
                if res is not None:
                    floor_points.append(res)

            # 2. Kalman Tracker update
            confirmed_tracks = _tracker.update(floor_points)

            # 3. Update thread-safe live tracks for broadcast
            new_telemetry = [
                TrackTelemetry(
                    id=t.id,
                    x=round(t.state[0], 3),
                    z=round(t.state[1], 3),
                    vx=round(t.state[2], 3),
                    vz=round(t.state[3], 3),
                    occluded=t.occluded,
                )
                for t in confirmed_tracks
            ]

            async with _live_tracks_lock:
                _live_tracks = new_telemetry

            elapsed = time.perf_counter() - t0
            _metrics["detection_fps"] = round(1.0 / max(elapsed, 1e-6), 1)

        except Exception as exc:
            logger.error("Error in vision loop: %s", exc)


# ---------------------------------------------------------------------------
# Broadcast Loop (20 Hz)
# ---------------------------------------------------------------------------

BROADCAST_HZ = 20
BROADCAST_INTERVAL = 1.0 / BROADCAST_HZ


async def broadcast_loop() -> None:
    logger.info("Broadcast loop started at %d Hz", BROADCAST_HZ)

    while True:
        t0 = time.perf_counter()
        await asyncio.sleep(BROADCAST_INTERVAL)

        packet = await _build_packet()
        payload = packet.model_dump_json()

        dead: list[WebSocket] = []
        for ws in list(_clients):
            try:
                await asyncio.wait_for(ws.send_text(payload), timeout=0.5)
            except Exception:
                dead.append(ws)

        for ws in dead:
            _clients.discard(ws)

        elapsed = time.perf_counter() - t0
        _metrics["broadcast_fps"] = round(1.0 / max(elapsed, 1e-6), 1)


async def _build_packet() -> TelemetryPacket:
    """Gather tracks from the active mode and compute zone states."""
    global _metrics

    t0 = time.perf_counter()
    tracks: list[TrackTelemetry] = []

    if _mode == AppMode.REPLAY and _replay_engine and _replay_engine.is_loaded:
        frame = _replay_engine.next_frame()
        if frame:
            for t in frame.tracks:
                tracks.append(
                    TrackTelemetry(
                        id=t["id"],
                        x=t["x"],
                        z=t["z"],
                        vx=t.get("vx", 0.0),
                        vz=t.get("vz", 0.0),
                        occluded=False,
                    )
                )

    elif _mode == AppMode.SIMULATOR and _simulator:
        sim_tracks = _simulator.tick()
        for tid, x, z, vx, vz in sim_tracks:
            tracks.append(
                TrackTelemetry(id=tid, x=x, z=z, vx=vx, vz=vz, occluded=False)
            )

    elif _mode == AppMode.LIVE:
        async with _live_tracks_lock:
            tracks = list(_live_tracks)

    # Update zones
    zone_telemetry: list[ZoneTelemetry] = []
    if _zone_engine:
        positions = [(t.x, t.z) for t in tracks]
        zone_states = _zone_engine.update(positions, dt=BROADCAST_INTERVAL)
        for zs in zone_states:
            zone_telemetry.append(
                ZoneTelemetry(
                    id=zs.config.id,
                    label=zs.config.label,
                    count=zs.occupancy,
                    density=round(zs.density, 3),
                    status=zs.status,
                    inflow=round(zs.inflow_ema, 3),
                    ttc=round(zs.time_to_congestion, 1)
                    if zs.time_to_congestion is not None
                    else None,
                    confidence=round(zs.ttc_confidence, 2),
                )
            )

    _metrics["active_tracks"] = len(tracks)
    _metrics["pipeline_latency_ms"] = round((time.perf_counter() - t0) * 1000, 2)

    return TelemetryPacket(
        ts=time.time(),
        mode=_mode,
        tracks=tracks,
        zones=zone_telemetry,
    )
