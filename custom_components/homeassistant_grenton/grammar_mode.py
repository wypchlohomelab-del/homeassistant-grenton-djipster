"""Grammar mode: the installation's naming grammar decides what HA shows (smarthome #31).

Active only when the grammar file exists (default `<config>/grenton/naming.yaml`, option
`naming_file`). Without it the integration behaves exactly as before (selection in the options
flow). With it:

- om.lua is read again from every CLU at each load, so renames deployed to Grenton arrive; a CLU
  that can't be reached keeps its stored inventory;
- every object the grammar exposes is mapped, and nothing else; the options-flow selection,
  keyword guessing and overrides are not used;
- one HA device per object, named by the grammar (no room), connected via its I/O module and
  its CLU; its floor and area come from the grammar and are created when missing;
- entity_id = the Grenton name in lower case; when a rename changes it, the entity keeps its
  unique_id and a Repairs issue lists the changes;
- grammar types the integration doesn't implement yet are not created (no stand-ins), only
  logged.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError

from . import naming as N

_LOGGER = logging.getLogger(__name__)
DEFAULT_FILE = "grenton/naming.yaml"
DOMAIN = "grenton"


def grammar_path(hass: HomeAssistant, options: dict[str, Any]) -> Path:
    return Path(hass.config.path(options.get("naming_file", DEFAULT_FILE)))


async def async_load_grammar(hass: HomeAssistant, entry) -> N.Grammar | None:
    """The grammar, or None for an entry that never used one. A broken file, or a missing file
    for an entry that has run in grammar mode, refuses setup: falling back to the old behaviour
    would change entity domains and delete entities."""
    path = grammar_path(hass, dict(entry.options))
    if not await hass.async_add_executor_job(path.is_file):
        if entry.data.get("grammar_mode"):
            raise ConfigEntryError(
                f"Grenton naming grammar {path} is missing, and this entry runs in grammar mode. "
                "Restore the file (or delete and re-add the integration to go back to manual selection).")
        return None
    try:
        return await hass.async_add_executor_job(N.Grammar.load, path)
    except Exception as e:  # noqa: BLE001 - any parse error must stop setup
        raise ConfigEntryError(f"Grenton naming grammar {path} can't be read: {e}") from e


async def async_refresh_inventory(hass, clus, stored: dict[str, dict]) -> tuple[dict[str, dict], list[str]]:
    """Read om.lua from each CLU again. Returns (objects per CLU, CLUs that kept the stored data)."""
    from .domain.api.clu_tftp import fetch_om_lua
    from .domain.api.om_lua_parser import parse_om_lua
    from .domain.encryption import GrentonEncryption

    fresh: dict[str, dict] = {}
    kept: list[str] = []
    for clu in clus:
        try:
            content = await fetch_om_lua(clu.ip, GrentonEncryption(key=clu.key, iv=clu.iv), clu_port=clu.port)
            objs = {
                lua: {"project_name": o.project_name, "kind": o.kind.value, "type_id": o.type_id, "module": o.module}
                for lua, o in parse_om_lua(content).items()
            }
            if not objs:
                raise ValueError("om.lua has no named objects")
            fresh[clu.id] = objs
        except Exception as e:  # noqa: BLE001 - keep what we have
            _LOGGER.warning("[%s] om.lua not re-read (%s); using the stored inventory", clu.id, e)
            fresh[clu.id] = stored.get(clu.id, {})
            kept.append(clu.id)
    return fresh, kept


@dataclass
class Plan:
    devices: list = field(default_factory=list)                 # BaseGrentonDevice
    results: dict[str, N.Result] = field(default_factory=dict)  # device id -> grammar result
    parents: dict[str, tuple[str, str | None]] = field(default_factory=dict)  # device id -> (clu_id, module serial)
    skipped: list[str] = field(default_factory=list)            # exposed but not implemented


def _factory(type_id: int | None, role: N.Role, g: N.Grammar | None = None):
    """The mapper factory that implements this (Grenton type, HA domain), or None."""
    from .mappers import device_from_om as M

    d = role.domain
    if type_id == 4:
        return {"light": M._make_light_switch, "switch": M._make_switch, "valve": M._make_valve}.get(d)
    if type_id == 40 and d == "binary_sensor":
        return M._make_presence
    if type_id == 5 and d == "light":
        return M._make_dimmer
    if type_id == 49 and d == "light":
        return M._make_led_channel
    if type_id == 24 and d == "cover":
        return M._make_roller_shutter
    if type_id == 3 and d == "binary_sensor":
        return M._make_din
    if type_id == 3 and d == "event":
        if not role.state:
            return M._make_din_event
        label = (g.labels if g else {}).get("pressed", "Pressed")
        return lambda c, l, n, i, co: M._make_din_event(c, l, n, i, co, state_label=label)
    if type_id == 18 and d == "climate":
        return lambda c, l, n, i, co: M._make_thermostat(c, l, n, i, co, inverted_output=role.inverted_output)
    # "device": a sensor built into a panel or a multisensor
    if type_id in M._SENSOR_TYPE_NAMES and (d == "sensor" or d == "device" and type_id in N.SENSOR_PARTS):
        return lambda c, l, n, i, co: M._make_sensor(c, l, n, i, type_id, co)
    return None


def build(objects: dict[str, dict], g: N.Grammar, coordinator) -> Plan:
    """Map every object the grammar exposes, with grammar names and device classes."""
    from .mappers import device_from_om as M

    plan = Plan()
    by_name = {o.get("project_name"): (clu_id, lua) for clu_id, objs in objects.items() for lua, o in objs.items()}
    for clu_id, objs in objects.items():
        for lua, o in objs.items():
            if o.get("kind") not in ("IO", "PERIPHERY"):   # GATE objects: #50
                continue
            name = o.get("project_name") or lua
            r = N.classify(name, o.get("type_id"), g)
            if r.status != "exposed":
                continue
            make = _factory(o.get("type_id"), r.role, g)
            gate = g.gates.get(name) if o.get("type_id") == 4 and r.role.domain == "cover" else None
            if gate is not None:
                contact = by_name.get(gate.state)
                if contact is None:
                    _LOGGER.warning("%s: its contact %s is not in the project; the gate is not shown", name, gate.state)
                else:
                    make = partial(M._make_gate, gate=gate, state=contact)
            if make is None:
                plan.skipped.append(f"{name} ({r.role.domain})")   # e.g. a gate's relay without `gates`
                continue
            dev_id = f"{clu_id}_{lua}"
            device = make(clu_id, lua, name, dev_id, coordinator)
            part = N.SENSOR_PARTS.get(o.get("type_id")) if r.role.domain in ("sensor", "device") else None
            device.name = N.device_name(
                r, g.labels.get(part[0], part[0]) if part and r.role.domain == "device" else None)
            plan.parents[dev_id] = (clu_id, o.get("module"))
            for i, e in enumerate(device.entities):
                e._grenton_object_id = N.object_id(name, None if i == 0 else e.unique_id.rsplit("_", 1)[-1])
                if r.role.hidden:
                    e._attr_entity_registry_visible_default = False
                if part and _domain_of(e) == "sensor":
                    if part[1]:
                        e._config.setdefault("device_class", part[1])
                    if part[2]:
                        e._config.setdefault("unit_of_measurement", part[2])
                device_class = gate and gate.device_class or r.role.device_class
                if device_class and _domain_of(e) == r.role.domain:
                    if hasattr(e, "_config") and isinstance(e._config, dict) and not e._config.get("device_class"):
                        e._config["device_class"] = device_class
                    else:
                        e._attr_device_class = device_class
            plan.devices.append(device)
            plan.results[dev_id] = r
    return plan


def _domain_of(entity) -> str | None:
    from homeassistant.components.binary_sensor import BinarySensorEntity
    from homeassistant.components.climate import ClimateEntity
    from homeassistant.components.cover import CoverEntity
    from homeassistant.components.event import EventEntity
    from homeassistant.components.light import LightEntity
    from homeassistant.components.sensor import SensorEntity
    from homeassistant.components.switch import SwitchEntity
    from homeassistant.components.valve import ValveEntity

    for cls, dom in ((LightEntity, "light"), (SwitchEntity, "switch"), (CoverEntity, "cover"),
                     (BinarySensorEntity, "binary_sensor"), (SensorEntity, "sensor"),
                     (EventEntity, "event"), (ClimateEntity, "climate"), (ValveEntity, "valve")):
        if isinstance(entity, cls):
            return dom
    return None


async def async_prepare_registry(hass: HomeAssistant, entry, clus, plan: Plan, g: N.Grammar) -> list[str]:
    """Before the platforms load: CLU and module devices, and entity_ids from the grammar.
    Returns the renames (old -> new entity_id)."""
    from homeassistant.helpers import device_registry as dr, entity_registry as er

    devreg = dr.async_get(hass)
    clu_dev: dict[str, str] = {}
    for clu in clus:
        clu_dev[clu.id] = devreg.async_get_or_create(
            config_entry_id=entry.entry_id, identifiers={(DOMAIN, clu.id)}, manufacturer="Grenton",
            name=clu.name or clu.id, model="CLU / GATE", serial_number=str(clu.serial_number)).id
    module_dev: dict[tuple[str, str], str] = {}
    for clu_id, serial in sorted({p for p in plan.parents.values() if p[1]}):
        module_dev[(clu_id, serial)] = devreg.async_get_or_create(
            config_entry_id=entry.entry_id, identifiers={(DOMAIN, f"{clu_id}_module_{serial}")},
            manufacturer="Grenton", name=f"{g.labels.get('module', 'Module')} {serial}", model="I/O module", serial_number=serial,
            via_device_id=clu_dev.get(clu_id)).id
    for device in plan.devices:
        clu_id, serial = plan.parents[device.id]
        device.via_device_id = module_dev.get((clu_id, serial)) if serial else clu_dev.get(clu_id)
        for e in device.entities:
            e._attr_device_info = device.device_info

    entreg = er.async_get(hass)
    renames: list[str] = []
    for device in plan.devices:
        for e in device.entities:
            dom = _domain_of(e)
            if dom is None:
                continue
            want = f"{dom}.{e._grenton_object_id}"
            current = entreg.async_get_entity_id(dom, DOMAIN, e.unique_id)
            if current is None:
                e.entity_id = want                 # new: HA uses it when registering
            elif current != want:
                if entreg.async_get(want) is not None:
                    _LOGGER.warning("Can't rename %s to %s: the id is taken", current, want)
                    continue
                entreg.async_update_entity(current, new_entity_id=want)
                renames.append(f"{current} → {want}")
    return renames


async def async_place_devices(hass: HomeAssistant, entry, plan: Plan) -> None:
    """After the platforms load: each device's floor and area from the grammar."""
    from homeassistant.helpers import area_registry as ar, device_registry as dr, floor_registry as fr

    areas, floors, devreg = ar.async_get(hass), fr.async_get(hass), dr.async_get(hass)
    for device in plan.devices:
        r = plan.results[device.id]
        ha_dev = devreg.async_get_device_by_identifier((DOMAIN, device.id), entry.entry_id)
        if ha_dev is None:
            continue
        area_id = None
        if r.ha_area:
            area = areas.async_get_area_by_name(r.ha_area) or next(
                (a for a in areas.async_list_areas() if r.ha_area in (a.aliases or set())), None)
            if area is None:
                floor_id = None
                if r.ha_floor:
                    floor = floors.async_get_floor_by_name(r.ha_floor) or floors.async_create(r.ha_floor)
                    floor_id = floor.floor_id
                area = areas.async_create(r.ha_area, floor_id=floor_id)
                _LOGGER.info("Created area %s (floor %s)", r.ha_area, r.ha_floor)
            area_id = area.id
        if ha_dev.area_id != area_id:
            devreg.async_update_device(ha_dev.id, area_id=area_id)
        if r.role.hidden:
            # "Visible by default = no" only applies to brand-new registry entries; HA restores a
            # deleted entity's old settings when the same unique_id returns, so hide explicitly.
            from homeassistant.helpers import entity_registry as er
            entreg = er.async_get(hass)
            for e in device.entities:
                dom = _domain_of(e)
                eid = entreg.async_get_entity_id(dom, DOMAIN, e.unique_id) if dom else None
                ent = entreg.async_get(eid) if eid else None
                if ent is not None and ent.hidden_by is None:
                    entreg.async_update_entity(eid, hidden_by=er.RegistryEntryHider.INTEGRATION)


