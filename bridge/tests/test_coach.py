"""Tests for the live engineer: modes, spoken calls, fuel strategy, API."""

from __future__ import annotations

import json
import time

from fastapi.testclient import TestClient

from lmu_bridge import reader as reader_module
from lmu_bridge.api import create_app
from lmu_bridge.coach import Coach
from lmu_bridge.config import Config
from lmu_bridge.demo import _Driver
from lmu_bridge.lmu.shmem import SharedMemoryUnavailable
from lmu_bridge.models import TyreFrame
from lmu_bridge.recorder import Recorder
from lmu_bridge.store import SessionStore

from builders import LAP_LENGTH_M, make_frame, make_lap


def no_memory():
    raise SharedMemoryUnavailable("test")


def make_tyres(temp: float = 90.0, brake: float = 300.0, hot: int | None = None, hot_temp: float = 120.0,
               hot_brake: int | None = None, hot_brake_temp: float = 900.0) -> list[TyreFrame]:
    tyres = []
    for index in range(4):
        value = hot_temp if index == hot else temp
        brake_value = hot_brake_temp if index == hot_brake else brake
        tyres.append(
            TyreFrame(
                temp_left_c=value - 2.0,
                temp_center_c=value,
                temp_right_c=value + 2.0,
                pressure_kpa=170.0,
                wear_raw=0.1,
                brake_temp_c=brake_value,
                compound="medium",
            )
        )
    return tyres


def events(coach: Coach, after: int = 0) -> list[dict]:
    """All spoken calls so far (sequence numbers start at 1)."""
    return coach.snapshot(after=max(after, 0))["events"]


def speeches(coach: Coach) -> list[str]:
    return [event["speech"] for event in events(coach)]


def latest(coach: Coach) -> dict:
    return events(coach)[-1]


def kinds(coach: Coach) -> list[str]:
    return [event["kind"] for event in events(coach)]


def race_coach(fuel_start: float, fuel_end: float, ve_start: float = 0.5, ve_end: float = 0.5,
               remaining: float = 300.0, mode: str = "race", session_type: str = "race",
               level: str = "normal") -> Coach:
    coach = Coach(mode=mode, level=level)
    coach.ingest(
        make_frame(et=0.0, lap_number=0, lap_dist=10.0, session_type=session_type, fuel_l=fuel_start,
                   virtual_energy=ve_start, session_time_remaining_s=remaining + 60.0, sector=1),
        now=5000.0,
    )
    coach.ingest(
        make_frame(et=60.0, lap_number=1, lap_dist=0.0, session_type=session_type, last_lap_time=60.0,
                   sector1=20.0, sector2=40.0, fuel_l=fuel_end, virtual_energy=ve_end,
                   session_time_remaining_s=remaining, sector=1),
        now=5060.0,
    )
    return coach


def test_coach_lap_calls_best_tip_invalid_and_pit_lap() -> None:
    coach = Coach(mode="coach")
    coach.ingest(make_frame(et=0.0, lap_number=0, lap_dist=10.0, fuel_l=60.0, sector=1), now=1000.0)
    # First clean lap: 60.0 s, 2.5 l used, sectors 20 / 20 / 20.
    coach.ingest(
        make_frame(et=60.0, lap_number=1, lap_dist=0.0, last_lap_time=60.0, sector1=20.0, sector2=40.0,
                   fuel_l=57.5, sector=1),
        now=1060.0,
    )
    first = latest(coach)
    assert first["kind"] == "lap"
    assert first["priority"] == "normal"
    assert first["tone"] == "ok"
    assert first["speech"] == "Runde 1: 1 Minute 0,0 Sekunden."
    assert first["lap"] == 1
    assert "text" not in first

    # Second lap: 1.2 s slower, sector 1 costs 0.5 s -> call with tip.
    coach.ingest(
        make_frame(et=121.2, lap_number=2, lap_dist=0.0, last_lap_time=61.2, sector1=20.5, sector2=40.8,
                   fuel_l=55.0, sector=1),
        now=1121.2,
    )
    second = latest(coach)
    assert second["speech"] == (
        "Runde 2: 1 Minute 1,2 Sekunden. 1,2 Sekunden über Bestzeit. Tipp: Sektor 1 kostet 0,5 Sekunden."
    )
    assert second["tone"] == "warn"

    # Third lap: new best by 0.5 s, no sector loss.
    coach.ingest(
        make_frame(et=180.7, lap_number=3, lap_dist=0.0, last_lap_time=59.5, sector1=19.8, sector2=39.6,
                   fuel_l=52.5, sector=1),
        now=1180.7,
    )
    best = latest(coach)
    assert best["speech"] == "Neue Bestzeit! 59,5 Sekunden."
    assert best["priority"] == "high"
    assert best["tone"] == "ok"

    # Fourth lap is invalidated during the lap.
    coach.ingest(make_frame(et=190.0, lap_number=3, lap_dist=400.0, invalid=True, fuel_l=52.0, sector=1), now=1190.0)
    assert latest(coach)["kind"] == "lap"  # still the old best call
    coach.ingest(
        make_frame(et=240.5, lap_number=4, lap_dist=0.0, last_lap_time=59.8, sector1=19.9, sector2=39.7,
                   fuel_l=50.0, sector=1),
        now=1240.5,
    )
    invalid = latest(coach)
    assert invalid["speech"] == "Runde 4 ungültig."
    assert invalid["priority"] == "high"

    # Pit entry is called, but the pit lap itself gets no lap call.
    coach.ingest(make_frame(et=250.0, lap_number=4, lap_dist=500.0, in_pits=True, fuel_l=55.0, sector=1), now=1250.0)
    assert latest(coach)["speech"] == "Boxengasse. Tempolimit beachten."
    before = coach.snapshot()["seq"]
    coach.ingest(
        make_frame(et=320.0, lap_number=5, lap_dist=0.0, last_lap_time=79.5, in_pits=False, sector1=25.0,
                   sector2=50.0, fuel_l=56.0, sector=1),
        now=1320.0,
    )
    assert coach.snapshot()["seq"] == before
    assert all(not speech.startswith("Runde 5") for speech in speeches(coach))


