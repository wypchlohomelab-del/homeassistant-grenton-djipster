import logging

from homeassistant.core import HomeAssistant, callback
from homeassistant.config_entries import ConfigEntry, SOURCE_INTEGRATION_DISCOVERY
from homeassistant.const import Platform, EVENT_HOMEASSISTANT_STARTED

from .integration_config import GrentonConfigEntry, GrentonConfigEntryData, RuntimeData
from .coordinator import GrentonCoordinator
from .mappers.device_from_om import DeviceFromOmMapper

from .const import DOMAIN
from .domain.api.clu_discovery import discover_clus_on_subnets
from .domain.encryption import GrentonEncryption
from .domain.clu import GrentonClu

_LOGGER = logging.getLogger(__name__)


async def _get_subnet_prefixes(hass: HomeAssistant) -> list[str]:
    """Return /24 prefixes for every enabled non-loopback IPv4 interface HA knows about."""
    try:
        from homeassistant.components.network import async_get_adapters
        adapters = await async_get_adapters(hass)
        prefixes: list[str] = []
        for adapter in adapters:
            if not adapter.get("enabled"):
                continue
            for ipv4 in adapter.get("ipv4", []):
                ip: str = ipv4.get("address", "")
                if ip and not ip.startswith("127.") and not ip.startswith("169.254."):
                    prefix = ".".join(ip.split(".")[:3])
                    if prefix not in prefixes:
                        prefixes.append(prefix)
        if prefixes:
            return prefixes
    except Exception:
        pass
    # Fallback: use HA's primary IP
    try:
        local_ip: str = hass.config.api.local_ip  # type: ignore[union-attr]
        return [".".join(local_ip.split(".")[:3])]
    except Exception:
        return ["192.168.1"]

