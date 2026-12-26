"""Tests for the minimal bridge API: health, pairing page and token test."""

from __future__ import annotations

from fastapi.testclient import TestClient

from lmu_bridge import reader as reader_module
from lmu_bridge.api import create_app
from lmu_bridge.config import Config
from lmu_bridge.lmu.shmem import SharedMemoryUnavailable


def make_config(tmp_path, require_token: bool = True) -> Config:
    return Config(
        data_dir=tmp_path,
        require_token=require_token,
        discovery=False,
    )


def no_memory():
    raise SharedMemoryUnavailable("test")


def test_health_reports_reader_state(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(reader_module, "LMUSharedMemory", no_memory)
    app = create_app(make_config(tmp_path))
    with TestClient(app) as client:
        response = client.get("/health")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ok"
        assert body["source"] == "shmem"
        assert body["connected"] is False
        assert body["frames_received"] == 0
        assert "test" in body["error"]


def test_status_needs_token(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(reader_module, "LMUSharedMemory", no_memory)
    config = make_config(tmp_path)
    app = create_app(config)
    with TestClient(app) as client:
        config.ensure()
        # TestClient uses a non-loopback client address, so the token is required.
        assert client.get("/api/status").status_code == 401
        assert client.get("/api/status", headers={"X-Bridge-Token": "wrong"}).status_code == 401
        ok = client.get("/api/status", headers={"X-Bridge-Token": config.token})
        assert ok.status_code == 200
        assert ok.json()["ok"] is True
        query = client.get(f"/api/status?token={config.token}")
        assert query.status_code == 200


def test_pair_page_only_on_loopback(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(reader_module, "LMUSharedMemory", no_memory)
    config = make_config(tmp_path)
    app = create_app(config)
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        config.ensure()
        page = client.get("/pair")
        assert page.status_code == 200
        assert config.token in page.text
        assert config.base_url in page.text
    with TestClient(app) as client:
        assert client.get("/pair").status_code == 403
