"""Homography: maps image pixel (u, v) to floor (x, z) in metres.

Loads a calibration JSON with image_points and floor_points,
computes the homography matrix with RANSAC, and projects
each bounding-box bottom-centre to floor coordinates,
rejecting points that fall outside the floor polygon.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)


class Homography:
    """
    Wraps cv2.findHomography (RANSAC) to map image → floor coordinates.

    Parameters
    ----------
    calibration_path:
        Path to calibration JSON (see data/calibration.json for schema).
    ransac_threshold:
        RANSAC reprojection threshold in pixels.
    """

    def __init__(
        self,
        calibration_path: str | Path,
        ransac_threshold: float = 5.0,
    ) -> None:
        self._H: Optional[np.ndarray] = None
        self._floor_polygon: Optional[np.ndarray] = None
        self._load(Path(calibration_path), ransac_threshold)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def project(self, u: float, v: float) -> Optional[tuple[float, float]]:
        """
        Project image point (u, v) to floor (x, z) in metres.

        Returns None if the homography is not loaded or the projected
        point falls outside the floor polygon.
        """
        if self._H is None:
            return None

        pt = np.array([[[u, v]]], dtype=np.float32)
        import cv2  # type: ignore[import-untyped]

        projected = cv2.perspectiveTransform(pt, self._H)
        x, z = float(projected[0, 0, 0]), float(projected[0, 0, 1])

        if not self._is_inside_polygon(x, z):
            return None
        return x, z

    def project_batch(
        self, points: list[tuple[float, float]]
    ) -> list[Optional[tuple[float, float]]]:
        """Project a list of (u, v) points to floor coords."""
        return [self.project(u, v) for u, v in points]

    @property
    def is_ready(self) -> bool:
        return self._H is not None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _load(self, path: Path, ransac_threshold: float) -> None:
        if not path.exists():
            logger.warning("Calibration file not found: %s", path)
            return

        try:
            data = json.loads(path.read_text())
        except (json.JSONDecodeError, OSError) as exc:
            logger.error("Failed to read calibration: %s", exc)
            return

        img_pts = np.array(data["image_points"], dtype=np.float32)
        floor_pts = np.array(data["floor_points"], dtype=np.float32)
        floor_poly = np.array(data.get("floor_polygon", []), dtype=np.float32)

        if len(img_pts) < 4 or len(floor_pts) < 4:
            logger.error("Need at least 4 calibration point pairs.")
            return

        if len(img_pts) != len(floor_pts):
            logger.error(
                "image_points (%d) and floor_points (%d) must have equal length.",
                len(img_pts),
                len(floor_pts),
            )
            return

        import cv2  # type: ignore[import-untyped]

        H, mask = cv2.findHomography(
            img_pts, floor_pts, cv2.RANSAC, ransac_threshold
        )
        if H is None:
            logger.error("cv2.findHomography returned None — check calibration data.")
            return

        inliers = int(mask.sum()) if mask is not None else 0
        logger.info(
            "Homography computed: %d/%d inliers, reprojection threshold=%.1f px",
            inliers,
            len(img_pts),
            ransac_threshold,
        )
        self._H = H

        if len(floor_poly) >= 3:
            self._floor_polygon = floor_poly
        else:
            logger.warning("floor_polygon not provided or < 3 points; no boundary check.")

    def _is_inside_polygon(self, x: float, z: float, tolerance: float = 0.05) -> bool:
        """Point-in-polygon test with boundary tolerance in metres."""
        if self._floor_polygon is None:
            return True  # no polygon defined → accept all

        import cv2  # type: ignore[import-untyped]

        dist = cv2.pointPolygonTest(
            self._floor_polygon.reshape(-1, 1, 2),
            (x, z),
            measureDist=True,
        )
        return dist >= -tolerance  # positive = inside, 0 = on edge, >= -tol allows edge points


def compute_reprojection_error(
    image_points: list[tuple[float, float]],
    floor_points: list[tuple[float, float]],
    H: np.ndarray,
) -> float:
    """
    Compute mean reprojection error for a set of calibration point pairs.

    Useful for calibration quality assessment and unit tests.
    """
    import cv2  # type: ignore[import-untyped]

    img_arr = np.array(image_points, dtype=np.float32).reshape(-1, 1, 2)
    projected = cv2.perspectiveTransform(img_arr, H)
    projected = projected.reshape(-1, 2)
    floor_arr = np.array(floor_points, dtype=np.float32)
    errors = np.linalg.norm(projected - floor_arr, axis=1)
    return float(errors.mean())
