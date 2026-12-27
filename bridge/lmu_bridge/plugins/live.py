"""Live plugin: live timing dashboard with the engineer controls.

The Live tab also controls the engineer (Renningenieur and Coach): mode,
announcement level, device voice, PC voice and the radio check. The spoken
calls are polled through the same plugin.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request

from .. import __version__
from ..coach import LEVELS, MODES
from . import Plugin, PluginContext

PLUGIN = Plugin(
    id="live",
    title="Live",
    description="Live-Timing mit Steuerung für Renningenieur und Coach: Runde, Delta, Pedale, Reifen, Kraftstoff, Wetter, Timing-Turm und Sprachansagen.",
    script="plugins/live.js",
    group="drive",
    setup=lambda app, ctx: setup(app, ctx),
)


def _ms(value: float) -> int | None:
    if value is None or value <= 0:
        return None
    return int(round(value * 1000))


def _engineer_snapshot(request: Request, after: int = -1) -> dict:
    state = request.app.state.coach.snapshot(after=after)
    pc_voice = getattr(request.app.state, "pc_voice", None)
    if pc_voice is not None:
        state["pc_voice"] = pc_voice.status()
    return state


def setup(app: FastAPI, ctx: PluginContext) -> None:
    router = APIRouter(prefix="/api/live", dependencies=[Depends(ctx.auth)])

    @router.get("")
    def live(request: Request) -> dict:
        reader = request.app.state.reader
        frame = reader.latest()
        result: dict = {
            "connected": frame is not None,
            "source": reader.source,
            "version": __version__,
            "error": reader.error(),
            "frames_received": reader.frames_received(),
        }
        if frame is None:
            return result
        result.update(
            {
                "track": frame.track,
                "car": frame.car,
                "car_class": frame.car_class,
                "session_type": frame.session_type,
                "position": frame.position,
                "num_vehicles": frame.num_vehicles,
                "gap_ahead_s": round(frame.gap_ahead_s, 3),
                "gap_behind_s": round(frame.gap_behind_s, 3),
                "session_time_remaining_s": round(frame.session_time_remaining_s, 0),
                "lap_number": frame.lap_number + 1,
                "lap_dist": round(frame.lap_dist, 1),
                "track_length_m": round(frame.track_length_m, 1),
                "speed_kmh": round(frame.speed_kmh, 1),
                "gear": frame.gear,
                "rpm": round(frame.rpm, 0),
                "throttle": round(frame.throttle, 3),
                "brake": round(frame.brake, 3),
                "steer": round(frame.steer, 3),
                "delta_best": round(frame.delta_best, 3),
                "last_lap_ms": _ms(frame.last_lap_time),
                "best_lap_ms": _ms(frame.best_lap_time),
                "sector1_ms": _ms(frame.sector1),
                "sector2_ms": _ms(frame.sector2),
                "sector": frame.sector,
                "fuel_l": round(frame.fuel_l, 2),
                "fuel_capacity_l": round(frame.fuel_capacity_l, 2),
                "virtual_energy": round(frame.virtual_energy, 4),
                "air_temp_c": round(frame.air_temp_c, 1),
                "track_temp_c": round(frame.track_temp_c, 1),
                "rain": round(frame.rain, 3),
                "wetness": round(frame.wetness, 3),
                "grip": frame.grip,
                "tc": frame.tc,
                "abs": frame.abs,
                "brake_bias": round(frame.brake_bias, 1),
                "in_pits": frame.in_pits,
                "invalid": frame.invalid,
                "under_yellow": frame.under_yellow,
                "blue_flag": frame.blue_flag,
                "tyres": [
                    {
                        "temp_left_c": round(tyre.temp_left_c, 1),
                        "temp_center_c": round(tyre.temp_center_c, 1),
                        "temp_right_c": round(tyre.temp_right_c, 1),
                        "pressure_kpa": round(tyre.pressure_kpa, 1),
                        "wear_raw": round(tyre.wear_raw, 4),
                        "brake_temp_c": round(tyre.brake_temp_c, 1),
                        "compound": tyre.compound,
                    }
                    for tyre in frame.tyres
                ],
                "timing": [entry.model_dump() for entry in frame.timing],
            }
        )
        return result

    app.include_router(router)

    # -- engineer API (voice only, no text output) ---------------------------
    engineer = APIRouter(prefix="/api/coach", dependencies=[Depends(ctx.auth)])

    @engineer.get("")
    def engineer_state(request: Request, after: int = Query(-1, ge=-1)) -> dict:
        return _engineer_snapshot(request, after=after)

    @engineer.post("/settings")
    def engineer_settings(request: Request, level: str = Query(..., description="off | quiet | normal | chatty")) -> dict:
        if level not in LEVELS:
            raise HTTPException(status_code=400, detail="level must be one of: " + ", ".join(LEVELS))
        coach = request.app.state.coach
        coach.set_level(level)
        settings = getattr(request.app.state, "settings", None)
        if settings is not None:
            settings.set_coach_level(level)
        return _engineer_snapshot(request)

    @engineer.post("/mode")
    def engineer_mode(request: Request, mode: str = Query(..., description="race | coach")) -> dict:
        if mode not in MODES:
            raise HTTPException(status_code=400, detail="mode must be one of: " + ", ".join(MODES))
        coach = request.app.state.coach
        coach.set_mode(mode)
        settings = getattr(request.app.state, "settings", None)
        if settings is not None:
            settings.set_coach_mode(mode)
        return _engineer_snapshot(request)

    @engineer.post("/voice")
    def engineer_pc_voice(request: Request, enabled: bool = Query(..., description="true | false")) -> dict:
        """Turn the PC voice of the bridge on or off (saved in settings.json)."""
        pc_voice = getattr(request.app.state, "pc_voice", None)
        if pc_voice is None:
            raise HTTPException(status_code=503, detail="PC voice is not available")
        pc_voice.set_enabled(enabled)
        settings = getattr(request.app.state, "settings", None)
        if settings is not None:
            settings.set_pc_voice(enabled)
        return _engineer_snapshot(request)

    @engineer.post("/test")
    def engineer_test(request: Request) -> dict:
        coach = request.app.state.coach
        event = coach.test_call()
        return {"seq": coach.seq(), "event": event}

    app.include_router(engineer)