def test_race_mode_laps_without_tips_and_coach_mode_without_race_calls() -> None:
    race = Coach()  # default mode: Renningenieur
    race.ingest(make_frame(et=0.0, lap_number=0, lap_dist=10.0, fuel_l=60.0, sector=1), now=1000.0)
    race.ingest(
        make_frame(et=60.0, lap_number=1, lap_dist=0.0, last_lap_time=60.0, sector1=20.0, sector2=40.0,
                   fuel_l=57.5, sector=1),
        now=1060.0,
    )
    race.ingest(
        make_frame(et=121.2, lap_number=2, lap_dist=0.0, last_lap_time=61.2, sector1=20.5, sector2=40.8,
                   fuel_l=55.0, sector=1),
        now=1121.2,
    )
    slower = latest(race)
    assert slower["speech"] == "Runde 2: 1 Minute 1,2 Sekunden. 1,2 Sekunden über Bestzeit."
    assert "Tipp" not in slower["speech"]

    # Race calls (position, gap, fuel plan, pit window) stay silent in coach mode.
    coach = Coach(mode="coach")
    coach.ingest(make_frame(et=0.0, lap_number=0, lap_dist=10.0, session_type="race", fuel_l=10.5,
                            virtual_energy=0.2, session_time_remaining_s=360.0, position=3,
                            num_vehicles=10, sector=1), now=5000.0)
    coach.ingest(make_frame(et=0.5, lap_number=0, lap_dist=20.0, session_type="race", fuel_l=10.4,
                            virtual_energy=0.2, session_time_remaining_s=359.5, position=2,
                            num_vehicles=10, sector=1, gap_ahead_s=0.4, gap_behind_s=0.3), now=5000.5)
    assert not any(kind in ("position", "gap") for kind in kinds(coach))
    coach.ingest(
        make_frame(et=60.0, lap_number=1, lap_dist=0.0, session_type="race", last_lap_time=60.0,
                   sector1=20.0, sector2=40.0, fuel_l=7.5, virtual_energy=0.16,
                   session_time_remaining_s=300.0, position=2, num_vehicles=10, sector=1),
        now=5060.0,
    )
    coach_speeches = speeches(coach)
    assert any(text.startswith("Runde 1:") for text in coach_speeches)
    assert not any("Box in" in text or "fehlen" in text or "bis zum Ziel" in text for text in coach_speeches)
    # Low fuel is a safety call and stays in coach mode.
    assert any("Kraftstoff reicht nur noch" in text for text in coach_speeches)
    # Sector tips are coaching: the race engineer stays quiet on sector changes.
    race.ingest(make_frame(et=122.0, lap_number=2, lap_dist=500.0, sector=1, best_lap_time=60.0), now=1122.0)
    race.ingest(make_frame(et=122.2, lap_number=2, lap_dist=520.0, sector=2, best_lap_time=60.0,
                           delta_best=-0.4), now=1122.2)
    assert not any(kind == "sector" for kind in kinds(race))


def test_levels_filter_and_emit_confirmation() -> None:
    quiet = Coach(mode="coach", level="quiet")
    quiet.ingest(make_frame(et=0.0, lap_number=1, lap_dist=500.0, sector=1, best_lap_time=60.0), now=1000.0)
    quiet.ingest(
        make_frame(et=0.2, lap_number=1, lap_dist=520.0, sector=2, best_lap_time=60.0, delta_best=-0.4),
        now=1000.2,
    )
    assert events(quiet) == []  # sector calls need the normal level
    assert quiet.set_level("normal") is True
    assert latest(quiet)["speech"] == "Coach: Ansage Normal."
    quiet.ingest(make_frame(et=0.4, lap_number=1, lap_dist=540.0, sector=1, best_lap_time=60.0), now=1000.4)
    quiet.ingest(
        make_frame(et=0.6, lap_number=1, lap_dist=560.0, sector=2, best_lap_time=60.0, delta_best=-0.4),
        now=1000.6,
    )
    assert latest(quiet)["kind"] == "sector"
    assert quiet.set_level("bogus") is False

    off = Coach(level="off")
    off.ingest(make_frame(et=0.0, lap_number=0, lap_dist=10.0, fuel_l=60.0), now=2000.0)
    off.ingest(
        make_frame(et=60.0, lap_number=1, lap_dist=0.0, last_lap_time=60.0, sector1=20.0, sector2=40.0,
                   fuel_l=57.5),
        now=2060.0,
    )
    assert events(off) == []
    assert "current" not in off.snapshot()
    assert "log" not in off.snapshot()
    test_event = off.test_call()
    assert test_event["kind"] == "test"
    assert test_event["speech"] == "Funkcheck. Der Renningenieur ist bereit."
    assert "text" not in test_event
    assert latest(off)["kind"] == "test"
    off.set_level("off")
    assert latest(off)["speech"] == "Ansagen aus."
    off.set_level("normal")
    assert latest(off)["speech"] == "Renningenieur: Ansage Normal."


