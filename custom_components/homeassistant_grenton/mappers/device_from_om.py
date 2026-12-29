"""Map OmObject entries (from om.lua) to Home Assistant domain devices.

Attribute names and execute-method indices are sourced from the OM
device-interfaces XML files (authoritative) and cross-checked against the
test_app/features.py reference table.
"""
from __future__ import annotations

from typing import Any

from ..coordinator import GrentonCoordinator
from ..domain.api.om_lua_parser import OmObjectKind
from ..domain.devices.base import BaseGrentonDevice
from ..domain.devices.contact_sensor import GrentonDeviceContactSensor
from ..domain.devices.dimmer_v2 import GrentonDeviceDimmerV2
from ..domain.devices.led import GrentonDeviceLed
from ..domain.devices.on_off import GrentonDeviceOnOff
from ..domain.devices.presence import GrentonDevicePresence
from ..domain.devices.roller_shutter_v3 import GrentonDeviceRollerShutterV3
from ..domain.devices.thermostat import GrentonDeviceThermostat
from ..domain.devices.value_v2 import GrentonDeviceValueV2
from ..domain.entities.binary_sensor import GrentonEntityBinarySensor
from ..domain.entities.button_event import GrentonEntityButtonEvent
from ..domain.entities.bistable_switch import GrentonEntityBistableSwitch
from ..domain.entities.dimmer import GrentonEntityDimmer
from ..domain.entities.gate import GrentonEntityGate
from ..domain.entities.light_onoff import GrentonEntityLightOnOff
from ..domain.entities.light_channel import GrentonEntityLightChannel
from ..domain.entities.light_rgb import GrentonEntityLightRgb, GrentonEntityLightRgbw
from ..domain.entities.presence import GrentonEntityPresence
from ..domain.entities.roller_shutter_v3 import GrentonEntityRollerShutterV3
from ..domain.entities.thermostat import GrentonEntityThermostat
from ..domain.entities.valve import GrentonEntityValve
from ..domain.entities.value import GrentonEntityValue
from ..domain.state_object import GrentonAttributeValueObject
from ..domain.action import GrentonActionAttribute, GrentonActionMethod, GrentonActionScript
from ..domain.enums import GrentonActionEventType, GrentonUnit


# ── helpers ──────────────────────────────────────────────────────────────────

def _attr(clu_id: str, obj: str, name: str) -> GrentonAttributeValueObject:
    return GrentonAttributeValueObject(clu_id=clu_id, object_name=obj, index=name)


def _exec(clu_id: str, obj: str, idx: str, val: str = "") -> GrentonActionMethod:
    """Build an execute() action (object:execute(idx, val))."""
    return GrentonActionMethod(
        clu_id=clu_id,
        object_name=obj,
        event=GrentonActionEventType.CLICK,
        value=val,
        index=idx,
    )


def _set(clu_id: str, obj: str, idx: str, val: str = "") -> GrentonActionAttribute:
    """Build a set() action (object:set(idx, val))."""
    return GrentonActionAttribute(
        clu_id=clu_id,
        object_name=obj,
        event=GrentonActionEventType.CLICK,
        value=val,
        index=idx,
    )


# ── per-type factory functions ────────────────────────────────────────────────

def _make_switch(
    clu_id: str, lua: str, name: str, dev_id: str,
    coordinator: GrentonCoordinator,
) -> GrentonDeviceOnOff:
    # DOUT: on/off is SetValue set(0, 1|0), which is idempotent. execute(0, …) is Switch(Time): it
    # toggles, so "on" turned an on relay off (recorded on the dev CLU, smarthome #45).
    device = GrentonDeviceOnOff(type="DOUT", id=dev_id, entities=[], name=name)
    entity = GrentonEntityBistableSwitch(
        coordinator=coordinator,
        id=f"{dev_id}_0",
        label=None,
        unit=GrentonUnit.UNKNOWN,
        state_object=_attr(clu_id, lua, "0"),
        action_on=_set(clu_id, lua, "0", "1"),
        action_off=_set(clu_id, lua, "0", "0"),
        device_info=device.device_info,
    )
    device.entities = [entity]
    return device


