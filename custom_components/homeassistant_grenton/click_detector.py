"""Turn the 0/1 value of a digital input into button events (smarthome #46, option A).

The CLU reports the input's Value when it changes; HA sees only those edges. This module turns
edges into events, with the same thresholds the Grenton DIN uses for its own events:

- click:        pressed for less than `click_max` (DIN OnClick: < 500 ms)
- double_click: two clicks, the second press starting within `double_window` of the first release
- short_press:  pressed for `click_max` .. `long_min` (DIN OnShortPress: 500-2000 ms)
- long_press:   pressed for `long_min` or more (DIN OnLongPress: >= 2000 ms)

A single click is reported only once the double-click window has passed, so a double click
doesn't also give two clicks. Pure Python with explicit timestamps, so it can be tested without
Home Assistant; the entity calls `poll()` when `deadline` passes.

What it can't do: if the CLU never reports a press (pressed and released between two reports),
there is no edge and no event. `stats` counts what arrived, so that can be measured.
"""
from __future__ import annotations

from dataclasses import dataclass, field

CLICK = "click"
DOUBLE_CLICK = "double_click"
SHORT_PRESS = "short_press"
LONG_PRESS = "long_press"
EVENT_TYPES = [CLICK, DOUBLE_CLICK, SHORT_PRESS, LONG_PRESS]


@dataclass
class Timing:
    click_max: float = 0.5
    long_min: float = 2.0
    double_window: float = 0.4


@dataclass
class ClickDetector:
    timing: Timing = field(default_factory=Timing)
    value: int | None = None              # last value seen
    pressed_at: float | None = None
    pending_click_at: float | None = None  # release time of a click waiting for a second one
    pending_held: float = 0.0
    stats: dict[str, int] = field(default_factory=lambda: {"press": 0, "release": 0, "repeat": 0})

    @property
    def deadline(self) -> float | None:
        """When `poll` must be called to report a waiting single click."""
        if self.pending_click_at is None:
            return None
        return self.pending_click_at + self.timing.double_window

    def feed(self, value, now: float) -> list[tuple[str, float]]:
        """A value from the CLU (0/1, or None/'' when unknown). Returns (event, press length)."""
        try:
            v = None if value in (None, "") else int(float(value))
        except (TypeError, ValueError):
            v = None
        events = self.poll(now)
        if v is None:
            return events
        old, self.value = self.value, v
        if old is None:                    # first value after start: no edge
            if v == 1:
                self.pressed_at = None     # pressed before we looked: unknown length
            return events
        if v == old:
            self.stats["repeat"] += 1      # same value again (re-registration)
            return events
        if v == 1:
            self.stats["press"] += 1
            self.pressed_at = now
            return events
        self.stats["release"] += 1
        if self.pressed_at is None:
            return events
        held, self.pressed_at = now - self.pressed_at, None
        t = self.timing
        if held < t.click_max:
            if self.pending_click_at is not None:
                self.pending_click_at = None
                events.append((DOUBLE_CLICK, held))
            else:
                self.pending_click_at, self.pending_held = now, held
            return events
        events += self._flush()
        events.append((LONG_PRESS if held >= t.long_min else SHORT_PRESS, held))
        return events

    def poll(self, now: float) -> list[tuple[str, float]]:
        """Report a waiting single click once the double-click window has passed, unless a second
        press has started inside it."""
        d = self.deadline
        if d is None or now < d:
            return []
        if self.pressed_at is not None and self.pressed_at <= d:
            return []                      # second press started in time: wait for its release
        return self._flush()

    def _flush(self) -> list[tuple[str, float]]:
        if self.pending_click_at is None:
            return []
        self.pending_click_at = None
        return [(CLICK, self.pending_held)]
