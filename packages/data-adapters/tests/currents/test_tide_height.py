# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Which cell a tide height is read in, and what it is measured from.

The defect these pin: at the back of a harbour the nearest cell of the model
dries out, its tide is cut, and Saint-Malo's marina read 1.8 m of water for
5.9 depending on the metre asked. The synthetic atlases below reproduce the
shape of the real cells, not their values (the dataset is private); the tests
marked ``real_atlas`` read the real ones.
"""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from openwind_data.currents.marc_atlas import MarcAtlasRegistry
from openwind_data.currents.port_levels import (
    chart_datum_shift_m,
    nearest_port,
    port_levels,
)
from openwind_data.currents.router import CompositeMarineAdapter, compose_marine_adapter
from openwind_data.currents.tide_curve import TideUnknown, tide_curve, tide_ends, tide_fields
from openwind_data.currents.tide_facts import TideCurve
from openwind_data.routing.geometry import Point
from openwind_data.testing import DeterministicMarineAdapter

from .real_atlas import marc_dir

# Off the coast, more than 30 km from any port of the table: no datum shift, no
# published range to contradict, so each test sees the cell rule alone.
LAT, LON = 47.20, -4.20
KM_LAT = 1 / 111.0
KM_LON = 1 / (111.0 * math.cos(math.radians(LAT)))

OPEN = {"m2": 3.0, "g2": 180.0, "m4": 0.06, "g4": 0.0, "z0": -5.4}
# Both high and low waters lifted (M4 in phase), half the range, a mean level
# raised by the cut: the signature of a cell that dries.
DRYING = {"m2": 1.6, "g2": 177.0, "m4": 0.40, "g4": 354.0, "z0": -2.3}


def _atlas(root: Path, cells: list[tuple[float, float, dict]], *, rank: int = 2) -> Path:
    """An atlas with one height cell per ``(north km, east km, constants)`` around (LAT, LON)."""
    d = root / "FINIS"
    tile = d / "tile_lat=47.0" / "tile_lon=-4.5"
    tile.mkdir(parents=True)
    (d / "metadata.json").write_text(
        json.dumps({"atlas": "FINIS", "rank": rank, "resolution_m": 250, "schema_version": 2})
    )
    ring = [[-5, 46.5], [-3.5, 46.5], [-3.5, 48], [-5, 48], [-5, 46.5]]
    (d / "coverage.geojson").write_text(
        json.dumps({"features": [{"geometry": {"type": "Polygon", "coordinates": [ring]}}]})
    )
    pl.DataFrame(
        {
            "lat": [LAT + n * KM_LAT for n, _, _ in cells],
            "lon": [LON + e * KM_LON for _, e, _ in cells],
            "z0_hydro_m": [c["z0"] for *_, c in cells],
            "M2_h_amp": [c["m2"] for *_, c in cells],
            "M2_h_g": [c["g2"] for *_, c in cells],
            "M4_h_amp": [c["m4"] for *_, c in cells],
            "M4_h_g": [c["g4"] for *_, c in cells],
            "M2_u_amp": [0.5 + 0.1 * i for i in range(len(cells))],
            "M2_u_g": [80.0] * len(cells),
            "M2_v_amp": [0.3] * len(cells),
            "M2_v_g": [120.0] * len(cells),
        }
    ).write_parquet(tile / "data.parquet")
    return root


def _cell(root: Path):
    cell = MarcAtlasRegistry.from_directory(root).cell_at(LAT, LON)
    assert cell is not None
    return cell


def test_a_drying_cell_gives_way_to_the_sound_one_beyond(tmp_path: Path) -> None:
    cell = _cell(_atlas(tmp_path, [(0.1, 0, DRYING), (0.6, 0, DRYING), (1.2, 0, OPEN)]))
    assert cell.h_constants["M2"] == (3.0, 180.0)
    assert cell.z0_hydro_m == pytest.approx(-5.4)
    assert not cell.height_dead


def test_the_current_stays_on_the_nearest_cell(tmp_path: Path) -> None:
    cell = _cell(_atlas(tmp_path, [(0.1, 0, DRYING), (1.2, 0, OPEN)]))
    assert cell.u_constants["M2"][0] == pytest.approx(0.5)


def test_at_sea_the_nearest_cell_answers(tmp_path: Path) -> None:
    a_bit_less = {**OPEN, "m2": 2.97, "z0": -5.36}
    cell = _cell(_atlas(tmp_path, [(0.1, 0, a_bit_less), (0.6, 0, OPEN)]))
    assert cell.h_constants["M2"][0] == pytest.approx(2.97)


def test_a_cell_whose_lowest_waters_alone_are_cut_is_passed_over(tmp_path: Path) -> None:
    """M2 98 % of the neighbour's, but the spring low waters stop 40 cm short."""
    springs_cut = {**OPEN, "m2": 2.94, "z0": -5.0}
    cell = _cell(_atlas(tmp_path, [(0.1, 0, springs_cut), (0.6, 0, OPEN)]))
    assert cell.z0_hydro_m == pytest.approx(-5.4)