def _make_light_switch(
    clu_id: str, lua: str, name: str, dev_id: str,
    coordinator: GrentonCoordinator,
) -> GrentonDeviceOnOff:
    # DOUT treated as a light: same wiring as switch (set(0, 1|0)) but LightEntity
    device = GrentonDeviceOnOff(type="DOUT", id=dev_id, entities=[], name=name)
    entity = GrentonEntityLightOnOff(
        coordinator=coordinator,
        id=f"{dev_id}_0",
        label=None,
        state_object=_attr(clu_id, lua, "0"),
        action_on=_set(clu_id, lua, "0", "1"),
        action_off=_set(clu_id, lua, "0", "0"),
        device_info=device.device_info,
    )
    device.entities = [entity]
    return device


def _make_valve(
    clu_id: str, lua: str, name: str, dev_id: str,
    coordinator: GrentonCoordinator,
) -> GrentonDeviceOnOff:
    # DOUT driving a valve (irrigation section, water valve): set(0, 1|0) opens/closes
    device = GrentonDeviceOnOff(type="DOUT", id=dev_id, entities=[], name=name)
    entity = GrentonEntityValve(
        coordinator=coordinator,
        id=f"{dev_id}_0",
        label=None,
        state_object=_attr(clu_id, lua, "0"),
        action_open=_set(clu_id, lua, "0", "1"),
        action_close=_set(clu_id, lua, "0", "0"),
        device_info=device.device_info,
    )
    device.entities = [entity]
    return device


def _make_gate(
    clu_id: str, lua: str, name: str, dev_id: str,
    coordinator: GrentonCoordinator, gate, state: tuple[str, str],
) -> GrentonDeviceOnOff:
    # DOUT that gives a gate its impulse: open and close are scripts on the same CLU, called the
    # way Object Manager's own code does, and the state is Value(0) of a contact on any CLU.
    script = lambda s: GrentonActionScript(
        clu_id=clu_id, object_name=s, event=GrentonActionEventType.CLICK, value="nil")
    device = GrentonDeviceOnOff(type="DOUT", id=dev_id, entities=[], name=name)
    entity = GrentonEntityGate(
        coordinator=coordinator,
        id=f"{dev_id}_0",
        label=None,
        state_object=_attr(state[0], state[1], "0"),
        closed_value=gate.closed,
        action_open=script(gate.open),
        action_close=script(gate.close),
        device_info=device.device_info,
    )
    device.entities = [entity]
    return device


def _name_overridden_to_light(
    name: str,
    custom_keyword_mappings: dict[str, dict] | None,
) -> bool:
    """Return True if any normalised segment in *name* is mapped to the light domain."""
    if not custom_keyword_mappings:
        return False
    import re
    from ..semantic.normalise import normalise
    for part in re.findall(r"[A-Za-z0-9]+", name):
        mapping = custom_keyword_mappings.get(normalise(part), {})
        if mapping.get("role") == "device_type" and mapping.get("domain") == "light":
            return True
    return False


def _make_dimmer(
    clu_id: str, lua: str, name: str, dev_id: str,
    coordinator: GrentonCoordinator,
) -> GrentonDeviceDimmerV2:
    # DIMM (class 5): Value range 0.0-1.0. SetValue is set(0, v); execute(0) is HoldValue,
    # execute(2)/(3) are SwitchOn/SwitchOff (with Time/Ramp arguments). The old mapping sent
    # execute(3) for on (= SwitchOff), execute(4) for off (no such method) and HoldValue for
    # brightness; checked on the dev CLU (smarthome #45). On/off use SetValue 1/0 until the method
    # registry passes real arguments.
    device = GrentonDeviceDimmerV2(type="DIMMER", id=dev_id, entities=[], name=name)
    entity = GrentonEntityDimmer(
        coordinator=coordinator,
        id=f"{dev_id}_0",
        label=None,
        min=0.0,
        max=1.0,
        precision=2,
        state_object=_attr(clu_id, lua, "0"),
        action_on=_set(clu_id, lua, "0", "1"),
        action_off=_set(clu_id, lua, "0", "0"),
        action_set_value=_set(clu_id, lua, "0"),
        device_info=device.device_info,
    )
    device.entities = [entity]
    return device


