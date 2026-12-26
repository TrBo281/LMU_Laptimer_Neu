"""Records the frames from the reader into sessions and laps.

The recorder is the only place that turns the live frame stream into stored
data. It detects lap changes from the lap counter, keeps a compact sample trace
(about 25 Hz) per lap and saves every completed lap to the session file.
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone

from .laps import (
    MAX_LAP_S,
    MIN_LAP_S,
    LapSample,
    build_lap,
    distance_jump,
    lap_is_valid,
    lap_median_s,
)
from .models import Frame
from .store import SessionStore

logger = logging.getLogger(__name__)

# Below this time difference a frame is not added to the stored trace.
STORAGE_HZ = 25.0


class Recorder:
    def __init__(self, store: SessionStore, storage_hz: float = STORAGE_HZ) -> None:
        self.store = store
        self.storage_hz = max(1.0, min(50.0, float(storage_hz)))
        self._lock = threading.RLock()
        self._session: dict | None = None
        self._samples: list[LapSample] = []
        self._tyre_samples: list[dict] = []
        self._last_tyre_et = -1e9
        self._lap_number = 0
        self._lap_started_at = ""
        self._lap_start_et = 0.0
        self._lap_started_in_pits = False
        self._any_invalid = False
        self._any_yellow = False
        self._any_in_pits = False
        self._last_et = 0.0
        self._last_remaining_s = 0.0
        self._session_start_et = 0.0
        self._last_frame: Frame | None = None
        self._laps_captured = 0
        self._errors: list[str] = []

    # -- core --------------------------------------------------------------
    def ingest(self, frame: Frame | None, now: float | None = None) -> None:
        """Consume one frame. Safe to call from the reader thread."""
        if frame is None:
            return
        with self._lock:
            previous_et = self._last_et
            previous_remaining = self._last_remaining_s
            self._last_frame = frame
            self._last_et = frame.et
            self._last_remaining_s = frame.session_time_remaining_s

            if self._session is None:
                self._open_session(frame)
                return

            if self._session_changed(frame):
                self._close_session()
                self._open_session(frame)
                return

            if (
                frame.lap_number < self._lap_number
                or (previous_et > 5.0 and frame.et + 1.0 < previous_et)
                or (
                    previous_remaining > 0
                    and frame.session_time_remaining_s > previous_remaining + 60.0
                )
            ):
                self._reset_lap(frame)
                return

            if frame.lap_number > self._lap_number:
                self._complete_lap(frame)
                return

            self._append_sample(frame)

    def finish(self) -> None:
        """Close the open session (called on bridge shutdown)."""
        with self._lock:
            if self._session is not None:
                self._close_session()

    def errors(self) -> list[str]:
        with self._lock:
            return list(self._errors)

    # -- session state -----------------------------------------------------
    def _session_changed(self, frame: Frame) -> bool:
        session = self._session
        if session is None:
            return True
        if frame.track != session["track"]:
            return True
        if frame.session_type != session["session_type"]:
            return True
        if frame.car and session["car"] and frame.car != session["car"]:
            return True
        return False

    def _open_session(self, frame: Frame) -> None:
        session = self.store.start_session(
            track=frame.track,
            car=frame.car,
            car_class=frame.car_class,
            session_type=frame.session_type,
            conditions={
                "air_temp_c": frame.air_temp_c,
                "track_temp_c": frame.track_temp_c,
                "rain": frame.rain,
                "wetness": frame.wetness,
                "grip": frame.grip,
            },
            fuel_capacity_l=frame.fuel_capacity_l,
            track_length_m=frame.track_length_m,
        )
        self._session = session
        self.store.add_event(session, 0.0, "session", f"Session gestartet: {frame.track}")
        self.store.save(session)
        self._lap_number = frame.lap_number
        self._lap_started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self._lap_start_et = frame.et
        self._session_start_et = frame.et
        self._lap_started_in_pits = frame.in_pits
        self._samples = []
        self._tyre_samples = []
        self._last_tyre_et = -1e9
        self._any_invalid = frame.invalid
        self._any_yellow = frame.under_yellow or bool(frame.sector_flags)
        self._any_in_pits = frame.in_pits
        self._append_sample(frame)
        logger.info(
            "Session %s opened: %s / %s (%s)",
            session["id"],
            frame.track,
            frame.car,
            frame.session_type,
        )

    def _close_session(self) -> None:
        session = self._session
        if session is None:
            return
        if self._last_frame is not None:
            self.store.add_event(
                session,
                self._last_frame.et - self._session_start_et,
                "session",
                "Session beendet",
            )
        self.store.finish_session(session)
        logger.info("Session %s closed", session["id"])
        self._session = None
        self._samples = []

    def _reset_lap(self, frame: Frame) -> None:
        self._lap_number = frame.lap_number
        self._lap_started_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        self._lap_start_et = frame.et
        self._lap_started_in_pits = frame.in_pits
        self._samples = []
        self._tyre_samples = []
        self._last_tyre_et = -1e9
        self._any_invalid = frame.invalid
        self._any_yellow = frame.under_yellow or bool(frame.sector_flags)
        self._any_in_pits = frame.in_pits
        self._append_sample(frame)

    # -- samples and laps --------------------------------------------------
    def _append_sample(self, frame: Frame) -> None:
        self._any_invalid = self._any_invalid or frame.invalid
        self._any_yellow = (
            self._any_yellow
            or frame.under_yellow
            or bool(frame.sector_flags)
            or frame.game_phase == 6
        )
        self._any_in_pits = self._any_in_pits or frame.in_pits
        if frame.tyres and frame.et - self._last_tyre_et >= 1.0:
            self._last_tyre_et = frame.et
            self._tyre_samples.append(
                {
                    "t": round(frame.et - self._lap_start_et, 1),
                    "dist": round(frame.lap_dist, 1),
                    "wheels": [
                        {
                            "temp_left_c": round(tyre.temp_left_c, 1),
                            "temp_center_c": round(tyre.temp_center_c, 1),
                            "temp_right_c": round(tyre.temp_right_c, 1),
                            "pressure_kpa": round(tyre.pressure_kpa, 1),
                            "wear": round(tyre.wear_raw, 4),
                            "brake_temp_c": round(tyre.brake_temp_c, 1),
                            "compound": tyre.compound,
                        }
                        for tyre in frame.tyres[:4]
                    ],
                }
            )
        if self._samples:
            gap = frame.et - self._samples[-1].et
            if gap < 0:
                return
            if gap < 1.0 / self.storage_hz:
                return
        self._samples.append(
            LapSample(
                et=frame.et,
                dist=frame.lap_dist,
                speed=frame.speed_kmh,
                throttle=frame.throttle,
                brake=frame.brake,
                steer=frame.steer,
                gear=frame.gear,
                rpm=frame.rpm,
                fuel=frame.fuel_l,
                ve=frame.virtual_energy,
                invalid=frame.invalid,
                in_pits=frame.in_pits,
                yellow=frame.under_yellow or bool(frame.sector_flags),
                pos_x=frame.pos_x,
                pos_z=frame.pos_z,
            )
        )

    def _complete_lap(self, frame: Frame) -> None:
        session = self._session
        if session is None:
            return
        samples = self._samples
        lap_time = frame.last_lap_time
        if lap_time <= 0 and samples:
            lap_time = frame.et - samples[0].et
        plausible = MIN_LAP_S <= lap_time <= MAX_LAP_S

        if plausible and len(samples) >= 2:
            lap_started_in_pits = self._lap_started_in_pits
            lap = build_lap(
                samples,
                lap_number=self._lap_number + 1,
                lap_time_s=lap_time,
                sector1_s=frame.sector1,
                sector2_s=frame.sector2,
                started_at=self._lap_started_at,
                position=frame.position,
                median_lap_s=lap_median_s(session["laps"]),
                out_lap=lap_started_in_pits,
                in_lap=frame.in_pits,
                tyre_samples=list(self._tyre_samples),
            )
            reasons = lap["invalid_reasons"]
            if self._any_invalid and "invalidated" not in reasons:
                reasons.append("invalidated")
            if self._any_yellow and "yellow" not in reasons:
                reasons.append("yellow")
            if self._any_in_pits and not lap_started_in_pits and not frame.in_pits and "pit_lane" not in reasons:
                reasons.append("pit_lane")
            if distance_jump([sample.dist for sample in samples]) and "teleport" not in reasons:
                reasons.append("teleport")
            lap["out_lap"] = "out_lap" in reasons
            lap["in_lap"] = "in_lap" in reasons
            lap["invalid_reasons"] = reasons
            lap["valid"] = (
                lap_is_valid(reasons)
                and lap["lap_time_ms"] > 0
                and not lap["out_lap"]
                and not lap["in_lap"]
            )
            try:
                self.store.add_lap(session, lap)
                self._laps_captured += 1
                self.store.add_event(
                    session,
                    frame.et - self._session_start_et,
                    "lap",
                    f"Runde {lap['lap_number']}: {lap['lap_time_ms'] / 1000:.3f} s",
                )
                logger.info(
                    "Lap %s recorded: %.3fs valid=%s",
                    lap["lap_number"],
                    lap["lap_time_ms"] / 1000,
                    lap["valid"],
                )
            except Exception as exc:  # noqa: BLE001 - never stop recording on a save error
                self._errors.append(f"lap save failed: {exc}")
                logger.exception("Could not save lap")
        else:
            logger.debug("Discarded implausible lap (%.1fs)", lap_time)

        self._reset_lap(frame)

    def stats(self) -> dict:
        with self._lock:
            return {
                "session_id": self._session["id"] if self._session else None,
                "laps_captured": self._laps_captured,
                "errors": self._errors[-5:],
            }
