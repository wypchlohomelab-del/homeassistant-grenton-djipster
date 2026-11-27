"""Pure suggestion engine for Grenton device semantic mapping.

All functions here are pure (no HA API calls) and can be unit-tested standalone.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from .normalise import normalise

# Type aliases
SegmentRole = Literal["floor", "room", "type", "index", "unknown"]
Separator = Literal["_", "-", ".", "camel", "none"]
Confidence = Literal["high", "medium", "low", "none"]

# Import keyword tables lazily to avoid circular imports at module load time
def _room_keywords() -> dict[str, str]:
    from ..const import ROOM_KEYWORDS
    return ROOM_KEYWORDS

def _floor_keywords() -> dict[str, str]:
    from ..const import FLOOR_KEYWORDS
    return FLOOR_KEYWORDS

def _device_type_keywords() -> dict[str, tuple[str, str | None]]:
    from ..const import DEVICE_TYPE_KEYWORDS
    return DEVICE_TYPE_KEYWORDS

def _module_type_map() -> dict[str, tuple[str, str | None]]:
    from ..const import MODULE_TYPE_MAP
    return MODULE_TYPE_MAP


@dataclass
class NamingTemplate:
    separator: Separator
    segments: list[SegmentRole]
    confidence: float  # 0.0–1.0
    is_mixed: bool


@dataclass
class SuggestionResult:
    grenton_key: str            # "{clu_id}::{lua_name}"
    name: str
    suggested_area: str | None
    suggested_floor: str | None
    area_confidence: Confidence
    suggested_domain: str | None
    suggested_device_class: str | None
    class_confidence: Confidence
    template_match: bool


def _split_name(name: str, sep: Separator) -> list[str]:
    if sep == "camel":
        parts = re.findall(r"[A-Z][a-z0-9]*|[a-z][a-z0-9]*", name)
        return [p for p in parts if p]
    if sep == "none":
        return [name]
    return [p for p in name.split(sep) if p]


def detect_template(names: list[str]) -> NamingTemplate:
    """Analyse a list of Grenton object names and infer a dominant naming template."""
    if not names:
        return NamingTemplate(separator="none", segments=[], confidence=0.0, is_mixed=True)

    room_kw = _room_keywords()
    floor_kw = _floor_keywords()
    type_kw = _device_type_keywords()

    sep_counts: dict[str, int] = {"_": 0, "-": 0, ".": 0}
    for name in names:
        for sep in sep_counts:
            sep_counts[sep] += name.count(sep)

    total_seps = sum(sep_counts.values())
    dominant_sep: Separator = "none"

    if total_seps > 0:
        best_sep = max(sep_counts, key=lambda s: sep_counts[s])
        if sep_counts[best_sep] / total_seps > 0.6:
            dominant_sep = best_sep  # type: ignore[assignment]
        else:
            camel_count = sum(1 for n in names if re.search(r"[a-z][A-Z]", n))
            if camel_count / len(names) > 0.5:
                dominant_sep = "camel"
            else:
                return NamingTemplate(separator="none", segments=[], confidence=0.0, is_mixed=True)
    else:
        camel_count = sum(1 for n in names if re.search(r"[a-z][A-Z]", n))
        if camel_count / len(names) > 0.5:
            dominant_sep = "camel"
        # else: "none" — single-token names

    split_names = [_split_name(n, dominant_sep) for n in names]
    if not split_names:
        return NamingTemplate(separator=dominant_sep, segments=[], confidence=0.0, is_mixed=False)
    max_len = max((len(s) for s in split_names), default=0)

    segments: list[SegmentRole] = []
    for pos in range(max_len):
        segs_at_pos = [s[pos] for s in split_names if pos < len(s)]
        norm_segs = [normalise(sg) for sg in segs_at_pos]
        n = len(norm_segs)
        if n == 0:
            segments.append("unknown")
            continue

        scores: dict[str, int] = {
            "floor":  sum(1 for s in norm_segs if s in floor_kw),
            "room":   sum(1 for s in norm_segs if s in room_kw),
            "type":   sum(1 for s in norm_segs if s in type_kw),
            "index":  sum(1 for s in norm_segs if s.isdigit()),
        }
        best_role = max(scores, key=lambda r: scores[r])
        if scores[best_role] / n > 0.4:
            segments.append(best_role)  # type: ignore[arg-type]
        else:
            segments.append("unknown")

    # Confidence: fraction of names where every position resolves correctly
    n_matched = 0
    for split in split_names:
        norm = [normalise(sg) for sg in split]
        ok = True
        for i, role in enumerate(segments):
            if i >= len(norm):
                ok = False
                break
            v = norm[i]
            if role == "floor" and v not in floor_kw:
                ok = False; break
            if role == "room" and v not in room_kw and not (v.rstrip("0123456789") in room_kw):
                ok = False; break
            if role == "type" and v not in type_kw:
                ok = False; break
            if role == "index" and not v.isdigit():
                ok = False; break
        if ok:
            n_matched += 1

    confidence = n_matched / len(split_names)
    return NamingTemplate(separator=dominant_sep, segments=segments, confidence=confidence, is_mixed=False)


def _suggest_from_module_type(
    module_type: str | None,
    module_type_overrides: dict[str, dict] | None = None,
) -> tuple[str | None, str | None, Confidence]:
    if not module_type:
        return None, None, "none"
    upper = module_type.upper()
    # User overrides take precedence over built-in table
    if module_type_overrides:
        for prefix, override in module_type_overrides.items():
            if upper.startswith(prefix.upper()):
                return override.get("domain"), override.get("device_class"), "high"
    mmap = _module_type_map()
    for prefix, (domain, dc) in mmap.items():
        if upper.startswith(prefix):
            return domain, dc, "high"
    return None, None, "none"


def _suggest_class_from_name(
    name: str,
    template: NamingTemplate | None,
) -> tuple[str | None, str | None, Confidence]:
    type_kw = _device_type_keywords()

    def _search(parts: list[str], conf: Confidence) -> tuple[str | None, str | None, Confidence]:
        for part in parts:
            norm = normalise(part)
            if norm in type_kw:
                d, dc = type_kw[norm]
                return d, dc, conf
        return None, None, "none"

    if template and not template.is_mixed and template.separator not in ("none",):
        parts = _split_name(name, template.separator)
        type_positions = [i for i, r in enumerate(template.segments) if r == "type"]
        # Check template's type positions first (medium confidence)
        for i in type_positions:
            if i < len(parts):
                norm = normalise(parts[i])
                if norm in type_kw:
                    d, dc = type_kw[norm]
                    return d, dc, "medium"
        # Fallback: anywhere in name (low)
        return _search(parts, "low")
    else:
        parts = re.findall(r"[A-Za-z0-9]+", name)
        return _search(parts, "low")


def _suggest_area_floor(
    name: str,
    template: NamingTemplate | None,
    custom_mappings: dict[str, dict],
) -> tuple[str | None, str | None, Confidence, bool]:
    room_kw = _room_keywords()
    floor_kw = _floor_keywords()

    area: str | None = None
    floor_name: str | None = None
    conf: Confidence = "none"
    template_match = False

    def _lookup_area(norm: str) -> str | None:
        if norm in custom_mappings and custom_mappings[norm].get("role") == "area":
            return custom_mappings[norm].get("area_name")
        if norm in room_kw:
            return room_kw[norm]
        base = norm.rstrip("0123456789")
        suffix = norm[len(base):]
        if base and base in room_kw:
            return f"{room_kw[base]} {suffix}".strip()
        return None

    def _lookup_floor(norm: str) -> str | None:
        if norm in custom_mappings and custom_mappings[norm].get("role") == "floor":
            return custom_mappings[norm].get("floor_name")
        return floor_kw.get(norm)

    if template and not template.is_mixed and template.separator not in ("none",):
        parts = _split_name(name, template.separator)
        norms = [normalise(p) for p in parts]

        for i, role in enumerate(template.segments):
            if i >= len(norms):
                break
            n = norms[i]
            if role == "floor" and not floor_name:
                floor_name = _lookup_floor(n)
                if floor_name:
                    template_match = True
            elif role == "room" and not area:
                area = _lookup_area(n)
                if area:
                    conf = "high"
                    template_match = True

        if not area:
            # Fallback: search all positions
            for n in norms:
                if not area:
                    a = _lookup_area(n)
                    if a:
                        area = a
                        conf = "low"
                if not floor_name:
                    floor_name = _lookup_floor(n)
    else:
        parts = re.findall(r"[A-Za-z0-9]+", name)
        for p in parts:
            n = normalise(p)
            if not area:
                a = _lookup_area(n)
                if a:
                    area = a
                    conf = "low"
            if not floor_name:
                floor_name = _lookup_floor(n)

    return area, floor_name, conf, template_match


def suggest_devices(
    objects: list[dict],
    template: NamingTemplate | None = None,
    custom_mappings: dict[str, dict] | None = None,
    module_type_overrides: dict[str, dict] | None = None,
) -> list[SuggestionResult]:
    """Produce suggestions for a list of Grenton device dicts.

    Each dict must have: grenton_key, name. Optional: module_type.
    custom_mappings keys are already normalised (lowercase ASCII).
    """
    custom_mappings = custom_mappings or {}
    results: list[SuggestionResult] = []

    for obj in objects:
        key = obj["grenton_key"]
        name = obj.get("name") or key
        module_type = obj.get("module_type")

        area, floor_name, area_conf, tmatch = _suggest_area_floor(name, template, custom_mappings)

        mod_domain, mod_dc, mod_conf = _suggest_from_module_type(module_type, module_type_overrides)
        name_domain, name_dc, name_conf = _suggest_class_from_name(name, template)

        if mod_domain and name_domain:
            if mod_domain == name_domain and mod_dc == name_dc:
                final_domain, final_dc, class_conf = mod_domain, mod_dc, "high"
            else:
                # Conflict — module type wins, flag low confidence
                final_domain, final_dc, class_conf = mod_domain, mod_dc, "low"
        elif mod_domain:
            final_domain, final_dc, class_conf = mod_domain, mod_dc, mod_conf
        elif name_domain:
            final_domain, final_dc, class_conf = name_domain, name_dc, name_conf
        else:
            final_domain, final_dc, class_conf = None, None, "none"

        results.append(SuggestionResult(
            grenton_key=key,
            name=name,
            suggested_area=area,
            suggested_floor=floor_name,
            area_confidence=area_conf,
            suggested_domain=final_domain,
            suggested_device_class=final_dc,
            class_confidence=class_conf,
            template_match=tmatch,
        ))

    return results


def collect_unknown_segments(
    objects: list[dict],
    template: NamingTemplate,
    custom_mappings: dict[str, dict],
) -> list[dict]:
    """Return deduplicated unrecognised segments with device counts.

    Each returned dict: {keyword (original casing), normalised, count}.
    Numeric-only segments and segments already in built-in/custom tables are excluded.
    Only segments in 'unknown' template positions are collected.
    """
    from collections import Counter

    room_kw = _room_keywords()
    floor_kw = _floor_keywords()
    type_kw = _device_type_keywords()

    seg_counter: Counter[str] = Counter()
    norm_to_orig: dict[str, str] = {}

    for obj in objects:
        name = obj.get("name") or obj["grenton_key"]
        if template.is_mixed or template.separator == "none":
            parts = re.findall(r"[A-Za-z]+", name)
        else:
            parts = _split_name(name, template.separator)

        for i, part in enumerate(parts):
            norm = normalise(part)
            if norm.isdigit():
                continue
            if norm in room_kw or norm in floor_kw or norm in type_kw:
                continue
            if norm in custom_mappings:
                continue
            # Only collect from "unknown" positions when template has structure
            if not template.is_mixed and template.segments:
                if i < len(template.segments) and template.segments[i] != "unknown":
                    continue
            seg_counter[norm] += 1
            norm_to_orig.setdefault(norm, part)

    return [
        {"keyword": norm_to_orig[n], "normalised": n, "count": c}
        for n, c in seg_counter.most_common()
    ]
