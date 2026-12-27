"""Session debrief: where time is lost, sector matrix, pace and a short report.

Works on the stored session dict (the same plain JSON shape as ``laps`` and
``strategy``), so the dashboard and the tests use the same numbers.
"""

from __future__ import annotations

from statistics import mean, median

from .analysis import compare_laps
from .laps import evaluate_session
from .strategy import fuel_summary, tyre_forecast

SEGMENT_COUNT = 20
# Below this average loss a section is not worth a tip.
TIP_MIN_LOSS_S = 0.03
# A strength has to gain at least this much per lap.
STRENGTH_MIN_GAIN_S = 0.02
# Consistency grade: standard deviation as share of the average lap time.
GRADE_LIMITS = ((0.0035, "Sehr konstant", "ok"), (0.008, "Konstant", "ok"), (0.015, "Schwankend", "warn"))
GRADE_LAST = ("Unruhig", "bad")
BRAKE_ON = 0.15
FULL_THROTTLE = 0.85
# Look this far before a section for the braking point.
BRAKE_WINDOW_M = 120.0
SECTOR_KEYS = ("sector1_ms", "sector2_ms", "sector3_ms")
SECTOR_STATES = ((100, "near"), (300, "loss"))


def _num(value: float, digits: int = 2) -> str:
    """German decimal comma for text in the report."""
    return f"{value:.{digits}f}".replace(".", ",")


def _clock(ms: int | float | None) -> str:
    if not ms or ms <= 0:
        return "–"
    minutes, rest = divmod(int(round(ms)), 60000)
    return f"{minutes}:{rest / 1000:06.3f}"


def _session_meta(session: dict) -> dict:
    return {
        key: session.get(key)
        for key in ("id", "track", "car", "car_class", "session_type", "started_at")
    }


def _samples(lap: dict) -> dict:
    samples = lap.get("samples")
    return samples if isinstance(samples, dict) else {}


def _is_clean(lap: dict) -> bool:
    return (
        bool(lap.get("valid"))
        and not lap.get("out_lap")
        and not lap.get("in_lap")
        and lap.get("lap_time_ms", 0) > 0
    )


def consistency_grade(stddev_ms: float | None, average_ms: float | None) -> dict | None:
    """Rate the lap time spread: standard deviation as share of the average."""
    if stddev_ms is None or not average_ms or average_ms <= 0:
        return None
    share = stddev_ms / average_ms
    for limit, label, tone in GRADE_LIMITS:
        if share <= limit:
            return {"label": label, "tone": tone, "share": round(share, 4)}
    label, tone = GRADE_LAST
    return {"label": label, "tone": tone, "share": round(share, 4)}


# -- corners and sections ---------------------------------------------------

def _brake_point(samples: dict, start: float, end: float) -> float | None:
    for distance, brake in zip(samples.get("distance_m", []), samples.get("brake", [])):
        if distance is None:
            continue
        if distance < start:
            continue
        if distance > end:
            return None
        if (brake or 0.0) >= BRAKE_ON:
            return float(distance)
    return None


def _min_speed(samples: dict, start: float, end: float) -> float | None:
    values = [
        float(speed)
        for distance, speed in zip(samples.get("distance_m", []), samples.get("speed_kmh", []))
        if distance is not None and start <= distance <= end and speed is not None
    ]
    return min(values) if values else None


def _throttle_point(samples: dict, start: float, end: float) -> float | None:
    """Distance after the apex where the driver is back on full throttle."""
    distances = samples.get("distance_m", [])
    speeds = samples.get("speed_kmh", [])
    throttles = samples.get("throttle", [])
    if not distances or len(distances) != len(speeds) or len(distances) != len(throttles):
        return None
    indices = [
        index
        for index, distance in enumerate(distances)
        if distance is not None and start <= distance <= end
    ]
    if not indices:
        return None
    apex = min(indices, key=lambda index: speeds[index] if speeds[index] is not None else 1e9)
    for index in range(apex, len(distances)):
        distance = distances[index]
        if distance is None:
            continue
        if distance > end + 150.0:
            break
        if (throttles[index] or 0.0) >= FULL_THROTTLE and distance >= distances[apex]:
            return float(distance)
    return None


