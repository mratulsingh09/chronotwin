"""Tests for zone status hysteresis and time-to-congestion."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.schemas import ZoneStatus
from engine.zones import ZoneConfig, ZoneState, ZoneEngine


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_zone(
    area_m2: float = 100.0,
    capacity: int = 50,
    warning: float = 2.0,
    critical: float = 4.0,
    ema_alpha: float = 1.0,  # alpha=1 → no smoothing (direct raw inflow)
) -> ZoneState:
    cfg = ZoneConfig(
        id="test_zone",
        label="Test Zone",
        area_m2=area_m2,
        capacity=capacity,
        polygon=[[0, 0], [10, 0], [10, 10], [0, 10]],
        warning=warning,
        critical=critical,
    )
    return ZoneState(cfg, ema_alpha=ema_alpha)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestZoneStatusThresholds:
    def test_normal_below_warning(self) -> None:
        zs = _make_zone(area_m2=100.0, warning=2.0, critical=4.0)
        # 50 people / 100 m² = 0.5 p/m² → NORMAL
        zs.update(50, dt=1.0)
        assert zs.status == ZoneStatus.NORMAL

    def test_warning_at_threshold(self) -> None:
        zs = _make_zone(area_m2=100.0, warning=2.0, critical=4.0)
        # 200 people / 100 m² = 2.0 p/m² → WARNING
        zs.update(200, dt=1.0)
        assert zs.status == ZoneStatus.WARNING

    def test_critical_at_threshold(self) -> None:
        zs = _make_zone(area_m2=100.0, warning=2.0, critical=4.0)
        # 400 people / 100 m² = 4.0 p/m² → CRITICAL
        zs.update(400, dt=1.0)
        assert zs.status == ZoneStatus.CRITICAL


class TestZoneHysteresis:
    def test_does_not_flicker_at_boundary(self) -> None:
        """Status should not flip back to WARNING immediately after going CRITICAL."""
        zs = _make_zone(area_m2=100.0, warning=2.0, critical=4.0)
        # Push to CRITICAL
        zs.update(400, dt=1.0)
        assert zs.status == ZoneStatus.CRITICAL

        # Slightly below critical — hysteresis band should keep it CRITICAL
        zs.update(380, dt=1.0)  # 3.8 p/m² — above 90% of 4.0 (3.6)
        assert zs.status == ZoneStatus.CRITICAL, "Hysteresis should prevent immediate drop"

    def test_drops_to_warning_when_clearly_below_critical(self) -> None:
        zs = _make_zone(area_m2=100.0, warning=2.0, critical=4.0)
        zs.update(400, dt=1.0)
        assert zs.status == ZoneStatus.CRITICAL

        # Drop well below critical threshold
        zs.update(100, dt=1.0)  # 1.0 p/m² → well below warning
        assert zs.status != ZoneStatus.CRITICAL

    def test_does_not_flicker_warning_to_normal(self) -> None:
        """Status should not snap back from WARNING to NORMAL at the boundary."""
        zs = _make_zone(area_m2=100.0, warning=2.0, critical=4.0)
        # Push to WARNING
        zs.update(220, dt=1.0)  # 2.2 p/m² → WARNING
        assert zs.status == ZoneStatus.WARNING

        # Slightly below warning — hysteresis should hold it at WARNING
        zs.update(190, dt=1.0)  # 1.9 p/m² — above 90% of 2.0 (1.8)
        assert zs.status == ZoneStatus.WARNING, "Hysteresis should prevent drop to NORMAL"


class TestTimeToCongestion:
    def test_ttc_none_when_no_inflow(self) -> None:
        zs = _make_zone(capacity=100, area_m2=100.0, ema_alpha=1.0)
        zs.update(50, dt=1.0)
        zs.update(50, dt=1.0)  # no change → inflow=0
        assert zs.time_to_congestion is None

    def test_ttc_none_when_at_capacity(self) -> None:
        zs = _make_zone(capacity=100, area_m2=100.0, ema_alpha=1.0)
        zs.update(100, dt=1.0)
        assert zs.time_to_congestion is None

    def test_ttc_positive_with_inflow(self) -> None:
        zs = _make_zone(capacity=100, area_m2=100.0, ema_alpha=1.0)
        zs.update(0, dt=1.0)
        zs.update(10, dt=1.0)  # +10 people/s inflow
        # headroom = 90, inflow = 10 → ttc ≈ 9 s
        ttc = zs.time_to_congestion
        assert ttc is not None
        assert ttc > 0

    def test_ttc_decreases_with_higher_inflow(self) -> None:
        zs_slow = _make_zone(capacity=100, area_m2=100.0, ema_alpha=1.0)
        zs_fast = _make_zone(capacity=100, area_m2=100.0, ema_alpha=1.0)

        zs_slow.update(0, dt=1.0)
        zs_slow.update(5, dt=1.0)   # slow inflow

        zs_fast.update(0, dt=1.0)
        zs_fast.update(20, dt=1.0)  # fast inflow

        ttc_slow = zs_slow.time_to_congestion
        ttc_fast = zs_fast.time_to_congestion
        assert ttc_slow is not None and ttc_fast is not None
        assert ttc_fast < ttc_slow

    def test_confidence_zero_when_ttc_none(self) -> None:
        zs = _make_zone(capacity=100, area_m2=100.0, ema_alpha=1.0)
        zs.update(0, dt=1.0)
        zs.update(0, dt=1.0)  # no inflow
        assert zs.time_to_congestion is None
        assert zs.ttc_confidence == 0.0


class TestZoneEngine:
    def test_loads_venue_config(self, tmp_path: Path) -> None:
        cfg = {
            "zones": [
                {
                    "id": "z1",
                    "label": "Zone 1",
                    "area_m2": 100.0,
                    "capacity": 50,
                    "polygon": [[0, 0], [10, 0], [10, 10], [0, 10]],
                    "thresholds": {"warning": 2.0, "critical": 4.0},
                }
            ]
        }
        p = tmp_path / "venue.json"
        p.write_text(json.dumps(cfg))
        engine = ZoneEngine(p)
        assert len(engine.zones) == 1

    def test_assigns_track_to_zone(self, tmp_path: Path) -> None:
        cfg = {
            "zones": [
                {
                    "id": "z1",
                    "label": "Zone 1",
                    "area_m2": 100.0,
                    "capacity": 50,
                    "polygon": [[0, 0], [10, 0], [10, 10], [0, 10]],
                    "thresholds": {"warning": 2.0, "critical": 4.0},
                }
            ]
        }
        p = tmp_path / "venue.json"
        p.write_text(json.dumps(cfg))
        engine = ZoneEngine(p)
        # Track at (5, 5) → inside z1
        states = engine.update([(5.0, 5.0)])
        assert states[0].occupancy == 1

    def test_track_outside_all_zones(self, tmp_path: Path) -> None:
        cfg = {
            "zones": [
                {
                    "id": "z1",
                    "label": "Zone 1",
                    "area_m2": 100.0,
                    "capacity": 50,
                    "polygon": [[0, 0], [10, 0], [10, 10], [0, 10]],
                    "thresholds": {"warning": 2.0, "critical": 4.0},
                }
            ]
        }
        p = tmp_path / "venue.json"
        p.write_text(json.dumps(cfg))
        engine = ZoneEngine(p)
        # Track at (25, 25) → outside z1
        states = engine.update([(25.0, 25.0)])
        assert states[0].occupancy == 0
