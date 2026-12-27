"""Shared test builders: synthetic frames, a stored session and a stored lap."""

from __future__ import annotations

from lmu_bridge.laps import LapSample, build_lap
from lmu_bridge.models import Frame
from lmu_bridge.store import SessionStore

LAP_LENGTH_M = 3000.0


def make_frame(**overrides) -> Frame:
    values = dict(
        et=1.0,
        lap_number=0,
        lap_dist=10.0,
        speed_kmh=180.0,
        gear=4,
        rpm=6000.0,
        throttle=0.9,
        brake=0.0,
        steer=0.0,
        fuel_l=40.0,
        fuel_capacity_l=70.0,
        virtual_energy=0.8,
        delta_best=-0.1,
        sector=1,
        invalid=False,
        in_pits=False,
        position=2,
        num_vehicles=10,
        track="Test Circuit",
        car="Test GT3",
        car_class="GT3",
        session_type="practice",
        last_lap_time=0.0,
        best_lap_time=0.0,
        sector1=0.0,
        sector2=0.0,
        air_temp_c=20.0,
        track_temp_c=26.0,
        rain=0.0,
        wetness=0.0,
    )
    values.update(overrides)
    return Frame(**values)


def drive_laps(
    recorder,
    lap_times: list[float],
    track: str = "Test Circuit",
    length: float = LAP_LENGTH_M,
    car: str = "Test GT3",
    car_class: str = "GT3",
) -> None:
    """Feed complete constant-speed laps at 50 Hz into a recorder."""
    dt = 0.02
    et = 0.0
    for lap_index, lap_time in enumerate(lap_times):
        previous = lap_times[lap_index - 1] if lap_index > 0 else 0.0
        speed = length / lap_time
        lap_start = et
        lap_end = lap_start + lap_time
        distance = 0.0
        while et < lap_end - 1e-9:
            ratio = distance / length
            brake = 0.7 if 0.25 < ratio < 0.32 else 0.0
            recorder.ingest(
                make_frame(
                    et=et,
                    lap_number=lap_index,
                    lap_dist=distance,
                    speed_kmh=speed * 3.6,
                    throttle=0.0 if brake else 0.85,
                    brake=brake,
                    steer=0.3 if 0.5 < ratio < 0.6 else 0.0,
                    fuel_l=60.0 - (lap_index + ratio) * 2.5,
                    last_lap_time=previous,
                    sector1=previous / 3.0 if previous else 0.0,
                    sector2=2.0 * previous / 3.0 if previous else 0.0,
                    track=track,
                    car=car,
                    car_class=car_class,
                )
            )
            et += dt
            distance = speed * (et - lap_start)
        et = lap_end
    last = lap_times[-1]
    recorder.ingest(
        make_frame(
            et=et,
            lap_number=len(lap_times),
            lap_dist=0.0,
            last_lap_time=last,
            sector1=last / 3.0,
            sector2=2.0 * last / 3.0,
            track=track,
            car=car,
            car_class=car_class,
        )
    )


def store_session(tmp_path, laps: list[float] | None = None) -> tuple[SessionStore, dict]:
    """Record a short session and return the store and the stored session."""
    from lmu_bridge.recorder import Recorder

    store = SessionStore(tmp_path)
    recorder = Recorder(store)
    drive_laps(recorder, laps or [60.5, 61.5, 60.8])
    session_id = recorder.stats()["session_id"]
    recorder.finish()
    data = store.load(session_id)
    assert data is not None
    return store, data


def make_samples(lap_time: float = 60.0, length: float = LAP_LENGTH_M, brake_shift: float = 0.0) -> list[LapSample]:
    """Smooth lap samples with one braking zone around 900 m."""
    samples: list[LapSample] = []
    steps = 600
    for index in range(steps):
        ratio = index / steps
        distance = ratio * length
        time_s = ratio * lap_time
        in_brake = (850.0 + brake_shift) <= distance <= (1050.0 + brake_shift)
        speed = 200.0 if not in_brake else 110.0
        samples.append(
            LapSample(
                et=time_s,
                dist=distance,
                speed=speed,
                throttle=0.0 if in_brake else 0.9,
                brake=0.8 if in_brake else 0.0,
                steer=0.1,
                gear=5 if not in_brake else 3,
                rpm=6000.0,
                fuel=40.0 - 2.5 * ratio,
                ve=0.8 - 0.01 * ratio,
            )
        )
    return samples


def make_lap(lap_time: float = 60.0, lap_number: int = 1, brake_shift: float = 0.0) -> dict:
    return build_lap(
        make_samples(lap_time=lap_time, brake_shift=brake_shift),
        lap_number=lap_number,
        lap_time_s=lap_time,
        sector1_s=lap_time / 3.0,
        sector2_s=2.0 * lap_time / 3.0,
        started_at="2026-12-20T12:00:00+00:00",
    )


def make_old_lap(lap_time: float = 60.0, lap_number: int = 1) -> dict:
    """Lap in the format of the bridge before positions, tyres and fuel start/end."""
    lap = make_lap(lap_time=lap_time, lap_number=lap_number)
    for key in ("fuel_start_l", "fuel_end_l", "ve_start", "ve_end", "tyres"):
        lap.pop(key, None)
    samples = lap["samples"]
    samples.pop("pos_x", None)
    samples.pop("pos_z", None)
    return lap


def make_old_session() -> dict:
    """Complete old-style session: no tyres, no positions, no capacity fields."""
    return {
        "id": "20261201-100000-old1",
        "started_at": "2026-12-01T10:00:00+00:00",
        "ended_at": "2026-12-01T10:20:00+00:00",
        "track": "Old Circuit",
        "car": "Old GT3",
        "car_class": "GT3",
        "session_type": "practice",
        "conditions": {
            "air_temp_c": 18.0,
            "track_temp_c": 24.0,
            "rain": 0.0,
            "wetness": 0.0,
            "grip": 97,
        },
        "laps": [make_old_lap(60.0, 1), make_old_lap(61.5, 2)],
        "events": [],
    }