def _grenton_label(unique_id: str, objects: dict[str, dict]) -> str | None:
    """'<Grenton name> (<CLU>)' for an entity's unique_id (<clu id>_<lua name>_<n>), from an
    inventory; None if no CLU of the inventory matches."""
    for clu_id in sorted(objects, key=len, reverse=True):     # "CLU1_HTTP" before "CLU1"
        if unique_id.startswith(clu_id + "_"):
            lua = unique_id[len(clu_id) + 1:].rsplit("_", 1)[0]
            o = objects[clu_id].get(lua) or {}
            return f"{o.get('project_name') or lua} ({clu_id})"
    return None


def missing_entities(hass: HomeAssistant, entry, plan: Plan, old_objects: dict[str, dict],
                     known: dict[str, str]) -> dict[str, str]:
    """Registry entities of this entry that no object provides any more (removed from the
    project, or no longer exposed by their name): unique_id -> '<Grenton name> (<CLU>)'.
    Nothing is removed (smarthome #47); the names come from when the object was last seen."""
    from homeassistant.helpers import entity_registry as er

    live = {e.unique_id for d in plan.devices for e in d.entities}
    out: dict[str, str] = {}
    for ent in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        if ent.unique_id in live:
            continue
        out[ent.unique_id] = (known.get(ent.unique_id) or _grenton_label(ent.unique_id, old_objects)
                              or ent.entity_id)
    return out