def _segment_tip(row: dict) -> tuple[str, str]:
    """Name the most likely reason for the time loss in one section."""
    brake = row.get("brake_diff_m")
    vmin = row.get("min_speed_diff_kmh")
    throttle = row.get("throttle_diff_m")
    if brake is not None and brake <= -5.0:
        return "brake", f"Später bremsen: im Schnitt {abs(brake):.0f} m früher gebremst als die Bestrunde."
    if vmin is not None and vmin <= -1.5:
        return "speed", f"Mehr Kurvenspeed: im Schnitt {abs(vmin):.0f} km/h langsamer im Scheitel."
    if throttle is not None and throttle >= 5.0:
        return "throttle", f"Früher aufs Gas: im Schnitt {throttle:.0f} m später als die Bestrunde."
    if brake is not None and brake >= 5.0 and vmin is not None and vmin <= -1.0:
        return "brake", (
            f"Späte Bremse kostet: {brake:.0f} m später gebremst, aber {abs(vmin):.0f} km/h langsamer im Scheitel."
        )
    return "general", "Kein klarer Unterschied bei Bremsen oder Gas – Eingaben mit der Bestrunde vergleichen."


def _compare_segments(best: dict, others: list[dict]) -> list[dict]:
    """Average time loss per section of the lap over all comparison laps."""
    if not others:
        return []
    ref_samples = _samples(best)
    base_segments: list[dict] | None = None
    buckets: dict[int, dict[str, list[float]]] = {}
    for lap in others:
        try:
            result = compare_laps(best, lap, step_m=10.0, segment_count=SEGMENT_COUNT)
        except (TypeError, ValueError, KeyError):
            # A broken sample value in one lap must not stop the whole debrief.
            continue
        segments = result.get("segments") or []
        if not segments:
            continue
        if base_segments is None:
            base_segments = segments
        samples = _samples(lap)
        for segment in segments:
            index = segment["index"] - 1
            bucket = buckets.setdefault(
                index, {"delta": [], "brake": [], "min": [], "throttle": []}
            )
            bucket["delta"].append(segment["delta_s"])
            start, end = segment["start_m"], segment["end_m"]
            window = max(start - BRAKE_WINDOW_M, 0.0)
            ref_bp = _brake_point(ref_samples, window, end)
            lap_bp = _brake_point(samples, window, end)
            if ref_bp is not None and lap_bp is not None:
                bucket["brake"].append(lap_bp - ref_bp)
            ref_min = _min_speed(ref_samples, start, end)
            lap_min = _min_speed(samples, start, end)
            if ref_min is not None and lap_min is not None:
                bucket["min"].append(lap_min - ref_min)
            ref_tp = _throttle_point(ref_samples, start, end)
            lap_tp = _throttle_point(samples, start, end)
            if ref_tp is not None and lap_tp is not None:
                bucket["throttle"].append(lap_tp - ref_tp)
    if base_segments is None:
        return []
    rows: list[dict] = []
    for index, segment in enumerate(base_segments):
        bucket = buckets.get(index, {})
        deltas = bucket.get("delta") or [0.0]
        row = {
            "index": segment["index"],
            "start_m": segment["start_m"],
            "end_m": segment["end_m"],
            "ref_time_s": segment["ref_time_s"],
            "avg_loss_s": round(mean(deltas), 3),
            "max_loss_s": round(max(deltas), 3),
            "best_gain_s": round(min(deltas), 3),
            "losses": sum(1 for value in deltas if value > 0.02),
            "lap_count": len(deltas),
            "brake_diff_m": round(mean(bucket["brake"]), 1) if bucket.get("brake") else None,
            "min_speed_diff_kmh": round(mean(bucket["min"]), 1) if bucket.get("min") else None,
            "throttle_diff_m": round(mean(bucket["throttle"]), 1) if bucket.get("throttle") else None,
        }
        kind, tip = _segment_tip(row)
        row["tip_kind"] = kind
        row["tip"] = tip
        rows.append(row)
    return rows


def _baseline(segments: list[dict]) -> float:
    """Typical loss per section. A lap that is slower everywhere has no weak spot."""
    if not segments:
        return 0.0
    return median(segment["avg_loss_s"] for segment in segments)


def _top_losses(segments: list[dict], baseline: float) -> list[dict]:
    # A section only counts when it clearly stands out from the typical section.
    ranked = [
        segment
        for segment in segments
        if segment["avg_loss_s"] >= TIP_MIN_LOSS_S
        and segment["avg_loss_s"] - baseline >= TIP_MIN_LOSS_S
    ]
    ranked.sort(key=lambda segment: segment["avg_loss_s"], reverse=True)
    return ranked[:3]


