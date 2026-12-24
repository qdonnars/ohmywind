# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The sweep's atlas memo: same answers as the cascade, far fewer predictions."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import numpy as np
import pytest

from openwind_data.adapters.base import (
    ForecastBundle,
    SeaPoint,
    SeaSeries,
    SweepableAdapter,
    WindPoint,
    WindSeries,
)
from openwind_data.currents.marc_atlas import MarcAtlasRegistry
from openwind_data.currents.router import CompositeMarineAdapter
from openwind_data.currents.shom_c2d_registry import ShomC2dRegistry
from openwind_data.currents.sweep_memo import SweepMarcReader
from openwind_data.routing.geometry import Point
from openwind_data.routing.passage import estimate_passage, estimate_passage_windows
from tests.currents.real_atlas import marc_dir, shom_dir
from tests.currents.tidal_truth import OPEN_FIXTURE_DIR, OPEN_FIXTURE_PASSES

START = datetime(2026, 9, 10, 5, tzinfo=UTC)
MODEL = "meteofrance_arome_france"


class _HourlyUpstream:
    """Weather that changes every hour, so a window served the wrong hour shows."""

    async def fetch(
        self,
        lat: float,
        lon: float,
        start: datetime,
        end: datetime,
        models: list[str] | None = None,
    ) -> ForecastBundle:
        t = start.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        times = []
        while t <= end:
            if t >= start:
                times.append(t)
            t += timedelta(hours=1)
        hour = [(t - START).total_seconds() / 3600 for t in times]
        wind = tuple(
            WindPoint(t, 12 + 4 * float(np.sin(h / 7)), (200 + 3 * h) % 360, None)
            for t, h in zip(times, hour, strict=True)
        )
        sea = tuple(
            SeaPoint(t, 1 + 0.01 * h, 6.0, 260.0, 0.5, 0.8, 0.2, 180.0, 0.0, "openmeteo_smoc")
            for t, h in zip(times, hour, strict=True)
        )
        return ForecastBundle(
            lat,
            lon,
            start,
            end,
            {m: WindSeries(m, wind) for m in models or [MODEL]},
            SeaSeries(sea),
        )


async def _compare(adapter: CompositeMarineAdapter, route: list[Point], hours: int) -> None:
    """The sweep's reports, after checking each against a lone, unmemoised estimate."""
    reports = await estimate_passage_windows(
        route,
        START,
        START + timedelta(hours=hours),
        "cruiser_30ft",
        adapter=adapter,
        model=MODEL,
    )
    assert len(reports) == hours + 1
    for report in reports:
        alone = await estimate_passage(
            route, report.departure_time, "cruiser_30ft", adapter=adapter, model=MODEL
        )
        assert report == alone


def _open_adapter() -> CompositeMarineAdapter:
    marc = MarcAtlasRegistry.from_directory(OPEN_FIXTURE_DIR, withheld=frozenset())
    return CompositeMarineAdapter(_HourlyUpstream(), marc, None)


@pytest.mark.parametrize("pass_", OPEN_FIXTURE_PASSES, ids=lambda p: p.key)
async def test_a_sweep_over_an_atlas_equals_its_departures_one_by_one(pass_) -> None:
    """Three days, so windows straddle midnight UTC, where the memo changes day."""
    route = [
        Point(pass_.lat - 0.01, pass_.lon - 0.01),
        Point(pass_.lat + 0.01, pass_.lon + 0.01),
    ]
    await _compare(_open_adapter(), route, hours=72)


@pytest.mark.real_atlas
@pytest.mark.parametrize(
    "route",
    [
        pytest.param([(48.33, -4.62), (48.31, -4.8), (48.36, -5.0), (48.43, -5.05)], id="iroise"),
        pytest.param(
            [
                (46.14, -1.25),
                (46.2, -1.6),
                (47.2, -3.2),
                (47.7, -4.4),
                (48.03, -4.8),
                (48.3, -4.75),
            ],
            id="la-rochelle-sein",
        ),
        pytest.param([(47.53, -2.93), (47.55, -2.91), (47.58, -2.87)], id="morbihan-shom"),
        pytest.param([(43.28, 5.33), (43.0, 6.05), (42.98, 6.2)], id="mediterranean-no-atlas"),
    ],
)
async def test_a_sweep_over_the_private_atlases_equals_its_departures(route) -> None:
    adapter = CompositeMarineAdapter(
        _HourlyUpstream(),
        MarcAtlasRegistry.from_directory(marc_dir()),
        ShomC2dRegistry.from_directory(shom_dir()),
    )
    await _compare(adapter, [Point(*p) for p in route], hours=48)


