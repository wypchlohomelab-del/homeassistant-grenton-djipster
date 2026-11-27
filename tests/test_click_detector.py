"""Button events from a digital input's 0/1 edges (click_detector.py, smarthome #46)."""
from __future__ import annotations

import pytest

from conftest import load_pure

CD = load_pure("click_detector.py", "grenton_click_detector")


def run(edges, end=10.0):
    """edges: [(time, value)]. Polls like the entity's timer would, then once at `end`."""
    d = CD.ClickDetector()
    out = []
    for t, v in edges:
        if d.deadline is not None and d.deadline < t:
            out += d.poll(d.deadline)
        out += d.feed(v, t)
    out += d.poll(end)
    return [e for e, _ in out], d


def test_first_value_is_no_edge():
    assert run([(0.0, 0)])[0] == []
    assert run([(0.0, 1), (0.3, 0)])[0] == []      # pressed before we looked


def test_click_after_window():
    events, d = run([(0, 0), (1.0, 1), (1.15, 0)])
    assert events == ["click"]
    assert d.stats == {"press": 1, "release": 1, "repeat": 0}


def test_click_waits_for_window():
    d = CD.ClickDetector()
    d.feed(0, 0); d.feed(1, 1.0); assert d.feed(0, 1.1) == []
    assert d.poll(1.3) == []                          # still inside 400 ms
    assert [e for e, _ in d.poll(1.6)] == ["click"]


def test_double_click():
    assert run([(0, 0), (1.0, 1), (1.12, 0), (1.3, 1), (1.42, 0)])[0] == ["double_click"]


def test_second_press_inside_window_released_late_is_not_lost():
    # Second press starts inside the window; its release is reported after the deadline.
    d = CD.ClickDetector()
    d.feed(0, 0); d.feed(1, 1.0); d.feed(0, 1.1); d.feed(1, 1.45)
    assert d.poll(1.55) == []                         # wait for the release
    assert [e for e, _ in d.feed(0, 1.6)] == ["double_click"]


def test_two_clicks_far_apart():
    assert run([(0, 0), (1.0, 1), (1.1, 0), (3.0, 1), (3.1, 0)])[0] == ["click", "click"]


@pytest.mark.parametrize("held,event", [(0.7, "short_press"), (1.99, "short_press"), (2.0, "long_press"), (4.0, "long_press")])
def test_press_lengths(held, event):
    assert run([(0, 0), (1.0, 1), (1.0 + held, 0)])[0] == [event]


def test_click_then_short_press_gives_both():
    assert run([(0, 0), (1.0, 1), (1.1, 0), (1.3, 1), (2.0, 0)])[0] == ["click", "short_press"]


def test_repeats_and_unknown_values_are_ignored():
    events, d = run([(0, 0), (0.5, "0"), (0.7, None), (0.8, ""), (1.0, 1), (1.1, 1.0), (1.2, 0)])
    assert events == ["click"]
    assert d.stats["repeat"] == 2


def test_press_length_reported():
    d = CD.ClickDetector()
    d.feed(0, 0); d.feed(1, 1.0); d.feed(0, 1.25)
    (event, held), = d.poll(2.0)
    assert event == "click" and held == pytest.approx(0.25)
