"""One request at a time per CLU: a real CLU loses requests that arrive while it is busy (smarthome #115)."""
from __future__ import annotations

import asyncio
import types

import test_register_parts  # noqa: F401  (sets up the grenton_pkg stand-in)
from grenton_pkg.domain.api import clu as C


class BusyClu:
    """Answers after `work` seconds and loses what arrives meanwhile, like the real one."""

    def __init__(self, work=0.01, lose=()):
        self.work, self.lose, self.busy, self.done, self.lost = work, set(lose), False, [], []

    def sendto(self, data, addr):
        payload = data.decode().split(":", 3)[3]
        if self.busy or payload in self.lose:
            self.lost.append(payload)
            return
        self.busy = True
        asyncio.get_running_loop().call_later(self.work, self._answer, data.decode().split(":", 3)[2], payload)

    def _answer(self, msg_id, payload):
        self.busy = False
        self.done.append(payload)
        self.protocol.datagram_received(f"resp:1.2.3.4:{msg_id}:nil".encode(), ("1.2.3.4", 1234))


def _protocol(clu):
    same = types.SimpleNamespace(encrypt=lambda b: b, decrypt=lambda b: b)
    api = types.SimpleNamespace(clu=types.SimpleNamespace(id="C", name="C", ip="1.2.3.4", port=1234), cipher=same, transport=clu)
    clu.protocol = C.GrentonCluApiProtocol(api)
    return clu.protocol


def _request(n):
    return types.SimpleNamespace(msg_id=f"{n:08x}", raw=f"req::{n:08x}:DOU{n}:set(0,1)")


def test_a_whole_room_at_once_reaches_the_clu():
    async def go():
        clu = BusyClu()
        protocol = _protocol(clu)
        protocol._response_timeout = 0.3
        answers = await asyncio.gather(*(protocol.send_request(_request(n)) for n in range(8)))
        assert clu.lost == [] and None not in answers
        assert clu.done == [f"DOU{n}:set(0,1)" for n in range(8)]      # and in the order they were asked for
        assert protocol._pending == {}
    asyncio.run(go())


def test_a_lost_request_does_not_hold_up_the_rest():
    async def go():
        clu = BusyClu(lose=["DOU0:set(0,1)"])
        protocol = _protocol(clu)
        protocol._turn, protocol._response_timeout = 0.05, 1.0
        first = asyncio.create_task(protocol.send_request(_request(0)))
        await asyncio.sleep(0)
        start = asyncio.get_running_loop().time()
        assert await protocol.send_request(_request(1)) is not None
        assert asyncio.get_running_loop().time() - start < 0.5
        assert await first is None and protocol._pending == {}
    asyncio.run(go())


def test_an_old_command_is_not_sent_late():
    """With the CLU away the queue must not fill up and open a gate when it comes back."""
    async def go():
        clu = BusyClu(lose=[f"DOU{n}:set(0,1)" for n in range(10)])
        protocol = _protocol(clu)
        protocol._turn, protocol._response_timeout, protocol._max_wait = 0.05, 0.05, 0.12
        answers = await asyncio.gather(*(protocol.send_request(_request(n)) for n in range(10)))
        assert answers == [None] * 10 and len(clu.lost) <= 4
    asyncio.run(go())
