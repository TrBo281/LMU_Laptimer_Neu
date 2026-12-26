"""Excel export (.xlsx): one workbook per track, one sheet per car.

All sessions on the same track write into the same file
(``<data_dir>/excel/LMU_<track>.xlsx``). Each car has one sheet with every
recorded lap, including date, grip and wetness, ready for sorting and filtering.
"""

from __future__ import annotations

import logging
import re
import threading
from datetime import datetime
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .laps import evaluate_session
from .settings import ExcelStatus, Settings

logger = logging.getLogger(__name__)

HEADER_FILL = PatternFill("solid", fgColor="16202B")
HEADER_FONT = Font(bold=True, color="B6FF3B")
BEST_FILL = PatternFill("solid", fgColor="E4F7C7")
TIME_FORMAT = "0.000"
SPEED_FORMAT = "0.0"
FUEL_FORMAT = "0.00"
DATE_FORMAT = "yyyy-mm-dd hh:mm"

VISIBLE_HEADERS = [
    "Runde",
    "Datum",
    "Session-Typ",
    "Zeit",
    "Zeit (s)",
    "Abstand (s)",
    "S1 (s)",
    "S2 (s)",
    "S3 (s)",
    "Gültig",
    "Hinweis",
    "Top-Speed (km/h)",
    "Ø-Speed (km/h)",
    "Kraftstoff (l)",
    "Position",
    "Grip",
    "Nässe",
    "Regen",
    "Lufttemperatur (°C)",
    "Streckentemperatur (°C)",
]
# Internal key columns for merging new sessions without duplicates. Hidden.
KEY_HEADERS = ["Session-ID", "Runden-ID", "Auto"]
HEADERS = VISIBLE_HEADERS + KEY_HEADERS
VISIBLE_COUNT = len(VISIBLE_HEADERS)
SESSION_KEY_COL = VISIBLE_COUNT + 1
LAP_KEY_COL = VISIBLE_COUNT + 2
CAR_KEY_COL = VISIBLE_COUNT + 3
WIDTHS = [8, 17, 12, 12, 10, 12, 9, 9, 9, 8, 26, 15, 15, 14, 9, 7, 8, 8, 18, 22]

COLUMN_FORMATS: dict[int, str] = {
    VISIBLE_HEADERS.index("Datum") + 1: DATE_FORMAT,
    VISIBLE_HEADERS.index("Zeit (s)") + 1: TIME_FORMAT,
    VISIBLE_HEADERS.index("Abstand (s)") + 1: TIME_FORMAT,
    VISIBLE_HEADERS.index("S1 (s)") + 1: TIME_FORMAT,
    VISIBLE_HEADERS.index("S2 (s)") + 1: TIME_FORMAT,
    VISIBLE_HEADERS.index("S3 (s)") + 1: TIME_FORMAT,
    VISIBLE_HEADERS.index("Top-Speed (km/h)") + 1: SPEED_FORMAT,
    VISIBLE_HEADERS.index("Ø-Speed (km/h)") + 1: SPEED_FORMAT,
    VISIBLE_HEADERS.index("Kraftstoff (l)") + 1: FUEL_FORMAT,
    VISIBLE_HEADERS.index("Grip") + 1: "0",
    VISIBLE_HEADERS.index("Nässe") + 1: "0.00",
    VISIBLE_HEADERS.index("Regen") + 1: "0.00",
    VISIBLE_HEADERS.index("Lufttemperatur (°C)") + 1: SPEED_FORMAT,
    VISIBLE_HEADERS.index("Streckentemperatur (°C)") + 1: SPEED_FORMAT,
}

REASON_LABELS = {
    "out_lap": "Outlap",
    "in_lap": "Inlap",
    "invalidated": "Ungültig",
    "pit_lane": "Boxengasse",
    "yellow": "Gelb",
    "teleport": "Teleport",
    "incomplete": "Unvollständig",
    "short": "Zu kurz",
    "slow": "Langsam",
}

SESSION_TYPE_LABELS = {
    "practice": "Training",
    "qualifying": "Qualifying",
    "race": "Rennen",
    "warmup": "Warmup",
    "testday": "Testtag",
}

_TRACK_LOCK = threading.Lock()


def format_lap_time(ms: int | None) -> str:
    if not ms or ms <= 0:
        return "-"
    minutes, remainder = divmod(int(round(ms)), 60000)
    seconds, millis = divmod(remainder, 1000)
    return f"{minutes}:{seconds:02d}.{millis:03d}"


