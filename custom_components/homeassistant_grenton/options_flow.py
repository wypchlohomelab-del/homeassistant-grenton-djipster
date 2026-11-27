"""Options flow for Grenton integration."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlowResult, OptionsFlow
from homeassistant.helpers import selector

from .const import (
    BINARY_SENSOR_DEVICE_CLASSES,
    COVER_DEVICE_CLASSES,
    SENSOR_DEVICE_CLASSES,
    SWITCH_DEVICE_CLASSES,
    TYPE_ID_TO_MODULE_PREFIX,
)

_LOGGER = logging.getLogger(__name__)

_MAX_UNKNOWN_KEYWORDS = 10
_MAX_SEGMENTS = 6  # max segment roles to show in template editor

# Entity-class name → (domain, valid_device_classes)
_ENTITY_DOMAIN_MAP: dict[str, tuple[str, list[str]]] = {
    "GrentonEntityBistableSwitch":   ("switch",         SWITCH_DEVICE_CLASSES),
    "GrentonEntityBinarySensor":     ("binary_sensor",  BINARY_SENSOR_DEVICE_CLASSES),
    "GrentonEntityPresence":         ("binary_sensor",  BINARY_SENSOR_DEVICE_CLASSES),
    "GrentonEntityValue":            ("sensor",         SENSOR_DEVICE_CLASSES),
    "GrentonEntityRollerShutterV3":  ("cover",          COVER_DEVICE_CLASSES),
}

# Module type override options (value → (domain, device_class | None))
_MODULE_OVERRIDE_OPTIONS = [
    {"value": "__none__",         "label": "— (no override, use built-in)"},
    {"value": "light:",           "label": "Light"},
    {"value": "switch:outlet",    "label": "Switch (outlet)"},
    {"value": "switch:switch",    "label": "Switch (generic relay)"},
    {"value": "cover:blind",      "label": "Cover (blind / roller)"},
    {"value": "cover:garage",     "label": "Cover (garage door)"},
    {"value": "binary_sensor:motion",  "label": "Binary sensor (motion)"},
    {"value": "binary_sensor:door",    "label": "Binary sensor (door)"},
    {"value": "binary_sensor:window",  "label": "Binary sensor (window)"},
    {"value": "sensor:temperature",    "label": "Sensor (temperature)"},
    {"value": "sensor:humidity",       "label": "Sensor (humidity)"},
    {"value": "climate:",              "label": "Climate / thermostat"},
]

# Ambiguous module type prefixes exposed for user override
_OVERRIDABLE_MODULE_TYPES = ["DOUT", "DIN", "SEN", "PRE"]

# Device-type options for the custom_keywords step (same set as module overrides minus __none__)
_DEVICE_TYPE_OPTIONS = [o for o in _MODULE_OVERRIDE_OPTIONS if o["value"] != "__none__"]

_SEPARATOR_OPTIONS = [
    {"value": "_",     "label": "Underscore  (Salon_Swiatlo_1)"},
    {"value": "-",     "label": "Hyphen  (Salon-Swiatlo-1)"},
    {"value": ".",     "label": "Dot  (Salon.Swiatlo.1)"},
    {"value": "camel", "label": "CamelCase  (SalonSwiatlo1)"},
    {"value": "none",  "label": "No separator (single segment)"},
]

_SEGMENT_ROLE_OPTIONS = [
    {"value": "room",    "label": "Room / area"},
    {"value": "floor",   "label": "Floor"},
    {"value": "type",    "label": "Device type"},
    {"value": "index",   "label": "Index / number"},
    {"value": "unknown", "label": "Unknown / ignore"},
]


def _split_by_sep(name: str, sep: str) -> list[str]:
    """Split a device name by the given separator (mirrors suggestion engine logic)."""
    import re
    if sep == "camel":
        return re.findall(r"[A-Z][a-z0-9]*|[a-z][a-z0-9]*", name)
    if sep in ("none", ""):
        return [name]
    return [p for p in name.split(sep) if p]


def _build_name_examples(objects: list[dict], sep: str, segments: list[str]) -> str:
    """Return a Markdown table showing up to 6 device names annotated by segment position.

    Each column corresponds to one position in the split name; the bottom row shows
    the auto-detected role for that position so the user can relate dropdowns to names.
    """
    from .const import ROOM_KEYWORDS
    from .semantic.normalise import normalise

    if not objects:
        return "_No devices found._"

    # Pick a diverse set of examples: prefer names that have a recognised room keyword
    # at the expected room position so the detection is visually obvious.
    samples: list[str] = []
    seen_areas: set[str] = set()
    fallback: list[str] = []

    room_pos = next((i for i, r in enumerate(segments) if r == "room"), None)

    for obj in objects:
        name = obj["name"]
        parts = _split_by_sep(name, sep)
        # Check whether this name illustrates a distinct room
        matched_room: str | None = None
        if room_pos is not None and room_pos < len(parts):
            matched_room = ROOM_KEYWORDS.get(normalise(parts[room_pos]))
        else:
            for p in parts:
                r = ROOM_KEYWORDS.get(normalise(p))
                if r:
                    matched_room = r
                    break
        if matched_room and matched_room not in seen_areas:
            seen_areas.add(matched_room)
            samples.append(name)
        else:
            fallback.append(name)
        if len(samples) >= 6:
            break

    for name in fallback:
        if len(samples) >= 6:
            break
        if name not in samples:
            samples.append(name)

    if not samples:
        return "_No device names available._"

    split_samples = [_split_by_sep(n, sep) for n in samples]
    n_cols = min(max((len(s) for s in split_samples), default=0), _MAX_SEGMENTS)

    if n_cols == 0:
        return "\n".join(f"- `{n}`" for n in samples)

    # Header: position numbers 1 … n_cols
    header = "| Device name | " + " | ".join(str(i + 1) for i in range(n_cols)) + " |"
    sep_row = "|:---|" + ":---:|" * n_cols
    lines = [header, sep_row]

    for name, parts in zip(samples, split_samples):
        padded = (parts + [""] * n_cols)[:n_cols]
        cells = " | ".join(f"`{p}`" if p else "" for p in padded)
        lines.append(f"| {name} | {cells} |")

    # Footer: detected role per column
    role_labels = [(segments[i] if i < len(segments) else "?") for i in range(n_cols)]
    lines.append("| **Detected role** | " + " | ".join(f"*{r}*" for r in role_labels) + " |")

    return "\n".join(lines)


def _entity_domain_info(entity: Any) -> tuple[str | None, list[str]]:
    info = _ENTITY_DOMAIN_MAP.get(type(entity).__name__)
    return info if info else (None, [])


def _parse_domain_dc(value: str) -> tuple[str, str | None]:
    """Parse 'domain:device_class' string."""
    if ":" in value:
        domain, dc = value.split(":", 1)
        return domain, dc or None
    return value, None


class GrentonOptionsFlow(OptionsFlow):
    """Handle options flow for Grenton integration."""

    # ── Configurable-entity multi-step flow state ─────────────────────────────
    selected_entity_uid: str | None = None
    entity_config: dict[str, Any] | None = None
    current_step_index: int = 0

    # ── Device mapping state (S-01) ───────────────────────────────────────────
    _mapping_device_key: str | None = None

    # ── Suggestion flow state (S-02/S-03/S-04) ───────────────────────────────
    _suggestions: list | None = None
    _template: Any | None = None
    _unknown_segments: list | None = None
    _objects: list | None = None   # cached object list for the current suggestion run

    # ── LED state ─────────────────────────────────────────────────────────────
    _led_device_id: str | None = None

    def __getattr__(self, name: str):
        """Redirect unknown async_step_* calls to configure_entity (multi-step configurable entity flow)."""
        if name.startswith("async_step_"):
            async def _redirect(user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
                return await self.async_step_configure_entity(user_input)
            return _redirect
        raise AttributeError(name)

    # ── Init menu ─────────────────────────────────────────────────────────────

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="init",
            menu_options=[
                "entity_list",
                "add_devices",
                "led_rgb_mode",
                "device_mapping",
                "suggest_mapping",
            ],
        )

    # ── entity_list / add_devices / configure_entity / led steps (unchanged) ──

    async def async_step_entity_list(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entities = self._get_configurable_entities()
        entity_ids = [e.entity_id for e in entities if e.entity_id]
        if not entity_ids:
            return self.async_abort(reason="no_configurable_entities")
        if user_input is not None:
            selected = user_input.get("entity")
            if selected:
                matched = next((e for e in entities if e.entity_id == selected), None)
                if not matched:
                    return self.async_abort(reason="entity_not_found")
                self.selected_entity_uid = matched.unique_id
                return await self.async_step_configure_entity()
        return self.async_show_form(
            step_id="entity_list",
            data_schema=vol.Schema({
                vol.Required("entity"): selector.EntitySelector(
                    selector.EntitySelectorConfig(include_entities=sorted(entity_ids), multiple=False)
                ),
            })
        )

    async def async_step_add_devices(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        from .integration_config import GrentonConfigEntry
        from .mappers.device_from_om import build_device_options

        config_entry: GrentonConfigEntry = self.config_entry  # type: ignore
        all_objects = config_entry.data.get("objects", {})
        clu_names = {c["id"]: (c.get("name") or c.get("ip") or c["id"]) for c in config_entry.data.get("clus", [])}
        if "selected_objects" not in config_entry.options:
            return self.async_abort(reason="all_devices_added")
        current_selected = set(config_entry.options["selected_objects"])
        options = build_device_options(all_objects, clu_names, exclude=current_selected)
        if not options:
            return self.async_abort(reason="all_devices_added")
        errors: dict[str, str] = {}
        if user_input is not None:
            add_all: bool = user_input.get("add_all", False)
            new_keys: list[str] = [o["value"] for o in options] if add_all else user_input.get("devices", [])
            if not new_keys:
                errors["base"] = "select_at_least_one"
            else:
                updated = current_selected | set(new_keys)
                return self.async_create_entry(title="", data={**config_entry.options, "selected_objects": sorted(updated)})
        return self.async_show_form(
            step_id="add_devices",
            data_schema=vol.Schema({
                vol.Optional("add_all", default=False): selector.BooleanSelector(),
                vol.Optional("devices", default=[]): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=options,
                        multiple=True,
                        mode=selector.SelectSelectorMode.LIST,
                    )
                ),
            }),
            errors=errors,
        )

    async def async_step_configure_entity(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        from .domain.entities.configurable import ConfigurableEntity
        from .domain.entities.base import BaseGrentonEntity

        entities = self._get_configurable_entities()
        entity: BaseGrentonEntity | None = next((e for e in entities if e.unique_id == self.selected_entity_uid), None)
        if not entity or not isinstance(entity, ConfigurableEntity):
            return self.async_abort(reason="entity_not_found")
        current_config: dict[str, Any] = getattr(entity, "_config", {})
        if self.entity_config is None:
            self.entity_config = {}
            self.current_step_index = 0
        if user_input is not None:
            self.entity_config.update(user_input)
            self.current_step_index += 1
        schema_instance = entity._get_schema_instance()  # type: ignore[reportPrivateUsage]
        if not schema_instance:
            return self.async_abort(reason="entity_not_configurable")
        steps = getattr(schema_instance, "steps", [])
        if not steps:
            return self.async_abort(reason="entity_not_configurable")
        if self.current_step_index >= len(steps):
            options = await entity.apply_configuration(self.entity_config)
            self.entity_config = None
            self.current_step_index = 0
            return self.async_create_entry(title="", data=options)
        step_def = steps[self.current_step_index]
        result = step_def.builder(current_config, self.entity_config)
        if getattr(result, "complete", False):
            options = await entity.apply_configuration(self.entity_config)
            self.entity_config = None
            self.current_step_index = 0
            return self.async_create_entry(title="", data=options)
        step_id = result.step_id or step_def.step_id
        placeholders: dict[str, Any] = {
            "entity_name": entity.name,
            "step_number": str(self.current_step_index + 1),
            "total_steps": str(len(steps)),
            "custom_description": result.description,
            **result.placeholders,
        }
        return self.async_show_form(step_id=step_id, data_schema=result.schema, description_placeholders=placeholders)

    async def async_step_led_rgb_mode(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        led_devices = self._get_led_devices()
        if not led_devices:
            return self.async_abort(reason="no_led_devices")
        if user_input is not None:
            self._led_device_id = user_input.get("device")
            return await self.async_step_led_rgb_mode_set()
        options = [{"value": dev_id, "label": label} for dev_id, label in led_devices]
        return self.async_show_form(
            step_id="led_rgb_mode",
            data_schema=vol.Schema({vol.Required("device"): selector.SelectSelector(selector.SelectSelectorConfig(options=options, multiple=False))}),
        )

    async def async_step_led_rgb_mode_set(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._led_device_id is None:
            return self.async_abort(reason="no_led_devices")
        if user_input is not None:
            led_mode = dict(self.config_entry.options.get("led_mode", {}))
            led_mode[self._led_device_id] = user_input["mode"]
            self._led_device_id = None
            return self.async_create_entry(title="", data={**self.config_entry.options, "led_mode": led_mode})
        current_mode = self.config_entry.options.get("led_mode", {}).get(self._led_device_id, "colour")
        return self.async_show_form(
            step_id="led_rgb_mode_set",
            data_schema=vol.Schema({vol.Required("mode", default=current_mode): selector.SelectSelector(selector.SelectSelectorConfig(options=["colour", "channels"], multiple=False, translation_key="led_rgb_modes"))}),
        )

    # ── S-01: Manual device → area / device-class assignment ─────────────────

    async def async_step_device_mapping(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        from .integration_config import GrentonConfigEntry

        config_entry: GrentonConfigEntry = self.config_entry  # type: ignore
        current_mappings = config_entry.options.get("device_mappings", {})
        device_options = [
            {"value": self._device_key_for(d), "label": d.name or d.id}
            for d in config_entry.runtime_data.devices
        ]
        if not device_options:
            return self.async_abort(reason="no_devices_to_map")
        if user_input is not None:
            self._mapping_device_key = user_input.get("device")
            return await self.async_step_device_mapping_detail()
        return self.async_show_form(
            step_id="device_mapping",
            data_schema=vol.Schema({vol.Required("device"): selector.SelectSelector(selector.SelectSelectorConfig(options=device_options, multiple=False))}),
        )

    async def async_step_device_mapping_detail(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        from .integration_config import GrentonConfigEntry

        key = self._mapping_device_key
        if not key:
            return self.async_abort(reason="no_devices_to_map")
        config_entry: GrentonConfigEntry = self.config_entry  # type: ignore
        device = next((d for d in config_entry.runtime_data.devices if self._device_key_for(d) == key), None)
        if not device:
            return self.async_abort(reason="no_devices_to_map")

        current_mappings = dict(config_entry.options.get("device_mappings", {}))
        current_mapping = dict(current_mappings.get(key, {}))

        if user_input is not None:
            area_id: str | None = user_input.get("area") or None
            overrides = dict(current_mapping.get("device_class_overrides", {}))
            for entity in device.entities:
                domain, valid_classes = _entity_domain_info(entity)
                if domain and valid_classes:
                    chosen = user_input.get(f"dc_{entity.unique_id}")
                    if chosen and chosen != "__none__":
                        overrides[entity.unique_id] = {"domain": domain, "device_class": chosen}
                    elif f"dc_{entity.unique_id}" in user_input:
                        overrides.pop(entity.unique_id, None)
            current_mapping["area_id"] = area_id
            current_mapping["device_class_overrides"] = overrides
            current_mappings[key] = current_mapping
            await self._apply_device_mapping(key, current_mapping)
            self._mapping_device_key = None
            return self.async_create_entry(title="", data={**config_entry.options, "device_mappings": current_mappings})

        current_overrides = current_mapping.get("device_class_overrides", {})
        current_area = current_mapping.get("area_id") or vol.UNDEFINED
        schema_fields: dict[Any, Any] = {vol.Optional("area", default=current_area): selector.AreaSelector()}
        for entity in device.entities:
            domain, valid_classes = _entity_domain_info(entity)
            if domain and valid_classes:
                current_dc = current_overrides.get(entity.unique_id, {}).get("device_class", "__none__")
                options = [{"value": "__none__", "label": "— (no override)"}] + [
                    {"value": dc, "label": dc.replace("_", " ").title()} for dc in valid_classes
                ]
                schema_fields[vol.Optional(f"dc_{entity.unique_id}", default=current_dc)] = selector.SelectSelector(
                    selector.SelectSelectorConfig(options=options, multiple=False)
                )
        return self.async_show_form(
            step_id="device_mapping_detail",
            data_schema=vol.Schema(schema_fields),
            description_placeholders={"device_name": device.name or device.id},
        )

    # ── S-02/S-03: Suggestion flow entry point ────────────────────────────────

    async def async_step_suggest_mapping(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Run engine and show the template editing step first."""
        from .integration_config import GrentonConfigEntry
        from .semantic.suggestion import detect_template, suggest_devices

        config_entry: GrentonConfigEntry = self.config_entry  # type: ignore
        custom_kw = dict(config_entry.options.get("custom_keyword_mappings", {}))
        mto = dict(config_entry.options.get("module_type_overrides", {}))

        objects = self._build_object_list(config_entry)
        self._objects = objects
        names = [o["name"] for o in objects]
        template = detect_template(names)
        suggestions = suggest_devices(objects, template=template, custom_mappings=custom_kw, module_type_overrides=mto)

        self._template = template
        self._suggestions = suggestions
        self._unknown_segments = None

        return await self._show_suggest_template_form()

    async def _show_suggest_template_form(self) -> ConfigFlowResult:
        """Build and return the suggest_template form with annotated name examples."""
        template = self._template
        sep = getattr(template, "separator", "none") if template else "none"
        segments: list = getattr(template, "segments", []) if template else []
        conf = getattr(template, "confidence", 0.0) if template else 0.0
        is_mixed = getattr(template, "is_mixed", True) if template else True

        mto_saved = dict(self.config_entry.options.get("module_type_overrides", {}))

        schema_fields: dict[Any, Any] = {
            vol.Optional("separator", default=sep): selector.SelectSelector(
                selector.SelectSelectorConfig(options=_SEPARATOR_OPTIONS, multiple=False)
            ),
        }
        for i, role in enumerate(segments[:_MAX_SEGMENTS]):
            schema_fields[vol.Optional(f"seg_{i}", default=role)] = selector.SelectSelector(
                selector.SelectSelectorConfig(options=_SEGMENT_ROLE_OPTIONS, multiple=False)
            )
        for prefix in _OVERRIDABLE_MODULE_TYPES:
            saved = mto_saved.get(prefix)
            default = f"{saved['domain']}:{saved.get('device_class') or ''}" if saved else "__none__"
            schema_fields[vol.Optional(f"mto_{prefix}", default=default)] = selector.SelectSelector(
                selector.SelectSelectorConfig(options=_MODULE_OVERRIDE_OPTIONS, multiple=False)
            )

        objects = self._objects or []
        examples_table = _build_name_examples(objects, sep, segments)
        conf_str = f"{conf:.0%}" if not is_mixed else "n/a (mixed)"

        return self.async_show_form(
            step_id="suggest_template",
            data_schema=vol.Schema(schema_fields),
            description_placeholders={
                "examples": examples_table,
                "total_devices": str(len(objects)),
                "confidence": conf_str,
            },
        )

    async def async_step_suggest_template(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Accept template edits and module type overrides, re-run engine, proceed."""
        from .integration_config import GrentonConfigEntry
        from .semantic.suggestion import NamingTemplate, suggest_devices, collect_unknown_segments

        if user_input is None:
            return await self._show_suggest_template_form()

        config_entry: GrentonConfigEntry = self.config_entry  # type: ignore
        custom_kw = dict(config_entry.options.get("custom_keyword_mappings", {}))

        # Parse module type overrides
        mto: dict[str, dict] = {}
        for prefix in _OVERRIDABLE_MODULE_TYPES:
            val = user_input.get(f"mto_{prefix}", "__none__")
            if val and val != "__none__":
                domain, dc = _parse_domain_dc(val)
                mto[prefix] = {"domain": domain, "device_class": dc}

        # Persist module_type_overrides immediately
        self.hass.config_entries.async_update_entry(
            config_entry, options={**config_entry.options, "module_type_overrides": mto}
        )

        # Build updated template from user edits
        old_template = self._template
        new_sep = user_input.get("separator", getattr(old_template, "separator", "none"))
        old_segments = getattr(old_template, "segments", [])
        new_segments = []
        for i in range(min(len(old_segments), _MAX_SEGMENTS)):
            role = user_input.get(f"seg_{i}", old_segments[i])
            new_segments.append(role)

        old_conf = getattr(old_template, "confidence", 0.0) if old_template else 0.0
        old_mixed = getattr(old_template, "is_mixed", True) if old_template else True
        updated_template = NamingTemplate(
            separator=new_sep,
            segments=new_segments,
            confidence=old_conf,
            is_mixed=(new_sep == "none" and not new_segments),
        )
        self._template = updated_template

        # Re-run suggestions with updated template + module type overrides
        objects = self._objects or self._build_object_list(config_entry)
        self._objects = objects
        suggestions = suggest_devices(objects, template=updated_template, custom_mappings=custom_kw, module_type_overrides=mto)
        self._suggestions = suggestions

        # Collect unknown segments
        unknown = collect_unknown_segments(objects, updated_template, custom_kw)
        self._unknown_segments = unknown

        if unknown:
            return await self._show_custom_keywords_form()
        return await self._show_suggestions_review_form()

    # ── S-04: Custom keyword mapping ──────────────────────────────────────────

    async def _show_custom_keywords_form(self) -> ConfigFlowResult:
        unknown = self._unknown_segments or []
        if not unknown:
            return await self._show_suggestions_review_form()

        schema_fields: dict[Any, Any] = {}
        for seg in unknown[:_MAX_UNKNOWN_KEYWORDS]:
            norm = seg["normalised"]
            orig = seg["keyword"]
            count = seg["count"]
            # AreaSelector: creates new areas inline in the HA frontend
            schema_fields[vol.Optional(f"area_{norm}")] = selector.AreaSelector()
            # Device type selector
            schema_fields[vol.Optional(f"dtype_{norm}")] = selector.SelectSelector(
                selector.SelectSelectorConfig(options=_DEVICE_TYPE_OPTIONS, multiple=False)
            )

        kw_list = ", ".join(
            f'"{s["keyword"]}" ({s["count"]} device{"s" if s["count"] != 1 else ""})'
            for s in unknown[:_MAX_UNKNOWN_KEYWORDS]
        )
        hidden_count = max(0, len(unknown) - _MAX_UNKNOWN_KEYWORDS)

        return self.async_show_form(
            step_id="custom_keywords",
            data_schema=vol.Schema(schema_fields),
            description_placeholders={
                "unknown_count": str(len(unknown)),
                "keyword_list": kw_list,
                "hidden_count": str(hidden_count),
                "total_devices": str(len(self._suggestions or [])),
            },
        )

    async def async_step_custom_keywords(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        from .integration_config import GrentonConfigEntry
        from .semantic.suggestion import suggest_devices

        if user_input is None:
            return await self._show_custom_keywords_form()

        unknown = self._unknown_segments or []
        config_entry: GrentonConfigEntry = self.config_entry  # type: ignore
        custom_kw = dict(config_entry.options.get("custom_keyword_mappings", {}))

        for seg in unknown[:_MAX_UNKNOWN_KEYWORDS]:
            norm = seg["normalised"]
            area_id = user_input.get(f"area_{norm}")
            dtype_val = user_input.get(f"dtype_{norm}")

            if area_id:
                # area_id comes from AreaSelector — it's an existing or newly-created area id
                from homeassistant.helpers import area_registry as ar
                area_reg = ar.async_get(self.hass)
                area = area_reg.async_get_area(area_id)
                area_name = area.name if area else area_id
                custom_kw[norm] = {"role": "area", "area_id": area_id, "area_name": area_name}
            elif dtype_val:
                domain, dc = _parse_domain_dc(dtype_val)
                custom_kw[norm] = {"role": "device_type", "domain": domain, "device_class": dc}

        # Persist custom_keyword_mappings
        mto = config_entry.options.get("module_type_overrides", {})
        self.hass.config_entries.async_update_entry(
            config_entry, options={**config_entry.options, "custom_keyword_mappings": custom_kw, "module_type_overrides": mto}
        )

        # Re-run suggestions with new custom mappings
        objects = self._build_object_list(config_entry)
        mto = config_entry.options.get("module_type_overrides", {})
        suggestions = suggest_devices(objects, template=self._template, custom_mappings=custom_kw, module_type_overrides=mto)
        self._suggestions = suggestions

        return await self._show_suggestions_review_form()

    # ── Suggestions review ────────────────────────────────────────────────────

    async def _show_suggestions_review_form(self) -> ConfigFlowResult:
        suggestions = self._suggestions or []

        has_area = sum(1 for s in suggestions if s.suggested_area)
        has_class = sum(1 for s in suggestions if s.suggested_device_class)
        unrecognised = sum(1 for s in suggestions if s.suggested_area is None)

        # Build a preview list of the first _PREVIEW_COUNT assignments
        _PREVIEW_COUNT = 15
        preview_lines: list[str] = []
        for s in suggestions:
            if s.suggested_area is None and s.suggested_device_class is None:
                continue
            parts: list[str] = []
            if s.suggested_area:
                parts.append(s.suggested_area)
            if s.suggested_device_class:
                parts.append(f"[{s.suggested_domain}/{s.suggested_device_class}]")
            elif s.suggested_domain:
                parts.append(f"[{s.suggested_domain}]")
            preview_lines.append(f"- **{s.name}** → {' '.join(parts)}")
            if len(preview_lines) >= _PREVIEW_COUNT:
                break
        remaining = (has_area + has_class) - len(preview_lines) if has_area + has_class > _PREVIEW_COUNT else 0
        if remaining > 0:
            preview_lines.append(f"- *...and {remaining} more*")
        if not preview_lines:
            preview_lines.append("- *No suggestions — check naming template or module type overrides.*")

        return self.async_show_form(
            step_id="suggestions_review",
            data_schema=vol.Schema({}),
            description_placeholders={
                "area_count": str(has_area),
                "class_count": str(has_class),
                "unrecognised_count": str(unrecognised),
                "total_count": str(len(suggestions)),
                "preview": "\n".join(preview_lines),
            },
        )

    async def async_step_suggestions_review(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        from .integration_config import GrentonConfigEntry

        if user_input is None:
            return await self._show_suggestions_review_form()

        config_entry: GrentonConfigEntry = self.config_entry  # type: ignore
        suggestions = self._suggestions or []
        current_mappings = dict(config_entry.options.get("device_mappings", {}))
        area_cache: dict[str, str] = {}

        for s in suggestions:
            if s.suggested_area is None and s.suggested_device_class is None:
                continue
            entry = dict(current_mappings.get(s.grenton_key, {}))

            if s.suggested_area and "area_id" not in entry:
                area_id = await self._get_or_create_area(s.suggested_area, s.suggested_floor, area_cache)
                entry["area_id"] = area_id

            if s.suggested_device_class and s.suggested_domain:
                overrides = dict(entry.get("device_class_overrides", {}))
                dev = self._find_device_by_key(s.grenton_key)
                if dev:
                    for entity in dev.entities:
                        domain, _ = _entity_domain_info(entity)
                        if domain == s.suggested_domain and entity.unique_id not in overrides:
                            overrides[entity.unique_id] = {
                                "domain": s.suggested_domain,
                                "device_class": s.suggested_device_class,
                            }
                entry["device_class_overrides"] = overrides

            current_mappings[s.grenton_key] = entry

        for key, mapping in current_mappings.items():
            await self._apply_device_mapping(key, mapping)

        self._suggestions = None
        self._template = None
        self._unknown_segments = None

        new_options = {**config_entry.options, "device_mappings": current_mappings}
        return self.async_create_entry(title="", data=new_options)

    # ── Private helpers ───────────────────────────────────────────────────────

    def _device_key_for(self, device: Any) -> str:
        parts = device.id.split("_", 1)
        return f"{parts[0]}::{parts[1]}" if len(parts) == 2 else device.id

    def _find_device_by_key(self, key: str) -> Any | None:
        from .integration_config import GrentonConfigEntry
        config_entry: GrentonConfigEntry = self.config_entry  # type: ignore
        for device in config_entry.runtime_data.devices:
            if self._device_key_for(device) == key:
                return device
        return None

    def _build_object_list(self, config_entry: Any) -> list[dict]:
        all_objects: dict = config_entry.data.get("objects", {})
        selected_set = set(config_entry.options.get("selected_objects", []))
        result = []
        for clu_id, objects in all_objects.items():
            for lua_name, obj_data in objects.items():
                key = f"{clu_id}::{lua_name}"
                if selected_set and key not in selected_set:
                    continue
                type_id = obj_data.get("type_id")
                module_prefix = TYPE_ID_TO_MODULE_PREFIX.get(type_id) if type_id else None
                result.append({
                    "grenton_key": key,
                    "name": obj_data.get("project_name") or lua_name,
                    "module_type": module_prefix,
                })
        return result

    async def _apply_device_mapping(self, key: str, mapping: dict) -> None:
        from homeassistant.helpers import device_registry as dr, entity_registry as er

        dev_id = key.replace("::", "_", 1)
        device_reg = dr.async_get(self.hass)
        entity_reg = er.async_get(self.hass)

        area_id = mapping.get("area_id")
        ha_device = device_reg.async_get_device(identifiers={("grenton", dev_id)})
        if ha_device:
            device_reg.async_update_device(ha_device.id, area_id=area_id or None)

        for unique_id, override in mapping.get("device_class_overrides", {}).items():
            domain = override.get("domain")
            device_class = override.get("device_class") or None
            if not domain:
                continue
            entity_id = entity_reg.async_get_entity_id(domain, "grenton", unique_id)
            if entity_id:
                try:
                    entity_reg.async_update_entity(entity_id, device_class=device_class)
                except Exception:
                    _LOGGER.warning("Could not set device class for %s", entity_id)

    async def _get_or_create_area(self, area_name: str, floor_name: str | None, cache: dict[str, str]) -> str:
        from homeassistant.helpers import area_registry as ar, floor_registry as fr

        if area_name in cache:
            return cache[area_name]

        floor_reg = fr.async_get(self.hass)
        area_reg = ar.async_get(self.hass)

        floor_id: str | None = None
        if floor_name:
            existing = next((f for f in floor_reg.floors.values() if f.name == floor_name), None)
            floor_id = existing.floor_id if existing else floor_reg.async_create(floor_name).floor_id

        existing_area = area_reg.async_get_area_by_name(area_name)
        if existing_area:
            area_id = existing_area.id
            if floor_id and existing_area.floor_id != floor_id:
                area_reg.async_update(area_id, floor_id=floor_id)
        else:
            area_id = area_reg.async_create(area_name, floor_id=floor_id).id

        cache[area_name] = area_id
        return area_id

    def _get_led_devices(self) -> list[tuple[str, str]]:
        from .integration_config import GrentonConfigEntry
        config_entry: GrentonConfigEntry = self.config_entry  # type: ignore
        return [(d.id, f"{d.name or d.id} ({d.type})") for d in config_entry.runtime_data.devices if d.type in ("LED_RGB", "LED_RGBW")]

    def _get_configurable_entities(self) -> list[Any]:
        from .domain.entities.configurable import ConfigurableEntity
        from .integration_config import GrentonConfigEntry
        from .domain.entities.base import BaseGrentonEntity

        config_entry: GrentonConfigEntry = self.config_entry  # type: ignore
        return [e for d in config_entry.runtime_data.devices for e in d.entities if isinstance(e, ConfigurableEntity)]
