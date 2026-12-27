"""Tests for the PC voice: bridge-side speech, listener, API and settings."""

from __future__ import annotations

import json
import threading
import time

from fastapi.testclient import TestClient

from lmu_bridge import pcvoice
from lmu_bridge import reader as reader_module
from lmu_bridge.api import create_app
from lmu_bridge.coach import Coach
from lmu_bridge.config import Config
from lmu_bridge.lmu.shmem import SharedMemoryUnavailable
from lmu_bridge.pcvoice import PcVoice


def no_memory():
    raise SharedMemoryUnavailable("test")


def wait_until(predicate, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return bool(predicate())


class FakeBackend:
    """Records speech calls without making sound."""

    instances: list["FakeBackend"] = []
    fail_start = False
    unsupported = False
    language = "de-DE"
    start_gate: threading.Event | None = None

    def __init__(self) -> None:
        self.started = False
        self.closed = False
        self.spoken: list[tuple[str, bool]] = []
        self.gate: threading.Event | None = None
        self.start_entered = threading.Event()
        self._alive = False
        self._error = ""
        FakeBackend.instances.append(self)

    @classmethod
    def reset(cls) -> None:
        cls.instances = []
        cls.fail_start = False
        cls.unsupported = False
        cls.language = "de-DE"
        cls.start_gate = None

    def check(self) -> tuple[bool, str]:
        if FakeBackend.unsupported:
            return False, "nur Test"
        return True, ""

    def start(self) -> bool:
        self.start_entered.set()
        gate = FakeBackend.start_gate
        if gate is not None:
            gate.wait(timeout=3.0)
        if FakeBackend.fail_start:
            self._error = "Start fehlgeschlagen"
            return False
        self.started = True
        self._alive = True
        return True

    def speak(self, text: str, interrupt: bool = False) -> None:
        if self.started and self._alive:
            self.spoken.append((text, interrupt))
        gate = self.gate
        if gate is not None:
            gate.wait(timeout=3.0)

    def close(self) -> None:
        self.closed = True
        self._alive = False

    def crash(self, message: str) -> None:
        """Simulate a helper process that stops while idle."""
        self._alive = False
        self._error = message

    def alive(self) -> bool:
        return self._alive

    @property
    def voice(self) -> str:
        return "Test Stimme"

    @property
    def language(self) -> str:
        return self.__class__.language

    @property
    def error(self) -> str:
        return self._error


def active_backend() -> FakeBackend:
    return [item for item in FakeBackend.instances if item.started][-1]


def wait_active(voice: PcVoice) -> bool:
    return wait_until(lambda: voice.status()["active"])


def test_disabled_by_default_does_not_speak() -> None:
    FakeBackend.reset()
    voice = PcVoice(backend_factory=FakeBackend)
    assert voice.status() == {
        "enabled": False,
        "available": True,
        "active": False,
        "voice": "",
        "language": "",
        "detail": "",
        "note": "",
    }
    event = {"speech": "Sektor 1: 0,2 Sekunden Rückstand.", "priority": "normal"}
    assert voice.on_event(event) is False
    assert "spoken_pc" not in event
    assert all(not item.started for item in FakeBackend.instances)
    voice.close()


def test_enabled_speaks_events_and_marks_them() -> None:
    FakeBackend.reset()
    voice = PcVoice(backend_factory=FakeBackend)
    voice.set_enabled(True)
    assert wait_active(voice)
    status = voice.status()
    assert status["enabled"] is True
    assert status["active"] is True
    assert status["voice"] == "Test Stimme"
    assert status["language"] == "de-DE"
    assert status["detail"] == ""
    backend = active_backend()

    event = {"speech": "Sektor 1: 0,2 Sekunden Rückstand.", "priority": "normal"}
    assert voice.on_event(event) is True
    assert event["spoken_pc"] is True
    assert wait_until(lambda: backend.spoken == [("Sektor 1: 0,2 Sekunden Rückstand.", False)])

    urgent = {"speech": "Gelbe Flagge! Vorsicht.", "priority": "high"}
    assert voice.on_event(urgent) is True
    assert urgent["spoken_pc"] is True
    assert wait_until(lambda: backend.spoken[-1] == ("Gelbe Flagge! Vorsicht.", True))

    # Line breaks are removed so the helper protocol stays one command per line.
    multi = {"speech": "Zeile eins.\nZeile zwei.", "priority": "normal"}
    assert voice.on_event(multi) is True
    assert wait_until(lambda: backend.spoken[-1] == ("Zeile eins. Zeile zwei.", False))

    voice.close()
    assert backend.closed is True


def test_high_priority_clears_waiting_calls() -> None:
    FakeBackend.reset()
    voice = PcVoice(backend_factory=FakeBackend)
    voice.set_enabled(True)
    assert wait_active(voice)
    backend = active_backend()
    gate = threading.Event()
    backend.gate = gate

    first = {"speech": "Erste Meldung.", "priority": "normal"}
    second = {"speech": "Zweite Meldung.", "priority": "normal"}
    third = {"speech": "Dritte Meldung.", "priority": "normal"}
    urgent = {"speech": "Gelbe Flagge! Vorsicht.", "priority": "high"}
    assert voice.on_event(first) is True
    assert wait_until(lambda: len(backend.spoken) == 1)  # the worker waits at the gate inside the first call
    assert voice.on_event(second) is True
    assert voice.on_event(third) is True
    assert voice.on_event(urgent) is True
    gate.set()
    assert wait_until(lambda: len(backend.spoken) == 2)
    assert backend.spoken == [("Erste Meldung.", False), ("Gelbe Flagge! Vorsicht.", True)]
    backend.gate = None
    voice.close()


def test_disable_closes_helper_and_stops_marking() -> None:
    FakeBackend.reset()
    voice = PcVoice(backend_factory=FakeBackend)
    voice.set_enabled(True)
    assert wait_active(voice)
    backend = active_backend()
    voice.set_enabled(False)
    assert voice.status()["enabled"] is False
    assert wait_until(lambda: backend.closed)
    assert voice.status()["active"] is False
    after_off = {"speech": "Zwischenruf.", "priority": "normal"}
    assert voice.on_event(after_off) is False
    assert "spoken_pc" not in after_off

    # Turning it on again starts a fresh helper.
    voice.set_enabled(True)
    assert wait_active(voice)
    second = active_backend()
    assert second is not backend
    event = {"speech": "Wieder an.", "priority": "normal"}
    assert voice.on_event(event) is True
    assert wait_until(lambda: second.spoken == [("Wieder an.", False)])
    voice.close()


def test_start_failure_falls_back_to_clients() -> None:
    FakeBackend.reset()
    FakeBackend.fail_start = True
    voice = PcVoice(backend_factory=FakeBackend)
    voice.set_enabled(True)
    assert wait_until(lambda: voice.status()["detail"] == "Start fehlgeschlagen")
    status = voice.status()
    assert status["enabled"] is True
    assert status["available"] is True
    assert status["active"] is False
    event = {"speech": "Hallo.", "priority": "normal"}
    assert voice.on_event(event) is False
    assert "spoken_pc" not in event

    # Off and on again retries the helper.
    FakeBackend.fail_start = False
    voice.set_enabled(False)
    voice.set_enabled(True)
    assert wait_active(voice)
    assert voice.status()["detail"] == ""
    retry = {"speech": "Neuer Versuch.", "priority": "normal"}
    assert voice.on_event(retry) is True
    voice.close()


def test_unsupported_system_reports_reason_and_stays_silent() -> None:
    FakeBackend.reset()
    FakeBackend.unsupported = True
    voice = PcVoice(enabled=True, backend_factory=FakeBackend)
    status = voice.status()
    assert status["enabled"] is True
    assert status["available"] is False
    assert status["active"] is False
    assert status["detail"] == "nur Test"
    event = {"speech": "Hallo.", "priority": "normal"}
    assert voice.on_event(event) is False
    assert "spoken_pc" not in event
    assert all(not item.started for item in FakeBackend.instances)
    voice.close()


def test_foreign_voice_is_reported() -> None:
    FakeBackend.reset()
    FakeBackend.language = "en-US"
    voice = PcVoice(backend_factory=FakeBackend)
    voice.set_enabled(True)
    assert wait_active(voice)
    status = voice.status()
    assert status["voice"] == "Test Stimme"
    assert status["active"] is True
    assert status["detail"] == ""
    assert status["note"] == "Keine deutsche Stimme installiert. Die PC-Stimme nutzt Test Stimme."
    # The PC voice works, so clients stay silent even though the voice is not German.
    event = {"speech": "Hallo.", "priority": "normal"}
    assert voice.on_event(event) is True
    assert event["spoken_pc"] is True
    voice.close()


def test_repeated_enable_does_not_start_a_second_helper() -> None:
    FakeBackend.reset()
    voice = PcVoice(backend_factory=FakeBackend)
    voice.set_enabled(True)
    assert wait_active(voice)
    first = active_backend()
    # A double tap on the switch sends the same value again.
    voice.set_enabled(True)
    voice.set_enabled(True)
    time.sleep(0.1)
    started = [item for item in FakeBackend.instances if item.started]
    assert started == [first]
    event = {"speech": "Weiter geht's.", "priority": "normal"}
    assert voice.on_event(event) is True
    assert event["spoken_pc"] is True
    assert wait_until(lambda: first.spoken == [("Weiter geht's.", False)])
    assert voice.status()["active"] is True
    voice.close()


def test_helper_death_while_idle_is_reported_and_recovers() -> None:
    FakeBackend.reset()
    voice = PcVoice(backend_factory=FakeBackend)
    voice.set_enabled(True)
    assert wait_active(voice)
    helper = active_backend()
    helper.crash("Die PC-Stimme wurde unerwartet beendet.")
    # The worker checks the helper about once a second, even without a call.
    assert wait_until(lambda: voice.status()["detail"] == "Die PC-Stimme wurde unerwartet beendet.")
    status = voice.status()
    assert status["enabled"] is True
    assert status["active"] is False
    event = {"speech": "Hallo?", "priority": "normal"}
    assert voice.on_event(event) is False
    assert "spoken_pc" not in event
    # Off and on again starts a fresh helper.
    voice.set_enabled(False)
    assert voice.status()["detail"] == ""
    voice.set_enabled(True)
    assert wait_active(voice)
    assert voice.status()["detail"] == ""
    fresh = active_backend()
    assert fresh is not helper
    retry = {"speech": "Wieder da.", "priority": "normal"}
    assert voice.on_event(retry) is True
    assert retry["spoken_pc"] is True
    assert wait_until(lambda: fresh.spoken == [("Wieder da.", False)])
    voice.close()


def test_calls_during_startup_are_queued_but_not_marked() -> None:
    FakeBackend.reset()
    gate = threading.Event()
    FakeBackend.start_gate = gate
    voice = PcVoice(backend_factory=FakeBackend)
    voice.set_enabled(True)
    assert wait_until(lambda: len(FakeBackend.instances) >= 2)
    helper = FakeBackend.instances[-1]
    assert helper.start_entered.wait(timeout=2.0)
    early = {"speech": "Früher Ruf.", "priority": "normal"}
    # The helper is not ready yet: the call is queued for the PC, but open clients are not muted.
    assert voice.on_event(early) is False
    assert "spoken_pc" not in early
    assert voice.status()["active"] is False
    gate.set()
    FakeBackend.start_gate = None
    assert wait_active(voice)
    assert wait_until(lambda: helper.spoken == [("Früher Ruf.", False)])
    later = {"speech": "Später Ruf.", "priority": "normal"}
    assert voice.on_event(later) is True
    assert later["spoken_pc"] is True
    assert wait_until(lambda: helper.spoken[-1] == ("Später Ruf.", False))
    voice.close()


def test_coach_listener_marks_and_speaks_calls() -> None:
    FakeBackend.reset()
    voice = PcVoice(backend_factory=FakeBackend)
    coach = Coach()
    coach.add_listener(voice.on_event)

    # Off: the call is neither spoken nor marked, so clients speak it.
    off = coach.test_call()
    assert "spoken_pc" not in off
    assert coach.snapshot()["events"] == []

    voice.set_enabled(True)
    assert wait_active(voice)
    backend = active_backend()
    on = coach.test_call()
    assert on["spoken_pc"] is True
    assert wait_until(lambda: backend.spoken == [("Funkcheck. Der Renningenieur ist bereit.", True)])
    state = coach.snapshot(after=on["seq"] - 1)
    assert state["events"][0]["spoken_pc"] is True
    assert "current" not in state

    # A failing listener must never stop the engineer.
    def broken(event: dict) -> None:
        raise RuntimeError("boom")

    coach.add_listener(broken)
    still = coach.test_call()
    assert still["kind"] == "test"
    voice.close()


def test_windows_backend_check_reports_powershell() -> None:
    backend = pcvoice.WindowsVoiceBackend()
    ok, detail = backend.check()
    if pcvoice.os.name == "nt":
        assert ok is True
        assert detail == ""
    else:
        assert ok is False
        assert "Windows" in detail
    assert backend.alive() is False


def test_coach_api_pc_voice_toggle_and_events(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(reader_module, "LMUSharedMemory", no_memory)
    monkeypatch.setattr(pcvoice, "WindowsVoiceBackend", FakeBackend)
    FakeBackend.reset()
    config = Config(data_dir=tmp_path, require_token=False, discovery=False)
    with TestClient(create_app(config)) as client:
        state = client.get("/api/coach").json()
        assert state["pc_voice"] == {
            "enabled": False,
            "available": True,
            "active": False,
            "voice": "",
            "language": "",
            "detail": "",
            "note": "",
        }
        # PC voice off: the test call stays unmarked, so an open client speaks it.
        off = client.post("/api/coach/test").json()["event"]
        assert "spoken_pc" not in off

        on = client.post("/api/coach/voice?enabled=true")
        assert on.status_code == 200
        assert on.json()["pc_voice"]["enabled"] is True
        assert wait_until(lambda: client.get("/api/coach").json()["pc_voice"]["active"])
        pc = client.get("/api/coach").json()["pc_voice"]
        assert pc["voice"] == "Test Stimme"
        assert pc["language"] == "de-DE"
        assert pc["detail"] == ""

        spoken = client.post("/api/coach/test").json()["event"]
        assert spoken["spoken_pc"] is True
        backend = active_backend()
        assert wait_until(lambda: backend.spoken[-1:] == [("Funkcheck. Der Renningenieur ist bereit.", True)])
        events = client.get(f"/api/coach?after={spoken['seq'] - 1}").json()["events"]
        assert len(events) == 1
        assert events[0]["spoken_pc"] is True
        saved = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
        assert saved["pc_voice"] is True

        # Changing the engineer level is spoken on the PC too and marked for clients.
        before = client.get("/api/coach").json()["seq"]
        assert client.post("/api/coach/settings?level=chatty").status_code == 200
        level_event = client.get(f"/api/coach?after={before}").json()["events"][0]
        assert level_event["spoken_pc"] is True
        assert wait_until(lambda: backend.spoken[-1] == ("Renningenieur: Ansage Gesprächig.", False))

        off_again = client.post("/api/coach/voice?enabled=false")
        assert off_again.status_code == 200
        assert off_again.json()["pc_voice"]["enabled"] is False
        saved = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
        assert saved["pc_voice"] is False
        after = client.post("/api/coach/test").json()["event"]
        assert "spoken_pc" not in after
        assert client.post("/api/coach/voice?enabled=vielleicht").status_code == 422
        assert client.post("/api/coach/voice").status_code == 422
        assert client.post("/api/coach/voice?enabled=true").status_code == 200
    # Bridge shutdown closes every helper process that was started.
    assert wait_until(lambda: all(item.closed for item in FakeBackend.instances if item.started))


def test_pc_voice_survives_restart_and_needs_token(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(reader_module, "LMUSharedMemory", no_memory)
    monkeypatch.setattr(pcvoice, "WindowsVoiceBackend", FakeBackend)
    FakeBackend.reset()
    config = Config(data_dir=tmp_path, require_token=False, discovery=False)
    with TestClient(create_app(config)) as client:
        assert client.post("/api/coach/voice?enabled=true").status_code == 200
        assert wait_until(lambda: client.get("/api/coach").json()["pc_voice"]["active"])

    # A restart keeps the setting and speaks again without any client asking.
    with TestClient(create_app(config)) as client:
        state = client.get("/api/coach").json()
        assert state["pc_voice"]["enabled"] is True
        assert wait_until(lambda: client.get("/api/coach").json()["pc_voice"]["active"])
        spoken = client.post("/api/coach/test").json()["event"]
        assert spoken["spoken_pc"] is True

    protected = Config(data_dir=tmp_path / "auth", require_token=True, discovery=False)
    with TestClient(create_app(protected)) as client:
        assert client.get("/api/coach").status_code == 401
        assert client.post("/api/coach/voice?enabled=true").status_code == 401
        protected.ensure()
        headers = {"X-Bridge-Token": protected.token}
        enabled = client.post("/api/coach/voice?enabled=true", headers=headers)
        assert enabled.status_code == 200
        assert enabled.json()["pc_voice"]["enabled"] is True
