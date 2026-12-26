"""Demo driving trace for the bridge (``python run.py --demo``).

Generates steady laps on a virtual circuit with braking zones and corners, so
the dashboard can be tried without LMU. It uses the same frame format and the
same listener interface as the shared-memory reader, and fills tyres, track
position and a small timing tower for the live view.
"""

from __future__ import annotations

import logging
import math
import threading
from collections.abc import Callable
from bisect import bisect_right

from .models import Frame, TimingEntry, TyreFrame

logger = logging.getLogger(__name__)

TRACK = "Demo Circuit"
CAR = "Demo GT3"
CAR_CLASS = "GT3"
LAP_LENGTH_M = 4320.0
TICK_S = 0.02
# (center distance, width, speed drop in m/s)
CORNERS = [
    (520.0, 105.0, 46.0),
    (1280.0, 85.0, 38.0),
    (2050.0, 135.0, 52.0),
    (2960.0, 75.0, 34.0),
    (3680.0, 105.0, 42.0),
]
# Slight variation per lap so the comparison shows real differences.
LAP_FACTORS = [1.0, 1.045, 0.975, 1.02, 0.99, 1.035, 0.96]
GEAR_LIMITS = [16.0, 27.0, 38.0, 49.0, 60.0, 71.0, 82.0]
WHEEL_NAMES = ("VL", "VR", "HL", "HR")


def target_speed(distance: float, factor: float) -> float:
    speed = 82.0
    for center, width, drop in CORNERS:
        offset = ((distance - center + LAP_LENGTH_M / 2) % LAP_LENGTH_M) - LAP_LENGTH_M / 2
        speed -= drop * factor * math.exp(-((offset / width) ** 2))
    return max(19.0, speed)


def steer_value(distance: float) -> float:
    total = 0.0
    for center, width, drop in CORNERS:
        offset = ((distance - center + LAP_LENGTH_M / 2) % LAP_LENGTH_M) - LAP_LENGTH_M / 2
        direction = -1.0 if offset < 0 else 1.0
        total += direction * (drop / 45.0) * math.exp(-((offset / (width * 0.75)) ** 2))
    return max(-1.0, min(1.0, total))


def corner_load(distance: float) -> float:
    total = 0.0
    for center, width, drop in CORNERS:
        offset = ((distance - center + LAP_LENGTH_M / 2) % LAP_LENGTH_M) - LAP_LENGTH_M / 2
        total += (drop / 45.0) * math.exp(-((offset / (width * 1.1)) ** 2))
    return min(1.2, total)


def track_position(distance: float) -> tuple[float, float]:
    """Closed demo circuit shape (x, z) in metres for the track map."""
    theta = 2.0 * math.pi * distance / LAP_LENGTH_M
    x = 520.0 * math.sin(theta) + 140.0 * math.sin(2.0 * theta + 0.4)
    z = 330.0 * math.cos(theta) + 90.0 * math.sin(3.0 * theta)
    return x, z


class DemoFeed:
    """Background thread that produces demo frames at 50 Hz."""

    source = "demo"

    def __init__(self, sample_hz: float = 50.0) -> None:
        self.sample_hz = max(1.0, min(200.0, float(sample_hz)))
        self.detail = "demo driving trace (no LMU needed)"
        self._lock = threading.Lock()
        self._listeners: list[Callable[[Frame], None]] = []
        self._frame: Frame | None = None
        self._frames_received = 0
        self._error = ""
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="demo-driver", daemon=True)

    def add_listener(self, callback: Callable[[Frame], None]) -> None:
        with self._lock:
            self._listeners.append(callback)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2.0)

    def latest(self) -> Frame | None:
        with self._lock:
            return self._frame

    def frames_received(self) -> int:
        with self._lock:
            return self._frames_received

    def error(self) -> str:
        with self._lock:
            return self._error

    # -- generation --------------------------------------------------------
    def _run(self) -> None:
        import time

        driver = _Driver()
        period = 1.0 / self.sample_hz
        next_tick = time.monotonic()
        while not self._stop.is_set():
            frame = driver.next_frame(TICK_S)
            with self._lock:
                self._frame = frame
                self._frames_received += 1
                listeners = list(self._listeners)
            for callback in listeners:
                try:
                    callback(frame)
                except Exception:  # noqa: BLE001 - keep the demo running
                    logger.exception("Demo listener failed")
            next_tick += period
            wait = next_tick - time.monotonic()
            if wait < 0:
                next_tick = time.monotonic()
                wait = 0
            self._stop.wait(wait)


