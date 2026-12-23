#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars
# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "numpy>=1.26",
#   "polars>=1.0",
#   "pyarrow>=16",
#   "shapely>=2.0",
#   "pillow>=10",
#   "openwind-data",
# ]
#
# [tool.uv.sources]
# openwind-data = { path = "../packages/data-adapters", editable = true }
# ///
"""The maximum tidal current of every served atlas cell, as an image per atlas.

The methodology map used to draw the covered water as polygons cut at a few
thresholds and simplified; at the scale of a pass the bands turned into
facets and the simplification into steps. The data is a grid with one
maximum per cell, so it ships as a grid: one 8-bit PNG per atlas at its
native pitch, rows resampled to Web Mercator so Leaflet can stretch it
between two corners without distortion, pixel value ``1 + round(kt * 40)``
(0 is no cell, 255 caps at 6.35 kt; 1 in a coastal atlas is dead water, where
the server answers « unknown » and no other source speaks), and a manifest ``rasters.json`` with
the bounds and the number of native rows (a column of the image is a column
of cells), from which the page draws the outline of the cells. It colours the
pixels itself.

Rules, the same as the masks: the maximum is reconstructed hourly over one
spring/neap cycle from all the constituents of the cell; a coastal atlas
answers for its gaps as it does on the server (``coastal_answer``); it and the
regridded MARC atlases, which carry extrapolated values over land, are cut
with the land mask of the server, and the page cuts what is left at the
shoreline of its basemap;
where an atlas ahead in the
cascade (rank, then resolution) has a cell, the one behind is blanked, so
the picture shows what the server serves.

Usage::

    uv run scripts/build_tidal_world_raster.py --atlas-dir build/marc/FINIS build/marc/MANGA ... \\
        --data-dir <a directory laid out as the server's: atlases, SHOM, land_mask.npz> \\
        --out-dir packages/web/public/methodologie/tidal/raster
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import polars as pl

MS_TO_KN = 1.0 / 0.514444
SCALE = 40  # pixel = 1 + round(kt * SCALE); 255 caps at 6.35 kt
HERE = Path(__file__).resolve().parent


def _mask_module():
    """``max_speed_of_tile`` and friends from the mask builder, one source of truth."""
    spec = importlib.util.spec_from_file_location(
        "tidal_mask", HERE / "build_tidal_world_mask.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _pitch(values: np.ndarray) -> float:
    u = np.unique(values)
    d = np.diff(u)
    return float(np.median(d[d > 1e-6]))


def atlas_grid(
    atlas_dir: Path, days: int, mask_mod
) -> tuple[dict, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """``(metadata, lats, lons, kt[nlat, nlon], silent)`` on the atlas's own regular grid.

    ``kt`` is NaN where the atlas does not answer; ``silent`` is where it does,
    to say it knows no current (dead water).
    """
    meta = json.loads((atlas_dir / "metadata.json").read_text())
    start = datetime(2026, 3, 1, tzinfo=UTC)
    times = [start + timedelta(hours=h) for h in range(24 * days)]
    x_cache: dict = {}
    lats, lons, speeds = [], [], []
    for tile in sorted(atlas_dir.glob("tile_lat=*/tile_lon=*/data.parquet")):
        df = pl.read_parquet(tile)
        if df.height == 0:
            continue
        lats.append(df["lat"].to_numpy())
        lons.append(df["lon"].to_numpy())
        speeds.append(mask_mod.max_speed_of_tile(df, x_cache, times))
    lat = np.concatenate(lats)
    lon = np.concatenate(lons)
    kt = np.concatenate(speeds) * MS_TO_KN
    grid = meta.get("grid") or {}
    dlat = float(grid.get("dlat_deg") or _pitch(lat))
    dlon = float(grid.get("dlon_deg") or _pitch(lon))
    lat0, lon0 = float(lat.min()), float(lon.min())
    iy = np.rint((lat - lat0) / dlat).astype(int)
    ix = np.rint((lon - lon0) / dlon).astype(int)
    arr = np.full((iy.max() + 1, ix.max() + 1), np.nan)
    arr[iy, ix] = kt
    silent = np.zeros(arr.shape, dtype=bool)
    if int(meta.get("rank", 0)) >= 2:
        arr, silent = coastal_answer(
            arr,
            (lat0 + dlat * arr.shape[0] / 2, dlat, dlon),
            float(meta["resolution_m"]),
        )
    # An apron of about 3 km of empty pixels around the atlas: filled later
    # from the coarser atlases, it covers the coarse pixels that straddle
    # this atlas's edge once they are blanked, so no hairline of basemap
    # shows along the seam.
    k = max(1, int(round(3000.0 / float(meta["resolution_m"]))))
    arr = np.pad(arr, k, constant_values=np.nan)
    silent = np.pad(silent, k)
    lat0 -= k * dlat
    lon0 -= k * dlon
    rows = lat0 + dlat * np.arange(arr.shape[0])
    cols = lon0 + dlon * np.arange(arr.shape[1])
    arr = _apply_serving_policy(meta, rows, cols, arr)
    # The runtime refuses the atlas outside its coverage (the edges of a 250 m
    # MARC model are not valid) and its validity box (ATLNE in the North Sea);
    # the picture must not show what is not served.
    from openwind_data.currents.marc_atlas import _scan_atlas

    served = _scan_atlas(atlas_dir)
    assert served is not None
    for south, west, north, east in filter(None, (served.bbox, served.validity_bbox)):
        lat_ok = (rows >= south) & (rows <= north)
        lon_ok = (cols >= west) & (cols <= east)
        inside = lat_ok[:, None] & lon_ok[None, :]
        arr, silent = np.where(inside, arr, np.nan), silent & inside
    return meta, rows, cols, arr, silent


def coastal_answer(
    arr: np.ndarray,
    lattice: tuple[float, float, float],
    resolution_m: float,
) -> tuple[np.ndarray, np.ndarray]:
    """``(kt, silent)``: what a coastal atlas answers over its whole lattice.

    The rule of ``MarcAtlasRegistry._current_cells``: the nearest cell within
    5 km speaks, and when it is dead water, the nearest living one within
    three cells; past that the server says the current is unknown. It never
    goes down to a coarser atlas, so neither does the picture. ``lattice`` is
    a latitude for the width of a degree, then the two pitches.
    """
    from openwind_data.currents.marc_atlas import MarcAtlasRegistry
    from openwind_data.currents.serving_policy import DEAD_CURRENT_M2_MS

    lat, dlat, dlon = lattice
    alive = arr >= DEAD_CURRENT_M2_MS * MS_TO_KN
    dead = np.isfinite(arr) & ~alive
    step_y, step_x = dlat * 111_195.0, dlon * 111_195.0 * np.cos(np.radians(lat))
    reach = MarcAtlasRegistry._MAX_CELL_DISTANCE_M
    ny, nx = int(reach / step_y), int(reach / step_x)
    steps = sorted(
        (float(np.hypot(y * step_y, x * step_x)), y, x)
        for y in range(-ny, ny + 1)
        for x in range(-nx, nx + 1)
    )
    out = np.where(alive, arr, np.nan)
    silent = np.zeros(arr.shape, dtype=bool)
    py, px = np.nonzero(~alive)
    waits = dead[py, px]  # its nearest cell is dead: only a living one will do
    for metres, y, x in steps[1:]:
        if metres > reach or py.size == 0:
            break
        if metres > 3.0 * resolution_m:
            silent[py[waits], px[waits]] = True
            py, px, waits = py[~waits], px[~waits], waits[~waits]
        qy, qx = py + y, px + x
        inside = (qy >= 0) & (qy < arr.shape[0]) & (qx >= 0) & (qx < arr.shape[1])
        qy, qx = np.where(inside, qy, 0), np.where(inside, qx, 0)
        found = inside & alive[qy, qx]
        out[py[found], px[found]] = arr[qy[found], qx[found]]
        waits = waits | (inside & dead[qy, qx])
        py, px, waits = py[~found], px[~found], waits[~found]
    return out, silent


def _apply_serving_policy(
    meta: dict, rows: np.ndarray, cols: np.ndarray, arr: np.ndarray
) -> np.ndarray:
    """Blank the cells the runtime does not use, so they do not own their pixel.

    The mosaic gives each pixel to the first atlas of the cascade that has a
    cell there. A cell the server passes on (an open-sea atlas under
    ``weak_tide_kt``, dead water of a coastal atlas, a box the policy cuts
    out) must not hold it: the next atlas speaks there, or nothing, and the
    map shows what a passage uses (2026-10-11 acceptance run: ATLNE's 0.08 kt
    cells hid the Copernicus slope the server serves in the deep Bay of
    Biscay).
    """
    from openwind_data.currents.serving_policy import (
        COASTAL_MIN_RANK,
        DEAD_CURRENT_M2_MS,
        EXCLUDED_BOXES,
        OPEN_SEA_MAX_RANK,
        weak_tide_kt,
    )

    rank = int(meta.get("rank", 0))
    out = arr.copy()
    if rank <= OPEN_SEA_MAX_RANK:
        out[~(out >= weak_tide_kt(meta["atlas"]))] = np.nan
    elif rank >= COASTAL_MIN_RANK:
        # Dead water: an M2 current under 1 cm/s, about 0.02 kt at most.
        out[~(out >= DEAD_CURRENT_M2_MS * MS_TO_KN)] = np.nan
    for lat_min, lon_min, lat_max, lon_max in EXCLUDED_BOXES.get(
        meta.get("atlas", ""), ()
    ):
        lat_in = (rows >= lat_min) & (rows <= lat_max)
        lon_in = (cols >= lon_min) & (cols <= lon_max)
        out[lat_in[:, None] & lon_in[None, :]] = np.nan
    return out


def fill_pinholes(arr: np.ndarray) -> np.ndarray:
    """A NaN pixel with at least five valid neighbours takes their mean: the
    regridded MARC lattices miss a cell here and there, which would show as
    a hole in the colour."""
    out = arr.copy()
    padded = np.pad(arr, 1, constant_values=np.nan)
    neigh = np.stack(
        [
            padded[1 + dy : padded.shape[0] - 1 + dy, 1 + dx : padded.shape[1] - 1 + dx]
            for dy in (-1, 0, 1)
            for dx in (-1, 0, 1)
            if (dy, dx) != (0, 0)
        ]
    )
    count = np.isfinite(neigh).sum(axis=0)
    mean = np.nanmean(np.where(np.isfinite(neigh), neigh, np.nan), axis=0)
    fill = np.isnan(arr) & (count >= 5)
    out[fill] = mean[fill]
    return out


def server_land_mask(data_dir: Path):
    """The land mask of the server, the water of its atlases cleared from it."""
    from openwind_data.currents.land_mask import load_land_mask
    from openwind_data.currents.marc_atlas import MarcAtlasRegistry
    from openwind_data.currents.shom_c2d_registry import ShomC2dRegistry

    land = load_land_mask(
        data_dir,
        marc=MarcAtlasRegistry.from_directory(data_dir),
        shom=ShomC2dRegistry.from_directory(data_dir),
    )
    if not land.loaded:
        raise SystemExit(f"no land_mask.npz in {data_dir}")
    return land


def server_land(rows: np.ndarray, cols: np.ndarray, mask) -> np.ndarray:
    """True where the server calls the pixel centre land and answers nothing."""
    return mask.is_land_many(*np.meshgrid(rows, cols, indexing="ij"))


def fill_from_coarser(
    rows: np.ndarray,
    cols: np.ndarray,
    arr: np.ndarray,
    coarser: list[tuple[np.ndarray, np.ndarray, np.ndarray]],
) -> np.ndarray:
    """A pixel without a cell takes the value of the coarsest-to-finest
    atlas underneath it, so a regridded MARC lattice with a cell missing
    every fourth position (FINIS keeps three quarters of its lattice) does
    not show the basemap through a dither, and the mosaic has no seam."""
    out = arr.copy()
    lat_c, lon_c = np.meshgrid(rows, cols, indexing="ij")
    for f_rows, f_cols, f_arr in reversed(coarser):  # coarsest first, finer overwrite
        dlat = float(f_rows[1] - f_rows[0])
        dlon = float(f_cols[1] - f_cols[0])
        iy = np.rint((lat_c - f_rows[0]) / dlat).astype(int)
        ix = np.rint((lon_c - f_cols[0]) / dlon).astype(int)
        inside = (iy >= 0) & (iy < f_arr.shape[0]) & (ix >= 0) & (ix < f_arr.shape[1])
        vals = np.full(out.shape, np.nan)
        vals[inside] = f_arr[iy[inside], ix[inside]]
        take = np.isnan(out) & np.isfinite(vals)
        out[take] = vals[take]
    return out


def blank_under_finer(
    rows: np.ndarray,
    cols: np.ndarray,
    arr: np.ndarray,
    finer: list[tuple[np.ndarray, np.ndarray, np.ndarray]],
) -> np.ndarray:
    """NaN wherever a finer atlas has one of its own cells inside the pixel.

    The finer cells are scattered onto this grid: a coarse pixel goes as
    soon as one fine cell centre falls in it, so the two never overlap; the
    fine raster's apron, kept only over blanked coarse pixels, fills what
    the removal uncovered.
    """
    out = arr.copy()
    dlat = float(rows[1] - rows[0])
    dlon = float(cols[1] - cols[0])
    for f_rows, f_cols, f_own in finer:
        fy, fx = np.nonzero(f_own)
        if fy.size == 0:
            continue
        f_dlat = float(f_rows[1] - f_rows[0]) if f_rows.size > 1 else 0.0
        f_dlon = float(f_cols[1] - f_cols[0]) if f_cols.size > 1 else 0.0
        # The centre and the four corners of each fine cell: a coarse pixel
        # touched by any part of a fine cell goes, so pitches of the same
        # order (ATLNE 2 km over Copernicus 1.5 km) cannot overlap either.
        for oy, ox in ((0.0, 0.0), (0.5, 0.5), (0.5, -0.5), (-0.5, 0.5), (-0.5, -0.5)):
            iy = np.rint((f_rows[fy] + oy * f_dlat - rows[0]) / dlat).astype(int)
            ix = np.rint((f_cols[fx] + ox * f_dlon - cols[0]) / dlon).astype(int)
            inside = (iy >= 0) & (iy < out.shape[0]) & (ix >= 0) & (ix < out.shape[1])
            out[iy[inside], ix[inside]] = np.nan
    return out


def to_mercator_rows(
    rows: np.ndarray, arr: np.ndarray
) -> tuple[np.ndarray, float, float]:
    """Resample the latitude axis to equal steps of Web Mercator y.

    Leaflet stretches an image overlay linearly between its projected
    corners, so a lat/lon-regular image is off by 1/cos(lat) across its
    height: 25 % between 40 and 53 degrees north. Rows are re-sampled by
    nearest neighbour at the pitch of the native row nearest the equator, the
    flattest one in that projection: every row of cells is in the image.
    """
    dlat = float(rows[1] - rows[0])
    south = float(rows[0] - dlat / 2)
    north = float(rows[-1] + dlat / 2)

    def merc(lat_deg: float) -> float:
        return float(np.log(np.tan(np.pi / 4 + np.deg2rad(lat_deg) / 2)))

    y0, y1 = merc(south), merc(north)
    flattest = np.deg2rad(min(abs(south), abs(north)) if south * north > 0 else 0.0)
    dy = np.deg2rad(dlat) / np.cos(flattest)
    n = max(1, int(np.ceil((y1 - y0) / dy)))
    ys = y0 + (np.arange(n) + 0.5) * (y1 - y0) / n
    lats = np.rad2deg(2 * np.arctan(np.exp(ys)) - np.pi / 2)
    src = np.clip(np.rint((lats - rows[0]) / dlat).astype(int), 0, rows.size - 1)
    return arr[src], south, north


def encode(arr: np.ndarray) -> np.ndarray:
    px = np.zeros(arr.shape, dtype=np.uint8)
    ok = np.isfinite(arr)
    px[ok] = np.clip(1 + np.rint(arr[ok] * SCALE), 1, 255).astype(np.uint8)
    return px[::-1]  # PNG rows run north to south


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--atlas-dir", type=Path, nargs="+", required=True)
    parser.add_argument(
        "--data-dir",
        type=Path,
        required=True,
        help="laid out as the server's: the atlases, the SHOM and land_mask.npz",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("packages/web/public/methodologie/tidal/raster"),
    )
    parser.add_argument("--days", type=int, default=15)
    args = parser.parse_args(argv)

    from PIL import Image

    mask_mod = _mask_module()
    t0 = time.perf_counter()
    land = server_land_mask(args.data_dir)

    grids = []
    for atlas_dir in args.atlas_dir:
        meta, rows, cols, arr, silent = atlas_grid(atlas_dir, args.days, mask_mod)
        grids.append((meta, rows, cols, fill_pinholes(arr), silent))
        print(
            f"[{meta['atlas']}] {arr.shape[1]}x{arr.shape[0]} px, {int(np.isfinite(arr).sum())} cells, "
            f"max {np.nanmax(arr):.1f} kt ({time.perf_counter() - t0:.0f} s)",
            file=sys.stderr,
        )
    # Cascade order, as the server picks: rank first, then resolution. ATLNE
    # (rank 1) keeps its validity box over Copernicus NWS (rank 0, finer).
    grids.sort(key=lambda g: (-int(g[0].get("rank", 0)), int(g[0]["resolution_m"])))
    # Mosaic: a finer raster fills its holes from the coarser ones, then the
    # coast is cut at the finer pitch, then the coarser rasters are blanked
    # under every finer pixel, so exactly one raster speaks at each point.
    # The land cuts the regridded atlases (MARC), whose regular lattice
    # carries extrapolated values over it, and the coastal ones, which answer
    # around their cells. It is the server's: the bare 1:10M Natural Earth
    # shoreline has the south of the goulet de Brest on land, and a sea cell
    # cut there came back below with the value of a 1.5 km atlas. An open-sea
    # model on its own grid (Copernicus, BSH 926 m) is its own land mask.
    masked = []
    silences = []  # per raster: where it says « unknown », and no other speaks
    for meta, rows, cols, arr, silent in grids:
        regrid = (meta.get("grid") or {}).get("origin") == "regrid"
        if regrid or int(meta.get("rank", 0)) >= 2:
            ashore = server_land(rows, cols, land)
            arr, silent = np.where(ashore, np.nan, arr), silent & ~ashore
        masked.append((meta, rows, cols, arr))
        silences.append(silent & np.isnan(arr))
    grids = masked
    filled = []
    owned = []  # per raster: the atlas's own cells
    borrowed = []  # per raster: pixels that came from a coarser atlas
    for i, (meta, rows, cols, arr) in enumerate(grids):
        own = np.isfinite(arr) | silences[i]
        coarser = [(r, c, a) for _m, r, c, a in grids[i + 1 :]]
        arr = fill_from_coarser(rows, cols, arr, coarser) if coarser else arr
        arr = np.where(silences[i], np.nan, arr)
        filled.append((meta, rows, cols, arr))
        owned.append(own)
        borrowed.append(np.isfinite(arr) & ~own)
    grids = filled
    # Blank each raster under the own cells of the ones ahead in the cascade.
    blanked = []
    for i, (meta, rows, cols, arr) in enumerate(grids):
        ahead = [(grids[j][1], grids[j][2], owned[j]) for j in range(i)]
        blanked.append(blank_under_finer(rows, cols, arr, ahead) if ahead else arr)
    # A borrowed pixel (apron, hole) is kept only where the coarser pixel
    # under it was blanked: the two layers are then exact complements, no
    # gap of basemap, no doubled transparency along the seams.
    final = []
    for i, (meta, rows, cols, arr) in enumerate(grids):
        arr = blanked[i].copy()
        if borrowed[i].any():
            lat_c, lon_c = np.meshgrid(rows, cols, indexing="ij")
            still_under = np.zeros(arr.shape, dtype=bool)
            for _m, c_rows, c_cols, c_arr in [
                (grids[j][0], grids[j][1], grids[j][2], blanked[j])
                for j in range(i + 1, len(grids))
            ]:
                dlat = float(c_rows[1] - c_rows[0])
                dlon = float(c_cols[1] - c_cols[0])
                iy = np.rint((lat_c - c_rows[0]) / dlat).astype(int)
                ix = np.rint((lon_c - c_cols[0]) / dlon).astype(int)
                inside = (
                    (iy >= 0)
                    & (iy < c_arr.shape[0])
                    & (ix >= 0)
                    & (ix < c_arr.shape[1])
                )
                hit = np.zeros(arr.shape, dtype=bool)
                hit[inside] = np.isfinite(c_arr[iy[inside], ix[inside]])
                still_under |= hit
            arr[borrowed[i] & still_under] = np.nan
        final.append((meta, rows, cols, arr))
    grids = final
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for old in args.out_dir.glob("*.png"):
        if not old.stem.startswith(("shom", "smoc")):  # build_source_pictures.py's
            old.unlink()
    from openwind_data.currents.serving_policy import OPEN_SEA_MAX_RANK, weak_tide_kt

    manifest = []
    for (meta, rows, cols, arr), silent in zip(grids, silences, strict=True):
        img, south, north = to_mercator_rows(rows, np.where(silent, 0.0, arr))
        dlon = float(cols[1] - cols[0])
        name = meta["atlas"].lower()
        Image.fromarray(encode(img), mode="L").save(
            args.out_dir / f"{name}.png", optimize=True
        )
        manifest.append(
            {
                "atlas": meta["atlas"],
                "label": meta.get("label") or meta["atlas"],
                "resolution_m": int(meta["resolution_m"]),
                "rank": int(meta.get("rank", 0)),
                **(
                    {"weak_tide_kt": weak_tide_kt(meta["atlas"])}
                    if int(meta.get("rank", 0)) <= OPEN_SEA_MAX_RANK
                    else {}
                ),
                "file": f"raster/{name}.png",
                "bounds": [
                    [south, float(cols[0] - dlon / 2)],
                    [north, float(cols[-1] + dlon / 2)],
                ],
                "scale": SCALE,
                "rows": int(rows.size),
                "cells": int(np.isfinite(arr).sum()),
            }
        )
    manifest.reverse()  # draw order: the last of the cascade first, its head on top
    (args.out_dir / "rasters.json").write_text(
        json.dumps(
            {
                "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "scale": SCALE,
                "method": f"max speed over {args.days} days hourly, all constituents, native pitch, Mercator rows",
                "rasters": manifest,
            },
            ensure_ascii=False,
        )
    )
    total = sum(p.stat().st_size for p in args.out_dir.glob("*.png"))
    print(
        f"{len(manifest)} rasters, {total / 1e3:.0f} kB of PNG in {time.perf_counter() - t0:.0f} s",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
