# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Tide + general circulation + wave drift, wherever a current is served."""

from __future__ import annotations

import json
import math
import os
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from openwind_data.adapters.base import (
    GLOBAL_CURRENT_SOURCE,
    ForecastBundle,
    SeaPoint,
    SeaSeries,
)
from openwind_data.currents import surface
from openwind_data.currents.marc_atlas import MarcAtlasRegistry
from openwind_data.currents.router import CompositeMarineAdapter
from openwind_data.currents.surface import (
    GENERAL_WEIGHT,
    WAVES_WEIGHT,
    GlobalParts,
    ShoreGrid,
    WeightGrid,
    shipped_weights,
)
from tests.currents.test_sweep_memo import _HourlyUpstream
from tests.currents.tidal_truth import OPEN_FIXTURE_DIR, OPEN_FIXTURE_PASSES

START = datetime(2026, 12, 23, 0, tzinfo=UTC)
DAYS = 3
HOURS = [START + timedelta(hours=h) for h in range(24)]
# The parts every cell of the test file holds, in knots: east, north.
TIDE, GENERAL, WAVES = (1.0, 0.0), (0.0, 0.5), (0.2, 0.0)


def write_parts(root: Path, *, land: tuple[float, float] | None = None, scale: float = 1.0) -> Path:
    """A file over 40-62 N, 15 W-10 E, the same water everywhere.

    ``land``: every cell east of that longitude, south of that latitude, is dry.
    """
    root.mkdir(parents=True, exist_ok=True)
    lats, lons = np.arange(40, 62.01, 0.25), np.arange(-15, 10.01, 0.25)
    wet = np.ones((len(lats), len(lons)), bool)
    if land is not None:
        wet[np.ix_(lats < land[0], lons > land[1])] = False
    rows = np.full(wet.shape, -1, np.int32)
    rows[wet] = np.arange(wet.sum())
    hours = DAYS * 24 + 1
    units = scale / surface.KT_PER_UNIT
    tide = np.empty((wet.sum(), hours, 2), np.int16)
    tide[:] = np.rint(np.array(TIDE) * units)
    slow = np.empty((wet.sum(), DAYS * 8 + 1, 4), np.int16)
    slow[:] = np.rint(np.array([*GENERAL, *WAVES]) * units)
    for name, array in (("rows", rows), ("tide", tide), ("slow", slow)):
        np.save(root / f"{name}.npy", array)
    meta = {
        "version": 1,
        "run": f"scale {scale:g}",
        "lat0": 40.0,
        "lon0": -15.0,
        "step_deg": 0.25,
        "start_unix": int(START.timestamp()),
        "tide_step_h": 1,
        "slow_step_h": 3,
        "last_h": DAYS * 24,
    }
    (root / "meta.json").write_text(json.dumps(meta))
    return root


def bare(lat: float, lon: float, times: list[datetime] = HOURS) -> ForecastBundle:
    points = tuple(SeaPoint(t, None, None, None, None, None) for t in times)
    return ForecastBundle(lat, lon, times[0], times[-1], sea=SeaSeries(points))


# The tide of an atlas under which the parts are added.
ATLAS = np.full(len(HOURS), 1.5), np.zeros(len(HOURS))


def vector(p: SeaPoint) -> tuple[float, float]:
    assert p.current_speed_kn is not None and p.current_direction_to_deg is not None
    to = math.radians(p.current_direction_to_deg)
    return p.current_speed_kn * math.sin(to), p.current_speed_kn * math.cos(to)


@pytest.fixture(autouse=True)
def the_same_weights_everywhere(request, monkeypatch) -> None:
    """The sum is tested on round figures; the map it uses, on its own."""
    if "shipped" not in request.keywords:
        flat = WeightGrid(np.empty((1, 1)), np.empty((1, 1)), 0.0, 0.0, 1.0)
        monkeypatch.setattr(surface, "shipped_weights", lambda: flat)


@pytest.fixture
def parts(tmp_path: Path) -> GlobalParts:
    return GlobalParts(write_parts(tmp_path / "parts"))


@pytest.fixture
def marc() -> MarcAtlasRegistry:
    return MarcAtlasRegistry.from_directory(OPEN_FIXTURE_DIR, withheld=frozenset())