class _Driver:
    def __init__(self) -> None:
        self.et = 0.0
        self.lap = 0
        self.distance = 0.0
        self.lap_start_et = 0.0
        self.total_distance = 0.0
        self.last_lap_time = 0.0
        self.best_lap_time = 0.0
        self.sector1_et = 0.0
        self.sector2_et = 0.0
        self.last_sector1 = 0.0
        self.last_sector2 = 0.0
        self.throttle = 0.0
        self.brake = 0.0
        self.brake_heat = 90.0
        self.factor = LAP_FACTORS[0]

    def _factor_for(self, lap: int) -> float:
        return LAP_FACTORS[lap % len(LAP_FACTORS)]

    def _tyres(self, distance: float, load: float, steer: float) -> list[TyreFrame]:
        wear = min(0.95, 0.03 + (self.total_distance / LAP_LENGTH_M) * 0.011)
        base_front = 82.0 + 18.0 * load
        base_rear = 78.0 + 14.0 * load
        side = steer * 5.0
        tyres: list[TyreFrame] = []
        for index, _name in enumerate(WHEEL_NAMES):
            front = index < 2
            left = index in (0, 2)
            base = base_front if front else base_rear
            shift = side if left else -side
            tyres.append(
                TyreFrame(
                    temp_left_c=round(base - 3.0 + shift, 1),
                    temp_center_c=round(base + 4.0, 1),
                    temp_right_c=round(base + 1.0 - shift, 1),
                    pressure_kpa=round(168.0 + 4.0 * load, 1),
                    wear_raw=round(wear + (0.002 if front else 0.0), 4),
                    brake_temp_c=round(self.brake_heat if front else self.brake_heat * 0.55, 1),
                    compound="medium",
                )
            )
        return tyres

    def _timing(self) -> list[TimingEntry]:
        laps = self.lap + 1
        leader_best = 61.9
        return [
            TimingEntry(
                position=1,
                name="A. Moreau",
                car_class=CAR_CLASS,
                laps=laps,
                last_lap_s=round(leader_best + 0.4, 3),
                best_lap_s=leader_best,
                gap_s=0.0,
                is_player=False,
            ),
            TimingEntry(
                position=2,
                name="Du (Demo)",
                car_class=CAR_CLASS,
                laps=laps,
                last_lap_s=round(self.last_lap_time, 3),
                best_lap_s=round(self.best_lap_time or self.last_lap_time, 3),
                gap_s=round(2.8 + self.distance / 1200.0, 3),
                is_player=True,
            ),
            TimingEntry(
                position=3,
                name="L. Novak",
                car_class=CAR_CLASS,
                laps=laps,
                last_lap_s=63.1,
                best_lap_s=62.5,
                gap_s=round(8.9 + self.distance / 900.0, 3),
                is_player=False,
            ),
            TimingEntry(
                position=4,
                name="S. Tanaka",
                car_class=CAR_CLASS,
                laps=max(laps - 1, 1),
                last_lap_s=63.8,
                best_lap_s=63.0,
                gap_s=round(15.2 + self.distance / 700.0, 3),
                is_player=False,
            ),
        ]

    def next_frame(self, dt: float) -> Frame:
        self.factor = self._factor_for(self.lap)
        distance = self.distance
        speed = target_speed(distance, self.factor)
        speed_next = target_speed(distance + 0.5, self.factor)
        speed_prev = target_speed(distance - 0.5, self.factor)
        accel = speed * (speed_next - speed_prev)

        if accel < -0.4:
            brake_target = min(1.0, max(0.0, (-accel - 0.4) / 20.0))
            throttle_target = 0.0
        elif accel > 0.2:
            throttle_target = min(1.0, 0.2 + accel / 7.0)
            brake_target = 0.0
        else:
            throttle_target = 0.15
            brake_target = 0.0
        self.throttle += (throttle_target - self.throttle) * 0.25
        self.brake += (brake_target - self.brake) * 0.25
        heat_target = 90.0 + 540.0 * self.brake
        self.brake_heat += (heat_target - self.brake_heat) * 0.35

        gear = min(8, bisect_right(GEAR_LIMITS, speed) + 1)
        gear_low = 0.0 if gear == 1 else GEAR_LIMITS[gear - 2]
        gear_high = GEAR_LIMITS[min(gear - 1, len(GEAR_LIMITS) - 1)]
        ratio = (speed - gear_low) / max(gear_high - gear_low, 1.0)
        rpm = 4200.0 + max(0.0, min(1.0, ratio)) * 3800.0

        fuel = max(5.0, 60.0 - (self.total_distance / LAP_LENGTH_M) * 2.85)
        delta = 0.35 * math.sin(self.distance / 700.0) - 0.1
        steer = steer_value(self.distance)
        load = corner_load(self.distance)
        pos_x, pos_z = track_position(self.distance)

        frame = Frame(
            et=self.et,
            lap_number=self.lap,
            lap_dist=self.distance,
            speed_kmh=speed * 3.6,
            gear=gear,
            rpm=rpm,
            throttle=max(0.0, min(1.0, self.throttle)),
            brake=max(0.0, min(1.0, self.brake)),
            steer=steer,
            fuel_l=fuel,
            fuel_capacity_l=70.0,
            virtual_energy=0.85 - (self.total_distance / LAP_LENGTH_M) * 0.02,
            delta_best=delta,
            sector=1 if self.distance < LAP_LENGTH_M / 3 else 2 if self.distance < 2 * LAP_LENGTH_M / 3 else 3,
            invalid=False,
            in_pits=False,
            position=2,
            num_vehicles=4,
            track=TRACK,
            car=CAR,
            car_class=CAR_CLASS,
            session_type="practice",
            last_lap_time=self.last_lap_time,
            best_lap_time=self.best_lap_time,
            sector1=self.last_sector1,
            sector2=self.last_sector2,
            air_temp_c=21.0,
            track_temp_c=28.0,
            rain=0.0,
            wetness=0.0,
            grip=98,
            track_length_m=LAP_LENGTH_M,
            session_time_remaining_s=max(0.0, 3600.0 - self.et),
            tc=2,
            abs=3,
            brake_bias=55.0,
            battery_charge=0.65,
            pos_x=pos_x,
            pos_z=pos_z,
            tyres=self._tyres(distance, load, steer),
            timing=self._timing(),
        )

        new_distance = self.distance + speed * dt
        new_et = self.et + dt
        if self.sector1_et == 0.0 and new_distance >= LAP_LENGTH_M / 3:
            self.sector1_et = new_et
        if self.sector2_et == 0.0 and new_distance >= 2 * LAP_LENGTH_M / 3:
            self.sector2_et = new_et
        if new_distance >= LAP_LENGTH_M:
            fraction = (LAP_LENGTH_M - self.distance) / max(new_distance - self.distance, 1e-6)
            cross_et = self.et + dt * fraction
            lap_time = cross_et - self.lap_start_et
            self.last_lap_time = lap_time
            if self.best_lap_time <= 0 or lap_time < self.best_lap_time:
                self.best_lap_time = lap_time
            self.last_sector1 = max(self.sector1_et - self.lap_start_et, 0.0)
            self.last_sector2 = max(self.sector2_et - self.lap_start_et, 0.0)
            self.lap += 1
            self.lap_start_et = cross_et
            self.sector1_et = 0.0
            self.sector2_et = 0.0
            new_distance -= LAP_LENGTH_M
        self.total_distance += max(new_distance - self.distance, 0.0)
        self.distance = new_distance
        self.et = new_et
        return frame
