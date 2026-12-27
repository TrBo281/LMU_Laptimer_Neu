"""Tests for the shared-memory reader and the reader loop (no game required)."""

from __future__ import annotations

import time
import types

import pytest

from lmu_bridge import reader as reader_module
from lmu_bridge.lmu import shmem
from lmu_bridge.models import Frame


def make_frame() -> Frame:
    return Frame(
        et=12.5,
        lap_number=3,
        lap_dist=450.0,
        speed_kmh=180.0,
        gear=4,
        rpm=6000.0,
        throttle=0.9,
        brake=0.0,
        steer=0.0,
        fuel_l=40.0,
        fuel_capacity_l=70.0,
        virtual_energy=0.8,
        delta_best=-0.2,
        sector=1,
        invalid=False,
        in_pits=False,
        position=2,
        num_vehicles=10,
        track="Circuit de la Sarthe",
        car="Ferrari 499P",
        car_class="Hypercar",
        session_type="practice",
        last_lap_time=0.0,
        best_lap_time=0.0,
        sector1=0.0,
        sector2=0.0,
        air_temp_c=20.0,
        track_temp_c=25.0,
        rain=0.0,
        wetness=0.0,
    )


class FakeControl:
    instances: list["FakeControl"] = []

    def __init__(self, mmap_name, data_struct) -> None:
        self.mmap_name = mmap_name
        self.data_struct = data_struct
        self.access_mode = None
        self.updates = 0
        self.closed = False
        self.data = data_struct()
        FakeControl.instances.append(self)

    def create(self, access_mode: int = 0) -> None:
        self.access_mode = access_mode

    def update(self) -> None:
        self.updates += 1

    def close(self) -> None:
        self.closed = True


def test_reader_opens_mapping_through_mmap_control(monkeypatch) -> None:
    FakeControl.instances.clear()
    monkeypatch.setattr(shmem, "lmu_mmap", types.SimpleNamespace(MMapControl=FakeControl))
    monkeypatch.setattr(shmem.sys, "platform", "win32")

    reader = shmem.LMUSharedMemory()
    control = FakeControl.instances[-1]

    assert control.mmap_name == "LMU_Data"
    assert control.data_struct is shmem.lmu_data.LMUObjectOut
    assert control.access_mode == 0  # copy access, not direct

    info = reader.info()
    assert info["mmf"] == "LMU_Data"
    assert control.updates >= 1

    assert reader.is_game_running() is False
    assert reader.read_frame() is None

    reader.close()
    assert control.closed is True


def test_sector_number_is_one_based_and_ignores_pit_bit() -> None:
    assert shmem.sector_number(0) == 1
    assert shmem.sector_number(1) == 2
    assert shmem.sector_number(2) == 3
    # Pit lane is stored in the sign bit: 0x80000002 means sector 3.
    assert shmem.sector_number(-2147483646) == 3


def test_reader_without_library_reports_reason(monkeypatch) -> None:
    monkeypatch.setattr(shmem, "lmu_data", None)
    monkeypatch.setattr(shmem, "lmu_mmap", None)

    with pytest.raises(shmem.SharedMemoryUnavailable, match="pyLMUSharedMemory missing"):
        shmem.LMUSharedMemory()


class FakeSharedMemory:
    def __init__(self) -> None:
        self.closed = False

    def read_frame(self) -> Frame:
        return make_frame()

    def close(self) -> None:
        self.closed = True


def test_reader_loop_keeps_newest_frame(monkeypatch) -> None:
    fake = FakeSharedMemory()
    monkeypatch.setattr(reader_module, "LMUSharedMemory", lambda: fake)

    reader = reader_module.Reader(sample_hz=50.0)
    reader.start()
    deadline = time.monotonic() + 2.0
    while reader.frames_received() < 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    reader.stop()

    assert reader.frames_received() >= 2
    latest = reader.latest()
    assert latest is not None
    assert latest.track == "Circuit de la Sarthe"
    assert reader.error() == ""
    assert fake.closed is True


def test_reader_reports_missing_mapping(monkeypatch) -> None:
    def unavailable():
        raise shmem.SharedMemoryUnavailable("no mapping")

    monkeypatch.setattr(reader_module, "LMUSharedMemory", unavailable)

    reader = reader_module.Reader()
    reader.start()
    deadline = time.monotonic() + 2.0
    while not reader.error() and time.monotonic() < deadline:
        time.sleep(0.01)
    reader.stop()

    assert "no mapping" in reader.error()
    assert reader.latest() is None
