"""Network scanner for Grenton CLUs.

Sends an encrypted checkAlive() Lua eval in a UDP burst to every host in a /24
subnet and collects responses within a time window.  Only CLUs that share the
supplied project AES key will reply with a valid decryptable response.

No management commands (reset, reload, etc.) are used — checkAlive() is a
harmless Lua eval with no side-effects.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import socket
import time

from ..cipher import GrentonCipher
from ..encryption import GrentonEncryption

_LOGGER = logging.getLogger(__name__)

_CLU_PORT = 1234


async def verify_clu_key(
    ip: str,
    encryption: GrentonEncryption,
    clu_port: int = _CLU_PORT,
    timeout: float = 2.0,
) -> bool:
    """Return True if the CLU at *ip* responds to an encrypted checkAlive() probe.

    Used to validate user-supplied key/iv before proceeding with om.lua fetch.
    """
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _verify_sync, ip, encryption, clu_port, timeout)


def _verify_sync(ip: str, encryption: GrentonEncryption, clu_port: int, timeout: float) -> bool:
    cipher = GrentonCipher(encryption)
    msg_id = secrets.token_hex(4)
    encrypted = cipher.encrypt(f"req::{msg_id}:checkAlive()".encode())
    if encrypted is None:
        return False
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.settimeout(timeout)
        sock.sendto(encrypted, (ip, clu_port))
        data, _ = sock.recvfrom(1024)
        decrypted = cipher.decrypt(data)
        return decrypted is not None and decrypted.startswith(b"resp:")
    except socket.timeout:
        return False
    except OSError:
        return False
    finally:
        sock.close()
_SCAN_WINDOW_S = 2.5   # total time to wait for replies after the burst
_RECV_TIMEOUT_S = 0.05  # per-recvfrom timeout; we loop until the window closes


async def scan_subnet(
    subnet_prefix: str,
    encryption: GrentonEncryption,
    clu_port: int = _CLU_PORT,
    timeout: float = _SCAN_WINDOW_S,
) -> list[str]:
    """Scan a /24 subnet for Grenton CLUs using the supplied project key.

    Sends an encrypted ``checkAlive()`` probe to every host in
    ``{subnet_prefix}.1`` – ``{subnet_prefix}.254`` in a burst, then listens
    for encrypted responses until *timeout* seconds have elapsed.

    Args:
        subnet_prefix: First three octets, e.g. ``"192.168.1"``.
        encryption:    Project AES key/iv (base64 strings).
        clu_port:      CLU UDP management port (default 1234).
        timeout:       Seconds to collect responses after the burst.

    Returns:
        Sorted list of IP addresses that replied with a valid Grenton response.
        Returns an empty list when the key is wrong or no CLUs are reachable.
    """
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        None, _scan_sync, subnet_prefix, encryption, clu_port, timeout
    )


def _scan_sync(
    subnet_prefix: str,
    encryption: GrentonEncryption,
    clu_port: int,
    timeout: float,
) -> list[str]:
    """Blocking implementation; runs inside a thread-pool executor."""
    cipher = GrentonCipher(encryption)

    msg_id = secrets.token_hex(4)
    request = f"req::{msg_id}:checkAlive()"
    encrypted = cipher.encrypt(request.encode())
    if encrypted is None:
        _LOGGER.error("CLU scanner: failed to encrypt probe — check key/iv")
        return []

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.settimeout(_RECV_TIMEOUT_S)

        # Burst-send probes to all 254 host addresses
        _LOGGER.debug("CLU scanner: sending probes to %s.1-254 on port %d", subnet_prefix, clu_port)
        for i in range(1, 255):
            try:
                sock.sendto(encrypted, (f"{subnet_prefix}.{i}", clu_port))
            except OSError:
                pass  # unreachable at OS level; skip silently

        # Collect encrypted replies until the scan window expires
        responding: set[str] = set()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                data, addr = sock.recvfrom(1024)
            except socket.timeout:
                continue
            except OSError:
                break
            decrypted = cipher.decrypt(data)
            if decrypted and decrypted.startswith(b"resp:"):
                responding.add(addr[0])
                _LOGGER.debug("CLU scanner: CLU found at %s", addr[0])

        result = sorted(responding)
        _LOGGER.info("CLU scanner: found %d CLU(s) on %s.0/24: %s", len(result), subnet_prefix, result)
        return result
    finally:
        sock.close()
