"""HTTP surface: reader state, pairing page, dashboard and plugin APIs."""

from __future__ import annotations

import argparse
import logging
import secrets
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .coach import Coach
from .config import Config
from .demo import DemoFeed
from .discovery import Discovery
from .excel import AutoExporter
from .laps import lap_rows
from .models import Health, Status
from .pcvoice import PcVoice
from .plugins import PluginContext, load_plugins
from .reader import Reader
from .recorder import Recorder
from .settings import Settings
from .store import SessionStore

logger = logging.getLogger(__name__)

LOOPBACK = {"127.0.0.1", "::1", "localhost"}
WEB_DIR = Path(__file__).resolve().parent / "web"


class FreshStaticFiles(StaticFiles):
    """Make the browser revalidate dashboard files, so updates show on reload."""

    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


def create_app(config: Config | None = None) -> FastAPI:
    config = config or Config.from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        config.ensure()
        store = SessionStore(config.storage_dir)
        auto_exporter = AutoExporter(store)
        store.add_listener(auto_exporter.handle_save)
        recorder = Recorder(store)
        settings = Settings(config.storage_dir)
        coach = Coach(store=store, level=settings.coach_level(), mode=settings.coach_mode())
        pc_voice = PcVoice(enabled=settings.pc_voice())
        coach.add_listener(pc_voice.on_event)
        source = DemoFeed(config.sample_hz) if config.demo else Reader(config.sample_hz)
        source.add_listener(recorder.ingest)
        source.add_listener(coach.ingest)
        source.start()
        discovery = Discovery(config.port, __version__) if config.discovery else None
        if discovery is not None:
            threading.Thread(
                target=discovery.start, name="mdns-discovery", daemon=True
            ).start()
        app.state.config = config
        app.state.reader = source
        app.state.store = store
        app.state.recorder = recorder
        app.state.settings = settings
        app.state.coach = coach
        app.state.pc_voice = pc_voice
        app.state.discovery = discovery
        logger.info("Bridge ready on %s (%s)", config.base_url, source.detail)
        try:
            yield
        finally:
            if discovery is not None:
                discovery.stop()
            try:
                source.stop()
            finally:
                try:
                    recorder.finish()
                finally:
                    pc_voice.close()

    app = FastAPI(title="LMU Laptimer Bridge", version=__version__, lifespan=lifespan)

    def require_token(request: Request) -> None:
        cfg: Config = request.app.state.config
        if not cfg.require_token:
            return
        host = request.client.host if request.client else ""
        if host in LOOPBACK:
            return
        token = request.headers.get("x-bridge-token") or request.query_params.get("token") or ""
        if not secrets.compare_digest(token, cfg.token):
            raise HTTPException(status_code=401, detail="invalid bridge token")

    @app.get("/health", response_model=Health)
    def health(request: Request) -> Health:
        reader = request.app.state.reader
        frame = reader.latest()
        return Health(
            version=__version__,
            source=reader.source,
            connected=frame is not None,
            track=frame.track if frame else "",
            car=frame.car if frame else "",
            lap_number=frame.lap_number if frame else 0,
            frames_received=reader.frames_received(),
            error=reader.error(),
        )

    @app.get("/pair", response_class=HTMLResponse)
    def pair(request: Request) -> HTMLResponse:
        cfg: Config = request.app.state.config
        host = request.client.host if request.client else ""
        if host not in LOOPBACK:
            raise HTTPException(status_code=403, detail="open the pairing page on the PC itself")
        return HTMLResponse(
            f"""<!doctype html><meta charset="utf-8">
<title>LMU Laptimer - Pairing</title>
<style>body{{font-family:ui-monospace,Consolas,monospace;background:#111;color:#e6e6e6;padding:32px}}
code{{background:#1e1e1e;padding:2px 6px;border-radius:4px;color:#b6ff3b}}</style>
<h2>LMU Laptimer Bridge</h2>
<p>Bridge-URL: <code>{cfg.base_url}</code></p>
<p>Token: <code>{cfg.token}</code></p>
<p>Dashboard: <code>http://127.0.0.1:{cfg.port}/dashboard</code></p>
<p>In der Android-App eintragen. Das Token liegt in <code>{cfg.storage_dir / 'bridge_token.txt'}</code>.</p>
"""
        )

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse(url="/dashboard", status_code=307)

    @app.get("/dashboard", response_class=HTMLResponse, dependencies=[Depends(require_token)])
    def dashboard() -> HTMLResponse:
        response = HTMLResponse((WEB_DIR / "index.html").read_text(encoding="utf-8"))
        response.headers["Cache-Control"] = "no-store"
        return response

    if WEB_DIR.exists():
        app.mount("/static", FreshStaticFiles(directory=str(WEB_DIR)), name="static")

    @app.get("/api/status", response_model=Status, dependencies=[Depends(require_token)])
    def status(request: Request) -> Status:
        reader = request.app.state.reader
        frame = reader.latest()
        return Status(
            version=__version__,
            connected=frame is not None,
            track=frame.track if frame else "",
            car=frame.car if frame else "",
            lap_number=frame.lap_number if frame else 0,
            frames_received=reader.frames_received(),
            error=reader.error(),
        )

    @app.get("/api/plugins", dependencies=[Depends(require_token)])
    def plugins() -> list[dict]:
        return [
            {
                "id": plugin.id,
                "title": plugin.title,
                "description": plugin.description,
                "script": plugin.script,
                "group": plugin.group,
            }
            for plugin in load_plugins()
        ]

    @app.get("/api/sessions", dependencies=[Depends(require_token)])
    def sessions(request: Request) -> list[dict]:
        store: SessionStore = request.app.state.store
        return store.list_sessions()

    @app.get("/api/sessions/{session_id}", dependencies=[Depends(require_token)])
    def session_detail(session_id: str, request: Request) -> dict:
        store: SessionStore = request.app.state.store
        data = store.load(session_id)
        if data is None:
            raise HTTPException(status_code=404, detail="session not found")
        recorder: Recorder = request.app.state.recorder
        result = {
            "id": data["id"],
            "started_at": data.get("started_at", ""),
            "ended_at": data.get("ended_at"),
            "track": data.get("track", ""),
            "car": data.get("car", ""),
            "car_class": data.get("car_class", ""),
            "session_type": data.get("session_type", ""),
            "conditions": data.get("conditions", {}),
            "events": data.get("events", []),
            "laps": lap_rows(data.get("laps", [])),
            "has_tyres": any(lap.get("tyres") for lap in data.get("laps", [])),
            "has_positions": any(
                "pos_x" in lap.get("samples", {}) for lap in data.get("laps", [])
            ),
            "live": recorder.stats().get("session_id") == session_id,
        }
        return result

    ctx = PluginContext(store=_StoreRef(app), auth=require_token)
    for plugin in load_plugins():
        plugin.setup(app, ctx)

    return app


