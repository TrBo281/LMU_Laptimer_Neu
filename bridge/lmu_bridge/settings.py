"""User settings that must survive a bridge restart.

Small JSON files in the storage folder: the folder for the automatic Excel
files and the result of the last automatic write.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

_FILE_LOCK = threading.RLock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_json(path: Path, data: dict) -> None:
    with _FILE_LOCK:
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        temp.replace(path)


class Settings:
    def __init__(self, storage_dir: Path) -> None:
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.file = self.storage_dir / "settings.json"

    @property
    def default_excel_dir(self) -> Path:
        return self.storage_dir / "excel"

    def _custom_excel_dir(self) -> str:
        return str(_read_json(self.file).get("excel_dir") or "")

    def excel_dir(self) -> Path:
        """Folder for the track Excel files: the chosen one or the default."""
        raw = self._custom_excel_dir()
        return Path(raw) if raw else self.default_excel_dir

    def excel_dir_is_default(self) -> bool:
        return not self._custom_excel_dir()

    def set_excel_dir(self, folder: str | Path) -> Path:
        path = Path(folder).expanduser()
        with _FILE_LOCK:
            data = _read_json(self.file)
            data["excel_dir"] = str(path)
            _write_json(self.file, data)
        return path

    def coach_level(self) -> str:
        """How much the race engineer says: off, quiet, normal or chatty."""
        value = str(_read_json(self.file).get("coach_level") or "normal")
        return value if value in {"off", "quiet", "normal", "chatty"} else "normal"

    def set_coach_level(self, level: str) -> None:
        with _FILE_LOCK:
            data = _read_json(self.file)
            data["coach_level"] = str(level)
            _write_json(self.file, data)

    def coach_mode(self) -> str:
        """Engineer mode: race (Renningenieur) or coach."""
        value = str(_read_json(self.file).get("coach_mode") or "race")
        return value if value in {"race", "coach"} else "race"

    def set_coach_mode(self, mode: str) -> None:
        with _FILE_LOCK:
            data = _read_json(self.file)
            data["coach_mode"] = str(mode)
            _write_json(self.file, data)

    def pc_voice(self) -> bool:
        """True when the bridge itself speaks the race engineer calls on the PC."""
        return bool(_read_json(self.file).get("pc_voice", False))

    def set_pc_voice(self, enabled: bool) -> None:
        with _FILE_LOCK:
            data = _read_json(self.file)
            data["pc_voice"] = bool(enabled)
            _write_json(self.file, data)


class ExcelStatus:
    """Result of the last automatic Excel write."""

    def __init__(self, storage_dir: Path) -> None:
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.file = self.storage_dir / "excel_status.json"

    def read(self) -> dict:
        default = {"ok": None, "time": "", "track": "", "path": "", "error": ""}
        return {**default, **_read_json(self.file)}

    def write(self, *, ok: bool, track: str, path: str, error: str = "") -> dict:
        status = {
            "ok": bool(ok),
            "time": _now_iso(),
            "track": track,
            "path": path,
            "error": error,
        }
        _write_json(self.file, status)
        return status


__all__ = ["Settings", "ExcelStatus"]
