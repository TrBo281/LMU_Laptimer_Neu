"""Career overview: totals, personal bests, usage and session history.

Reads the stored sessions through the store (one JSON file per session) and
builds a driver profile: personal bests per track and car, a form curve per
session, the most used cars and tracks and the list of recent sessions.
"""

from __future__ import annotations

from .laps import consistency, theoretical_best

SECTOR_FIELDS = ("valid", "out_lap", "lap_time_ms", "sector1_ms", "sector2_ms", "sector3_ms")


def _norm(value: object) -> str:
    return str(value or "").strip().casefold()


def _timed(lap: dict) -> bool:
    return lap.get("lap_time_ms", 0) > 0


def _clean(lap: dict) -> bool:
    return (
        bool(lap.get("valid"))
        and not lap.get("out_lap")
        and not lap.get("in_lap")
        and lap.get("lap_time_ms", 0) > 0
    )


def _lap_distance_m(lap: dict, fallback_m: float) -> float:
    distances = (lap.get("samples") or {}).get("distance_m") or []
    if len(distances) >= 2 and distances[-1] and distances[-1] > 0:
        return float(distances[-1])
    return float(fallback_m or 0.0)


def _sector_lap(lap: dict) -> dict:
    return {field: lap.get(field) for field in SECTOR_FIELDS}


