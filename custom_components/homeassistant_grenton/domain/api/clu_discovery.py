"""ARP-based Grenton CLU network discovery.

Grenton CLUs use Microchip Technology hardware (OUI 04:91:62) and
GATE modules use Espressif hardware (OUIs 94:3c:c6, a8:48:fa).
We ping the subnet to warm the ARP cache, then filter /proc/net/arp
by those OUIs — zero false positives, no Grenton-protocol knowledge needed.
"""
from __future__ import annotations

import asyncio
import logging

_LOGGER = logging.getLogger(__name__)

GRENTON_OUIS = frozenset({"04:91:62", "94:3c:c6", "a8:48:fa"})
_PING_CONCURRENCY = 64
_PING_TIMEOUT_S = 1.5


async def discover_clus_on_subnets(subnet_prefixes: list[str]) -> list[str]:
    """Ping-sweep subnets to warm the ARP cache, then return IPs with Grenton OUIs."""
    if not subnet_prefixes:
        return []
    await _ping_sweep(subnet_prefixes)
    found = _read_arp_for_grenton()
    _LOGGER.info("Grenton ARP discovery: found %d device(s): %s", len(found), found)
    return found


async def _ping_sweep(subnet_prefixes: list[str]) -> None:
    """Fire ICMP pings to every host on each /24 subnet to populate the ARP cache."""
    sem = asyncio.Semaphore(_PING_CONCURRENCY)

    async def _ping(ip: str) -> None:
        async with sem:
            try:
                proc = await asyncio.create_subprocess_exec(
                    "ping", "-c", "1", "-W", "1", ip,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                await asyncio.wait_for(proc.wait(), timeout=_PING_TIMEOUT_S + 0.5)
            except Exception:
                pass

    tasks = [
        _ping(f"{prefix}.{i}")
        for prefix in subnet_prefixes
        for i in range(1, 255)
    ]
    await asyncio.gather(*tasks)


def _read_arp_for_grenton() -> list[str]:
    """Parse /proc/net/arp and return IPs whose MAC OUI matches a Grenton device."""
    try:
        with open("/proc/net/arp") as f:
            lines = f.readlines()[1:]  # skip header
        found = []
        for line in lines:
            # Columns: IP address, HW type, Flags, HW address, Mask, Device
            parts = line.split()
            if len(parts) < 4:
                continue
            ip = parts[0]
            flags = int(parts[2], 16)
            mac = parts[3].lower()
            # 0x2 = ARP entry complete; skip incomplete/placeholder entries
            if flags & 0x2 and mac != "00:00:00:00:00:00" and mac[:8] in GRENTON_OUIS:
                found.append(ip)
        return sorted(found)
    except Exception as exc:
        _LOGGER.debug("Could not read ARP table: %s", exc)
        return []
