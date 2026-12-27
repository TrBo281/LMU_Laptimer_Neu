"""Tests for the career overview: totals, personal bests, form and history."""

from __future__ import annotations

from fastapi.testclient import TestClient

from lmu_bridge import reader as reader_module
from lmu_bridge.api import create_app
from lmu_bridge.career import build_career
from lmu_bridge.config import Config
from lmu_bridge.lmu.shmem import SharedMemoryUnavailable
from lmu_bridge.recorder import Recorder
from lmu_bridge.store import SessionStore

from builders import drive_laps, make_old_session, store_session


def no_memory():
    raise SharedMemoryUnavailable("test")


def record(
    store: SessionStore,
    lap_times: list[float],
    *,
    car: str = "Test GT3",
    car_class: str = "GT3",
    track: str = "Test Circuit",
    started_at: str = "2026-12-01T10:00:00+00:00",
) -> str:
    recorder = Recorder(store)
    drive_laps(recorder, lap_times, track=track, car=car, car_class=car_class)
    session_id = recorder.stats()["session_id"]
    recorder.finish()
    data = store.load(session_id)
    assert data is not None
    data["started_at"] = started_at
    store.save(data)
    return session_id


def test_career_totals_bests_form_and_history(tmp_path) -> None:
    store = SessionStore(tmp_path)
    first = record(store, [62.0, 60.5, 61.2], started_at="2026-12-01T10:00:00+00:00")
    second = record(store, [61.0, 59.8], started_at="2026-12-02T10:00:00+00:00")
    other_car = record(store, [63.0], car="Zweites Auto", started_at="2026-12-03T10:00:00+00:00")
    other_track = record(store, [55.0, 54.5], track="Other Circuit", started_at="2026-12-04T10:00:00+00:00")

    career = build_career(store)
    totals = career["totals"]
    assert totals["sessions"] == 4
    assert totals["skipped"] == 0
    assert totals["tracks"] == 2
    assert totals["cars"] == 2
    assert totals["laps"] == 8
    assert totals["valid_laps"] == 8
    assert totals["personal_bests"] == 3
    # 62.0 + 60.5 + 61.2 + 61.0 + 59.8 + 63.0 + 55.0 + 54.5 = 477.0 s
    assert abs(totals["driving_time_ms"] - 477000) <= 50
    assert abs(totals["distance_km"] - 24.0) < 0.05
    fastest = totals["fastest_lap"]
    assert fastest["track"] == "Other Circuit"
    assert fastest["lap_time_ms"] == 54500
    assert fastest["session_id"] == other_track

    # Personal bests: one group per track and car.
    groups = {(pb["track"], pb["car"]): pb for pb in career["personal_bests"]}
    assert len(groups) == 3
    assert career["personal_bests"][0]["track"] == "Other Circuit"
    main = groups[("Test Circuit", "Test GT3")]
    assert main["best_lap_ms"] == 59800
    assert main["best_session_id"] == second
    assert main["sessions"] == 2
    assert main["lap_count"] == 5
    assert main["valid_count"] == 5
    assert main["car_class"] == "GT3"
    assert main["theoretical_best_ms"] == 59800
    assert main["potential_ms"] == 0
    assert abs(main["distance_km"] - 15.0) < 0.05
    assert [item["session_id"] for item in main["form"]] == [first, second]
    assert [item["best_lap_ms"] for item in main["form"]] == [60500, 59800]
    assert main["first_date"] == "2026-12-01T10:00:00+00:00"
    assert main["last_date"] == "2026-12-02T10:00:00+00:00"
    second_car = groups[("Test Circuit", "Zweites Auto")]
    assert second_car["best_lap_ms"] == 63000
    assert second_car["potential_ms"] == 0

    # Usage lists are sorted by laps.
    assert [item["name"] for item in career["cars"]] == ["Test GT3", "Zweites Auto"]
    assert career["cars"][0]["laps"] == 7
    assert career["cars"][0]["sessions"] == 3
    assert career["cars"][1]["laps"] == 1
    assert [item["name"] for item in career["tracks"]] == ["Test Circuit", "Other Circuit"]
    assert career["tracks"][0]["laps"] == 6
    assert career["tracks"][0]["sessions"] == 3
    assert career["tracks"][0]["best_lap_ms"] == 59800
    assert career["tracks"][1]["best_lap_ms"] == 54500

    # Session history: newest first, with the gap to the personal best.
    recent = career["recent"]
    assert [item["id"] for item in recent] == [other_track, other_car, second, first]
    by_id = {item["id"]: item for item in recent}
    assert by_id[first]["best_lap_ms"] == 60500
    assert by_id[first]["pb_ms"] == 59800
    assert by_id[first]["delta_to_pb_ms"] == 700
    assert by_id[second]["delta_to_pb_ms"] == 0
    assert by_id[other_car]["delta_to_pb_ms"] == 0
    assert by_id[first]["lap_count"] == 3
    assert by_id[first]["valid_count"] == 3
    assert by_id[first]["stddev_ms"] is not None
    assert by_id[first]["average_ms"] is not None


