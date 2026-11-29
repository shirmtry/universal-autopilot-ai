"""Multi-object tracker association and lifecycle."""

from __future__ import annotations

from backend.app.perception.tracking import MultiObjectTracker


def detection(x: float, y: float, kind: str = "vehicle", speed: float = 0.0) -> dict:
    return {
        "x": x,
        "y": y,
        "kind": kind,
        "speed": speed,
        "heading": 0.0,
        "length": 4.5,
        "width": 1.8,
        "distance": abs(x),
    }


def test_new_detections_create_tracks():
    tracker = MultiObjectTracker()
    tracks = tracker.update([detection(5.0, 0.0), detection(12.0, 1.0)], dt=0.1)
    assert len(tracks) == 2
    assert {track.kind for track in tracks} == {"vehicle"}
    assert all(track.age == 1 for track in tracks)


def test_tracks_are_maintained_across_frames():
    tracker = MultiObjectTracker()
    tracker.update([detection(5.0, 0.0)], dt=0.1)
    original = next(iter(tracker.tracks.values()))
    track_id = original.track_id

    updated = tracker.update([detection(5.5, 0.0)], dt=0.1)
    assert len(updated) == 1
    assert updated[0].track_id == track_id
    assert updated[0].x == 5.5
    assert updated[0].hits == 2
    assert updated[0].misses == 0


def test_unmatched_tracks_expire_after_max_misses():
    tracker = MultiObjectTracker(max_misses=2)
    tracker.update([detection(5.0, 0.0)], dt=0.1)
    tracker.update([], dt=0.1)
    tracker.update([], dt=0.1)
    assert len(tracker.tracks) == 1
    tracker.update([], dt=0.1)
    assert len(tracker.tracks) == 0


def test_reset_clears_tracks():
    tracker = MultiObjectTracker()
    tracker.update([detection(5.0, 0.0)], dt=0.1)
    tracker.reset()
    assert tracker.tracks == {}
