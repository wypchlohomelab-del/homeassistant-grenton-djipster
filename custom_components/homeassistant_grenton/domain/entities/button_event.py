"""A wall switch key as an HA event entity, driven by the input's 0/1 value (smarthome #46).

The entity subscribes to the input's Value like any other state and turns the edges the CLU
reports into click / double_click / short_press / long_press (see click_detector.py). Nothing
has to be bound in Object Manager. Each event carries `duration_ms` (how long the key was held)
so missed or merged reports can be spotted.
"""
from __future__ import annotations

import logging
import time

from homeassistant.components.event import EventDeviceClass, EventEntity
from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_call_later

from ...click_detector import EVENT_TYPES, ClickDetector
from ...coordinator import GrentonCoordinator
from ..state_object import GrentonStateObject
from .base import BaseGrentonEntity

_LOGGER = logging.getLogger(__name__)


class GrentonEntityButtonEvent(BaseGrentonEntity, EventEntity):  # pyright: ignore[reportIncompatibleVariableOverride]
    _attr_device_class = EventDeviceClass.BUTTON
    _attr_event_types = EVENT_TYPES
    _attr_translation_key = "button"

    def __init__(
        self,
        coordinator: GrentonCoordinator,
        id: str,
        label: str | None,
        state_object: GrentonStateObject,
        device_info: DeviceInfo | None = None,
    ) -> None:
        BaseGrentonEntity.__init__(self, coordinator, id, label, device_info)
        self.state_object = state_object
        self._detector = ClickDetector()
        self._cancel_timer = None
        self._last_raw = None
        coordinator.register_component_state(state_object)

    @callback
    def _handle_coordinator_update(self) -> None:
        # Called on every report from the CLU, for any object: act only when this input changed.
        value = self.coordinator.get_value_for_component(self.state_object)
        if value == self._last_raw:
            return
        _LOGGER.debug("[%s] value %s -> %s", self.entity_id, self._last_raw, value)
        self._last_raw = value
        self._emit(self._detector.feed(value, time.monotonic()))
        self._arm_timer()

    def _emit(self, events) -> None:
        for event, held in events:
            _LOGGER.debug("[%s] %s (%.0f ms)", self.entity_id, event, held * 1000)
            self._trigger_event(event, {"duration_ms": round(held * 1000)})
            self.async_write_ha_state()

    def _arm_timer(self) -> None:
        if self._cancel_timer is not None:
            self._cancel_timer()
            self._cancel_timer = None
        d = self._detector.deadline
        if d is None or self.hass is None or d <= time.monotonic():
            return  # nothing waiting, or a second press started in time: its release decides

        @callback
        def _fire(_now) -> None:
            self._cancel_timer = None
            self._emit(self._detector.poll(time.monotonic()))
            self._arm_timer()

        # A little past the deadline, so poll() sees it as passed.
        self._cancel_timer = async_call_later(self.hass, max(0.0, d - time.monotonic()) + 0.02, _fire)

    async def async_will_remove_from_hass(self) -> None:
        if self._cancel_timer is not None:
            self._cancel_timer()
            self._cancel_timer = None
        await super().async_will_remove_from_hass()