def test_career_handles_empty_old_and_empty_lap_sessions(tmp_path) -> None:
    store = SessionStore(tmp_path)
    empty = build_career(store)
    assert empty["totals"]["sessions"] == 0
    assert empty["totals"]["laps"] == 0
    assert empty["totals"]["driving_time_ms"] == 0
    assert empty["totals"]["distance_km"] == 0.0
    assert empty["totals"]["fastest_lap"] is None
    assert empty["personal_bests"] == []
    assert empty["recent"] == []
    assert empty["cars"] == []
    assert empty["tracks"] == []

    old = make_old_session()
    store.save(old)
    # A newer session without any completed lap must not break the career view.
    blank = store.start_session(
        track="Old Circuit",
        car="Old GT3",
        car_class="GT3",
        session_type="practice",
        conditions={},
    )
    blank["started_at"] = "2026-12-05T10:00:00+00:00"
    store.save(blank)

    career = build_career(store)
    totals = career["totals"]
    assert totals["sessions"] == 2
    assert totals["laps"] == 2
    assert totals["valid_laps"] == 2
    assert totals["driving_time_ms"] == 121500
    assert totals["distance_km"] > 5.9
    assert totals["fastest_lap"]["lap_time_ms"] == 60000
    assert len(career["personal_bests"]) == 1
    pb = career["personal_bests"][0]
    assert pb["best_lap_ms"] == 60000
    assert pb["sessions"] == 2
    assert pb["lap_count"] == 2
    assert pb["form"] == [{"session_id": old["id"], "started_at": old["started_at"], "best_lap_ms": 60000, "lap_count": 2}]
    recent = career["recent"]
    assert recent[0]["id"] == blank["id"]
    assert recent[0]["best_lap_ms"] is None
    assert recent[0]["delta_to_pb_ms"] is None
    assert recent[1]["id"] == old["id"]
    assert recent[1]["delta_to_pb_ms"] == 0


def test_career_skips_a_missing_session_file(tmp_path) -> None:
    store = SessionStore(tmp_path)
    session_id = record(store, [60.0])
    (store.dir / f"{session_id}.json").unlink()
    career = build_career(store)
    assert career["totals"]["sessions"] == 0
    assert career["totals"]["skipped"] == 1
    assert career["recent"] == []


def test_career_api_and_plugin_list(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(reader_module, "LMUSharedMemory", no_memory)
    store, session = store_session(tmp_path)
    config = Config(data_dir=tmp_path, require_token=True, discovery=False)
    app = create_app(config)
    with TestClient(app) as client:
        config.ensure()
        headers = {"X-Bridge-Token": config.token}
        assert client.get("/api/career").status_code == 401
        response = client.get("/api/career", headers=headers)
        assert response.status_code == 200
        body = response.json()
        assert body["totals"]["sessions"] == 1
        assert body["totals"]["laps"] == 3
        assert body["recent"][0]["id"] == session["id"]
        assert body["personal_bests"][0]["track"] == "Test Circuit"
        assert body["personal_bests"][0]["best_lap_ms"] == 60500

        plugins = client.get("/api/plugins", headers=headers).json()
        assert [item["id"] for item in plugins] == [
            "live",
            "strategy",
            "laps",
            "telemetry",
            "debrief",
            "career",
            "export",
        ]
        assert [item["group"] for item in plugins] == [
            "drive",
            "drive",
            "analysis",
            "analysis",
            "analysis",
            "analysis",
            "data",
        ]
        assert plugins[-1]["title"] == "Session"
        debrief = client.get(f"/api/debrief/session/{session['id']}", headers=headers)
        assert debrief.status_code == 200
        assert debrief.json()["available"] is True
        assert client.get("/api/debrief/session/missing", headers=headers).status_code == 404
        _ = store