class _StoreRef:
    """Lazy store lookup: the store is created in the lifespan, not at import."""

    def __init__(self, app: FastAPI) -> None:
        self._app = app

    def _store(self) -> SessionStore:
        return self._app.state.store

    def load(self, session_id: str) -> dict | None:
        return self._store().load(session_id)

    def list_sessions(self) -> list[dict]:
        return self._store().list_sessions()

    def summary(self, session_id: str) -> dict | None:
        return self._store().summary(session_id)

    def __getattr__(self, name: str):
        return getattr(self._store(), name)


def run() -> None:
    parser = argparse.ArgumentParser(description="LMU Laptimer Bridge")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--data-dir", default=None)
    parser.add_argument("--no-auth", action="store_true")
    parser.add_argument("--no-discovery", action="store_true")
    parser.add_argument("--demo", action="store_true", help="use a demo driving trace instead of LMU")
    parser.add_argument("--log-level", default="info")
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )
    config = Config.from_env()
    if args.host:
        config.host = args.host
    if args.port:
        config.port = args.port
    if args.data_dir:
        config.data_dir = Path(args.data_dir).resolve()
    if args.no_auth:
        config.require_token = False
    if args.no_discovery:
        config.discovery = False
    if args.demo:
        config.demo = True
    config.ensure()
    print()
    print("  " + "=" * 58)
    print(f"   LMU Laptimer Bridge {__version__}")
    print(f"   URL:       {config.base_url}")
    print(f"   Dashboard: http://127.0.0.1:{config.port}/dashboard")
    print(f"   Pairing:   http://127.0.0.1:{config.port}/pair")
    print(f"   Token:     {config.token}")
    print(f"   Takt:      {config.sample_hz:.0f} Hz" + ("  (Demo)" if config.demo else ""))
    print(f"   Daten:     {config.storage_dir}")
    print("  " + "=" * 58)
    print()
    app = create_app(config)
    uvicorn.run(app, host=config.host, port=config.port, log_level=args.log_level)
