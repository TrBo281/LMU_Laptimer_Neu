"""Lap data: quality rules, sector split, theoretical best and evaluation.

Everything here works on plain dicts (the JSON shape stored by ``store``), so
the dashboard, the Excel export and the tests all use the same rules.
"""

from __future__ import annotations

import math
import uuid
from bisect import bisect_left
from dataclasses import dataclass
from statistics import median

# A lap shorter than this share of the session median is a glitch.
SHORT_LAP_FACTOR = 0.6
# A lap longer than this share of the median is a slow lap (spin, tow).
SLOW_LAP_FACTOR = 1.5
# Distance jumps that no car can drive: a reset, a teleport or a tow.
MAX_DIST_DROP_M = 50.0
MAX_DIST_JUMP_M = 1500.0
MIN_LAP_FRAMES = 5
MIN_LAP_S = 20.0
MAX_LAP_S = 3600.0
# Reasons that make a lap unusable for best laps and analysis.
HARD_REASONS = frozenset({"invalidated", "teleport", "incomplete", "short"})


@dataclass(slots=True)
class LapSample:
    """One compact telemetry point inside a lap (about 25 Hz)."""

    et: float
    dist: float
    speed: float
    throttle: float
    brake: float
    steer: float
    gear: int
    rpm: float
    fuel: float = 0.44
    ve: float = 0.0
    invalid: bool = False
    in_pits: bool = False
    yellow: bool = False
    pos_x: float = 0.0
    pos_z: float = 0.0


def _ms(value: float) -> int | None:
    if value is None or value <= 0:
        return None
    return int(round(value * 1000))


def lap_median_s(laps: list[dict]) -> float | None:
    """Median lap time of the usable laps, or None while there are too few."""
    times = sorted(
        lap["lap_time_ms"] / 1000.0
        for lap in laps
        if lap.get("valid") and not lap.get("out_lap") and lap.get("lap_time_ms", 0) > 0
    )
    if len(times) < 3:
        return None
    return median(times)


def distance_jump(distances: list[float]) -> bool:
    """True when consecutive lap distances jump, so the car was moved."""
    previous = None
    for distance in distances:
        if previous is not None:
            if distance < previous - MAX_DIST_DROP_M:
                return True
            if distance > previous + MAX_DIST_JUMP_M:
                return True
        previous = distance
    return False


def lap_quality(
    samples: list[LapSample],
    *,
    lap_time_s: float,
    out_lap: bool = False,
    in_lap: bool = False,
    median_lap_s: float | None = None,
) -> list[str]:
    """Name the reasons why a lap is unusable, slow or special."""
    reasons: list[str] = []
    if out_lap:
        reasons.append("out_lap")
    if in_lap:
        reasons.append("in_lap")
    if any(sample.invalid for sample in samples):
        reasons.append("invalidated")
    if not out_lap and not in_lap and any(sample.in_pits for sample in samples):
        reasons.append("pit_lane")
    if any(sample.yellow for sample in samples):
        reasons.append("yellow")
    if distance_jump([sample.dist for sample in samples]):
        reasons.append("teleport")
    if len(samples) < MIN_LAP_FRAMES:
        reasons.append("incomplete")
    if median_lap_s and median_lap_s > 0 and lap_time_s > 0:
        if lap_time_s < median_lap_s * SHORT_LAP_FACTOR:
            reasons.append("short")
        elif lap_time_s > median_lap_s * SLOW_LAP_FACTOR:
            reasons.append("slow")
    return reasons


def lap_is_valid(reasons: list[str]) -> bool:
    return not HARD_REASONS.intersection(reasons)


