#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars
"""Which source should give the current here? Every source against measurements.

``bench_observations.py`` scores what is served. This one scores **every source
that could be served**, at the same places and hours, on what a sailor feels:
the strength of the peaks, their hour, the direction, and only then the mean
error. A single mean error hides a source that is right on average because it
says almost nothing (docs/tidal-world/evaluation.md).

``download``  radar totals (EMODnet Physics ERDDAP) and the global model;
``extract``   per site, the measurement and every source at each radar cell;
``score``     the scores, the verdicts of the written rule, the committed
              ``docs/tidal-world/evaluation.json`` and its tables.

Usage, from ``packages/data-adapters``::

    OPENWIND_ATLAS_DIR=... env -u VIRTUAL_ENV uv run --with copernicusmarine \\
        --with xarray --with netcdf4 --with scipy \\
        python ../../scripts/score_currents.py download --site whub
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bench_observations as bo

OUT = bo.MAIN / "build" / "current_scores"


def _erddap(name: str, months: tuple[str, ...], stride: int) -> dict:
    return {
        "kind": "erddap",
        "dataset": f"EUHFR_NRTcurrent_HFR-{name}-Total",
        "months": months,
        "stride": stride,
        "min_per_hour": 1,
        "thin": 1,
    }


GLOBAL = "openmeteo_smoc"

# --- The rule. Written before the 2026-12 scores were computed, applied in
# this order. A wrong direction is the dangerous error, a peak announced at a
# fifth of its strength comes next, the mean error last.
WRONG_WAY_MARGIN = 5  # points of wrong direction above the best source: out
PEAK_MARGIN = 20  # points further from 100 % of the measured daily peak: out
ERROR_MARGIN = 0.03  # a source within 3 % of the winner's error is as good
STAKE_KT = 0.8  # below this median daily peak, no choice changes a passage

STRONG_KT = 0.5  # "strong current": the strongest quarter, never under this
MIN_SHARE = 0.3  # share of hours with good data for a radar cell to count
MIN_COVER = 0.8  # share of a zone's cells a source must cover to be scored
MIN_CELLS = 10
MIN_PAIRS = 2000
MIN_HOURS_A_DAY = 18

# Two seasons per site at least. Gibraltar has four months: a verdict drawn
# from the first two is checked on the others.
SITES: dict[str, dict] = {
    "iroise": bo.SITES["iroise"],
    "cosyna": bo.SITES["cosyna"],
    "euskoos": bo.SITES["euskoos"],
    "moorings": bo.SITES["moorings"],
    "gibraltar": _erddap("Gibraltar", ("2026-01", "2026-04", "2026-07", "2026-10"), 2),
    "whub": _erddap("WHub", ("2024-01", "2024-07"), 2),
    "galicia": _erddap("Galicia", ("2026-01", "2026-07"), 1),
    "lisboa": _erddap("Lisboa", ("2026-01", "2026-07"), 3),
    "algarve": _erddap("South", ("2026-01", "2026-07"), 4),
    "ebro": _erddap("DeltaEbro", ("2026-01", "2026-07"), 2),
    "ibiza": _erddap("Ibiza", ("2026-01", "2026-07"), 1),
    "ligurie": _erddap("TirLig", ("2026-01", "2026-07"), 3),
    "bonifacio": _erddap("ARPAS", ("2025-01", "2025-05"), 1),
    "malte": _erddap("CALYPSO", ("2026-01", "2026-07"), 1),
    "trieste": _erddap("NAdr", ("2026-01", "2026-07"), 1),
}
# Already downloaded for the 2026-10 bench, read where they are.
IN_BENCH = frozenset({"iroise", "cosyna", "euskoos", "moorings"})
bo.SITES.update(SITES)


def _home(site: str) -> None:
    """Point the bench's readers at the folder that holds ``site``."""
    bo.OUT = bo.MAIN / "build" / "hf_radar" if site in IN_BENCH else OUT


def cmd_download(args: argparse.Namespace) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for site, cfg in SITES.items():
        if (args.site and site not in args.site) or site in IN_BENCH:
            continue
        _home(site)
        bo.download_erddap(site, cfg)
        if not args.radar_only and any((OUT / site).glob("*.nc")):
            bo.download_smoc(site, cfg)


