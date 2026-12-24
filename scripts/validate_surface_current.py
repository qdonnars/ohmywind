#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Would the surface current have been right where no buoy ever went?

Every buoy is predicted by weights that never saw it, then compared with what
it measured. Five trials, each able to prove the method wrong:

- ``removed``: the buoy goes, with every other one that passed within so many
  kilometres of its track, and the weights are interpolated from what is left;
- ``halves``: the weights of a buoy's first half against those of the maps;
- ``future``: the weights of the past judge the buoys launched later;
- ``plugged``: the weights are fitted with the tide of the global model, then
  a local tide replaces it without a new fit;
- ``oceans``: one pair of weights, fitted on all the other oceans.

    python scripts/validate_surface_current.py build/bouees/buoys-served.parquet \\
        --world build/bouees/buoys.parquet --atlases <atlas dir> \\
        --ocean build/natural_earth/ne_10m_ocean.geojson \\
        --out packages/web/src/content/recherche/courant-sans-bouee.json

The default weights too are refitted without what was removed: those of
``build_weight_grid`` were chosen on all the buoys. Two minutes on
sixteen cores. The report is what the article of /libramer/recherche shows.
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import get_context
from pathlib import Path

import build_weight_grid as grid
import numpy as np
import polars as pl
from fit_current_weights import Set, cascade_tide
from scipy.spatial import cKDTree

RADII_KM = (0, 50, 100, 200, 400, 800)
EARTH_KM = 6371.0
FOLDS = 10
MIN_HALVES_H = 240
FUTURE = (2024, 2025)
FAMILIES = ("cmems_nws", "marc", "bsh")
EUROPE = ("europe_nord", "iberie_canaries", "mediterranee_est", "mediterranee_ouest")


class Fair(grid.Maps):
    """The maps of the server, their defaults drawn from the same rows only."""

    def solve(self, mask: np.ndarray) -> np.ndarray:
        kept, grid.DEFAULTS = grid.DEFAULTS, tuple(self.mean(mask & (self.row_of == 0)))
        try:
            return super().solve(mask)
        finally:
            grid.DEFAULTS = kept

    def one_each(self, mask: np.ndarray) -> np.ndarray:
        """A single pair of weights for each of the two seas."""
        return np.stack([self.mean(mask & (self.row_of == sea)) for sea in (0, 1)])

    def weights(self, maps: np.ndarray, here: np.ndarray) -> np.ndarray:
        return np.stack([self.at[here] @ values for values in maps], 1)


def surface(path: Path, *, europe: bool) -> pl.DataFrame:
    d = pl.read_parquet(path).filter(
        (pl.col("drogue") == 0) | ((pl.col("drogue") == -1) & (pl.col("depth_m").abs() <= 1.5))
    )
    if not europe:
        return d
    south, west, north, east = grid.AREA
    return d.filter(
        pl.col("lat").is_between(south + 1, north - 1),
        pl.col("lon").is_between(west + 1, east - 1),
    )


def current(x: np.ndarray, weights: np.ndarray) -> np.ndarray:
    pairs = np.broadcast_to(weights, (len(x), 2))
    return x[:, :, 0] + np.einsum("icp,ip->ic", x[:, :, 1:], pairs)


def judged(s: Set, mask: np.ndarray, candidate: np.ndarray, against: np.ndarray) -> dict:
    r = s.score(mask, candidate, against)
    return {
        "error": r["error_kt"],
        "change": r["vs_model_pct"],
        "change95": r["vs_model_95"],
        "wrong": r["wrong_way_pct"],
        "peaks": r["peaks_pct"],
    }


def _start(d: pl.DataFrame, tide: np.ndarray, ocean: Path) -> None:
    global MAPS, TRACKS
    MAPS = Fair(d, tide, ocean)
    la, lo = np.radians(MAPS.lat), np.radians(MAPS.lon)
    at = EARTH_KM * np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], 1)
    TRACKS = [cKDTree(at[MAPS.rows.buoy == b][::3]) for b in range(MAPS.rows.n)]


def _without(b: int) -> tuple[int, list[tuple[np.ndarray, np.ndarray]]]:
    s = MAPS.rows
    here = s.buoy == b
    near = np.array([other.query(TRACKS[b].data)[0].min() for other in TRACKS])
    out = []
    for km in RADII_KM:
        gone = near <= km if km else np.zeros(s.n, bool)
        gone[b] = True
        kept = ~gone[s.buoy]
        by_place = MAPS.weights(MAPS.solve(kept), here)
        out.append(
            (
                current(s.x[here], by_place),
                current(s.x[here], MAPS.one_each(kept)[MAPS.row_of[here]]),
            )
        )
    return b, out


def removed(maps: Fair, d: pl.DataFrame, tide: np.ndarray, ocean: Path) -> tuple[dict, np.ndarray]:
    s = maps.rows
    by_place = np.zeros((len(RADII_KM), *s.obs.shape))
    one_each = by_place.copy()
    # Not forked: polars deadlocks in a copy of a process that has used it.
    with get_context("spawn").Pool(initializer=_start, initargs=(d, tide, ocean)) as pool:
        for b, out in pool.imap_unordered(_without, range(s.n)):
            for r, (a, o) in enumerate(out):
                by_place[r, s.buoy == b], one_each[r, s.buoy == b] = a, o
    everything = np.ones(len(s.obs), bool)
    rows = [
        {"km": km}
        | judged(s, everything, by_place[r], s.model)
        | {"one_each": judged(s, everything, by_place[r], one_each[r])["change"]}
        for r, km in enumerate(RADII_KM)
    ]

    def mean_of(b: int, c: np.ndarray) -> float:
        here = s.buoy == b
        return float(np.hypot(*(s.obs[here] - c[here]).T).mean())

    worse = [mean_of(b, by_place[0]) > mean_of(b, s.model) for b in range(s.n)]
    own = np.zeros_like(s.obs)
    for b in range(s.n):
        here = s.buoy == b
        own[here] = current(s.x[here], s.fit(here, whole_tide=True))
    return {
        "buoys": s.n,
        "hours": len(s.obs),
        "tide_alone": judged(s, everything, s.x[:, :, 0], s.model),
        "global_model": judged(s, everything, s.model, s.model),
        "unweighted": judged(s, everything, s.x.sum(2), s.model),
        "own_weights": judged(s, everything, own, s.model),
        "worse_than_model_pct": round(100 * float(np.mean(worse))),
        "rows": rows,
    }, by_place[0]