def test_offshore_every_part_has_its_weight(parts: GlobalParts) -> None:
    weights = parts.weights_at(50.1, -8.1, atlas=True)
    assert weights is not None
    assert (weights.tide, weights.general, weights.waves) == (1.0, GENERAL_WEIGHT, WAVES_WEIGHT)
    total = parts.total(50.1, -8.1, HOURS)
    assert total is not None
    assert np.allclose(total[0], TIDE[0] + WAVES_WEIGHT * WAVES[0], atol=2e-3)
    assert np.allclose(total[1], GENERAL_WEIGHT * GENERAL[1], atol=2e-3)


@pytest.mark.shipped
def test_the_weights_change_from_place_to_place_without_a_step(parts: GlobalParts) -> None:
    west_of_ireland, balearic = (shipped_weights().at(*p) for p in ((52.0, -12.0), (39.5, 2.0)))
    # Next to the regional model of the Mediterranean the waves add nothing.
    assert balearic[0] > 0.6 and balearic[1] < 0.1
    assert west_of_ireland[0] > 0.6 and west_of_ireland[1] > 0.7
    # Two points 5 km apart anywhere: no jump a sailor would see on the map.
    grid = shipped_weights()
    for lat in np.arange(27.0, 65.9, 0.5):
        line = np.array([grid.at(float(lat), float(lon)) for lon in np.arange(-32, 42, 0.05)])
        assert line.min() >= 0 and line.max() <= 1
        step = np.abs(np.diff(line, axis=0)).max(1)
        # Loose by the coasts and where the general current changes model,
        # smooth in the open ocean.
        assert step[: (32 - 14) * 20].max() < 0.02
        assert step.max() < 0.08
    # Far from every buoy, and off the map: the default.
    assert grid.at(43.0, 34.0) == pytest.approx((GENERAL_WEIGHT, WAVES_WEIGHT), abs=0.05)
    assert grid.at(10.0, 60.0) == (GENERAL_WEIGHT, WAVES_WEIGHT)
    # The tide is whole wherever the map goes, and the point serves its weights.
    served = parts.weights_at(52.0, -12.0, atlas=True)
    assert served is not None
    assert (served.tide, served.general, served.waves) == pytest.approx((1.0, *west_of_ireland))


def test_the_general_current_fades_out_towards_an_open_coast(tmp_path: Path) -> None:
    """A straight north-south shore at 4 W: the distance grows westward."""
    km = np.clip((-4.0 - np.arange(-6, -2, 0.02)) * 74, 0, 10)
    grid = np.tile(np.rint(km * 10), (100, 1)).astype(np.uint8)
    shore = ShoreGrid(grid, np.full_like(grid, 50), 47.0, -6.0, 0.02)
    parts = GlobalParts(write_parts(tmp_path / "p"), shore)
    seen = [parts.weights_at(48.0, -4.0 - d / 74, atlas=True) for d in (0, 1.5, 3, 20)]
    general = [w.general for w in seen if w is not None]
    assert general == pytest.approx([0, 0.3, 0.6, 0.6], abs=0.05)
    # The waves carry the surface up to an open beach.
    assert all(w is not None and w.waves == WAVES_WEIGHT for w in seen)


def test_in_enclosed_water_only_the_tide_counts(parts: GlobalParts) -> None:
    for lat, lon in ((48.335, -4.45), (47.58, -2.85), (50.75, -1.4)):  # Brest, Morbihan, Solent
        weights = parts.weights_at(lat, lon, atlas=True)
        assert weights is not None
        assert (weights.general, weights.waves) == (0.0, 0.0)
    goulet, iroise = (
        parts.weights_at(48.337, -4.56, atlas=True),
        parts.weights_at(48.3, -4.95, atlas=True),
    )
    assert goulet is not None and iroise is not None
    assert goulet.general < 0.05 and iroise.waves == WAVES_WEIGHT


