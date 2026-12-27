"""Tests for the new features: live view, track map data, tyres, strategy."""

from __future__ import annotations

import time
from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from lmu_bridge import folder_picker
from lmu_bridge import reader as reader_module
from lmu_bridge.api import create_app
from lmu_bridge.config import Config
from lmu_bridge.demo import _Driver
from lmu_bridge.excel import AutoExporter, build_workbook
from lmu_bridge.lmu.shmem import SharedMemoryUnavailable
from lmu_bridge.recorder import Recorder
from lmu_bridge.strategy import build_strategy, fuel_summary, tyre_forecast, tyre_summary
from lmu_bridge.store import SessionStore

from builders import drive_laps, make_frame, make_lap, make_old_session, store_session


def no_memory():
    raise SharedMemoryUnavailable("test")


class FakeSharedMemory:
    def __init__(self) -> None:
        frame = make_frame(
            et=12.0,
            lap_number=2,
            lap_dist=500.0,
            speed_kmh=210.0,
            position=3,
            num_vehicles=8,
            gap_ahead_s=0.8,
            gap_behind_s=1.2,
            session_time_remaining_s=754.0,
            fuel_l=40.0,
            fuel_capacity_l=70.0,
            virtual_energy=0.7,
            tyres=[
                __import__("lmu_bridge.models", fromlist=["TyreFrame"]).TyreFrame(
                    temp_left_c=80.0, temp_center_c=90.0, temp_right_c=85.0,
                    pressure_kpa=170.0, wear_raw=0.2, brake_temp_c=300.0, compound="medium",
                )
                for _ in range(4)
            ],
            timing=[
                __import__("lmu_bridge.models", fromlist=["TimingEntry"]).TimingEntry(
                    position=1, name="Leader", car_class="GT3", laps=5, best_lap_s=80.0, gap_s=0.0
                ),
                __import__("lmu_bridge.models", fromlist=["TimingEntry"]).TimingEntry(
                    position=3, name="You", car_class="GT3", laps=5, best_lap_s=81.0, gap_s=4.2, is_player=True
                ),
            ],
        )
        self.frame = frame

    def read_frame(self):
        return self.frame

    def close(self) -> None:
        pass


