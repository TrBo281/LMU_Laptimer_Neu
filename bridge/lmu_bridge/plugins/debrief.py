"""Debrief plugin: session analysis with time losses, tips and report."""

from __future__ import annotations

from fastapi import APIRouter, Depends, FastAPI, HTTPException

from ..debrief import build_debrief
from . import Plugin, PluginContext

PLUGIN = Plugin(
    id="debrief",
    title="Debrief",
    description="Rennanalyse: größte Zeitverluste, Tipps, Sektor-Matrix, Rhythmus und Rennbericht.",
    script="plugins/debrief.js",
    group="analysis",
    setup=lambda app, ctx: setup(app, ctx),
)


def setup(app: FastAPI, ctx: PluginContext) -> None:
    router = APIRouter(prefix="/api/debrief", dependencies=[Depends(ctx.auth)])

    @router.get("/session/{session_id}")
    def debrief(session_id: str) -> dict:
        data = ctx.store.load(session_id)
        if data is None:
            raise HTTPException(status_code=404, detail="session not found")
        return build_debrief(data)

    app.include_router(router)
