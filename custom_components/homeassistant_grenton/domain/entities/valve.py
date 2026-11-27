from homeassistant.components.valve import ValveEntity, ValveEntityFeature
from homeassistant.helpers.device_registry import DeviceInfo

from .base import BaseGrentonEntity
from ..action import GrentonAction
from ..state_object import GrentonStateObject
from ...coordinator import GrentonCoordinator


class GrentonEntityValve(BaseGrentonEntity, ValveEntity):  # pyright: ignore[reportIncompatibleVariableOverride]
    """A relay output that opens a valve (irrigation section, water valve): open = output on.

    No position: the relay is either open or closed. An empty value from the CLU makes the
    entity unavailable rather than closed.
    """

    _attr_reports_position = False
    _attr_supported_features = ValveEntityFeature.OPEN | ValveEntityFeature.CLOSE

    def __init__(
        self,
        coordinator: GrentonCoordinator,
        id: str,
        label: str | None,
        state_object: GrentonStateObject,
        action_open: GrentonAction,
        action_close: GrentonAction,
        device_info: DeviceInfo | None = None,
    ) -> None:
        ValveEntity.__init__(self)
        BaseGrentonEntity.__init__(self, coordinator, id, label, device_info)
        self.state_object = state_object
        self.action_open = action_open
        self.action_close = action_close
        coordinator.register_component_state(state_object)

    def _value(self) -> int | None:
        value = self.coordinator.get_value_for_component(self.state_object)
        if value is None or value == "":
            return None
        try:
            return int(float(value))
        except (ValueError, TypeError):
            return None

    @property
    def available(self) -> bool:  # pyright: ignore[reportIncompatibleVariableOverride]
        return super().available and self._value() is not None

    @property
    def is_closed(self) -> bool | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        value = self._value()
        return None if value is None else value == 0

    async def async_open_valve(self) -> None:
        await self.coordinator.execute_action(self.action_open)

    async def async_close_valve(self) -> None:
        await self.coordinator.execute_action(self.action_close)