# --------------------------------------------------------------------------
# extract: the measurement and every source, cell by cell


def _atlas_tides(marc, lat: np.ndarray, lon: np.ndarray, times: list[datetime]) -> dict:
    """The tide of every atlas that has a cell near each point, served or not.

    The serving policy is what is being judged: the excluded boxes and the
    weak-tide rule are ignored here. The withheld atlases (Norway, Iceland)
    are out of the served area and stay out.
    """
    from openwind_data.currents.harmonic import predict
    from openwind_data.currents.marc_atlas import _extract_constants

    out: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for i, (la, lo) in enumerate(zip(lat.tolist(), lon.tolist(), strict=True)):
        for atlas in marc._candidates(la, lo, keep_excluded=True):
            if marc._best_cell(atlas, la, lo) is None:
                continue
            cu, cv, dead = marc._current_cells(atlas, la, lo)
            if dead or cu is None or cv is None:
                continue
            u, v = _extract_constants(*cu, "u"), _extract_constants(*cv, "v")
            if not u or not v:
                continue
            if atlas.source_label not in out:
                nan = np.full((len(times), len(lat)), np.nan, np.float32)
                out[atlas.source_label] = (nan, nan.copy())
            out[atlas.source_label][0][:, i] = predict(times, u) * bo.MS_TO_KN
            out[atlas.source_label][1][:, i] = predict(times, v) * bo.MS_TO_KN
    return out


def _shom_tide(shom, lat: np.ndarray, lon: np.ndarray, times: list[datetime]):
    u = np.full((len(times), len(lat)), np.nan, np.float32)
    v = u.copy()
    for i, (la, lo) in enumerate(zip(lat.tolist(), lon.tolist(), strict=True)):
        if not shom.covers(la, lo):
            continue
        found = shom.predict_current_series(la, lo, times)
        if found is not None:
            r = np.deg2rad(np.asarray(found[1], float))
            u[:, i], v[:, i] = found[0] * np.sin(r), found[0] * np.cos(r)
    return u, v


def _served(marc, shom, lat: np.ndarray, lon: np.ndarray) -> list[str]:
    """The source the cascade answers with at each point, by its own rules."""
    from openwind_data.currents.unknown_zones import unknown_zone_at

    out = []
    for la, lo in zip(lat.tolist(), lon.tolist(), strict=True):
        zone = unknown_zone_at(la, lo)
        if zone is not None and "current" in zone.fields:
            out.append("unknown")
        elif shom.covers(la, lo):
            out.append("shom")
        else:
            atlas = marc.covers(la, lo)
            out.append(atlas.source_label if atlas is not None else GLOBAL)
    return out


def _measured(site: str, cfg: dict):
    hours, u, v = [], [], []
    lat = lon = None
    for month in cfg["months"]:
        _home(site)
        if cfg["kind"] == "insitu":
            h, lat, lon, a, b, _ = bo.read_moorings(site, month)
        else:
            if (
                cfg["kind"] == "erddap"
                and not (bo.OUT / site / f"{site}_{month}.nc").exists()
            ):
                continue
            h, lat, lon, a, b = bo.read_radar(site, month)
        hours.append(h)
        u.append(a)
        v.append(b)
    return hours, lat, lon, np.concatenate(u), np.concatenate(v)


