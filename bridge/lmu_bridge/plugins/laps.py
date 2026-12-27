"""Laps plugin: lap time evaluation of one session."""

from __future__ import annotations

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query

from ..laps import evaluate_session
from . import Plugin, PluginContext

PLUGIN = Plugin(
    id="laps",
    title="Rundenzeit",
    description="Rundenzeiten, Abstand zur Bestzeit, Sektoren und theoretische Bestzeit.",
    script="plugins/laps.js",
    group="analysis",
    setup=lambda app, ctx: setup(app, ctx),
)


def setup(app: FastAPI, ctx: PluginContext) -> None:
    router = APIRouter(prefix="/api/laps", dependencies=[Depends(ctx.auth)])

    @router.get("/evaluation")
    def evaluation(session: str = Query(..., description="Session id")) -> dict:
        data = ctx.store.load(session)
        if data is None:
            raise HTTPException(status_code=404, detail="session not found")
        return evaluate_session(data)

    app.include_router(router)
