"""Tests for the dashboard pages, plugin registry and plugin APIs."""

from __future__ import annotations

from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from lmu_bridge import reader as reader_module
from lmu_bridge.api import create_app
from lmu_bridge.config import Config
from lmu_bridge.lmu.shmem import SharedMemoryUnavailable
from lmu_bridge.recorder import Recorder
from lmu_bridge.store import SessionStore

from builders import drive_laps, store_session


def no_memory():
    raise SharedMemoryUnavailable("test")


def make_client(tmp_path, monkeypatch):
    monkeypatch.setattr(reader_module, "LMUSharedMemory", no_memory)
    config = Config(data_dir=tmp_path, require_token=True, discovery=False)
    app = create_app(config)
    return config, TestClient(app)


def test_dashboard_and_plugins(tmp_path, monkeypatch) -> None:
    config, client = make_client(tmp_path, monkeypatch)
    with client:
        config.ensure()
        assert client.get("/dashboard").status_code == 401
        page = client.get(f"/dashboard?token={config.token}")
        assert page.status_code == 200
        assert "LMU Laptimer" in page.text
        assert "/static/app.js" in page.text

        assert client.get("/static/app.js").status_code == 200
        assert client.get("/static/style.css").status_code == 200
        for script in ("live", "strategy", "laps", "telemetry", "debrief", "career", "export"):
            assert client.get(f"/static/plugins/{script}.js").status_code == 200
        assert client.get("/static/plugins/coach.js").status_code == 404

        headers = {"X-Bridge-Token": config.token}
        plugins = client.get("/api/plugins", headers=headers)
        assert plugins.status_code == 200
        items = plugins.json()
        assert [item["id"] for item in items] == [
            "live",
            "strategy",
            "laps",
            "telemetry",
            "debrief",
            "career",
            "export",
        ]
        assert [item["group"] for item in items] == [
            "drive",
            "drive",
            "analysis",
            "analysis",
            "analysis",
            "analysis",
            "data",
        ]
        for item in items:
            assert item["title"]
            assert item["script"].startswith("plugins/")
        assert client.get("/api/plugins").status_code == 401

        redirect = client.get("/", follow_redirects=False)
        assert redirect.status_code == 307
        assert redirect.headers["location"] == "/dashboard"