def build_lap(
    samples: list[LapSample],
    *,
    lap_number: int,
    lap_time_s: float,
    sector1_s: float = 0.0,
    sector2_s: float = 0.0,
    started_at: str = "",
    position: int = 0,
    median_lap_s: float | None = None,
    out_lap: bool = False,
    in_lap: bool = False,
    tyre_samples: list[dict] | None = None,
    lap_id: str | None = None,
) -> dict:
    """Turn the samples captured between two line crossings into a lap record."""
    if not samples:
        raise ValueError("cannot build a lap without samples")

    first = samples[0]
    last = samples[-1]
    lap_id = lap_id or uuid.uuid4().hex[:12]

    # LMU reports cumulative sector times (S1, S1+S2); store durations per sector.
    s1 = sector1_s if sector1_s > 0 else 0.0
    s2_total = sector2_s if sector2_s > 0 else 0.0
    s2 = max(s2_total - s1, 0.0) if s2_total else 0.0
    s3 = (
        max(lap_time_s - s2_total, 0.0)
        if s2_total
        else max(lap_time_s - s1 - s2, 0.0)
    )

    reasons = lap_quality(
        samples,
        lap_time_s=lap_time_s,
        out_lap=out_lap,
        in_lap=in_lap,
        median_lap_s=median_lap_s,
    )
    valid = lap_is_valid(reasons) and lap_time_s > 0 and not out_lap and not in_lap

    speeds = [sample.speed for sample in samples]
    top_speed = max(speeds)
    avg_speed = sum(speeds) / len(speeds)
    fuel_used = max(first.fuel - last.fuel, 0.0)
    ve_used = max(first.ve - last.ve, 0.0)

    base_et = first.et
    sample_hz = round(len(samples) / lap_time_s, 2) if lap_time_s > 0 else 0.0
    return {
        "id": lap_id,
        "lap_number": int(lap_number),
        "lap_time_ms": int(round(lap_time_s * 1000)),
        "sector1_ms": _ms(s1),
        "sector2_ms": _ms(s2),
        "sector3_ms": _ms(s3) if lap_time_s > 0 else None,
        "valid": valid,
        "out_lap": "out_lap" in reasons,
        "in_lap": "in_lap" in reasons,
        "invalid_reasons": reasons,
        "stint_number": 1,
        "started_at": started_at,
        "top_speed_kmh": round(top_speed, 1),
        "avg_speed_kmh": round(avg_speed, 1),
        "fuel_start_l": round(first.fuel, 3),
        "fuel_end_l": round(last.fuel, 3),
        "fuel_used_l": round(fuel_used, 3),
        "ve_start": round(first.ve, 4),
        "ve_end": round(last.ve, 4),
        "ve_used": round(ve_used, 4),
        "position": int(position),
        "sample_count": len(samples),
        "sample_hz": sample_hz,
        "samples": {
            "time_s": [round(s.et - base_et, 3) for s in samples],
            "distance_m": [round(s.dist, 1) for s in samples],
            "speed_kmh": [round(s.speed, 1) for s in samples],
            "throttle": [round(max(0.0, min(1.0, s.throttle)), 3) for s in samples],
            "brake": [round(max(0.0, min(1.0, s.brake)), 3) for s in samples],
            "steer": [round(max(-1.0, min(1.0, s.steer)), 3) for s in samples],
            "gear": [int(s.gear) for s in samples],
            "rpm": [round(s.rpm, 0) for s in samples],
            "pos_x": [round(s.pos_x, 2) for s in samples],
            "pos_z": [round(s.pos_z, 2) for s in samples],
        },
        "tyres": tyre_samples or [],
    }


def theoretical_best(laps: list[dict]) -> dict[str, int | None]:
    """Sum of the best individual sectors across the supplied laps."""
    valid = [
        lap for lap in laps if lap.get("valid") and not lap.get("out_lap") and lap.get("lap_time_ms", 0) > 0
    ]
    if not valid:
        return {"time_ms": None, "sector1_ms": None, "sector2_ms": None, "sector3_ms": None}

    def best(field: str) -> int | None:
        values = [lap[field] for lap in valid if lap.get(field)]
        return min(values) if values else None

    s1 = best("sector1_ms")
    s2 = best("sector2_ms")
    s3 = best("sector3_ms")
    if s1 is None or s2 is None or s3 is None:
        return {"time_ms": None, "sector1_ms": s1, "sector2_ms": s2, "sector3_ms": s3}
    return {"time_ms": s1 + s2 + s3, "sector1_ms": s1, "sector2_ms": s2, "sector3_ms": s3}


