"""A Grenton Thermostat (type 18) as an HA climate entity (smarthome #43).

The rules (modes, presets, what the output means) are in thermostat_logic.py. The entity reads
the thermostat's own features; scripts the installation hangs on its output are not its concern.
"""
from __future__ import annotations

import dataclasses
from typing import Any

from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature
from homeassistant.components.climate.const import HVACAction, HVACMode
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.device_registry import DeviceInfo

from ... import thermostat_logic as T
from ...const import DOMAIN
from ...coordinator import GrentonCoordinator
from ..action import GrentonAction
from ..state_object import GrentonStateObject
from .base import BaseGrentonEntity

# feature name -> index on the Thermostat object
FEATURES = {"point": "3", "state": "6", "direction": "7", "mode": "8", "target": "12",
            "output": "13", "current": "14"}


class GrentonEntityThermostat(BaseGrentonEntity, ClimateEntity):  # pyright: ignore[reportIncompatibleVariableOverride]
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = 0.5
    _attr_translation_key = "thermostat"

    def __init__(
        self,
        coordinator: GrentonCoordinator,
        id: str,
        label: str | None,
        states: dict[str, GrentonStateObject],
        action_execute: GrentonAction,
        action_set_point: GrentonAction,
        inverted_output: bool = False,
        device_info: DeviceInfo | None = None,
    ) -> None:
        ClimateEntity.__init__(self)
        BaseGrentonEntity.__init__(self, coordinator, id, label, device_info)
        self.states = states
        self.action_execute = action_execute
        self.action_set_point = action_set_point
        self.inverted = inverted_output
        self._attr_supported_features = (
            ClimateEntityFeature.TARGET_TEMPERATURE | ClimateEntityFeature.PRESET_MODE
            | ClimateEntityFeature.TURN_ON | ClimateEntityFeature.TURN_OFF
        )
        for s in states.values():
            coordinator.register_component_state(s)

    def _v(self, key: str) -> Any:
        return self.coordinator.get_value_for_component(self.states[key])

    @property
    def native_current_temperature(self) -> float | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        return T.num(self._v("current"))

    @property
    def native_target_temperature(self) -> float | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        return T.num(self._v("target"))

    @property
    def hvac_mode(self) -> HVACMode | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        m = T.hvac_mode(self._v("state"), self._v("direction"), self.inverted)
        return HVACMode(m) if m else None

    @property
    def hvac_modes(self) -> list[HVACMode]:  # pyright: ignore[reportIncompatibleVariableOverride]
        return [HVACMode(m) for m in T.hvac_modes(self._v("direction"), self.inverted)]

    @property
    def hvac_action(self) -> HVACAction | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        a = T.hvac_action(self._v("state"), self._v("direction"), self._v("output"), self.inverted)
        return HVACAction(a) if a else None

    @property
    def preset_mode(self) -> str | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        return T.preset(self._v("mode"))

    @property
    def preset_modes(self) -> list[str]:  # pyright: ignore[reportIncompatibleVariableOverride]
        return T.preset_modes(self._v("mode"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:  # pyright: ignore[reportIncompatibleVariableOverride]
        return {"manual_target": T.num(self._v("point"))}

    async def _execute(self, indices: list[int]) -> None:
        for i in indices:
            await self.coordinator.execute_action(dataclasses.replace(self.action_execute, index=str(i)))

    @staticmethod
    def _refuse(key: str) -> ServiceValidationError:
        return ServiceValidationError(translation_domain=DOMAIN, translation_key=f"thermostat_{key}")

    async def async_set_temperature(self, **kwargs: Any) -> None:
        temp = kwargs.get(ATTR_TEMPERATURE)
        if temp is None:
            return
        # the new PointValue first, so switching to manual doesn't show the old one in between
        await self.coordinator.execute_action(dataclasses.replace(self.action_set_point, value=str(temp)))
        await self._execute(T.target_commands(self._v("mode")))

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        try:
            cmds = T.hvac_mode_commands(self._v("state"), self._v("direction"), self.inverted, str(hvac_mode))
        except ValueError as e:
            raise self._refuse(str(e)) from None
        await self._execute(cmds)

    async def async_turn_on(self) -> None:
        await self._execute([T.START])

    async def async_turn_off(self) -> None:
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        if preset_mode not in T.SELECTABLE_PRESETS:
            raise self._refuse("preset_from_grenton")
        await self._execute(T.preset_commands(self._v("mode"), preset_mode))