def test_sector_calls_use_previous_sector_and_tone() -> None:
    coach = Coach(mode="coach")
    coach.ingest(make_frame(et=0.0, lap_number=1, lap_dist=700.0, sector=1, best_lap_time=60.0), now=1000.0)
    coach.ingest(
        make_frame(et=0.5, lap_number=1, lap_dist=720.0, sector=2, best_lap_time=60.0, delta_best=-0.32),
        now=1000.5,
    )
    event = latest(coach)
    assert event["speech"] == "Sektor 1: 0,3 Sekunden Vorsprung."
    assert event["tone"] == "ok"

    coach.ingest(make_frame(et=1.0, lap_number=1, lap_dist=1700.0, sector=2, best_lap_time=60.0), now=1001.0)
    coach.ingest(
        make_frame(et=1.5, lap_number=1, lap_dist=1720.0, sector=3, best_lap_time=60.0, delta_best=0.22),
        now=1001.5,
    )
    event = latest(coach)
    assert event["speech"] == "Sektor 2: 0,2 Sekunden Rückstand."
    assert event["tone"] == "warn"

    # Small deltas and missing reference stay quiet.
    seq = coach.snapshot()["seq"]
    coach.ingest(make_frame(et=2.0, lap_number=1, lap_dist=3000.0, sector=3, best_lap_time=60.0), now=1002.0)
    coach.ingest(
        make_frame(et=60.5, lap_number=2, lap_dist=10.0, sector=1, best_lap_time=60.0, delta_best=0.1),
        now=1060.5,
    )
    coach.ingest(
        make_frame(et=61.0, lap_number=2, lap_dist=20.0, sector=2, best_lap_time=60.0, delta_best=0.05),
        now=1061.0,
    )
    assert coach.snapshot()["seq"] == seq


def test_tyre_brake_and_cold_calls() -> None:
    coach = Coach(mode="coach")
    coach.ingest(make_frame(et=0.0, lap_number=2, lap_dist=100.0, speed_kmh=120.0, sector=1,
                            tyres=make_tyres()), now=1000.0)
    # Hot right front (index 1) for 3 seconds -> one call, then cooldown.
    for step in range(1, 9):
        coach.ingest(
            make_frame(et=step * 0.5, lap_number=2, lap_dist=100.0 + step * 10.0, speed_kmh=120.0, sector=1,
                       tyres=make_tyres(hot=1)),
            now=1000.0 + step * 0.5,
        )
    hot_events = [event for event in events(coach) if event["kind"] == "tyres"]
    assert len(hot_events) == 1
    assert hot_events[0]["speech"] == "Reifen zu heiß: Vorne rechts 120 Grad."
    assert hot_events[0]["priority"] == "high"
    assert hot_events[0]["tone"] == "bad"

    # Hot left rear brake for 3 seconds.
    for step in range(9, 23):
        coach.ingest(
            make_frame(et=step * 0.5, lap_number=2, lap_dist=100.0 + step * 10.0, speed_kmh=120.0, sector=1,
                       tyres=make_tyres(hot_brake=2)),
            now=1000.0 + step * 0.5,
        )
    brake_events = [event for event in events(coach) if event["kind"] == "brakes"]
    assert len(brake_events) == 1
    assert brake_events[0]["speech"] == "Bremsen zu heiß: Hinten links 900 Grad."
    assert brake_events[0]["priority"] == "high"

    cold = Coach(mode="coach")
    cold.ingest(make_frame(et=0.0, lap_number=0, lap_dist=10.0, speed_kmh=80.0, tyres=make_tyres(temp=45.0)), now=3000.0)
    for step in range(1, 21):
        cold.ingest(
            make_frame(et=step * 0.5, lap_number=0, lap_dist=10.0 + step * 10.0, speed_kmh=80.0,
                       tyres=make_tyres(temp=45.0)),
            now=3000.0 + step * 0.5,
        )
    cold_events = [event for event in events(cold) if event["kind"] == "tyres"]
    assert len(cold_events) == 1
    assert cold_events[0]["speech"] == "Reifen noch kalt. Vorsichtig pushen."
    assert cold_events[0]["priority"] == "normal"

    # Tyre and brake tips are coaching: the race engineer does not call them.
    race = Coach()
    race.ingest(make_frame(et=0.0, lap_number=2, lap_dist=100.0, speed_kmh=120.0, sector=1,
                           tyres=make_tyres()), now=1000.0)
    for step in range(1, 17):
        race.ingest(
            make_frame(et=step * 0.5, lap_number=2, lap_dist=100.0 + step * 10.0, speed_kmh=120.0, sector=1,
                       tyres=make_tyres(hot=1, hot_brake=2)),
            now=1000.0 + step * 0.5,
        )
    assert not any(kind in ("tyres", "brakes") for kind in kinds(race))


