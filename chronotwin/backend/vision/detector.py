"""YOLOv8n ONNX person detector.

Privacy by design: frames are processed in-memory and immediately discarded.
Only anonymized bounding-box bottom-centre coordinates are forwarded.
No faces, no biometrics, no frame storage.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Optional

import numpy as np

logger = logging.getLogger(__name__)

# COCO class index for "person"
PERSON_CLASS = 0


class Detection:
    """A single detected person bounding box."""

    __slots__ = ("u", "v", "confidence", "bbox")

    def __init__(
        self,
        u: float,
        v: float,
        confidence: float,
        bbox: tuple[float, float, float, float],
    ) -> None:
        # (u, v) = bottom-centre of the bounding box in image pixels
        self.u = u
        self.v = v
        self.confidence = confidence
        # (x1, y1, x2, y2) in image pixels — used only for debug overlays
        self.bbox = bbox


def _xywh_to_xyxy(box: np.ndarray) -> np.ndarray:
    """Convert cx,cy,w,h → x1,y1,x2,y2."""
    cx, cy, w, h = box
    return np.array([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2])


def _nms(
    boxes: np.ndarray,
    scores: np.ndarray,
    iou_threshold: float,
) -> list[int]:
    """Pure-numpy non-maximum suppression. Returns kept indices."""
    if len(boxes) == 0:
        return []
    x1, y1, x2, y2 = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
    areas = (x2 - x1) * (y2 - y1)
    order = scores.argsort()[::-1]
    keep: list[int] = []
    while order.size > 0:
        i = int(order[0])
        keep.append(i)
        if order.size == 1:
            break
        rest = order[1:]
        ix1 = np.maximum(x1[i], x1[rest])
        iy1 = np.maximum(y1[i], y1[rest])
        ix2 = np.minimum(x2[i], x2[rest])
        iy2 = np.minimum(y2[i], y2[rest])
        inter = np.maximum(0.0, ix2 - ix1) * np.maximum(0.0, iy2 - iy1)
        iou = inter / (areas[i] + areas[rest] - inter + 1e-6)
        order = rest[iou <= iou_threshold]
    return keep


class PersonDetector:
    """
    YOLOv8n ONNX Runtime person detector.

    Parameters
    ----------
    model_path:
        Path to yolov8n.onnx.  If the file does not exist the detector
        operates in *stub mode*, returning an empty list — useful for
        unit-testing downstream components without an ONNX model present.
    confidence_threshold:
        Minimum score to keep a detection.
    nms_threshold:
        IoU threshold for NMS.
    input_size:
        Model input resolution (square). YOLOv8n default is 640.
    """

    def __init__(
        self,
        model_path: str | Path,
        confidence_threshold: float = 0.45,
        nms_threshold: float = 0.45,
        input_size: int = 640,
    ) -> None:
        self.confidence_threshold = confidence_threshold
        self.nms_threshold = nms_threshold
        self.input_size = input_size
        self._session: Optional[object] = None
        self._input_name: str = "images"
        self._stub_mode: bool = False

        model_path = Path(model_path)
        if not model_path.exists():
            logger.warning(
                "ONNX model not found at %s — running in stub mode (no detections).",
                model_path,
            )
            self._stub_mode = True
            return

        try:
            import onnxruntime as ort  # type: ignore[import-untyped]

            opts = ort.SessionOptions()
            opts.inter_op_num_threads = 2
            opts.intra_op_num_threads = 2
            self._session = ort.InferenceSession(
                str(model_path),
                sess_options=opts,
                providers=["CPUExecutionProvider"],
            )
            self._input_name = self._session.get_inputs()[0].name  # type: ignore[union-attr]
            logger.info("Loaded ONNX model from %s", model_path)
        except Exception as exc:  # pragma: no cover
            logger.error("Failed to load ONNX model: %s — stub mode.", exc)
            self._stub_mode = True

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def detect(self, frame: np.ndarray) -> list[Detection]:
        """
        Run person detection on a BGR frame (HWC uint8).

        Frames are processed in-memory and never persisted.
        Returns a list of Detection objects with bottom-centre pixel coords.
        """
        if self._stub_mode or frame is None or frame.size == 0:
            return []

        t0 = time.perf_counter()

        blob, scale, pad_x, pad_y = self._preprocess(frame)
        raw = self._run_inference(blob)
        detections = self._postprocess(raw, scale, pad_x, pad_y, frame.shape)

        elapsed_ms = (time.perf_counter() - t0) * 1000
        logger.debug("Detection: %d persons in %.1f ms", len(detections), elapsed_ms)
        return detections

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _preprocess(
        self, frame: np.ndarray
    ) -> tuple[np.ndarray, float, float, float]:
        """
        Letter-box resize to self.input_size, normalise to [0,1], NCHW.
        Returns (blob, scale, pad_x, pad_y).
        """
        h, w = frame.shape[:2]
        s = self.input_size
        scale = min(s / w, s / h)
        new_w, new_h = int(w * scale), int(h * scale)

        import cv2  # type: ignore[import-untyped]

        resized = cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
        canvas = np.full((s, s, 3), 114, dtype=np.uint8)
        pad_x = (s - new_w) // 2
        pad_y = (s - new_h) // 2
        canvas[pad_y : pad_y + new_h, pad_x : pad_x + new_w] = resized

        # BGR → RGB, HWC → NCHW, uint8 → float32 normalised
        blob = canvas[:, :, ::-1].transpose(2, 0, 1).astype(np.float32) / 255.0
        blob = blob[np.newaxis, ...]  # (1, 3, s, s)
        return blob, scale, float(pad_x), float(pad_y)

    def _run_inference(self, blob: np.ndarray) -> np.ndarray:
        """Return raw ONNX output array."""
        assert self._session is not None
        outputs = self._session.run(None, {self._input_name: blob})  # type: ignore[union-attr]
        return np.array(outputs[0])  # (1, 84, 8400) for YOLOv8n

    def _postprocess(
        self,
        raw: np.ndarray,
        scale: float,
        pad_x: float,
        pad_y: float,
        original_shape: tuple[int, ...],
    ) -> list[Detection]:
        """
        Decode YOLOv8 output → person detections in original image coords.
        YOLOv8n output shape: (1, 84, num_anchors) — 4 box + 80 classes.
        """
        # (1, 84, N) → (N, 84)
        preds = raw[0].T
        s = self.input_size

        boxes_xywh = preds[:, :4]  # cx, cy, w, h in model-input coords
        class_scores = preds[:, 4:]  # (N, 80)

        person_scores = class_scores[:, PERSON_CLASS]
        mask = person_scores >= self.confidence_threshold
        if not mask.any():
            return []

        boxes_xywh = boxes_xywh[mask]
        person_scores = person_scores[mask]

        # Convert from letterbox coords to original image coords
        boxes_xyxy: list[np.ndarray] = []
        for box in boxes_xywh:
            x1, y1, x2, y2 = _xywh_to_xyxy(box)
            # Remove padding
            x1 = (x1 - pad_x) / scale
            y1 = (y1 - pad_y) / scale
            x2 = (x2 - pad_x) / scale
            y2 = (y2 - pad_y) / scale
            # Clip to image bounds
            img_h, img_w = original_shape[:2]
            x1 = float(np.clip(x1, 0, img_w))
            y1 = float(np.clip(y1, 0, img_h))
            x2 = float(np.clip(x2, 0, img_w))
            y2 = float(np.clip(y2, 0, img_h))
            boxes_xyxy.append(np.array([x1, y1, x2, y2]))

        boxes_arr = np.array(boxes_xyxy)
        keep = _nms(boxes_arr, person_scores, self.nms_threshold)

        detections: list[Detection] = []
        for idx in keep:
            x1, y1, x2, y2 = boxes_arr[idx]
            u = (x1 + x2) / 2.0  # horizontal centre
            v = y2  # bottom of box = foot position
            detections.append(
                Detection(
                    u=u,
                    v=v,
                    confidence=float(person_scores[idx]),
                    bbox=(x1, y1, x2, y2),
                )
            )
        return detections
