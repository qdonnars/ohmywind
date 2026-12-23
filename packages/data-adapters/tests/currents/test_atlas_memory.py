# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""What the atlas readers keep in memory, bounded in bytes whatever is asked."""

from __future__ import annotations

import gc
import json
import tracemalloc
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from openwind_data.currents import marc_atlas
from openwind_data.currents.byte_lru import ENTRY_OVERHEAD_BYTES, ByteLru
from openwind_data.currents.marc_atlas import MarcAtlasRegistry
from tests.currents.real_atlas import marc_dir

# Constituents of a fine MARC atlas: 38 per variable, 229 columns in all.
_WAVES = ["M2", "S2", "N2", "K1", "O1", "M4", *(f"X{i}" for i in range(32))]
_TILES = 12
_ROWS = 600


def _living_frames_bytes() -> int:
    """The weight of every polars frame still referenced, whoever holds it."""
    gc.collect()
    return sum(o.estimated_size() for o in gc.get_objects() if type(o) is pl.DataFrame)


def _wide_atlas(root: Path, rank: int = 2) -> list[tuple[float, float]]:
    """A MARC-shaped atlas of ``_TILES`` tiles in a row; a point at sea in each."""
    atlas = root / "FINIS"
    atlas.mkdir()
    meta = {"atlas": "FINIS", "rank": rank, "resolution_m": 250, "schema_version": 2}
    waves = {f"constituents_{v}": _WAVES for v in "huv"}
    (atlas / "metadata.json").write_text(json.dumps(meta | waves))
    rng = np.random.default_rng(3)
    points = []
    for i in range(_TILES):
        lon = -10.0 + 0.5 * i
        frame = {
            "lat": rng.uniform(48.2, 48.3, _ROWS),
            "lon": rng.uniform(lon + 0.2, lon + 0.3, _ROWS),
            "z0_hydro_m": np.full(_ROWS, -3.0),
        }
        for v in "huv":
            for w in _WAVES:
                frame[f"{w}_{v}_amp"] = rng.uniform(0.5, 0.6, _ROWS)
                frame[f"{w}_{v}_g"] = rng.uniform(100.0, 110.0, _ROWS)
        tile = atlas / "tile_lat=48.0" / f"tile_lon={lon:.1f}"
        tile.mkdir(parents=True)
        pl.DataFrame(frame).write_parquet(tile / "data.parquet")
        points.append((48.25, lon + 0.25))
    return points


def test_the_tiles_in_memory_stay_within_their_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    points = _wide_atlas(tmp_path)
    monkeypatch.setattr(marc_atlas._SEARCHED, "max_bytes", 300_000)
    monkeypatch.setattr(marc_atlas._CONSTANTS, "max_bytes", 1_500_000)
    registry = MarcAtlasRegistry.from_directory(tmp_path)
    before = _living_frames_bytes()
    for lat, lon in points:
        cell = registry.cell_at(lat, lon)
        assert cell is not None and len(cell.u_constants) == len(_WAVES)
    # Twelve tiles of 1.1 MB each were read.
    assert _living_frames_bytes() - before < 2_000_000


def test_a_point_reads_the_same_after_its_tile_was_pushed_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    points = _wide_atlas(tmp_path)
    registry = MarcAtlasRegistry.from_directory(tmp_path)
    first = [registry._cell_at_uncached(*p) for p in points]
    monkeypatch.setattr(marc_atlas._SEARCHED, "max_bytes", 0)
    monkeypatch.setattr(marc_atlas._CONSTANTS, "max_bytes", 0)
    assert [registry._cell_at_uncached(*p) for p in points] == first


@pytest.mark.real_atlas
def test_the_real_fine_tiles_stay_within_their_budget() -> None:
    """Fourteen tiles of 57 MB, 800 MB as they were kept: 256 MB at most now."""
    registry = MarcAtlasRegistry.from_directory(marc_dir("FINIS"))
    before = _living_frames_bytes()
    for name in ("FINIS", "SUDBZH"):
        atlas = registry.atlas_named(name)
        assert atlas is not None
        tiles = sorted(atlas.parquet_dir.glob("tile_lat=*/tile_lon=*/data.parquet"))
        for tile in sorted(tiles, key=lambda p: p.stat().st_size)[-7:]:
            coords = pl.read_parquet(tile, columns=["lat", "lon"])
            registry.cell_at(*coords.row(coords.height // 2))
    assert _living_frames_bytes() - before < 260 * 2**20


def test_the_weak_tide_memo_weighs_little(tmp_path: Path) -> None:
    """Two hundred cells judged by the weak-tide rule: it kept 16 kB for each."""
    _wide_atlas(tmp_path, rank=1)
    registry = MarcAtlasRegistry.from_directory(tmp_path)
    tile = next(tmp_path.glob("FINIS/tile_lat=*/tile_lon=-10.0/data.parquet"))
    cells = pl.read_parquet(tile, columns=["lat", "lon"]).head(200).rows()
    assert registry.covers(*cells[0]) is not None
    gc.collect()
    tracemalloc.start()
    try:
        for lat, lon in cells[1:]:
            registry.covers(lat, lon)
        gc.collect()
        kept = tracemalloc.get_traced_memory()[0]
    finally:
        tracemalloc.stop()
    assert kept / len(cells) < 1000


def test_the_least_recently_used_leaves_first() -> None:
    size = 100 + ENTRY_OVERHEAD_BYTES
    memo: ByteLru[str, bytes] = ByteLru(2 * size, size=len)
    loads: list[str] = []

    def get(key: str) -> bytes:
        def load() -> bytes:
            loads.append(key)
            return bytes(100)

        return memo.get(key, load)

    for key in ("a", "b", "a", "c", "a", "b"):
        get(key)
    assert loads == ["a", "b", "c", "b"]
    assert memo.stats() == {"entries": 2, "bytes": 2 * size, "max_bytes": 2 * size}


def test_a_value_heavier_than_the_budget_is_served_and_not_kept() -> None:
    memo: ByteLru[str, bytes] = ByteLru(10_000, size=len)
    assert len(memo.get("a", lambda: bytes(20_000))) == 20_000
    assert memo.stats()["entries"] == memo.stats()["bytes"] == 0


def test_empty_answers_weigh_too() -> None:
    memo: ByteLru[int, None] = ByteLru(10 * ENTRY_OVERHEAD_BYTES, size=lambda _: 0)
    for i in range(1000):
        memo.get(i, lambda: None)
    assert memo.stats()["entries"] == 10