def test_flags_position_gaps_and_pit_calls() -> None:
    coach = Coach(level="chatty")
    base = make_frame(et=0.0, lap_number=2, lap_dist=100.0, session_type="race", position=3, num_vehicles=10,
                      sector=1)
    coach.ingest(base, now=1000.0)
    coach.ingest(make_frame(et=0.5, lap_number=2, lap_dist=120.0, session_type="race", position=3, num_vehicles=10,
                            sector=1, under_yellow=True, sector_flags=[0, 1, 0]), now=1000.5)
    assert latest(coach)["speech"] == "Gelbe Flagge! Vorsicht."
    assert latest(coach)["priority"] == "high"
    coach.ingest(make_frame(et=1.0, lap_number=2, lap_dist=140.0, session_type="race", position=3, num_vehicles=10,
                            sector=1), now=1001.0)
    assert latest(coach)["speech"] == "Strecke wieder frei."
    coach.ingest(make_frame(et=1.5, lap_number=2, lap_dist=160.0, session_type="race", position=3, num_vehicles=10,
                            sector=1, blue_flag=True), now=1001.5)
    assert latest(coach)["speech"] == "Blaue Flagge! Platz machen."
    coach.ingest(make_frame(et=2.0, lap_number=2, lap_dist=180.0, session_type="race", position=2, num_vehicles=10,
                            sector=1, gap_ahead_s=0.4), now=1002.0)
    tail = events(coach)[-2:]
    assert tail[0]["speech"] == "Du bist jetzt auf Platz 2."
    assert tail[0]["tone"] == "ok"
    assert tail[1]["speech"] == "Nur 0,4 Sekunden hinter dem Vordermann. Angriff!"
    coach.ingest(make_frame(et=2.5, lap_number=2, lap_dist=200.0, session_type="race", position=2, num_vehicles=10,
                            sector=1, gap_behind_s=0.3), now=1002.5)
    assert latest(coach)["speech"] == "Druck von hinten: 0,3 Sekunden."
    # Gap calls cool down.
    seq = coach.snapshot()["seq"]
    coach.ingest(make_frame(et=3.0, lap_number=2, lap_dist=220.0, session_type="race", position=2, num_vehicles=10,
                            sector=1, gap_behind_s=0.25), now=1003.0)
    assert coach.snapshot()["seq"] == seq
    # Pit entry and exit (race mode).
    coach.ingest(make_frame(et=3.5, lap_number=2, lap_dist=240.0, session_type="race", position=2, num_vehicles=10,
                            sector=1, in_pits=True), now=1003.5)
    assert latest(coach)["speech"] == "Boxengasse. Tempolimit beachten."
    coach.ingest(make_frame(et=4.0, lap_number=2, lap_dist=260.0, session_type="race", position=2, num_vehicles=10,
                            sector=1), now=1004.0)
    assert latest(coach)["speech"] == "Box verlassen."

    # Position changes are ignored in practice.
    practice = Coach()
    practice.ingest(make_frame(et=0.0, lap_number=1, lap_dist=100.0, sector=1, position=3), now=2000.0)
    practice.ingest(make_frame(et=0.5, lap_number=1, lap_dist=120.0, sector=1, position=2), now=2000.5)
    assert events(practice) == []

    # Flags stay active in coach mode; position and gap calls stay silent.
    coach_mode = Coach(mode="coach")
    coach_mode.ingest(make_frame(et=0.0, lap_number=2, lap_dist=100.0, session_type="race", position=3,
                                 num_vehicles=10, sector=1), now=1000.0)
    coach_mode.ingest(make_frame(et=0.5, lap_number=2, lap_dist=120.0, session_type="race", position=2,
                                 num_vehicles=10, sector=1, gap_ahead_s=0.4, under_yellow=True), now=1000.5)
    coach_mode_events = events(coach_mode)
    assert [event["speech"] for event in coach_mode_events] == ["Gelbe Flagge! Vorsicht."]


