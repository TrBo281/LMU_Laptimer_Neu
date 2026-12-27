"""Tests for the session debrief: losses, tips, sector matrix and report."""

from __future__ import annotations

import math

from fastapi.testclient import TestClient

from lmu_bridge import reader as reader_module
from lmu_bridge.api import create_app
from lmu_bridge.config import Config
from lmu_bridge.debrief import _sector_matrix, build_debrief, consistency_grade
from lmu_bridge.laps import build_lap
from lmu_bridge.lmu.shmem import SharedMemoryUnavailable
from lmu_bridge.recorder import Recorder

from builders import LAP_LENGTH_M, drive_laps, make_old_session, make_samples


def no_memory():
    raise SharedMemoryUnavailable("test")


def make_timed_lap(
    lap_time: float,
    lap_number: int,
    *,
    loss_m: float = 0.0,
    loss_s: float = 0.0,
    brake_shift: float = 0.0,
    with_positions: bool = True,
) -> dict:
    """Lap that loses ``loss_s`` seconds inside the section around ``loss_m``."""
    samples = make_samples(lap_time=lap_time - loss_s, brake_shift=brake_shift)
    for sample in samples:
        if loss_m and sample.dist >= loss_m:
            sample.et += loss_s
        if with_positions:
            angle = 2.0 * math.pi * sample.dist / LAP_LENGTH_M
            sample.pos_x = 500.0 * math.sin(angle)
            sample.pos_z = 250.0 * math.cos(angle)
    return build_lap(
        samples,
        lap_number=lap_number,
        lap_time_s=lap_time,
        sector1_s=lap_time / 3.0,
        sector2_s=2.0 * lap_time / 3.0,
        started_at="2026-12-20T12:00:00+00:00",
    )


def make_session(laps: list[dict], **overrides) -> dict:
    session = {
        "id": "20261220-120000-debr",
        "started_at": "2026-12-20T12:00:00+00:00",
        "ended_at": "2026-12-20T12:30:00+00:00",
        "track": "Test Circuit",
        "car": "Test GT3",
        "car_class": "GT3",
        "session_type": "practice",
        "conditions": {},
        "fuel_capacity_l": 70.0,
        "track_length_m": LAP_LENGTH_M,
        "laps": laps,
        "events": [],
    }
    session.update(overrides)
    return session


def test_debrief_ranks_losses_and_names_the_tip() -> None:
    best = make_timed_lap(60.0, 1)
    # Loses 0.8 s in section 7 (900-1050 m) and brakes 60 m earlier there.
    early_brake = make_timed_lap(60.8, 2, loss_m=960.0, loss_s=0.8, brake_shift=-60.0)
    # Loses 1.4 s in section 13 (1800-1950 m) with the same braking points.
    late_loss = make_timed_lap(61.4, 3, loss_m=1860.0, loss_s=1.4)
    result = build_debrief(make_session([best, early_brake, late_loss]))

    assert result["available"] is True
    assert result["best"]["lap_number"] == 1
    assert result["best"]["lap_time_ms"] == 60000
    summary = result["summary"]
    assert summary["lap_count"] == 3
    assert summary["valid_count"] == 3
    assert summary["best_lap_ms"] == 60000
    assert summary["potential_ms"] == 0
    assert summary["compared_laps"] == 2
    assert summary["clean"] is True
    assert summary["consistency"]["label"] == "Schwankend"
    assert summary["consistency"]["tone"] == "warn"
    assert summary["best_3lap_avg_ms"] == 60733
    assert summary["fuel_avg_l"] is not None and abs(summary["fuel_avg_l"] - 2.5) < 0.01
    assert summary["tyre"]["has_data"] is False
    assert abs(summary["distance_km"] - 9.0) < 0.05  # three laps of 3000 m

    segments = {segment["index"]: segment for segment in result["segments"]}
    assert len(segments) == 20
    worst = segments[13]
    assert worst["avg_loss_s"] == 0.7  # (0 + 1.4) / 2
    assert worst["max_loss_s"] == 1.4
    assert worst["tip_kind"] == "general"
    brake = segments[7]
    assert abs(brake["avg_loss_s"] - 0.4) < 0.01  # (0.8 + 0) / 2
    assert brake["losses"] == 1
    assert brake["lap_count"] == 2
    # About 60 m earlier than the best lap on one lap and equal on the other.
    assert -30.0 <= brake["brake_diff_m"] <= -25.0
    assert brake["tip_kind"] == "brake"
    assert "Später bremsen" in brake["tip"]
    assert "m früher gebremst" in brake["tip"]
    # The other sections stay near zero.
    assert abs(segments[1]["avg_loss_s"]) < 0.03
    assert result["top_losses"] == [13, 7]

    matrix = result["sector_matrix"]
    assert [sector["best_ms"] for sector in matrix["sectors"]] == [20000, 20000, 20000]
    assert [sector["best_lap"] for sector in matrix["sectors"]] == [1, 1, 1]
    lap_rows = {row["lap_number"]: row for row in matrix["laps"]}
    assert [cell["state"] for cell in lap_rows[1]["sectors"]] == ["best", "best", "best"]
    assert lap_rows[1]["is_best"] is True
    assert lap_rows[2]["sectors"][0]["delta_ms"] == 267  # 60.8 / 3 - 20.0
    assert lap_rows[2]["sectors"][0]["state"] == "loss"
    assert lap_rows[2]["delta_to_best_ms"] == 800
    assert lap_rows[3]["sectors"][0]["delta_ms"] == 467
    assert lap_rows[3]["sectors"][0]["state"] == "heavy"
    assert lap_rows[3]["delta_to_best_ms"] == 1400

    pace = result["pace"]
    assert [item["lap_number"] for item in pace] == [1, 2, 3]
    assert pace[0]["rolling3_ms"] is None
    assert pace[2]["rolling3_ms"] == 60733.3

    track_map = result["map"]
    assert track_map is not None
    assert len(track_map["x"]) == len(track_map["z"]) == len(track_map["distance_m"])
    assert len(track_map["x"]) > 100
    assert max(track_map["x"]) - min(track_map["x"]) > 100

    report = "\n".join(result["report"])
    assert "Bestzeit: 1:00.000 in Runde 1." in report
    assert "Abschnitt 13" in report and "Abschnitt 7" in report
    assert "Später bremsen" in report
    assert "Sektor-Bestzeiten: S1 0:20.000 (Runde 1)" in report
    assert "Keine Reifendaten aufgezeichnet." in report
    assert "Kraftstoff: Ø 2,50 l pro Runde." in report