def _make_led_rgb(
    clu_id: str, lua: str, name: str, dev_id: str,
    coordinator: GrentonCoordinator,
    mode: str = "colour",
) -> GrentonDeviceLed:
    # LED_RGB: R=attr(3)/execute(3), G=attr(4)/execute(4), B=attr(5)/execute(5); range 0–255
    device = GrentonDeviceLed(type="LED_RGB", id=dev_id, entities=[], name=name)

    if mode == "channels":
        channels = [("Red", "3", "3"), ("Green", "4", "4"), ("Blue", "5", "5")]
        device.entities = [
            GrentonEntityLightChannel(
                coordinator=coordinator,
                id=f"{dev_id}_{label.lower()}",
                label=label,
                min=0, max=255, precision=0,
                state_object=_attr(clu_id, lua, attr),
                action_on=_exec(clu_id, lua, method, "255"),
                action_off=_exec(clu_id, lua, method, "0"),
                action_set_value=_exec(clu_id, lua, method),
                device_info=device.device_info,
            )
            for label, attr, method in channels
        ]
    else:
        device.entities = [GrentonEntityLightRgb(
            coordinator=coordinator,
            id=f"{dev_id}_colour",
            label=None,
            state_r=_attr(clu_id, lua, "3"),
            state_g=_attr(clu_id, lua, "4"),
            state_b=_attr(clu_id, lua, "5"),
            action_set_r=_exec(clu_id, lua, "3"),
            action_set_g=_exec(clu_id, lua, "4"),
            action_set_b=_exec(clu_id, lua, "5"),
            device_info=device.device_info,
        )]

    return device


def _make_led_rgbw(
    clu_id: str, lua: str, name: str, dev_id: str,
    coordinator: GrentonCoordinator,
    mode: str = "colour",
) -> GrentonDeviceLed:
    # LED_RGBW: R=attr(3)/execute(3), G=attr(4)/execute(4), B=attr(5)/execute(5),
    #           W=attr(15)/execute(12)  — read index 15 ≠ write index 12
    device = GrentonDeviceLed(type="LED_RGBW", id=dev_id, entities=[], name=name)

    if mode == "channels":
        channels = [("Red", "3", "3"), ("Green", "4", "4"), ("Blue", "5", "5"), ("White", "15", "12")]
        device.entities = [
            GrentonEntityLightChannel(
                coordinator=coordinator,
                id=f"{dev_id}_{label.lower()}",
                label=label,
                min=0, max=255, precision=0,
                state_object=_attr(clu_id, lua, attr),
                action_on=_exec(clu_id, lua, method, "255"),
                action_off=_exec(clu_id, lua, method, "0"),
                action_set_value=_exec(clu_id, lua, method),
                device_info=device.device_info,
            )
            for label, attr, method in channels
        ]
    else:
        device.entities = [GrentonEntityLightRgbw(
            coordinator=coordinator,
            id=f"{dev_id}_colour",
            label=None,
            state_r=_attr(clu_id, lua, "3"),
            state_g=_attr(clu_id, lua, "4"),
            state_b=_attr(clu_id, lua, "5"),
            state_w=_attr(clu_id, lua, "15"),
            action_set_r=_exec(clu_id, lua, "3"),
            action_set_g=_exec(clu_id, lua, "4"),
            action_set_b=_exec(clu_id, lua, "5"),
            action_set_w=_exec(clu_id, lua, "12"),
            device_info=device.device_info,
        )]

    return device