def _norm(value: object) -> str:
    return str(value or "").strip().casefold()


def _seconds(ms: int | float | None) -> float | None:
    if ms is None:
        return None
    return round(float(ms) / 1000.0, 3)


def _local_datetime(value: object) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed


def _write_header(ws, row: int, headers: list[str]) -> None:
    for column, title in enumerate(headers, start=1):
        cell = ws.cell(row=row, column=column, value=title)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="left")
    ws.freeze_panes = f"A{row + 1}"


def _sheet_base_title(car: str) -> str:
    cleaned = re.sub(r"[\[\]:*?/\\]", " ", car or "").strip().strip("'").strip()
    return (cleaned or "Unbekanntes Auto")[:31]


def _sheet_title(car: str, wb: Workbook) -> str:
    base = _sheet_base_title(car)
    taken = {ws.title.casefold() for ws in wb.worksheets}
    title = base
    counter = 2
    while title.casefold() in taken:
        suffix = f" ({counter})"
        title = base[: 31 - len(suffix)] + suffix
        counter += 1
    return title


def _find_car_sheet(wb: Workbook, car_key: str):
    for ws in wb.worksheets:
        for row in range(2, ws.max_row + 1):
            value = ws.cell(row=row, column=CAR_KEY_COL).value
            if value is not None:
                if _norm(value) == car_key:
                    return ws
                break
    base = _sheet_base_title(car_key).casefold()
    for ws in wb.worksheets:
        if ws.max_row <= 1 and ws.title.casefold() == base:
            return ws
    return None


def _sheet_keys(ws) -> set[tuple[str, str]]:
    keys: set[tuple[str, str]] = set()
    for row in range(2, ws.max_row + 1):
        session_id = ws.cell(row=row, column=SESSION_KEY_COL).value
        lap_id = ws.cell(row=row, column=LAP_KEY_COL).value
        if session_id or lap_id:
            keys.add((str(session_id or ""), str(lap_id or "")))
    return keys


def _lap_values(session: dict, lap: dict) -> list[object]:
    conditions = session.get("conditions") or {}
    session_type = session.get("session_type", "")
    reasons = lap.get("invalid_reasons") or []
    return [
        lap.get("lap_number", 0),
        _local_datetime(lap.get("started_at") or session.get("started_at")),
        SESSION_TYPE_LABELS.get(session_type, session_type),
        format_lap_time(lap.get("lap_time_ms")),
        _seconds(lap.get("lap_time_ms")),
        _seconds(lap.get("delta_to_best_ms")),
        _seconds(lap.get("sector1_ms")),
        _seconds(lap.get("sector2_ms")),
        _seconds(lap.get("sector3_ms")),
        "Ja" if lap.get("valid") else "Nein",
        ", ".join(REASON_LABELS.get(reason, reason) for reason in reasons),
        lap.get("top_speed_kmh"),
        lap.get("avg_speed_kmh"),
        lap.get("fuel_used_l"),
        lap.get("position"),
        conditions.get("grip"),
        conditions.get("wetness"),
        conditions.get("rain"),
        conditions.get("air_temp_c"),
        conditions.get("track_temp_c"),
        session.get("id", ""),
        lap.get("id", ""),
        session.get("car", ""),
    ]


def _append_rows(ws, rows: list[tuple[list[object], bool]]) -> None:
    start = ws.max_row + 1
    for offset, (values, highlight) in enumerate(rows):
        row = start + offset
        for column, value in enumerate(values, start=1):
            cell = ws.cell(row=row, column=column, value=value)
            number_format = COLUMN_FORMATS.get(column)
            if number_format:
                cell.number_format = number_format
            if highlight:
                cell.fill = BEST_FILL


def _finalize_sheet(ws) -> None:
    for index, width in enumerate(WIDTHS, start=1):
        ws.column_dimensions[get_column_letter(index)].width = width
    for column in range(VISIBLE_COUNT + 1, len(HEADERS) + 1):
        ws.column_dimensions[get_column_letter(column)].hidden = True
    ws.auto_filter.ref = f"A1:{get_column_letter(VISIBLE_COUNT)}{max(ws.max_row, 1)}"