def test_debrief_handles_a_single_lap_without_comparison() -> None:
    result = build_debrief(make_session([make_timed_lap(60.0, 1)]))
    assert result["available"] is True
    assert result["segments"] == []
    assert result["top_losses"] == []
    assert result["strength"] is None
    assert result["summary"]["compared_laps"] == 0
    assert result["summary"]["consistency"] is None
    assert result["summary"]["best_3lap_avg_ms"] is None
    assert result["map"] is not None
    assert any("Nur eine Runde mit Telemetrie" in line for line in result["report"])
    assert any("(1 gültige Runde)" in line for line in result["report"])
    assert not any("Konstanz" in line for line in result["report"])


def test_debrief_marks_an_average_strength() -> None:
    best = make_timed_lap(60.0, 1)

    def gain_lap(lap_number: int) -> dict:
        # Both slower laps gain 0.3 s inside section 5 (600-750 m).
        samples = make_samples(lap_time=60.2)
        for sample in samples:
            if sample.dist >= 660.0:
                sample.et -= 0.3
        return build_lap(
            samples,
            lap_number=lap_number,
            lap_time_s=60.2,
            sector1_s=60.2 / 3.0,
            sector2_s=2.0 * 60.2 / 3.0,
            started_at="2026-12-20T12:00:00+00:00",
        )

    result = build_debrief(make_session([best, gain_lap(2), gain_lap(3)]))
    segments = {segment["index"]: segment for segment in result["segments"]}
    assert segments[5]["avg_loss_s"] <= -0.02
    assert result["strength"] == 5
    assert result["top_losses"] == []
    assert any(line.startswith("Stärke: Abschnitt 5") for line in result["report"])
    assert any("Keine größeren Zeitverluste" in line for line in result["report"])


def test_sector_matrix_marks_best_near_loss_and_heavy() -> None:
    laps = [
        {"id": "a", "lap_number": 1, "lap_time_ms": 60000, "valid": True, "sector1_ms": 20000, "sector2_ms": 20000, "sector3_ms": 20000},
        {"id": "b", "lap_number": 2, "lap_time_ms": 60250, "valid": True, "sector1_ms": 20050, "sector2_ms": 20180, "sector3_ms": 20020},
        {"id": "c", "lap_number": 3, "lap_time_ms": 60500, "valid": False, "sector1_ms": None, "sector2_ms": 20400, "sector3_ms": 20100},
    ]
    matrix = _sector_matrix(laps, [laps[0], laps[1]], laps[0])
    assert [sector["best_ms"] for sector in matrix["sectors"]] == [20000, 20000, 20000]
    assert [sector["best_lap"] for sector in matrix["sectors"]] == [1, 1, 1]
    rows = {row["lap_number"]: row for row in matrix["laps"]}
    assert [cell["state"] for cell in rows[1]["sectors"]] == ["best", "best", "best"]
    assert [cell["state"] for cell in rows[2]["sectors"]] == ["near", "loss", "near"]
    assert [cell["state"] for cell in rows[3]["sectors"]] == ["none", "heavy", "near"]
    assert rows[2]["delta_to_best_ms"] == 250
    assert rows[3]["valid"] is False
    assert rows[3]["sectors"][0]["ms"] is None


