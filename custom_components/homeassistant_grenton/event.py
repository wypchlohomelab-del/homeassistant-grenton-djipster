import logging

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import GrentonConfigEntry

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: GrentonConfigEntry,
    async_add_entities: AddEntitiesCallback,
):
    entities: list[EventEntity] = [
        entity
        for device in config_entry.runtime_data.devices
        for entity in device.entities
        if isinstance(entity, EventEntity)
    ]
    async_add_entities(entities)