def _issue(hass: HomeAssistant, issue_id: str, key: str, placeholders: dict[str, str] | None) -> None:
    """Create the Repairs issue, or delete it when placeholders is None."""
    from homeassistant.helpers import issue_registry as ir

    if placeholders is None:
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        return
    ir.async_create_issue(
        hass, DOMAIN, issue_id, is_fixable=False, is_persistent=False,
        severity=ir.IssueSeverity.WARNING, translation_key=key, translation_placeholders=placeholders)


def report_missing(hass: HomeAssistant, entry, missing: dict[str, str]) -> None:
    lines = sorted(set(missing.values()))
    _issue(hass, f"entities_missing_{entry.entry_id}", "entities_missing",
           {"objects": "\n".join(f"- {l}" for l in lines[:100])} if lines else None)
    if lines:
        _LOGGER.warning("Grenton objects no longer in the project (entities kept): %s", ", ".join(lines))


def report_unreachable(hass: HomeAssistant, entry, kept: list[str], clus) -> None:
    names = {c.id: (c.name or c.id) for c in clus}
    lines = [f"- {names.get(c, c)} ({c})" if names.get(c, c) != c else f"- {c}" for c in kept]
    _issue(hass, f"clu_unreachable_{entry.entry_id}", "clu_unreachable",
           {"clus": "\n".join(lines)} if lines else None)


def report_renames(hass: HomeAssistant, entry, renames: list[str]) -> None:
    from homeassistant.helpers import issue_registry as ir

    if not renames:
        return
    # Add to the list until the user dismisses the issue, so earlier renames aren't lost.
    issue_id = f"entities_renamed_{entry.entry_id}"
    old = ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
    lines = []
    if old is not None and not old.dismissed_version:
        lines = (old.translation_placeholders or {}).get("renames", "").splitlines()
    lines += [f"- {r}" for r in renames]
    ir.async_create_issue(
        hass, DOMAIN, issue_id, is_fixable=False, is_persistent=True,
        severity=ir.IssueSeverity.WARNING, translation_key="entities_renamed",
        translation_placeholders={"renames": "\n".join(lines[-50:])},
    )
