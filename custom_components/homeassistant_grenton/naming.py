"""Generic naming engine: Grenton object names -> Home Assistant floor, area, entity type, name.

The integration doesn't know any installation's naming convention. An installation describes
its own in a grammar file (YAML or a dict with the same keys), and this engine applies it:

- `word`: regex every word of a name must match (optional).
- `unnamed`: regex for names Object Manager gave by itself; those objects are never exposed.
- `object_patterns`: regexes tried in order, with named groups `floor`, `room` (optional),
  `function`, `rest` (optional).
- `feature_patterns`: the same for user features, with groups `floor`, `room` (optional),
  `thing` (optional; the object the value belongs to) and `value`.
- `floors`: floor word -> HA floor name, or null for "no floor and no area".
- `rooms`: floor word -> room word -> HA area name. When given, unknown rooms are errors.
- `renamed_rooms`: "<floor>_<room>" -> what to write instead (a hint for checks).
- `functions`: type family -> function word -> role (`domain`, `device_class`, `label`,
  `hidden`, `state`, `inverted_output`). `state: true` on an input shown as an `event` also
  shows its 0/1 value as a binary_sensor on the same device (named by `labels.pressed`).
  `inverted_output: true` on a thermostat: its actuators open at output 0 (normally-open
  valves), so heating is ControlDirection 1 and HA offers no "off" (see thermostat_logic.py). The family of a Grenton type is fixed here (`FAMILY`); objects of types without a
  family (timers, HTTP objects...) are internal: their floor and room are still checked.
- `values`: user feature value word -> role.
- `gates`: relay name -> open and close scripts, the contact with the state, and its value when closed;
  a relay whose function is a cover is shown only if it is listed here.
- `credential_words`: a feature whose name contains one of these is never exposed.
- `labels`: words the integration needs in the house's language, e.g. `temperature`, `co2` for a
  panel's or multisensor's sensors (`SENSOR_PARTS`) and `module` for the name of
  an I/O module's device ("Module 330000001" by default).

A grammar without object patterns or functions is refused (ValueError): it would expose
nothing, and HA would drop every entity.

Pure Python (PyYAML only to read a file), no Home Assistant import: tools outside HA can load
this module directly.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Grenton type id -> family. This is Grenton knowledge, not any installation's convention.
FAMILY: dict[int, str] = {
    4: "relay", 5: "dimmer", 49: "dimmer", 72: "led_cct", 9: "led_rgb", 11: "led_rgb",
    3: "input", 24: "cover", 18: "thermostat", 40: "presence",
    7: "panel", 19: "panel", 21: "panel", 29: "panel", 30: "panel",
    20: "sensor", 22: "sensor", 12: "sensor", 34: "sensor", 36: "sensor", 37: "sensor",
    41: "sensor", 42: "sensor",
    101: "alarm_zone", 100: "alarm_area", 200: "modbus", 201: "modbus_rw",
}


# Sensor type id -> (label key of a grammar's `labels`, HA device class, unit). VOC is an index.
SENSOR_PARTS: dict[int, tuple[str, str | None, str | None]] = {
    20: ("temperature", "temperature", "°C"), 22: ("humidity", "humidity", "%"),
    34: ("pressure", "atmospheric_pressure", "hPa"), 42: ("illuminance", "illuminance", "lx"),
    41: ("co2", "carbon_dioxide", "ppm"), 36: ("voc", None, None), 37: ("sound", None, None),
}


@dataclass(frozen=True)
class Role:
    domain: str                    # HA platform, or "device" for a part of a multi-part device
    device_class: str | None = None
    label: str = ""                # human name of the function, for the HA device name
    hidden: bool = False           # created hidden and not exposed to Assist
    state: bool = False            # inputs shown as events: also a binary_sensor with the 0/1 value
    inverted_output: bool = False  # thermostats: actuators open at output 0


@dataclass
class Gate:
    """How a relay that gives a gate its impulse is operated (`gates` in the grammar)."""
    open: str                      # script that opens it, on the relay's CLU
    close: str                     # script that closes it
    state: str                     # Grenton name of the contact, on any CLU
    closed: int = 1                # the contact's value while the gate is closed
    device_class: str | None = None


@dataclass
class Grammar:
    object_patterns: list[re.Pattern]
    feature_patterns: list[re.Pattern] = field(default_factory=list)
    word: re.Pattern | None = None
    unnamed: re.Pattern | None = None
    floors: dict[str, str | None] = field(default_factory=dict)
    rooms: dict[str, dict[str, str]] | None = None
    renamed_rooms: dict[str, str] = field(default_factory=dict)
    functions: dict[str, dict[str, Role]] = field(default_factory=dict)
    values: dict[str, Role] = field(default_factory=dict)
    credential_words: tuple[str, ...] = ()
    labels: dict[str, str] = field(default_factory=dict)
    gates: dict[str, Gate] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Grammar":
        if not isinstance(d, dict) or not d.get("object_patterns") or not d.get("functions"):
            raise ValueError("a grammar needs object_patterns and functions")
        for p in d["object_patterns"]:
            if "(?P<function>" not in p:
                raise ValueError(f"object pattern without a 'function' group: {p}")
        role = lambda r: Role(r["domain"], r.get("device_class"), r.get("label", ""), bool(r.get("hidden", False)),
                             bool(r.get("state", False)), bool(r.get("inverted_output", False)))
        rx = lambda s: re.compile(s) if s else None
        return cls(
            object_patterns=[re.compile(p) for p in d.get("object_patterns", [])],
            feature_patterns=[re.compile(p) for p in d.get("feature_patterns", [])],
            word=rx(d.get("word")), unnamed=rx(d.get("unnamed")),
            floors=dict(d.get("floors") or {}),
            rooms={f: dict(r or {}) for f, r in d["rooms"].items()} if d.get("rooms") is not None else None,
            renamed_rooms=dict(d.get("renamed_rooms") or {}),
            functions={fam: {w: role(r) for w, r in (words or {}).items()} for fam, words in (d.get("functions") or {}).items()},
            values={w: role(r) for w, r in (d.get("values") or {}).items()},
            credential_words=tuple(w.lower() for w in d.get("credential_words") or ()),
            labels=dict(d.get("labels") or {}),
            gates={n: Gate(**x) for n, x in (d.get("gates") or {}).items()},
        )

    @classmethod
    def load(cls, path: str | Path) -> "Grammar":
        import yaml
        return cls.from_dict(yaml.safe_load(Path(path).read_text(encoding="utf-8")))


@dataclass
class Result:
    name: str
    status: str                    # exposed | internal | unnamed | violation
    role: Role | None = None
    floor: str | None = None       # floor word as written
    room: str | None = None        # room word as written
    ha_floor: str | None = None
    ha_area: str | None = None
    function: str | None = None    # function word (objects) or value word (features)
    rest: tuple[str, ...] = ()     # words after the function word / between room and value
    thing: str | None = None       # features: the object name the value belongs to
    problems: list[str] = field(default_factory=list)


def _place(g: Grammar, m: re.Match, res: Result) -> None:
    """Fill floor/room/area from a pattern match and check them against the grammar."""
    gd = m.groupdict()
    res.floor, res.room = gd.get("floor"), gd.get("room")
    if res.floor is not None:
        if g.floors and res.floor not in g.floors:
            res.problems.append(f"unknown floor {res.floor!r}")
        res.ha_floor = g.floors.get(res.floor)
    if res.room is not None and g.rooms is not None:
        area = g.rooms.get(res.floor or "", {}).get(res.room)
        if area is None:
            fix = g.renamed_rooms.get(f"{res.floor}_{res.room}")
            res.problems.append(f"unknown room {res.room!r} on {res.floor}" + (f": write {fix}" if fix else ""))
        res.ha_area = area


def _words(g: Grammar, name: str, res: Result) -> None:
    if g.word is None:
        return
    bad = [w for w in name.split("_") if not g.word.match(w)]
    if bad:
        res.problems.append("words that don't match the word rule: " + ", ".join(repr(w) for w in bad))


def _no_match(g: Grammar, name: str, res: Result, what: str) -> None:
    first = name.split("_")[0]
    known = [f for f in g.floors if f.lower() == first.lower() and f != first]
    res.problems.append(f"doesn't match any {what} pattern"
                        + (f" (write {known[0]!r}, not {first!r})" if known else ""))


def classify(name: str, type_id: int | None, g: Grammar) -> Result:
    """Classify one Grenton object (not a user feature) by its name and type id."""
    if g.unnamed is not None and g.unnamed.match(name):
        return Result(name, "unnamed")
    res = Result(name, "violation")
    _words(g, name, res)
    m = next((m for p in g.object_patterns if (m := p.match(name))), None)
    if m is None:
        _no_match(g, name, res, "object")
        return res
    _place(g, m, res)
    family = FAMILY.get(type_id)
    if family is None:                       # timers, HTTP objects, ...: internal
        res.status = "violation" if res.problems else "internal"
        return res
    word = m.group("function")
    roles = g.functions.get(family, {})
    role = roles.get(word)
    if role is None:
        hit = next((w for w in roles if w.lower() == word.lower()), None)
        others = sorted(f for f, r in g.functions.items() if word in r)
        hint = (f" (write {hit!r})" if hit else f"; {word!r} is for {', '.join(others)}" if others else "")
        res.problems.append(f"function word for a {family} must be one of {', '.join(roles) or '(none)'}; "
                            f"found {word!r}{hint}")
        return res
    rest = m.groupdict().get("rest")
    res.function, res.role, res.rest = word, role, tuple(rest.split("_")) if rest else ()
    if not res.problems:
        res.status = "exposed"
    return res


def classify_feature(name: str, g: Grammar) -> Result:
    """Classify a user feature: exposed only when it matches a feature pattern with a known value word."""
    res = Result(name, "internal")
    if any(w in name.lower() for w in g.credential_words):
        res.problems.append("contains a credential word: never exposed")
        return res
    probe = Result(name, "violation")
    _words(g, name, probe)
    m = next((m for p in g.feature_patterns if (m := p.match(name))), None)
    if m is not None:
        _place(g, m, probe)
    if probe.problems or m is None or m.group("value") not in g.values:
        res.problems.append(probe.problems[0] if probe.problems else
                            f"doesn't match a feature pattern with a value word last ({', '.join(g.values)})")
        return res
    thing = m.groupdict().get("thing")
    res.status, res.role, res.function = "exposed", g.values[m.group("value")], m.group("value")
    res.floor, res.room, res.ha_floor, res.ha_area = probe.floor, probe.room, probe.ha_floor, probe.ha_area
    res.rest = tuple(thing.split("_")) if thing else ()
    res.thing = name[: -(len(res.function) + 1)] if thing else None
    return res


_CAMEL = re.compile(r"[A-Z]+(?![a-z])|[A-Z][a-z0-9]*|[a-z0-9]+")


def humanize(words: tuple[str, ...] | list[str]) -> str:
    """CamelCase name words -> readable text: ("NadStolem", "1") -> "nad stolem 1".

    Acronyms and single letters keep their case (TV, L)."""
    out: list[str] = []
    for w in words:
        for part in _CAMEL.findall(w) or [w]:
            out.append(part if part.isupper() and (len(part) == 1 or len(part) <= 3) else part.lower())
    return " ".join(out)


def device_name(r: Result, part: str | None = None) -> str:
    """HA device name: the function's label and the rest of the name, never the room.

    Ground_Kitchen_Light_Island -> "Light island" (the label comes from the grammar).
    `part` names one sensor of a panel or multisensor and replaces the rest of the name, which
    Object Manager made up (Ground_Hall_Panel_PANELSENSTEMP_01 -> "Panel temperature")."""
    label = r.role.label if r.role and r.role.label else (r.function or r.name)
    if part is not None:
        return f"{label} {part}"
    rest = humanize(r.rest)
    return f"{label} {rest}" if rest else label


def object_id(name: str, suffix: str | None = None) -> str:
    """entity_id object id: the Grenton name in lower case, plus a suffix for further entities
    of the same device (so two entities of one object never collide)."""
    base = re.sub(r"[^a-z0-9_]", "_", name.lower())
    return f"{base}_{suffix}" if suffix else base