def test_fuel_strategy_and_pit_window() -> None:
    saving = race_coach(10.5, 7.5, ve_start=0.20, ve_end=0.16)
    state = saving.snapshot()
    strategy = state["strategy"]
    assert strategy["laps_to_go"] == 5
    assert strategy["avg_fuel_l"] == 3.0
    assert strategy["avg_lap_s"] == 60.0
    assert strategy["fuel_now_l"] == 7.5
    assert strategy["fuel_needed_l"] == 15.0
    assert strategy["fuel_short_l"] == 7.5
    assert strategy["fuel_margin_l"] == -7.5
    assert strategy["saving_per_lap_l"] == 1.5
    assert strategy["laps_until_pit"] == 2

    log = events(saving)
    messages = [event["speech"] for event in log]
    assert "Kraftstoff reicht nur noch für 2,5 Runden." in messages
    assert "Noch 5 Runden: 15,0 Liter nötig, 7,5 Liter fehlen. Sprit sparen: 1,5 Liter pro Runde." in messages
    assert "Box in 2 Runden." in messages
    assert "Virtuelle Energie sparen: 0,8 Prozent pro Runde, noch 5 Runden." in messages
    # 2.5 laps left is not yet critical; the low-fuel warning stays quiet.
    low = next(event for event in log if event["speech"].startswith("Kraftstoff reicht nur noch"))
    assert low["priority"] == "normal"
    plan = next(event for event in log if "fehlen" in event["speech"])
    assert plan["priority"] == "high"
    assert plan["tone"] == "warn"
    pit = next(event for event in log if event["speech"] == "Box in 2 Runden.")
    assert pit["kind"] == "pit"
    assert pit["priority"] == "normal"
    # Fuel plan, pit window and VE saving all arrive in the same batch, in order.
    batch = [event["speech"] for event in log if event["kind"] in ("fuel", "pit")]
    assert batch == [
        "Kraftstoff reicht nur noch für 2,5 Runden.",
        "Noch 5 Runden: 15,0 Liter nötig, 7,5 Liter fehlen. Sprit sparen: 1,5 Liter pro Runde.",
        "Box in 2 Runden.",
        "Virtuelle Energie sparen: 0,8 Prozent pro Runde, noch 5 Runden.",
    ]

    # Switching to Coach and back keeps the live strategy: no gap until the next lap.
    before_switch = saving.snapshot()["strategy"]
    assert saving.set_mode("coach") is True
    assert saving.snapshot()["mode"] == "coach"
    assert saving.snapshot()["strategy"] == before_switch
    assert saving.set_mode("race") is True
    assert saving.snapshot()["strategy"] == before_switch

    # One lap of fuel left: pit now call with high priority.
    almost_empty = race_coach(6.0, 3.2, ve_start=0.5, ve_end=0.49)
    log = events(almost_empty)
    fast_empty = next(event for event in log if "fast leer" in event["speech"])
    assert fast_empty["speech"] == "Kraftstoff fast leer! Ab in die Box."
    assert fast_empty["priority"] == "high"
    assert fast_empty["tone"] == "bad"
    now_pit = next(event for event in log if event["speech"].startswith("Jetzt in die Box"))
    assert now_pit["speech"] == "Jetzt in die Box! Der Kraftstoff reicht nicht mehr."
    assert now_pit["priority"] == "high"
    assert almost_empty.snapshot()["strategy"]["laps_until_pit"] == 0

    # Exactly one lap of fuel left: "Box in 1 Runde."
    one_lap = race_coach(7.9, 5.4)  # used 2.5 l, 5.4 l left -> 2.16 laps -> pit in 1 lap
    assert one_lap.snapshot()["strategy"]["laps_until_pit"] == 1
    assert "Box in 1 Runde." in speeches(one_lap)

    # Enough fuel for the finish: called once, no pit window.
    enough = race_coach(60.0, 57.5)
    strategy = enough.snapshot()["strategy"]
    assert strategy["laps_to_go"] == 5
    assert strategy["fuel_needed_l"] == 12.5
    assert strategy["fuel_short_l"] == 0.0
    assert strategy["fuel_margin_l"] == 45.0
    assert strategy["laps_until_pit"] is None
    log = events(enough)
    assert [event["speech"] for event in log if event["kind"] == "fuel"] == [
        "Kraftstoff reicht bis zum Ziel. Am Ziel bleiben etwa 45,0 Liter übrig."
    ]
    # Second lap: still enough fuel, the call is not repeated.
    enough.ingest(
        make_frame(et=120.0, lap_number=2, lap_dist=0.0, session_type="race", last_lap_time=60.0,
                   sector1=20.0, sector2=40.0, fuel_l=55.0, virtual_energy=0.5,
                   session_time_remaining_s=240.0, sector=1),
        now=5120.0,
    )
    assert [event["speech"] for event in events(enough) if event["kind"] == "fuel"] == [
        "Kraftstoff reicht bis zum Ziel. Am Ziel bleiben etwa 45,0 Liter übrig."
    ]
    assert enough.snapshot()["strategy"]["laps_to_go"] == 4

    # Race without a time limit (lap count): no fuel plan or pit calls, no laps-to-go figure.
    lap_race = race_coach(60.0, 57.5, remaining=0.0)
    lap_strategy = lap_race.snapshot()["strategy"]
    assert lap_strategy is not None
    assert lap_strategy["laps_to_go"] is None
    assert lap_strategy["fuel_needed_l"] is None
    assert lap_strategy["laps_until_pit"] is None
    assert [event for event in events(lap_race) if event["kind"] in ("fuel", "pit")] == []

    # Practice session: no race strategy, only the lap call and low-fuel safety.
    practice = race_coach(10.5, 7.5, session_type="practice")
    assert practice.snapshot()["strategy"] is None
    practice_messages = speeches(practice)
    assert not any("Box in" in text or "fehlen" in text or "bis zum Ziel" in text for text in practice_messages)
    lap = next(event for event in events(practice) if event["kind"] == "lap")
    assert lap["speech"].startswith("Runde 1:")

    # Low virtual energy is called during a lap.
    low = Coach()
    low.ingest(make_frame(et=0.0, lap_number=1, lap_dist=10.0, virtual_energy=0.2, sector=1), now=6000.0)
    low.ingest(make_frame(et=0.5, lap_number=1, lap_dist=20.0, virtual_energy=0.05, sector=1), now=6000.5)
    assert latest(low)["speech"] == "Virtuelle Energie fast leer!"
    assert latest(low)["tone"] == "bad"


