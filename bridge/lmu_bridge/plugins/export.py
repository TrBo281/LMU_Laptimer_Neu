"""Export plugin: automatic track workbook as Excel file (one sheet per car)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query
from fastapi.responses import Response

from .. import folder_picker
from ..excel import AutoExporter, export_filename
from . import Plugin, PluginContext

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

PLUGIN = Plugin(
    id="export",
    title="Session & Excel",
    description="Session-Überblick und automatische Excel-Datei pro Strecke mit einem Tabellenblatt pro Auto.",
    script="plugins/export.js",
    setup=lambda app, ctx: setup(app, ctx),
)


def setup(app: FastAPI, ctx: PluginContext) -> None:
    router = APIRouter(prefix="/api/excel", dependencies=[Depends(ctx.auth)])

    def exporter() -> AutoExporter:
        return AutoExporter(ctx.store)

    @router.get("/settings")
    def excel_settings() -> dict:
        exp = exporter()
        return {
            "folder": str(exp.folder),
            "is_default": exp.settings.excel_dir_is_default(),
            "last_write": exp.status.read(),
        }

    @router.post("/folder/choose")
    def choose_folder(session: str = Query("", description="Session id to write at once")) -> dict:
        exp = exporter()
        current = exp.folder
        selected = folder_picker.choose_folder(str(current))
        if not selected:
            return {"folder": str(current), "cancelled": True}
        folder = exp.settings.set_excel_dir(selected)
        data = ctx.store.load(session) if session else None
        if data is not None:
            try:
                exp.export_track(data)
            except Exception as exc:  # noqa: BLE001 - keep the chosen folder
                return {"folder": str(folder), "cancelled": False, "error": str(exc)}
        return {"folder": str(folder), "cancelled": False}

    @router.get("/session/{session_id}")
    def export_session(session_id: str) -> Response:
        data = ctx.store.load(session_id)
        if data is None:
            raise HTTPException(status_code=404, detail="session not found")
        exp = exporter()
        content = exp.export_track(data).read_bytes()
        filename = export_filename(data)
        return Response(
            content=content,
            media_type=XLSX_MEDIA_TYPE,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    app.include_router(router)
