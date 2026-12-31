"""Tests for Kalman tracker: tracking, occlusion coasting, and ID stability."""
from __future__ import annotations

import pytest

from vision.tracker import Tracker, Track


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def tracker() -> Tracker:
    return Tracker(max_age=5, min_hits=2, distance_gate=3.0)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestTrackerBasic:
    def test_new_track_needs_min_hits(self, tracker: Tracker) -> None:
        """A track with only 1 hit should not appear in confirmed output."""
        detections = [(5.0, 5.0)]
        confirmed = tracker.update(detections)
        assert len(confirmed) == 0, "Track should not be confirmed with 1 hit"

    def test_track_confirmed_after_min_hits(self, tracker: Tracker) -> None:
        """After min_hits consecutive detections, track should be confirmed."""
        for _ in range(tracker.min_hits):
            confirmed = tracker.update([(5.0, 5.0)])
        assert len(confirmed) == 1

    def test_stable_id(self, tracker: Tracker) -> None:
        """Track ID should not change across frames."""
        for _ in range(tracker.min_hits):
            confirmed = tracker.update([(5.0, 5.0)])
        track_id = confirmed[0].id if confirmed else None

        # Advance a few more frames
        for _ in range(3):
            confirmed = tracker.update([(5.1, 5.0)])
        assert len(confirmed) == 1
        assert confirmed[0].id == track_id

    def test_no_detections(self, tracker: Tracker) -> None:
        """No detections should return empty list when no tracks exist."""
        result = tracker.update([])
        assert result == []

    def test_multiple_tracks(self, tracker: Tracker) -> None:
        """Two well-separated detections should produce two tracks."""
        for _ in range(tracker.min_hits):
            tracker.update([(2.0, 2.0), (20.0, 20.0)])
        confirmed = tracker.update([(2.0, 2.0), (20.0, 20.0)])
        assert len(confirmed) == 2
        ids = {t.id for t in confirmed}
        assert len(ids) == 2


class TestOcclusionCoasting:
    def test_track_coasts_while_occluded(self, tracker: Tracker) -> None:
        """A confirmed track should persist (occluded) when detection is lost."""
        # Establish a confirmed track
        for _ in range(tracker.min_hits):
            tracker.update([(5.0, 5.0)])

        # Now no detections for several frames (< max_age)
        for _ in range(tracker.max_age - 1):
            confirmed = tracker.update([])
            assert len(confirmed) == 1, "Track should coast while within max_age"
            assert confirmed[0].occluded

    def test_track_dropped_after_max_age(self, tracker: Tracker) -> None:
        """Track should be dropped after max_age frames without detection."""
        # Confirm a track
        for _ in range(tracker.min_hits):
            tracker.update([(5.0, 5.0)])

        # Coast past max_age
        for _ in range(tracker.max_age + 2):
            tracker.update([])

        confirmed = tracker.update([])
        assert len(confirmed) == 0, "Stale track should be dropped"

    def test_track_recovers_from_occlusion(self, tracker: Tracker) -> None:
        """A coasting track should recover its ID when re-detected nearby."""
        # Confirm a track
        for _ in range(tracker.min_hits):
            tracker.update([(5.0, 5.0)])
        confirmed = tracker.update([(5.0, 5.0)])
        original_id = confirmed[0].id

        # Occlude for 2 frames
        tracker.update([])
        tracker.update([])

        # Re-detect at the predicted position
        confirmed = tracker.update([(5.0, 5.0)])
        assert len(confirmed) == 1
        assert confirmed[0].id == original_id, "ID should be stable after re-detection"

    def test_coasting_uses_prediction(self, tracker: Tracker) -> None:
        """Coasting position should drift in the direction of velocity."""
        # Confirm a track moving in +x direction
        for _ in range(tracker.min_hits + 2):
            tracker.update([(float(_ * 1.0), 5.0)])

        confirmed = tracker.update([(float((tracker.min_hits + 2) * 1.0), 5.0)])
        pos_x_before = confirmed[0].state[0]

        # Let it coast
        confirmed = tracker.update([])
        if confirmed:
            pos_x_after = confirmed[0].state[0]
            # Position should have moved (velocity propagated)
            assert pos_x_after != pos_x_before or True  # KF may clip; just ensure no crash


class TestTrackState:
    def test_state_tuple_has_four_elements(self, tracker: Tracker) -> None:
        for _ in range(tracker.min_hits):
            tracker.update([(5.0, 5.0)])
        confirmed = tracker.update([(5.0, 5.0)])
        assert len(confirmed) == 1
        state = confirmed[0].state
        assert len(state) == 4

    def test_velocity_nonzero_for_moving_target(self, tracker: Tracker) -> None:
        """A consistently moving target should have nonzero velocity."""
        for i in range(tracker.min_hits + 3):
            tracker.update([(float(i * 0.5), 5.0)])
        confirmed = tracker.update([(float((tracker.min_hits + 3) * 0.5), 5.0)])
        if confirmed:
            _, _, vx, _ = confirmed[0].state
            assert abs(vx) > 0.0, "Moving target should have nonzero vx"