def _strength(segments: list[dict], baseline: float) -> dict | None:
    if not segments:
        return None
    best = min(segments, key=lambda segment: segment["avg_loss_s"])
    if best["avg_loss_s"] <= -STRENGTH_MIN_GAIN_S and best["avg_loss_s"] <= baseline - STRENGTH_MIN_GAIN_S:
        return best
    return None


# -- sectors, pace, map -----------------------------------------------------

def _sector_matrix(laps: list[dict], reference: list[dict], best_lap: dict | None) -> dict:
    """Sector times of every timed lap, coloured by the gap to the sector best."""
    timed = sorted(
        (lap for lap in laps if lap.get("lap_time_ms", 0) > 0),
        key=lambda lap: lap.get("lap_number", 0),
    )
    sectors: list[dict] = []
    for index, key in enumerate(SECTOR_KEYS):
        entries = [(lap[key], lap) for lap in reference if lap.get(key)]
        if entries:
            best_ms, holder = min(entries, key=lambda item: item[0])
            avg_ms = mean(value for value, _ in entries)
            sectors.append(
                {
                    "index": index + 1,
                    "best_ms": int(best_ms),
                    "best_lap": holder.get("lap_number"),
                    "avg_ms": round(avg_ms, 1),
                    "loss_ms": round(avg_ms - best_ms, 1),
                }
            )
        else:
            sectors.append(
                {"index": index + 1, "best_ms": None, "best_lap": None, "avg_ms": None, "loss_ms": None}
            )
    best_ms = best_lap.get("lap_time_ms") if best_lap else None
    rows: list[dict] = []
    for lap in timed:
        cells: list[dict] = []
        for index, key in enumerate(SECTOR_KEYS):
            ms = lap.get(key)
            sector_best = sectors[index]["best_ms"]
            if ms is None or sector_best is None:
                cells.append({"ms": ms, "delta_ms": None, "state": "none"})
                continue
            delta = int(round(ms - sector_best))
            state = "best"
            if delta > 0:
                state = "heavy"
                for limit, name in SECTOR_STATES:
                    if delta <= limit:
                        state = name
                        break
            cells.append({"ms": int(ms), "delta_ms": delta, "state": state})
        rows.append(
            {
                "lap_id": lap.get("id", ""),
                "lap_number": lap.get("lap_number", 0),
                "lap_time_ms": int(lap.get("lap_time_ms", 0)),
                "valid": bool(lap.get("valid")),
                "is_best": best_lap is not None and lap.get("id") == best_lap.get("id"),
                "delta_to_best_ms": int(lap["lap_time_ms"] - best_ms) if best_ms else None,
                "sectors": cells,
            }
        )
    return {"sectors": sectors, "laps": rows}


def _pace(laps: list[dict], best_ms: int | None) -> tuple[list[dict], float | None]:
    """Lap time series with a rolling average over the last three valid laps."""
    timed = sorted(
        (lap for lap in laps if lap.get("lap_time_ms", 0) > 0),
        key=lambda lap: lap.get("lap_number", 0),
    )
    series: list[dict] = []
    recent: list[int] = []
    rolling_values: list[float] = []
    for lap in timed:
        ms = int(lap["lap_time_ms"])
        valid = _is_clean(lap)
        rolling = None
        if valid:
            recent.append(ms)
            recent = recent[-3:]
            if len(recent) == 3:
                rolling = round(mean(recent), 1)
                rolling_values.append(rolling)
        series.append(
            {
                "lap_number": lap.get("lap_number", 0),
                "lap_time_ms": ms,
                "valid": valid,
                "delta_to_best_ms": int(ms - best_ms) if best_ms else None,
                "rolling3_ms": rolling,
            }
        )
    return series, (min(rolling_values) if rolling_values else None)


