#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Fit and judge the weights of the surface current on drifting buoys.

    current = b x tide + a x general circulation + c x wave drift

To run again whenever a tidal source joins the cascade::

    python scripts/fit_current_weights.py build/bouees/buoys.parquet \\
        --atlases <atlas dir> --out docs/tidal-world/surface-current.json

The tide at each row is the one the server would use there: the cascade's own
(SHOM, atlas) with ``--atlases``, the global model's elsewhere. The buoys
themselves are never touched, so two runs compare like for like.

What it reports, for the surface buoys and for the ones still holding their
15 m drogue apart, by region, by strength of the general current and by
distance to the shore:

- the free fit (a, b, c) and the one that keeps the tide whole (b = 1), with
  95 % intervals from a bootstrap **of buoys**: the hours of one buoy are not
  independent;
- the mean error, the share of the wrong way in strong current and the share
  of the daily peaks found, for each candidate. Every fitted candidate is
  judged on a region it never saw.

Hours weigh as one over the square root of the buoy's own count: a buoy that
drifted a year must not decide alone.
"""

from __future__ import annotations

import argparse
import json
import sys
from itertools import pairwise
from pathlib import Path

import numpy as np
import polars as pl

ROOT = Path(__file__).resolve().parents[1]
STRONG_KT = 0.5
FULL_DAY_H = 18
MIN_HOURS, MIN_BUOYS = 300, 4


def cascade_tide(d: pl.DataFrame, atlases: Path) -> tuple[np.ndarray, np.ndarray]:
    """The tide the server would use at each row, and the label of its source.

    An atlas is read once per kilometre and per buoy: a buoy crosses a cell of
    it in about an hour.
    """
    sys.path.insert(0, str(ROOT / "packages/data-adapters/src"))
    from openwind_data.currents.atlas_streams import AtlasStreams
    from openwind_data.currents.harmonic import TideClock
    from openwind_data.currents.marc_atlas import MS_TO_KN, MarcAtlasRegistry
    from openwind_data.currents.shom_c2d_registry import ShomC2dRegistry

    marc = MarcAtlasRegistry.from_directory(atlases)
    shom = ShomC2dRegistry.from_directory(atlases)
    streams = AtlasStreams(marc, shom)
    tide = d.select("u_tide", "v_tide").to_numpy().astype(np.float64).copy()
    source = np.full(len(d), "smoc", dtype=object)
    lat, lon = d["lat"].to_numpy(), d["lon"].to_numpy()
    when = d["time"].to_numpy()
    boxes = [a.bbox for a in marc.atlases]
    near = np.zeros(len(d), bool)
    for s, w, n, e in boxes:
        near |= (lat >= s) & (lat <= n) & (lon >= w) & (lon <= e)
    from datetime import UTC, datetime

    keys = np.stack([np.round(lat * 100), np.round(lon * 100 * np.cos(np.radians(lat)))], 1)
    index = np.flatnonzero(near)
    order = index[np.lexsort((keys[index, 1], keys[index, 0]))]
    cuts = np.flatnonzero(np.any(np.diff(keys[order], axis=0) != 0, axis=1)) + 1
    for rows in np.split(order, cuts):
        if not len(rows):
            continue
        point = streams.point(float(lat[rows].mean()), float(lon[rows].mean()))
        if point.source is None:
            continue
        source[rows] = point.source
        if point.source == "unknown":
            tide[rows] = np.nan
            continue
        times = [datetime.fromtimestamp(int(t), UTC) for t in when[rows]]
        if point._shom is not None:
            u, v = shom.stream(point._shom, shom.phases(point._shom, times))
        else:
            clock = TideClock(times)
            u, v = (clock.predict(x) * MS_TO_KN for x in point._waves)
        tide[rows, 0], tide[rows, 1] = u, v
    return tide, source


class Set:
    """The rows of one class of buoys, ready to be fitted and judged."""

    def __init__(self, d: pl.DataFrame, tide: np.ndarray, seed: int = 0) -> None:
        self.obs = d.select("u_obs", "v_obs").to_numpy().astype(np.float64)
        general = d.select("u_general", "v_general").to_numpy().astype(np.float64)
        waves = d.select("u_waves", "v_waves").to_numpy().astype(np.float64)
        own = d.select("u_tide", "v_tide").to_numpy().astype(np.float64)
        self.x = np.stack([tide, general, waves], 2)
        self.model = own + general + waves
        _, self.buoy = np.unique(d["platform"].to_numpy(), return_inverse=True)
        self.n = int(self.buoy.max()) + 1
        self.region = d["region"].to_numpy()
        self.w = 1 / np.sqrt(np.bincount(self.buoy))[self.buoy]
        day = self.buoy.astype(np.int64) * 100_000 + d["time"].to_numpy() // 86400
        _, self.day, count = np.unique(day, return_inverse=True, return_counts=True)
        self.full = count >= FULL_DAY_H
        self.rng = np.random.default_rng(seed)
        self.draws = np.stack(
            [
                np.bincount(self.rng.integers(0, self.n, self.n), minlength=self.n)
                for _ in range(400)
            ]
        )

    def _normal(self, mask: np.ndarray, x: np.ndarray, y: np.ndarray):
        """Per-buoy normal equations, so that a bootstrap is a weighted sum."""
        p = x.shape[2]
        a, b = np.zeros((self.n, p, p)), np.zeros((self.n, p))
        w = self.w[mask]
        np.add.at(a, self.buoy[mask], np.einsum("i,ijp,ijq->ipq", w, x[mask], x[mask]))
        np.add.at(b, self.buoy[mask], np.einsum("i,ijp,ij->ip", w, x[mask], y[mask]))
        return a, b

    def fit(self, mask: np.ndarray, *, whole_tide: bool, interval: bool = False):
        x = self.x[:, :, 1:] if whole_tide else self.x
        y = self.obs - self.x[:, :, 0] if whole_tide else self.obs
        a, b = self._normal(mask, x, y)
        ridge = 1e-9 * np.eye(x.shape[2])
        best = np.linalg.solve(a.sum(0) + ridge, b.sum(0))
        if not interval:
            return best
        many = [np.linalg.solve(np.tensordot(k, a, 1) + ridge, k @ b) for k in self.draws]
        return best, np.percentile(many, [2.5, 97.5], axis=0)

    def unseen(self, *, whole_tide: bool) -> np.ndarray:
        """The fitted current, each region by the weights of all the others."""
        out = np.full_like(self.obs, np.nan)
        for r in np.unique(self.region):
            here = self.region == r
            k = self.fit(~here, whole_tide=whole_tide)
            tide = self.x[here][:, :, 0]
            out[here] = tide + self.x[here][:, :, 1:] @ k if whole_tide else self.x[here] @ k
        return out

    def score(self, mask: np.ndarray, current: np.ndarray, against: np.ndarray) -> dict:
        speed = np.hypot(*self.obs.T)
        err = np.hypot(*(self.obs - current).T)
        ref = np.hypot(*(self.obs - against).T)
        strong = mask & (speed >= max(np.percentile(speed[mask], 75), STRONG_KT))
        peak = np.zeros(len(self.full))
        found = np.zeros(len(self.full))
        np.maximum.at(peak, self.day[mask], speed[mask])
        np.maximum.at(found, self.day[mask], np.hypot(*current[mask].T))
        days = self.full & (peak > 0)
        e = np.bincount(self.buoy[mask], err[mask], self.n)
        r = np.bincount(self.buoy[mask], ref[mask], self.n)
        gain = 100 * ((self.draws @ e) / np.maximum(self.draws @ r, 1e-9) - 1)
        return {
            "error_kt": round(float(err[mask].mean()), 3),
            "vs_model_pct": round(float(100 * (e.sum() / r.sum() - 1)), 1),
            "vs_model_95": [round(float(v), 1) for v in np.percentile(gain, [2.5, 97.5])],
            "wrong_way_pct": round(float(100 * ((self.obs * current).sum(1) < 0)[strong].mean()), 1)
            if strong.any()
            else None,
            "peaks_pct": round(float(100 * np.median(found[days] / peak[days])))
            if days.any()
            else None,
        }


def judge(s: Set, served: tuple[float, float]) -> dict:
    tide, general, waves = (s.x[:, :, i] for i in range(3))
    a, c = served
    candidates = {
        "tide alone": tide,
        "global model": s.model,
        "all three, unweighted": tide + general + waves,
        "served": tide + a * general + c * waves,
        "fitted, tide whole": s.unseen(whole_tide=True),
        "fitted, all free": s.unseen(whole_tide=False),
    }
    g = np.hypot(*general.T)
    everything = np.ones(len(g), bool)
    groups = {"all": everything}
    groups |= {f"region {r}": s.region == r for r in np.unique(s.region)}
    steps = (0, 0.2, 0.4, 0.7, 1.0, 1.5, 2.0, 3.0, 99.0)
    for lo, hi in pairwise(steps):
        groups[f"general {lo:g}-{hi:g} kt"] = (g >= lo) & (g < hi)
    out = {}
    for name, mask in groups.items():
        buoys = len(np.unique(s.buoy[mask]))
        if mask.sum() < MIN_HOURS or buoys < MIN_BUOYS:
            continue
        free, free95 = s.fit(mask, whole_tide=False, interval=True)
        whole, whole95 = s.fit(mask, whole_tide=True, interval=True)
        out[name] = {
            "hours": int(mask.sum()),
            "buoys": buoys,
            "mean_kt": round(float(np.hypot(*s.obs[mask].T).mean()), 2),
            "fit_tide_general_waves": free.round(2).tolist(),
            "fit_95": free95.round(2).tolist(),
            "whole_tide_general_waves": whole.round(2).tolist(),
            "whole_tide_95": whole95.round(2).tolist(),
            "scores": {k: s.score(mask, v, s.model) for k, v in candidates.items()},
        }
    return out


def show(title: str, report: dict) -> None:
    print(f"\n===== {title}")
    for name, r in report.items():
        (a0, c0), (a1, c1) = r["whole_tide_95"]
        a, c = r["whole_tide_general_waves"]
        print(
            f"{name:28s} {r['hours']:7d} h {r['buoys']:4d} buoys {r['mean_kt']:.2f} kt | "
            f"general {a:.2f} [{a0:.2f};{a1:.2f}] waves {c:.2f} [{c0:.2f};{c1:.2f}]"
        )
        for k, v in r["scores"].items():
            lo, hi = v["vs_model_95"]
            print(
                f"    {k:24s} {v['error_kt']:.3f} kt  {v['vs_model_pct']:+5.1f}% "
                f"[{lo:+.0f};{hi:+.0f}]  wrong way {v['wrong_way_pct']}%  peaks {v['peaks_pct']}%"
            )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("buoys", type=Path)
    ap.add_argument("--atlases", type=Path, help="the atlas directory the server reads")
    ap.add_argument("--general", type=float, default=0.6, help="the weight served today")
    ap.add_argument("--waves", type=float, default=0.7, help="the weight served today")
    ap.add_argument("--out", type=Path, help="write the report as JSON")
    args = ap.parse_args()
    d = pl.read_parquet(args.buoys)
    if args.atlases is not None:
        tide, source = cascade_tide(d, args.atlases)
    else:
        tide, source = d.select("u_tide", "v_tide").to_numpy(), np.full(len(d), "smoc")
    known = np.isfinite(tide).all(1)
    d, tide, source = d.filter(pl.Series(known)), tide[known], source[known]
    names, counts = np.unique(source.astype(str), return_counts=True)
    sources = {str(k): int(v) for k, v in sorted(zip(names, counts, strict=True))}
    print("tide from:", sources)
    # No drogue date and a sensor under a metre: a surface drifter (CODE).
    drogue, depth = d["drogue"].to_numpy(), d["depth_m"].to_numpy()
    classes = {
        "surface": (drogue == 0) | ((drogue == -1) & (np.abs(depth) <= 1.5)),
        "15 m": drogue == 1,
    }
    report = {
        "tide_sources": sources,
        "served": {"general": args.general, "waves": args.waves},
    }
    for name, mask in classes.items():
        if mask.sum() < MIN_HOURS:
            continue
        part = judge(Set(d.filter(pl.Series(mask)), tide[mask]), (args.general, args.waves))
        report[name] = part
        show(name, part)
    if args.out is not None:
        args.out.write_text(json.dumps(report, indent=1) + "\n")


if __name__ == "__main__":
    main()
