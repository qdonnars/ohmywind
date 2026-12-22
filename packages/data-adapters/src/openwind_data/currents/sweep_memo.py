# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The atlases, read once per point for the length of one sweep.

A sweep walks the same route once per departure, so it asks the same few
points for the same hours over and over: 169 departures over 13 points ran the
harmonic prediction of each point 169 times. What an atlas says at a place and
an hour depends on neither the departure nor the weather, so the readers here
predict a point one whole UTC day at a time and answer the following
departures from that day.

They hold atlas values only, never a wave, a wind or a current of the global
model: those keep coming from the upstream on every fetch. They are built for
one sweep and dropped with it (``CompositeMarineAdapter.for_sweep``), so there
is nothing to bound or to expire.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Protocol

import numpy as np

from openwind_data.currents.marc_atlas import AtlasMeta, CellPrediction


class MarcReader(Protocol):
    """What the cascade asks of the harmonic atlases."""

    def covers(self, lat: float, lon: float) -> AtlasMeta | None: ...

    def cell_at(self, lat: float, lon: float) -> CellPrediction | None: ...

    def predict_height_series(
        self, lat: float, lon: float, times: list[datetime]
    ) -> tuple[np.ndarray, str] | None: ...

    def predict_current_series(
        self, lat: float, lon: float, times: list[datetime]
    ) -> tuple[np.ndarray, np.ndarray, str] | None: ...


class ShomReader(Protocol):
    """What the cascade asks of the SHOM C2D points."""

    def covers(self, lat: float, lon: float) -> bool: ...

    def predict_current_series(
        self, lat: float, lon: float, times: list[datetime]
    ) -> tuple[np.ndarray, np.ndarray, str] | None: ...


def _hour_of(t: datetime) -> time:
    return time(t.hour, tzinfo=UTC)


class _DailySeries:
    """A series predictor, memoised per point and per UTC day.

    Wraps a function returning ``(*arrays, label)``, or ``None`` where the
    source has nothing. That ``None`` is a property of the point, not of the
    hours, in every predictor wrapped here. Each hour must be predicted
    independently of the others in the call, which is what makes a day cut
    into slices equal to the slices predicted one by one.
    """

    def __init__(self, predict: Callable[[float, float, list[datetime]], Any]) -> None:
        self._predict = predict
        self._days: dict[tuple[float, float, date], Any] = {}

    def _day(self, lat: float, lon: float, day: date) -> Any:
        key = (lat, lon, day)
        if key not in self._days:
            midnight = datetime.combine(day, time(), tzinfo=UTC)
            hours = [midnight + timedelta(hours=h) for h in range(24)]
            self._days[key] = self._predict(lat, lon, hours)
        return self._days[key]

    def __call__(self, lat: float, lon: float, times: list[datetime]) -> Any:
        slots = [t.astimezone(UTC) for t in times if t.tzinfo is not None]
        if not times or len(slots) < len(times) or any(t.timetz() != _hour_of(t) for t in slots):
            # Forecast steps are whole UTC hours; anything else skips the memo.
            return self._predict(lat, lon, times)
        days = [self._day(lat, lon, t.date()) for t in slots]
        if days[0] is None:
            return None
        *arrays, label = days[0]
        picked = [
            np.array([d[k][t.hour] for d, t in zip(days, slots, strict=True)], dtype=a.dtype)
            for k, a in enumerate(arrays)
        ]
        return (*picked, label)


class SweepMarcReader:
    """A ``MarcReader`` that computes each point's coverage and days once."""

    def __init__(self, source: MarcReader) -> None:
        self._source = source
        self._covers: dict[tuple[float, float], AtlasMeta | None] = {}
        self._cells: dict[tuple[float, float], CellPrediction | None] = {}
        self._heights = _DailySeries(source.predict_height_series)
        self._currents = _DailySeries(source.predict_current_series)

    def covers(self, lat: float, lon: float) -> AtlasMeta | None:
        key = (lat, lon)
        if key not in self._covers:
            self._covers[key] = self._source.covers(lat, lon)
        return self._covers[key]

    def cell_at(self, lat: float, lon: float) -> CellPrediction | None:
        key = (lat, lon)
        if key not in self._cells:
            self._cells[key] = self._source.cell_at(lat, lon)
        return self._cells[key]

    def predict_height_series(
        self, lat: float, lon: float, times: list[datetime]
    ) -> tuple[np.ndarray, str] | None:
        return self._heights(lat, lon, times)

    def predict_current_series(
        self, lat: float, lon: float, times: list[datetime]
    ) -> tuple[np.ndarray, np.ndarray, str] | None:
        return self._currents(lat, lon, times)


class SweepShomReader:
    """A ``ShomReader`` that computes each point's coverage and days once."""

    def __init__(self, source: ShomReader) -> None:
        self._source = source
        self._covers: dict[tuple[float, float], bool] = {}
        self._currents = _DailySeries(source.predict_current_series)

    def covers(self, lat: float, lon: float) -> bool:
        key = (lat, lon)
        if key not in self._covers:
            self._covers[key] = self._source.covers(lat, lon)
        return self._covers[key]

    def predict_current_series(
        self, lat: float, lon: float, times: list[datetime]
    ) -> tuple[np.ndarray, np.ndarray, str] | None:
        return self._currents(lat, lon, times)