def _map_data(lap: dict | None) -> dict | None:
    """Track outline from the best lap, thinned to about 400 points."""
    if lap is None:
        return None
    samples = _samples(lap)
    xs = samples.get("pos_x") or []
    zs = samples.get("pos_z") or []
    distances = samples.get("distance_m") or []
    count = min(len(xs), len(zs), len(distances))
    if count < 10:
        return None
    xs, zs, distances = xs[:count], zs[:count], distances[:count]
    if any(value is None for value in xs) or any(value is None for value in zs):
        return None
    if max(xs) - min(xs) < 5 or max(zs) - min(zs) < 5:
        return None
    step = max(1, count // 400)
    indices = list(range(0, count, step))
    if indices[-1] != count - 1:
        indices.append(count - 1)
    return {
        "distance_m": [round(float(distances[index]), 1) for index in indices],
        "x": [round(float(xs[index]), 1) for index in indices],
        "z": [round(float(zs[index]), 1) for index in indices],
    }


def _distance_km(timed: list[dict], session: dict) -> float:
    total = 0.0
    fallback = float(session.get("track_length_m") or 0.0)
    for lap in timed:
        distances = _samples(lap).get("distance_m") or []
        if len(distances) >= 2 and distances[-1] and distances[-1] > 0:
            total += float(distances[-1])
        else:
            total += fallback
    return round(total / 1000.0, 2)


# -- report -----------------------------------------------------------------

def _report(
    *,
    best: dict,
    best_ms: int,
    potential_ms: int | None,
    theoretical_ms: int | None,
    average_ms: float | None,
    stddev_ms: float | None,
    grade: dict | None,
    valid_count: int,
    clean: bool,
    best3_ms: float | None,
    top_losses: list[dict],
    strength: dict | None,
    others: list[dict],
    matrix: dict,
    tyre: dict,
    fuel: dict,
) -> list[str]:
    lines: list[str] = []
    first = f"Bestzeit: {_clock(best_ms)} in Runde {best.get('lap_number', 0)}."
    if potential_ms is not None and theoretical_ms and potential_ms > 0:
        first += f" Theoretische Bestzeit: {_clock(theoretical_ms)} – Potenzial {_num(potential_ms / 1000.0, 3)} s."
    lines.append(first)
    if average_ms and stddev_ms is not None:
        count_text = "1 gültige Runde" if valid_count == 1 else f"{valid_count} gültige Runden"
        line = f"Durchschnitt {_clock(average_ms)} ({count_text})"
        # The spread of one or two laps says nothing about consistency.
        if grade:
            line += f", Konstanz {_num(stddev_ms / 1000.0, 2)} s ({grade['label']})"
        line += "."
        if best3_ms is not None:
            line += f" Bester 3-Runden-Schnitt: {_clock(best3_ms)}."
        lines.append(line)
    if not clean:
        lines.append("Keine gültige Runde aufgezeichnet – die Analyse nutzt alle Runden mit Zeit.")
    if top_losses:
        for segment in top_losses:
            lines.append(
                f"Abschnitt {segment['index']} ({segment['start_m']:.0f}–{segment['end_m']:.0f} m): "
                f"Ø {_num(segment['avg_loss_s'], 2)} s Verlust pro Runde. {segment['tip']}"
            )
    elif others:
        lines.append("Keine größeren Zeitverluste: Alle Abschnitte liegen im Schnitt dicht an der Bestrunde.")
    else:
        lines.append("Nur eine Runde mit Telemetrie – fahre mehr Runden für Abschnitts-Tipps.")
    if strength is not None:
        lines.append(
            f"Stärke: Abschnitt {strength['index']} ({strength['start_m']:.0f}–{strength['end_m']:.0f} m) "
            f"ist im Schnitt {_num(abs(strength['avg_loss_s']), 2)} s schneller als die Bestrunde."
        )
    sector_texts = [
        f"S{sector['index']} {_clock(sector['best_ms'])} (Runde {sector['best_lap']})"
        for sector in matrix.get("sectors", [])
        if sector.get("best_ms")
    ]
    if sector_texts:
        lines.append("Sektor-Bestzeiten: " + ", ".join(sector_texts) + ".")
    if tyre.get("has_data"):
        line = (
            f"Reifen: aktuell {_num(float(tyre['wear_now_pct']), 1)} % Verschleiß, "
            f"Ø {_num(tyre['wear_per_lap_pct'], 2)} % pro Runde"
            if tyre.get("wear_per_lap_pct") is not None
            else f"Reifen: aktuell {_num(float(tyre['wear_now_pct']), 1)} % Verschleiß"
        )
        if tyre.get("laps_left") is not None:
            line += f" – reicht noch für etwa {tyre['laps_left']:.0f} Runden bis {tyre['limit_pct']:.0f} %."
        else:
            line += "."
        lines.append(line)
    else:
        lines.append("Keine Reifendaten aufgezeichnet.")
    if fuel.get("avg_l") is not None:
        lines.append(f"Kraftstoff: Ø {_num(fuel['avg_l'], 2)} l pro Runde.")
    return lines


# -- public API -------------------------------------------------------------

def build_debrief(session: dict) -> dict:
    """Full session debrief: losses, tips, sector matrix, pace and report."""
    laps = [lap for lap in (session.get("laps") or []) if isinstance(lap, dict)]
    timed = [lap for lap in laps if (lap.get("lap_time_ms") or 0) > 0]
    if not timed:
        return {"available": False, "reason": "no laps", "session": _session_meta(session)}

    evaluation = evaluate_session(session)
    with_samples = [lap for lap in timed if _samples(lap)]
    clean = [lap for lap in with_samples if _is_clean(lap)]
    usable = clean or with_samples
    if usable:
        best = min(usable, key=lambda lap: lap["lap_time_ms"])
    else:
        valid_timed = [lap for lap in timed if lap.get("valid")] or timed
        best = min(valid_timed, key=lambda lap: lap["lap_time_ms"])
    best_id = best.get("id")
    others = [lap for lap in usable if lap.get("id") != best_id]

    best_ms = int(best["lap_time_ms"])
    theoretical_ms = evaluation.get("theoretical_best_ms")
    potential_ms = (
        max(int(theoretical_ms) - best_ms, 0)
        if theoretical_ms is not None and theoretical_ms > best_ms
        else (0 if theoretical_ms is not None else None)
    )
    average_ms = evaluation.get("average_ms")
    stddev_ms = evaluation.get("stddev_ms")
    valid_count = int(evaluation.get("valid_count") or 0)
    # The spread of a single lap or two laps says nothing about consistency.
    grade = consistency_grade(stddev_ms, average_ms) if valid_count >= 3 else None

    pace, best3_ms = _pace(laps, best_ms)
    segments = _compare_segments(best, others)
    baseline = _baseline(segments)
    top_losses = _top_losses(segments, baseline)
    strength = _strength(segments, baseline)
    reference = clean or usable or timed
    matrix = _sector_matrix(laps, [lap for lap in reference if lap.get("valid")] or reference, best)
    tyre = tyre_forecast(session)
    fuel = fuel_summary(session)

    report = _report(
        best=best,
        best_ms=best_ms,
        potential_ms=potential_ms,
        theoretical_ms=int(theoretical_ms) if theoretical_ms is not None else None,
        average_ms=average_ms,
        stddev_ms=stddev_ms,
        grade=grade,
        valid_count=valid_count,
        clean=bool(clean),
        best3_ms=best3_ms,
        top_losses=top_losses,
        strength=strength,
        others=others,
        matrix=matrix,
        tyre=tyre,
        fuel=fuel,
    )

    return {
        "available": True,
        "session": _session_meta(session),
        "best": {
            "lap_id": best.get("id", ""),
            "lap_number": best.get("lap_number", 0),
            "lap_time_ms": best_ms,
            "top_speed_kmh": best.get("top_speed_kmh"),
            "fuel_used_l": best.get("fuel_used_l"),
        },
        "summary": {
            "lap_count": len(timed),
            "valid_count": valid_count,
            "best_lap_ms": best_ms,
            "theoretical_best_ms": int(theoretical_ms) if theoretical_ms is not None else None,
            "potential_ms": potential_ms,
            "average_ms": average_ms,
            "stddev_ms": stddev_ms,
            "consistency": grade,
            "best_3lap_avg_ms": int(round(best3_ms)) if best3_ms is not None else None,
            "tyre": tyre,
            "fuel_avg_l": fuel.get("avg_l"),
            "distance_km": _distance_km(timed, session),
            "clean": bool(clean),
            "compared_laps": len(others),
        },
        "segments": segments,
        "top_losses": [segment["index"] for segment in top_losses],
        "strength": strength["index"] if strength is not None else None,
        "sector_matrix": matrix,
        "map": _map_data(best),
        "pace": pace,
        "report": report,
    }


__all__ = ["build_debrief", "consistency_grade"]
