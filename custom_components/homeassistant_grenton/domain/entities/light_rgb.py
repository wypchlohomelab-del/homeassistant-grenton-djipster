import colorsys
import dataclasses
from typing import Any

from homeassistant.components.light import ATTR_BRIGHTNESS, ATTR_HS_COLOR, ATTR_RGB_COLOR, ATTR_RGBW_COLOR, LightEntity
from homeassistant.components.light.const import ColorMode
from homeassistant.helpers.device_registry import DeviceInfo

from .base import BaseGrentonEntity
from ..action import GrentonAction
from ..state_object import GrentonStateObject
from ...coordinator import GrentonCoordinator


def _chan(value: Any) -> int:
    if value is None or value == "":
        return 0
    try:
        return max(0, min(255, int(float(value))))
    except (ValueError, TypeError):
        return 0


def _scale_to_brightness(current: tuple[int, ...], new_brightness: int) -> tuple[int, ...]:
    mx = max(current) or 255
    scale = new_brightness / mx
    return tuple(min(255, round(v * scale)) for v in current)


class GrentonEntityLightRgb(BaseGrentonEntity, LightEntity):  # pyright: ignore[reportIncompatibleVariableOverride]
    """Single RGB colour light entity for a Grenton LED_RGB object (colour mode)."""

    _attr_supported_color_modes = {ColorMode.RGB}
    _attr_color_mode = ColorMode.RGB

    def __init__(
        self,
        coordinator: GrentonCoordinator,
        id: str,
        label: str | None,
        state_r: GrentonStateObject,
        state_g: GrentonStateObject,
        state_b: GrentonStateObject,
        action_set_r: GrentonAction,
        action_set_g: GrentonAction,
        action_set_b: GrentonAction,
        device_info: DeviceInfo | None = None,
    ) -> None:
        LightEntity.__init__(self)
        BaseGrentonEntity.__init__(self, coordinator, id, label, device_info)
        self.state_r = state_r
        self.state_g = state_g
        self.state_b = state_b
        self.action_set_r = action_set_r
        self.action_set_g = action_set_g
        self.action_set_b = action_set_b

        coordinator.register_component_state(state_r)
        coordinator.register_component_state(state_g)
        coordinator.register_component_state(state_b)

    def _get_rgb(self) -> tuple[int, int, int]:
        r = _chan(self.coordinator.get_value_for_component(self.state_r))
        g = _chan(self.coordinator.get_value_for_component(self.state_g))
        b = _chan(self.coordinator.get_value_for_component(self.state_b))
        return r, g, b

    @property
    def rgb_color(self) -> tuple[int, int, int]:  # pyright: ignore[reportIncompatibleVariableOverride]
        return self._get_rgb()

    @property
    def is_on(self) -> bool:  # pyright: ignore[reportIncompatibleVariableOverride]
        return sum(self._get_rgb()) > 0

    @property
    def brightness(self) -> int:  # pyright: ignore[reportIncompatibleVariableOverride]
        return max(self._get_rgb())

    async def async_turn_on(self, **kwargs: Any) -> None:
        if ATTR_RGB_COLOR in kwargs:
            r, g, b = kwargs[ATTR_RGB_COLOR]
        elif ATTR_HS_COLOR in kwargs:
            h, s = kwargs[ATTR_HS_COLOR]
            rf, gf, bf = colorsys.hsv_to_rgb(h / 360, s / 100, 1.0)
            r, g, b = int(rf * 255), int(gf * 255), int(bf * 255)
        elif ATTR_BRIGHTNESS in kwargs:
            r, g, b = _scale_to_brightness(self._get_rgb(), kwargs[ATTR_BRIGHTNESS])
        else:
            r, g, b = self._get_rgb()
            if r == g == b == 0:
                r, g, b = 255, 255, 255

        await self._send(r, g, b)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._send(0, 0, 0)

    async def _send(self, r: int, g: int, b: int) -> None:
        for tmpl, val in ((self.action_set_r, r), (self.action_set_g, g), (self.action_set_b, b)):
            await self.coordinator.execute_action(dataclasses.replace(tmpl, value=str(val)))


class GrentonEntityLightRgbw(BaseGrentonEntity, LightEntity):  # pyright: ignore[reportIncompatibleVariableOverride]
    """Single RGBW colour light entity for a Grenton LED_RGBW object (colour mode)."""

    _attr_supported_color_modes = {ColorMode.RGBW}
    _attr_color_mode = ColorMode.RGBW

    def __init__(
        self,
        coordinator: GrentonCoordinator,
        id: str,
        label: str | None,
        state_r: GrentonStateObject,
        state_g: GrentonStateObject,
        state_b: GrentonStateObject,
        state_w: GrentonStateObject,
        action_set_r: GrentonAction,
        action_set_g: GrentonAction,
        action_set_b: GrentonAction,
        action_set_w: GrentonAction,
        device_info: DeviceInfo | None = None,
    ) -> None:
        LightEntity.__init__(self)
        BaseGrentonEntity.__init__(self, coordinator, id, label, device_info)
        self.state_r = state_r
        self.state_g = state_g
        self.state_b = state_b
        self.state_w = state_w
        self.action_set_r = action_set_r
        self.action_set_g = action_set_g
        self.action_set_b = action_set_b
        self.action_set_w = action_set_w

        coordinator.register_component_state(state_r)
        coordinator.register_component_state(state_g)
        coordinator.register_component_state(state_b)
        coordinator.register_component_state(state_w)

    def _get_rgbw(self) -> tuple[int, int, int, int]:
        r = _chan(self.coordinator.get_value_for_component(self.state_r))
        g = _chan(self.coordinator.get_value_for_component(self.state_g))
        b = _chan(self.coordinator.get_value_for_component(self.state_b))
        w = _chan(self.coordinator.get_value_for_component(self.state_w))
        return r, g, b, w

    @property
    def rgbw_color(self) -> tuple[int, int, int, int]:  # pyright: ignore[reportIncompatibleVariableOverride]
        return self._get_rgbw()

    @property
    def is_on(self) -> bool:  # pyright: ignore[reportIncompatibleVariableOverride]
        return sum(self._get_rgbw()) > 0

    @property
    def brightness(self) -> int:  # pyright: ignore[reportIncompatibleVariableOverride]
        return max(self._get_rgbw())

    async def async_turn_on(self, **kwargs: Any) -> None:
        if ATTR_RGBW_COLOR in kwargs:
            r, g, b, w = kwargs[ATTR_RGBW_COLOR]
        elif ATTR_HS_COLOR in kwargs:
            h, s = kwargs[ATTR_HS_COLOR]
            rf, gf, bf = colorsys.hsv_to_rgb(h / 360, s / 100, 1.0)
            r, g, b, w = int(rf * 255), int(gf * 255), int(bf * 255), 0
        elif ATTR_BRIGHTNESS in kwargs:
            r, g, b, w = _scale_to_brightness(self._get_rgbw(), kwargs[ATTR_BRIGHTNESS])
        else:
            r, g, b, w = self._get_rgbw()
            if r == g == b == w == 0:
                r, g, b, w = 0, 0, 0, 255

        await self._send(r, g, b, w)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._send(0, 0, 0, 0)

    async def _send(self, r: int, g: int, b: int, w: int) -> None:
        for tmpl, val in (
            (self.action_set_r, r),
            (self.action_set_g, g),
            (self.action_set_b, b),
            (self.action_set_w, w),
        ):
            await self.coordinator.execute_action(dataclasses.replace(tmpl, value=str(val)))
