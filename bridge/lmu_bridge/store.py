"""Session storage on disk.

Each session is one JSON file under ``<data_dir>/sessions``. A small
``index.json`` holds the summaries so the dashboard and the app do not need to
read the full telemetry for the session list.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class SessionStore:
    def __init__(self, data_dir: Path) -> None:
        self.dir = Path(data_dir) / "sessions"
        self.dir.mkdir(parents=True, exist_ok=True)
        self._index_file = self.dir / "index.json"
        self._lock = threading.RLock()
        self._index: dict[str, dict] = self._load_index()
        self._listeners: list[Callable[[dict], None]] = []

    def add_listener(self, callback: Callable[[dict], None]) -> None:
        """Call ``callback(session)`` after every saved session."""
        with self._lock:
            self._listeners.append(callback)

    # -- index -------------------------------------------------------------
    def _load_index(self) -> dict[str, dict]:
        if not self._index_file.exists():
            return {}
        try:
            data = json.loads(self._index_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _write_index(self) -> None:
        self._atomic_write(self._index_file, json.dumps(self._index, indent=1))

    @staticmethod
    def _atomic_write(path: Path, text: str) -> None:
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_text(text, encoding="utf-8")
        temp.replace(path)

    # -- sessions ----------------------------------------------------------
    def start_session(
        self,
        *,
        track: str,
        car: str,
        car_class: str,
        session_type: str,
        conditions: dict,
        fuel_capacity_l: float = 0.0,
        track_length_m: float = 0.0,
    ) -> dict:
        session_id = f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}"
        session = {
            "id": session_id,
            "started_at": _now_iso(),
            "ended_at": None,
            "track": track,
            "car": car,
            "car_class": car_class,
            "session_type": session_type,
            "conditions": conditions,
            "fuel_capacity_l": round(float(fuel_capacity_l), 2),
            "track_length_m": round(float(track_length_m), 1),
            "laps": [],
            "events": [],
        }
        with self._lock:
            self.save(session)
        return session

    def add_event(self, session: dict, time_s: float, kind: str, message: str) -> None:
        session.setdefault("events", []).append(
            {"time_s": round(max(time_s, 0.0), 1), "kind": kind, "message": message}
        )
        if len(session["events"]) > 200:
            del session["events"][:-200]

    def add_lap(self, session: dict, lap: dict) -> None:
        session.setdefault("laps", []).append(lap)
        self.save(session)

    def save(self, session: dict) -> None:
        summary = self._summary(session)
        with self._lock:
            self._index[session["id"]] = summary
            path = self.dir / f"{session['id']}.json"
            self._atomic_write(path, json.dumps(session, separators=(",", ":")))
            self._write_index()
            listeners = list(self._listeners)
        for callback in listeners:
            try:
                callback(session)
            except Exception:  # noqa: BLE001 - saving must never fail on a listener
                logger.exception("Session listener failed")

    def finish_session(self, session: dict, ended_at: str | None = None) -> None:
        session["ended_at"] = ended_at or _now_iso()
        self.add_event(session, 0.0, "session", "Session beendet")
        self.save(session)

    # -- reads -------------------------------------------------------------
    @staticmethod
    def _summary(session: dict) -> dict:
        laps = session.get("laps", [])
        usable = [
            lap["lap_time_ms"]
            for lap in laps
            if lap.get("valid") and not lap.get("out_lap") and lap.get("lap_time_ms", 0) > 0
        ]
        return {
            "id": session["id"],
            "started_at": session.get("started_at", ""),
            "ended_at": session.get("ended_at"),
            "track": session.get("track", ""),
            "car": session.get("car", ""),
            "car_class": session.get("car_class", ""),
            "session_type": session.get("session_type", ""),
            "conditions": session.get("conditions", {}),
            "lap_count": len(laps),
            "best_lap_ms": min(usable) if usable else None,
        }

    def list_sessions(self) -> list[dict]:
        with self._lock:
            items = list(self._index.values())
        items.sort(key=lambda item: item.get("started_at", ""), reverse=True)
        return items

    def summary(self, session_id: str) -> dict | None:
        with self._lock:
            item = self._index.get(session_id)
            return dict(item) if item else None

    def load(self, session_id: str) -> dict | None:
        if not ID_PATTERN.match(session_id):
            return None
        path = self.dir / f"{session_id}.json"
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