def _make_led_channel(
    clu_id: str, lua: str, name: str, dev_id: str,
    coordinator: GrentonCoordinator,
) -> GrentonDeviceDimmerV2:
    # LED_CHANNEL: Value range 0-255; execute(0,v)=SetValue. SwitchOn/SwitchOff (execute 1/2) need
    # their Time and Ramp arguments, and an action can only send one quoted value: execute(2,"")
    # fails on the CLU (no reply) and HA's turn_off did nothing. On/off use SetValue until the
    # method registry passes real arguments (smarthome #45; found on the dev CLU, #29).
    device = GrentonDeviceDimmerV2(type="LED_CHANNEL", id=dev_id, entities=[], name=name)
    entity = GrentonEntityDimmer(
        coordinator=coordinator,
        id=f"{dev_id}_0",
        label=None,
        min=0,
        max=255,
        precision=0,
        state_object=_attr(clu_id, lua, "0"),
        action_on=_exec(clu_id, lua, "0", "255"),
        action_off=_exec(clu_id, lua, "0", "0"),
        action_set_value=_exec(clu_id, lua, "0"),
        device_info=device.device_info,
    )
    device.entities = [entity]
    return device


def _make_roller_shutter(
    clu_id: str, lua: str, name: str, dev_id: str,
    coordinator: GrentonCoordinator,
) -> GrentonDeviceRollerShutterV3:
    # ROLLER_SHUTTER: State(0), Position(7)=0-100, LamelPosition(8)=0-90
    #   execute(10,pos)=SetPosition, execute(9,tilt)=SetLamelPosition, execute(3)=Stop
    device = GrentonDeviceRollerShutterV3(type="ROLLER_SHUTTER", id=dev_id, entities=[], name=name)
    entity = GrentonEntityRollerShutterV3(
        coordinator=coordinator,
        id=dev_id,
        label=None,
        cover_state=_attr(clu_id, lua, "0"),
        cover_position=_attr(clu_id, lua, "7"),
        set_position=_exec(clu_id, lua, "10"),
        cover_tilt_position=_attr(clu_id, lua, "8"),
        set_tilt_position=_exec(clu_id, lua, "9"),
        stop=_exec(clu_id, lua, "3"),
        device_info=device.device_info,
    )
    device.entities = [entity]
    return device


def _make_din(
    clu_id: str, lua: str, name: str, dev_id: str,
    coordinator: GrentonCoordinator,
) -> GrentonDeviceContactSensor:
    # DIN: Value(0)=0/1 digital input state
    device = GrentonDeviceContactSensor(type="DIN", id=dev_id, entities=[], name=name)
    entity = GrentonEntityBinarySensor(
        coordinator=coordinator,
        id=f"{dev_id}_0",
        label=None,
        reversed=False,
        state_object=_attr(clu_id, lua, "0"),
        device_info=device.device_info,
    )
    device.entities = [entity]
    return device


def _make_din_event(
    clu_id: str, lua: str, name: str, dev_id: str,
    coordinator: GrentonCoordinator, state_label: str | None = None,
) -> GrentonDeviceContactSensor:
    # DIN: Value(0) 0/1; HA works out click, double click and press lengths from its edges (#46).
    # With state_label, the 0/1 value itself is a binary_sensor on the same device, too.
    device = GrentonDeviceContactSensor(type="DIN_BUTTON", id=dev_id, entities=[], name=name)
    entity = GrentonEntityButtonEvent(
        coordinator=coordinator,
        id=f"{dev_id}_0",
        label=None,
        state_object=_attr(clu_id, lua, "0"),
        device_info=device.device_info,
    )
    device.entities = [entity]
    if state_label is not None:
        device.entities.append(GrentonEntityBinarySensor(
            coordinator=coordinator,
            id=f"{dev_id}_0_state",
            label=state_label,
            reversed=False,
            state_object=_attr(clu_id, lua, "0"),
            device_info=device.device_info,
        ))
    return device


