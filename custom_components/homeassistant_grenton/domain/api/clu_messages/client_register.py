from __future__ import annotations

from ....state import (
    GrentonCluStateVariableKey,
    GrentonCluStateAttributeKey,
    GrentonValue,
    cast_string_to_grenton_value,
)
from .base import GrentonCluApiRequest, GrentonCluApiResponse, GrentonCluApiNotification


Key = GrentonCluStateVariableKey | GrentonCluStateAttributeKey

# Longest clientRegister request sent as one datagram. A real CLU didn't answer one of 5.5 kB (its
# exact limit isn't known), so a longer list of keys is registered in parts.
MAX_REQUEST_BYTES = 700


def _wire_key(key: Key) -> str:
    if isinstance(key, GrentonCluStateVariableKey):
        return f'"{key.name}"'
    return f"{{{key.object_name},{key.name}}}"


def split_keys(keys: list[Key], limit: int = MAX_REQUEST_BYTES) -> list[list[Key]]:
    """The keys in order, in parts whose requests each fit in `limit` bytes."""
    room = limit - len("req::00000000:SYSTEM:clientRegister(0,0,999,{})")
    parts: list[list[Key]] = []
    used = 0
    for key in keys:
        size = len(_wire_key(key).encode()) + 1
        if not parts or used + size > room:
            parts.append([])
            used = 0
        parts[-1].append(key)
        used += size
    return parts


def report_id(payload: str) -> int | None:
    """The registration a `clientReport:<id>:{...}` belongs to."""
    parts = payload.split(":", 2)
    return int(parts[1]) if len(parts) == 3 and parts[1].isdigit() else None


def _parse_client_report_payload(payload: str) -> list[GrentonValue]:
    """Parse the clientReport payload into GrentonValue list."""
    if not payload.startswith("clientReport:"):
        return []
    
    report_parts = payload.split(":", 2)
    if len(report_parts) != 3:
        return []
    
    data_payload = report_parts[2]
    
    if not (data_payload.startswith("{") and data_payload.endswith("}")):
        return []
    
    content = data_payload[1:-1].strip()
    if not content:
        return []
    
    raw_values = content.split(",")
    return [cast_string_to_grenton_value(value.strip().strip('"')) for value in raw_values]


class GrentonCluApiClientRegisterRequest(GrentonCluApiRequest):
    """Request to register component states for subscription."""
    
    keys: list[GrentonCluStateVariableKey | GrentonCluStateAttributeKey]
    
    def __init__(self, keys: list[GrentonCluStateVariableKey | GrentonCluStateAttributeKey], msg_id: str | None = None,
                 client_id: int = 1):
        """Initialize with state keys to register. The CLU repeats client_id in every report."""
        self.keys = keys
        
        if not keys:
            raise ValueError("Cannot create registration request with no keys")
        
        payload = f'SYSTEM:clientRegister(0,0,{client_id},{{{",".join(map(_wire_key, keys))}}})'
        super().__init__(payload, msg_id)


class GrentonCluApiClientRegisterResponse(GrentonCluApiResponse):
    """Response from client registration with initial values."""
    
    values: list[GrentonValue]
    
    def __init__(self, wire_message: str):
        """Initialize from wire format message and parse values."""
        super().__init__(wire_message)
        self.values = _parse_client_report_payload(self.payload)


class GrentonCluApiClientReportNotification(GrentonCluApiNotification):
    """Notification with subscription report and updated values."""
    
    client_id: int | None
    values: list[GrentonValue]
    
    def __init__(self, wire_message: str):
        """Initialize from wire format message and parse values."""
        super().__init__(wire_message)
        self.client_id = report_id(self.payload)
        self.values = _parse_client_report_payload(self.payload)