def halves(maps: Fair, d: pl.DataFrame, unseen: np.ndarray) -> dict:
    """Is the right weight a matter of place? The first half of a buoy's life
    judges the second, against the maps that never saw the buoy."""
    s, when = maps.rows, d["time"].to_numpy()
    second, own = np.zeros(len(when), bool), np.zeros_like(s.obs)
    for b in range(s.n):
        rows = np.flatnonzero(s.buoy == b)
        if len(rows) < MIN_HALVES_H:
            continue
        rows = rows[np.argsort(when[rows])]
        early, late = np.zeros(len(when), bool), rows[len(rows) // 2 :]
        early[rows[: len(rows) // 2]] = True
        own[late] = current(s.x[late], np.clip(s.fit(early, whole_tide=True), 0, 1))
        second[late] = True
    return {
        "buoys": len(np.unique(s.buoy[second])),
        "own_first_half": judged(s, second, own, s.model),
        "maps_without_it": judged(s, second, unseen, s.model),
    }


def future(maps: Fair, d: pl.DataFrame, unseen: np.ndarray) -> list[dict]:
    """Atlantic and north: the regional model of the Mediterranean is too recent."""
    s, north, med = maps.rows, maps.row_of == 0, maps.row_of == 1
    when = d["time"].to_numpy()
    first, last = np.full(s.n, 2**62), np.zeros(s.n, np.int64)
    np.minimum.at(first, s.buoy, when)
    np.maximum.at(last, s.buoy, when)
    out = []
    for year in FUTURE:
        limit = int(np.datetime64(f"{year}-01-01", "s").astype(np.int64))
        past, later = north & (last < limit)[s.buoy], north & (first >= limit)[s.buoy]
        c = np.zeros_like(s.obs)
        c[later] = current(s.x[later], maps.weights(maps.solve(past | med), later))
        out.append(
            {
                "year": year,
                "fitted_on": len(np.unique(s.buoy[past])),
                "judged_on": len(np.unique(s.buoy[later])),
                "past": judged(s, later, c, s.model),
                "all_others": judged(s, later, unseen, s.model),
            }
        )
    return out


def plugged(maps: Fair, d: pl.DataFrame, source: np.ndarray, ocean: Path) -> dict:
    s = maps.rows
    general = Fair(d, d.select("u_tide", "v_tide").to_numpy().astype(np.float64), ocean)
    fold = (np.random.default_rng(0).permutation(s.n) % FOLDS)[s.buoy]
    before, after = np.empty_like(s.obs), np.empty_like(s.obs)
    for k in range(FOLDS):
        here = fold == k
        w = general.weights(general.solve(~here), here)
        before[here], after[here] = current(general.rows.x[here], w), current(s.x[here], w)
    refitted = maps.unseen(fold)
    local = source != "smoc"
    groups = {"all": local, "strong": local & (np.hypot(*s.x[:, :, 0].T) >= 0.5)}
    groups |= {name: np.char.startswith(source, name) for name in FAMILIES}
    return {
        name: {
            "buoys": len(np.unique(s.buoy[mask])),
            "before": judged(s, mask, before, before),
            "after": judged(s, mask, after, before),
            "refitted": judged(s, mask, refitted, before),
        }
        for name, mask in groups.items()
    }


def oceans(d: pl.DataFrame) -> dict:
    s = Set(d, d.select("u_tide", "v_tide").to_numpy())
    others = s.unseen(whole_tide=True)
    groups = {"all": np.ones(len(d), bool), "outside_europe": ~np.isin(s.region, EUROPE)}
    groups |= {str(r): s.region == r for r in np.unique(s.region)}
    return {
        name: {"buoys": len(np.unique(s.buoy[mask]))} | judged(s, mask, others, s.model)
        for name, mask in groups.items()
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("buoys", type=Path)
    ap.add_argument("--world", type=Path, required=True, help="the buoys of every ocean")
    ap.add_argument("--atlases", type=Path, required=True, help="the directory the server reads")
    ap.add_argument("--ocean", type=Path, required=True, help="Natural Earth 10 m ocean, GeoJSON")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    d = surface(args.buoys, europe=True)
    tide, source = cascade_tide(d, args.atlases)
    known = np.isfinite(tide).all(1)
    d, tide, source = d.filter(pl.Series(known)), tide[known], source[known].astype(str)
    maps = Fair(d, tide, args.ocean)
    gone, unseen = removed(maps, d, tide, args.ocean)
    report = {
        "removed": gone,
        "halves": halves(maps, d, unseen),
        "future": future(maps, d, unseen),
        "plugged": plugged(maps, d, source, args.ocean),
        "oceans": oceans(surface(args.world, europe=False)),
    }
    args.out.write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
