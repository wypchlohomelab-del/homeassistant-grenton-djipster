"""Grenton Thermostat (type 18) -> HA climate: the rules, without Home Assistant (smarthome #43).

Features read (Thermostat v2): 3 PointValue (manual target), 6 State (1 active), 7 ControlDirection
(0 normal, 1 reverse), 8 Mode (0 manual, 1 holiday, 2 schedule, 3 heat-up), 12 TargetTemp (the
target in force), 13 ControlOutValue, 14 CurrentTemp.
Methods: execute 0 Start, 1 Stop, 5/6 HolidayModeStart/Stop, 7/8 AutoModeStart/Stop; set 3
SetPointValue.

Measured on a dev CLU: with ControlDirection 0 the output is 1 below the target and 0 above it;
with 1 the other way round. Stop() leaves the output at 0. HolidayModeStop() returns to the mode
before the holiday. In schedule mode, a new PointValue doesn't change the target, so setting a
target from HA also switches the thermostat to manual.

`inverted_output` (from the grammar) is for installations whose actuators open at output 0
(normally-open valves): heating then runs with ControlDirection 1, cooling with 0, and the room
is calling when the output is 0. Off is Stop() for every thermostat: the output then stays at 0,
which for such an installation is the intended resting state (decided 2026-11-23); scripts the
installation hangs on the output decide what that means for its valves.
"""
from __future__ import annotations

from typing import Any

MODE_PRESETS = {0: "manual", 1: "holiday", 2: "schedule", 3: "heat_up"}
SELECTABLE_PRESETS = ["schedule", "manual", "holiday"]

START, STOP, HOLIDAY_START, HOLIDAY_STOP, AUTO_START, AUTO_STOP = 0, 1, 5, 6, 7, 8


def num(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _int(value: Any) -> int | None:
    v = num(value)
    return None if v is None else int(v)


def direction_mode(direction: Any, inverted: bool) -> str | None:
    """'heat' or 'cool' from ControlDirection, or None if unknown."""
    d = _int(direction)
    if d not in (0, 1):
        return None
    heating = (d == 1) if inverted else (d == 0)
    return "heat" if heating else "cool"


def hvac_mode(state: Any, direction: Any, inverted: bool) -> str | None:
    s = _int(state)
    if s is None:
        return None
    return "off" if s == 0 else direction_mode(direction, inverted)


def hvac_modes(direction: Any, inverted: bool) -> list[str]:
    return [direction_mode(direction, inverted) or "heat", "off"]


def hvac_action(state: Any, direction: Any, output: Any, inverted: bool) -> str | None:
    s, out = _int(state), num(output)
    if s is None:
        return None
    if s == 0:
        return "off"
    mode = direction_mode(direction, inverted)
    if out is None or mode is None:
        return None
    calling = out == 0 if inverted else out > 0
    if not calling:
        return "idle"
    return "heating" if mode == "heat" else "cooling"


def preset(mode: Any) -> str | None:
    return MODE_PRESETS.get(_int(mode))


def preset_modes(mode: Any) -> list[str]:
    p = preset(mode)
    return SELECTABLE_PRESETS + ([p] if p and p not in SELECTABLE_PRESETS else [])


def preset_commands(mode: Any, target: str) -> list[int]:
    """execute() indices that switch from the current mode to `target` (a selectable preset)."""
    if target not in SELECTABLE_PRESETS:
        raise ValueError(target)
    current = _int(mode)
    if target == "holiday":
        return [] if current == 1 else [HOLIDAY_START]
    cmds = [HOLIDAY_STOP] if current == 1 else []
    return cmds + [AUTO_START if target == "schedule" else AUTO_STOP]


def target_commands(mode: Any) -> list[int]:
    """execute() indices to run after SetPointValue when HA sets a target: a thermostat on its
    schedule or on holiday ignores PointValue, so it switches to manual (decided 2026-11-23)."""
    return [] if _int(mode) == 0 else preset_commands(mode, "manual")


def hvac_mode_commands(state: Any, direction: Any, inverted: bool, target: str) -> list[int]:
    """execute() indices for HA's set_hvac_mode. Off is Stop(). Raises ValueError('direction')
    when HA asks for the other season: heating vs cooling is chosen in Grenton."""
    if target == "off":
        return [] if _int(state) == 0 else [STOP]
    current = direction_mode(direction, inverted)
    if current is not None and target != current:
        raise ValueError("direction")
    return [START] if _int(state) == 0 else []
