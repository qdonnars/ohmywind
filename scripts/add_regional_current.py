#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Give the buoys the general circulation the server would use where they are.

Reads the evaluation set of ``build_buoy_benchmark.py`` and writes the same
table where the regional models of ``fetch_global_parts.REGIONAL`` speak: their
current less the global tide, brought to the global grid by the same function,
in place of the global model's. A row of such a sea from before the regional
archive starts is left out: its weight would be that of another model.

    python scripts/add_regional_current.py build/bouees/buoys.parquet \\
        --out build/bouees/buoys-served.parquet

Needs a Copernicus Marine account in the environment. To try a model, add it to
``REGIONAL`` and run this, then ``build_weight_grid.py`` on both tables.
"""

from __future__ import annotations

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import polars as pl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages/hf-space"))

from fetch_global_parts import MS_TO_KT, REGIONAL, SLOW_STEP_H, Regional, to_nodes

NODE = 1 / 12
PIECE_S = 5 * 86400
JOBS = 6


def regional_at(model: Regional, d: pl.DataFrame) -> np.ndarray:
    """The model's current at each row, tide included, in knots; NaN without one."""
    import copernicusmarine as cm

    ds = cm.open_dataset(dataset_id=model.dataset, service="arco-time-series", chunk_size_limit=0)
    hours = ds.time.values.astype("datetime64[s]").astype("int64")
    t, lat, lon = (d[k].to_numpy() for k in ("time", "lat", "lon"))
    out = np.full((len(d), 2), np.nan)
    step = SLOW_STEP_H * 3600

    def one(rows: np.ndarray) -> None:
        y, x = lat[rows] / NODE, lon[rows] / NODE
        to_lat = np.arange(np.floor(y.min()), np.floor(y.max()) + 2) * NODE
        to_lon = np.arange(np.floor(x.min()), np.floor(x.max()) + 2) * NODE
        box = ds.sel(
            latitude=slice(to_lat[0] - NODE, to_lat[-1] + NODE),
            longitude=slice(to_lon[0] - NODE, to_lon[-1] + NODE),
        )
        k = t[rows] // step
        first = max((k.min() * step - 3600 - hours[0]) // 3600, 0)
        box = box.isel(time=slice(first, (k.max() + 1) * step // 3600 - hours[0] // 3600 + 1))
        if not box.sizes["latitude"] or not box.sizes["longitude"] or box.sizes["time"] < 4:
            return
        at = box.time.values.astype("datetime64[s]").astype("int64")
        bring = to_nodes(
            box.latitude.values.astype(float),
            box.longitude.values.astype(float),
            to_lat,
            to_lon,
            NODE,
        )
        fields = {name: box[name].values for name in ("uo", "vo")}
        # The instants the server keeps, each the mean of the hours around it.
        steps = np.arange(k.min(), k.max() + 2)
        j, i = (np.floor(v).astype(int) for v in (y, x))
        wy, wx, wt = y - j, x - i, t[rows] / step - k
        j, i = j - round(to_lat[0] / NODE), i - round(to_lon[0] / NODE)
        for c, name in enumerate(("uo", "vo")):
            seen = np.full((len(steps), len(to_lat), len(to_lon)), np.nan)
            for n, s in enumerate(steps * step):
                h = int((s - at[0]) // 3600)
                if 1 <= h < len(at):
                    seen[n] = bring((fields[name][h - 1] + fields[name][h]) / 2)
            total, water = np.zeros(len(rows)), np.zeros(len(rows))
            for dj, a in ((0, 1 - wy), (1, wy)):
                for di, b in ((0, 1 - wx), (1, wx)):
                    n = k - steps[0]
                    v = seen[n, j + dj, i + di] * (1 - wt) + seen[n + 1, j + dj, i + di] * wt
                    wet = np.isfinite(v)
                    total += np.where(wet, np.nan_to_num(v) * a * b, 0)
                    water += np.where(wet, a * b, 0)
            with np.errstate(invalid="ignore", divide="ignore"):
                out[rows, c] = np.where(water > 0, total / water, np.nan) * MS_TO_KT

    _, buoy = np.unique(d["platform"].to_numpy(), return_inverse=True)
    good = np.flatnonzero((t >= hours[0] + step) & (t < hours[-1] - step))
    good = good[np.lexsort((t[good], buoy[good]))]
    cuts = np.flatnonzero(np.diff(buoy[good] * 1_000_000 + t[good] // PIECE_S)) + 1
    if len(good):
        with ThreadPoolExecutor(JOBS) as pool:
            list(pool.map(one, np.split(good, cuts)))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("buoys", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    d = pl.read_parquet(args.buoys)
    general = d.select("u_general", "v_general").to_numpy().astype(np.float64).copy()
    tide = d.select("u_tide", "v_tide").to_numpy().astype(np.float64)
    lat, lon = d["lat"].to_numpy(), d["lon"].to_numpy()
    keep = np.ones(len(d), bool)
    for model in REGIONAL:
        near = np.flatnonzero(
            (lat >= model.south)
            & (lat <= model.north)
            & (lon > model.fade[0])
            & (lon <= model.east)
        )
        share = np.zeros(len(d))
        share[near] = [
            model.share(np.array([a]), np.array([b]))[0, 0]
            for a, b in zip(lat[near], lon[near], strict=True)
        ]
        here = share > 0
        flow = regional_at(model, d.filter(pl.Series(here))) - tide[here]
        known = np.isfinite(flow).all(1)
        mix = share[here][:, None]
        general[here] += mix * (np.nan_to_num(flow) - general[here])
        keep[here] = known
        print(f"{model.ident}: {known.sum()} of {here.sum()} rows")
    d.with_columns(
        pl.Series("u_general", general[:, 0]), pl.Series("v_general", general[:, 1])
    ).filter(pl.Series(keep)).write_parquet(args.out)


if __name__ == "__main__":
    main()
