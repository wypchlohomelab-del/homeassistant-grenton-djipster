"""Generic naming engine, with an invented example grammar (smarthome #26, #27)."""
from __future__ import annotations

import pytest

from conftest import FIXTURES, load_pure

N = load_pure("naming.py", "grenton_naming")
G = N.Grammar.load(FIXTURES / "naming_example.yaml")


@pytest.mark.parametrize("name,type_id,domain,device_class", [
    ("Ground_Kitchen_Light_Island", 4, "light", None),
    ("Ground_Hall_Light", 5, "light", None),
    ("Ground_Kitchen_Socket", 4, "switch", "outlet"),
    ("House_Valve_Water", 4, "valve", "water"),
    ("Ground_Hall_Switch_Door_L", 3, "event", "button"),
    ("Ground_Hall_Motion", 3, "binary_sensor", "motion"),
    ("Ground_Kitchen_Blind", 24, "cover", "blind"),
    ("Ground_Kitchen_Thermostat", 18, "climate", None),
    ("Ground_Hall_Presence", 40, "binary_sensor", "occupancy"),
    ("Ground_Kitchen_Pir", 101, "binary_sensor", "motion"),
])
def test_exposed(name, type_id, domain, device_class):
    r = N.classify(name, type_id, G)
    assert r.status == "exposed", r.problems
    assert (r.role.domain, r.role.device_class) == (domain, device_class)


def test_floor_area_and_parts():
    r = N.classify("Ground_Hall_Switch_Door_L", 3, G)
    assert (r.floor, r.room, r.ha_floor, r.ha_area) == ("Ground", "Hall", "Ground floor", "Hall")
    assert (r.function, r.rest) == ("Switch", ("Door", "L"))
    h = N.classify("House_Valve_Water", 4, G)
    assert (h.floor, h.room, h.ha_floor, h.ha_area) == ("House", None, None, None)


def test_hidden_role():
    assert N.classify("Ground_Kitchen_Heat", 4, G).role.hidden


def test_state_role():
    assert N.classify("Ground_Hall_Switch_Door_L", 3, G).role.state     # event + 0/1 binary_sensor
    assert not N.classify("Ground_Hall_Motion_Door", 3, G).role.state


def test_unnamed_and_internal():
    assert N.classify("x330000001_DOUT_07", 4, G).status == "unnamed"
    assert N.classify("Ground_Kitchen_Blind_Timer", 6, G).status == "internal"   # no family
    assert N.classify("ClickWindow", 6, G).status == "violation"


@pytest.mark.parametrize("name,type_id,needle", [
    ("Ground_Kitchen_light", 4, "word rule"),
    ("Ground_Kitchen_Island_Light", 4, "function word"),
    ("Ground_Kitchen_Light", 3, "'Light' is for"),
    ("Garage_Light", 4, "doesn't match any object pattern"),
    ("ground_Kitchen_Light", 4, "write 'Ground'"),
    ("Ground_Garage_Light", 4, "unknown room 'Garage'"),
    ("Upper_Wash_Socket", 4, "write Upper_Laundry"),
])
def test_violations(name, type_id, needle):
    r = N.classify(name, type_id, G)
    assert r.status == "violation"
    assert any(needle in p for p in r.problems), r.problems


def test_features_value_word_last():
    r = N.classify_feature("Upper_Laundry_Socket_Washer_Power", G)
    assert r.status == "exposed" and r.role.device_class == "power" and r.ha_area == "Laundry room"
    assert (r.function, r.rest, r.thing) == ("Power", ("Socket", "Washer"), "Upper_Laundry_Socket_Washer")
    p = N.classify_feature("Ground_Kitchen_Level", G)
    assert p.status == "exposed" and p.thing is None
    assert N.classify_feature("House_Total_Power", G).status == "exposed"


def test_features_internal():
    assert N.classify_feature("clicks", G).status == "internal"
    assert N.classify_feature("Ground_Kitchen_Mode_Blind", G).status == "internal"    # value not last
    assert N.classify_feature("Ground_Garage_Mode", G).status == "internal"           # unknown room
    cred = N.classify_feature("House_Api_Token_Mode", G)
    assert cred.status == "internal" and "credential" in cred.problems[0]


@pytest.mark.parametrize("name,type_id,expected", [
    ("Ground_Kitchen_Light_Island", 4, "Light island"),
    ("Ground_Hall_Switch_Door_L", 3, "Switch door L"),
    ("Ground_Kitchen_Light_OverTable_1", 4, "Light over table 1"),
    ("Ground_Kitchen_Socket_TV", 4, "Socket TV"),
    ("Ground_Kitchen_Blind", 24, "Blind"),
])
def test_device_name_has_no_room(name, type_id, expected):
    assert N.device_name(N.classify(name, type_id, G)) == expected


def test_sensor_part_replaces_the_made_up_rest():
    r = N.classify("Ground_Kitchen_Light_Island", 4, G)
    assert N.device_name(r, "temperature") == "Light temperature"
    assert N.SENSOR_PARTS[41][1:] == ("carbon_dioxide", "ppm")


def test_object_id():
    assert N.object_id("Ground_Kitchen_Light_Island") == "ground_kitchen_light_island"
    assert N.object_id("Ground_Hall_Switch", "battery") == "ground_hall_switch_battery"


def test_grammar_without_patterns_or_functions_is_refused():
    with pytest.raises(ValueError):
        N.Grammar.from_dict({"functions": {"relay": {}}})
    with pytest.raises(ValueError):
        N.Grammar.from_dict({"object_patterns": ["^(?P<function>.+)$"]})
    with pytest.raises(ValueError):
        N.Grammar.from_dict({"object_patterns": ["^(?P<floor>.+)$"], "functions": {"relay": {"X": {"domain": "light"}}}})


def test_engine_has_no_installation_words():
    src = (N.__file__ and open(N.__file__, encoding="utf-8").read())
    for word in ("Parter", "Pietro", "Kuchnia", "Osw", "Gniazda"):
        assert word not in src


def test_gates():
    base = {"object_patterns": ["^(?P<function>.+)$"], "functions": {"relay": {}}}
    assert N.Grammar.from_dict(base).gates == {}
    g = N.Grammar.from_dict({**base, "gates": {"Outside_Gate": {"open": "Gate_Open", "close": "Gate_Close", "state": "Outside_Contact", "closed": 0}}})
    assert g.gates["Outside_Gate"] == N.Gate("Gate_Open", "Gate_Close", "Outside_Contact", 0, None)
    with pytest.raises(TypeError):     # a misspelt or missing key must stop setup, not guess
        N.Grammar.from_dict({**base, "gates": {"Outside_Gate": {"open": "Gate_Open"}}})
