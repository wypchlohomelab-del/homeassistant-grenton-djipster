from dataclasses import dataclass

from .base import BaseGrentonDevice


@dataclass
class GrentonDevicePresence(BaseGrentonDevice):
    """Device for Grenton Presence Detector (PRE) objects."""
