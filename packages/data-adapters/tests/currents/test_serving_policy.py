# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The served sources and the scores published for them must tell one story.

``docs/tidal-world/evaluation.json`` holds the verdicts of the written rule
(``scripts/score_currents.py``). Changing the policy without scoring again, or
publishing scores that ask for a change nobody made, fails here.
"""

from __future__ import annotations

import json
from pathlib import Path

import polars as pl
import pytest

from openwind_data.currents.marc_atlas import MarcAtlasRegistry
from openwind_data.currents.serving_policy import (
    BOX_NAMES,
    CORNWALL_RADAR,
    CURRENT_ONLY_BOXES,
    EXCLUDED_BOXES,
    GIBRALTAR,
    NORWAY_WEST,
    OCEAN_ATLASES,
    OCEAN_WEAK_TIDE_KT,
    WEAK_TIDE_KT,
    weak_tide_kt,
)

from .test_marc_atlas import _meta, _write_single_cell_atlas

EVALUATION = Path(__file__).parents[4] / "docs" / "tidal-world" / "evaluation.json"


@pytest.fixture(scope="module")
def evaluation() -> dict:
    return json.loads(EVALUATION.read_text())


def test_no_published_verdict_asks_for_another_source(evaluation: dict) -> None:
    asks = [
        (z["site"], z["served"], z["best"])
        for z in evaluation["zones"]
        if z["decision"] == "change"
    ]
    assert asks == []


def test_the_scores_were_computed_on_the_policy_in_force(evaluation: dict) -> None:
    assert evaluation["policy"] == {
        "weak_tide_kt": WEAK_TIDE_KT,
        "ocean_weak_tide_kt": OCEAN_WEAK_TIDE_KT,
        "ocean_atlases": sorted(OCEAN_ATLASES),
        "excluded_boxes": {
            name: [list(box) for box in boxes] for name, boxes in sorted(EXCLUDED_BOXES.items())
        },
    }


def test_every_excluded_box_has_a_name_for_the_map() -> None:
    assert {box for boxes in EXCLUDED_BOXES.values() for box in boxes} <= set(BOX_NAMES)
    assert set(BOX_NAMES) >= CURRENT_ONLY_BOXES


@pytest.mark.parametrize("name", ["ATLNE", "CMEMS_IBI", "MANGA", "CMEMS_NWS"])
def test_the_ocean_atlases_need_a_stronger_tide(tmp_path: Path, name: str) -> None:
    """0.5 kt of tide: the ocean atlases pass on the current, the shelf ones answer."""
    _write_single_cell_atlas(tmp_path, name, _meta(name, 1, 2000), 47.5, -9.0, u_amp=0.25, v_amp=0)
    registry = MarcAtlasRegistry.from_directory(tmp_path)
    ocean = name in OCEAN_ATLASES
    assert weak_tide_kt(name) == (OCEAN_WEAK_TIDE_KT if ocean else WEAK_TIDE_KT)
    assert (registry.covers(47.5, -9.0) is None) is ocean


def test_the_height_stays_where_only_the_current_is_set_aside(tmp_path: Path) -> None:
    """St Ives, inside the radar's box: the global model gives the current,
    ATLNE still gives the tide."""
    from datetime import UTC, datetime

    lat, lon = 50.23, -5.5
    south, west, north, east = CORNWALL_RADAR
    assert south < lat < north and west < lon < east
    _write_single_cell_atlas(tmp_path, "ATLNE", _meta("ATLNE", 1, 2000), lat, lon)
    [tile] = tmp_path.glob("ATLNE/tile_lat=*/tile_lon=*/data.parquet")
    height = [pl.lit(1.9).alias("M2_h_amp"), pl.lit(135.0).alias("M2_h_g")]
    pl.read_parquet(tile).with_columns(height).write_parquet(tile)
    registry = MarcAtlasRegistry.from_directory(tmp_path)
    assert registry.covers(lat, lon) is None
    assert [(d.reason, d.box) for d in registry.declined_at(lat, lon)] == [("excluded", "cornwall")]
    found = registry.predict_height_series(
        lat, lon, [datetime(2026, 3, 1, h, tzinfo=UTC) for h in range(13)]
    )
    assert found is not None and found[1] == "ATLNE"
    assert max(found[0]) - min(found[0]) > 0.5


def test_the_jet_east_of_gibraltar_is_the_global_model_s(tmp_path: Path) -> None:
    lat, lon = 36.05, -5.1
    assert GIBRALTAR[1] < lon < GIBRALTAR[3]
    _write_single_cell_atlas(tmp_path, "CMEMS_IBI", _meta("CMEMS_IBI", 0, 3000), lat, lon)
    assert MarcAtlasRegistry.from_directory(tmp_path).covers(lat, lon) is None


def test_the_norwegian_coastal_current_is_the_global_model_s(tmp_path: Path) -> None:
    """Off Bergen the Copernicus shelf tide leaves the current to the global
    model, and keeps the height."""
    lat, lon = 60.4, 4.3
    assert NORWAY_WEST[1] < lon < NORWAY_WEST[3]
    assert NORWAY_WEST in CURRENT_ONLY_BOXES
    _write_single_cell_atlas(tmp_path, "CMEMS_NWS", _meta("CMEMS_NWS", 0, 1500), lat, lon)
    registry = MarcAtlasRegistry.from_directory(tmp_path)
    assert registry.covers(lat, lon) is None
    assert [(d.reason, d.box) for d in registry.declined_at(lat, lon)] == [("excluded", "norway")]