async def test_a_sweep_predicts_each_point_once_a_day(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[float, float]] = []
    real = MarcAtlasRegistry.predict_current_series

    def counting(self, lat, lon, times):
        calls.append((lat, lon))
        return real(self, lat, lon, times)

    monkeypatch.setattr(MarcAtlasRegistry, "predict_current_series", counting)
    p = OPEN_FIXTURE_PASSES[0]
    adapter = _open_adapter()
    assert isinstance(adapter, SweepableAdapter)
    await estimate_passage_windows(
        [Point(p.lat - 0.01, p.lon - 0.01), Point(p.lat + 0.01, p.lon + 0.01)],
        START,
        START + timedelta(hours=48),
        "cruiser_30ft",
        adapter=adapter,
        model=MODEL,
    )
    # 49 departures, one sampled point, and the prewarm's horizon: 3 or 4 UTC days.
    assert 0 < len(calls) <= 4


def test_the_memo_keeps_no_weather_between_fetches() -> None:
    """Two forecasts of the same hours: the second one's waves come out, not the first's."""
    p = OPEN_FIXTURE_PASSES[0]
    sweep = _open_adapter().for_sweep()

    def bundle(hs: float) -> ForecastBundle:
        sea = SeaPoint(START, hs, 6.0, 260.0, 0.5, 0.8, 0.2, 180.0, 0.0, "openmeteo_smoc")
        return ForecastBundle(p.lat, p.lon, START, START, {}, SeaSeries((sea,)))

    first = sweep.apply_atlases(bundle(1.0), p.lat, p.lon).sea.points[0]
    second = sweep.apply_atlases(bundle(2.0), p.lat, p.lon).sea.points[0]
    assert (first.wave_height_m, second.wave_height_m) == (1.0, 2.0)
    assert first.current_source != "openmeteo_smoc"
    assert first.current_speed_kn == second.current_speed_kn


@pytest.mark.parametrize(
    "times",
    [
        pytest.param([], id="empty"),
        pytest.param([START + timedelta(minutes=30)], id="half-hour"),
        pytest.param(
            [datetime(2026, 9, 10, 5, tzinfo=timezone(timedelta(hours=5, minutes=30)))],
            id="half-hour-offset",
        ),
        pytest.param(
            [datetime(2026, 9, 11, 1, tzinfo=timezone(timedelta(hours=2)))], id="local-midnight"
        ),
        pytest.param([START + timedelta(hours=h) for h in range(40)], id="two-days"),
    ],
)
def test_the_reader_equals_the_registry_at_any_time(times: list[datetime]) -> None:
    p = OPEN_FIXTURE_PASSES[0]
    marc = MarcAtlasRegistry.from_directory(OPEN_FIXTURE_DIR, withheld=frozenset())
    reader = SweepMarcReader(marc)
    for name in ("predict_height_series", "predict_current_series"):
        got = getattr(reader, name)(p.lat, p.lon, times)
        want = getattr(marc, name)(p.lat, p.lon, times)
        assert (got is None) == (want is None)
        if want is not None:
            assert got[-1] == want[-1]
            for g, w in zip(got[:-1], want[:-1], strict=True):
                assert g.dtype == w.dtype
                np.testing.assert_array_equal(g, w)


def test_a_point_without_data_stays_without_data() -> None:
    reader = SweepMarcReader(MarcAtlasRegistry.from_directory(OPEN_FIXTURE_DIR))
    assert reader.covers(43.0, 6.0) is None
    assert reader.predict_current_series(43.0, 6.0, [START]) is None
    assert reader.predict_current_series(43.0, 6.0, [START]) is None