def test_consistency_grade() -> None:
    assert consistency_grade(None, 60000) is None
    assert consistency_grade(100, 0) is None
    assert consistency_grade(200, 60000)["label"] == "Sehr konstant"
    assert consistency_grade(450, 60000)["label"] == "Konstant"
    assert consistency_grade(800, 60000)["label"] == "Schwankend"
    assert consistency_grade(1500, 60000)["label"] == "Unruhig"
    assert consistency_grade(200, 60000)["tone"] == "ok"
    assert consistency_grade(1500, 60000)["tone"] == "bad"


def test_debrief_works_for_old_session_without_positions() -> None:
    session = make_old_session()
    result = build_debrief(session)
    assert result["available"] is True
    assert result["summary"]["valid_count"] == 2
    assert result["map"] is None
    assert result["summary"]["tyre"]["has_data"] is False
    assert len(result["sector_matrix"]["laps"]) == 2
    # The slower lap is 1.5 s slower in every section.
    assert len(result["segments"]) == 20
    assert all(segment["avg_loss_s"] > 0 for segment in result["segments"])
    assert any("Keine Reifendaten aufgezeichnet." in line for line in result["report"])


def test_debrief_works_without_samples() -> None:
    session = make_session(
        [
            {
                "id": "plain-1",
                "lap_number": 1,
                "lap_time_ms": 60000,
                "valid": True,
                "sector1_ms": 20000,
                "sector2_ms": 20000,
                "sector3_ms": 20000,
                "invalid_reasons": [],
            }
        ]
    )
    result = build_debrief(session)
    assert result["available"] is True
    assert result["best"]["lap_time_ms"] == 60000
    assert result["segments"] == []
    assert result["map"] is None
    assert result["sector_matrix"]["sectors"][0]["best_ms"] == 20000
    assert any("Nur eine Runde mit Telemetrie" in line for line in result["report"])


def test_debrief_api_and_empty_session(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(reader_module, "LMUSharedMemory", no_memory)
    config = Config(data_dir=tmp_path, require_token=True, discovery=False)
    app = create_app(config)
    with TestClient(app) as client:
        config.ensure()
        headers = {"X-Bridge-Token": config.token}
        assert client.get("/api/debrief/session/missing").status_code == 401
        assert client.get("/api/debrief/session/missing", headers=headers).status_code == 404

        store = client.app.state.store
        empty_session = store.start_session(
            track="Test Circuit",
            car="Test GT3",
            car_class="GT3",
            session_type="practice",
            conditions={},
        )
        empty = client.get(f"/api/debrief/session/{empty_session['id']}", headers=headers)
        assert empty.status_code == 200
        assert empty.json()["available"] is False
        assert empty.json()["session"]["track"] == "Test Circuit"

        recorder = Recorder(store)
        drive_laps(recorder, [60.0, 61.5, 60.8])
        session_id = recorder.stats()["session_id"]
        recorder.finish()
        assert session_id
        response = client.get(f"/api/debrief/session/{session_id}", headers=headers)
        assert response.status_code == 200
        body = response.json()
        assert body["available"] is True
        assert body["summary"]["lap_count"] == 3
        assert len(body["segments"]) == 20
        # The recorder laps are uniformly slower, so no single section stands out.
        assert body["top_losses"] == []
        assert any("Keine größeren Zeitverluste" in line for line in body["report"])
        assert body["report"]
        assert body["pace"]


def test_debrief_ignores_a_uniformly_slower_lap() -> None:
    best = make_timed_lap(60.0, 1)
    result = build_debrief(make_session([best, make_timed_lap(61.0, 2), make_timed_lap(61.0, 3)]))
    segments = result["segments"]
    assert segments
    assert all(abs(segment["avg_loss_s"] - 0.05) < 0.01 for segment in segments)
    assert result["top_losses"] == []
    assert result["strength"] is None
    assert any("Keine größeren Zeitverluste" in line for line in result["report"])
    assert all(not line.startswith(("Abschnitt", "Stärke")) for line in result["report"])


def test_debrief_and_forecast_tolerate_broken_values() -> None:
    broken = make_session([])
    broken["laps"] = None
    assert build_debrief(broken)["available"] is False

    best = make_timed_lap(60.0, 1)
    bad = make_timed_lap(61.0, 2, loss_m=960.0, loss_s=1.0)
    bad["samples"]["speed_kmh"][10] = None
    bad["samples"]["brake"][12] = None
    bad["samples"]["throttle"][14] = None
    bad["samples"]["distance_m"][16] = None
    wheel = {
        "temp_left_c": 80.0,
        "temp_center_c": 90.0,
        "temp_right_c": 85.0,
        "pressure_kpa": 170.0,
        "brake_temp_c": 300.0,
        "compound": "medium",
        "wear": None,
    }
    bad["tyres"] = [
        {"t": 0.0, "dist": 0.0, "wheels": [wheel] * 4},
        {"t": 30.0, "dist": 1500.0, "wheels": [wheel] * 4},
    ]
    result = build_debrief(make_session([best, bad]))
    assert result["available"] is True
    assert result["summary"]["tyre"]["has_data"] is False
    assert result["report"]
