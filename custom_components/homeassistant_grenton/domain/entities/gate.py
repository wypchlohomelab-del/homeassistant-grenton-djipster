from typing import Any

from homeassistant.components.cover import CoverDeviceClass, CoverEntity, CoverEntityFeature
from homeassistant.helpers.device_registry import DeviceInfo

from .base import BaseGrentonEntity
from ..action import GrentonAction
from ..state_object import GrentonStateObject
from ...coordinator import GrentonCoordinator


class GrentonEntityGate(BaseGrentonEntity, CoverEntity):  # pyright: ignore[reportIncompatibleVariableOverride]
    """A gate whose drive only takes an impulse (the same one opens, stops and closes).

    The relay is never pulsed from here: opening and closing are the installation's own scripts,
    which know when an impulse is right. The state is a contact. While it is unknown the gate is
    unavailable, so nobody moves it blindly.
    """

    _attr_device_class = CoverDeviceClass.GATE
    _attr_supported_features = CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE

    def __init__(
        self,
        coordinator: GrentonCoordinator,
        id: str,
        label: str | None,
        state_object: GrentonStateObject,
        closed_value: int,
        action_open: GrentonAction,
        action_close: GrentonAction,
        device_info: DeviceInfo | None = None,
    ) -> None:
        CoverEntity.__init__(self)
        BaseGrentonEntity.__init__(self, coordinator, id, label, device_info)
        self.state_object = state_object
        self.closed_value = closed_value
        self.action_open = action_open
        self.action_close = action_close
        coordinator.register_component_state(state_object)

    @property
    def is_closed(self) -> bool | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        value = self.coordinator.get_value_for_component(self.state_object)
        try:
            number = int(float(value))  # type: ignore[arg-type]
        except (ValueError, TypeError):
            return None
        return number == self.closed_value if number in (0, 1) else None

    @property
    def available(self) -> bool:  # pyright: ignore[reportIncompatibleVariableOverride]
        return super().available and self.is_closed is not None

    async def async_open_cover(self, **kwargs: Any) -> None:  # pyright: ignore[reportIncompatibleVariableOverride]
        await self.coordinator.execute_action(self.action_open)

    async def async_close_cover(self, **kwargs: Any) -> None:  # pyright: ignore[reportIncompatibleVariableOverride]
        await self.coordinator.execute_action(self.action_close)
