from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import DOMAIN
from .domain.api.omp_parser import OmpProject, OmpCluInfo, parse_omp
from .domain.api.clu_tftp import fetch_om_lua, TftpError
from .domain.api.om_lua_parser import parse_om_lua
from .domain.api.object_manager import (
    GrentonObjectManagerApi,
    GrentonObjectManagerAuthError,
    GrentonObjectManagerConnectionError,
    GrentonObjectManagerDataError,
)
from .domain.encryption import GrentonEncryption
from .options_flow import GrentonOptionsFlow

_LOGGER = logging.getLogger(__name__)

try:
    from homeassistant.components.dhcp import DhcpServiceInfo
except ImportError:
    from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo  # type: ignore[no-redef]

STEP_OMP_SCHEMA = vol.Schema({
    vol.Required("omp_file"): selector.FileSelector(
        selector.FileSelectorConfig(accept=".omp")
    )
})

STEP_OM_API_SCHEMA = vol.Schema({
    vol.Required("om_host"): selector.TextSelector(
        selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT)
    ),
    vol.Required("om_pin"): selector.TextSelector(
        selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
    ),
})


class GrentonConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    _project: OmpProject
    _encryption: GrentonEncryption
    _objects_per_clu: dict[str, dict[str, Any]]
    _clu_names: dict[str, str]

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> GrentonOptionsFlow:
        return GrentonOptionsFlow()

    # ── Entry point ───────────────────────────────────────────────────────────

    async def async_step_user(
        self, _user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id="user",
            menu_options=["omp_upload", "om_api"],
        )

    # ── Path 1: OMP file upload ───────────────────────────────────────────────

    async def async_step_omp_upload(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                omp_bytes = await self.hass.async_add_executor_job(
                    _read_uploaded_file, self.hass, user_input["omp_file"]
                )
                project = parse_omp(omp_bytes)
            except ValueError as e:
                _LOGGER.warning("Invalid .omp file: %s", e)
                errors["base"] = "invalid_omp"
            except Exception as e:
                _LOGGER.exception("Unexpected error parsing .omp: %s", e)
                errors["base"] = "unknown"
            else:
                if not project.clus:
                    errors["base"] = "no_clus"
                else:
                    return await self._proceed_to_selection(project)

        return self.async_show_form(
            step_id="omp_upload",
            data_schema=STEP_OMP_SCHEMA,
            errors=errors,
        )

    # ── Path 2: Object Manager REST API ──────────────────────────────────────

    async def async_step_om_api(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            base_url = _om_host_to_base_url(user_input["om_host"])
            pin = user_input["om_pin"].strip().replace(" ", "")
            try:
                async with GrentonObjectManagerApi(base_url) as api:
                    data = await api.fetch_mobile_interface(pin)
                project = _parse_om_api_response(data)
            except GrentonObjectManagerAuthError:
                errors["om_pin"] = "om_auth_failed"
            except GrentonObjectManagerConnectionError:
                errors["om_host"] = "om_connection_failed"
            except (GrentonObjectManagerDataError, ValueError) as e:
                _LOGGER.warning("OM API data error: %s", e)
                errors["base"] = "om_data_error"
            except Exception as e:
                _LOGGER.exception("Unexpected OM API error: %s", e)
                errors["base"] = "unknown"
            else:
                if not project.clus:
                    errors["base"] = "no_clus"
                else:
                    return await self._proceed_to_selection(project)

        return self.async_show_form(
            step_id="om_api",
            data_schema=STEP_OM_API_SCHEMA,
            errors=errors,
        )

    # ── HA DHCP / background integration discovery → show setup menu ─────────

    async def async_step_dhcp(
        self, discovery_info: DhcpServiceInfo
    ) -> ConfigFlowResult:
        ip = discovery_info.ip
        await self.async_set_unique_id(f"discover:{ip}")
        self._abort_if_unique_id_configured()
        self.context["title_placeholders"] = {"ip": ip}
        return await self.async_step_user()

    async def async_step_integration_discovery(
        self, discovery_info: dict[str, Any]
    ) -> ConfigFlowResult:
        ip = discovery_info.get("ip", "")
        await self.async_set_unique_id(f"discover:{ip}")
        self._abort_if_unique_id_configured()
        self.context["title_placeholders"] = {"ip": ip}
        return await self.async_step_user()

    # ── Shared continuation ───────────────────────────────────────────────────

    async def _proceed_to_selection(self, project: OmpProject) -> ConfigFlowResult:
        unique_id = project.clus[0].serial_number
        await self.async_set_unique_id(unique_id)
        self._abort_if_unique_id_configured()

        self._project = project
        self._encryption = GrentonEncryption(key=project.key, iv=project.iv)
        self._objects_per_clu = await _fetch_objects(project, self._encryption)
        self._clu_names = {c.id: (c.name or c.ip or c.id) for c in project.clus}
        from .grammar_mode import grammar_path
        if await self.hass.async_add_executor_job(grammar_path(self.hass, {}).is_file):
            # Grammar mode (smarthome #31): the naming grammar decides, nothing to select.
            return self._create_entry([f"{c}::{l}" for c, objs in self._objects_per_clu.items() for l in objs])
        return await self.async_step_select_devices()

    async def async_step_select_devices(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        from .mappers.device_from_om import build_device_options

        errors: dict[str, str] = {}
        options = build_device_options(self._objects_per_clu, self._clu_names)

        if not options:
            return self.async_abort(reason="no_devices")

        if user_input is not None:
            selected: list[str] = user_input.get("devices", [])
            if not selected:
                errors["devices"] = "no_devices_selected"
            else:
                return self._create_entry(selected)

        return self.async_show_form(
            step_id="select_devices",
            data_schema=vol.Schema({
                vol.Required("devices"): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=options, multiple=True)
                )
            }),
            description_placeholders={
                "total_devices": str(len(options)),
                "total_clus": str(len(self._objects_per_clu)),
            },
            errors=errors,
        )

    def _create_entry(self, selected_keys: list[str]) -> ConfigFlowResult:
        project = self._project
        title = project.clus[0].name or project.clus[0].ip or "Grenton"
        return self.async_create_entry(
            title=title,
            data={
                "key": project.key,
                "iv": project.iv,
                "clus": [
                    {"id": c.id, "serial_number": c.serial_number,
                     "name": c.name, "ip": c.ip, "port": c.port}
                    for c in project.clus
                ],
                "objects": self._objects_per_clu,
            },
            options={"selected_objects": sorted(selected_keys)},
        )


# ── Module-level helpers ───────────────────────────────────────────────────────

async def _fetch_objects(
    project: OmpProject,
    encryption: GrentonEncryption,
) -> dict[str, dict[str, Any]]:
    objects_per_clu: dict[str, dict[str, Any]] = {}
    for clu in project.clus:
        objects_per_clu[clu.id] = {}
        if not clu.ip:
            continue
        try:
            content = await fetch_om_lua(clu.ip, encryption, clu_port=clu.port)
            om_objects = parse_om_lua(content)
            objects_per_clu[clu.id] = {
                name: {
                    "project_name": obj.project_name,
                    "kind": obj.kind.value,
                    "type_id": obj.type_id,
                    "module": obj.module,
                }
                for name, obj in om_objects.items()
            }
        except TftpError as e:
            _LOGGER.warning("Could not fetch om.lua from CLU %s: %s", clu.id, e)
    return objects_per_clu


def _parse_om_api_response(data: dict[str, Any]) -> OmpProject:
    enc = data.get("encryption", {})
    key = enc.get("key", "")
    iv = enc.get("iv", "")
    if not key or not iv:
        raise ValueError("No encryption keys in OM API response")

    project = OmpProject(key=key, iv=iv)
    for clu_data in data.get("clus", []):
        clu_id = str(clu_data.get("id", ""))
        serial_str = str(clu_data.get("serialNumber", ""))
        try:
            serial_hex = format(int(serial_str), "x")
        except (ValueError, TypeError):
            serial_hex = serial_str
        project.clus.append(OmpCluInfo(
            id=clu_id,
            serial_number=serial_str,
            serial_hex=serial_hex,
            name=str(clu_data.get("name", clu_id)),
            ip=str(clu_data.get("ip", "")),
            port=int(clu_data.get("port", 1234)),
        ))

    if not project.clus:
        raise ValueError("No CLUs in OM API response")
    return project


def _om_host_to_base_url(raw: str) -> str:
    host = raw.strip().rstrip("/")
    if "://" in host:
        host = host.split("://", 1)[1]
    host = host.split("/")[0]
    if ":" not in host:
        host = f"{host}:9998"
    return f"http://{host}"


def _read_uploaded_file(hass: Any, file_id: str) -> bytes:
    from homeassistant.components.file_upload import process_uploaded_file
    with process_uploaded_file(hass, file_id) as file_path:
        return file_path.read_bytes()
