"""Telemetry evaluation: compare two laps corner by corner.

The comparison works on a common distance grid. It returns the channels for
the graphs (speed, throttle, brake, steer, gear), the time delta trace, track
segments with time loss and braking zones with braking points and minimum
speeds.
"""

from __future__ import annotations

from .laps import channel_at_distance, time_at_distance

BRAKE_ON = 0.15
BRAKE_MERGE_M = 25.0
BRAKE_MIN_SPAN_M = 8.0
DEFAULT_STEP_M = 5.0
DEFAULT_SEGMENTS = 20


def _clamped(values: list[float], target: float) -> float:
    """Extrapolate outside the trace with the nearest edge speed (m/s)."""
    if len(values) < 2:
        return 0.0
    if target <= values[0]:
        step = max(values[1] - values[0], 0.1)
        return max(0.0, values[0] - (values[0] - target) * 0.5 / step)
    if target >= values[-1]:
        step = max(values[-1] - values[-2], 0.1)
        return values[-1] + (target - values[-1]) * 0.5 / step
    return target


def _time_at(samples: dict, distance: float) -> float:
    """Lap time (s) at a distance, interpolated and clamped to the trace."""
    value = time_at_distance(samples, distance)
    if value is not None:
        return value
    distances = samples.get("distance_m", [])
    times = samples.get("time_s", [])
    speeds = samples.get("speed_kmh", [])
    if not distances or not times:
        return 0.0
    if distance < distances[0]:
        speed = max(speeds[0] / 3.6, 1.0) if speeds else 30.0
        return times[0] - (distances[0] - distance) / speed
    speed = max(speeds[-1] / 3.6, 1.0) if speeds else 30.0
    return times[-1] + (distance - distances[-1]) / speed


def _channel(samples: dict, channel: str, distance: float, digits: int = 3) -> float | None:
    value = channel_at_distance(samples, channel, distance)
    if value is None:
        values = samples.get(channel, [])
        if not values:
            return None
        value = float(values[0] if distance < samples["distance_m"][0] else values[-1])
    return round(value, digits)


def _count(samples: dict, channel: str, distance: float) -> float | None:
    value = channel_at_distance(samples, channel, distance)
    if value is None:
        values = samples.get(channel, [])
        if not values:
            return None
        value = float(values[0] if distance < samples["distance_m"][0] else values[-1])
    return value


def _lap_meta(lap: dict) -> dict:
    return {key: value for key, value in lap.items() if key != "samples"}


def pick_laps(session: dict, ref_id: str = "", lap_id: str = "") -> tuple[dict | None, dict | None]:
    """Choose the reference lap and the comparison lap for a session."""
    laps = [lap for lap in session.get("laps", []) if lap.get("samples")]
    if not laps:
        return None, None
    by_id = {lap["id"]: lap for lap in laps}
    usable = sorted(
        (lap for lap in laps if lap.get("valid") and not lap.get("out_lap") and lap.get("lap_time_ms", 0) > 0),
        key=lambda lap: lap["lap_time_ms"],
    )
    fallback = usable or sorted(laps, key=lambda lap: lap.get("lap_number", 0))

    ref = by_id.get(ref_id) or (fallback[0] if fallback else None)
    if lap_id and lap_id in by_id:
        target = by_id[lap_id]
    elif ref is not None:
        others = [lap for lap in fallback if lap is not ref]
        target = others[0] if others else ref
    else:
        target = None
    return ref, target


def _segments(ref: dict, target: dict, start: float, end: float, count: int) -> list[dict]:
    length = end - start
    if length <= 0 or count <= 0:
        return []
    segments = []
    for index in range(count):
        seg_start = start + length * index / count
        seg_end = start + length * (index + 1) / count
        ref_time = _time_at(ref["samples"], seg_end) - _time_at(ref["samples"], seg_start)
        target_time = _time_at(target["samples"], seg_end) - _time_at(target["samples"], seg_start)
        segments.append(
            {
                "index": index + 1,
                "start_m": round(seg_start, 1),
                "end_m": round(seg_end, 1),
                "ref_time_s": round(ref_time, 4),
                "target_time_s": round(target_time, 4),
                "delta_s": round(target_time - ref_time, 4),
            }
        )
    return segments


def _brake_runs(samples: dict) -> list[tuple[float, float, float]]:
    """Braking zones of one lap: (start_m, end_m, max_brake)."""
    runs: list[list[float]] = []
    for distance, brake in zip(samples.get("distance_m", []), samples.get("brake", [])):
        if brake < BRAKE_ON:
            continue
        if runs and distance - runs[-1][1] <= BRAKE_MERGE_M:
            runs[-1][1] = distance
            runs[-1][2] = max(runs[-1][2], brake)
        else:
            runs.append([distance, distance, brake])
    return [
        (start, end, peak)
        for start, end, peak in runs
        if end - start >= BRAKE_MIN_SPAN_M and peak >= 0.3
    ]


