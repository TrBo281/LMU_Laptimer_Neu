"""Tests for the recorder: laps, quality flags, session splitting and storage."""

from __future__ import annotations

from lmu_bridge.demo import _Driver
from lmu_bridge.laps import evaluate_session
from lmu_bridge.recorder import Recorder
from lmu_bridge.store import SessionStore

from builders import make_frame, store_session


def test_recorder_builds_laps_and_saves_session(tmp_path) -> None:
    store, session = store_session(tmp_path, [62.0, 60.5, 61.2])

    assert session["track"] == "Test Circuit"
    assert session["car"] == "Test GT3"
    assert session["session_type"] == "practice"
    assert len(session["laps"]) == 3

    times = [lap["lap_time_ms"] for lap in session["laps"]]
    assert times == [62000, 60500, 61200]
    for lap in session["laps"]:
        assert lap["valid"] is True
        assert lap["sector1_ms"] and lap["sector2_ms"] and lap["sector3_ms"]
        assert lap["sample_count"] > 30
        assert len(lap["samples"]["distance_m"]) == lap["sample_count"]
        assert max(lap["samples"]["brake"]) > 0.5
        assert max(lap["samples"]["throttle"]) > 0.5

    # Session file and index exist on disk.
    assert (tmp_path / "sessions" / f"{session['id']}.json").exists()
    summaries = store.list_sessions()
    assert summaries[0]["id"] == session["id"]
    assert summaries[0]["lap_count"] == 3
    assert summaries[0]["best_lap_ms"] == 60500

    evaluation = evaluate_session(session)
    assert evaluation["best_lap_ms"] == 60500
    assert evaluation["valid_count"] == 3
    # Sector rounding can move the sum by a millisecond.
    assert abs(evaluation["theoretical_best_ms"] - 60500) <= 1


def test_out_lap_invalid_lap_and_pit_lane(tmp_path) -> None:
    store = SessionStore(tmp_path)
    rec = Recorder(store)
    dt = 0.02
    speed = 50.0
    et = 0.0

    def feed_lap(lap_number: int, **flags) -> None:
        nonlocal et
        lap_start = et
        distance = 0.0
        while distance < 3000.0:
            rec.ingest(make_frame(et=et, lap_number=lap_number, lap_dist=distance, **flags))
            et += dt
            distance = speed * (et - lap_start)

    feed_lap(0, in_pits=True)  # out lap
    feed_lap(1, invalid=True)  # invalidated lap
    feed_lap(2)  # clean lap
    rec.ingest(make_frame(et=et, lap_number=3, lap_dist=0.0, last_lap_time=60.0, sector1=20.0, sector2=40.0))

    session = store.load(store.list_sessions()[0]["id"])
    assert session is not None
    laps = session["laps"]
    assert len(laps) == 3
    assert laps[0]["out_lap"] is True and laps[0]["valid"] is False
    assert "invalidated" in laps[1]["invalid_reasons"] and laps[1]["valid"] is False
    assert laps[2]["valid"] is True


def test_track_change_opens_new_session(tmp_path) -> None:
    store = SessionStore(tmp_path)
    recorder = Recorder(store)
    recorder.ingest(make_frame(et=1.0, lap_number=0, lap_dist=10.0, track="Track A"))
    recorder.ingest(make_frame(et=2.0, lap_number=0, lap_dist=60.0, track="Track A"))
    recorder.ingest(make_frame(et=3.0, lap_number=0, lap_dist=110.0, track="Track B"))

    sessions = store.list_sessions()
    assert len(sessions) == 2
    tracks = {item["track"] for item in sessions}
    assert tracks == {"Track A", "Track B"}
    first = store.load([s for s in sessions if s["track"] == "Track A"][0]["id"])
    assert first is not None and first["ended_at"] is not None


def test_demo_driver_produces_recorded_laps(tmp_path) -> None:
    store = SessionStore(tmp_path)
    recorder = Recorder(store)
    driver = _Driver()
    for _ in range(int(170 / 0.02)):  # about 170 s of driving
        recorder.ingest(driver.next_frame(0.02))
    recorder.ingest(None)

    session = store.load(store.list_sessions()[0]["id"])
    assert session is not None
    assert session["track"] == "Demo Circuit"
    assert len(session["laps"]) >= 2
    evaluation = evaluate_session(session)
    assert evaluation["best_lap_ms"] > 20000
    assert evaluation["valid_count"] >= 2
    lap = session["laps"][0]
    assert max(lap["samples"]["brake"]) > 0.3
    assert max(lap["samples"]["speed_kmh"]) > 150.0
    assert min(lap["samples"]["speed_kmh"]) < 120.0
