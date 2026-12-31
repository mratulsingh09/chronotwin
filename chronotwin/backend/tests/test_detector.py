"""Tests for YOLOv8 person detector (preprocessing, NMS, postprocessing, and stub mode)."""
from __future__ import annotations

from pathlib import Path
import numpy as np
import pytest

from vision.detector import (
    PersonDetector,
    Detection,
    _xywh_to_xyxy,
    _nms,
)


class TestDetectorUtils:
    def test_xywh_to_xyxy(self) -> None:
        box = np.array([100.0, 100.0, 40.0, 60.0])
        xyxy = _xywh_to_xyxy(box)
        assert np.allclose(xyxy, [80.0, 70.0, 120.0, 130.0])

    def test_nms_suppression(self) -> None:
        # Two overlapping boxes with IoU > 0.5, higher score should be kept
        boxes = np.array([
            [10.0, 10.0, 50.0, 50.0],
            [12.0, 12.0, 52.0, 52.0],  # high overlap with first
            [100.0, 100.0, 150.0, 150.0],  # separated box
        ])
        scores = np.array([0.9, 0.7, 0.85])
        keep = _nms(boxes, scores, iou_threshold=0.5)
        assert 0 in keep
        assert 1 not in keep  # suppressed
        assert 2 in keep

    def test_nms_empty(self) -> None:
        keep = _nms(np.empty((0, 4)), np.empty(0), iou_threshold=0.5)
        assert keep == []


class TestPersonDetector:
    def test_stub_mode_on_missing_model(self, tmp_path: Path) -> None:
        det = PersonDetector(tmp_path / "nonexistent.onnx")
        assert det._stub_mode
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        assert det.detect(frame) == []

    def test_detect_empty_or_none(self, tmp_path: Path) -> None:
        det = PersonDetector(tmp_path / "dummy.onnx")
        assert det.detect(None) == []  # type: ignore[arg-type]
        assert det.detect(np.empty(0)) == []

    def test_preprocess_shape_and_range(self, tmp_path: Path) -> None:
        det = PersonDetector(tmp_path / "dummy.onnx", input_size=640)
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        blob, scale, pad_x, pad_y = det._preprocess(frame)
        assert blob.shape == (1, 3, 640, 640)
        assert blob.dtype == np.float32
        assert 0.0 <= blob.min() <= 1.0
        assert 0.0 <= blob.max() <= 1.0
        assert scale == 640 / 1280
        assert pad_y > 0

    def test_postprocess_extracts_bottom_centre(self, tmp_path: Path) -> None:
        det = PersonDetector(tmp_path / "dummy.onnx", confidence_threshold=0.5)
        # Construct synthetic YOLOv8 raw output: (1, 84, 1)
        raw = np.zeros((1, 84, 1), dtype=np.float32)
        # Box: cx=320, cy=320, w=100, h=200
        raw[0, 0, 0] = 320.0
        raw[0, 1, 0] = 320.0
        raw[0, 2, 0] = 100.0
        raw[0, 3, 0] = 200.0
        # Class 0 (person) score = 0.85
        raw[0, 4, 0] = 0.85

        scale = 1.0
        pad_x = 0.0
        pad_y = 0.0
        orig_shape = (640, 640, 3)

        results = det._postprocess(raw, scale, pad_x, pad_y, orig_shape)
        assert len(results) == 1
        d = results[0]
        # x1 = 320 - 50 = 270, x2 = 320 + 50 = 370 -> u = 320
        # y1 = 320 - 100 = 220, y2 = 320 + 100 = 420 -> v = 420 (feet)
        assert abs(d.u - 320.0) < 1e-3
        assert abs(d.v - 420.0) < 1e-3
        assert d.confidence == pytest.approx(0.85, rel=1e-2)