def test_fuel_safety_critical_call_not_blocked_and_empty_tank() -> None:
    # 30 s laps: the hint "reicht nur noch" comes first, the critical call 30 s
    # later must not be blocked by the hint's cooldown.
    coach = Coach()
    coach.ingest(make_frame(et=0.0, lap_number=0, lap_dist=10.0, session_type="race", fuel_l=9.75,
                            session_time_remaining_s=360.0, sector=1), now=5000.0)
    for lap, fuel in ((1, 7.25), (2, 4.75), (3, 2.25)):
        coach.ingest(
            make_frame(et=30.0 * lap, lap_number=lap, lap_dist=0.0, session_type="race", last_lap_time=30.0,
                       sector1=10.0, sector2=20.0, fuel_l=fuel, session_time_remaining_s=360.0 - 30.0 * lap,
                       sector=1),
            now=5000.0 + 30.0 * lap,
        )
    messages = speeches(coach)
    hint = "Kraftstoff reicht nur noch für 2,9 Runden."
    critical = "Kraftstoff fast leer! Ab in die Box."
    assert hint in messages
    assert critical in messages
    assert messages.index(critical) > messages.index(hint)

    # Empty tank: the critical warning still comes and the strategy reaches zero laps to pit.
    empty = race_coach(6.0, 0.0)
    assert any(event["speech"] == critical for event in events(empty))
    strategy = empty.snapshot()["strategy"]
    assert strategy["fuel_now_l"] == 0.0
    assert strategy["laps_until_pit"] == 0
    assert strategy["fuel_short_l"] == strategy["fuel_needed_l"]


def test_consistency_call_only_on_chatty() -> None:
    def three_laps(level: str) -> Coach:
        coach = Coach(mode="coach", level=level)
        coach.ingest(make_frame(et=0.0, lap_number=0, lap_dist=10.0, fuel_l=60.0, sector=1), now=7000.0)
        for index, lap_time in enumerate((60.0, 60.1, 60.15)):
            coach.ingest(
                make_frame(et=60.0 * (index + 1) + 1.0, lap_number=index + 1, lap_dist=0.0,
                           last_lap_time=lap_time, fuel_l=60.0 - 2.5 * (index + 1), sector=1),
                now=7000.0 + 60.0 * (index + 1),
            )
        return coach

    chatty = three_laps("chatty")
    pace = [event for event in events(chatty) if event["kind"] == "pace"]
    assert len(pace) == 1
    assert pace[0]["speech"] == "Sehr konstant: 3 Runden innerhalb von 0,3 Sekunden."
    assert [event for event in events(three_laps("normal")) if event["kind"] == "pace"] == []

    # In race mode the consistency hint is a coaching call and stays silent.
    race = Coach(level="chatty")
    race.ingest(make_frame(et=0.0, lap_number=0, lap_dist=10.0, fuel_l=60.0, sector=1), now=7000.0)
    for index, lap_time in enumerate((60.0, 60.1, 60.15)):
        race.ingest(
            make_frame(et=60.0 * (index + 1) + 1.0, lap_number=index + 1, lap_dist=0.0,
                       last_lap_time=lap_time, fuel_l=60.0 - 2.5 * (index + 1), sector=1),
            now=7000.0 + 60.0 * (index + 1),
        )
    assert [event for event in events(race) if event["kind"] == "pace"] == []


def test_live_prediction_uses_best_lap_from_store(tmp_path) -> None:
    store = SessionStore(tmp_path)
    session = {
        "id": "20261226-100000-pred",
        "started_at": "2026-12-26T10:00:00+00:00",
        "ended_at": None,
        "track": "Test Circuit",
        "car": "Test GT3",
        "car_class": "GT3",
        "session_type": "practice",
        "conditions": {},
        "fuel_capacity_l": 70.0,
        "track_length_m": LAP_LENGTH_M,
        "laps": [make_lap(lap_time=60.0, lap_number=1)],
        "events": [],
    }
    store.save(session)
    assert store.list_sessions()[0]["best_lap_ms"] == 60000

    coach = Coach(store=store)
    # Bridge starts right at the line, so the lap start is known.
    coach.ingest(make_frame(et=100.0, lap_number=1, lap_dist=0.0, sector=1, best_lap_time=60.0), now=1000.0)
    assert coach.snapshot()["predicted_lap_s"] is None  # no distance yet at the start line
    coach.ingest(make_frame(et=130.0, lap_number=1, lap_dist=1500.0, sector=1, best_lap_time=60.0), now=1001.0)
    state = coach.snapshot()
    assert state["lap_elapsed_s"] == 30.0
    assert state["predicted_lap_s"] == 60.0
    assert state["predicted_delta_s"] == 0.0
    # Two seconds slower at the same track position -> two seconds lost at the line.
    coach.ingest(make_frame(et=134.0, lap_number=1, lap_dist=1600.0, sector=1, best_lap_time=60.0), now=1002.0)
    state = coach.snapshot()
    assert state["lap_elapsed_s"] == 34.0
    assert state["predicted_lap_s"] == 62.0
    assert state["predicted_delta_s"] == 2.0

    # Attaching in the middle of a lap keeps the prediction off until the next crossing.
    late = Coach(store=store)
    late.ingest(make_frame(et=500.0, lap_number=4, lap_dist=1500.0, sector=1, best_lap_time=60.0), now=2000.0)
    late.ingest(make_frame(et=501.0, lap_number=4, lap_dist=1520.0, sector=1, best_lap_time=60.0), now=2001.0)
    assert late.snapshot()["lap_elapsed_s"] is None
    assert late.snapshot()["predicted_lap_s"] is None
    late.ingest(make_frame(et=530.0, lap_number=5, lap_dist=0.0, last_lap_time=60.0, sector1=20.0, sector2=40.0,
                           sector=1, best_lap_time=60.0), now=2030.0)
    late.ingest(make_frame(et=540.0, lap_number=5, lap_dist=500.0, sector=1, best_lap_time=60.0), now=2040.0)
    assert late.snapshot()["lap_elapsed_s"] == 10.0
    assert late.snapshot()["predicted_lap_s"] == 60.0


