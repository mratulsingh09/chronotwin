"""Constant-velocity Kalman filter tracker with Hungarian assignment.

State vector: [x, z, vx, vz]
  - x, z  : floor position in metres
  - vx, vz: velocity in m/frame

Tracks coast on prediction while occluded (up to max_age frames).
Association uses scipy's linear_sum_assignment with a distance gate.
"""
from __future__ import annotations

import logging
from typing import Optional

import numpy as np
from scipy.optimize import linear_sum_assignment  # type: ignore[import-untyped]

logger = logging.getLogger(__name__)

# Try to import filterpy; fall back to a minimal local KF if unavailable
try:
    from filterpy.kalman import KalmanFilter  # type: ignore[import-untyped]
    _FILTERPY = True
except ImportError:  # pragma: no cover
    _FILTERPY = False
    logger.warning("filterpy not installed — using minimal built-in Kalman filter.")


# ---------------------------------------------------------------------------
# Minimal built-in Kalman filter (fallback when filterpy is absent)
# ---------------------------------------------------------------------------

class _MinimalKF:
    """
    Minimal constant-velocity Kalman filter for state [x, z, vx, vz].
    Used only when filterpy is not installed.
    """

    def __init__(self) -> None:
        dt = 1.0
        self.F = np.eye(4)  # state transition
        self.F[0, 2] = dt
        self.F[1, 3] = dt

        self.H = np.array([[1, 0, 0, 0], [0, 1, 0, 0]], dtype=float)  # measurement

        self.P = np.eye(4) * 10.0        # covariance
        self.Q = np.eye(4) * 0.1         # process noise
        self.R = np.eye(2) * 1.0         # measurement noise

        self.x = np.zeros((4, 1))

    def predict(self) -> np.ndarray:
        self.x = self.F @ self.x
        self.P = self.F @ self.P @ self.F.T + self.Q
        return self.x[:2].flatten()

    def update(self, z: np.ndarray) -> None:
        z = z.reshape(2, 1)
        y = z - self.H @ self.x
        S = self.H @ self.P @ self.H.T + self.R
        K = self.P @ self.H.T @ np.linalg.inv(S)
        self.x = self.x + K @ y
        self.P = (np.eye(4) - K @ self.H) @ self.P

    @property
    def state(self) -> np.ndarray:
        return self.x.flatten()


# ---------------------------------------------------------------------------
# Track
# ---------------------------------------------------------------------------

class Track:
    """A single tracked agent."""

    _id_counter: int = 0

    def __init__(self, x: float, z: float) -> None:
        Track._id_counter += 1
        self.id: int = Track._id_counter
        self.hits: int = 1
        self.age: int = 0          # frames since last detection
        self.occluded: bool = False

        if _FILTERPY:
            kf = KalmanFilter(dim_x=4, dim_z=2)
            dt = 1.0
            kf.F = np.array([
                [1, 0, dt, 0],
                [0, 1, 0, dt],
                [0, 0, 1,  0],
                [0, 0, 0,  1],
            ], dtype=float)
            kf.H = np.array([[1, 0, 0, 0], [0, 1, 0, 0]], dtype=float)
            kf.P *= 10.0
            kf.R *= 1.0
            kf.Q *= 0.1
            kf.x = np.array([[x], [z], [0.0], [0.0]])
            self._kf = kf
        else:
            kf2 = _MinimalKF()
            kf2.x = np.array([[x], [z], [0.0], [0.0]])
            self._kf = kf2

    # ------------------------------------------------------------------

    def predict(self) -> None:
        self.age += 1
        self.occluded = self.age > 0
        if _FILTERPY:
            self._kf.predict()
        else:
            self._kf.predict()

    def update(self, x: float, z: float) -> None:
        if _FILTERPY:
            self._kf.update(np.array([[x], [z]]))
        else:
            self._kf.update(np.array([x, z]))
        self.hits += 1
        self.age = 0
        self.occluded = False

    @property
    def state(self) -> tuple[float, float, float, float]:
        """Return (x, z, vx, vz) from Kalman state."""
        s = self._kf.x.flatten()
        return float(s[0]), float(s[1]), float(s[2]), float(s[3])


