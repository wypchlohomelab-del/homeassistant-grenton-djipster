from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.helpers.device_registry import DeviceInfo

from .base import BaseGrentonEntity
from ..state_object import GrentonStateObject
from ...coordinator import GrentonCoordinator


class GrentonEntityPresence(BaseGrentonEntity, BinarySensorEntity):  # pyright: ignore[reportIncompatibleVariableOverride]
    """Presence detector binary sensor with fixed occupancy device class."""

    _attr_device_class = BinarySensorDeviceClass.OCCUPANCY

    def __init__(
        self,
        coordinator: GrentonCoordinator,
        id: str,
        label: str | None,
        state_object: GrentonStateObject,
        device_info: DeviceInfo | None = None,
    ) -> None:
        BaseGrentonEntity.__init__(self, coordinator, id, label, device_info)
        BinarySensorEntity.__init__(self)
        self.state_object = state_object
        coordinator.register_component_state(state_object)

    def _value(self) -> int | None:
        val = self.coordinator.get_value_for_component(self.state_object)
        if val is None or val == "":
            return None
        try:
            return int(float(val))
        except (ValueError, TypeError):
            return None

    @property
    def available(self) -> bool:  # pyright: ignore[reportIncompatibleVariableOverride]
        """An empty value from the CLU means unavailable, not "no presence" (smarthome #44)."""
        return super().available and self._value() is not None

    @property
    def is_on(self) -> bool | None:  # pyright: ignore[reportIncompatibleVariableOverride]
        val = self._value()
        return None if val is None else val == 1
