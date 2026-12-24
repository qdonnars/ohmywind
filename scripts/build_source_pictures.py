#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars
"""The pictures of the two sources that are no atlas: the SHOM and the global model.

The list of sources on /methodologie/courants shows where each one answers,
with its speeds. The atlases have their images (``build_tidal_world_raster.py``);
these two get the same kind of image here, same measure (the fastest hour of
15 days from 1 March 2026, the current as the server adds it up from ``--parts``;
the total of the global model where those do not reach), same encoding (``1 + round(kt * scale)``, 0 where
the source does not answer, Web Mercator rows), listed apart in
``sources.json``: the page reads them only when their row is unfolded.

- ``shom``: each pixel the server calls sea within half a kilometre of a point of the SHOM
  has the speed of the nearest one, as the server serves it.
- ``smoc``: one cell in three of the 1/12 degree grid, each with its own value,
  no mean (the picture is a few hundred pixels wide), and nothing where a
  finer source answers.

And, under ``world``, the global model for the large map, every cell, drawn
under the atlases: Europe at once, the two halves of the world when the reader
goes there. A cell without a current takes the one next to it, never a mean:
along a coast the server reads the nearest cell at sea.

Usage, from ``packages/data-adapters``, after ``fetch_global_max_current.py``
and ``build_tidal_world_raster.py``::

    env -u VIRTUAL_ENV uv run --with pillow \\
        python ../../scripts/build_source_pictures.py --global-max .../global_max.npz \\
        --data-dir <the one build_tidal_world_raster.py was given>
"""

from __future__ import annotations

import argparse
import importlib.util
import json
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime, timedelta
from multiprocessing import get_context
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "packages/web/public/methodologie/tidal/raster"
MS_TO_KN = 1.0 / 0.514444
DAYS = 15
SHOM_KM = 0.5
SHOM_STEP_KM = 0.35
EVERY = 3
# (name, south, north, west, east, scale): the first one is always read.
WORLD = (
    ("smoc_europe", 20.0, 75.0, -45.0, 45.0, 40),
    ("smoc_west", -75.0, 80.0, -181.0, 0.0, 20),
    ("smoc_east", -75.0, 80.0, 0.0, 181.0, 20),
)
# The global picture stops where nobody sails and Mercator stretches.
SMOC_LAT = (-75.0, 80.0)