def test_plugin_apis_use_recorded_session(tmp_path, monkeypatch) -> None:
    store, session = store_session(tmp_path)
    config, client = make_client(tmp_path, monkeypatch)
    with client:
        config.ensure()
        headers = {"X-Bridge-Token": config.token}

        sessions = client.get("/api/sessions", headers=headers)
        assert sessions.status_code == 200
        assert sessions.json()[0]["id"] == session["id"]

        detail = client.get(f"/api/sessions/{session['id']}", headers=headers)
        assert detail.status_code == 200
        body = detail.json()
        assert len(body["laps"]) == 3
        assert "samples" not in body["laps"][0]

        evaluation = client.get(f"/api/laps/evaluation?session={session['id']}", headers=headers)
        assert evaluation.status_code == 200
        ev = evaluation.json()
        assert ev["best_lap_ms"] == 60500
        assert len(ev["laps"]) == 3
        assert ev["laps"][0]["delta_to_best_ms"] is not None

        best_id = ev["best_lap_id"]
        slowest = max(ev["laps"], key=lambda lap: lap["lap_time_ms"])
        compare = client.get(
            f"/api/telemetry/compare?session={session['id']}&ref={best_id}&lap={slowest['id']}",
            headers=headers,
        )
        assert compare.status_code == 200
        cmp = compare.json()
        assert cmp["ref"]["id"] == best_id
        assert cmp["target"]["id"] == slowest["id"]
        assert len(cmp["distance_m"]) > 100
        assert len(cmp["segments"]) == 20
        assert cmp["delta_s"][-1] > 0

        export = client.get(f"/api/excel/session/{session['id']}", headers=headers)
        assert export.status_code == 200
        assert export.headers["content-type"].startswith(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        assert export.headers["content-disposition"] == 'attachment; filename="LMU_Test_Circuit.xlsx"'
        wb = load_workbook(BytesIO(export.content))
        assert wb.sheetnames == ["Test GT3"]
        ws = wb["Test GT3"]
        assert ws.max_row == 4
        headers_row = [ws.cell(row=1, column=col).value for col in range(1, 21)]
        assert headers_row[0] == "Runde"
        assert "Datum" in headers_row and "Grip" in headers_row and "Nässe" in headers_row
        assert ws.auto_filter.ref == "A1:T4"

        assert client.get("/api/sessions/missing", headers=headers).status_code == 404
        assert client.get("/api/telemetry/compare?session=missing", headers=headers).status_code == 404
        assert client.get("/api/excel/session/missing", headers=headers).status_code == 404
        assert client.get(f"/api/laps/evaluation?session={session['id']}").status_code == 401
        _ = store


def test_telemetry_bests_find_class_and_car_records(tmp_path, monkeypatch) -> None:
    store = SessionStore(tmp_path)
    recorder = Recorder(store)
    drive_laps(recorder, [63.0, 61.0], car="Car A", car_class="GT3")
    recorder.finish()
    recorder = Recorder(store)
    drive_laps(recorder, [70.0, 60.2], car="Car B", car_class="GT3")
    recorder.finish()
    recorder = Recorder(store)
    drive_laps(recorder, [59.0, 58.0], car="Car C", car_class="LMP2")
    recorder.finish()
    recorder = Recorder(store)
    drive_laps(recorder, [51.0, 50.0], track="Other Circuit", car="Car A", car_class="GT3")
    recorder.finish()
    own = next(
        item
        for item in store.list_sessions()
        if item["track"] == "Test Circuit" and item["car"] == "Car A"
    )
    config, client = make_client(tmp_path, monkeypatch)
    with client:
        config.ensure()
        headers = {"X-Bridge-Token": config.token}
        response = client.get(f"/api/telemetry/bests?session={own['id']}", headers=headers)
        assert response.status_code == 200
        bests = response.json()
        class_best = bests["class_best"]
        car_best = bests["car_best"]
        assert class_best["car"] == "Car B"
        assert class_best["lap_time_ms"] == 60200
        assert class_best["value"].startswith("class:")
        assert class_best["session_id"] != own["id"]
        assert car_best["car"] == "Car A"
        assert car_best["lap_time_ms"] == 61000
        assert car_best["session_id"] == own["id"]
        assert car_best["value"].startswith("car:")
        details = store.load(own["id"])
        assert details is not None
        own_second = next(lap for lap in details["laps"] if lap.get("lap_time_ms") == 63000)

        compare = client.get(
            f"/api/telemetry/compare?session={own['id']}&ref={class_best['value']}&lap={own_second['id']}",
            headers=headers,
        )
        assert compare.status_code == 200
        cmp = compare.json()
        assert cmp["ref"]["id"] == class_best["lap_id"]
        assert cmp["ref"]["session_id"] == class_best["session_id"]
        assert cmp["target"]["id"] == own_second["id"]
        assert cmp["target"]["session_id"] == own["id"]
        assert cmp["total_delta_s"] > 0

        as_target = client.get(
            f"/api/telemetry/compare?session={own['id']}&ref={car_best['value']}&lap={class_best['value']}",
            headers=headers,
        )
        assert as_target.status_code == 200
        cmp2 = as_target.json()
        assert cmp2["ref"]["session_id"] == own["id"]
        assert cmp2["target"]["session_id"] == class_best["session_id"]
        assert client.get(f"/api/telemetry/bests?session=missing", headers=headers).status_code == 404


def test_empty_session_endpoints(tmp_path, monkeypatch) -> None:
    config, client = make_client(tmp_path, monkeypatch)
    with client:
        config.ensure()
        headers = {"X-Bridge-Token": config.token}
        assert client.get("/api/sessions", headers=headers).json() == []
        empty = client.get("/api/laps/evaluation?session=nope", headers=headers)
        assert empty.status_code == 404
