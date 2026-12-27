"""Dashboard plugins.

A plugin is one feature of the dashboard: a FastAPI setup that registers its
API routes and a JavaScript file under ``web/plugins`` that registers its tab.

To add a new idea:
1. Create ``lmu_bridge/plugins/<name>.py`` with a ``PLUGIN`` object and a
   ``setup(app, ctx)`` function that adds routes through ``ctx.auth``.
2. Create ``lmu_bridge/web/plugins/<name>.js`` and call
   ``Dashboard.register({id, mount(el, ctx)})``.
3. Add the plugin to ``load_plugins()`` below.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from fastapi import FastAPI

from ..store import SessionStore


@dataclass
class PluginContext:
    store: SessionStore
    auth: Callable


@dataclass(frozen=True)
class Plugin:
    id: str
    title: str
    description: str
    script: str
    setup: Callable[[FastAPI, PluginContext], None]
    # Navigation group: tabs of the same group stand next to each other.
    group: str = ""


def load_plugins() -> list[Plugin]:
    from . import career, debrief, export, laps, live, strategy, telemetry

    return [
        live.PLUGIN,
        strategy.PLUGIN,
        laps.PLUGIN,
        telemetry.PLUGIN,
        debrief.PLUGIN,
        career.PLUGIN,
        export.PLUGIN,
    ]


__all__ = ["Plugin", "PluginContext", "load_plugins"]
