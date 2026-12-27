"""PC voice: the bridge speaks race engineer calls on the PC.

The PC voice is an option for the race engineer. When it is on, the bridge
itself speaks every call, even when neither the app nor the dashboard is open.
Windows has an offline speech output built in (System.Speech/SAPI). While the
PC voice is on, the bridge keeps one hidden Windows PowerShell helper process
and writes the calls to its standard input. No extra package and no cloud
service are needed.

Every call that the bridge has spoken is marked with ``spoken_pc``. App and
dashboard still show it, but do not speak it a second time.
"""

from __future__ import annotations

import base64
import logging
import os
import shutil
import subprocess
import threading
from collections import deque
from collections.abc import Callable
from typing import Protocol

logger = logging.getLogger(__name__)

# Speech rate of the Windows voice (-10..10, 0 is normal).
SPEECH_RATE = 1

# Windows PowerShell helper. Protocol on standard input (UTF-8, one command
# per line): "S <text>" speaks the text, "X" stops the current speech and
# clears the queue. Standard output: one "READY <voice>|<culture>" line, or
# "ERROR <message>".
_WINDOWS_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$utf8 = [System.Text.UTF8Encoding]::new($false)
$out = [System.IO.StreamWriter]::new([Console]::OpenStandardOutput(), $utf8)
$out.AutoFlush = $true
try {
  $in = [System.IO.StreamReader]::new([Console]::OpenStandardInput(), $utf8)
  Add-Type -AssemblyName System.Speech
  $synth = [System.Speech.Synthesis.SpeechSynthesizer]::new()
  $german = $null
  foreach ($v in $synth.GetInstalledVoices()) {
    if (-not $v.Enabled) { continue }
    $culture = $v.VoiceInfo.Culture.Name
    if ($culture -like 'de*') {
      if ($null -eq $german) { $german = $v }
      if ($culture -eq 'de-DE') { $german = $v; break }
    }
  }
  if ($null -ne $german) { $synth.SelectVoice($german.VoiceInfo.Name) }
  if ($null -eq $synth.Voice) { throw 'Keine Sprachausgabe installiert.' }
  $synth.Rate = __RATE__
  $out.WriteLine('READY ' + $synth.Voice.Name + '|' + $synth.Voice.Culture.Name)
  while ($true) {
    $line = $in.ReadLine()
    if ($null -eq $line) { break }
    if ($line -eq 'X') {
      $synth.SpeakAsyncCancelAll()
    } elseif ($line.StartsWith('S ')) {
      $text = $line.Substring(2)
      if ($text.Trim().Length -gt 0) { [void]$synth.SpeakAsync($text) }
    }
  }
  $synth.SpeakAsyncCancelAll()
  $synth.Dispose()
} catch {
  try { $out.WriteLine('ERROR ' + $_.Exception.Message) } catch { }
  exit 1
}
""".replace("__RATE__", str(SPEECH_RATE))


class VoiceBackend(Protocol):
    """Speech helper used by :class:`PcVoice` (replaceable in tests)."""

    def check(self) -> tuple[bool, str]:
        """Return (supported, reason) for this system without starting anything."""

    def start(self) -> bool:
        """Start the helper and wait until it is ready."""

    def speak(self, text: str, interrupt: bool = False) -> None:
        """Speak the text; with ``interrupt`` cancel current speech first."""

    def close(self) -> None:
        """Stop the helper process and free its resources."""

    def alive(self) -> bool:
        """True while the helper is running without an error."""

    @property
    def voice(self) -> str:
        """Name of the voice in use."""

    @property
    def language(self) -> str:
        """Language of the voice in use, for example ``de-DE``."""

    @property
    def error(self) -> str:
        """Last error, empty when the helper works."""


def _powershell() -> str:
    if os.name != "nt":
        return ""
    return shutil.which("powershell.exe") or shutil.which("powershell") or ""


class WindowsVoiceBackend:
    """Windows system speech through Windows PowerShell (offline, no package)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._reader: threading.Thread | None = None
        self._ready = threading.Event()
        self._voice = ""
        self._language = ""
        self._error = ""
        self._stopping = False

    # -- state --------------------------------------------------------------
    def check(self) -> tuple[bool, str]:
        if os.name != "nt":
            return False, "Die PC-Stimme gibt es nur unter Windows."
        if not _powershell():
            return False, "Windows PowerShell wurde nicht gefunden."
        return True, ""

    @property
    def voice(self) -> str:
        return self._voice

    @property
    def language(self) -> str:
        return self._language

    @property
    def error(self) -> str:
        return self._error

    def alive(self) -> bool:
        proc = self._proc
        return proc is not None and proc.poll() is None and not self._error

    def _fail(self, message: str) -> None:
        with self._lock:
            if not self._error:
                self._error = message

    # -- process ------------------------------------------------------------
    def start(self) -> bool:
        ok, detail = self.check()
        if not ok:
            self._fail(detail)
            return False
        encoded = base64.b64encode(_WINDOWS_SCRIPT.encode("utf-16-le")).decode("ascii")
        command = [
            _powershell(),
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-EncodedCommand",
            encoded,
        ]
        try:
            proc = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as exc:
            self._fail(f"Windows-Sprachausgabe konnte nicht gestartet werden: {exc}")
            return False
        self._proc = proc
        self._reader = threading.Thread(target=self._read, args=(proc,), name="pc-voice-out", daemon=True)
        self._reader.start()
        if not self._ready.wait(timeout=12.0):
            self._fail("Die Windows-Sprachausgabe antwortet nicht.")
            self._shutdown_process(proc)
            return False
        if self._error:
            self._shutdown_process(proc)
            return False
        return True

    def _read(self, proc: subprocess.Popen[str]) -> None:
        try:
            stream = proc.stdout
            if stream is None:
                return
            for raw in stream:
                line = raw.strip()
                if not line:
                    continue
                if line.startswith("READY ") and not self._ready.is_set():
                    name, _, culture = line[6:].partition("|")
                    with self._lock:
                        self._voice = name.strip()
                        self._language = culture.strip()
                    self._ready.set()
                elif line.startswith("ERROR "):
                    self._fail(line[6:].strip() or "Die Windows-Sprachausgabe meldet einen Fehler.")
                    self._ready.set()
                else:
                    logger.debug("PC voice helper: %s", line)
        except (OSError, ValueError):
            pass
        finally:
            if not self._stopping:
                if not self._ready.is_set():
                    self._fail("Windows-Sprachausgabe konnte nicht gestartet werden.")
                    self._ready.set()
                else:
                    self._fail("Die PC-Stimme wurde unerwartet beendet.")

    @staticmethod
    def _write(proc: subprocess.Popen[str], line: str) -> None:
        if proc.stdin is None:
            raise OSError("stdin closed")
        proc.stdin.write(line + "\n")
        proc.stdin.flush()

    def speak(self, text: str, interrupt: bool = False) -> None:
        clean = " ".join(str(text).split())
        if not clean:
            return
        proc = self._proc
        if proc is None or proc.poll() is not None:
            self._fail("Die PC-Stimme wurde beendet.")
            return
        try:
            if interrupt:
                self._write(proc, "X")
            self._write(proc, "S " + clean[:600])
        except (OSError, ValueError) as exc:
            self._fail(f"PC-Stimme nicht erreichbar: {exc}")

    def _shutdown_process(self, proc: subprocess.Popen[str]) -> None:
        self._stopping = True
        try:
            if proc.stdin is not None:
                proc.stdin.close()
        except (OSError, ValueError):
            pass
        try:
            proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            proc.terminate()
            try:
                proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                proc.kill()
        self._proc = None

    def close(self) -> None:
        self._stopping = True
        proc = self._proc
        self._proc = None
        if proc is not None:
            self._shutdown_process(proc)
        if self._reader is not None and self._reader is not threading.current_thread():
            self._reader.join(timeout=1.0)