def test_restart_mid_session_compares_with_stored_best(tmp_path) -> None:
    store = SessionStore(tmp_path)
    session = {
        "id": "20261226-110000-seed",
        "started_at": "2026-12-26T11:00:00+00:00",
        "ended_at": None,
        "track": "Test Circuit",
        "car": "Test GT3",
        "car_class": "GT3",
        "session_type": "practice",
        "conditions": {},
        "fuel_capacity_l": 70.0,
        "track_length_m": LAP_LENGTH_M,
        "laps": [make_lap(lap_time=60.0, lap_number=1)],
        "events": [],
    }
    store.save(session)
    assert store.list_sessions()[0]["best_lap_ms"] == 60000

    coach = Coach(store=store, mode="coach")
    # The bridge starts again in the middle of lap 3: the stored best counts
    # (60.0 s, sectors 20 / 20 / 20).
    coach.ingest(make_frame(et=100.0, lap_number=3, lap_dist=1500.0, fuel_l=50.0, sector=1), now=1000.0)
    # Lap 4 in 62.0 s with 1.0 s lost in sector 3 -> compared with the stored best, with a tip.
    coach.ingest(
        make_frame(et=160.0, lap_number=4, lap_dist=0.0, last_lap_time=62.0, sector1=20.5, sector2=41.0,
                   fuel_l=47.5, sector=1),
        now=1060.0,
    )
    slower = latest(coach)
    assert slower["speech"] == (
        "Runde 4: 1 Minute 2,0 Sekunden. 2,0 Sekunden über Bestzeit. Tipp: Sektor 3 kostet 1,0 Sekunden."
    )
    # Next lap 59.0 s is a real new best against the stored 60.0 s, not against the 62.0 s lap.
    coach.ingest(
        make_frame(et=219.0, lap_number=5, lap_dist=0.0, last_lap_time=59.0, sector1=19.7, sector2=39.4,
                   fuel_l=45.0, sector=1),
        now=1119.0,
    )
    best = latest(coach)
    assert best["speech"] == "Neue Bestzeit! 59,0 Sekunden."
    assert best["tone"] == "ok"


def test_level_switch_keeps_cooldowns_free() -> None:
    # A gap call at "quiet" must not start the cooldown: after switching to "normal" it comes at once.
    coach = Coach(level="quiet")
    coach.ingest(make_frame(et=0.0, lap_number=2, lap_dist=100.0, session_type="race", position=2,
                            num_vehicles=10, sector=1), now=1000.0)
    coach.ingest(make_frame(et=1.0, lap_number=2, lap_dist=120.0, session_type="race", position=2,
                            num_vehicles=10, sector=1, gap_ahead_s=0.4), now=1001.0)
    assert all(event["kind"] != "gap" for event in events(coach))
    coach.set_level("normal")
    coach.ingest(make_frame(et=2.0, lap_number=2, lap_dist=140.0, session_type="race", position=2,
                            num_vehicles=10, sector=1, gap_ahead_s=0.4), now=1002.0)
    assert latest(coach)["speech"] == "Nur 0,4 Sekunden hinter dem Vordermann. Angriff!"

    # Low virtual energy: while "off" no cooldown is used; after switching on the warning comes.
    off = Coach(level="off")
    off.ingest(make_frame(et=0.0, lap_number=1, lap_dist=10.0, virtual_energy=0.2, sector=1), now=2000.0)
    off.ingest(make_frame(et=0.5, lap_number=1, lap_dist=20.0, virtual_energy=0.05, sector=1), now=2000.5)
    assert events(off) == []
    off.set_level("normal")
    off.ingest(make_frame(et=1.0, lap_number=1, lap_dist=30.0, virtual_energy=0.05, sector=1), now=2001.0)
    assert latest(off)["speech"] == "Virtuelle Energie fast leer!"

    # Cold tyres on lap 1: a quiet phase does not use up the one-time call.
    cold = Coach(mode="coach", level="quiet")
    cold.ingest(make_frame(et=0.0, lap_number=0, lap_dist=10.0, speed_kmh=80.0, tyres=make_tyres(temp=45.0)), now=3000.0)
    for step in range(1, 19):
        cold.ingest(
            make_frame(et=step * 0.5, lap_number=0, lap_dist=10.0 + step * 10.0, speed_kmh=80.0,
                       tyres=make_tyres(temp=45.0)),
            now=3000.0 + step * 0.5,
        )
    assert events(cold) == []
    cold.set_level("normal")
    cold.ingest(make_frame(et=9.5, lap_number=0, lap_dist=210.0, speed_kmh=80.0, tyres=make_tyres(temp=45.0)), now=3009.5)
    assert latest(cold)["speech"] == "Reifen noch kalt. Vorsichtig pushen."


