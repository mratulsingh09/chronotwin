"""Integration tests for FastAPI endpoints, modes, and WebSocket telemetry."""
from __future__ import annotations

import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    # Use lifespan context manager with TestClient
    with TestClient(app) as client:
        yield client


def test_health_endpoint(client: TestClient):
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert "mode" in data


def test_metrics_endpoint(client: TestClient):
    res = client.get("/metrics")
    assert res.status_code == 200
    data = res.json()
    assert "broadcast_fps" in data
    assert "active_tracks" in data
    assert "connected_clients" in data


def test_mode_switch(client: TestClient):
    # Switch to SIMULATOR
    res = client.post("/mode", json={"mode": "SIMULATOR"})
    assert res.status_code == 200
    assert res.json()["mode"] == "SIMULATOR"

    # Switch to REPLAY
    res = client.post("/mode", json={"mode": "REPLAY"})
    assert res.status_code == 200
    assert res.json()["mode"] == "REPLAY"


def test_surge_in_simulator_mode(client: TestClient):
    # First ensure mode is SIMULATOR
    client.post("/mode", json={"mode": "SIMULATOR"})

    res = client.post("/surge", json={
        "gate_id": "gate_east",
        "intensity": 0.8,
        "duration": 5.0
    })
    assert res.status_code == 200
    data = res.json()
    assert data.get("status") == "surge queued"


def test_websocket_telemetry(client: TestClient):
    # Test WebSocket connection & first telemetry packet
    with client.websocket_connect("/ws/telemetry") as ws:
        # Give loop moment to broadcast
        packet_raw = ws.receive_text()
        packet = json.loads(packet_raw)
        assert "v" in packet
        assert "ts" in packet
        assert "mode" in packet
        assert "tracks" in packet
        assert "zones" in packet
        assert isinstance(packet["tracks"], list)
        assert isinstance(packet["zones"], list)