def _raster_module():
    spec = importlib.util.spec_from_file_location(
        "tidal_raster", HERE / "build_tidal_world_raster.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _km(lat1, lon1, lat2, lon2):
    k = np.cos(np.radians(lat1))
    return 111.195 * np.hypot(lat2 - lat1, (lon2 - lon1) * k)


def shom_grid(data_dir: Path, raster, parts):
    """``(rows, cols, kt)``: the SHOM's own water, NaN elsewhere."""
    from openwind_data.currents.shom_c2d_registry import ShomC2dRegistry

    shom = ShomC2dRegistry.from_directory(data_dir)
    times = hours()
    phases: dict[str, tuple] = {}
    top = np.full(len(shom.lats), np.nan)
    for i in range(len(shom.lats)):
        port = str(shom.ref_port_keys[i])
        if port not in shom.ref_ports:
            continue
        if port not in phases:
            phases[port] = shom.phases(i, times)
        u, v = shom.stream(i, phases[port])
        rest = parts.added(float(shom.lats[i]), float(shom.lons[i]), times) or (0, 0)
        top[i] = float(np.hypot(u + rest[0], v + rest[1]).max())
    lats, lons = np.asarray(shom.lats, float), np.asarray(shom.lons, float)
    dlat = SHOM_STEP_KM / 111.195
    dlon = dlat / np.cos(np.radians(lats.mean()))
    rows = np.arange(lats.min() - 3 * dlat, lats.max() + 4 * dlat, dlat)
    cols = np.arange(lons.min() - 3 * dlon, lons.max() + 4 * dlon, dlon)
    kt = np.full((rows.size, cols.size), np.nan)
    near = np.full(kt.shape, np.inf)
    for lat, lon, speed in zip(lats, lons, top, strict=True):
        if not np.isfinite(speed):
            continue
        r, c = (
            round(float((lat - rows[0]) / dlat)),
            round(float((lon - cols[0]) / dlon)),
        )
        box = np.s_[r - 3 : r + 4, c - 3 : c + 4]
        la, lo = np.meshgrid(rows[r - 3 : r + 4], cols[c - 3 : c + 4], indexing="ij")
        d = _km(la, lo, lat, lon)
        take = (d <= SHOM_KM) & (d < near[box])
        near[box] = np.where(take, d, near[box])
        kt[box] = np.where(take, speed, kt[box])
    kt[raster.server_land(rows, cols, raster.server_land_mask(data_dir))] = np.nan
    return rows, cols, kt


def answered(
    lat: np.ndarray, lon: np.ndarray, picture: Path, entry: dict
) -> np.ndarray:
    """Whether a source ahead of the global model answers at each point."""
    from PIL import Image

    pixels = np.asarray(Image.open(picture))
    (south, west), (north, east) = entry["bounds"]

    def merc(v):
        return np.arcsinh(np.tan(np.radians(v)))

    with np.errstate(invalid="ignore"):
        r = np.floor(
            (merc(north) - merc(lat)) / (merc(north) - merc(south)) * pixels.shape[0]
        )
    c = np.floor((lon - west) / (east - west) * pixels.shape[1])
    inside = (r >= 0) & (r < pixels.shape[0]) & (c >= 0) & (c < pixels.shape[1])
    hit = np.zeros(lat.shape, dtype=bool)
    value = pixels[r[inside].astype(int), c[inside].astype(int)].astype(float)
    hit[inside] = value > 0
    return hit


def hours() -> list[datetime]:
    start = datetime(2026, 3, 1, tzinfo=UTC)
    return [start + timedelta(hours=h) for h in range(24 * DAYS)]


def _row(job: tuple[Path, float, list[float]]) -> list[float]:
    """The strongest current of a line of cells, as the server adds it up."""
    from openwind_data.currents.surface import GlobalParts

    folder, lat, lons = job
    parts, times, out = GlobalParts(folder), hours(), []
    for lon in lons:
        flow = parts.total(lat, lon, times)
        out.append(float(np.nanmax(np.hypot(*flow))) if flow else np.nan)
    return out


def global_max(path: Path, parts_dir: Path):
    """``(lat, lon, kt)``: the sum of the server, else the model's own total."""
    from openwind_data.currents.surface import GlobalParts

    with np.load(path) as z:
        lat, lon = z["lat"].astype(float), z["lon"].astype(float)
        kt = (z["ms"] * MS_TO_KN).astype(float)
    parts = GlobalParts(parts_dir)
    if parts.bounds is None:
        raise SystemExit(f"no parts in {parts_dir}")
    south, west, north, east = parts.bounds
    rows = np.flatnonzero((lat >= south) & (lat <= north))
    cols = np.flatnonzero((lon >= west) & (lon <= east))
    jobs = [(parts_dir, float(lat[r]), lon[cols].tolist()) for r in rows]
    with ProcessPoolExecutor(mp_context=get_context("spawn")) as pool:
        ours = np.array(list(pool.map(_row, jobs, chunksize=4)))
    here = np.ix_(rows, cols)
    kt[here] = np.where(np.isfinite(ours) & np.isfinite(kt[here]), ours, kt[here])
    return lat, lon, kt


def global_grid(lat, lon, kt, out: Path, ahead: list[dict]):
    keep = (lat >= SMOC_LAT[0]) & (lat <= SMOC_LAT[1])
    lat, kt = lat[keep][1::EVERY], kt[keep][1::EVERY, 1::EVERY].copy()
    lon = lon[1::EVERY]
    la, lo = np.meshgrid(lat, lon, indexing="ij")
    for entry in ahead:
        kt[answered(la, lo, out.parent / entry["file"], entry)] = np.nan
    return lat, lon, kt


def beside_the_coast(kt: np.ndarray) -> np.ndarray:
    """One ring of cells along the coasts, each with its nearest neighbour's value."""
    out = kt.copy()
    k = float(np.cos(np.radians(50.0)))
    steps = [(r, c) for r in (-1, 0, 1) for c in (-1, 0, 1) if (r, c) != (0, 0)]
    for r, c in sorted(steps, key=lambda s: np.hypot(s[0], s[1] * k)):
        beside = np.roll(kt, (r, c), axis=(0, 1))
        if r:
            beside[0 if r > 0 else -1] = np.nan
        take = np.isnan(out) & np.isfinite(beside)
        out[take] = beside[take]
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--global-max", type=Path, required=True)
    p.add_argument(
        "--parts", type=Path, required=True, help="as build_tidal_world_raster.py"
    )
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, default=OUT)
    a = p.parse_args()

    from openwind_data.currents.surface import GlobalParts
    from PIL import Image

    raster = _raster_module()
    ahead = json.loads((a.out_dir / "rasters.json").read_text())["rasters"]
    entries: list[dict] = []
    world: list[dict] = []

    def write(name: str, rows, cols, kt, into=entries, scale=raster.SCALE) -> None:
        img, south, north = raster.to_mercator_rows(rows, kt)
        half = float(cols[1] - cols[0]) / 2
        file = a.out_dir / f"{name}.png"
        px = np.zeros(img.shape, dtype=np.uint8)
        ok = np.isfinite(img)
        px[ok] = np.clip(1 + np.rint(img[ok] * scale), 1, 255).astype(np.uint8)
        Image.fromarray(px[::-1], mode="L").save(file, optimize=True)
        into.append(
            {
                "atlas": name.split("_")[0],
                "file": f"raster/{name}.png",
                "bounds": [
                    [south, float(cols[0]) - half],
                    [north, float(cols[-1]) + half],
                ],
                "scale": scale,
                # Its cells are drawn from close; the SHOM has points, not cells.
                **({} if name == "shom" else {"rows": len(rows)}),
            }
        )
        print(
            name,
            img.shape,
            f"{np.nanmax(kt):.1f} kt",
            f"{file.stat().st_size / 1e3:.0f} kB",
        )

    write("shom", *shom_grid(a.data_dir, raster, GlobalParts(a.parts)))
    lat, lon, kt = global_max(a.global_max, a.parts)
    write("smoc", *global_grid(lat, lon, kt, a.out_dir, [*ahead, entries[0]]))
    kt = beside_the_coast(kt)
    for name, south, north, west, east, scale in WORLD:
        rows = (lat >= south) & (lat <= north)
        cols = (lon >= west) & (lon < east)
        write(name, lat[rows], lon[cols], kt[np.ix_(rows, cols)], world, scale)
    (a.out_dir / "sources.json").write_text(
        json.dumps({"rasters": entries, "world": world}) + "\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
