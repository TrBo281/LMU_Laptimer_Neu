"""Demo runs use their own data folder and never mix with real sessions."""

from __future__ import annotations

import time

from fastapi.testclient import TestClient

from lmu_bridge.api import create_app
from lmu_bridge.config import Config


def test_demo_storage_dir_is_a_subfolder(tmp_path) -> None:
    real = Config(data_dir=tmp_path, discovery=False, demo=False)
    demo = Config(data_dir=tmp_path, discovery=False, demo=True)
    assert real.storage_dir == tmp_path
    assert demo.storage_dir == tmp_path / "demo"


def test_demo_session_does_not_touch_real_sessions_folder(tmp_path) -> None:
    config = Config(data_dir=tmp_path, require_token=False, discovery=False, demo=True)
    app = create_app(config)
    with TestClient(app) as client:
        deadline = time.monotonic() + 5.0
        index = tmp_path / "demo" / "sessions" / "index.json"
        while not index.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert index.exists()
        assert (tmp_path / "demo" / "bridge_token.txt").exists()
        assert not (tmp_path / "sessions").exists()

        sessions = client.get("/api/sessions").json()
        assert len(sessions) == 1
        assert sessions[0]["track"] == "Demo Circuit"