def test_where_only_the_model_speaks_a_strait_keeps_its_current(parts: GlobalParts) -> None:
    """The Oresund: hardly a tide. Left alone, it set the wrong way half the time."""
    lat, lon = 48.335, -4.45  # as narrow, within the test file
    weights = parts.weights_at(lat, lon, atlas=False)
    assert weights is not None and (weights.general, weights.waves) == (1.0, 1.0)
    total = parts.total(lat, lon, HOURS)
    assert total is not None
    assert (total[0][0], total[1][0]) == pytest.approx(
        [sum(c) for c in zip(TIDE, GENERAL, WAVES, strict=True)], abs=2e-3
    )
    # Open water keeps the weights of the buoys, up to the shore.
    offshore = parts.weights_at(50.1, -8.1, atlas=False)
    assert offshore == parts.weights_at(50.1, -8.1, atlas=True)


def test_the_land_cells_of_the_model_count_for_nothing(tmp_path: Path) -> None:
    everywhere_open = ShoreGrid(np.zeros((2, 2)), np.zeros((2, 2)), 0.0, 0.0, 0.02)
    parts = GlobalParts(write_parts(tmp_path / "p", land=(45.0, 0.0)), everywhere_open)
    # Halfway between a wet and a dry column: half the weight, no invented cell.
    weights = parts.weights_at(43.0, 0.125, atlas=True)
    assert weights is not None
    assert weights.general == pytest.approx(GENERAL_WEIGHT / 2)
    added = parts.added(43.0, 0.125, HOURS, ATLAS)
    assert added is not None
    assert np.allclose(added[1], GENERAL_WEIGHT / 2 * GENERAL[1], atol=2e-3)
    # The tide is not diluted with the land around it.
    total = parts.total(43.0, 0.125, HOURS)
    assert total is not None and total[0][0] > TIDE[0]
    # Inland the model sees no water at all: nothing to say.
    assert not parts.sees(43.0, 5.1)
    assert parts.total(43.0, 5.1, HOURS) is None


def test_outside_its_area_or_its_days_nothing_is_added(parts: GlobalParts) -> None:
    assert parts.weights_at(20.0, -30.0, atlas=True) is None
    late = [START + timedelta(days=DAYS, hours=h) for h in (-24, -12, 1)]
    still = np.zeros(len(late)), np.zeros(len(late))
    added, total = parts.added(50.0, -8.0, late, still), parts.total(50.0, -8.0, late)
    assert added is not None and total is not None
    # The last day fades: no hour at which a knot of current vanishes.
    assert added[1][1] == pytest.approx(added[1][0] / 2) and added[1][2] == 0
    assert list(np.isnan(total[0])) == [False, False, True]


def test_the_model_of_the_general_current_is_named_cell_by_cell(tmp_path: Path) -> None:
    root = write_parts(tmp_path / "parts")
    assert GlobalParts(root).weights_at(50.1, -8.1, atlas=True).general_source == "smoc"
    rows = np.load(root / "rows.npy")
    source = np.zeros(rows.max() + 1, np.uint8)
    source[rows[:, 40:]] = 1  # east of 5 W
    np.save(root / "source.npy", source)
    meta = json.loads((root / "meta.json").read_text()) | {"regional": ["cmems_med"]}
    (root / "meta.json").write_text(json.dumps(meta))
    parts = GlobalParts(root)
    assert parts.weights_at(50.1, -8.1, atlas=True).general_source == "smoc"
    assert parts.weights_at(50.1, 2.1, atlas=True).general_source == "cmems_med"
    assert parts.weights_at(50.1, 2.1, atlas=True).as_json()["general_source"] == "cmems_med"
    # The regional current is whole less the global tide (1 kt). Under an atlas
    # that says 1.5, the half knot between them is a tide, not a circulation.
    atlantic, north_sea = (parts.shares(*p, HOURS, ATLAS) for p in ((50.1, -8.1), (55.5, 4.0)))
    assert atlantic is not None and north_sea is not None
    assert atlantic[0, 0] == 0
    assert north_sea[0, 0] == pytest.approx(-0.5 * GENERAL_WEIGHT, abs=2e-3)


