"""Grenton Thermostat -> HA climate rules (thermostat_logic.py, smarthome #43).

The output cases are the values a dev CLU's Thermostat reported (State, ControlDirection,
ControlOutValue) with the source below and above the target.
"""
from __future__ import annotations

import pytest

from conftest import load_pure

T = load_pure("thermostat_logic.py", "grenton_thermostat_logic")


@pytest.mark.parametrize("direction,out,inverted,mode,action", [
    # Grenton's own meaning: 0 heats (output 1 below target), 1 cools
    (0, 1.0, False, "heat", "heating"), (0, 0.0, False, "heat", "idle"),
    (1, 1.0, False, "cool", "cooling"), (1, 0.0, False, "cool", "idle"),
    # normally-open valves: 1 heats, and the room calls at output 0
    (1, 0.0, True, "heat", "heating"), (1, 1.0, True, "heat", "idle"),
    (0, 0.0, True, "cool", "cooling"), (0, 1.0, True, "cool", "idle"),
])
def test_direction_and_output(direction, out, inverted, mode, action):
    assert T.hvac_mode(1, direction, inverted) == mode
    assert T.hvac_action(1, direction, out, inverted) == action


def test_stopped_is_off_whatever_the_output():
    assert T.hvac_mode(0, 1, True) == "off"
    assert T.hvac_action(0, 1, 0.0, True) == "off"      # Stop() leaves the output at 0


def test_unknown_values():
    assert T.hvac_mode(None, 1, False) is None
    assert T.hvac_action(1, None, 0.0, False) is None
    assert T.hvac_action(1, 0, "", False) is None
    assert T.direction_mode("1.0", True) == "heat"     # values may come as strings or floats


def test_off_always_offered():
    assert T.hvac_modes(0, False) == ["heat", "off"]
    assert T.hvac_modes(1, True) == ["heat", "off"]
    assert T.hvac_modes(0, True) == ["cool", "off"]


def test_hvac_mode_commands():
    assert T.hvac_mode_commands(1, 0, False, "off") == [T.STOP]
    assert T.hvac_mode_commands(1, 1, True, "off") == [T.STOP]   # normally-open valves too: Stop(), output 0
    assert T.hvac_mode_commands(0, 1, True, "off") == []
    assert T.hvac_mode_commands(0, 0, False, "heat") == [T.START]
    assert T.hvac_mode_commands(1, 0, False, "heat") == []
    assert T.hvac_mode_commands(0, 1, True, "heat") == [T.START]
    with pytest.raises(ValueError, match="direction"):
        T.hvac_mode_commands(1, 1, True, "cool")       # the season is set in Grenton


def test_presets():
    assert [T.preset(m) for m in (0, 1, 2, 3, None)] == ["manual", "holiday", "schedule", "heat_up", None]
    assert T.preset_modes(2) == ["schedule", "manual", "holiday"]
    assert T.preset_modes(3) == ["schedule", "manual", "holiday", "heat_up"]


@pytest.mark.parametrize("mode,target,cmds", [
    (2, "manual", [8]), (0, "schedule", [7]), (2, "holiday", [5]), (1, "holiday", []),
    (1, "manual", [6, 8]), (1, "schedule", [6, 7]),    # HolidayModeStop returns to the old mode first
])
def test_preset_commands(mode, target, cmds):
    assert T.preset_commands(mode, target) == cmds


@pytest.mark.parametrize("mode,cmds", [(0, []), (2, [8]), (1, [6, 8]), (3, [8])])
def test_setting_a_target_switches_to_manual(mode, cmds):
    assert T.target_commands(mode) == cmds


def test_heat_up_is_not_selectable():
    with pytest.raises(ValueError):
        T.preset_commands(2, "heat_up")