def default_backend_factory() -> VoiceBackend:
    """Backend for this system (tests replace ``WindowsVoiceBackend``)."""
    return WindowsVoiceBackend()


class PcVoice:
    """Speaks coach events on the PC when the option is on (worker thread)."""

    def __init__(self, enabled: bool = False, backend_factory: Callable[[], VoiceBackend] | None = None) -> None:
        self._cond = threading.Condition(threading.RLock())
        self._factory = backend_factory or default_backend_factory
        self._enabled = False
        self._closing = False
        self._generation = 0
        self._error = ""
        self._queue: deque[tuple[str, bool]] = deque()
        self._backend: VoiceBackend | None = None
        self._worker: threading.Thread | None = None
        try:
            self._supported, self._support_detail = self._factory().check()
        except Exception as exc:  # noqa: BLE001 - the PC voice must never stop the bridge
            logger.warning("PC voice check failed: %s", exc)
            self._supported, self._support_detail = False, "Die PC-Stimme ist auf diesem System nicht verfügbar."
        if enabled:
            self.set_enabled(True)

    # -- public API ---------------------------------------------------------
    def set_enabled(self, enabled: bool) -> None:
        """Turn the PC voice on or off. Turning it on starts the speech helper.

        Repeated calls with the current value do nothing, so a double tap on
        the switch never starts a second helper. After an error, switch off
        and on again to retry.
        """
        enabled = bool(enabled)
        with self._cond:
            if self._closing or enabled == self._enabled:
                return
            self._queue.clear()
            self._error = ""
            self._generation += 1
            self._enabled = enabled
            if enabled and self._supported:
                worker = threading.Thread(target=self._run, args=(self._generation,), name="pc-voice", daemon=True)
                self._worker = worker
                worker.start()
            self._cond.notify_all()

    def on_event(self, event: dict) -> bool:
        """Coach listener: speak the event on the PC when the option is on.

        A high-priority call drops waiting calls and interrupts the current
        one. The event is marked with ``spoken_pc`` only when the helper is
        ready and takes the call alone, so app and dashboard do not speak it
        again. Returns False when open clients should speak the call as well
        (PC voice off, still starting, or not working).
        """
        if not self._supported:
            return False
        text = " ".join(str(event.get("speech") or event.get("text") or "").split())
        if not text:
            return False
        interrupt = event.get("priority") == "high"
        with self._cond:
            if not self._current(self._generation) or self._error:
                return False
            backend = self._backend
            ready = backend is not None and backend.alive()
            if backend is not None and not ready:
                self._error = backend.error or "Die PC-Stimme wurde beendet."
                self._queue.clear()
                return False
            if interrupt:
                self._queue.clear()
            self._queue.append((text, interrupt))
            self._cond.notify()
            if ready:
                event["spoken_pc"] = True
            return ready

    def status(self) -> dict:
        """State for the app and the dashboard.

        ``detail`` is a blocking problem (not available or helper failed).
        ``note`` is a hint while the PC voice works (for example no German
        voice installed).
        """
        with self._cond:
            enabled = self._enabled
            error = self._error
            backend = self._backend
            active = enabled and backend is not None and not error and backend.alive()
            voice = backend.voice if active and backend is not None else ""
            language = backend.language if active and backend is not None else ""
        detail = ""
        hint = ""
        if not self._supported:
            detail = self._support_detail or "Die PC-Stimme ist auf diesem System nicht verfügbar."
        elif error:
            detail = error
        elif enabled and active and voice and language and not language.lower().startswith("de"):
            hint = f"Keine deutsche Stimme installiert. Die PC-Stimme nutzt {voice}."
        return {
            "enabled": enabled,
            "available": self._supported,
            "active": active,
            "voice": voice,
            "language": language,
            "detail": detail,
            "note": hint,
        }

    def close(self) -> None:
        """Stop speech and end the helper process (bridge shutdown)."""
        with self._cond:
            self._closing = True
            self._enabled = False
            self._generation += 1
            self._queue.clear()
            worker = self._worker
            self._cond.notify_all()
        if worker is not None and worker is not threading.current_thread():
            worker.join(timeout=5.0)

    # -- worker -------------------------------------------------------------
    def _current(self, generation: int) -> bool:
        return self._enabled and not self._closing and generation == self._generation

    def _run(self, generation: int) -> None:
        me = threading.current_thread()
        backend: VoiceBackend | None = None
        failure = ""
        try:
            try:
                backend = self._factory()
                started = backend.start()
            except Exception as exc:  # noqa: BLE001 - the PC voice must never stop the bridge
                logger.exception("PC voice backend failed")
                failure = f"PC-Stimme konnte nicht gestartet werden: {exc}"
                started = False
            else:
                if not started:
                    failure = backend.error or "PC-Stimme konnte nicht gestartet werden."
            if failure:
                with self._cond:
                    if self._current(generation):
                        self._error = failure
                        self._queue.clear()
                logger.warning("PC voice not available: %s", failure)
                return
            with self._cond:
                if not self._current(generation):
                    return
                self._backend = backend
            logger.info(
                "PC voice ready: %s (%s)",
                (backend.voice if backend is not None else "") or "Standardstimme",
                (backend.language if backend is not None else "") or "?",
            )
            while True:
                with self._cond:
                    # Wake up once a second while idle, so a dead helper is noticed without a call.
                    while self._current(generation) and not self._queue and backend.alive():
                        self._cond.wait(timeout=1.0)
                    if not self._current(generation):
                        break
                    if not self._queue:
                        failure = backend.error or "Die PC-Stimme wurde beendet."
                        break
                    text, interrupt = self._queue.popleft()
                logger.debug("PC voice speaks: %s", text)
                backend.speak(text, interrupt=interrupt)
                if not backend.alive():
                    failure = backend.error or "Die PC-Stimme wurde beendet."
                    break
            if failure:
                with self._cond:
                    if self._current(generation):
                        self._error = failure
                        self._queue.clear()
                logger.warning("PC voice failed: %s", failure)
        except Exception as exc:  # noqa: BLE001 - keep the bridge running
            logger.exception("PC voice worker stopped")
            with self._cond:
                if self._current(generation):
                    self._error = f"PC-Stimme gestört: {exc}"
                    self._queue.clear()
        finally:
            if backend is not None:
                try:
                    backend.close()
                except Exception:  # noqa: BLE001
                    pass
            with self._cond:
                if self._backend is backend:
                    self._backend = None
                if self._worker is me:
                    self._worker = None
                self._cond.notify_all()


__all__ = ["PcVoice", "WindowsVoiceBackend", "VoiceBackend", "default_backend_factory"]