def test_a_refreshed_file_is_picked_up(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(surface, "_RECHECK_S", 0.0)
    link = tmp_path / "current"
    parts = GlobalParts(link)
    assert parts.status == {"loaded": False, "state": "missing"}
    assert parts.weights_at(50.0, -8.0, atlas=True) is None
    for scale in (1.0, 2.0):
        write_parts(tmp_path / f"run-{scale:g}", scale=scale)
        fresh = tmp_path / "fresh"
        fresh.symlink_to(f"run-{scale:g}")
        fresh.replace(link)
        got = parts.added(50.0, -8.0, HOURS, ATLAS)
        assert got is not None
        assert got[1][0] == pytest.approx(scale * GENERAL_WEIGHT * GENERAL[1], abs=2e-3)
        assert parts.status["run"] == f"scale {scale:g}"


def test_the_cascade_adds_the_rest_to_an_atlas_and_keeps_its_name(
    marc: MarcAtlasRegistry, parts: GlobalParts
) -> None:
    p = OPEN_FIXTURE_PASSES[0]
    tide = CompositeMarineAdapter(_HourlyUpstream(), marc).apply_atlases(
        bare(p.lat, p.lon), p.lat, p.lon
    )
    whole = CompositeMarineAdapter(_HourlyUpstream(), marc, None, parts).apply_atlases(
        bare(p.lat, p.lon), p.lat, p.lon
    )
    extra = parts.added(p.lat, p.lon, HOURS, ATLAS)
    assert extra is not None and np.hypot(extra[0][0], extra[1][0]) > 0.05
    for i, (a, b) in enumerate(zip(tide.sea.points, whole.sea.points, strict=True)):
        assert a.current_source == b.current_source != GLOBAL_CURRENT_SOURCE
        assert a.tide_height_m == b.tide_height_m
        (ae, an), (be, bn) = vector(a), vector(b)
        assert (be - ae, bn - an) == pytest.approx((extra[0][i], extra[1][i]), abs=1e-6)


def test_where_no_atlas_speaks_the_equation_replaces_the_model_total(
    marc: MarcAtlasRegistry, parts: GlobalParts
) -> None:
    adapter = CompositeMarineAdapter(_HourlyUpstream(), marc, None, parts)
    sea = adapter.apply_atlases(bare(45.0, -10.0), 45.0, -10.0).sea.points
    assert {p.current_source for p in sea} == {GLOBAL_CURRENT_SOURCE}
    assert vector(sea[0]) == pytest.approx(
        (TIDE[0] + WAVES_WEIGHT * WAVES[0], GENERAL_WEIGHT * GENERAL[1]), abs=2e-3
    )


def test_an_unknown_current_stays_unknown(marc: MarcAtlasRegistry, parts: GlobalParts) -> None:
    adapter = CompositeMarineAdapter(_HourlyUpstream(), marc, None, parts)
    sea = adapter.apply_atlases(bare(48.58, -1.98), 48.58, -1.98).sea.points
    assert all(p.current_speed_kn is None for p in sea)


def test_along_a_route_the_current_is_the_one_of_the_cascade(
    marc: MarcAtlasRegistry, parts: GlobalParts
) -> None:
    adapter = CompositeMarineAdapter(_HourlyUpstream(), marc, None, parts)
    places = [(p.lat, p.lon) for p in OPEN_FIXTURE_PASSES] + [(45.0, -10.0)]
    for lat, lon in places:
        place = adapter.streams().point(lat, lon)
        for p in adapter.apply_atlases(bare(lat, lon), lat, lon).sea.points[::7]:
            assert place.source == p.current_source
            met = place.at(p.time)
            assert met is not None and p.current_speed_kn is not None
            assert met[0] == pytest.approx(p.current_speed_kn, abs=1e-3)


def test_past_the_last_day_the_open_sea_is_left_to_the_weather(
    marc: MarcAtlasRegistry, parts: GlobalParts
) -> None:
    place = (
        CompositeMarineAdapter(_HourlyUpstream(), marc, None, parts).streams().point(45.0, -10.0)
    )
    assert place.at(START + timedelta(hours=5)) is not None
    assert place.at(START + timedelta(days=DAYS, hours=5)) is None


@pytest.mark.parametrize("speaks", ["atlas", "global model"])
async def test_a_sweep_reads_the_whole_current_of_an_hour_once(
    tmp_path: Path, marc: MarcAtlasRegistry, monkeypatch, speaks: str
) -> None:
    """Same bundles as the cascade without memory, to the last bit.

    Over windows that slide past the last day of the parts, then past the last
    hour the upstream holds a current for.
    """
    root = write_parts(tmp_path / "varied")
    rng = np.random.default_rng(1)
    for name in ("tide", "slow"):
        kept = np.load(root / f"{name}.npy")
        np.save(root / f"{name}.npy", rng.integers(-900, 900, kept.shape, np.int16))
    adapter = CompositeMarineAdapter(_HourlyUpstream(), marc, None, GlobalParts(root))
    p = OPEN_FIXTURE_PASSES[0]
    lat, lon = (p.lat, p.lon) if speaks == "atlas" else (47.3, -11.7)

    async def window(h: int) -> ForecastBundle:
        start = START + timedelta(hours=h)
        bundle = await adapter.upstream.fetch(lat, lon, start, start + timedelta(hours=7))
        sea = tuple(
            replace(q, current_speed_kn=None, current_direction_to_deg=None, current_source=None)
            if q.time >= START + timedelta(hours=85)
            else q
            for q in bundle.sea.points
        )
        return replace(bundle, sea=SeaSeries(sea), outdated=h % 2 == 0)

    windows = [await window(h) for h in range(95)]
    alone = [adapter.apply_atlases(w, lat, lon) for w in windows]
    reads: list[int] = []
    real = GlobalParts._parts
    monkeypatch.setattr(
        GlobalParts, "_parts", lambda self, *a: reads.append(len(a[2])) or real(self, *a)
    )
    sweep = adapter.for_sweep()
    for _ in range(3):
        assert [sweep.apply_atlases(w, lat, lon) for w in windows] == alone
    assert len(reads) <= len(windows)
    assert [w.outdated for w in alone] == [w.outdated for w in windows]
    assert {q.current_source for w in alone for q in w.sea.points} != {None}


@pytest.mark.shipped
def test_the_missing_parts_are_told_where_they_count(tmp_path: Path) -> None:
    none, held = GlobalParts(tmp_path / "none"), GlobalParts(write_parts(tmp_path / "parts"))
    iroise, brest = (48.2, -5.6), (48.38, -4.47)
    assert none.missed(*iroise, HOURS[0]) and not held.missed(*iroise, HOURS[0])
    # Past the last day of the file, and before its first hour.
    assert held.missed(*iroise, START + timedelta(days=DAYS, hours=1))
    assert held.missed(*iroise, START - timedelta(hours=1))
    # The roads of Brest have their tide and nothing else, file or not; outside
    # the area, there never was anything to add.
    assert not none.missed(*brest, HOURS[0])
    assert not none.missed(20.0, -30.0, HOURS[0])


def test_only_an_atlas_can_lack_the_rest(marc: MarcAtlasRegistry, tmp_path: Path) -> None:
    p = OPEN_FIXTURE_PASSES[0]
    grid = np.full((40, 80), 100, np.uint8)
    open_sea = ShoreGrid(grid, grid, 40.0, -15.0, 1.0)
    streams = CompositeMarineAdapter(
        _HourlyUpstream(), marc, None, GlobalParts(tmp_path / "none", open_sea)
    ).streams()
    assert streams.point(p.lat, p.lon).tide_only(HOURS[0])
    # The forecast's own total stands there, and holds everything.
    assert not streams.point(47.0, -10.0).tide_only(HOURS[0])
    without = CompositeMarineAdapter(_HourlyUpstream(), marc).streams()
    assert not without.point(p.lat, p.lon).tide_only(HOURS[0])


def test_the_health_says_the_state_of_the_file(tmp_path: Path, monkeypatch) -> None:
    root = write_parts(tmp_path / "parts")

    def state(now: float) -> object:
        monkeypatch.setattr(surface.time, "time", lambda: now)
        return GlobalParts(root).status["state"]

    os.utime(root / "meta.json", (START.timestamp(), START.timestamp()))
    assert state(START.timestamp() + 3600) == "ok"
    assert state(START.timestamp() + 40 * 3600) == "old"
    assert state(START.timestamp() + (DAYS * 24 + 1) * 3600) == "expired"