def test_a_drying_bay_reads_the_water_that_fills_it(tmp_path: Path) -> None:
    """Every cell within 2 km dries, or nearly: the open water 4 km away answers."""
    half = {**OPEN, "m2": 2.2, "z0": -3.0}
    cell = _cell(_atlas(tmp_path, [(0.1, 0, DRYING), (1.8, 0, half), (4.0, 0, OPEN)]))
    assert cell.h_constants["M2"][0] == pytest.approx(3.0)


def test_a_gulf_keeps_its_own_damped_tide(tmp_path: Path) -> None:
    """A weaker tide that runs an hour late is another tide, not a cut one."""
    gulf = {"m2": 1.8, "g2": 210.0, "m4": 0.02, "g4": 60.0, "z0": -2.7}
    cell = _cell(_atlas(tmp_path, [(0.1, 0, gulf), (1.5, 0, OPEN)]))
    assert cell.h_constants["M2"] == (1.8, 210.0)


def test_nothing_sound_around_is_said(tmp_path: Path) -> None:
    root = _atlas(tmp_path, [(0.1, 0, DRYING), (3.0, 0, DRYING)])
    cell = _cell(root)
    assert cell.height_dead
    assert cell.h_constants == {}
    assert cell.z0_hydro_m is None
    assert cell.u_constants, "the current is not concerned"
    adapter = compose_marine_adapter(
        DeterministicMarineAdapter(), MarcAtlasRegistry.from_directory(root), None
    )
    t = datetime(2026, 12, 23, 9, tzinfo=UTC)
    assert tide_curve(adapter, LAT, LON, t, t) == TideUnknown("no_healthy_cell")


def test_a_coarse_atlas_does_not_condemn_a_naturally_lopsided_tide(tmp_path: Path) -> None:
    """The southern North Sea: every gauge has an M4 in phase, and the model is right."""
    lopsided = {**OPEN, "m4": 0.45, "g4": 0.0}
    cell = _cell(_atlas(tmp_path, [(0.1, 0, lopsided), (1.0, 0, lopsided)], rank=1))
    assert cell.h_constants["M2"][0] == pytest.approx(3.0)


# ── The published levels ─────────────────────────────────────────────────────


def test_the_table_holds_the_published_levels() -> None:
    ports = {p.name: p for p in port_levels()}
    assert len(ports) > 170
    assert ports["Saint-Malo"].mean_level_m == pytest.approx(6.78)
    assert ports["La Rochelle - La Pallice"].mean_level_m == pytest.approx(3.90)
    assert all(abs(p.shift_m) < 1.2 for p in ports.values() if p.shift_m is not None)


def test_the_datum_shift_is_the_ports_own_and_fades_away() -> None:
    port = next(p for p in port_levels() if p.name == "La Rochelle - La Pallice")
    assert port.shift_m is not None
    assert chart_datum_shift_m(port.lat, port.lon) == pytest.approx(port.shift_m, abs=0.06)
    assert chart_datum_shift_m(LAT, LON) == 0.0
    assert nearest_port(port.lat, port.lon, 100.0) == port
    assert nearest_port(LAT, LON, 30_000.0) is None


# ── The door both servers use ────────────────────────────────────────────────


def _adapter(root: Path) -> CompositeMarineAdapter:
    adapter = compose_marine_adapter(
        DeterministicMarineAdapter(), MarcAtlasRegistry.from_directory(root), None
    )
    assert isinstance(adapter, CompositeMarineAdapter)
    return adapter


