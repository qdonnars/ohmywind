#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The weights of the surface current, place by place, for ``currents.surface``.

    A(x) x general circulation + B(x) x wave drift + tide = measured + residual

A and B are two maps over the sea. Both are found at once, on every surface
buoy of the evaluation set, by making as small as possible the sum of

- the squared residual, each buoy counting as the root of its hours;
- ``SMOOTH`` x the squared difference between neighbouring cells, at sea only:
  the Mediterranean and the Atlantic talk to each other through Gibraltar, not
  across Spain;
- where the general circulation changes model (Gibraltar, the Dardanelles) the
  two seas are apart: a weight belongs to the model it was fitted on;
- close to the coast that continuity is loose: the water changes there within a
  few miles, and the buoys left aside prefer it (1 % less error between 20 and
  50 km from the shore, nothing lost elsewhere);
- a pull towards the default weights, felt over ``RETURN_KM``: a cell without a
  buoy takes the value of its neighbours, and far from any buoy the default:
  the mean over the buoys of its sea.

The tide keeps a weight of one. Left free the buoys would lower it to 0.75 at
the Raz de Sein, where next to none goes: they must not weaken the SHOM there.

    python scripts/build_weight_grid.py build/bouees/buoys-served.parquet \\
        --atlases <atlas dir> --ocean build/natural_earth/ne_10m_ocean.geojson \\
        --out packages/data-adapters/src/openwind_data/currents/weights.npz \\
        --report docs/tidal-world/surface-weights.json

The table is the one of ``add_regional_current.py``. The report judges the maps on
buoys, then on whole areas of 4 by 5 degrees, that did not take part in the fit.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import geopandas
import numpy as np
import polars as pl
import scipy.sparse as sp
from fit_current_weights import Set, cascade_tide
from rasterio.features import rasterize
from rasterio.transform import from_origin
from scipy.ndimage import distance_transform_edt
from scipy.sparse.linalg import splu

# South, west, north, east: a cell more than fetch_global_parts.AREA each way.
AREA, STEP = (26.0, -33.0, 67.0, 43.0), 0.5
DEFAULTS = (0.6, 0.7)
SMOOTH, RETURN_KM = 10.0, 600.0
# Continuity counts for this much between points closer to the shore than that.
LOOSE, LOOSE_KM = 0.03, 50.0
FOLDS = 5
KM_PER_DEG = 111.2
UNITS = 10_000


