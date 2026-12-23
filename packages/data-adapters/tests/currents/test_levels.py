# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The levels of confidence: the examples of the design, and every frontier."""

from __future__ import annotations

import pytest

from openwind_data.currents.levels import (
    LEVELS,
    speed_block,
    speed_error,
    speed_level,
    timing_level,
)


@pytest.mark.parametrize(
    ("place", "ratio", "expected"),
    [
        ("Goulet de Brest", 1.02, {"level": "good", "error_pct": 10}),
        ("Raz de Sein", 0.83, {"level": "good", "error_pct": 20, "under": True}),
        ("Passage du Fromveur", 0.75, {"level": "fair", "error_pct": 30, "under": True}),
        ("Port-Navalo", 0.66, {"level": "fair", "error_pct": 50, "under": True}),
        (
            "Teignouse",
            0.46,
            {"level": "poor", "error_pct": 100, "error_over": True, "under": True},
        ),
        ("Barre d'Étel", 0.02, None),
    ],
)
def test_the_six_examples_of_the_design(place: str, ratio: float, expected: dict | None) -> None:
    assert speed_block(ratio) == expected, place


@pytest.mark.parametrize(
    ("ratio", "level"),
    [
        (0.0, None),
        (0.2499, None),
        (0.25, "poor"),
        (0.59, "poor"),
        (0.6, "fair"),
        (0.7999, "fair"),
        (0.8, "good"),
        (1.0, "good"),
        (4 / 3, "good"),
        (1.34, "fair"),
        # Three times too strong: off by two thirds of what is announced.
        (3.0, "fair"),
        (3.1, "poor"),
    ],
)
def test_every_frontier_of_the_speed(ratio: float, level: str | None) -> None:
    assert speed_level(ratio) == level
    assert (speed_block(ratio) or {}).get("level") == level


def test_the_warning_and_the_poor_level_share_their_frontier() -> None:
    """A pass that warns is never "fair", one that does not is never "poor" by weakness."""
    for hundredths in range(25, 100):
        ratio = hundredths / 100
        assert (speed_level(ratio) == "poor") == (ratio < LEVELS.underestimated_ratio), ratio


@pytest.mark.parametrize(
    ("ratio", "pct", "over"),
    [
        (1.0, 10, False),
        (1 / 1.14, 10, False),
        (1 / 1.15, 20, False),
        (0.5, 100, False),  # exactly 100 %
        (0.499, 100, True),
        (0.25, 100, True),
    ],
)
def test_the_printed_error_is_a_ten_from_10_to_100(ratio: float, pct: int, over: bool) -> None:
    block = speed_block(ratio)
    assert block is not None
    assert block["error_pct"] == pct
    assert block.get("error_over", False) is over


def test_under_is_said_only_of_a_source_that_announces_less() -> None:
    assert (speed_block(0.99) or {})["under"] is True
    for ratio in (1.0, 1.44, 3.5):
        assert "under" not in (speed_block(ratio) or {}), ratio


def test_a_source_that_says_nothing_is_infinitely_wrong() -> None:
    assert speed_error(0.0) == float("inf")


def test_a_stream_announced_the_wrong_way_is_poor_at_best() -> None:
    assert speed_level(0.95, wrong_way_pct=33.0) == "good"
    assert speed_level(0.95, wrong_way_pct=34.0) == "poor"
    assert speed_block(0.95, wrong_way_pct=34.0) == {
        "level": "poor",
        "error_pct": 10,
        "under": True,
    }
    assert speed_level(0.2, wrong_way_pct=34.0) is None


@pytest.mark.parametrize(
    ("late_min", "level"),
    [(0, "good"), (30, "good"), (-30, "good"), (31, "fair"), (-60, "fair"), (61, "poor")],
)
def test_every_frontier_of_the_timing(late_min: float, level: str) -> None:
    assert timing_level(late_min) == level
