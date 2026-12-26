"""Reads LMU shared memory at a fixed rate and keeps the newest frame.

This is the only data function of the bridge. It does not store, score or
stream anything: it opens ``LMU_Data``, reads frames and reports the latest
state for ``/health`` and ``/api/status``.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable

from .lmu.shmem import LMUSharedMemory, SharedMemoryUnavailable
from .models import Frame

logger = logging.getLogger(__name__)


class Reader:
    """Background loop that reads LMU frames at ``sample_hz``."""

    source = "shmem"

    def __init__(self, sample_hz: float = 50.0) -> None:
        self.sample_hz = max(1.0, min(200.0, float(sample_hz)))
        self.detail = "LMU native shared memory"
        self._lock = threading.Lock()
        self._listeners: list[Callable[[Frame], None]] = []
        self._frame: Frame | None = None
        self._frames_received = 0
        self._reader: LMUSharedMemory | None = None
        self._error = ""
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="lmu-reader", daemon=True)

    def add_listener(self, callback: Callable[[Frame], None]) -> None:
        """Register a callback that receives every frame read from LMU."""
        with self._lock:
            self._listeners.append(callback)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2.0)
        self._close()

    def latest(self) -> Frame | None:
        with self._lock:
            return self._frame

    def frames_received(self) -> int:
        with self._lock:
            return self._frames_received

    def error(self) -> str:
        with self._lock:
            return self._error

    def _close(self) -> None:
        reader = self._reader
        self._reader = None
        if reader is not None:
            reader.close()

    def _run(self) -> None:
        period = 1.0 / self.sample_hz
        while not self._stop.is_set():
            if self._reader is None:
                try:
                    self._reader = LMUSharedMemory()
                    with self._lock:
                        self._error = ""
                    self.detail = "LMU native shared memory"
                except SharedMemoryUnavailable as exc:
                    with self._lock:
                        self._error = str(exc)
                    self.detail = f"shared memory unavailable: {exc}"
                    self._stop.wait(2.0)
                    continue
            try:
                frame = self._reader.read_frame()
            except Exception as exc:  # noqa: BLE001 - mapping can vanish on game exit
                with self._lock:
                    self._error = str(exc)
                self._close()
                self._stop.wait(1.0)
                continue
            if frame is not None:
                with self._lock:
                    self._frame = frame
                    self._frames_received += 1
                    listeners = list(self._listeners)
                for callback in listeners:
                    try:
                        callback(frame)
                    except Exception:  # noqa: BLE001 - a listener must not stop reading
                        logger.exception("Reader listener failed")
            self._stop.wait(period)