def _make_thermostat(
    clu_id: str, lua: str, name: str, dev_id: str,
    coordinator: GrentonCoordinator, inverted_output: bool = False,
) -> GrentonDeviceThermostat:
    # Thermostat (type 18): features and methods in thermostat_logic.py (#43)
    from ..domain.entities.thermostat import FEATURES
    device = GrentonDeviceThermostat(type="THERMOSTAT", id=dev_id, entities=[], name=name)
    entity = GrentonEntityThermostat(
        coordinator=coordinator,
        id=f"{dev_id}_0",
        label=None,
        states={k: _attr(clu_id, lua, i) for k, i in FEATURES.items()},
        action_execute=_exec(clu_id, lua, "0"),
        action_set_point=_set(clu_id, lua, "3"),
        inverted_output=inverted_output,
        device_info=device.device_info,
    )
    device.entities = [entity]
    return device


def _make_presence(
    clu_id: str, lua: str, name: str, dev_id: str,
    coordinator: GrentonCoordinator,
) -> GrentonDevicePresence:
    # PRE: OccupancyState(2) = 1 occupied / 0 not occupied; read-only
    device = GrentonDevicePresence(type="PRESENCE", id=dev_id, entities=[], name=name)
    entity = GrentonEntityPresence(
        coordinator=coordinator,
        id=f"{dev_id}_0",
        label=None,
        state_object=_attr(clu_id, lua, "2"),
        device_info=device.device_info,
    )
    device.entities = [entity]
    return device


# type_id -> (type_name)  for sensors — device class and unit are user-configurable
_SENSOR_TYPE_NAMES: dict[int, str] = {
    12: "ANALOG_IN",
    20: "TEMPERATURE_SENSOR",
    22: "HUMIDITY_SENSOR",
    34: "PRESSURE_SENSOR",
    36: "AIR_VOC_SENSOR",
    37: "SOUND_SENSOR",
    41: "AIR_CO2_SENSOR",
    42: "LIGHT_SENSOR_LUX",
}

# Type IDs intentionally excluded from mapping (no useful runtime state for HA)
EXCLUDED_TYPE_IDS: frozenset[int] = frozenset({
    6,   # TIM  — Timer; internal CLU automation primitive
    16,  # SCH  — Schedule; internal CLU automation primitive
    39,  # SUN  — Sunrise/Sunset; internal CLU automation primitive
    43,  # EVE  — Event/Calendar; internal CLU automation primitive
    44,  # STO  — Storage; internal CLU variable store
})


def _make_sensor(
    clu_id: str, lua: str, name: str, dev_id: str,
    type_id: int,
    coordinator: GrentonCoordinator,
) -> GrentonDeviceValueV2:
    type_name = _SENSOR_TYPE_NAMES.get(type_id, f"TYPE_{type_id}")
    device = GrentonDeviceValueV2(type=type_name, id=dev_id, entities=[], name=name)
    entity = GrentonEntityValue(
        coordinator=coordinator,
        id=f"{dev_id}_0",
        label=None,
        state_object=_attr(clu_id, lua, "0"),
        device_info=device.device_info,
    )
    device.entities = [entity]
    return device


# ── public helpers for UI device selection ───────────────────────────────────

DEVICE_TYPE_LABELS: dict[int, str] = {
    4: "Switch (DOUT)",
    5: "Dimmer",
    9: "LED RGB",
    11: "LED RGBW",
    49: "LED Channel",
    24: "Roller Shutter",
    3: "Digital Input (DIN)",
    12: "Analog Input",
    20: "Temperature Sensor",
    22: "Humidity Sensor",
    34: "Pressure Sensor",
    36: "Air VOC Sensor",
    37: "Sound Sensor",
    41: "Air CO2 Sensor",
    42: "Light Sensor (Lux)",
    18: "Thermostat",
    40: "Presence Detector",
}

MAPPABLE_TYPE_IDS: frozenset[int] = frozenset(DEVICE_TYPE_LABELS)


