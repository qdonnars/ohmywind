# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""How far to trust an announced current, in three levels.

Two questions, never mixed. **Speed**: will it push as hard as announced?
**Timing**: will the strongest and the weakest come at the announced hour?

The error on the speed is relative to what the sailor reads, not to the
reference: a source that announces 46 % of the current is off by more than
100 % of its own figure, and saying "54 %" would let 1.8 kt read as 2.8 where
4 run. ``ratio`` is our strongest current divided by the reference, published
(a pass) or measured (a radar, a current meter).

Pure functions, and :data:`LEVELS`, the only place that holds the thresholds:
the engine, the API, the MCP server and the map builder all read it, and no
help text copies a figure from it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Literal

Level = Literal["good", "fair", "poor"]


@dataclass(frozen=True, slots=True)
class Levels:
    """The thresholds. Every bound belongs to the better level."""

    # Error on the speed, |1 / ratio - 1|. 0.25 is a ratio of 0.8, 0.67 one of
    # 0.6 (0.6667): the two frontiers wanted, written on the error.
    speed_good: float = 0.25
    speed_fair: float = 0.67
    # Under this ratio the figure says nothing of the current: "unknown".
    unknown_ratio: float = 0.25
    # Under this one the value stands with a warning. The same frontier as
    # ``speed_fair``, seen from the weak side.
    underestimated_ratio: float = 0.6
    # Strong current announced the wrong way more often than this, percent of
    # the time: the speed is "poor" whatever its error.
    wrong_way_pct: float = 100 / 3
    # Minutes between the announced turn of the stream and the measured one.
    timing_good_min: float = 30
    timing_fair_min: float = 60


LEVELS = Levels()


def is_official(source: str) -> bool:
    """The tables of a hydrographic office: the SHOM's, for now."""
    return source.startswith("shom_c2d_")


def speed_error(ratio: float) -> float:
    """``|1 / ratio - 1|``, infinite for a source that announces nothing."""
    # Rounded far below anything we publish: 1 / 0.8 must not land a hair
    # above the frontier it is meant to sit on.
    return math.inf if ratio <= 0 else round(abs(1.0 / ratio - 1.0), 9)


def speed_level(ratio: float, wrong_way_pct: float | None = None) -> Level | None:
    """The level of a source holding ``ratio`` of the reference, ``None`` for "unknown"."""
    if ratio < LEVELS.unknown_ratio:
        return None
    if wrong_way_pct is not None and wrong_way_pct > LEVELS.wrong_way_pct:
        return "poor"
    error = speed_error(ratio)
    if error <= LEVELS.speed_good:
        return "good"
    return "fair" if error <= LEVELS.speed_fair else "poor"


def speed_block(ratio: float, wrong_way_pct: float | None = None) -> dict[str, Any] | None:
    """The ``speed`` of a confidence block, ``None`` where the current is unknown.

    ``error_pct`` is a multiple of ten, never under 10: a reference is no more
    exact than that. Past 100 % it stays at 100, with ``error_over``. ``under``
    is there, true, when the source announces less than the reference: the side
    of the error a sailor must know, since only that one hides current.
    """
    level = speed_level(ratio, wrong_way_pct)
    if level is None:
        return None
    pct = 100.0 * speed_error(ratio)
    if pct > 100.0:
        block: dict[str, Any] = {"level": level, "error_pct": 100, "error_over": True}
    else:
        block = {"level": level, "error_pct": max(10, 10 * math.floor(pct / 10.0 + 0.5))}
    return {**block, "under": True} if ratio < 1.0 else block


def timing_level(late_min: float) -> Level:
    """The level of a source that turns ``late_min`` minutes late (+) or early (-)."""
    off = abs(late_min)
    if off <= LEVELS.timing_good_min:
        return "good"
    return "fair" if off <= LEVELS.timing_fair_min else "poor"