def consistency(laps: list[dict]) -> dict[str, float | int | None]:
    """Mean and standard deviation of valid lap times (ms)."""
    times = [
        lap["lap_time_ms"]
        for lap in laps
        if lap.get("valid") and not lap.get("out_lap") and lap.get("lap_time_ms", 0) > 0
    ]
    if not times:
        return {"count": 0, "mean_ms": None, "stddev_ms": None, "best_ms": None}
    mean = sum(times) / len(times)
    variance = sum((t - mean) ** 2 for t in times) / len(times)
    return {
        "count": len(times),
        "mean_ms": round(mean, 1),
        "stddev_ms": round(math.sqrt(variance), 1),
        "best_ms": min(times),
    }


def lap_rows(laps: list[dict]) -> list[dict]:
    """Lap records without their sample arrays (for tables and JSON APIs)."""
    rows = []
    for lap in laps:
        rows.append(
            {key: value for key, value in lap.items() if key not in ("samples", "tyres")}
        )
    return rows


def evaluate_session(session: dict) -> dict:
    """Lap time evaluation of one session: best, ideal lap, consistency, deltas."""
    laps = session.get("laps", [])
    usable = [
        lap for lap in laps if lap.get("valid") and not lap.get("out_lap") and lap.get("lap_time_ms", 0) > 0
    ]
    best = min(usable, key=lambda lap: lap["lap_time_ms"]) if usable else None
    best_ms = best["lap_time_ms"] if best else None
    theoretical = theoretical_best(laps)
    if theoretical["time_ms"] is not None and best_ms is not None:
        # Sector rounding can make the sum 1 ms lower than the best real lap.
        theoretical["time_ms"] = max(theoretical["time_ms"], best_ms)
    stats = consistency(laps)

    rows = []
    for lap in lap_rows(laps):
        delta = None
        if best_ms is not None and lap.get("lap_time_ms", 0) > 0:
            delta = lap["lap_time_ms"] - best_ms
        row = dict(lap)
        row["delta_to_best_ms"] = delta
        row["is_best"] = best is not None and lap["id"] == best["id"]
        rows.append(row)

    return {
        "session": {
            key: session.get(key)
            for key in (
                "id",
                "track",
                "car",
                "car_class",
                "session_type",
                "started_at",
                "ended_at",
                "conditions",
            )
        },
        "best_lap_id": best["id"] if best else None,
        "best_lap_ms": best_ms,
        "theoretical_best_ms": theoretical["time_ms"],
        "theoretical_sectors_ms": {
            "sector1_ms": theoretical["sector1_ms"],
            "sector2_ms": theoretical["sector2_ms"],
            "sector3_ms": theoretical["sector3_ms"],
        },
        "average_ms": stats["mean_ms"],
        "stddev_ms": stats["stddev_ms"],
        "valid_count": stats["count"],
        "lap_count": len(laps),
        "laps": rows,
    }


def time_at_distance(samples: dict, distance: float) -> float | None:
    """Interpolated lap time (s) at a distance, or None outside the trace."""
    distances = samples.get("distance_m", [])
    times = samples.get("time_s", [])
    if not distances or len(distances) != len(times):
        return None
    if distance < distances[0] or distance > distances[-1]:
        return None
    idx = bisect_left(distances, distance)
    if idx == 0:
        return times[0]
    if idx >= len(distances):
        return times[-1]
    d0, d1 = distances[idx - 1], distances[idx]
    t0, t1 = times[idx - 1], times[idx]
    if d1 == d0:
        return t1
    ratio = (distance - d0) / (d1 - d0)
    return t0 + (t1 - t0) * ratio


def channel_at_distance(samples: dict, channel: str, distance: float) -> float | None:
    """Interpolated channel value at a distance."""
    distances = samples.get("distance_m", [])
    values = samples.get(channel, [])
    if not distances or len(distances) != len(values):
        return None
    if distance < distances[0] or distance > distances[-1]:
        return None
    idx = bisect_left(distances, distance)
    if idx == 0:
        return float(values[0])
    if idx >= len(distances):
        return float(values[-1])
    d0, d1 = distances[idx - 1], distances[idx]
    v0, v1 = values[idx - 1], values[idx]
    if d1 == d0:
        return float(v1)
    ratio = (distance - d0) / (d1 - d0)
    return float(v0 + (v1 - v0) * ratio)