def extract(site: str) -> None:
    from openwind_data.currents.marc_atlas import MarcAtlasRegistry
    from openwind_data.currents.shom_c2d_registry import ShomC2dRegistry

    t0 = time.time()
    cfg = SITES[site]
    by_month, lat, lon, ou, ov = _measured(site, cfg)
    share = (np.isfinite(ou) & np.isfinite(ov)).mean(axis=0)
    if cfg["kind"] == "insitu":
        keep = share >= 0.2
        lat, lon, ou, ov = lat[keep], lon[keep], ou[:, keep], ov[:, keep]
    else:
        keep = share >= MIN_SHARE
        thin = np.zeros_like(keep)
        thin[:: cfg["thin"], :: cfg["thin"]] = True
        iy, ix = np.nonzero(keep & thin)
        lat, lon, ou, ov = lat[iy], lon[ix], ou[:, iy, ix], ov[:, iy, ix]
    parts: dict[str, list[np.ndarray]] = {k: [] for k in bo.SMOC_VARS}
    months = []
    for h in by_month:
        month = str(h[0].astype("datetime64[M]"))
        months.append(month)
        for k, a in bo.smoc_series(site, month, lat, lon, h).items():
            parts[k].append(a)
    smoc = {k: np.concatenate(a).astype(np.float32) for k, a in parts.items()}
    hours = np.concatenate(by_month)
    seconds = hours.astype("datetime64[s]").astype("int64")
    times = [datetime.fromtimestamp(int(t), tz=UTC) for t in seconds]
    marc = MarcAtlasRegistry.from_directory(bo.ATLAS_DIR)
    shom = ShomC2dRegistry.from_directory(bo.ATLAS_DIR)
    if not marc.atlases or shom.lats.size == 0:
        raise SystemExit(f"no atlas in {bo.ATLAS_DIR}")
    data = {f"smoc:{k}": a for k, a in smoc.items()}
    for name, (u, v) in {
        "shom": _shom_tide(shom, lat, lon, times),
        **_atlas_tides(marc, lat, lon, times),
    }.items():
        if np.isfinite(u).any():
            data[f"tide_u:{name}"], data[f"tide_v:{name}"] = u, v
    np.savez_compressed(
        OUT / f"extract_{site}.npz",
        hours=hours,
        lat=lat,
        lon=lon,
        obs_u=ou.astype(np.float32),
        obs_v=ov.astype(np.float32),
        served=np.array(_served(marc, shom, lat, lon)),
        **data,
    )
    names = sorted(k[7:] for k in data if k.startswith("tide_u:"))
    took = time.time() - t0
    print(f"{site}: {len(lat)} cells, {months}, {names}, {took:.0f} s", flush=True)


def cmd_extract(args: argparse.Namespace) -> None:
    for site in args.site or SITES:
        extract(site)


# --------------------------------------------------------------------------
# score: what a sailor feels, then the written rule


