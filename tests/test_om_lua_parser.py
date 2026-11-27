"""om.lua parser: synthetic fixture plus invariants on real project files (GRENTON_OMLUA_DIR).

Known gaps are strict xfails tagged with their smarthome Forgejo story, so a fix shows up as
XPASS and the marker has to go.
"""
from __future__ import annotations

import re

import pytest

from conftest import FIXTURES, real_om_lua_files

NAME_LINE = re.compile(r"--\s*NAME_(CLU|PERIPHERY|IO)\s+([^=\s]+)=(\S+)")
OBJECT_DEF = re.compile(r"^\s*(\w+)\s*=\s*OBJECT:new\((\d+)", re.M)
GATE_DEF = re.compile(r"^\s*(\w+)\s*=\s*GATE:new\((\d+)", re.M)
FEATURE_DEF = re.compile(r'^_type\["([^"]+)"\]', re.M)

SYNTHETIC = (FIXTURES / "synthetic_om.lua").read_text(encoding="utf-8")
REAL = real_om_lua_files()


def _read(path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


# --- synthetic fixture ------------------------------------------------------------------------

def test_every_name_line_becomes_an_object(om_lua_parser):
    objs = om_lua_parser.parse_om_lua(SYNTHETIC)
    assert {m.group(3): m.group(2) for m in NAME_LINE.finditer(SYNTHETIC)} == \
        {k: o.project_name for k, o in objs.items()}


def test_kinds(om_lua_parser):
    objs = om_lua_parser.parse_om_lua(SYNTHETIC)
    assert objs["CLU100001"].kind.value == "CLU"
    assert objs["THE1001"].kind.value == "PERIPHERY"
    assert objs["DOU2001"].kind.value == "IO"


def test_io_type_ids_including_indented_definitions(om_lua_parser):
    objs = om_lua_parser.parse_om_lua(SYNTHETIC)
    assert (objs["DOU2001"].type_id, objs["DIN2003"].type_id, objs["LED2004"].type_id,
            objs["LED2005"].type_id, objs["ROL2006"].type_id) == (4, 3, 49, 72, 24)


def test_io_module_serials(om_lua_parser):
    objs = om_lua_parser.parse_om_lua(SYNTHETIC)
    assert (objs["DOU2001"].module, objs["LED2004"].module, objs["THE1001"].module) == ("330000001", "281000001", None)


def test_virtual_object_type_ids(om_lua_parser):
    objs = om_lua_parser.parse_om_lua(SYNTHETIC)
    assert (objs["THE1001"].type_id, objs["PRE1002"].type_id, objs["TIM1003"].type_id) == (18, 40, 6)


@pytest.mark.xfail(strict=True, reason="GATE:new objects lose their type id (smarthome #50)")
def test_gate_object_type_ids(om_lua_parser):
    objs = om_lua_parser.parse_om_lua(SYNTHETIC)
    assert (objs["SAT3001"].type_id, objs["MOD3002"].type_id) == (101, 200)


@pytest.mark.xfail(strict=True, reason="user features are not parsed (smarthome #51)")
def test_user_features_are_parsed(om_lua_parser):
    objs = om_lua_parser.parse_om_lua(SYNTHETIC)
    names = {o.project_name for o in objs.values()}
    assert {"Outside_Tank_Level", "Ground_Living_Blind_Mode", "clicks"} <= names


# --- real project files -----------------------------------------------------------------------

real = pytest.mark.skipif(not REAL, reason="set GRENTON_OMLUA_DIR to run against real projects")
ids = [f"{p.parent.parent.name}/{p.parent.name}" for p in REAL]


@real
@pytest.mark.parametrize("path", REAL, ids=ids)
def test_real_every_name_line_parsed(om_lua_parser, path):
    text = _read(path)
    objs = om_lua_parser.parse_om_lua(text)
    expected = {m.group(3) for m in NAME_LINE.finditer(text)}
    assert expected == set(objs)


@real
@pytest.mark.parametrize("path", REAL, ids=ids)
def test_real_object_definitions_have_type_ids(om_lua_parser, path):
    text = _read(path)
    objs = om_lua_parser.parse_om_lua(text)
    defined = {m.group(1): int(m.group(2)) for m in OBJECT_DEF.finditer(text)}
    named = {k: o for k, o in objs.items() if k in defined}
    if not named:
        pytest.skip("no named OBJECT:new objects in this file (a GATE)")
    assert {k: o.type_id for k, o in named.items()} == {k: defined[k] for k in named}


@real
@pytest.mark.parametrize("path", REAL, ids=ids)
def test_real_gate_objects_have_type_ids(om_lua_parser, path):
    text = _read(path)
    defined = {m.group(1): int(m.group(2)) for m in GATE_DEF.finditer(text)}
    if not defined:
        pytest.skip("no GATE:new objects in this file")
    objs = om_lua_parser.parse_om_lua(text)
    missing = [k for k in defined if k in objs and objs[k].type_id != defined[k]]
    if missing:
        pytest.xfail(f"{len(missing)} GATE objects without type id (smarthome #50)")


@real
@pytest.mark.parametrize("path", REAL, ids=ids)
def test_real_user_features_parsed(om_lua_parser, path):
    text = _read(path)
    features = set(FEATURE_DEF.findall(text))
    if not features:
        pytest.skip("no user features in this file")
    names = {o.project_name for o in om_lua_parser.parse_om_lua(text).values()}
    if not features <= names:
        pytest.xfail(f"{len(features - names)} user features not parsed (smarthome #51)")
