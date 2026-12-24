#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""How open the water is and how far the shore, for ``currents.surface``.

The global model's cell is eight kilometres wide and knows nothing of a
roadstead. This grid does: from the OSM land polygons (osmdata.openstreetmap.de,
split, EPSG:4326, the zip ``build_land_tiles.py`` reads), at each fiftieth of a
degree,

- ``distance``: kilometres to the nearest land, up to 10;
- ``openness``: share of the directions along which 20 km of water lie free. A
  straight coast has a half, the middle of the Rade de Brest a tenth.

    uv run --no-project --with rasterio --with pyogrio --with shapely --with scipy \\
        scripts/build_shore_grid.py --zip land-polygons-split-4326.zip \\
        --out packages/data-adapters/src/openwind_data/currents/data/shore.npz
"""

from __future__ import annotations

import argparse
import json
import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

AREA = (27.0, -32.0, 66.0, 42.0)  # south, west, north, east: fetch_global_parts.AREA
STEP = 0.02
FINE = 4  # raster pixels per step
REACH_KM, SHORE_KM = 20.0, 10.0
DIRECTIONS = 48
KM_PER_DEG = 111.2
_ZIP = ""


def raster(south: float, west: float, north: float, east: float) -> np.ndarray:
    """Land on ``FINE`` pixels a step, row 0 at the south."""
    import pyogrio
    from rasterio.features import rasterize
    from rasterio.transform import from_origin

    res = STEP / FINE
    shape = round((north - south) / res), round((east - west) / res)
    polygons = pyogrio.read_dataframe(
        f"/vsizip/{_ZIP}/land-polygons-split-4326/land_polygons.shp",
        bbox=(west, south, east, north),
        columns=[],
    ).geometry
    if len(polygons) == 0:
        return np.zeros(shape, bool)
    return rasterize(
        polygons,
        out_shape=shape,
        transform=from_origin(west, north, res, res),
        dtype=np.uint8,
    )[::-1].astype(bool)


def band(job: tuple[float, float, float, float]) -> tuple[np.ndarray, np.ndarray]:
    """One rectangle of the grid: nodes ``south + k STEP``, upper bounds excluded."""
    from scipy.ndimage import distance_transform_edt

    south, west, north, east = job
    cos = math.cos(math.radians((south + north) / 2))
    pad_lat = math.ceil(REACH_KM / KM_PER_DEG / STEP + 1) * STEP
    pad_lon = math.ceil(REACH_KM / KM_PER_DEG / cos / STEP + 1) * STEP
    land = raster(south - pad_lat, west - pad_lon, north + pad_lat, east + pad_lon)
    n_lat, n_lon = round((north - south) / STEP), round((east - west) / STEP)
    if not land.any():
        return np.full((n_lat, n_lon), SHORE_KM), np.ones((n_lat, n_lon))
    res = STEP / FINE
    km = distance_transform_edt(~land, sampling=(res * KM_PER_DEG, res * KM_PER_DEG * cos))
    j0, i0 = round(pad_lat / res), round(pad_lon / res)
    # A node is the corner of four pixels: take the one north-east of it.
    jj, ii = j0 + FINE * np.arange(n_lat), i0 + FINE * np.arange(n_lon)
    near = km[np.ix_(jj, ii)]
    openness = np.where(near > 0, 1.0, 0.0)
    rows, cols = np.nonzero((near > 0) & (near < REACH_KM))
    if len(rows):
        steps = np.arange(res * KM_PER_DEG / 2, REACH_KM, res * KM_PER_DEG / 2)
        free = np.zeros(len(rows))
        for a in np.arange(DIRECTIONS) * 2 * math.pi / DIRECTIONS:
            dj = np.rint(np.cos(a) * steps / (res * KM_PER_DEG)).astype(int)
            di = np.rint(np.sin(a) * steps / (res * KM_PER_DEG * cos)).astype(int)
            blocked = np.zeros(len(rows), bool)
            for y, x in zip(dj, di, strict=True):
                blocked |= land[jj[rows] + y, ii[cols] + x]
            free += ~blocked
        openness[rows, cols] = free / DIRECTIONS
    return np.minimum(near, SHORE_KM), openness


def _start(path: str) -> None:
    global _ZIP
    _ZIP = path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--zip", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=8)
    args = ap.parse_args()
    south, west, north, east = AREA
    n_lat, n_lon = round((north - south) / STEP) + 1, round((east - west) / STEP) + 1
    tile_lat, tile_lon = 50, 200
    jobs, places = [], []
    for j in range(0, n_lat, tile_lat):
        for i in range(0, n_lon, tile_lon):
            h, w = min(tile_lat, n_lat - j), min(tile_lon, n_lon - i)
            lo, le = south + j * STEP, west + i * STEP
            jobs.append((lo, le, lo + h * STEP, le + w * STEP))
            places.append((slice(j, j + h), slice(i, i + w)))
    distance = np.zeros((n_lat, n_lon), np.uint8)
    openness = np.zeros((n_lat, n_lon), np.uint8)
    with ProcessPoolExecutor(args.jobs, initializer=_start, initargs=(str(args.zip),)) as pool:
        for where, (km, share) in zip(places, pool.map(band, jobs, chunksize=4), strict=True):
            distance[where] = np.rint(km / SHORE_KM * 100)
            openness[where] = np.rint(share * 100)
    meta = {
        "version": 1,
        "lat0": south,
        "lon0": west,
        "step_deg": STEP,
        "distance_km_per_unit": SHORE_KM / 100,
        "source": "OpenStreetMap contributors, ODbL (osmdata.openstreetmap.de land polygons)",
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(args.out, distance=distance, openness=openness, meta=json.dumps(meta))
    print(args.out, distance.shape, f"{args.out.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