def test_curve_ends_and_fields(tmp_path: Path) -> None:
    adapter = _adapter(_atlas(tmp_path, [(0.1, 0, OPEN)]))
    t = datetime(2026, 12, 23, 9, tzinfo=UTC)
    curves = tide_ends(
        adapter, [Point(lat=LAT, lon=LON), Point(lat=43.0, lon=5.0)], t, t + timedelta(hours=5)
    )
    assert isinstance(curves[0], TideCurve)
    assert curves[0].datum == "ZH"
    assert curves[1] == TideUnknown("no_atlas")
    out = tide_fields(adapter, curves, t, t + timedelta(hours=5), UTC)
    assert set(out) == {"departure_tide"}
    said = tide_fields(adapter, curves, t, t + timedelta(hours=5), UTC, with_unknown=True)
    assert said["arrival_tide"] == {"unknown": "no_atlas"}


def test_no_atlas_and_unknown_zone_say_which(tmp_path: Path) -> None:
    t = datetime(2026, 12, 23, 9, tzinfo=UTC)
    bare = DeterministicMarineAdapter()
    assert tide_curve(bare, LAT, LON, t, t) == TideUnknown("no_atlas")
    adapter = _adapter(_atlas(tmp_path, [(0.1, 0, OPEN)]))
    assert tide_curve(adapter, 48.58, -1.99, t, t) == TideUnknown("unknown_zone")


# ── The real atlases ─────────────────────────────────────────────────────────

BAS_SABLONS = {
    "entrée": (48.645, -2.035),
    "bassin": (48.641, -2.028),
    "fond, 440 m à l'est": (48.6405, -2.022),
    "en ville": (48.648, -2.012),
    "au large": (48.655, -2.060),
}


# 23 December 2026, local time, every ten minutes.
TIMES = [datetime(2026, 12, 22, 23, tzinfo=UTC) + timedelta(minutes=10 * i) for i in range(144)]


@pytest.mark.real_atlas
class TestRealHarbours:
    """Published figures: the SHOM tables as read on 22 December."""

    @pytest.fixture(scope="class")
    def adapter(self) -> CompositeMarineAdapter:
        adapter = compose_marine_adapter(
            DeterministicMarineAdapter(),
            MarcAtlasRegistry.from_directory(marc_dir()),
            None,
        )
        assert isinstance(adapter, CompositeMarineAdapter)
        return adapter

    def heights(self, adapter, lat: float, lon: float) -> np.ndarray:
        curve = tide_curve(adapter, lat, lon, TIMES[0], TIMES[-1])
        assert isinstance(curve, TideCurve)
        return np.array([curve.height_at(t) for t in TIMES])

    def test_the_bas_sablons_agree_wherever_one_points(self, adapter) -> None:
        curves = np.array([self.heights(adapter, *p) for p in BAS_SABLONS.values()])
        assert np.ptp(curves, axis=0).max() < 0.3
        assert curves[:, :72].max() == pytest.approx(11.50, abs=0.2)

    def test_the_ars_channel_agrees_with_the_open_water(self, adapter) -> None:
        inside = self.heights(adapter, 46.217, -1.495)
        assert np.abs(inside - self.heights(adapter, 46.24, -1.56)).max() < 0.3

    def test_la_rochelle_reads_the_published_tide(self, adapter) -> None:
        for point in ((46.157, -1.152), (46.147, -1.170), (46.160, -1.2217)):
            h = self.heights(adapter, *point)
            assert h.max() == pytest.approx(6.04, abs=0.2)
            assert h.min() == pytest.approx(1.33, abs=0.2)

    def test_the_height_outlives_a_weak_current(self, adapter) -> None:
        """Saint-Gilles and Saint-Jean-de-Luz: a stream too weak for the atlas, a real tide."""
        for point in ((46.693, -1.945), (43.39, -1.67)):
            assert np.ptp(self.heights(adapter, *point)) > 3.0

    def test_a_river_beyond_the_model_is_unknown(self, adapter) -> None:
        curve = tide_curve(adapter, 45.94, -0.95, TIMES[0], TIMES[-1])
        assert curve == TideUnknown("no_healthy_cell")

    def test_every_port_of_the_table(self, adapter) -> None:
        """Mean level and range against the SHOM's, port by port."""
        level, amplitude, known = [], [], 0
        for p in port_levels():
            h = adapter.marc.height_cell_at(p.lat, p.lon)
            if h is None or not h.constants or h.z0_hydro_m is None:
                continue
            known += 1
            level.append(abs(-h.z0_hydro_m - p.mean_level_m))
            amplitude.append(abs(h.constants["M2"][0] / p.m2_m - 1.0))
        assert known >= len(port_levels()) - 6
        assert np.percentile(level, 90) < 0.10
        assert max(amplitude) <= 0.20
        assert np.percentile(amplitude, 90) < 0.10
