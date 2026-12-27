"""Live engineer: short spoken calls from the current LMU frame stream.

The engineer listens to the same frames as the recorder. It has two modes:

* ``race`` - Renningenieur: calls lap times, opponents, flags, fuel
  consumption and pit stops. In race sessions it calculates live how much
  fuel is still needed and when a pit stop has to happen.
* ``coach`` - Coach: driving tips for lap times, sectors, tyres and brakes.

Every call is spoken (Android speech, browser speech or the PC voice of the
bridge). There is no text output. Clients poll ``snapshot`` for new events and
speak them with their local text-to-speech engine. Optionally the bridge
itself speaks the calls on the PC (see ``pcvoice``); those calls are marked
with ``spoken_pc`` so clients do not speak them again. No cloud service and
no extra package is needed. The rules work on the live frame only, so the
engineer also runs in demo mode.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections import deque
from collections.abc import Callable
from datetime import datetime, timezone
from statistics import mean

from .laps import time_at_distance
from .models import Frame
from .store import SessionStore

MODES = ("race", "coach")
MODE_LABELS = {"race": "Renningenieur", "coach": "Coach"}
LEVELS = ("off", "quiet", "normal", "chatty")
LEVEL_LABELS = {"off": "Aus", "quiet": "Leise", "normal": "Normal", "chatty": "Gesprächig"}
_LEVEL_RANK = {name: index for index, name in enumerate(LEVELS)}

WHEEL_SPOKEN = ("Vorne links", "Vorne rechts", "Hinten links", "Hinten rechts")

MIN_LAP_S = 20.0
MAX_LAP_S = 3600.0
# A corner/time loss has to be at least this large to be worth a tip.
TIP_LOSS_S = 0.25
# Tyres are called too hot above this average temperature (window is 75-105 C).
HOT_TYRE_C = 112.0
HOT_BRAKE_C = 850.0
COLD_TYRE_C = 65.0
# How long a value must stay over the limit before the coach speaks.
SUSTAIN_S = 2.5
SECTOR_DELTA_S = 0.15
EVENT_KEEP = 40
# The pit window keeps this share of a lap as fuel reserve.
PIT_RESERVE_LAPS = 0.3

logger = logging.getLogger(__name__)


# -- formatting -------------------------------------------------------------


def _num(value: float, digits: int = 2) -> str:
    """German decimal comma for speech."""
    return f"{value:.{digits}f}".replace(".", ",")


def _lap_speech(seconds: float) -> str:
    minutes = int(max(seconds, 0.0) // 60)
    rest = max(seconds, 0.0) - minutes * 60
    if minutes > 0:
        unit = "Minute" if minutes == 1 else "Minuten"
        return f"{minutes} {unit} {_num(rest, 1)} Sekunden"
    return f"{_num(rest, 1)} Sekunden"


def _delta_speech(seconds: float) -> str:
    return f"{_num(abs(seconds), 1)} Sekunden"


def _wheel_temp(tyre) -> float:
    return (tyre.temp_left_c + tyre.temp_center_c + tyre.temp_right_c) / 3.0


class Coach:
    """Stateful rule engine: one ``ingest`` call per live frame."""

    def __init__(
        self,
        store: SessionStore | None = None,
        level: str = "normal",
        mode: str = "race",
    ) -> None:
        self._lock = threading.RLock()
        self._store = store
        self._level = level if level in LEVELS else "normal"
        self._mode = mode if mode in MODES else "race"
        self._seq = 0
        self._events: deque[dict] = deque(maxlen=EVENT_KEEP)
        self._listeners: list[Callable[[dict], object]] = []
        self._reset_runtime()
        self._started = False

    # -- public API ---------------------------------------------------------
    def add_listener(self, callback: Callable[[dict], object]) -> None:
        """Register a callback for every emitted call (for example the PC voice).

        The callback runs in the reader thread, sees the stored event and must
        return quickly. It may add fields such as ``spoken_pc``.
        """
        with self._lock:
            if callback not in self._listeners:
                self._listeners.append(callback)

    def mode(self) -> str:
        with self._lock:
            return self._mode

    def level(self) -> str:
        with self._lock:
            return self._level

    def seq(self) -> int:
        with self._lock:
            return self._seq

    def set_mode(self, mode: str) -> bool:
        """Switch between Renningenieur (``race``) and Coach (``coach``)."""
        if mode not in MODES:
            return False
        with self._lock:
            if mode == self._mode:
                return True
            self._mode = mode
            # Keep the last strategy: switching back mid-race must not mute the
            # fuel plan and pit window until the next lap.
            self._fuel_enough_announced = False
            self._push(
                "info",
                "normal",
                "info",
                f"Modus {MODE_LABELS[mode]}.",
                now=time.time(),
                min_level="quiet",
            )
        return True

    def set_level(self, level: str) -> bool:
        """Change how much the engineer says. Returns False for unknown levels."""
        if level not in LEVELS:
            return False
        with self._lock:
            self._level = level
            now = time.time()
            if level == "off":
                speech = "Ansagen aus."
            else:
                speech = f"{MODE_LABELS[self._mode]}: Ansage {LEVEL_LABELS[level]}."
            self._push("info", "normal", "info", speech, now=now, min_level="off")
        return True

    def test_call(self) -> dict:
        """Queue a radio check so the voice path can be tested end to end."""
        with self._lock:
            return self._push(
                "test",
                "high",
                "info",
                f"Funkcheck. Der {MODE_LABELS[self._mode]} ist bereit.",
                now=time.time(),
                min_level="off",
            )

    def snapshot(self, after: int = -1) -> dict:
        """Current state, live fuel strategy and the events newer than ``after``."""
        with self._lock:
            prev = self._prev
            connected = prev is not None and self._started
            lap_elapsed, predicted, predicted_delta = self._prediction()
            wall = time.time()
            events = (
                [{**event, "age_s": round(max(0.0, wall - event["t"]), 1)} for event in self._events if event["seq"] > after]
                if after >= 0
                else []
            )
            return {
                "connected": connected,
                "track": self._track if connected else "",
                "car": self._car if connected else "",
                "session_type": self._session_type if connected else "",
                "lap": (prev.lap_number + 1) if connected and prev is not None else 0,
                "mode": self._mode,
                "mode_label": MODE_LABELS[self._mode],
                "modes": [{"id": name, "label": MODE_LABELS[name]} for name in MODES],
                "level": self._level,
                "level_label": LEVEL_LABELS[self._level],
                "levels": [{"id": name, "label": LEVEL_LABELS[name]} for name in LEVELS],
                "seq": self._seq,
                "lap_elapsed_s": lap_elapsed,
                "predicted_lap_s": predicted,
                "predicted_delta_s": predicted_delta,
                "strategy": dict(self._strategy) if self._strategy else None,
                "events": events,
            }

    # -- frame input --------------------------------------------------------
    def ingest(self, frame: Frame | None, now: float | None = None) -> None:
        """Consume one live frame. Safe to call from the reader thread."""
        if frame is None:
            return
        now = time.time() if now is None else float(now)
        with self._lock:
            if not self._started:
                self._open(frame, now)
                return
            if self._session_changed(frame):
                # Sequence numbers stay monotonic; old events are dropped by age.
                self._reset_runtime()
                self._open(frame, now)
                return
            self._sync_best_lap(frame, now)
            prev = self._prev
            if prev is not None and (
                (prev.et > 5.0 and frame.et + 1.0 < prev.et)
                or (
                    prev.session_time_remaining_s > 0
                    and frame.session_time_remaining_s > prev.session_time_remaining_s + 60.0
                )
            ):
                # Session restarted or rewound: start lap timing again.
                self._begin_lap(frame)
                self._prev = frame
                return
            if frame.lap_number < self._lap_number:
                self._begin_lap(frame)
                self._prev = frame
                return
            if frame.lap_number > self._lap_number:
                self._complete_lap(frame, prev, now)
                self._begin_lap(frame)
                self._prev = frame
                return

            self._lap_invalid = self._lap_invalid or frame.invalid
            self._lap_any_pits = self._lap_any_pits or frame.in_pits
            if self._mode == "coach":
                self._check_sectors(frame, prev, now)
            self._check_flags(frame, prev, now)
            if self._mode == "race":
                self._check_position(frame, prev, now)
            self._check_pit(frame, prev, now)
            if self._mode == "coach":
                self._check_tyres(frame, prev, now)
            self._check_low_energy(frame, now)
            self._prev = frame

    # -- session and lap bookkeeping ---------------------------------------
    def _reset_runtime(self) -> None:
        self._prev: Frame | None = None
        self._track = ""
        self._car = ""
        self._session_type = ""
        self._lap_number = 0
        self._lap_start_et = 0.0
        self._lap_start_known = False
        self._lap_start_fuel = 0.0
        self._lap_start_ve = 0.0
        self._lap_invalid = False
        self._lap_any_pits = False
        self._lap_started_in_pits = False
        self._best_lap: float | None = None
        self._best_sectors: list[float | None] = [None, None, None]
        self._lap_times: deque[float] = deque(maxlen=5)
        self._fuel_per_lap: deque[float] = deque(maxlen=4)
        self._ve_per_lap: deque[float] = deque(maxlen=4)
        self._strategy: dict | None = None
        self._fuel_enough_announced = False
        self._tyre_hot_time = 0.0
        self._brake_hot_time = 0.0
        self._drive_time = 0.0
        self._cold_announced = False
        self._had_yellow = False
        self._cooldowns: dict[str, float] = {}
        self._best_cache_key: tuple | None = None
        self._best_samples: dict | None = None
        self._last_store_poll = -1e18

    def _session_changed(self, frame: Frame) -> bool:
        if frame.track != self._track:
            return True
        if frame.session_type != self._session_type:
            return True
        if frame.car and self._car and frame.car != self._car:
            return True
        return False

    def _open(self, frame: Frame, now: float) -> None:
        self._track = frame.track
        self._car = frame.car
        self._session_type = frame.session_type
        self._started = True
        self._begin_lap(frame)
        self._prev = frame
        # Pick up the stored best lap right away: after a bridge restart in the
        # middle of a session the comparison must use the real best time.
        self._sync_best_lap(frame, now)

    def _begin_lap(self, frame: Frame) -> None:
        self._lap_number = frame.lap_number
        self._lap_start_et = frame.et
        # If the bridge starts in the middle of a lap, lap timing is unknown
        # until the next crossing. Prediction waits for a clean lap start.
        self._lap_start_known = frame.lap_dist <= 50.0
        self._lap_start_fuel = frame.fuel_l
        self._lap_start_ve = frame.virtual_energy
        self._lap_invalid = frame.invalid
        self._lap_any_pits = frame.in_pits
        self._lap_started_in_pits = frame.in_pits
        self._tyre_hot_time = 0.0
        self._brake_hot_time = 0.0

    # -- best lap for the live prediction ----------------------------------
    def _sync_best_lap(self, frame: Frame, now: float) -> None:
        if self._store is None or now - self._last_store_poll < 0.5:
            return
        self._last_store_poll = now
        try:
            summaries = self._store.list_sessions()
        except Exception:  # noqa: BLE001 - the engineer must never stop the reader
            return
        current = None
        for summary in summaries:
            if summary.get("ended_at") is not None:
                continue
            if summary.get("track") != frame.track:
                continue
            summary_car = summary.get("car") or ""
            if summary_car and frame.car and summary_car != frame.car:
                continue
            current = summary
            break
        if current is None:
            return
        key = (current.get("id"), current.get("best_lap_ms"))
        if key == self._best_cache_key:
            return
        self._best_cache_key = key
        self._best_samples = None
        if not current.get("best_lap_ms"):
            return
        try:
            data = self._store.load(current["id"])
        except Exception:  # noqa: BLE001
            return
        if not data:
            return
        best: dict | None = None
        best_with_samples: dict | None = None
        for lap in data.get("laps", []):
            if not lap.get("valid") or lap.get("out_lap") or lap.get("in_lap"):
                continue
            lap_ms = lap.get("lap_time_ms", 0) or 0
            if lap_ms <= 0:
                continue
            if best is None or lap_ms < best["lap_time_ms"]:
                best = lap
            samples = lap.get("samples") or {}
            if len(samples.get("distance_m", [])) < 2 or len(samples.get("time_s", [])) < 2:
                continue
            if best_with_samples is None or lap_ms < best_with_samples["lap_time_ms"]:
                best_with_samples = lap
        if best is not None:
            self._seed_best(best)
        if best_with_samples is not None:
            samples = best_with_samples["samples"]
            self._best_samples = {
                "distance_m": samples["distance_m"],
                "time_s": samples["time_s"],
                "lap_time_s": best_with_samples["lap_time_ms"] / 1000.0,
            }

    def _seed_best(self, lap: dict) -> None:
        """Use the stored best lap as time and sector baseline for this session."""
        lap_time = lap["lap_time_ms"] / 1000.0
        if self._best_lap is None or lap_time < self._best_lap:
            self._best_lap = lap_time
        for index, key in enumerate(("sector1_ms", "sector2_ms", "sector3_ms")):
            value = lap.get(key) or 0
            if value <= 0:
                continue
            seconds = value / 1000.0
            known = self._best_sectors[index]
            self._best_sectors[index] = seconds if known is None else min(known, seconds)

    def _prediction(self) -> tuple[float | None, float | None, float | None]:
        prev = self._prev
        if prev is None or not self._started or not self._lap_start_known:
            return None, None, None
        elapsed = prev.et - self._lap_start_et
        if elapsed < 0 or elapsed > 1800.0:
            return None, None, None
        lap_elapsed = round(elapsed, 2)
        best = self._best_samples
        if best is None or prev.lap_dist <= 0:
            return lap_elapsed, None, None
        t_best = time_at_distance(best, prev.lap_dist)
        if t_best is None:
            return lap_elapsed, None, None
        best_time = best["lap_time_s"]
        predicted = elapsed + (best_time - t_best)
        return lap_elapsed, round(predicted, 3), round(predicted - best_time, 3)

    # -- events -------------------------------------------------------------
    def _push(
        self,
        kind: str,
        priority: str,
        tone: str,
        speech: str,
        *,
        now: float,
        lap: int = 0,
        min_level: str = "normal",
    ) -> dict:
        if _LEVEL_RANK[self._level] < _LEVEL_RANK[min_level]:
            return {}
        self._seq += 1
        event = {
            "seq": self._seq,
            "t": round(now, 3),
            "time": datetime.fromtimestamp(now, timezone.utc).isoformat(timespec="seconds"),
            "kind": kind,
            "priority": priority,
            "tone": tone,
            "speech": speech,
            "lap": lap,
        }
        self._events.append(event)
        for callback in self._listeners:
            try:
                callback(event)
            except Exception:  # noqa: BLE001 - a listener must never stop the engineer
                logger.exception("Engineer listener failed")
        return dict(event)

    def _ready(self, key: str, seconds: float, now: float, min_level: str = "normal") -> bool:
        """True when the level allows the call and the cooldown for ``key`` is over.

        A call that the current level would drop must not start the cooldown,
        so the driver gets it right after switching to a higher level.
        """
        if _LEVEL_RANK[self._level] < _LEVEL_RANK[min_level]:
            return False
        if now < self._cooldowns.get(key, -1e18):
            return False
        self._cooldowns[key] = now + seconds
        return True

    # -- lap completion -----------------------------------------------------
    def _complete_lap(self, frame: Frame, prev: Frame | None, now: float) -> None:
        lap_time = float(frame.last_lap_time or 0.0)
        if lap_time <= 0 and self._lap_start_known:
            lap_time = frame.et - self._lap_start_et
        if not (MIN_LAP_S <= lap_time <= MAX_LAP_S):
            return
        lap_number = int(frame.lap_number)
        invalid = self._lap_invalid
        pit_lap = self._lap_started_in_pits or self._lap_any_pits or frame.in_pits

        # Fuel and energy per lap are recorded even when the lap is not clean.
        if prev is not None and self._lap_start_known and not pit_lap:
            fuel_used = self._lap_start_fuel - frame.fuel_l
            ve_used = self._lap_start_ve - frame.virtual_energy
            if 0.02 < fuel_used < 25.0:
                self._fuel_per_lap.append(fuel_used)
            if 0.0002 < ve_used < 1.0:
                self._ve_per_lap.append(ve_used)

        if pit_lap:
            return
        if invalid:
            self._push(
                "lap", "high", "warn",
                f"Runde {lap_number} ungültig.",
                now=now, lap=lap_number, min_level="quiet",
            )
            return

        sectors = self._sector_splits(frame, lap_time)
        tip = None
        # Sector tips are coaching; the race engineer only calls the lap time.
        if sectors and self._mode == "coach" and _LEVEL_RANK[self._level] >= _LEVEL_RANK["normal"]:
            losses = []
            for index, value in enumerate(sectors):
                best_value = self._best_sectors[index]
                if value is not None and best_value is not None:
                    losses.append((value - best_value, index))
            if losses:
                loss, index = max(losses)
                if loss >= TIP_LOSS_S:
                    tip = (index + 1, loss)
        if sectors:
            for index, value in enumerate(sectors):
                if value is None or value <= 0:
                    continue
                best_value = self._best_sectors[index]
                self._best_sectors[index] = value if best_value is None else min(best_value, value)

        tip_speech = ""
        if tip is not None:
            num_sector, loss = tip
            tip_speech = f" Tipp: Sektor {num_sector} kostet {_delta_speech(loss)}."

        previous_best = self._best_lap
        if previous_best is None:
            self._push(
                "lap", "normal", "ok",
                f"Runde {lap_number}: {_lap_speech(lap_time)}.{tip_speech}",
                now=now, lap=lap_number, min_level="quiet",
            )
            self._best_lap = lap_time
        elif lap_time < previous_best - 0.0005:
            self._push(
                "lap", "high", "ok",
                f"Neue Bestzeit! {_lap_speech(lap_time)}.{tip_speech}",
                now=now, lap=lap_number, min_level="quiet",
            )
            self._best_lap = lap_time
        else:
            loss = lap_time - previous_best
            self._push(
                "lap", "normal", "warn" if loss > 0.75 else "neutral",
                f"Runde {lap_number}: {_lap_speech(lap_time)}. {_delta_speech(loss)} über Bestzeit.{tip_speech}",
                now=now, lap=lap_number, min_level="quiet",
            )

        self._lap_times.append(lap_time)
        if (
            self._mode == "coach"
            and len(self._lap_times) == 3
            and max(self._lap_times) - min(self._lap_times) <= 0.3
            and _LEVEL_RANK[self._level] >= _LEVEL_RANK["chatty"]
            and self._ready("consistency", 180.0, now)
        ):
            self._push(
                "pace", "low", "ok",
                "Sehr konstant: 3 Runden innerhalb von 0,3 Sekunden.",
                now=now, lap=lap_number, min_level="chatty",
            )
        self._update_strategy(frame)
        self._check_fuel_after_lap(frame, now)

    @staticmethod
    def _sector_splits(frame: Frame, lap_time: float) -> list[float | None]:
        """Sector durations from LMU's cumulative last-lap sector fields."""
        s1 = float(frame.sector1 or 0.0)
        s2_total = float(frame.sector2 or 0.0)
        if s1 <= 0 or s2_total <= s1 or lap_time <= s2_total:
            return [None, None, None]
        s2 = s2_total - s1
        s3 = lap_time - s2_total
        if s2 <= 0 or s3 <= 0:
            return [None, None, None]
        return [s1, s2, s3]

    def _update_strategy(self, frame: Frame) -> None:
        """Live fuel calculation for the rest of a race, updated after every lap."""
        self._strategy = None
        if self._session_type != "race" or not self._fuel_per_lap or not self._lap_times:
            return
        avg_fuel = mean(self._fuel_per_lap)
        avg_lap = mean(self._lap_times)
        fuel = float(frame.fuel_l or 0.0)
        if avg_fuel <= 0 or avg_lap <= 0 or fuel < 0:
            return
        strategy: dict = {
            "avg_fuel_l": round(avg_fuel, 3),
            "avg_lap_s": round(avg_lap, 2),
            "fuel_now_l": round(fuel, 2),
            "laps_to_go": None,
            "fuel_needed_l": None,
            "fuel_short_l": None,
            "fuel_margin_l": None,
            "saving_per_lap_l": None,
            "laps_until_pit": None,
        }
        remaining = float(frame.session_time_remaining_s or 0.0)
        if remaining > 0:
            laps_to_go = max(1, int(math.ceil(remaining / avg_lap)))
            needed = laps_to_go * avg_fuel
            short = max(0.0, needed - fuel)
            strategy.update(
                laps_to_go=laps_to_go,
                fuel_needed_l=round(needed, 2),
                fuel_short_l=round(short, 2),
                fuel_margin_l=round(fuel - needed, 2),
            )
            if short > 0:
                strategy["saving_per_lap_l"] = round(short / laps_to_go, 2)
                # Reserve a part of a lap so a stop is never too late.
                strategy["laps_until_pit"] = max(0, int(fuel / avg_fuel - PIT_RESERVE_LAPS))
        self._strategy = strategy

    def _check_fuel_after_lap(self, frame: Frame, now: float) -> None:
        if not self._fuel_per_lap:
            return
        avg_fuel = mean(self._fuel_per_lap)
        if avg_fuel <= 0:
            return
        fuel = float(frame.fuel_l)
        if not frame.in_pits:
            laps_left = max(fuel, 0.0) / avg_fuel
            # Separate cooldowns: the critical call must never be blocked by the
            # earlier "reicht nur noch" hint.
            if laps_left < 1.3:
                if self._ready("fuel_low", 60.0, now, "quiet"):
                    self._push(
                        "fuel", "high", "bad",
                        "Kraftstoff fast leer! Ab in die Box.",
                        now=now, lap=frame.lap_number + 1, min_level="quiet",
                    )
            elif laps_left < 3.0:
                if self._ready("fuel_low_warn", 90.0, now, "quiet"):
                    self._push(
                        "fuel", "normal", "warn",
                        f"Kraftstoff reicht nur noch für {_num(laps_left, 1)} Runden.",
                        now=now, lap=frame.lap_number + 1, min_level="quiet",
                    )

        # Race strategy calls (fuel needed, saving target, pit window) are
        # Renningenieur business and only make sense in race sessions.
        if self._mode != "race" or self._session_type != "race" or frame.in_pits:
            return
        strategy = self._strategy
        if not strategy or not strategy.get("laps_to_go") or not self._lap_times:
            return
        avg_lap = mean(self._lap_times)
        if avg_lap <= 0:
            return
        laps_to_go = int(strategy["laps_to_go"])
        needed = float(strategy.get("fuel_needed_l") or 0.0)
        short = float(strategy.get("fuel_short_l") or 0.0)
        if short > 0:
            self._fuel_enough_announced = False
            if short > 0.15 * avg_fuel:
                saving = short / laps_to_go
                if saving >= 0.02 and self._ready("fuel_plan", 45.0, now, "normal"):
                    self._push(
                        "fuel", "high", "warn",
                        f"Noch {laps_to_go} Runden: {_num(needed, 1)} Liter nötig, {_num(short, 1)} Liter fehlen. "
                        f"Sprit sparen: {_num(saving, 1)} Liter pro Runde.",
                        now=now, lap=frame.lap_number + 1, min_level="normal",
                    )
            laps_until_pit = strategy.get("laps_until_pit")
            if laps_until_pit is not None:
                if laps_until_pit <= 0:
                    if self._ready("pit_now", 25.0, now, "quiet"):
                        self._push(
                            "pit", "high", "bad",
                            "Jetzt in die Box! Der Kraftstoff reicht nicht mehr.",
                            now=now, lap=frame.lap_number + 1, min_level="quiet",
                        )
                elif laps_until_pit <= 2 and self._ready("pit_window", 25.0, now, "normal"):
                    unit = "Runde" if laps_until_pit == 1 else "Runden"
                    self._push(
                        "pit", "normal", "info",
                        f"Box in {laps_until_pit} {unit}.",
                        now=now, lap=frame.lap_number + 1, min_level="normal",
                    )
        elif fuel > 0 and not self._fuel_enough_announced and self._ready("fuel_enough", 300.0, now, "normal"):
            margin = float(strategy.get("fuel_margin_l") or 0.0)
            self._push(
                "fuel", "normal", "ok",
                f"Kraftstoff reicht bis zum Ziel. Am Ziel bleiben etwa {_num(max(margin, 0.0), 1)} Liter übrig.",
                now=now, lap=frame.lap_number + 1, min_level="normal",
            )
            self._fuel_enough_announced = True

        if self._ve_per_lap and frame.virtual_energy > 0:
            avg_ve = mean(self._ve_per_lap)
            if avg_ve > 0:
                needed_ve = laps_to_go * avg_ve
                short_ve = needed_ve - frame.virtual_energy
                if short_ve > 0.1 * avg_ve:
                    saving_pct = short_ve / laps_to_go * 100.0
                    if saving_pct >= 0.2 and self._ready("ve_save", 45.0, now, "normal"):
                        self._push(
                            "fuel", "high", "warn",
                            f"Virtuelle Energie sparen: {_num(saving_pct, 1)} Prozent pro Runde, noch {laps_to_go} Runden.",
                            now=now, lap=frame.lap_number + 1, min_level="normal",
                        )

    # -- live checks --------------------------------------------------------
    def _check_sectors(self, frame: Frame, prev: Frame | None, now: float) -> None:
        if prev is None or frame.in_pits:
            return
        if not (prev.sector in (1, 2) and frame.sector == prev.sector + 1):
            return
        if frame.best_lap_time <= 0:
            return
        delta = frame.delta_best
        if delta is None or not math.isfinite(delta) or abs(delta) > 30.0:
            return
        sector = prev.sector
        if delta <= -SECTOR_DELTA_S:
            self._push(
                "sector", "normal", "ok",
                f"Sektor {sector}: {_delta_speech(delta)} Vorsprung.",
                now=now, lap=frame.lap_number + 1, min_level="normal",
            )
        elif delta >= SECTOR_DELTA_S:
            self._push(
                "sector", "normal", "warn",
                f"Sektor {sector}: {_delta_speech(delta)} Rückstand.",
                now=now, lap=frame.lap_number + 1, min_level="normal",
            )

    def _check_flags(self, frame: Frame, prev: Frame | None, now: float) -> None:
        if prev is None:
            return
        yellow = bool(frame.under_yellow or any(flag != 0 for flag in frame.sector_flags))
        prev_yellow = bool(prev.under_yellow or any(flag != 0 for flag in prev.sector_flags))
        if yellow and not prev_yellow and self._ready("yellow", 8.0, now, "quiet"):
            self._push(
                "flag", "high", "warn",
                "Gelbe Flagge! Vorsicht.",
                now=now, lap=frame.lap_number + 1, min_level="quiet",
            )
        if yellow:
            self._had_yellow = True
        elif prev_yellow and self._had_yellow and self._ready("green", 5.0, now, "normal"):
            self._push(
                "flag", "normal", "ok",
                "Strecke wieder frei.",
                now=now, lap=frame.lap_number + 1, min_level="normal",
            )
        if frame.blue_flag and not prev.blue_flag and self._ready("blue", 10.0, now, "quiet"):
            self._push(
                "flag", "high", "info",
                "Blaue Flagge! Platz machen.",
                now=now, lap=frame.lap_number + 1, min_level="quiet",
            )

    def _check_position(self, frame: Frame, prev: Frame | None, now: float) -> None:
        if prev is None or self._session_type != "race" or frame.in_pits:
            return
        if frame.num_vehicles > 1 and 1 <= frame.position <= frame.num_vehicles:
            if (
                1 <= prev.position <= frame.num_vehicles
                and prev.position != frame.position
                and self._ready("position", 3.0, now, "normal")
            ):
                gained = frame.position < prev.position
                self._push(
                    "position", "normal", "ok" if gained else "warn",
                    f"Du bist jetzt auf Platz {frame.position}.",
                    now=now, lap=frame.lap_number + 1, min_level="normal",
                )
            ahead = frame.gap_ahead_s
            if (
                frame.position > 1
                and 0.05 <= ahead <= 0.6
                and self._ready("gap_ahead", 45.0, now, "normal")
            ):
                self._push(
                    "gap", "normal", "info",
                    f"Nur {_num(ahead, 1)} Sekunden hinter dem Vordermann. Angriff!",
                    now=now, lap=frame.lap_number + 1, min_level="normal",
                )
            behind = frame.gap_behind_s
            if 0.05 <= behind <= 0.6 and self._ready("gap_behind", 45.0, now, "normal"):
                self._push(
                    "gap", "normal", "warn",
                    f"Druck von hinten: {_num(behind, 1)} Sekunden.",
                    now=now, lap=frame.lap_number + 1, min_level="normal",
                )

    def _check_pit(self, frame: Frame, prev: Frame | None, now: float) -> None:
        if prev is None:
            return
        if frame.in_pits and not prev.in_pits and self._ready("pit_in", 10.0, now, "normal"):
            speech = "Boxengasse. Tempolimit beachten."
            if self._mode == "race" and self._strategy:
                short = float(self._strategy.get("fuel_short_l") or 0.0)
                if short > 0:
                    speech = f"Boxengasse. Tempolimit beachten. Tanken: {_num(short, 1)} Liter."
            self._push(
                "pit", "normal", "info", speech,
                now=now, lap=frame.lap_number + 1, min_level="normal",
            )
        if not frame.in_pits and prev.in_pits:
            if self._mode == "race":
                if self._ready("pit_out", 10.0, now, "normal"):
                    self._push(
                        "pit", "normal", "info",
                        "Box verlassen.",
                        now=now, lap=frame.lap_number + 1, min_level="normal",
                    )
            elif self._ready("pit_out", 10.0, now, "chatty"):
                self._push(
                    "pit", "normal", "info",
                    "Box verlassen. Reifen auf Temperatur bringen.",
                    now=now, lap=frame.lap_number + 1, min_level="chatty",
                )

    def _check_tyres(self, frame: Frame, prev: Frame | None, now: float) -> None:
        dt = 0.0
        if prev is not None and frame.et > prev.et:
            dt = min(frame.et - prev.et, 0.5)
        if frame.speed_kmh > 30.0 and not frame.in_pits:
            self._drive_time += dt
        tyres = frame.tyres
        if len(tyres) < 4 or frame.in_pits:
            self._tyre_hot_time = 0.0
            self._brake_hot_time = 0.0
            return

        temps = [_wheel_temp(tyre) for tyre in tyres[:4]]
        hottest = max(range(4), key=lambda index: temps[index])
        if temps[hottest] > HOT_TYRE_C:
            self._tyre_hot_time += dt
            if self._tyre_hot_time >= SUSTAIN_S and self._ready("tyre_hot", 40.0, now, "normal"):
                self._push(
                    "tyres", "high", "bad",
                    f"Reifen zu heiß: {WHEEL_SPOKEN[hottest]} {temps[hottest]:.0f} Grad.",
                    now=now, lap=frame.lap_number + 1, min_level="normal",
                )
                self._tyre_hot_time = 0.0
        elif temps[hottest] < HOT_TYRE_C - 4.0:
            self._tyre_hot_time = 0.0

        brakes = [tyre.brake_temp_c for tyre in tyres[:4]]
        hottest_brake = max(range(4), key=lambda index: brakes[index])
        if brakes[hottest_brake] > HOT_BRAKE_C:
            self._brake_hot_time += dt
            if self._brake_hot_time >= SUSTAIN_S and self._ready("brake_hot", 60.0, now, "normal"):
                self._push(
                    "brakes", "high", "bad",
                    f"Bremsen zu heiß: {WHEEL_SPOKEN[hottest_brake]} {brakes[hottest_brake]:.0f} Grad.",
                    now=now, lap=frame.lap_number + 1, min_level="normal",
                )
                self._brake_hot_time = 0.0
        elif brakes[hottest_brake] < HOT_BRAKE_C - 40.0:
            self._brake_hot_time = 0.0

        if (
            not self._cold_announced
            and frame.lap_number <= 1
            and self._drive_time >= 8.0
            and max(temps) < COLD_TYRE_C
        ):
            # Only count the one-time call when the level lets it through.
            if self._push(
                "tyres", "normal", "info",
                "Reifen noch kalt. Vorsichtig pushen.",
                now=now, lap=frame.lap_number + 1, min_level="normal",
            ):
                self._cold_announced = True

    def _check_low_energy(self, frame: Frame, now: float) -> None:
        energy = frame.virtual_energy
        if frame.in_pits:
            return
        if 0.0 < energy < 0.08 and self._ready("ve_low", 120.0, now, "quiet"):
            self._push(
                "fuel", "high", "bad",
                "Virtuelle Energie fast leer!",
                now=now, lap=frame.lap_number + 1, min_level="quiet",
            )


__all__ = ["Coach", "LEVELS", "LEVEL_LABELS", "MODES", "MODE_LABELS"]
