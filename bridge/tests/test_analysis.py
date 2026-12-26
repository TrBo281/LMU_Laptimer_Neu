"""Tests for lap evaluation, telemetry comparison and the Excel export."""

from __future__ import annotations

from io import BytesIO

from openpyxl import load_workbook

from lmu_bridge.analysis import compare_laps, pick_laps
from lmu_bridge.excel import VISIBLE_HEADERS, build_workbook, export_filename

from builders import make_lap


def make_session() -> dict:
    laps = [
        make_lap(lap_time=60.0, lap_number=1),
        make_lap(lap_time=62.0, lap_number=2, brake_shift=-30.0),
    ]
    return {
        "id": "20261220-120000-abcd",
        "started_at": "2026-12-20T12:00:00+00:00",
        "ended_at": "2026-12-20T12:05:00+00:00",
        "track": "Test Circuit",
        "car": "Test GT3",
        "car_class": "GT3",
        "session_type": "practice",
        "conditions": {"air_temp_c": 20.0, "track_temp_c": 26.0, "rain": 0.0, "wetness": 0.0, "grip": 98},
        "laps": laps,
        "events": [],
    }


def test_compare_laps_returns_channels_delta_segments_and_braking_zones() -> None:
    session = make_session()
    ref, target = pick_laps(session)
    assert ref["lap_number"] == 1
    assert target["lap_number"] == 2

    result = compare_laps(ref, target)
    assert len(result["distance_m"]) == len(result["delta_s"])
    assert len(result["distance_m"]) > 100
    for channel in ("speed_kmh", "throttle", "brake", "steer", "gear"):
        assert len(result["ref_channels"][channel]) == len(result["distance_m"])
        assert len(result["target_channels"][channel]) == len(result["distance_m"])
    assert result["total_delta_s"] == 2.0
    assert result["delta_s"][-1] > 1.5  # target lap is slower by the end
    assert len(result["segments"]) == 20
    assert sum(segment["delta_s"] for segment in result["segments"]) > 1.5

    # One braking zone around 900 m is detected, target brakes 30 m earlier.
    assert len(result["braking_zones"]) == 1
    zone = result["braking_zones"][0]
    assert zone["ref_brake_point_m"] is not None
    assert zone["target_brake_point_m"] is not None
    assert zone["brake_point_diff_m"] < -10
    assert zone["ref_min_speed_kmh"] == 110.0

    # Throttle and brake are present for the graphs.
    assert max(v for v in result["target_channels"]["brake"] if v is not None) > 0.5
    assert max(v for v in result["target_channels"]["throttle"] if v is not None) > 0.5


def test_pick_laps_honours_requested_ids() -> None:
    session = make_session()
    first = session["laps"][0]["id"]
    second = session["laps"][1]["id"]
    ref, target = pick_laps(session, ref_id=second, lap_id=first)
    assert ref["id"] == second
    assert target["id"] == first

    ref, target = pick_laps(session, ref_id="", lap_id="missing")
    assert ref["id"] == first  # best lap


def test_workbook_has_one_sheet_per_car_with_laps_and_conditions() -> None:
    session = make_session()
    content = build_workbook([session])
    assert content[:2] == b"PK"

    wb = load_workbook(BytesIO(content))
    assert wb.sheetnames == ["Test GT3"]

    ws = wb["Test GT3"]
    headers = header_row(ws)
    assert headers[: len(VISIBLE_HEADERS)] == VISIBLE_HEADERS
    assert headers[-3:] == ["Session-ID", "Runden-ID", "Auto"]
    assert ws["A2"].value == 1
    assert ws["C2"].value == "Training"
    assert ws["D2"].value == "1:00.000"
    assert ws["D3"].value == "1:02.000"
    assert ws["E2"].value == 60.0
    assert ws["F3"].value == 2.0
    assert ws["J2"].value == "Ja"
    assert ws["P2"].value == 98
    assert ws["Q2"].value == 0.0
    assert ws["B2"].value is not None
    assert ws["B2"].number_format == "yyyy-mm-dd hh:mm"
    assert ws.auto_filter.ref == "A1:T3"
    assert ws.column_dimensions["U"].hidden is True
    assert ws.column_dimensions["V"].hidden is True
    assert ws.column_dimensions["W"].hidden is True

    assert export_filename(session) == "LMU_Test_Circuit.xlsx"


def header_row(ws) -> list[str]:
    return [ws.cell(row=1, column=col).value for col in range(1, ws.max_column + 1)]