def _brake_point(samples: dict, window_start: float, zone_end: float) -> float | None:
    for distance, brake in zip(samples.get("distance_m", []), samples.get("brake", [])):
        if distance < window_start:
            continue
        if distance > zone_end:
            break
        if brake >= BRAKE_ON:
            return distance
    return None


def _min_speed(samples: dict, start: float, end: float) -> float | None:
    values = [
        speed
        for distance, speed in zip(samples.get("distance_m", []), samples.get("speed_kmh", []))
        if start <= distance <= end
    ]
    return min(values) if values else None


def _braking_zones(ref: dict, target: dict, start: float, end: float) -> list[dict]:
    ref_samples = ref["samples"]
    target_samples = target["samples"]
    zones = []
    for zone_start, zone_end, _peak in _brake_runs(ref_samples):
        if zone_end < start or zone_start > end:
            continue
        window_start = max(start, zone_start - 100.0)
        ref_bp = _brake_point(ref_samples, window_start, zone_end)
        target_bp = _brake_point(target_samples, window_start, zone_end)
        ref_min = _min_speed(ref_samples, zone_start, zone_end)
        target_min = _min_speed(target_samples, zone_start, zone_end)
        ref_time = _time_at(ref_samples, zone_end) - _time_at(ref_samples, zone_start)
        target_time = _time_at(target_samples, zone_end) - _time_at(target_samples, zone_start)
        zones.append(
            {
                "start_m": round(zone_start, 1),
                "end_m": round(zone_end, 1),
                "ref_brake_point_m": round(ref_bp, 1) if ref_bp is not None else None,
                "target_brake_point_m": round(target_bp, 1) if target_bp is not None else None,
                "brake_point_diff_m": (
                    round(target_bp - ref_bp, 1)
                    if ref_bp is not None and target_bp is not None
                    else None
                ),
                "ref_min_speed_kmh": round(ref_min, 1) if ref_min is not None else None,
                "target_min_speed_kmh": round(target_min, 1) if target_min is not None else None,
                "delta_s": round(target_time - ref_time, 4),
            }
        )
    return zones


def compare_laps(
    ref: dict,
    target: dict,
    *,
    step_m: float = DEFAULT_STEP_M,
    segment_count: int = DEFAULT_SEGMENTS,
) -> dict:
    """Compare a target lap against a reference lap on a distance grid."""
    ref_samples = ref["samples"]
    target_samples = target["samples"]
    ref_dist = ref_samples.get("distance_m", [])
    target_dist = target_samples.get("distance_m", [])
    if len(ref_dist) < 2 or len(target_dist) < 2:
        return {
            "ref": _lap_meta(ref),
            "target": _lap_meta(target),
            "length_m": 0.0,
            "distance_m": [],
            "ref_channels": {},
            "target_channels": {},
            "delta_s": [],
            "segments": [],
            "braking_zones": [],
            "total_delta_s": 0.0,
            "grid_start_m": 0.0,
        }

    start = max(ref_dist[0], target_dist[0])
    end = min(ref_dist[-1], target_dist[-1])
    if end <= start:
        end = max(ref_dist[-1], target_dist[-1])
        start = min(ref_dist[0], target_dist[0])

    distances: list[float] = []
    ref_channels: dict[str, list[float | None]] = {
        "speed_kmh": [],
        "throttle": [],
        "brake": [],
        "steer": [],
        "gear": [],
        "pos_x": [],
        "pos_z": [],
    }
    target_channels: dict[str, list[float | None]] = {key: [] for key in ref_channels}
    delta: list[float] = []

    step = max(1.0, float(step_m))
    distance = round(start, 1)
    # Keep the grid bounded for very long laps.
    max_points = 4000
    if (end - start) / step > max_points:
        step = (end - start) / max_points
    while distance <= end + 1e-6:
        distances.append(round(distance, 1))
        for channel in ref_channels:
            digits = 1 if channel in ("speed_kmh", "gear", "pos_x", "pos_z") else 3
            ref_channels[channel].append(_channel(ref_samples, channel, distance, digits))
            target_channels[channel].append(_channel(target_samples, channel, distance, digits))
        delta.append(round(_time_at(target_samples, distance) - _time_at(ref_samples, distance), 4))
        distance += step

    segments = _segments(ref, target, start, end, segment_count)
    zones = _braking_zones(ref, target, start, end)
    total_delta = (target.get("lap_time_ms", 0) - ref.get("lap_time_ms", 0)) / 1000.0

    return {
        "ref": _lap_meta(ref),
        "target": _lap_meta(target),
        "length_m": round(end, 1),
        "grid_start_m": round(start, 1),
        "step_m": round(step, 3),
        "distance_m": distances,
        "ref_channels": ref_channels,
        "target_channels": target_channels,
        "delta_s": delta,
        "segments": segments,
        "braking_zones": zones,
        "total_delta_s": round(total_delta, 3),
    }