def build_workbook(sessions: list[dict] | dict, existing: bytes | None = None) -> bytes:
    """Build the track workbook and merge the sessions into it.

    When ``existing`` holds a previous workbook, new laps are appended to the
    sheet of their car. Laps that are already in the file are skipped.
    """
    if isinstance(sessions, dict):
        sessions = [sessions]
    wb: Workbook | None = None
    if existing:
        try:
            wb = load_workbook(BytesIO(existing))
        except Exception:  # noqa: BLE001 - rebuild a damaged file
            wb = None
    if wb is None:
        wb = Workbook()
        wb.remove(wb.active)

    ordered = sorted(sessions, key=lambda item: str(item.get("started_at") or ""))
    for session in ordered:
        if not session.get("laps"):
            continue
        evaluation = evaluate_session(session)
        car = str(session.get("car") or "").strip() or "Unbekanntes Auto"
        ws = _find_car_sheet(wb, _norm(car))
        if ws is None:
            ws = wb.create_sheet(_sheet_title(car, wb))
            _write_header(ws, 1, HEADERS)
        known = _sheet_keys(ws)
        session_id = str(session.get("id") or "")
        rows: list[tuple[list[object], bool]] = []
        for lap in evaluation["laps"]:
            key = (session_id, str(lap.get("id") or ""))
            if key in known:
                continue
            known.add(key)
            rows.append((_lap_values(session, lap), bool(lap.get("is_best"))))
        if rows:
            _append_rows(ws, rows)
        _finalize_sheet(ws)

    if not wb.worksheets:
        fallback = ordered[0] if ordered else {}
        ws = wb.create_sheet(_sheet_title(str(fallback.get("car") or ""), wb))
        _write_header(ws, 1, HEADERS)
        _finalize_sheet(ws)

    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def update_track_file(path: Path, sessions: list[dict] | dict) -> bytes:
    """Merge the sessions into the track workbook on disk and return the file."""
    path = Path(path)
    with _TRACK_LOCK:
        existing = path.read_bytes() if path.exists() else None
        content = build_workbook(sessions, existing)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(path.suffix + ".tmp")
        try:
            temp.write_bytes(content)
            temp.replace(path)
        except Exception:
            try:
                temp.unlink()
            except OSError:
                pass
            raise
        return content


def export_filename(session: dict) -> str:
    """Safe ASCII filename of the track workbook."""
    safe = re.sub(r"[^A-Za-z0-9]+", "_", session.get("track", "") or "").strip("_") or "Strecke"
    return f"LMU_{safe}.xlsx"


class AutoExporter:
    """Writes the track workbook automatically when a session is saved."""

    def __init__(self, store) -> None:
        self.store = store
        self.settings = Settings(store.dir.parent)
        self.status = ExcelStatus(store.dir.parent)

    @property
    def folder(self) -> Path:
        return self.settings.excel_dir()

    def _write_status(self, *, ok: bool, track: str, path: Path, error: str = "") -> None:
        try:
            self.status.write(ok=ok, track=track, path=str(path), error=error)
        except OSError:
            pass

    def export_track(self, session: dict) -> Path:
        """Merge every stored session of this track into its workbook on disk."""
        track = _norm(session.get("track"))
        sessions = []
        for summary in self.store.list_sessions():
            if _norm(summary.get("track")) != track:
                continue
            stored = self.store.load(summary["id"])
            if stored is not None:
                sessions.append(stored)
        if not sessions:
            sessions = [session]
        path = self.folder / export_filename(session)
        track_name = session.get("track", "")
        try:
            update_track_file(path, sessions)
        except Exception as exc:  # noqa: BLE001 - report the failure to the dashboard
            if isinstance(exc, PermissionError):
                message = "Die Datei ist in Excel geöffnet oder anders gesperrt. Bitte in Excel schließen."
            else:
                message = f"{type(exc).__name__}: {exc}"
            self._write_status(ok=False, track=track_name, path=path, error=message)
            raise
        self._write_status(ok=True, track=track_name, path=path)
        return path

    def handle_save(self, session: dict) -> None:
        if not session.get("laps"):
            return
        try:
            self.export_track(session)
        except Exception:  # noqa: BLE001 - recording must continue
            logger.exception("Automatic Excel export failed for %s", session.get("id"))


__all__ = [
    "AutoExporter",
    "build_workbook",
    "export_filename",
    "update_track_file",
    "format_lap_time",
    "VISIBLE_HEADERS",
]