def sea_of(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    """1 where the regional model of the Mediterranean gives the current, else 0."""
    med = (lat > 30) & (lat < 46) & (lon > -6.2) & (lon < 36.5)
    biscay, black_sea = (lat > 42.5) & (lon < 0), (lat > 40.2) & (lon > 26.3)
    return (med & ~biscay & ~black_sea).astype(int)


class Maps:
    """Two unknowns per cell at sea, and the rows of the buoys that see them."""

    def __init__(self, d: pl.DataFrame, tide: np.ndarray, ocean: Path) -> None:
        south, west, north, east = AREA
        ny, nx = round((north - south) / STEP) + 1, round((east - west) / STEP) + 1
        self.lat, self.lon = d["lat"].to_numpy(), d["lon"].to_numpy()
        self.rows = Set(d, tide)
        fine = 10
        water = rasterize(
            geopandas.read_file(ocean).geometry,
            out_shape=(ny * fine, nx * fine),
            transform=from_origin(west - STEP / 2, north + STEP / 2, STEP / fine, STEP / fine),
            dtype=np.uint8,
        )[::-1]
        y, x = (self.lat - south) / STEP, (self.lon - west) / STEP
        self.sea = water.reshape(ny, fine, nx, fine).mean((1, 3)) > 0.05
        self.sea[np.round(y).astype(int), np.round(x).astype(int)] = True
        node = np.full(self.sea.shape, -1)
        node[self.sea] = np.arange(self.sea.sum())
        self.n = int(self.sea.sum())
        self.at = self._bilinear(node, y, x)
        at_lat, at_lon = np.mgrid[0:ny, 0:nx] * STEP + np.array([south, west])[:, None, None]
        self.of = sea_of(at_lat, at_lon)
        self.row_of = sea_of(self.lat, self.lon)
        cos = np.cos(np.radians(south + STEP * np.arange(ny)))[:, None] * np.ones((1, nx))
        # Kilometres to the shore, on the fine grid, longitudes at mid-area.
        a_cell = STEP / fine * KM_PER_DEG
        far = distance_transform_edt(
            np.pad(water, 1), sampling=(a_cell, a_cell * np.cos(np.radians((south + north) / 2)))
        )[1:-1, 1:-1]
        self.shore_km = far[
            np.round(y * fine).astype(int) + fine // 2, np.round(x * fine).astype(int) + fine // 2
        ]
        middle = fine // 2
        self.loose = far[middle::fine, middle::fine] < LOOSE_KM
        self.everywhere = self._continuity(
            np.arange(node.size).reshape(node.shape), cos, apart=False
        )
        self.pull = self._continuity(node, cos) + sp.diags(
            (((STEP * KM_PER_DEG) ** 2) * cos)[self.sea] / RETURN_KM**2
        )

    def _bilinear(self, node: np.ndarray, y: np.ndarray, x: np.ndarray) -> sp.csr_matrix:
        j, i = np.floor(y).astype(int), np.floor(x).astype(int)
        row, col, val = [], [], []
        for dj, wy in ((0, 1 - (y - j)), (1, y - j)):
            for di, wx in ((0, 1 - (x - i)), (1, x - i)):
                cell = node[j + dj, i + di]
                wet = cell >= 0
                row.append(np.flatnonzero(wet))
                col.append(cell[wet])
                val.append((wy * wx)[wet])
        m = sp.csr_matrix(
            (np.concatenate(val), (np.concatenate(row), np.concatenate(col))),
            shape=(len(y), self.n),
        )
        return sp.diags(1 / np.asarray(m.sum(1)).ravel()) @ m

    def _continuity(
        self, node: np.ndarray, cos: np.ndarray, *, apart: bool = True
    ) -> sp.csr_matrix:
        a = np.concatenate([node[:, :-1].ravel(), node[:-1].ravel()])
        b = np.concatenate([node[:, 1:].ravel(), node[1:].ravel()])
        w = np.concatenate([(1 / cos)[:, :-1].ravel(), cos[:-1].ravel()])
        both = (a >= 0) & (b >= 0)
        if apart:
            both &= np.concatenate(
                [
                    (self.of[:, :-1] == self.of[:, 1:]).ravel(),
                    (self.of[:-1] == self.of[1:]).ravel(),
                ]
            )
            loose = np.concatenate(
                [
                    (self.loose[:, :-1] | self.loose[:, 1:]).ravel(),
                    (self.loose[:-1] | self.loose[1:]).ravel(),
                ]
            )
            w = np.where(loose, LOOSE, 1.0) * w
        a, b, w = a[both], b[both], np.sqrt(w[both])
        edge = np.arange(len(a))
        d = sp.csr_matrix(
            (np.r_[w, -w], (np.r_[edge, edge], np.r_[a, b])), shape=(len(a), node.max() + 1)
        )
        return d.T @ d

    def solve(self, mask: np.ndarray) -> np.ndarray:
        """The two maps, a value per cell at sea, from the rows of ``mask``."""
        s = self.rows
        parts = s.x[mask][:, :, 1:]
        base = np.stack([DEFAULTS, self.mean(mask & (self.row_of == 1))])
        start = base[self.of[self.sea]].T
        left = s.obs[mask] - s.x[mask][:, :, 0]
        left -= np.einsum("icp,ip->ic", parts, (self.at[mask] @ start.T))
        at, w = self.at[mask], sp.diags(s.w[mask])
        h = sp.block_diag([SMOOTH * self.pull] * 2).tocsc()
        g = np.zeros(2 * self.n)
        for comp in (0, 1):
            m = sp.hstack([sp.diags(parts[:, comp, k]) @ at for k in (0, 1)]).tocsr()
            h = h + m.T @ w @ m
            g += m.T @ (s.w[mask] * left[:, comp])
        found = splu(h.tocsc()).solve(g).reshape(2, self.n) + start
        # A part never counts for more than the model gives, nor against it.
        return np.clip(found, 0.0, 1.0)

    def mean(self, mask: np.ndarray) -> np.ndarray:
        """One pair of weights for the rows of ``mask``, none of them negative."""
        pair = self.rows.fit(mask, whole_tide=True)
        if pair.min() < 0:
            s, k = self.rows, int(pair.argmax())
            x, y = s.x[mask][:, :, 1 + k], s.obs[mask] - s.x[mask][:, :, 0]
            pair = np.zeros(2)
            pair[k] = (s.w[mask, None] * x * y).sum() / (s.w[mask, None] * x * x).sum()
        return pair

    def with_land(self, values: np.ndarray) -> np.ndarray:
        """The map with its land cells filled by the same continuity: a point by
        the shore reads them too, and must not see a step."""
        sea = self.sea.ravel()
        grid = np.empty(sea.shape)
        grid[sea] = values
        rows = self.everywhere[~sea]
        grid[~sea] = splu(rows[:, ~sea].tocsc()).solve(-(rows[:, sea] @ values))
        return grid.reshape(self.sea.shape)

    def unseen(self, fold: np.ndarray) -> np.ndarray:
        """The current at each row from maps that did not see it."""
        x, out = self.rows.x, np.empty_like(self.rows.obs)
        for k in np.unique(fold):
            here = fold == k
            a, b = (self.at[here] @ m for m in self.solve(~here))
            out[here] = x[here, :, 0] + a[:, None] * x[here, :, 1] + b[:, None] * x[here, :, 2]
        return out


def report(maps: Maps) -> dict:
    s = maps.rows
    rng = np.random.default_rng(0)
    block = (np.floor(maps.lat / 4) * 1000 + np.floor(maps.lon / 5)).astype(int)
    _, block = np.unique(block, return_inverse=True)
    pair = np.stack([DEFAULTS, maps.mean(maps.row_of == 1)])
    print("means:", pair.round(2).tolist())
    fixed = s.x[:, :, 0] + np.einsum("icp,ip->ic", s.x[:, :, 1:], pair[maps.row_of])
    candidates = {
        "tide alone": s.x[:, :, 0],
        "global model": s.model,
        "one weight for each sea": fixed,
        "maps, buoys left aside": maps.unseen(rng.integers(0, FOLDS, s.n)[s.buoy]),
        "maps, areas left aside": maps.unseen((rng.permutation(block.max() + 1) % FOLDS)[block]),
    }
    groups = {"all": np.ones(len(s.obs), bool)}
    groups |= {str(r): s.region == r for r in np.unique(s.region)}
    out = {}
    for name, mask in groups.items():
        buoys = len(np.unique(s.buoy[mask]))
        if buoys < 10:
            continue
        out[name] = {"buoys": buoys, "hours": int(mask.sum())}
        print(f"{name}: {buoys} buoys")
        for label, current in candidates.items():
            score = s.score(mask, current, fixed)
            score["vs_one_weight_pct"] = score.pop("vs_model_pct")
            score["vs_one_weight_95"] = score.pop("vs_model_95")
            out[name][label] = score
            print(f"    {label:24s} {score}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("buoys", type=Path)
    ap.add_argument("--atlases", type=Path, required=True, help="the directory the server reads")
    ap.add_argument("--ocean", type=Path, required=True, help="Natural Earth 10 m ocean, GeoJSON")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--report", type=Path, required=True)
    args = ap.parse_args()
    south, west, north, east = AREA
    d = pl.read_parquet(args.buoys).filter(
        # No drogue date and a sensor under a metre: a surface drifter (CODE).
        (pl.col("drogue") == 0) | ((pl.col("drogue") == -1) & (pl.col("depth_m").abs() <= 1.5)),
        pl.col("lat").is_between(south + 1, north - 1),
        pl.col("lon").is_between(west + 1, east - 1),
    )
    tide, _ = cascade_tide(d, args.atlases)
    known = np.isfinite(tide).all(1)
    maps = Maps(d.filter(pl.Series(known)), tide[known], args.ocean)
    scores = report(maps)
    args.report.write_text(json.dumps(scores, indent=1) + "\n")
    found = maps.solve(np.ones(len(maps.rows.obs), bool))
    grids = {}
    for name, values in zip(("general", "waves"), found, strict=True):
        grids[name] = np.rint(maps.with_land(values) * UNITS).astype(np.uint16)
        print(name, "from", values.min().round(2), "to", values.max().round(2))
    meta = {"lat0": south, "lon0": west, "step_deg": STEP, "units": UNITS}
    np.savez_compressed(args.out, **grids, meta=json.dumps(meta))


if __name__ == "__main__":
    main()
