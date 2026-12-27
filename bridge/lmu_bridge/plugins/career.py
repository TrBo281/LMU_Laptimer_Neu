"""Career plugin: driver profile with best laps, form and session history."""

from __future__ import annotations

from fastapi import APIRouter, Depends, FastAPI

from ..career import build_career
from . import Plugin, PluginContext

PLUGIN = Plugin(
    id="career",
    title="Karriere",
    description="Fahrerprofil: Bestzeiten je Strecke und Auto, Formkurve, meistgenutzte Autos und Sessions.",
    script="plugins/career.js",
    group="analysis",
    setup=lambda app, ctx: setup(app, ctx),
)


def setup(app: FastAPI, ctx: PluginContext) -> None:
    router = APIRouter(prefix="/api/career", dependencies=[Depends(ctx.auth)])

    @router.get("")
    def career() -> dict:
        return build_career(ctx.store)

    app.include_router(router)