def build_career(store) -> dict:
    """Career profile over all stored sessions."""
    entries: list[dict] = []
    groups: dict[tuple[str, str], dict] = {}
    cars: dict[str, dict] = {}
    tracks: dict[str, dict] = {}
    skipped = 0

    summaries = list(store.list_sessions())
    # Oldest first, so the form curve and the latest session are easy to fill.
    summaries.sort(key=lambda item: item.get("started_at", ""))

    for summary in summaries:
        try:
            data = store.load(summary["id"])
        except Exception:  # noqa: BLE001 - one broken file must not stop the career view
            data = None
        if data is None:
            skipped += 1
            continue
        session_id = data.get("id") or summary.get("id", "")
        started_at = data.get("started_at") or summary.get("started_at", "")
        track = data.get("track") or ""
        car = data.get("car") or ""
        car_class = data.get("car_class") or ""
        session_type = data.get("session_type") or ""
        laps = [lap for lap in (data.get("laps") or []) if isinstance(lap, dict)]
        timed = [lap for lap in laps if _timed(lap)]
        clean = [lap for lap in timed if _clean(lap)]
        best = min(clean, key=lambda lap: lap["lap_time_ms"]) if clean else None
        stats = consistency(laps)
        length = float(data.get("track_length_m") or 0.0)
        distance_m = sum(_lap_distance_m(lap, length) for lap in timed)
        driving_ms = int(sum(lap["lap_time_ms"] for lap in timed))

        entry = {
            "id": session_id,
            "started_at": started_at,
            "track": track,
            "car": car,
            "car_class": car_class,
            "session_type": session_type,
            "lap_count": len(timed),
            "valid_count": len(clean),
            "best_lap_ms": best["lap_time_ms"] if best else None,
            "best_lap_id": best.get("id", "") if best else None,
            "best_lap_number": best.get("lap_number") if best else None,
            "average_ms": stats["mean_ms"],
            "stddev_ms": stats["stddev_ms"],
            "driving_time_ms": driving_ms,
            "distance_m": round(distance_m, 1),
        }
        entries.append(entry)

        key = (_norm(track), _norm(car))
        group = groups.get(key)
        if group is None:
            group = {
                "track": track,
                "car": car,
                "car_class": car_class,
                "best_lap_ms": None,
                "best_lap_id": None,
                "best_lap_number": None,
                "best_session_id": None,
                "best_date": None,
                "top_speed_kmh": None,
                "theoretical_best_ms": None,
                "potential_ms": None,
                "sessions": 0,
                "lap_count": 0,
                "valid_count": 0,
                "distance_m": 0.0,
                "driving_time_ms": 0,
                "first_date": None,
                "last_date": None,
                "last_session_id": None,
                "form": [],
                "_laps": [],
            }
            groups[key] = group
        group["sessions"] += 1
        group["lap_count"] += entry["lap_count"]
        group["valid_count"] += entry["valid_count"]
        group["distance_m"] += entry["distance_m"]
        group["driving_time_ms"] += driving_ms
        group["last_date"] = started_at
        group["last_session_id"] = session_id
        if car_class and not group["car_class"]:
            group["car_class"] = car_class
        group["_laps"].extend(_sector_lap(lap) for lap in clean)
        if best is not None:
            group["form"].append(
                {
                    "session_id": session_id,
                    "started_at": started_at,
                    "best_lap_ms": best["lap_time_ms"],
                    "lap_count": len(clean),
                }
            )
            if group["best_lap_ms"] is None or best["lap_time_ms"] < group["best_lap_ms"]:
                group["best_lap_ms"] = best["lap_time_ms"]
                group["best_lap_id"] = best.get("id", "")
                group["best_lap_number"] = best.get("lap_number")
                group["best_session_id"] = session_id
                group["best_date"] = started_at
                group["top_speed_kmh"] = best.get("top_speed_kmh")

        for bucket, name in ((cars, car), (tracks, track)):
            label = name or "Unbekannt"
            item = bucket.get(_norm(label))
            if item is None:
                item = {"name": label, "sessions": 0, "laps": 0, "distance_m": 0.0, "best_lap_ms": None}
                bucket[_norm(label)] = item
            item["sessions"] += 1
            item["laps"] += entry["lap_count"]
            item["distance_m"] += entry["distance_m"]
            if entry["best_lap_ms"] is not None and (
                item["best_lap_ms"] is None or entry["best_lap_ms"] < item["best_lap_ms"]
            ):
                item["best_lap_ms"] = entry["best_lap_ms"]

    personal_bests: list[dict] = []
    pb_by_key: dict[tuple[str, str], dict] = {}
    for key, group in groups.items():
        sector_laps = group.pop("_laps")
        theoretical = theoretical_best(sector_laps).get("time_ms")
        if theoretical is not None and group["best_lap_ms"] is not None:
            theoretical = max(int(theoretical), group["best_lap_ms"])
        group["theoretical_best_ms"] = theoretical
        group["potential_ms"] = (
            theoretical - group["best_lap_ms"]
            if theoretical is not None and group["best_lap_ms"] is not None
            else None
        )
        group["distance_km"] = round(group.pop("distance_m") / 1000.0, 2)
        group["form"].sort(key=lambda item: item["started_at"])
        group["first_date"] = group["form"][0]["started_at"] if group["form"] else None
        personal_bests.append(group)
        pb_by_key[key] = group
    personal_bests.sort(
        key=lambda group: (
            _norm(group["track"]),
            group["best_lap_ms"] if group["best_lap_ms"] is not None else float("inf"),
            _norm(group["car"]),
        )
    )

    def usage(bucket: dict[str, dict]) -> list[dict]:
        items = []
        for item in bucket.values():
            row = dict(item)
            row["distance_km"] = round(row.pop("distance_m") / 1000.0, 2)
            items.append(row)
        items.sort(key=lambda item: (-item["laps"], -item["sessions"], _norm(item["name"])))
        return items

    newest_first = sorted(entries, key=lambda item: item["started_at"], reverse=True)
    fastest = None
    for entry in entries:
        if entry["best_lap_ms"] is None:
            continue
        if fastest is None or entry["best_lap_ms"] < fastest["lap_time_ms"]:
            fastest = {
                "lap_time_ms": entry["best_lap_ms"],
                "track": entry["track"],
                "car": entry["car"],
                "started_at": entry["started_at"],
                "session_id": entry["id"],
                "lap_id": entry["best_lap_id"],
                "lap_number": entry["best_lap_number"],
            }

    recent: list[dict] = []
    for entry in newest_first:
        group = pb_by_key.get((_norm(entry["track"]), _norm(entry["car"])))
        pb_ms = group["best_lap_ms"] if group else None
        recent.append(
            {
                "id": entry["id"],
                "started_at": entry["started_at"],
                "track": entry["track"],
                "car": entry["car"],
                "car_class": entry["car_class"],
                "session_type": entry["session_type"],
                "lap_count": entry["lap_count"],
                "valid_count": entry["valid_count"],
                "best_lap_ms": entry["best_lap_ms"],
                "average_ms": entry["average_ms"],
                "stddev_ms": entry["stddev_ms"],
                "driving_time_ms": entry["driving_time_ms"],
                "distance_km": round(entry["distance_m"] / 1000.0, 2),
                "pb_ms": pb_ms,
                "delta_to_pb_ms": (
                    entry["best_lap_ms"] - pb_ms
                    if entry["best_lap_ms"] is not None and pb_ms is not None
                    else None
                ),
            }
        )

    return {
        "totals": {
            "sessions": len(entries),
            "skipped": skipped,
            "tracks": len(tracks),
            "cars": len(cars),
            "laps": sum(entry["lap_count"] for entry in entries),
            "valid_laps": sum(entry["valid_count"] for entry in entries),
            "driving_time_ms": int(sum(entry["driving_time_ms"] for entry in entries)),
            "distance_km": round(sum(entry["distance_m"] for entry in entries) / 1000.0, 2),
            "fastest_lap": fastest,
            "personal_bests": sum(1 for group in personal_bests if group["best_lap_ms"] is not None),
        },
        "personal_bests": personal_bests,
        "recent": recent,
        "cars": usage(cars),
        "tracks": usage(tracks),
    }


__all__ = ["build_career"]