def sources(z, cells: np.ndarray) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Every candidate over ``cells``, kt. The last three families need the
    general current added to the tide of an atlas, which nothing serves yet."""

    def get(key: str) -> np.ndarray:
        return z[key][:, cells].astype(float)

    total = get("smoc:utotal"), get("smoc:vtotal")
    out = {
        "none": (np.zeros_like(total[0]), np.zeros_like(total[1])),
        GLOBAL: total,
        "global_no_stokes": (
            get("smoc:utide") + get("smoc:uo"),
            get("smoc:vtide") + get("smoc:vo"),
        ),
    }
    general = get("smoc:uo"), get("smoc:vo")
    mean = tuple(_daily_mean(a, z["hours"]) for a in total)
    for key in z.files:
        if not key.startswith("tide_u:"):
            continue
        name = key[7:]
        u, v = get(key), get(f"tide_v:{name}")
        if np.isfinite(u).any(axis=0).mean() < MIN_COVER:
            continue
        out[name] = (u, v)
        out[f"{name}+general"] = (u + general[0], v + general[1])
        out[f"{name}+mean"] = (u + mean[0], v + mean[1])
    return out


def _daily_mean(a: np.ndarray, hours: np.ndarray) -> np.ndarray:
    """25 h running mean: the global model without its tide, as anyone can
    take it from a forecast that only gives the total."""
    out = np.full_like(a, np.nan)
    h = hours.astype("datetime64[h]").astype("int64")
    for run in np.split(np.arange(len(h)), np.flatnonzero(np.diff(h) != 1) + 1):
        for i in run:
            out[i] = a[max(run[0], i - 12) : min(run[-1], i + 12) + 1].mean(axis=0)
    return out


def _peaks(speed: np.ndarray, ok: np.ndarray, days: np.ndarray) -> np.ndarray:
    """Strongest current of each day at each cell, days with 18 h of data."""
    rows = []
    for d in np.unique(days):
        k = np.flatnonzero(days == d)
        full = ok[k].sum(axis=0) >= MIN_HOURS_A_DAY
        rows.append(np.where(full, np.where(ok[k], speed[k], 0.0).max(axis=0), np.nan))
    return np.array(rows)


def _lag_min(cand, obs, ok: np.ndarray, hours: np.ndarray) -> int:
    """Minutes the source runs late (+) or early (-) on the measurement."""
    h = hours.astype("datetime64[h]").astype("int64")
    joined = np.r_[False, np.diff(h) == 1]
    best, at = np.inf, 0
    for m in range(-180, 181, 20):
        whole, part = divmod(m / 60.0, 1.0)
        # The source read ``m`` minutes later than the hour of the measurement.
        a = [np.roll(c, -int(whole), axis=0) for c in cand]
        b = [np.roll(c, -int(whole) - 1, axis=0) for c in cand]
        err = sum(
            (x + part * (y - x) - o) ** 2 for x, y, o in zip(a, b, obs, strict=True)
        )
        inner = ok.copy()
        inner[:4] = inner[-4:] = False
        for k in np.flatnonzero(~joined)[1:]:
            inner[k - 4 : k + 4] = False
        e = float(np.nanmean(err[inner]))
        if e < best:
            best, at = e, m
    return at


def score(z, cells: np.ndarray, rows: np.ndarray) -> dict:
    """Scores of every source over ``cells`` and ``rows`` (hours), on the
    hours and cells they all have."""
    hours = z["hours"][rows]
    u, v = (
        z["obs_u"][:, cells].astype(float)[rows],
        z["obs_v"][:, cells].astype(float)[rows],
    )
    cands = {n: (a[rows], b[rows]) for n, (a, b) in sources(z, cells).items()}
    ok = np.isfinite(u) & np.isfinite(v)
    for a, b in cands.values():
        ok &= np.isfinite(a) & np.isfinite(b)
    if ok.sum() < MIN_PAIRS:
        return {}
    speed = np.hypot(u, v)
    days = hours.astype("datetime64[D]")
    strong_kt = max(STRONG_KT, float(np.percentile(speed[ok], 75)))
    strong = ok & (speed >= strong_kt)
    peak = float(np.nanmedian(_peaks(speed, ok, days)))
    out = {
        "cells": int(len(cells)),
        "hours": int(ok.any(axis=1).sum()),
        "pairs": int(ok.sum()),
        "measured": {
            "mean_kt": round(float(speed[ok].mean()), 2),
            "peak_kt": round(peak, 2),
            "p99_kt": round(float(np.percentile(speed[ok], 99)), 2),
            "strong_from_kt": round(strong_kt, 2),
            "strong_share": round(float(strong.sum() / ok.sum()), 3),
        },
        "sources": {},
    }
    for name, (a, b) in cands.items():
        dot = a * u + b * v
        s = {
            "error_kt": float(
                np.sqrt(np.mean((a[ok] - u[ok]) ** 2 + (b[ok] - v[ok]) ** 2))
            )
        }
        if name != "none":
            s["peak_pct"] = (
                100 * float(np.nanmedian(_peaks(np.hypot(a, b), ok, days))) / peak
            )
            s["wrong_way_pct"] = (
                100 * float((dot[strong] < 0).mean()) if strong.any() else None
            )
            # Of the strong current met, how much the source gives, along it.
            s["given_pct"] = (
                100 * float(dot[strong].sum() / (speed[strong] ** 2).sum())
                if strong.any()
                else None
            )
            s["late_min"] = _lag_min((a, b), (u, v), ok, hours)
        out["sources"][name] = {
            k: (None if x is None else round(x, 3 if k == "error_kt" else 0))
            for k, x in s.items()
        }
    return out


def servable(name: str) -> bool:
    """What the server can answer with today: an atlas alone, or the global total."""
    return name not in ("none", "global_no_stokes") and "+" not in name


def pick(scored: dict, allowed=servable) -> str:
    """The rule, in its order: direction, strength of the peaks, mean error."""
    left = {
        n: s
        for n, s in scored["sources"].items()
        if allowed(n) and s.get("wrong_way_pct") is not None
    }
    if not left:
        return ""
    floor = min(s["wrong_way_pct"] for s in left.values())
    left = {
        n: s for n, s in left.items() if s["wrong_way_pct"] <= floor + WRONG_WAY_MARGIN
    }
    near = min(abs(s["peak_pct"] - 100) for s in left.values())
    left = {
        n: s for n, s in left.items() if abs(s["peak_pct"] - 100) <= near + PEAK_MARGIN
    }
    return min(left, key=lambda n: left[n]["error_kt"])


def verdict(served: str, whole: dict, months: list[dict]) -> dict:
    """Keep the served source, or change it: only for a winner every month agrees on."""
    if whole["measured"]["peak_kt"] < STAKE_KT:
        return {"best": served, "decision": "no_stake"}
    best = pick(whole)
    if not best or best == served:
        return {"best": served, "decision": "keep"}
    s = whole["sources"]
    if served in s and served in _tied(whole, best):
        return {"best": best, "decision": "keep"}
    if any(served in m["sources"] and served in _tied(m, pick(m)) for m in months):
        return {"best": best, "decision": "undecided"}
    return {"best": best, "decision": "change"}


def _tied(scored: dict, best: str) -> set[str]:
    """Sources as good as ``best`` within the margins of the rule."""
    s = scored["sources"]
    b = s[best]
    return {
        n
        for n, x in s.items()
        if servable(n)
        and x["wrong_way_pct"] is not None
        and x["wrong_way_pct"] <= b["wrong_way_pct"] + WRONG_WAY_MARGIN
        and abs(x["peak_pct"] - 100) <= abs(b["peak_pct"] - 100) + PEAK_MARGIN
        and x["error_kt"] <= b["error_kt"] * (1 + ERROR_MARGIN)
    }


def zones(site: str, z) -> dict[str, np.ndarray]:
    """Cells of a site, one group per source served there."""
    served = z["served"]
    out = {}
    for name in np.unique(served):
        cells = np.flatnonzero(served == name)
        if len(cells) >= (1 if SITES[site]["kind"] == "insitu" else MIN_CELLS):
            out[str(name)] = cells
    return out


def score_site(site: str) -> list[dict]:
    z = np.load(OUT / f"extract_{site}.npz")
    months = z["hours"].astype("datetime64[M]")
    rows = []
    for served, cells in zones(site, z).items():
        whole = score(z, cells, np.arange(len(months)))
        if not whole:
            continue
        each = {
            str(m): score(z, cells, np.flatnonzero(months == m))
            for m in np.unique(months)
        }
        each = {m: s for m, s in each.items() if s}
        la, lo = z["lat"][cells], z["lon"][cells]
        rows.append(
            {
                "site": site,
                "served": served,
                "box": [
                    round(float(x), 2) for x in (la.min(), lo.min(), la.max(), lo.max())
                ],
                "months": {
                    m: {"best": pick(s), "sources": s["sources"]}
                    for m, s in each.items()
                },
                **whole,
                **verdict(served, whole, list(each.values())),
            }
        )
    return rows


def cmd_score(args: argparse.Namespace) -> None:
    from concurrent.futures import ProcessPoolExecutor

    sites = [s for s in args.site or SITES if (OUT / f"extract_{s}.npz").exists()]
    with ProcessPoolExecutor(6) as pool:
        rows = [r for part in pool.map(score_site, sites) for r in part]
    (OUT / "scores.json").write_text(json.dumps(rows, indent=1) + "\n")
    for r in rows:
        m = r["measured"]
        print(
            f"\n{r['site']} / {r['served']}: {r['cells']} cells, mean {m['mean_kt']} peak "
            f"{m['peak_kt']} kt -> {r['decision']} {r['best']} "
            f"(months: {[x['best'] for x in r['months'].values()]})"
        )
        for n, s in sorted(r["sources"].items(), key=lambda kv: kv[1]["error_kt"]):
            print(f"  {n:34}", "  ".join(f"{k} {v}" for k, v in s.items()))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(required=True)
    d = sub.add_parser("download")
    d.add_argument("--site", nargs="*")
    d.add_argument("--radar-only", action="store_true")
    d.set_defaults(run=cmd_download)
    for name, run in (("extract", cmd_extract), ("score", cmd_score)):
        q = sub.add_parser(name)
        q.add_argument("--site", nargs="*")
        q.set_defaults(run=run)
    args = p.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
