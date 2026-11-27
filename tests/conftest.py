"""Offline tests for the pure parts of the integration (no Home Assistant needed).

The integration package's __init__ imports Home Assistant, so pure modules are loaded straight
from their files. Tests that need HA (mappers, entities) are not covered here yet.

Real project files: set GRENTON_OMLUA_DIR to a folder with one subfolder per CLU, each holding
the OM.LUA that Object Manager generates (in the smarthome repo:
`grenton.py generate HEAD:GrentonProject/dev/test.omp --out <dir>`). Several folders can be
given, separated by os.pathsep. They are read in place and never copied into this repo, which is
public: real files carry credentials and household data.
"""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "custom_components" / "homeassistant_grenton"
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def load_pure(rel: str, name: str):
    """Import one module of the integration by path, without the package (and HA)."""
    spec = importlib.util.spec_from_file_location(name, PKG / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="session")
def om_lua_parser():
    return load_pure("domain/api/om_lua_parser.py", "grenton_om_lua_parser")


def real_om_lua_files() -> list[Path]:
    dirs = [d for d in os.environ.get("GRENTON_OMLUA_DIR", "").split(os.pathsep) if d]
    return sorted(p for d in dirs for p in Path(d).glob("*/OM.LUA"))