def test_demo_drive_produces_calls_and_prediction(tmp_path) -> None:
    store = SessionStore(tmp_path)
    recorder = Recorder(store)
    coach = Coach(store=store, mode="coach")
    driver = _Driver()
    for step in range(int(140 / 0.02)):
        frame = driver.next_frame(0.02)
        recorder.ingest(frame)
        coach.ingest(frame, now=1000.0 + step * 0.02)
    state = coach.snapshot()
    assert any(event["kind"] == "lap" for event in events(coach))
    assert any(event["kind"] == "sector" for event in events(coach))
    assert state["connected"] is True
    assert state["track"] == "Demo Circuit"
    assert state["mode"] == "coach"
    assert state["mode_label"] == "Coach"
    assert state["predicted_lap_s"] is not None
    assert 40.0 < state["predicted_lap_s"] < 90.0
    assert "current" not in state
    assert "log" not in state
    assert state["seq"] > 0
    # Events with a sequence above the client's cursor are returned for speaking.
    after = state["seq"] - 1
    fresh = coach.snapshot(after=after)["events"]
    assert len(fresh) == 1
    assert fresh[0]["seq"] == state["seq"]
    assert "speech" in fresh[0]
    assert "text" not in fresh[0]
    assert coach.snapshot(after=-1)["events"] == []
    assert coach.snapshot(after=state["seq"])["events"] == []


def test_coach_api_settings_persistence_and_auth(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(reader_module, "LMUSharedMemory", no_memory)
    config = Config(data_dir=tmp_path, require_token=False, discovery=False)
    with TestClient(create_app(config)) as client:
        state = client.get("/api/coach").json()
        assert state["mode"] == "race"
        assert state["mode_label"] == "Renningenieur"
        assert [item["id"] for item in state["modes"]] == ["race", "coach"]
        assert [item["label"] for item in state["modes"]] == ["Renningenieur", "Coach"]
        assert state["level"] == "normal"
        assert state["level_label"] == "Normal"
        assert [item["id"] for item in state["levels"]] == ["off", "quiet", "normal", "chatty"]
        assert state["connected"] is False
        assert state["events"] == []
        assert "current" not in state
        assert "log" not in state
        assert state["strategy"] is None

        test = client.post("/api/coach/test")
        assert test.status_code == 200
        body = test.json()
        assert body["event"]["speech"] == "Funkcheck. Der Renningenieur ist bereit."
        assert "text" not in body["event"]
        assert body["seq"] == 1

        fresh = client.get("/api/coach?after=0").json()
        assert [event["seq"] for event in fresh["events"]] == [1]
        assert 0.0 <= fresh["events"][0]["age_s"] < 5.0
        assert fresh["events"][0]["speech"] == "Funkcheck. Der Renningenieur ist bereit."
        assert client.get("/api/coach?after=1").json()["events"] == []

        changed = client.post("/api/coach/settings?level=chatty")
        assert changed.status_code == 200
        assert changed.json()["level"] == "chatty"
        events_after = client.get("/api/coach?after=1").json()["events"]
        assert [event["speech"] for event in events_after] == ["Renningenieur: Ansage Gesprächig."]
        saved = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
        assert saved["coach_level"] == "chatty"
        assert client.post("/api/coach/settings?level=loud").status_code == 400

        # Switch to Coach: confirmation is spoken, the choice is saved, invalid modes fail.
        before = client.get("/api/coach").json()["seq"]
        switched = client.post("/api/coach/mode?mode=coach")
        assert switched.status_code == 200
        assert switched.json()["mode"] == "coach"
        assert switched.json()["mode_label"] == "Coach"
        assert [event["speech"] for event in client.get(f"/api/coach?after={before}").json()["events"]] == [
            "Modus Coach."
        ]
        saved = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
        assert saved["coach_mode"] == "coach"
        assert client.post("/api/coach/mode?mode=racer").status_code == 400
        assert client.post("/api/coach/mode").status_code == 422
        # The radio check speaks with the active mode.
        assert client.post("/api/coach/test").json()["event"]["speech"] == "Funkcheck. Der Coach ist bereit."

    # The chosen mode and level survive a bridge restart.
    with TestClient(create_app(config)) as client:
        state = client.get("/api/coach").json()
        assert state["mode"] == "coach"
        assert state["level"] == "chatty"

    # Token protection applies to the engineer API.
    protected = Config(data_dir=tmp_path, require_token=True, discovery=False)
    with TestClient(create_app(protected)) as client:
        assert client.get("/api/coach").status_code == 401
        assert client.post("/api/coach/mode?mode=coach").status_code == 401
        protected.ensure()
        headers = {"X-Bridge-Token": protected.token}
        assert client.get("/api/coach", headers=headers).status_code == 200
        assert client.post("/api/coach/test", headers=headers).status_code == 200
        assert client.post("/api/coach/settings?level=quiet", headers=headers).status_code == 200
        assert client.post("/api/coach/mode?mode=coach", headers=headers).status_code == 200


def test_demo_app_coach_state_eventually_has_frames(tmp_path) -> None:
    """End-to-end through the app lifespan with the real demo feed."""
    config = Config(data_dir=tmp_path, require_token=False, discovery=False, demo=True)
    with TestClient(create_app(config)) as client:
        deadline = time.monotonic() + 3.0
        body = client.get("/api/coach").json()
        while not body.get("connected") and time.monotonic() < deadline:
            time.sleep(0.02)
            body = client.get("/api/coach").json()
        assert body["connected"] is True
        assert body["track"] == "Demo Circuit"
        assert body["lap_elapsed_s"] is not None
        assert body["level"] == "normal"
        assert body["mode"] == "race"
        assert "strategy" in body