def build_device_options(
    objects_per_clu: dict[str, dict[str, Any]],
    clu_names: dict[str, str],
    exclude: set[str] | None = None,
) -> list[dict[str, str]]:
    """Build SelectSelector option dicts from discovered objects.

    Each dict has ``value`` (``"{clu_id}::{lua_name}"``) and ``label``
    (human-readable display name).  Skips objects that are not mappable to
    a HA device or whose key is in *exclude*.
    """
    options: list[dict[str, str]] = []
    for clu_id, objects in objects_per_clu.items():
        clu_name = clu_names.get(clu_id, clu_id)
        for lua_name, obj_data in objects.items():
            key = f"{clu_id}::{lua_name}"
            if exclude and key in exclude:
                continue
            if obj_data.get("kind") != OmObjectKind.IO.value:
                continue
            type_id = obj_data.get("type_id")
            if type_id not in MAPPABLE_TYPE_IDS:
                continue
            project_name = obj_data.get("project_name") or lua_name
            type_label = DEVICE_TYPE_LABELS.get(type_id, f"Type {type_id}")
            options.append({"value": key, "label": f"{clu_name} / {project_name} ({type_label})"})
    return options


# ── main mapper ───────────────────────────────────────────────────────────────

class DeviceFromOmMapper:
    """Create Home Assistant devices from om.lua object inventory."""

    @staticmethod
    def from_objects(
        objects_per_clu: dict[str, dict[str, Any]],
        coordinator: GrentonCoordinator,
        led_mode: dict[str, str] | None = None,
        module_type_overrides: dict[str, dict] | None = None,
        custom_keyword_mappings: dict[str, dict] | None = None,
    ) -> list[BaseGrentonDevice]:
        led_mode = led_mode or {}
        devices: list[BaseGrentonDevice] = []
        for clu_id, objects in objects_per_clu.items():
            for lua_name, obj_data in objects.items():
                type_id: int | None = obj_data.get("type_id")
                project_name: str = obj_data.get("project_name") or lua_name
                kind: str = obj_data.get("kind", "")

                if kind != OmObjectKind.IO.value:
                    continue

                dev_id = f"{clu_id}_{lua_name}"
                device = DeviceFromOmMapper._map(
                    clu_id, lua_name, project_name, dev_id, type_id, coordinator,
                    led_mode, module_type_overrides, custom_keyword_mappings,
                )
                if device is not None:
                    devices.append(device)
        return devices

    @staticmethod
    def _map(
        clu_id: str,
        lua_name: str,
        project_name: str,
        dev_id: str,
        type_id: int | None,
        coordinator: GrentonCoordinator,
        led_mode: dict[str, str],
        module_type_overrides: dict[str, dict] | None = None,
        custom_keyword_mappings: dict[str, dict] | None = None,
    ) -> BaseGrentonDevice | None:
        if type_id == 4:
            dout_override = (module_type_overrides or {}).get("DOUT", {})
            if dout_override.get("domain") == "light" or _name_overridden_to_light(project_name, custom_keyword_mappings):
                return _make_light_switch(clu_id, lua_name, project_name, dev_id, coordinator)
            return _make_switch(clu_id, lua_name, project_name, dev_id, coordinator)
        if type_id == 5:
            return _make_dimmer(clu_id, lua_name, project_name, dev_id, coordinator)
        if type_id == 9:
            return _make_led_rgb(clu_id, lua_name, project_name, dev_id, coordinator, led_mode.get(dev_id, "colour"))
        if type_id == 11:
            return _make_led_rgbw(clu_id, lua_name, project_name, dev_id, coordinator, led_mode.get(dev_id, "colour"))
        if type_id == 49:
            return _make_led_channel(clu_id, lua_name, project_name, dev_id, coordinator)
        if type_id == 24:
            return _make_roller_shutter(clu_id, lua_name, project_name, dev_id, coordinator)
        if type_id == 3:
            return _make_din(clu_id, lua_name, project_name, dev_id, coordinator)
        if type_id == 18:
            return _make_thermostat(clu_id, lua_name, project_name, dev_id, coordinator)
        if type_id == 40:
            return _make_presence(clu_id, lua_name, project_name, dev_id, coordinator)
        if type_id in _SENSOR_TYPE_NAMES:
            return _make_sensor(clu_id, lua_name, project_name, dev_id, type_id, coordinator)
        return None
