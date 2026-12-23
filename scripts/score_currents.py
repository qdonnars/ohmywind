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
``score``     the scores and the verdicts of the written rule;
``publish``   the committed ``docs/tidal-world/evaluation.json`` and the
              tables of ``evaluation.md``, from the last scores. A test keeps
              them in line with ``serving_policy.py``.

Usage, from ``packages/data-adapters``::

    OPENWIND_ATLAS_DIR=... env -u VIRTUAL_ENV uv run --with copernicusmarine \\
        --with xarray --with netcdf4 --with scipy --with shapely \\
        python ../../scripts/score_currents.py download --site whub
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import bench_observations as bo

# Several people score at once: each keeps its own folder of extractions.
OUT = Path(
    os.environ.get("OPENWIND_SCORES_DIR", bo.MAIN / "build" / "current_scores")
)
DOCS = bo.ROOT / "docs" / "tidal-world"


def _erddap(
    name: str,
    months: tuple[str, ...],
    stride: int,
    box: tuple[float, float, float, float] | None = None,
) -> dict:
    return {
        "box": box,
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

# Two corrections made after a first look at the scores, both against changing:
# a fine atlas is averaged over the radar's cell before it is compared, and a
# change needs a winter and a summer, not two months of the same season.
FOOTPRINT_KM = 1.25
FINE_M = 1000

# A rule written down and NOT applied: neither the server nor the verdicts read
# it. A source that points the wrong way this often, where the current is worth
# a warning, would show as unknown. ``unknown`` lists what it would change.
UNKNOWN_WRONG_WAY_PCT = 100 / 3
UNKNOWN_PEAK_KT = 0.8  # measured, median of the daily peaks

# --- Does the measurement say anything of the hours? Written before the results
# were looked at (2026-12-23), like the rule above. A lag is always found, even
# in noise: it is published as a level only where all of this holds.
TIDE_PCT = 50  # the tide explains that much of the measured current, each month
RISE_PCT = 10  # error one hour off the best lag, on both sides, above the least
LAG_STEP_MIN = 20  # each month finds the lag of the whole record, a step apart
MIN_MONTHS = 2
# At a pass: the same test on the points measured this close to it, never the
# lag of the zone around.
PASS_KM = 3.0

# A zone is where something was measured, not the box around it. Each point
# stands for a disc: three quarters of the spacing just closes a square grid.
AREA_SPACING = 0.75
MOORING_KM = 3.0

STRONG_KT = 0.5  # "strong current": the strongest quarter, never under this
MIN_SHARE = 0.3  # share of hours with good data for a radar cell to count
MIN_COVER = 0.8  # share of a zone's cells a source must cover to be scored
MIN_CELLS = 10
MIN_PAIRS = 2000
MIN_PAIRS_MOORING = 300  # one instrument, one point
TIDE_BINS = (0.2, 0.5, 0.8, 1.0, 2.0, np.inf)  # kt of spring tide, for ``by_tide``
MIN_HOURS_A_DAY = 18

# Two seasons per site at least, in months the radar really covers (ERDDAP answers
# an empty month with its nearest hour). Gibraltar has four months: a verdict drawn
# from the first two is checked on the others.
# The American archive is complete until 2025-06, with holes after.
US_MONTHS = ("2025-01", "2025-06")

SITES: dict[str, dict] = {
    "iroise": bo.SITES["iroise"],
    # One winter from the 2026-10 bench, one summer added.
    "cosyna": {**bo.SITES["cosyna"], "months": ("2020-12", "2021-01", "2021-07")},
    "euskoos": bo.SITES["euskoos"],
    "moorings": bo.SITES["moorings"],
    "gibraltar": _erddap("Gibraltar", ("2026-01", "2026-04", "2026-07", "2026-10"), 2),
    "whub": _erddap("WHub", ("2023-07", "2023-12"), 2),
    "galicia": _erddap("Galicia", ("2025-01", "2025-06"), 1),
    "lisboa": _erddap("Lisboa", ("2026-01", "2026-09"), 3),
    "algarve": _erddap("South", ("2026-01", "2026-07"), 4),
    "ebro": _erddap("DeltaEbro", ("2026-01", "2026-07"), 2),
    "ibiza": _erddap("Ibiza", ("2026-01", "2026-07"), 1),
    "ligurie": _erddap("TirLig", ("2026-01", "2026-07"), 3),
    "bonifacio": _erddap("ARPAS", ("2025-01", "2025-05"), 1),
    "malte": _erddap("CALYPSO", ("2026-01", "2026-07"), 1),
    "trieste": _erddap("NAdr", ("2026-01", "2026-07"), 1),
    "skagerrak": _erddap("Skagerrak", ("2024-07", "2024-12"), 2),
    "vestlandet": _erddap("Vestlandet", ("2026-01", "2026-07"), 4),
    "salerne": _erddap("GoS", ("2025-07",), 3),
    "sicile": _erddap("Granitola", ("2026-01", "2026-07"), 2),
    "catalogne": _erddap("ICATMAR", ("2026-01", "2026-07"), 3),
    "canaries": _erddap("PLOCAN", ("2026-01", "2026-07"), 1),
    # Outside Europe: lat, lon of the south-west then north-east corner.
    "antilles": _erddap("US-PuertoRicoVirginIslands", US_MONTHS, 1),
    "hawai": _erddap("US-Hawaii", ("2025-01", "2025-06"), 1),
    "san_francisco": _erddap("US-WestCoast", US_MONTHS, 1, (36.5, -124.0, 38.8, -121.8)),
    # Every cell with data lies in the two straits, none off the open coast.
    "juan_de_fuca": _erddap(
        "US-WestCoast", US_MONTHS, 1, (46.0, -126.0, 49.0, -122.5)
    ),
    "californie_sud": _erddap("US-WestCoast", US_MONTHS, 1, (32.3, -121.0, 34.6, -117.0)),
    "new_york": _erddap("US-EastGulfCoast", US_MONTHS, 1, (39.5, -74.5, 42.2, -69.0)),
}
# Asked for and left out: no cell of the archive has the third of the hours a
# score needs (``MIN_SHARE``). The best one, over the two months: Hatteras 20 %
# and 7 %, Florida 23 % and 30 %. Their boxes, for the day the archive fills:
#   hatteras  US-EastGulfCoast  (34.0, -77.0, 37.3, -73.5)
#   floride   US-EastGulfCoast  (24.0, -83.5, 28.0, -78.5)
# Already downloaded for the 2026-10 bench, read where they are.
IN_BENCH = frozenset({"iroise", "euskoos", "moorings"})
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


def _footprint(lat: float, lon: float) -> list[tuple[float, float]]:
    """Nine points over the water one radar cell averages.

    A radar gives the mean current of a cell a few kilometres wide. A 250 m
    model read at its centre alone is charged for the eddies it is right to
    show, and loses to a coarse one for the wrong reason.
    """
    dlat = FOOTPRINT_KM / 111.2
    dlon = dlat / np.cos(np.radians(lat))
    return [(lat + a * dlat, lon + b * dlon) for a in (0, -1, 1) for b in (0, -1, 1)]


def _mean_waves(
    waves: list[dict[str, tuple[float, float]]],
) -> dict[str, tuple[float, float]]:
    """The mean of several tides, constituent by constituent."""
    out = {}
    for name in waves[0]:
        z = [
            w[name][0] * np.exp(1j * np.radians(w[name][1])) for w in waves if name in w
        ]
        mean = np.mean(z)
        out[name] = (float(abs(mean)), float(np.degrees(np.angle(mean))) % 360)
    return out


def _atlas_waves(marc, atlas, la: float, lo: float):
    if marc._best_cell(atlas, la, lo) is None:
        return None
    cu, cv, dead = marc._current_cells(atlas, la, lo)
    if dead or cu is None or cv is None:
        return None
    from openwind_data.currents.marc_atlas import _extract_constants

    u, v = _extract_constants(*cu, "u"), _extract_constants(*cv, "v")
    return (u, v) if u and v else None


def _atlas_tides(
    marc, lat: np.ndarray, lon: np.ndarray, times: list[datetime], wide: bool
) -> dict:
    """The tide of every atlas that has a cell near each point, served or not.

    The serving policy is what is being judged: the excluded boxes and the
    weak-tide rule are ignored here. The withheld atlases (Norway, Iceland)
    are out of the served area and stay out. ``wide``: the measurement is a
    radar, the fine atlases are averaged over its cell. The third array is the
    spring tidal current of the cell, the figure the weak-tide rule reads.
    """
    from openwind_data.currents.harmonic import predict
    from openwind_data.currents.marc_atlas import _max_tide_kt

    out: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
    for i, (la, lo) in enumerate(zip(lat.tolist(), lon.tolist(), strict=True)):
        for atlas in marc._candidates(la, lo, keep_excluded=True):
            here = _atlas_waves(marc, atlas, la, lo)
            if here is None:
                continue
            around = [here]
            if wide and atlas.resolution_m < FINE_M:
                near = (
                    _atlas_waves(marc, atlas, a, b) for a, b in _footprint(la, lo)[1:]
                )
                around += [w for w in near if w is not None]
            u, v = (_mean_waves([w[k] for w in around]) for k in (0, 1))
            if atlas.source_label not in out:
                nan = np.full((len(times), len(lat)), np.nan, np.float32)
                out[atlas.source_label] = (nan, nan.copy(), np.full(len(lat), np.nan))
            a, b, spring = out[atlas.source_label]
            a[:, i] = predict(times, u) * bo.MS_TO_KN
            b[:, i] = predict(times, v) * bo.MS_TO_KN
            spring[i] = _max_tide_kt(*(tuple(sorted(w.items())) for w in here))
    return out


def _shom_tide(
    shom, lat: np.ndarray, lon: np.ndarray, times: list[datetime], wide: bool
):
    u = np.full((len(times), len(lat)), np.nan, np.float32)
    v = u.copy()
    for i, (la, lo) in enumerate(zip(lat.tolist(), lon.tolist(), strict=True)):
        if not shom.covers(la, lo):
            continue
        parts = []
        for a, b in _footprint(la, lo) if wide else [(la, lo)]:
            found = (
                shom.predict_current_series(a, b, times) if shom.covers(a, b) else None
            )
            if found is not None:
                r = np.deg2rad(np.asarray(found[1], float))
                parts.append((found[0] * np.sin(r), found[0] * np.cos(r)))
        if parts:
            u[:, i], v[:, i] = np.mean(parts, axis=0)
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
    wide = cfg["kind"] != "insitu"
    u, v = _shom_tide(shom, lat, lon, times, wide)
    if np.isfinite(u).any():
        data["tide_u:shom"], data["tide_v:shom"] = u, v
    for name, (u, v, spring) in _atlas_tides(marc, lat, lon, times, wide).items():
        data[f"tide_u:{name}"], data[f"tide_v:{name}"] = u, v
        data[f"spring:{name}"] = spring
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


def _lag(cand, obs, ok: np.ndarray, hours: np.ndarray) -> tuple[int, float | None]:
    """Minutes the source runs late (+) or early (-) on the measurement, and how
    much worse it fits one hour off that lag, percent, on the better side.

    The second is ``None`` when the best lag is so far that an hour more falls
    out of the range tried."""
    h = hours.astype("datetime64[h]").astype("int64")
    joined = np.r_[False, np.diff(h) == 1]
    errors: dict[int, float] = {}
    for m in range(-180, 181, LAG_STEP_MIN):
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
        errors[m] = float(np.nanmean(err[inner]))
    # No hour left once the edges are cut: no lag, as before.
    best = min((e for e in errors.values() if np.isfinite(e)), default=np.inf)
    at = next((m for m, e in errors.items() if e == best), 0)
    sides = [errors.get(at + d) for d in (-60, 60)]
    if not np.isfinite(best) or best <= 0 or None in sides:
        return at, None
    return at, 100 * (float(np.sqrt(min(sides) / best)) - 1)


# Periods in hours: the constituents a month of hourly values can tell apart.
TIDE_HOURS = {
    "M2": 12.4206012, "S2": 12.0, "N2": 12.65834751,
    "K1": 23.93447213, "O1": 25.81933871, "M4": 6.210300601,
}  # fmt: skip


def tide_pct(z, cells: np.ndarray, rows: np.ndarray) -> int | None:
    """Share of the measured current's variance a tide explains, one month at a time."""
    h = z["hours"][rows].astype("datetime64[h]").astype("int64").astype(float)
    w = 2 * np.pi * (h - h[0])[:, None] / np.array(list(TIDE_HOURS.values()))
    basis = np.column_stack([np.ones(len(h)), np.cos(w), np.sin(w)])
    left = total = 0.0
    for key in ("obs_u", "obs_v"):
        a = z[key][:, cells].astype(float)[rows]
        for x in a.T:
            ok = np.isfinite(x)
            if ok.sum() < 10 * basis.shape[1]:
                continue
            fit = basis[ok] @ np.linalg.lstsq(basis[ok], x[ok], rcond=None)[0]
            left += float(((x[ok] - fit) ** 2).sum())
            total += float(((x[ok] - x[ok].mean()) ** 2).sum())
    return round(100 * (1 - left / total)) if total else None


def timing(served: str, whole: dict, months: dict[str, dict]) -> dict:
    """The lag of the served source, and whether the measurement can tell it.

    ``why_not`` names the first test that fails: ``months``, ``tide``,
    ``rise`` or ``steady``."""
    s = whole["sources"][served]
    each = [m["sources"].get(served) for m in months.values()]
    tide = [m["tide_pct"] for m in months.values()]
    out = {"late_min": s["late_min"], "rise_pct": s["rise_pct"]}
    if len(months) < MIN_MONTHS or None in each:
        why = "months"
    elif any(t is None or t < TIDE_PCT for t in tide):
        why = "tide"
    elif s["rise_pct"] is None or s["rise_pct"] < RISE_PCT:
        why = "rise"
    elif any(abs(m["late_min"] - s["late_min"]) > LAG_STEP_MIN for m in each):
        why = "steady"
    else:
        return {**out, "conclusive": True}
    return {**out, "conclusive": False, "why_not": why}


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
    if ok.sum() < (MIN_PAIRS if len(cells) >= MIN_CELLS else MIN_PAIRS_MOORING):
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
            s["late_min"], s["rise_pct"] = _lag((a, b), (u, v), ok, hours)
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


def _season(month: str) -> str:
    return "summer" if 4 <= int(month[5:7]) <= 9 else "winter"


def verdict(served: str, whole: dict, months: dict[str, dict]) -> dict:
    """Keep the served source, or change it: only for a winner every month agrees on."""
    if whole["measured"]["peak_kt"] < STAKE_KT:
        return {"best": served, "decision": "no_stake"}
    best = pick(whole)
    if not best or best == served:
        return {"best": served, "decision": "keep"}
    s = whole["sources"]
    if served in s and served in _tied(whole, best):
        return {"best": best, "decision": "keep"}
    if len({_season(m) for m in months}) < 2:
        return {"best": best, "decision": "undecided"}
    if any(
        served in m["sources"] and served in _tied(m, pick(m)) for m in months.values()
    ):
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


class _Extract(dict):
    """An extraction held in memory: the archive unpacks a table at every read."""

    @property
    def files(self) -> list[str]:
        return list(self)


def _open(site: str) -> _Extract:
    z = np.load(OUT / f"extract_{site}.npz")
    return _Extract({k: z[k] for k in z.files})


def zones(site: str, z) -> dict[str, np.ndarray]:
    """Cells of a site, one group per source served there."""
    served = z["served"]
    out = {}
    for name in np.unique(served):
        cells = np.flatnonzero(served == name)
        if len(cells) >= (1 if SITES[site]["kind"] == "insitu" else MIN_CELLS):
            out[str(name)] = cells
    return out


def _km(lat, lon, la: float, lo: float) -> np.ndarray:
    return np.hypot(lat - la, (lon - lo) * np.cos(np.deg2rad(la))) * 111.0


def area(lat: np.ndarray, lon: np.ndarray, insitu: bool) -> list[list[list[float]]]:
    """The water really measured: rings of ``[lon, lat]``, outer ones and holes.

    Read with the even-odd rule. Not the box: a radar sees a fan, and the box of
    five moorings covers the whole Bay of Biscay."""
    from shapely.geometry import MultiPoint, Polygon
    from shapely.ops import unary_union

    k = float(np.cos(np.deg2rad(lat.mean())))
    if insitu:
        radius = MOORING_KM
    else:
        near = [
            np.partition(_km(lat, lon, a, o), 1)[1]
            for a, o in zip(lat, lon, strict=True)
        ]
        radius = AREA_SPACING * float(np.median(near))
    xy = MultiPoint(np.column_stack([lon * k, lat]))
    shape = unary_union([p.buffer(radius / 111.0, quad_segs=4) for p in xy.geoms])
    shape = shape.simplify(radius / 111.0 / 5)
    parts = [shape] if isinstance(shape, Polygon) else list(shape.geoms)
    return [
        [[round(x / k, 3), round(y, 3)] for x, y in ring.coords]
        for p in parts
        for ring in (p.exterior, *p.interiors)
    ]


def gazetteer_passes() -> list[tuple[str, float, float]]:
    fc = json.loads((DOCS / "map" / "gazetteer.geojson").read_text())
    return [
        (f["properties"]["name"], *reversed(f["geometry"]["coordinates"]))
        for f in fc["features"]
        if f["geometry"]["type"] == "Point"
    ]


def _by_month(z, cells: np.ndarray, months: np.ndarray) -> dict[str, dict]:
    out = {}
    for m in np.unique(months):
        rows = np.flatnonzero(months == m)
        if s := score(z, cells, rows):
            out[str(m)] = {**s, "tide_pct": tide_pct(z, cells, rows)}
    return out


def passes_near(z, served: str, cells: np.ndarray, months: np.ndarray) -> list[dict]:
    """The passes with points measured close by, and the hours read at those points."""
    out = []
    for name, la, lo in gazetteer_passes():
        near = cells[_km(z["lat"][cells], z["lon"][cells], la, lo) <= PASS_KM]
        whole = score(z, near, np.arange(len(months))) if len(near) else {}
        if whole and served in whole["sources"]:
            points = zip(z["lat"][near], z["lon"][near], strict=True)
            out.append(
                {
                    "name": name,
                    "points": [[round(float(a), 4), round(float(o), 4)] for a, o in points],
                    "timing": timing(served, whole, _by_month(z, near, months)),
                }
            )
    return out


def score_site(site: str) -> list[dict]:
    z = _open(site)
    months = z["hours"].astype("datetime64[M]")
    rows = []
    for served, cells in zones(site, z).items():
        whole = score(z, cells, np.arange(len(months)))
        if not whole:
            continue
        each = _by_month(z, cells, months)
        la, lo = z["lat"][cells], z["lon"][cells]
        rows.append(
            {
                "site": site,
                "place": SITE_NAMES[site].split(" (")[0],
                "served": served,
                "box": [
                    round(float(x), 2) for x in (la.min(), lo.min(), la.max(), lo.max())
                ],
                "months": {
                    m: {
                        "best": pick(s),
                        "tide_pct": s["tide_pct"],
                        "sources": s["sources"],
                    }
                    for m, s in each.items()
                },
                "area": area(la, lo, SITES[site]["kind"] == "insitu"),
                "timing": timing(served, whole, each),
                "passes": passes_near(z, served, cells, months),
                **whole,
                **verdict(served, whole, each),
            }
        )
    return rows


def by_tide(site: str) -> list[dict]:
    """Each open-sea atlas against the global model, by strength of its tide.

    What sets the threshold under which an atlas leaves the point to the
    global model. Gibraltar is apart: the inflow is stronger than any tide.
    """
    if site == "gibraltar" or SITES[site]["kind"] == "insitu":
        return []
    z = np.load(OUT / f"extract_{site}.npz")
    rows = []
    for key in sorted(k for k in z.files if k.startswith("spring:")):
        name, spring = key[7:], z[key]
        for low, high in zip(TIDE_BINS, TIDE_BINS[1:], strict=False):
            cells = np.flatnonzero((spring >= low) & (spring < high))
            if len(cells) < MIN_CELLS:
                continue
            s = score(z, cells, np.arange(len(z["hours"])))
            if s and name in s["sources"]:
                rows.append(
                    {
                        "site": site,
                        "atlas": name,
                        "tide_from_kt": low,
                        "tide_to_kt": None if np.isinf(high) else high,
                        "cells": s["cells"],
                        "peak_kt": s["measured"]["peak_kt"],
                        "scores": {n: s["sources"][n] for n in (name, GLOBAL)},
                    }
                )
    return rows


def policy() -> dict:
    """The serving policy the scores were computed on."""
    from openwind_data.currents import serving_policy as sp

    return {
        "weak_tide_kt": sp.WEAK_TIDE_KT,
        "ocean_weak_tide_kt": sp.OCEAN_WEAK_TIDE_KT,
        "ocean_atlases": sorted(sp.OCEAN_ATLASES),
        "excluded_boxes": {
            name: [list(box) for box in boxes]
            for name, boxes in sorted(sp.EXCLUDED_BOXES.items())
        },
    }


def cmd_score(args: argparse.Namespace) -> None:
    from concurrent.futures import ProcessPoolExecutor

    sites = [s for s in args.site or SITES if (OUT / f"extract_{s}.npz").exists()]
    with ProcessPoolExecutor(3) as pool:
        tide = pool.map(by_tide, sites)
        rows = [r for part in pool.map(score_site, sites) for r in part]
        bins = [r for part in tide for r in part]
    if not args.site:
        found = {"policy": policy(), "zones": rows, "by_tide": bins}
        (OUT / "scores.json").write_text(json.dumps(found, indent=1) + "\n")
    for r in rows:
        m = r["measured"]
        print(
            f"\n{r['site']} / {r['served']}: {r['cells']} cells, mean {m['mean_kt']} peak "
            f"{m['peak_kt']} kt -> {r['decision']} {r['best']} "
            f"(months: {[x['best'] for x in r['months'].values()]})"
        )
        for n, s in sorted(r["sources"].items(), key=lambda kv: kv[1]["error_kt"]):
            print(f"  {n:34}", "  ".join(f"{k} {v}" for k, v in s.items()))


def would_be_unknown(peak_kt: float, wrong_way_pct: float | None) -> bool:
    """The rule in waiting: strong current, wrong way more than a third of the time."""
    return (
        peak_kt > UNKNOWN_PEAK_KT
        and wrong_way_pct is not None
        and wrong_way_pct > UNKNOWN_WRONG_WAY_PCT
    )


def _served_cells(site: str) -> list[tuple[str, bool, bool]]:
    """(source, above the peak limit, unknown whole and every month) per cell.

    The cell is scored on its own, on its strongest quarter. One cell of a
    radar is noisy: the count says where to look, the zone decides."""
    z = np.load(OUT / f"extract_{site}.npz")
    days, months = (z["hours"].astype(f"datetime64[{x}]") for x in "DM")
    data = {k: z[k] for k in z.files}
    out = []
    for i, served in enumerate(z["served"]):
        cell = np.array([i])
        pair = (
            ("smoc:utotal", "smoc:vtotal")
            if served == GLOBAL
            else (f"tide_u:{served}", f"tide_v:{served}")
        )
        if pair[0] not in data:
            continue
        a, b = (data[k][:, cell].astype(float) for k in pair)
        u, v = (data[k][:, cell].astype(float) for k in ("obs_u", "obs_v"))
        ok = np.isfinite(a) & np.isfinite(b) & np.isfinite(u) & np.isfinite(v)
        speed = np.hypot(u, v)
        if ok.sum() < MIN_PAIRS_MOORING:
            continue
        peaks = _peaks(speed, ok, days)
        if not np.isfinite(peaks).any():
            continue
        peak = float(np.nanmedian(peaks))
        strong = ok & (speed >= max(STRONG_KT, float(np.percentile(speed[ok], 75))))
        wrong = a * u + b * v < 0
        each = [strong] + [strong & (months == m)[:, None] for m in np.unique(months)]
        shares = [100 * float(wrong[k].mean()) for k in each if k.sum() >= 15]
        out.append(
            (
                str(served),
                peak > UNKNOWN_PEAK_KT,
                bool(shares) and all(would_be_unknown(peak, x) for x in shares),
            )
        )
    return out


def cmd_unknown(args: argparse.Namespace) -> None:
    """What the rule in waiting would change. Prints, writes nothing."""
    zones = json.loads((OUT / "scores.json").read_text())["zones"]
    print("Whole zones:")
    for r in zones:
        way = r["sources"].get(r["served"], {}).get("wrong_way_pct")
        if would_be_unknown(r["measured"]["peak_kt"], way):
            print(f"  {r['site']} / {r['served']}: {way:.0f} % wrong way")
    print("Cells, wrong over the whole record and in each month:")
    for site in args.site or sorted({r["site"] for r in zones}):
        cells = _served_cells(site)
        for name in sorted({c[0] for c in cells}):
            strong = [c for c in cells if c[0] == name and c[1]]
            bad = sum(c[2] for c in strong)
            if bad:
                print(f"  {site} / {name}: {bad} of {len(strong)}")


# --------------------------------------------------------------------------
# publish: what is committed. Scores only, never a value of an atlas.

SITE_NAMES = {
    "iroise": "Mer d'Iroise",
    "cosyna": "Baie Allemande",
    "euskoos": "Pays basque",
    "moorings": "Golfe de Gascogne (courantomètres)",
    "gibraltar": "Détroit de Gibraltar",
    "whub": "Nord de la Cornouaille",
    "galicia": "Galice",
    "lisboa": "Lisbonne",
    "algarve": "Algarve",
    "ebro": "Delta de l'Èbre",
    "ibiza": "Canal d'Ibiza",
    "ligurie": "Mer Ligure",
    "bonifacio": "Nord de la Sardaigne",
    "malte": "Canal de Malte",
    "trieste": "Golfe de Trieste",
    "skagerrak": "Skagerrak",
    "vestlandet": "Norvège de l'Ouest",
    "salerne": "Golfe de Salerne",
    "sicile": "Sud-ouest de la Sicile",
    "catalogne": "Catalogne",
    "canaries": "Canaries",
    "antilles": "Porto Rico, côte sud-ouest",
    "hawai": "Hawaï",
    "san_francisco": "San Francisco",
    "juan_de_fuca": "Détroits de Juan de Fuca et de Géorgie",
    "californie_sud": "Californie du Sud",
    "new_york": "Baie de New York",
}
DECISIONS = {
    "keep": "gardée",
    "undecided": "gardée, à revoir",
    "no_stake": "gardée, sans enjeu",
    "change": "à changer",
}


def source_name(label: str) -> str:
    if label == GLOBAL:
        return "modèle mondial"
    if label == "shom":
        return "SHOM"
    owner, *zone, grid = label.split("_")
    size = int(grid.rstrip("m"))
    grid = f"{size} m" if size < 1000 else f"{size / 1000:g} km".replace(".", ",")
    owner = {"marc": "MARC", "bsh": "BSH", "cmems": "Copernicus"}[owner]
    return f"{owner} {' '.join(zone).upper()} {grid}"


def _cells(s: dict) -> list[str]:
    way = "" if s["wrong_way_pct"] is None else f"{s['wrong_way_pct']:.0f} %"
    error = f"{s['error_kt']:.2f}".replace(".", ",")
    return [f"{s['peak_pct']:.0f} %", way, f"{s['late_min']:+d} min", error]


def _table(head: list[str], rows: list[list[str]]) -> str:
    lines = [head, ["---"] * len(head), *rows]
    return "\n".join("| " + " | ".join(x) + " |" for x in lines)


WHY_NOT = {
    "months": "non, un seul mois",
    "tide": "non, trop peu de marée",
    "rise": "non, aucun calage net",
    "steady": "non, les mois se contredisent",
}


def _timing_table(found: dict) -> str:
    """Whether the hours can be judged, zones then passes, the clearest first."""
    rows = []
    for r in found["zones"]:
        tide = [m["tide_pct"] for m in r["months"].values() if m["tide_pct"] is not None]
        whole = [(SITE_NAMES[r["site"]], r["timing"], f"{min(tide)} %" if tide else "")]
        near = [(p["name"], p["timing"], "") for p in r["passes"]]
        for name, t, share in whole + near:
            rise = "" if t["rise_pct"] is None else f"{t['rise_pct']:.0f} %"
            lag = f"{t['late_min']:+d} min" if t["conclusive"] else ""
            end = "oui" if t["conclusive"] else WHY_NOT[t["why_not"]]
            rows.append(
                (not t["conclusive"], [name, source_name(r["served"]), share, rise, end, lag])
            )
    head = ["Lieu", "Source", "Part de marée", "Erreur en plus à 1 h", "On peut conclure"]
    ranked = sorted(rows, key=lambda r: r[0])
    return _table([*head, "Décalage"], [cells for _, cells in ranked])


def tables(found: dict) -> dict[str, str]:
    kt = lambda x: f"{x:.1f}".replace(".", ",")  # noqa: E731
    zones, out = [], {}
    for r in sorted(found["zones"], key=lambda r: -r["measured"]["peak_kt"]):
        ranked = sorted(
            (n for n in r["sources"] if servable(n)),
            key=lambda n: (n != r["served"], n != r["best"]),
        )
        for i, n in enumerate(ranked):
            place = (
                [
                    f"**{SITE_NAMES[r['site']]}** ({r['cells']})",
                    kt(r["measured"]["peak_kt"]),
                ]
                if i == 0
                else ["", ""]
            )
            name = f"**{source_name(n)}**" if n == r["served"] else source_name(n)
            end = DECISIONS[r["decision"]] if i == 0 else ""
            zones.append([*place, name, *_cells(r["sources"][n]), end])
    head = [
        "Lieu (points)",
        "Pointe mesurée (kt)",
        "Source",
        "Pointes rendues",
        "Mauvais sens",
    ]
    head += ["Heure", "Erreur (kt)", "Source servie"]
    out["zones"] = _table(head, zones)
    rows = []
    for r in sorted(
        found["by_tide"], key=lambda r: (r["tide_from_kt"], r["atlas"], r["site"])
    ):
        high = r["tide_to_kt"]
        a, g = r["scores"][r["atlas"]], r["scores"][GLOBAL]
        rows.append(
            [
                f"plus de {kt(r['tide_from_kt'])}"
                if high is None
                else f"{kt(r['tide_from_kt'])} à {kt(high)}",
                source_name(r["atlas"]),
                f"{SITE_NAMES[r['site']]} ({r['cells']})",
                f"{a['peak_pct']:.0f} % / {g['peak_pct']:.0f} %",
                f"{a['wrong_way_pct']:.0f} % / {g['wrong_way_pct']:.0f} %",
                f"{a['error_kt']:.2f} / {g['error_kt']:.2f}".replace(".", ","),
            ]
        )
    out["timing"] = _timing_table(found)
    head = [
        "Marée de vive-eau (kt)",
        "Atlas",
        "Lieu (points)",
        "Pointes rendues",
        "Mauvais sens",
    ]
    out["by_tide"] = _table([*head, "Erreur (kt)"], rows)
    return out


def cmd_publish(args: argparse.Namespace) -> None:
    found = json.loads((OUT / "scores.json").read_text())
    if found["policy"] != policy():
        raise SystemExit(
            "the scores are older than the serving policy: extract and score again"
        )
    (DOCS / "evaluation.json").write_text(
        json.dumps(found, ensure_ascii=False, separators=(",", ":")) + "\n"
    )
    page = DOCS / "evaluation.md"
    text = page.read_text()
    for name, table in tables(found).items():
        start, end = f"<!-- table:{name} -->", f"<!-- /table:{name} -->"
        before, rest = text.split(start)
        text = f"{before}{start}\n\n{table}\n\n{end}{rest.split(end)[1]}"
    page.write_text(text)
    print(f"{len(found['zones'])} zones published in {page}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(required=True)
    d = sub.add_parser("download")
    d.add_argument("--site", nargs="*")
    d.add_argument("--radar-only", action="store_true")
    d.set_defaults(run=cmd_download)
    for name, run in (
        ("extract", cmd_extract),
        ("score", cmd_score),
        ("unknown", cmd_unknown),
        ("publish", cmd_publish),
    ):
        q = sub.add_parser(name)
        if name != "publish":
            q.add_argument("--site", nargs="*")
        q.set_defaults(run=run)
    args = p.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