# ---------------------------------------------------------------------------
# Tracker
# ---------------------------------------------------------------------------

class Tracker:
    """
    Multi-object tracker using Kalman filters + Hungarian assignment.

    Parameters
    ----------
    max_age:
        How many consecutive frames without a detection before a track
        is dropped. Tracks coast on the prediction during this window
        (occluded=True).
    min_hits:
        Minimum confirmed detections before a track is considered
        initialised (returned in output).
    distance_gate:
        Maximum Euclidean distance (metres) for detection-to-track
        association.
    """

    def __init__(
        self,
        max_age: int = 30,
        min_hits: int = 3,
        distance_gate: float = 5.0,
    ) -> None:
        self.max_age = max_age
        self.min_hits = min_hits
        self.distance_gate = distance_gate
        self._tracks: list[Track] = []

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def update(
        self, detections: list[tuple[float, float]]
    ) -> list[Track]:
        """
        Process one frame of detections.

        Parameters
        ----------
        detections:
            List of (x, z) floor coordinates from the homography step.

        Returns
        -------
        List of *confirmed* tracks (hits >= min_hits) including coasting
        occluded tracks within max_age.
        """
        # 1. Predict all existing tracks
        for trk in self._tracks:
            trk.predict()

        if not detections:
            self._tracks = [t for t in self._tracks if t.age <= self.max_age]
            return self._confirmed()

        det_arr = np.array(detections)  # (M, 2)
        trk_positions = np.array(
            [t.state[:2] for t in self._tracks]
        ) if self._tracks else np.empty((0, 2))

        # 2. Associate via Hungarian + distance gate
        matched, unmatched_dets, unmatched_trks = self._associate(
            det_arr, trk_positions
        )

        # 3. Update matched tracks
        for di, ti in matched:
            self._tracks[ti].update(det_arr[di, 0], det_arr[di, 1])

        # 4. Create new tracks for unmatched detections
        for di in unmatched_dets:
            self._tracks.append(Track(det_arr[di, 0], det_arr[di, 1]))

        # 5. Drop stale tracks
        self._tracks = [
            t for i, t in enumerate(self._tracks)
            if i in unmatched_trks and t.age <= self.max_age
            or i not in unmatched_trks
        ]
        # Cleaner: rebuild after the update pass
        self._tracks = [t for t in self._tracks if t.age <= self.max_age]

        return self._confirmed()

    @property
    def all_tracks(self) -> list[Track]:
        return self._tracks

    # ------------------------------------------------------------------

    def _associate(
        self,
        det_arr: np.ndarray,
        trk_arr: np.ndarray,
    ) -> tuple[list[tuple[int, int]], list[int], list[int]]:
        """
        Hungarian assignment between detections and track predictions.

        Returns (matched pairs, unmatched det indices, unmatched trk indices).
        """
        if trk_arr.shape[0] == 0:
            return [], list(range(len(det_arr))), []

        # Pairwise Euclidean distance matrix (M x N)
        diff = det_arr[:, np.newaxis, :] - trk_arr[np.newaxis, :, :]
        dist_matrix = np.linalg.norm(diff, axis=2)

        di_arr, ti_arr = linear_sum_assignment(dist_matrix)

        matched: list[tuple[int, int]] = []
        for di, ti in zip(di_arr, ti_arr):
            if dist_matrix[di, ti] <= self.distance_gate:
                matched.append((int(di), int(ti)))

        matched_dets = {m[0] for m in matched}
        matched_trks = {m[1] for m in matched}
        unmatched_dets = [i for i in range(len(det_arr)) if i not in matched_dets]
        unmatched_trks = [i for i in range(len(trk_arr)) if i not in matched_trks]

        return matched, unmatched_dets, unmatched_trks

    def _confirmed(self) -> list[Track]:
        return [t for t in self._tracks if t.hits >= self.min_hits]
