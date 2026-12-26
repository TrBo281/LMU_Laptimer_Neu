"""Telemetry data read from LMU.

The bridge only reads data in this version. These types describe one frame of
the player's car, its tyres and the timing tower.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import BaseModel


@dataclass(slots=True)
class TyreFrame:
    temp_left_c: float = 0.0
    temp_center_c: float = 0.0
    temp_right_c: float = 0.0
    pressure_kpa: float = 0.0
    wear_raw: float = 0.0
    brake_temp_c: float = 0.0
    compound: str = ""


class TimingEntry(BaseModel):
    """One car in the timing tower (best effort from scoring memory)."""

    position: int = 0
    name: str = ""
    car_class: str = ""
    laps: int = 0
    last_lap_s: float = 0.0
    best_lap_s: float = 0.0
    gap_s: float = 0.0
    in_pits: bool = False
    is_player: bool = False


@dataclass(slots=True)
class Frame:
    """One normalized sample of the player's car."""

    et: float
    lap_number: int
    lap_dist: float
    speed_kmh: float
    gear: int
    rpm: float
    throttle: float
    brake: float
    steer: float
    fuel_l: float
    fuel_capacity_l: float
    virtual_energy: float
    delta_best: float
    sector: int
    invalid: bool
    in_pits: bool
    position: int
    num_vehicles: int
    track: str
    car: str
    car_class: str
    session_type: str
    last_lap_time: float
    best_lap_time: float
    sector1: float
    sector2: float
    air_temp_c: float
    track_temp_c: float
    rain: float
    wetness: float
    grip: int | None = None
    track_length_m: float = 0.0
    session_time_remaining_s: float = 0.0
    game_phase: int = 0
    yellow_flag_state: int = 0
    sector_flags: list[int] = field(default_factory=list)
    blue_flag: bool = False
    under_yellow: bool = False
    game_running: bool = True
    tyres: list[TyreFrame] = field(default_factory=list)
    timing: list[TimingEntry] = field(default_factory=list)
    pos_x: float = 0.0
    pos_y: float = 0.0
    pos_z: float = 0.0
    gap_ahead_s: float = 0.0
    gap_behind_s: float = 0.0
    tc: int = 0
    abs: int = 0
    brake_bias: float = 0.0
    battery_charge: float = 0.0
    regen: float = 0.0
    damage: list[int] = field(default_factory=list)
    penalties: int = 0


class Health(BaseModel):
    status: str = "ok"
    version: str
    source: str = "shmem"
    connected: bool = False
    track: str = ""
    car: str = ""
    lap_number: int = 0
    frames_received: int = 0
    error: str = ""


class Status(BaseModel):
    ok: bool = True
    version: str
    connected: bool = False
    track: str = ""
    car: str = ""
    lap_number: int = 0
    frames_received: int = 0
    error: str = ""