def test_live_endpoint_disconnected(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(reader_module, "LMUSharedMemory", no_memory)
    config = Config(data_dir=tmp_path, require_token=False, discovery=False)
    with TestClient(create_app(config)) as client:
        body = client.get("/api/live").json()
        assert body["connected"] is False
        assert body["error"]


def test_live_endpoint_returns_current_frame(tmp_path, monkeypatch) -> None:
    fake = FakeSharedMemory()
    monkeypatch.setattr(reader_module, "LMUSharedMemory", lambda: fake)
    config = Config(data_dir=tmp_path, require_token=False, discovery=False)
    with TestClient(create_app(config)) as client:
        deadline = time.monotonic() + 3.0
        body = client.get("/api/live").json()
        while not body.get("connected") and time.monotonic() < deadline:
            time.sleep(0.02)
            body = client.get("/api/live").json()
        assert body["connected"] is True
        assert body["track"] == "Test Circuit"
        assert body["car"] == "Test GT3"
        assert body["position"] == 3
        assert body["num_vehicles"] == 8
        assert body["gap_ahead_s"] == 0.8
        assert body["gap_behind_s"] == 1.2
        assert body["session_time_remaining_s"] == 754.0
        assert body["lap_number"] == 3  # frame lap counter + 1
        assert body["speed_kmh"] == 210.0
        assert body["fuel_l"] == 40.0
        assert len(body["tyres"]) == 4
        assert body["tyres"][0]["temp_center_c"] == 90.0
        assert body["tyres"][0]["compound"] == "medium"
        assert len(body["timing"]) == 2
        assert body["timing"][1]["is_player"] is True


def test_recorder_stores_tyres_position_and_session_meta(tmp_path) -> None:
    store = SessionStore(tmp_path)
    recorder = Recorder(store)
    driver = _Driver()
    for _ in range(int(150 / 0.02)):
        recorder.ingest(driver.next_frame(0.02))

    session = store.load(store.list_sessions()[0]["id"])
    assert session is not None
    assert session["fuel_capacity_l"] == 70.0
    assert session["track_length_m"] == 4320.0
    assert len(session["laps"]) >= 2
    lap = session["laps"][0]
    assert len(lap["tyres"]) > 30
    assert len(lap["tyres"][0]["wheels"]) == 4
    assert lap["tyres"][0]["wheels"][0]["compound"] == "medium"
    assert max(lap["samples"]["pos_x"]) > 50.0
    assert min(lap["samples"]["pos_z"]) < -50.0
    assert lap["fuel_start_l"] > lap["fuel_end_l"]
    assert lap["tyres"][-1]["wheels"][0]["wear"] > lap["tyres"][0]["wheels"][0]["wear"]

    rows = tyre_summary(session)
    assert len(rows) == len(session["laps"])
    assert len(rows[0]["wheels"]) == 4
    assert rows[0]["wheels"][0]["brake_temp_max_c"] > rows[0]["wheels"][0]["brake_temp_avg_c"]
    assert rows[0]["wheels"][0]["wear_delta_pct"] > 0

    forecast = build_strategy(session)["tyre_forecast"]
    assert forecast["has_data"] is True
    assert forecast["compound"] == "medium"
    assert forecast["limit_pct"] == 80.0
    assert forecast["wear_now_pct"] > 0
    assert forecast["wear_per_lap_pct"] > 0
    assert forecast["laps_left"] > 0
    assert forecast["wear_now_pct"] < forecast["limit_pct"]


def test_tyre_forecast_projects_wear_and_handles_edge_cases() -> None:
    def tyre_snapshots(start: float, end: float) -> list[dict]:
        wheel = {
            "temp_left_c": 80.0,
            "temp_center_c": 90.0,
            "temp_right_c": 85.0,
            "pressure_kpa": 170.0,
            "brake_temp_c": 320.0,
            "compound": "soft",
        }
        first = {**wheel, "wear": start}
        last = {**wheel, "wear": end}
        return [
            {"t": 0.0, "dist": 0.0, "wheels": [first, first, first, first]},
            {"t": 30.0, "dist": 1500.0, "wheels": [last, last, last, last]},
        ]

    laps = [
        {"id": "l1", "lap_number": 1, "valid": True, "lap_time_ms": 60000, "tyres": tyre_snapshots(0.10, 0.12)},
        {"id": "l2", "lap_number": 2, "valid": True, "lap_time_ms": 60000, "tyres": tyre_snapshots(0.12, 0.15)},
    ]
    forecast = tyre_forecast({"laps": laps})
    assert forecast["has_data"] is True
    assert forecast["wear_now_pct"] == 15.0
    assert forecast["wear_per_lap_pct"] == 2.5  # mean of 2 % and 3 %
    assert forecast["laps_left"] == 26.0  # (80 - 15) / 2.5
    assert forecast["compound"] == "soft"

    constant = tyre_forecast(
        {"laps": [{"id": "l1", "lap_number": 1, "valid": True, "lap_time_ms": 60000, "tyres": tyre_snapshots(0.20, 0.20)}]}
    )
    assert constant["has_data"] is True
    assert constant["wear_now_pct"] == 20.0
    assert constant["wear_per_lap_pct"] is None
    assert constant["laps_left"] is None

    worn = tyre_forecast(
        {"laps": [{"id": "l1", "lap_number": 1, "valid": True, "lap_time_ms": 60000, "tyres": tyre_snapshots(0.85, 0.86)}]}
    )
    assert worn["laps_left"] == 0.0

    assert tyre_forecast({"laps": []}) == {
        "has_data": False,
        "wear_now_pct": None,
        "wear_per_lap_pct": None,
        "laps_left": None,
        "limit_pct": 80.0,
        "compound": "",
    }


def test_fuel_summary_from_laps() -> None:
    laps = [
        make_lap(lap_time=60.0, lap_number=1),
        make_lap(lap_time=61.0, lap_number=2),
    ]
    # make_lap uses 2.5 l fuel over a lap (fuel 40 -> 37.5)
    session = {"fuel_capacity_l": 70.0, "laps": laps}
    summary = fuel_summary(session)
    assert summary["capacity_l"] == 70.0
    assert summary["capacity_known"] is True
    assert summary["remaining_known"] is True
    assert abs(summary["avg_l"] - 2.5) < 0.01
    assert len(summary["per_lap_l"]) == 2
    assert abs(summary["remaining_l"] - 37.5) < 0.01
    assert abs(summary["laps_left"] - 15.0) < 0.1
    assert summary["ve_avg"] is not None
    assert summary["ve_remaining"] is not None


def test_strategy_and_live_plugins_in_api(tmp_path, monkeypatch) -> None:
    store, session = store_session(tmp_path)
    config = Config(data_dir=tmp_path, require_token=False, discovery=False)
    app = create_app(config)
    with TestClient(app) as client:
        result = client.get(f"/api/strategy/session/{session['id']}")
        assert result.status_code == 200
        body = result.json()
        assert abs(body["fuel"]["avg_l"] - 2.5) < 0.01
        assert body["fuel"]["capacity_l"] == 70.0
        assert body["optimal_temp_c"] == [75.0, 105.0]
        assert body["tyres"] == []
        assert body["tyre_forecast"]["has_data"] is False
        assert client.get("/api/strategy/session/missing").status_code == 404
        assert client.get("/api/live").status_code == 200


def test_compare_result_contains_track_map_positions(tmp_path, monkeypatch) -> None:
    store, session = store_session(tmp_path)
    config = Config(data_dir=tmp_path, require_token=False, discovery=False)
    app = create_app(config)
    with TestClient(app) as client:
        best = client.get(f"/api/laps/evaluation?session={session['id']}").json()["best_lap_id"]
        compare = client.get(
            f"/api/telemetry/compare?session={session['id']}&ref={best}",
            headers={"X-Bridge-Token": ""},
        )
        assert compare.status_code == 200
        body = compare.json()
        for side in ("ref_channels", "target_channels"):
            assert "pos_x" in body[side]
            assert len(body[side]["pos_x"]) == len(body["distance_m"])
            assert len(body[side]["pos_z"]) == len(body["distance_m"])


def test_old_session_without_tyres_positions_and_capacity(tmp_path) -> None:
    session = make_old_session()
    store = SessionStore(tmp_path)
    store.save(session)
    config = Config(data_dir=tmp_path, require_token=False, discovery=False)
    app = create_app(config)
    with TestClient(app) as client:
        sessions = client.get("/api/sessions")
        assert sessions.status_code == 200
        assert sessions.json()[0]["id"] == session["id"]

        detail = client.get(f"/api/sessions/{session['id']}")
        assert detail.status_code == 200
        body = detail.json()
        assert body["has_tyres"] is False
        assert body["has_positions"] is False
        assert len(body["laps"]) == 2
        assert "tyres" not in body["laps"][0]
        assert "samples" not in body["laps"][0]

        evaluation = client.get(f"/api/laps/evaluation?session={session['id']}")
        assert evaluation.status_code == 200
        ev = evaluation.json()
        assert ev["best_lap_ms"] == 60000
        assert ev["valid_count"] == 2

        ref, target = ev["laps"][0]["id"], ev["laps"][1]["id"]
        compare = client.get(
            f"/api/telemetry/compare?session={session['id']}&ref={ref}&lap={target}"
        )
        assert compare.status_code == 200
        cmp = compare.json()
        grid_len = len(cmp["distance_m"])
        assert grid_len > 100
        for side in ("ref_channels", "target_channels"):
            assert len(cmp[side]["pos_x"]) == grid_len
            assert all(value is None for value in cmp[side]["pos_x"])
            assert all(value is None for value in cmp[side]["pos_z"])
            assert any(value is not None for value in cmp[side]["speed_kmh"])
        assert len(cmp["segments"]) == 20
        assert len(cmp["braking_zones"]) >= 1

        strategy = client.get(f"/api/strategy/session/{session['id']}")
        assert strategy.status_code == 200
        strat = strategy.json()
        assert strat["tyres"] == []
        assert strat["tyre_forecast"]["has_data"] is False
        assert strat["fuel"]["capacity_known"] is False
        assert strat["fuel"]["capacity_l"] == 70.0
        assert strat["fuel"]["remaining_known"] is False
        assert strat["fuel"]["remaining_l"] is None
        assert strat["fuel"]["laps_left"] is None
        assert abs(strat["fuel"]["avg_l"] - 2.5) < 0.01

        export = client.get(f"/api/excel/session/{session['id']}")
        assert export.status_code == 200
        wb = load_workbook(BytesIO(export.content))
        assert wb.sheetnames == ["Old GT3"]


def test_track_workbook_merges_sessions_and_cars(tmp_path) -> None:
    first = make_old_session()
    store = SessionStore(tmp_path)
    store.save(first)
    second = make_old_session()
    second["id"] = "20261202-100000-new2"
    second["started_at"] = "2026-12-02T10:00:00+00:00"
    second["car"] = "Second Car"
    second["conditions"] = {
        "air_temp_c": 15.0,
        "track_temp_c": 18.0,
        "rain": 0.6,
        "wetness": 0.45,
        "grip": 71,
    }
    store.save(second)
    config = Config(data_dir=tmp_path, require_token=False, discovery=False)
    with TestClient(create_app(config)) as client:
        response = client.get(f"/api/excel/session/{first['id']}")
        assert response.status_code == 200
        assert response.headers["content-disposition"] == 'attachment; filename="LMU_Old_Circuit.xlsx"'
        path = tmp_path / "excel" / "LMU_Old_Circuit.xlsx"
        assert path.exists()

        wb = load_workbook(BytesIO(response.content))
        assert wb.sheetnames == ["Old GT3", "Second Car"]
        ws = wb["Old GT3"]
        headers = [ws.cell(row=1, column=col).value for col in range(1, 21)]
        grip_col = headers.index("Grip") + 1
        wet_col = headers.index("Nässe") + 1
        date_col = headers.index("Datum") + 1
        assert ws.max_row == 3
        assert ws.auto_filter.ref == "A1:T3"
        assert [ws.cell(row=row, column=grip_col).value for row in (2, 3)] == [97, 97]
        assert [ws.cell(row=row, column=wet_col).value for row in (2, 3)] == [0.0, 0.0]
        assert ws.cell(row=2, column=date_col).value is not None
        second_ws = wb["Second Car"]
        assert second_ws.max_row == 3
        assert second_ws.cell(row=2, column=grip_col).value == 71
        assert second_ws.cell(row=2, column=wet_col).value == 0.45

        # Exporting again does not duplicate laps.
        again = client.get(f"/api/excel/session/{second['id']}")
        wb_again = load_workbook(BytesIO(again.content))
        assert wb_again.sheetnames == ["Old GT3", "Second Car"]
        assert wb_again["Old GT3"].max_row == 3
        assert wb_again["Second Car"].max_row == 3

        # A new session on the same track is appended to the same file.
        third = make_old_session()
        third["id"] = "20261203-100000-late"
        third["started_at"] = "2026-12-03T10:00:00+00:00"
        third["laps"] = [third["laps"][0]]
        client.app.state.store.save(third)
        response = client.get(f"/api/excel/session/{third['id']}")
        assert response.status_code == 200
        wb_new = load_workbook(BytesIO(response.content))
        assert wb_new.sheetnames == ["Old GT3", "Second Car"]
        assert wb_new["Old GT3"].max_row == 4
        assert wb_new["Second Car"].max_row == 3
        # The stored file holds the same merged state.
        stored = load_workbook(path)
        assert stored["Old GT3"].max_row == 4


def test_auto_export_writes_each_lap_and_supports_chosen_folder(tmp_path, monkeypatch) -> None:
    store = SessionStore(tmp_path)
    exporter = AutoExporter(store)
    store.add_listener(exporter.handle_save)
    recorder = Recorder(store)
    drive_laps(recorder, [61.0, 60.0])
    recorder.finish()
    session_id = store.list_sessions()[0]["id"]
    default_path = tmp_path / "excel" / "LMU_Test_Circuit.xlsx"
    assert default_path.exists()
    wb = load_workbook(default_path)
    assert wb.sheetnames == ["Test GT3"]
    assert wb["Test GT3"].max_row == 3

    chosen = tmp_path / "Mein Excel"
    monkeypatch.setattr(folder_picker, "choose_folder", lambda initial: str(chosen))
    config = Config(data_dir=tmp_path, require_token=False, discovery=False)
    with TestClient(create_app(config)) as client:
        before = client.get("/api/excel/settings").json()
        assert before["folder"] == str(tmp_path / "excel")
        assert before["is_default"] is True

        response = client.post(f"/api/excel/folder/choose?session={session_id}")
        assert response.status_code == 200
        body = response.json()
        assert body["cancelled"] is False
        assert body["folder"] == str(chosen)
        assert (chosen / "LMU_Test_Circuit.xlsx").exists()
        after = client.get("/api/excel/settings").json()
        assert after["folder"] == str(chosen)
        assert after["is_default"] is False

        # A new car on the same track writes into the chosen folder at once.
        recorder2 = Recorder(client.app.state.store)
        drive_laps(recorder2, [59.0], car="Zweites Auto")
        recorder2.finish()
        wb_chosen = load_workbook(chosen / "LMU_Test_Circuit.xlsx")
        assert wb_chosen.sheetnames == ["Test GT3", "Zweites Auto"]
        assert wb_chosen["Zweites Auto"].max_row == 2

        # Cancel keeps the folder.
        monkeypatch.setattr(folder_picker, "choose_folder", lambda initial: "")
        cancelled = client.post(f"/api/excel/folder/choose?session={session_id}")
        assert cancelled.status_code == 200
        assert cancelled.json() == {"folder": str(chosen), "cancelled": True}
        assert client.get("/api/excel/settings").json()["folder"] == str(chosen)

    # The chosen folder survives a bridge restart.
    with TestClient(create_app(config)) as client:
        assert client.get("/api/excel/settings").json()["folder"] == str(chosen)


def test_excel_settings_reports_last_write_success_and_failure(tmp_path, monkeypatch) -> None:
    import lmu_bridge.excel as excel_module

    store = SessionStore(tmp_path)
    exporter = AutoExporter(store)
    store.add_listener(exporter.handle_save)
    recorder = Recorder(store)
    drive_laps(recorder, [61.0])
    recorder.finish()
    config = Config(data_dir=tmp_path, require_token=False, discovery=False)
    with TestClient(create_app(config)) as client:
        status = client.get("/api/excel/settings").json()["last_write"]
        assert status["ok"] is True
        assert status["track"] == "Test Circuit"
        assert status["path"].endswith("LMU_Test_Circuit.xlsx")
        assert status["error"] == ""
        assert status["time"]

        def locked(path, sessions):
            raise PermissionError(13, "Permission denied", str(path))

        with monkeypatch.context() as patch:
            patch.setattr(excel_module, "update_track_file", locked)
            recorder2 = Recorder(client.app.state.store)
            drive_laps(recorder2, [60.0], car="Zweites Auto")
            recorder2.finish()
            failed = client.get("/api/excel/settings").json()["last_write"]
            assert failed["ok"] is False
            assert "Excel" in failed["error"]
            assert failed["path"].endswith("LMU_Test_Circuit.xlsx")

        recorder3 = Recorder(client.app.state.store)
        drive_laps(recorder3, [59.0], car="Drittes Auto")
        recorder3.finish()
        recovered = client.get("/api/excel/settings").json()["last_write"]
        assert recovered["ok"] is True
        assert recovered["error"] == ""
        wb = load_workbook(tmp_path / "excel" / "LMU_Test_Circuit.xlsx")
        assert "Drittes Auto" in wb.sheetnames


def test_workbook_escapes_invalid_sheet_names() -> None:
    session = make_old_session()
    session["car"] = "GT3 [Team/A] " + "X" * 40
    content = build_workbook([session])
    wb = load_workbook(BytesIO(content))
    assert len(wb.sheetnames) == 1
    title = wb.sheetnames[0]
    assert len(title) <= 31
    assert not any(char in title for char in "[]:*?/\\")
    assert wb[title].max_row == 3
