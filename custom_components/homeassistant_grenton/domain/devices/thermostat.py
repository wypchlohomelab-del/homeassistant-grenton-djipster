from dataclasses import dataclass

from .base import BaseGrentonDevice


@dataclass
class GrentonDeviceThermostat(BaseGrentonDevice):
    """Device for Grenton Thermostat (THE) objects."""
