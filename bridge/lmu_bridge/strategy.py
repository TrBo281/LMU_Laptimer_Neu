"""Race strategy helpers: fuel, virtual energy and tyre analysis per session."""

from __future__ import annotations

from statistics import median

from .laps import evaluate_session

WHEEL_NAMES = ("VL", "VR", "HL", "HR")
DEFAULT_TANK_L = 70.0
# Generic temperature window for dry tyres in degrees Celsius.
OPTIMAL_TEMP_C = (75.0, 105.0)


def _usable(laps: list[dict]) -> list[dict]:
    usable = [
        lap
        for lap in laps
        if lap.get("valid") and not lap.get("out_lap") and lap.get("lap_time_ms", 0) > 0
    ]
    return usable or [lap for lap in laps if lap.get("lap_time_ms", 0) > 0]


def fuel_summary(session: dict) -> dict:
    laps = _usable(session.get("laps", []))
    with_fuel = [lap["fuel_used_l"] for lap in laps if lap.get("fuel_used_l", 0) > 0]
    with_ve = [lap["ve_used"] for lap in laps if lap.get("ve_used", 0) > 0]
    capacity_stored = float(session.get("fuel_capacity_l") or 0.0)
    capacity = capacity_stored or DEFAULT_TANK_L

    last_lap = laps[-1] if laps else None
    remaining = None
    if last_lap is not None and last_lap.get("fuel_end_l") is not None:
        remaining = round(float(last_lap["fuel_end_l"]), 3)
    avg_fuel = round(sum(with_fuel) / len(with_fuel), 3) if with_fuel else None
    avg_ve = round(sum(with_ve) / len(with_ve), 4) if with_ve else None
    ve_remaining = None
    if last_lap is not None and last_lap.get("ve_end") is not None:
        ve_remaining = round(float(last_lap["ve_end"]), 4)

    return {
        "capacity_l": round(capacity, 2),
        "capacity_known": capacity_stored > 0,
        "remaining_known": remaining is not None,
        "per_lap_l": [round(value, 3) for value in with_fuel],
        "avg_l": avg_fuel,
        "median_l": round(median(with_fuel), 3) if with_fuel else None,
        "last_l": round(with_fuel[-1], 3) if with_fuel else None,
        "remaining_l": remaining,
        "laps_left": round(remaining / avg_fuel, 1) if remaining is not None and avg_fuel else None,
        "ve_per_lap": [round(value, 4) for value in with_ve],
        "ve_avg": avg_ve,
        "ve_remaining": ve_remaining,
        "ve_laps_left": round(ve_remaining / avg_ve, 1) if ve_remaining is not None and avg_ve else None,
    }


def tyre_summary(session: dict) -> list[dict]:
    """Per-lap tyre analysis: average temperatures, pressure, wear and brakes."""
    rows: list[dict] = []
    for lap in session.get("laps", []):
        snapshots = lap.get("tyres") or []
        if not snapshots:
            continue
        wheel_data: list[dict] = []
        for index in range(4):
            entries = [snap["wheels"][index] for snap in snapshots if len(snap.get("wheels", [])) > index]
            if not entries:
                continue
            count = len(entries)
            wear_start = entries[0].get("wear", 0.0)
            wear_end = entries[-1].get("wear", 0.0)
            brake_temps = [entry.get("brake_temp_c", 0.0) for entry in entries]
            wheel_data.append(
                {
                    "name": WHEEL_NAMES[index],
                    "compound": entries[-1].get("compound", ""),
                    "temp_left_c": round(sum(e.get("temp_left_c", 0.0) for e in entries) / count, 1),
                    "temp_center_c": round(sum(e.get("temp_center_c", 0.0) for e in entries) / count, 1),
                    "temp_right_c": round(sum(e.get("temp_right_c", 0.0) for e in entries) / count, 1),
                    "pressure_kpa": round(sum(e.get("pressure_kpa", 0.0) for e in entries) / count, 1),
                    "wear_start": round(wear_start, 4),
                    "wear_end": round(wear_end, 4),
                    "wear_delta_pct": round((wear_end - wear_start) * 100.0, 2),
                    "brake_temp_avg_c": round(sum(brake_temps) / count, 1),
                    "brake_temp_max_c": round(max(brake_temps), 1),
                }
            )
        if not wheel_data:
            continue
        rows.append(
            {
                "lap_id": lap.get("id", ""),
                "lap_number": lap.get("lap_number", 0),
                "valid": bool(lap.get("valid")),
                "compound": wheel_data[0].get("compound", ""),
                "samples": len(snapshots),
                "wheels": wheel_data,
            }
        )
    return rows


def build_strategy(session: dict) -> dict:
    evaluation = evaluate_session(session)
    return {
        "session": evaluation["session"],
        "fuel": fuel_summary(session),
        "tyres": tyre_summary(session),
        "optimal_temp_c": list(OPTIMAL_TEMP_C),
    }
