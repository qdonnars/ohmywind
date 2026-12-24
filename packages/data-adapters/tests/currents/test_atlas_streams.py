# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The stream read along the route is the cascade's own, hour for hour."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from openwind_data.adapters.base import (
    ForecastBundle,
    SeaPoint,
    SeaSeries,
    StreamingAdapter,
)
from openwind_data.currents.harmonic import TideClock, Waves, predict
from openwind_data.currents.marc_atlas import MarcAtlasRegistry
from openwind_data.currents.router import CompositeMarineAdapter
from openwind_data.currents.shom_c2d_registry import ShomC2dRegistry
from tests.currents.real_atlas import marc_dir, shom_dir
from tests.currents.test_sweep_memo import _HourlyUpstream
from tests.currents.tidal_truth import OPEN_FIXTURE_DIR, OPEN_FIXTURE_PASSES

START = datetime(2026, 12, 23, 20, tzinfo=UTC)
HOURS = [START + timedelta(hours=h) for h in range(12)]  # across midnight


def _agree(adapter: CompositeMarineAdapter, lat: float, lon: float) -> str | None:
    """Compare the reader with the cascade at one point; return the source."""
    bare = ForecastBundle(
        lat,
        lon,
        HOURS[0],
        HOURS[-1],
        sea=SeaSeries(tuple(SeaPoint(t, None, None, None, None, None) for t in HOURS)),
    )
    cascade = adapter.apply_atlases(bare, lat, lon).sea.points
    place = adapter.streams().point(lat, lon)
    if cascade[0].current_speed_kn is None:
        assert place.source in (None, "unknown")
        return place.source
    assert place.source == cascade[0].current_source
    for p in cascade:
        speed, to = place.at(p.time)
        assert p.current_speed_kn is not None and p.current_direction_to_deg is not None
        assert speed == pytest.approx(p.current_speed_kn, abs=1e-3)
        off = (to - p.current_direction_to_deg + 180) % 360 - 180
        assert abs(off) * speed < 0.05
    return place.source


def test_the_shared_clock_predicts_what_the_predictor_does() -> None:
    constants = {"M2": (1.3, 110.0), "S2": (0.5, 147.0), "La2": (0.02, 80.0), "Mf": (0.01, 5.0)}
    expected = predict(HOURS, {**constants, "NOPE": (9.0, 0.0)})
    assert np.allclose(TideClock(HOURS).predict(Waves.of(constants)), expected, atol=1e-10)


@pytest.mark.parametrize("pass_", OPEN_FIXTURE_PASSES, ids=lambda p: p.key)
def test_the_reader_is_the_cascade_on_an_open_atlas(pass_) -> None:
    marc = MarcAtlasRegistry.from_directory(OPEN_FIXTURE_DIR, withheld=frozenset())
    adapter = CompositeMarineAdapter(_HourlyUpstream(), marc, None)
    assert isinstance(adapter, StreamingAdapter)
    assert _agree(adapter, pass_.lat, pass_.lon) is not None


def test_between_two_hours_the_stream_is_read_as_a_vector() -> None:
    p = OPEN_FIXTURE_PASSES[0]
    marc = MarcAtlasRegistry.from_directory(OPEN_FIXTURE_DIR, withheld=frozenset())
    place = CompositeMarineAdapter(_HourlyUpstream(), marc, None).streams().point(p.lat, p.lon)

    def vector(when: datetime) -> complex:
        speed, to = place.at(when)
        return speed * complex(math.sin(math.radians(to)), math.cos(math.radians(to)))

    late = datetime(2026, 12, 23, 23, tzinfo=UTC)
    middle = (vector(late) + vector(late + timedelta(hours=1))) / 2
    assert abs(vector(late + timedelta(minutes=30)) - middle) < 1e-9


def test_a_documented_zone_is_unknown_and_open_water_is_left_to_the_weather() -> None:
    marc = MarcAtlasRegistry.from_directory(OPEN_FIXTURE_DIR, withheld=frozenset())
    streams = CompositeMarineAdapter(_HourlyUpstream(), marc, None).streams()
    rance = streams.point(48.58, -1.98)
    assert rance.source == "unknown" and not rance.known_from("unknown")
    offshore = streams.point(45.0, -10.0)
    assert offshore.source is None and offshore.known_from("openmeteo_smoc")
    with pytest.raises(ValueError, match="no atlas"):
        offshore.at(START)


@pytest.mark.real_atlas
def test_the_reader_is_the_cascade_on_the_private_atlases() -> None:
    adapter = CompositeMarineAdapter(
        _HourlyUpstream(),
        MarcAtlasRegistry.from_directory(marc_dir()),
        ShomC2dRegistry.from_directory(shom_dir()),
    )
    points = [
        (48.04, -4.76),  # Raz de Sein
        (47.548, -2.918),  # Port-Navalo, SHOM
        (49.73, -2.05),  # Alderney Race
        (48.45, -5.03),  # Fromveur
        (47.66, -2.76),  # Vannes: a height, no current
        (51.30, -3.40),  # Bristol Channel, off MANGA
        (49.38, 1.02),  # Rouen
        (43.10, 5.50),  # Mediterranean
    ]
    sources = [_agree(adapter, *p) for p in points]
    assert sum(s not in (None, "unknown") for s in sources) >= 5
    assert any((s or "").startswith("shom_c2d_") for s in sources)
