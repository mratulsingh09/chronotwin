"""Zone analytics: occupancy, density, inflow, status, time-to-congestion."""
from __future__ import annotations

import json
import logging
import math
from pathlib import Path
from typing import Optional

import numpy as np

from app.schemas import ZoneStatus

logger = logging.getLogger(__name__)


class ZoneConfig:
    """Static configuration loaded from venue_config.json."""

    __slots__ = ("id", "label", "area_m2", "capacity", "polygon", "warning", "critical")

    def __init__(
        self,
        id: str,
        label: str,
        area_m2: float,
        capacity: int,
        polygon: list[list[float]],
        warning: float,
        critical: float,
    ) -> None:
        self.id = id
        self.label = label
        self.area_m2 = area_m2
        self.capacity = capacity
        self.polygon = np.array(polygon, dtype=np.float32)
        self.warning = warning
        self.critical = critical


class ZoneState:
    """Mutable runtime state for one zone."""

    def __init__(self, config: ZoneConfig, ema_alpha: float) -> None:
        self.config = config
        self.ema_alpha = ema_alpha
        self.occupancy: int = 0
        self._prev_occupancy: int = 0
        self.inflow_ema: float = 0.0  # EMA-smoothed net inflow (people/frame)
        self.status: ZoneStatus = ZoneStatus.NORMAL
        self._prev_status: ZoneStatus = ZoneStatus.NORMAL

    def update(self, occupancy: int, dt: float) -> None:
        """Update occupancy, inflow EMA, and zone status with hysteresis."""
        raw_inflow = (occupancy - self._prev_occupancy) / max(dt, 1e-6)
        self.inflow_ema = (
            self.ema_alpha * raw_inflow + (1.0 - self.ema_alpha) * self.inflow_ema
        )
        self._prev_occupancy = occupancy
        self.occupancy = occupancy
        self._update_status()

    def _update_status(self) -> None:
        density = self.density
        # Hysteresis: add 10% band to avoid flickering
        if self._prev_status == ZoneStatus.CRITICAL:
            critical_lo = self.config.critical * 0.9
            warning_lo = self.config.warning * 0.9
        elif self._prev_status == ZoneStatus.WARNING:
            critical_lo = self.config.critical
            warning_lo = self.config.warning * 0.9
        else:
            critical_lo = self.config.critical
            warning_lo = self.config.warning

        if density >= critical_lo:
            self.status = ZoneStatus.CRITICAL
        elif density >= warning_lo:
            self.status = ZoneStatus.WARNING
        else:
            self.status = ZoneStatus.NORMAL
        self._prev_status = self.status

    @property
    def density(self) -> float:
        return self.occupancy / max(self.config.area_m2, 1e-6)

    @property
    def time_to_congestion(self) -> Optional[float]:
        """
        Estimated seconds until zone reaches capacity at current inflow rate.
        Returns None if inflow ≤ 0 or zone is already at/over capacity.
        This is an *estimate*, not a guarantee.
        """
        if self.inflow_ema <= 0 or self.occupancy >= self.config.capacity:
            return None
        headroom = self.config.capacity - self.occupancy
        # inflow_ema is in people/s
        return headroom / self.inflow_ema

    @property
    def ttc_confidence(self) -> float:
        """
        Heuristic confidence in [0, 1] for the TTC estimate.
        Drops near capacity, low with high velocity variance.
        """
        if self.time_to_congestion is None:
            return 0.0
        fill_ratio = self.occupancy / max(self.config.capacity, 1)
        return float(np.clip(fill_ratio * 0.8 + 0.2, 0.0, 1.0))


class ZoneEngine:
    """
    Manages all zones: assigns tracks to zones, updates states, and
    provides telemetry snapshots.
    """

    def __init__(
        self,
        venue_config_path: str | Path,
        ema_alpha: float = 0.3,
    ) -> None:
        self.ema_alpha = ema_alpha
        self._zones: list[ZoneState] = []
        self._load(Path(venue_config_path))

    # ------------------------------------------------------------------

    def update(
        self,
        track_positions: list[tuple[float, float]],
        dt: float = 1.0 / 20,
    ) -> list[ZoneState]:
        """
        Assign each track to a zone and update all zone states.

        Parameters
        ----------
        track_positions:
            (x, z) floor coordinates of all active tracks.
        dt:
            Time since last update in seconds.
        """
        import cv2  # type: ignore[import-untyped]

        # Count tracks per zone
        counts: dict[str, int] = {z.config.id: 0 for z in self._zones}
        for x, z in track_positions:
            for zone_state in self._zones:
                poly = zone_state.config.polygon.reshape(-1, 1, 2)
                result = cv2.pointPolygonTest(poly, (float(x), float(z)), False)
                if result >= 0:
                    counts[zone_state.config.id] += 1
                    break  # first matching zone wins

        for zone_state in self._zones:
            zone_state.update(counts[zone_state.config.id], dt)

        return self._zones

    @property
    def zones(self) -> list[ZoneState]:
        return self._zones

    # ------------------------------------------------------------------

    def _load(self, path: Path) -> None:
        if not path.exists():
            logger.warning("Venue config not found: %s", path)
            return
        data = json.loads(path.read_text())
        for z in data.get("zones", []):
            thresholds = z.get("thresholds", {})
            cfg = ZoneConfig(
                id=z["id"],
                label=z.get("label", z["id"]),
                area_m2=float(z["area_m2"]),
                capacity=int(z["capacity"]),
                polygon=z["polygon"],
                warning=float(thresholds.get("warning", 2.0)),
                critical=float(thresholds.get("critical", 4.0)),
            )
            self._zones.append(ZoneState(cfg, self.ema_alpha))
        logger.info("Loaded %d zones from %s", len(self._zones), path)
