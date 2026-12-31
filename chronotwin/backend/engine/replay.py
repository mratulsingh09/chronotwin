"""Replay engine: streams precomputed tracks from a JSON file.

The replay file format is a list of frames:
[
  {
    "ts": 0.0,
    "tracks": [{"id": 1, "x": 5.0, "z": 10.0, "vx": 0.3, "vz": -0.1}, ...]
  },
  ...
]

The engine loops the replay at a configurable speed multiplier.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class ReplayFrame:
    __slots__ = ("ts", "tracks")

    def __init__(self, ts: float, tracks: list[dict]) -> None:
        self.ts = ts
        self.tracks = tracks


class ReplayEngine:
    """
    Streams pre-recorded track data for reliable demo without a camera.

    Parameters
    ----------
    replay_path:
        Path to a JSON replay file (list of frames).
    speed:
        Playback speed multiplier (1.0 = real-time).
    loop:
        Whether to loop the replay indefinitely.
    """

    def __init__(
        self,
        replay_path: str | Path,
        speed: float = 1.0,
        loop: bool = True,
    ) -> None:
        self._frames: list[ReplayFrame] = []
        self._speed = max(speed, 0.01)
        self._loop = loop
        self._cursor: int = 0
        self._started_at: Optional[float] = None
        self._load(Path(replay_path))

    def start(self) -> None:
        self._started_at = time.time()
        self._cursor = 0

    def next_frame(self) -> Optional[ReplayFrame]:
        """Return the replay frame appropriate for the current wall-clock time."""
        if not self._frames:
            return None

        if self._started_at is None:
            self.start()

        elapsed = (time.time() - self._started_at) * self._speed  # type: ignore[operator]
        duration = self._frames[-1].ts - self._frames[0].ts

        if elapsed > duration:
            if self._loop:
                self._started_at = time.time()
                self._cursor = 0
                elapsed = 0.0
            else:
                return self._frames[-1]

        # Advance cursor to match elapsed time
        while (
            self._cursor < len(self._frames) - 1
            and self._frames[self._cursor + 1].ts - self._frames[0].ts <= elapsed
        ):
            self._cursor += 1

        return self._frames[self._cursor]

    @property
    def is_loaded(self) -> bool:
        return len(self._frames) > 0

    def _load(self, path: Path) -> None:
        if not path.exists():
            logger.warning("Replay file not found: %s", path)
            return
        try:
            raw = json.loads(path.read_text())
            self._frames = [
                ReplayFrame(ts=float(f["ts"]), tracks=f["tracks"]) for f in raw
            ]
            logger.info("Loaded replay: %d frames from %s", len(self._frames), path)
        except Exception as exc:
            logger.error("Failed to load replay: %s", exc)