PLATFORMS: list[Platform] = [
    Platform.SWITCH,
    Platform.SENSOR,
    Platform.LIGHT,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.COVER,
    Platform.CAMERA,
    Platform.CLIMATE,
    Platform.EVENT,
    Platform.VALVE,
]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Run background CLU discovery whenever the integration loads."""

    async def _discover_new_clus() -> None:
        subnet_prefixes = await _get_subnet_prefixes(hass)
        if not subnet_prefixes:
            _LOGGER.debug("CLU background discovery: no usable network interfaces found")
            return

        # Collect IPs already managed by any configured Grenton entry
        known_ips: set[str] = set()
        for entry in hass.config_entries.async_entries(DOMAIN):
            for clu in entry.data.get("clus", []):
                if ip := clu.get("ip"):
                    known_ips.add(ip)

        _LOGGER.debug("CLU background discovery: scanning %s (known: %s)", subnet_prefixes, known_ips)
        found = await discover_clus_on_subnets(subnet_prefixes)
        new_ips = [ip for ip in found if ip not in known_ips]
        _LOGGER.info(
            "CLU background discovery: %d candidate(s) found across %d subnet(s), %d new: %s",
            len(found), len(subnet_prefixes), len(new_ips), new_ips,
        )

        for ip in new_ips:
            hass.async_create_task(
                hass.config_entries.flow.async_init(
                    DOMAIN,
                    context={"source": SOURCE_INTEGRATION_DISCOVERY},
                    data={"ip": ip},
                )
            )

    @callback
    def _schedule_discovery(_event=None) -> None:
        hass.async_create_task(_discover_new_clus())

    if hass.is_running:
        _schedule_discovery()
    else:
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STARTED, _schedule_discovery)

    return True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_setup_entry(hass: HomeAssistant, config_entry: GrentonConfigEntry) -> bool:
    _LOGGER.debug("Initializing Home Assistant Grenton integration")

    config_data: GrentonConfigEntryData = config_entry.data  # type: ignore

    # Top-level key/iv kept for backward-compat with entries created before per-CLU keys
    fallback_key = config_data.get("key", "")
    fallback_iv = config_data.get("iv", "")
    clus = [
        GrentonClu(
            id=c["id"],
            serial_number=c["serial_number"],
            name=c["name"],
            ip=c["ip"],
            port=c["port"],
            key=c.get("key", fallback_key),
            iv=c.get("iv", fallback_iv),
        )
        for c in config_data["clus"]
    ]
    # Shared encryption used as fallback for CLUs without their own key
    eff_key = fallback_key or (clus[0].key if clus else "")
    eff_iv = fallback_iv or (clus[0].iv if clus else "")
    encryption = GrentonEncryption(key=eff_key, iv=eff_iv)

    coordinator = GrentonCoordinator(hass, config_entry, clus, encryption)

    _LOGGER.debug("Loaded %d CLU(s)", len(clus))
    for clu in clus:
        _LOGGER.debug("  CLU %s (%s) at %s:%d", clu.name, clu.serial_number, clu.ip, clu.port)

    from . import grammar_mode as GM

    grammar = await GM.async_load_grammar(hass, config_entry)
    if grammar is not None:
        # Grammar mode (smarthome #31): names decide; see grammar_mode.py.
        old_objects = config_data["objects"]
        objects, kept = await GM.async_refresh_inventory(hass, clus, old_objects)
        plan = GM.build(objects, grammar, coordinator)
        missing = GM.missing_entities(hass, config_entry, plan, old_objects, config_data.get("missing", {}))
        new_data = {**config_data, "objects": objects, "grammar_mode": True, "missing": missing}
        if new_data != dict(config_data):
            # Saved before the update listener is registered, so this doesn't reload the entry.
            # grammar_mode marks the entry: from now on a missing grammar file refuses setup.
            # missing keeps the Grenton names of vanished objects for the Repairs issue (#47).
            hass.config_entries.async_update_entry(config_entry, data=new_data)
        devices = plan.devices
        _LOGGER.info("Grammar mode: %d device(s) from %s; not implemented yet: %s",
                     len(devices), GM.grammar_path(hass, dict(config_entry.options)),
                     ", ".join(plan.skipped) or "none")
        config_entry.runtime_data = RuntimeData(coordinator=coordinator, devices=devices)
        renames = await GM.async_prepare_registry(hass, config_entry, clus, plan, grammar)
        await coordinator.async_setup()
        await hass.config_entries.async_forward_entry_setups(config_entry, PLATFORMS)
        await _cleanup_domain_changed_entities(hass, config_entry, devices)
        await GM.async_place_devices(hass, config_entry, plan)
        GM.report_renames(hass, config_entry, renames)
        GM.report_missing(hass, config_entry, missing)
        GM.report_unreachable(hass, config_entry, kept, clus)
    else:
        # Filter objects to those the user selected; fall back to all for older entries
        # that pre-date the selection feature (no selected_objects key in options).
        all_objects: dict = config_data["objects"]
        selected = config_entry.options.get("selected_objects")
        if selected is not None:
            selected_set = set(selected)
            objects_to_map = {
                clu_id: {
                    lua: obj
                    for lua, obj in objs.items()
                    if f"{clu_id}::{lua}" in selected_set
                }
                for clu_id, objs in all_objects.items()
            }
        else:
            objects_to_map = all_objects

        led_mode: dict[str, str] = config_entry.options.get("led_mode", {})
        module_type_overrides: dict[str, dict] = config_entry.options.get("module_type_overrides", {})
        custom_keyword_mappings: dict[str, dict] = config_entry.options.get("custom_keyword_mappings", {})
        devices = DeviceFromOmMapper.from_objects(
            objects_to_map,
            coordinator,
            led_mode=led_mode,
            module_type_overrides=module_type_overrides,
            custom_keyword_mappings=custom_keyword_mappings,
        )

        _LOGGER.debug("Mapped %d device(s) from om.lua inventory", len(devices))
        for device in devices:
            _LOGGER.debug(
                "  Device %s (%s) with %d entity(ies)",
                device.type, device.id, len(device.entities),
            )

        config_entry.runtime_data = RuntimeData(coordinator=coordinator, devices=devices)

        await coordinator.async_setup()
        await hass.config_entries.async_forward_entry_setups(config_entry, PLATFORMS)

        # Remove stale entity registry entries whose domain changed (e.g. switch → light)
        await _cleanup_domain_changed_entities(hass, config_entry, devices)

        # Re-apply saved device mappings (area assignments + device-class overrides)
        await _apply_device_mappings(hass, config_entry, devices)

    config_entry.async_on_unload(
        config_entry.add_update_listener(_async_options_updated)
    )

    return True


async def _cleanup_domain_changed_entities(
    hass: HomeAssistant,
    config_entry: "GrentonConfigEntry",
    devices: list,
) -> None:
    """Remove entity registry entries whose platform domain changed (e.g. switch → light)."""
    from homeassistant.helpers import entity_registry as er
    from homeassistant.components.light import LightEntity
    from homeassistant.components.switch import SwitchEntity
    from homeassistant.components.cover import CoverEntity
    from homeassistant.components.binary_sensor import BinarySensorEntity
    from homeassistant.components.sensor import SensorEntity
    from homeassistant.components.climate import ClimateEntity
    from homeassistant.components.button import ButtonEntity
    from homeassistant.components.number import NumberEntity
    from homeassistant.components.valve import ValveEntity

    entity_reg = er.async_get(hass)

    live_domains: dict[str, str] = {}
    for device in devices:
        for entity in device.entities:
            uid = entity.unique_id
            if not uid:
                continue
            if isinstance(entity, LightEntity):
                domain = "light"
            elif isinstance(entity, SwitchEntity):
                domain = "switch"
            elif isinstance(entity, CoverEntity):
                domain = "cover"
            elif isinstance(entity, BinarySensorEntity):
                domain = "binary_sensor"
            elif isinstance(entity, SensorEntity):
                domain = "sensor"
            elif isinstance(entity, ClimateEntity):
                domain = "climate"
            elif isinstance(entity, ButtonEntity):
                domain = "button"
            elif isinstance(entity, NumberEntity):
                domain = "number"
            elif isinstance(entity, ValveEntity):
                domain = "valve"
            else:
                continue
            live_domains[uid] = domain

    for entry in er.async_entries_for_config_entry(entity_reg, config_entry.entry_id):
        expected = live_domains.get(entry.unique_id)
        if expected is not None and entry.domain != expected:
            _LOGGER.info(
                "Removing stale entity %s (domain changed from %s to %s)",
                entry.entity_id, entry.domain, expected,
            )
            entity_reg.async_remove(entry.entity_id)


async def _apply_device_mappings(
    hass: HomeAssistant,
    config_entry: "GrentonConfigEntry",
    devices: list,
) -> None:
    """Re-apply area and device-class mappings saved in options to HA registries."""
    from homeassistant.helpers import device_registry as dr, entity_registry as er

    device_mappings: dict = config_entry.options.get("device_mappings", {})
    if not device_mappings:
        return

    device_reg = dr.async_get(hass)
    entity_reg = er.async_get(hass)

    for key, mapping in device_mappings.items():
        dev_id = key.replace("::", "_", 1)
        area_id = mapping.get("area_id")

        ha_device = device_reg.async_get_device(identifiers={("grenton", dev_id)})
        if ha_device:
            device_reg.async_update_device(ha_device.id, area_id=area_id or None)

        overrides: dict = mapping.get("device_class_overrides", {})
        for unique_id, override in overrides.items():
            domain = override.get("domain")
            device_class = override.get("device_class") or None
            if not domain:
                continue
            entity_id = entity_reg.async_get_entity_id(domain, DOMAIN, unique_id)
            if entity_id:
                try:
                    entity_reg.async_update_entity(entity_id, device_class=device_class)
                except Exception as exc:
                    _LOGGER.warning("Could not apply device class for %s: %s", entity_id, exc)


async def async_unload_entry(hass: HomeAssistant, config_entry: ConfigEntry) -> bool:
    coordinator: GrentonCoordinator = config_entry.runtime_data.coordinator

    await coordinator.async_shutdown()
    return await hass.config_entries.async_unload_platforms(config_entry, PLATFORMS)
