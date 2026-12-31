"""Tests for homography accuracy and boundary rejection."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import numpy as np
import pytest

from vision.homography import Homography, compute_reprojection_error


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def calib_file(tmp_path: Path) -> Path:
    """Create a minimal calibration JSON in a temp directory."""
    # Simple synthetic calibration: map 4 corners of a 1920x1080 image
    # to a 10x8 metre floor
    data = {
        "camera_id": "test_cam",
        "image_width": 1920,
        "image_height": 1080,
        "image_points": [
            [0.0,    0.0],    # top-left
            [1920.0, 0.0],    # top-right
            [1920.0, 1080.0], # bottom-right
            [0.0,    1080.0], # bottom-left
            [960.0,  540.0],  # centre (extra point for RANSAC)
        ],
        "floor_points": [
            [0.0,  0.0],
            [10.0, 0.0],
            [10.0, 8.0],
            [0.0,  8.0],
            [5.0,  4.0],
        ],
        "floor_polygon": [[0, 0], [10, 0], [10, 8], [0, 8]],
        "method": "RANSAC",
    }
    p = tmp_path / "calibration.json"
    p.write_text(json.dumps(data))
    return p


@pytest.fixture()
def hom(calib_file: Path) -> Homography:
    return Homography(calib_file, ransac_threshold=5.0)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestHomographyLoading:
    def test_loads_successfully(self, hom: Homography) -> None:
        assert hom.is_ready

    def test_missing_file_gives_stub(self, tmp_path: Path) -> None:
        h = Homography(tmp_path / "nonexistent.json")
        assert not h.is_ready

    def test_project_returns_none_when_not_ready(self, tmp_path: Path) -> None:
        h = Homography(tmp_path / "nonexistent.json")
        assert h.project(960.0, 540.0) is None


class TestHomographyAccuracy:
    def test_corner_reprojection(self, hom: Homography) -> None:
        """Corner pixels should map close to their floor coordinates."""
        cases = [
            (0.0,    0.0,    0.0,  0.0),
            (1920.0, 0.0,    10.0, 0.0),
            (1920.0, 1080.0, 10.0, 8.0),
            (0.0,    1080.0, 0.0,  8.0),
        ]
        for u, v, ex, ez in cases:
            result = hom.project(u, v)
            assert result is not None, f"({u},{v}) returned None"
            rx, rz = result
            assert abs(rx - ex) < 0.5, f"x error at ({u},{v}): {rx:.3f} vs {ex}"
            assert abs(rz - ez) < 0.5, f"z error at ({u},{v}): {rz:.3f} vs {ez}"

    def test_centre_reprojection(self, hom: Homography) -> None:
        result = hom.project(960.0, 540.0)
        assert result is not None
        x, z = result
        assert abs(x - 5.0) < 0.5
        assert abs(z - 4.0) < 0.5

    def test_reprojection_error_low(self, calib_file: Path) -> None:
        """Mean reprojection error should be < 1 m for the synthetic calib."""
        import cv2
        data = json.loads(calib_file.read_text())
        img_pts = data["image_points"]
        floor_pts = data["floor_points"]
        img_arr = np.array(img_pts, dtype=np.float32)
        floor_arr = np.array(floor_pts, dtype=np.float32)
        H, _ = cv2.findHomography(img_arr, floor_arr, cv2.RANSAC, 5.0)
        err = compute_reprojection_error(img_pts, floor_pts, H)
        assert err < 1.0, f"Mean reprojection error too high: {err:.3f} m"


class TestBoundaryRejection:
    def test_inside_polygon_accepted(self, hom: Homography) -> None:
        # Centre of image → inside floor polygon
        result = hom.project(960.0, 540.0)
        assert result is not None

    def test_outside_polygon_rejected(self, calib_file: Path) -> None:
        """Point that maps outside the floor polygon should return None."""
        import json
        # Create a homography with a tiny floor polygon that excludes the centre
        data = json.loads(calib_file.read_text())
        # Restrict polygon to top-left quadrant only
        data["floor_polygon"] = [[0, 0], [5, 0], [5, 4], [0, 4]]
        calib_file.write_text(json.dumps(data))
        h = Homography(calib_file)
        # Bottom-right image corner → maps to (10, 8) → outside small polygon
        result = h.project(1920.0, 1080.0)
        assert result is None

    def test_batch_projection(self, hom: Homography) -> None:
        pts = [(0.0, 0.0), (960.0, 540.0), (1920.0, 1080.0)]
        results = hom.project_batch(pts)
        assert len(results) == 3
        # All synthetic corners are inside the floor polygon
        assert all(r is not None for r in results)
