"""Telemetry plugin: compare two laps with throttle/brake graphs."""

from __future__ import annotations

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query

from ..analysis import compare_laps, pick_laps
from ..store import SessionStore
from . import Plugin, PluginContext

PLUGIN = Plugin(
    id="telemetry",
    title="Telemetrie",
    description="Zwei Runden vergleichen: Speed, Gas, Bremse, Lenkung, Delta, Segmente und Bremszonen.",
    script="plugins/telemetry.js",
    group="analysis",
    setup=lambda app, ctx: setup(app, ctx),
)


def _norm(value: object) -> str:
    return str(value or "").strip().casefold()


def _usable_lap(lap: dict) -> bool:
    return (
        bool(lap.get("samples"))
        and bool(lap.get("valid"))
        and not lap.get("out_lap")
        and lap.get("lap_time_ms", 0) > 0
    )


def _best_records(store: SessionStore, data: dict) -> dict:
    """Fastest valid lap on this track for the car class and for the own car."""
    track = _norm(data.get("track"))
    car = _norm(data.get("car"))
    car_class = _norm(data.get("car_class"))
    class_best: dict | None = None
    car_best: dict | None = None
    if track:
        for summary in store.list_sessions():
            if _norm(summary.get("track")) != track:
                continue
            same_class = bool(car_class) and _norm(summary.get("car_class")) == car_class
            same_car = bool(car) and _norm(summary.get("car")) == car
            if not (same_class or same_car):
                continue
            stored = store.load(summary["id"])
            if stored is None:
                continue
            for lap in stored.get("laps", []):
                if not _usable_lap(lap):
                    continue
                record = {
                    "session_id": stored["id"],
                    "lap_id": lap["id"],
                    "lap_number": lap.get("lap_number"),
                    "lap_time_ms": lap.get("lap_time_ms"),
                    "started_at": stored.get("started_at", ""),
                    "session_type": stored.get("session_type", ""),
                    "track": stored.get("track", ""),
                    "car": stored.get("car", ""),
                    "car_class": stored.get("car_class", ""),
                }
                if same_class and (class_best is None or record["lap_time_ms"] < class_best["lap_time_ms"]):
                    class_best = record
                if same_car and (car_best is None or record["lap_time_ms"] < car_best["lap_time_ms"]):
                    car_best = record
    if class_best is not None:
        class_best = {**class_best, "kind": "class", "value": f"class:{class_best['session_id']}:{class_best['lap_id']}"}
    if car_best is not None:
        car_best = {**car_best, "kind": "car", "value": f"car:{car_best['session_id']}:{car_best['lap_id']}"}
    return {
        "track": data.get("track", ""),
        "car": data.get("car", ""),
        "car_class": data.get("car_class", ""),
        "class_best": class_best,
        "car_best": car_best,
    }


def _resolve_lap(
    store: SessionStore,
    session_id: str,
    data: dict,
    ident: str,
) -> tuple[dict | None, str | None]:
    """Resolve a lap id or a best-lap key (class:/car:<session>:<lap>)."""
    if not ident:
        return None, None
    parts = ident.split(":")
    target_session = session_id
    lap_id = ident
    if len(parts) == 3 and parts[0] in ("class", "car"):
        target_session = parts[1]
        lap_id = parts[2]
        if target_session != session_id:
            other = store.load(target_session)
            if other is None or _norm(other.get("track")) != _norm(data.get("track")):
                return None, None
    source = data if target_session == session_id else store.load(target_session)
    if source is None:
        return None, None
    lap = next(
        (item for item in source.get("laps", []) if item.get("id") == lap_id and item.get("samples")),
        None,
    )
    return (lap, target_session) if lap is not None else (None, None)


def setup(app: FastAPI, ctx: PluginContext) -> None:
    router = APIRouter(prefix="/api/telemetry", dependencies=[Depends(ctx.auth)])

    @router.get("/bests")
    def bests(session: str = Query(..., description="Session id")) -> dict:
        data = ctx.store.load(session)
        if data is None:
            raise HTTPException(status_code=404, detail="session not found")
        return _best_records(ctx.store, data)

    @router.get("/compare")
    def compare(
        session: str = Query(..., description="Session id"),
        ref: str = Query("", description="Reference lap id or best-lap key"),
        lap: str = Query("", description="Comparison lap id or best-lap key"),
        step_m: float = Query(5.0, ge=1.0, le=100.0),
        segments: int = Query(20, ge=2, le=60),
    ) -> dict:
        data = ctx.store.load(session)
        if data is None:
            raise HTTPException(status_code=404, detail="session not found")
        default_ref, default_target = pick_laps(data)
        ref_lap, ref_session = _resolve_lap(ctx.store, session, data, ref)
        target_lap, target_session = _resolve_lap(ctx.store, session, data, lap)
        if ref_lap is None:
            ref_lap, ref_session = default_ref, session
        if target_lap is None:
            if ref_lap is not None and ref_session == session:
                _, target_lap = pick_laps(data, ref_lap["id"])
                target_session = session
            if target_lap is None:
                target_lap, target_session = default_target, session
        if ref_lap is None or target_lap is None:
            raise HTTPException(status_code=404, detail="no laps recorded in this session yet")
        result = compare_laps(ref_lap, target_lap, step_m=step_m, segment_count=segments)
        result["ref"]["session_id"] = ref_session
        result["target"]["session_id"] = target_session
        return result

    app.include_router(router)
