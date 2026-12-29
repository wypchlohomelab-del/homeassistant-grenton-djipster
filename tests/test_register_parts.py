"""clientRegister in parts: one datagram each, and every report back to its own keys."""
from __future__ import annotations

import asyncio
import importlib
import re
import sys
import types

from conftest import PKG

# The package's __init__ imports Home Assistant, so stand in an empty one with the same path.
_pkg = types.ModuleType("grenton_pkg")
_pkg.__path__ = [str(PKG)]
sys.modules.setdefault("grenton_pkg", _pkg)
_dom = types.ModuleType("grenton_pkg.domain")
_dom.__path__ = [str(PKG / "domain")]
sys.modules.setdefault("grenton_pkg.domain", _dom)
_api = types.ModuleType("grenton_pkg.domain.api")
_api.__path__ = [str(PKG / "domain" / "api")]
sys.modules.setdefault("grenton_pkg.domain.api", _api)

S = importlib.import_module("grenton_pkg.state")
M = importlib.import_module("grenton_pkg.domain.api.clu_messages.client_register")


def _keys(n):
    return [S.GrentonCluStateAttributeKey(f"DOU{i:04d}", str(i % 9)) for i in range(n)] + [S.GrentonCluStateVariableKey("Flag_Ż")]


def test_parts_fit_and_keep_every_key_in_order():
    keys = _keys(400)
    parts = M.split_keys(keys)
    assert [k for p in parts for k in p] == keys and len(parts) > 1
    for i, p in enumerate(parts, 1):
        assert len(M.GrentonCluApiClientRegisterRequest(p, client_id=i).raw.encode()) <= M.MAX_REQUEST_BYTES


def test_few_keys_stay_one_request():
    assert len(M.split_keys(_keys(36))) == 1
    assert M.split_keys([]) == []


def _api_with(answer):
    clu = importlib.import_module("grenton_pkg.domain.api.clu")
    api = object.__new__(clu.GrentonCluApi)
    api.clu, api._parts = types.SimpleNamespace(id="CLU1", name="CLU"), {}

    class Protocol:
        async def send_request(self, request):
            return answer(request)
    api.protocol = Protocol()
    return api


def _value(key):
    return int(key.object_name[3:]) if isinstance(key, S.GrentonCluStateAttributeKey) else 7


def test_values_and_reports_go_to_their_own_keys():
    keys, state = _keys(400), S.GrentonCluState()

    def answer(request):
        cid = re.search(r"clientRegister\(0,0,(\d+),", request.raw)[1]
        return None if cid == "2" else f"resp:1.2.3.4:{request.msg_id}:clientReport:{cid}:{{{','.join(str(_value(k)) for k in request.keys)}}}"

    api = _api_with(answer)
    got = asyncio.run(api.register_component_states(keys))
    missing = set(api._parts[2])
    assert got == {k: _value(k) for k in keys if k not in missing}  # a silent part doesn't shift the rest

    for k in keys:
        state.add_attribute(k.object_name, k.name) if isinstance(k, S.GrentonCluStateAttributeKey) else state.add_variable(k.name)
    state.update_state(got)
    part = api._parts[3]
    push = M.GrentonCluApiClientReportNotification(f"resp:1.2.3.4:00000000:clientReport:3:{{{','.join(['99'] * len(part))}}}")
    state.update_state(api.report_values(push))
    assert {k for k in keys if (state.get_attribute(k) if isinstance(k, S.GrentonCluStateAttributeKey) else state.get_variable(k)) == 99} >= set(part)
    assert state.get_attribute(api._parts[1][0]) == _value(api._parts[1][0])
