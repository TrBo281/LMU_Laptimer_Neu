"""Strategy plugin: fuel, virtual energy and tyre analysis of a session."""

from __future__ import annotations

from fastapi import APIRouter, Depends, FastAPI, HTTPException

from ..strategy import build_strategy
from . import Plugin, PluginContext

PLUGIN = Plugin(
    id="strategy",
    title="Strategie",
    description="Kraftstoff, virtuelle Energie, Stint-Planer, Reifenprognose und Reifenanalyse pro Runde.",
    script="plugins/strategy.js",
    group="drive",
    setup=lambda app, ctx: setup(app, ctx),
)


def setup(app: FastAPI, ctx: PluginContext) -> None:
    router = APIRouter(prefix="/api/strategy", dependencies=[Depends(ctx.auth)])

    @router.get("/session/{session_id}")
    def strategy(session_id: str) -> dict:
        data = ctx.store.load(session_id)
        if data is None:
            raise HTTPException(status_code=404, detail="session not found")
        return build_strategy(data)

    app.include_router(router)
