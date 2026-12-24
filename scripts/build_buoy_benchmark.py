#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The world's drifting buoys against the global model: our evaluation set.

One row per hour a buoy was tracked, with the velocity it measured and, at the
same place and hour, the three parts of the global model's current (tide,
general circulation, wave drift). No tidal atlas in it: a source is scored by
predicting its tide at these rows (``fit_current_weights.py``), so the set is
built once and every source to come is judged on the same hours.

Buoys: Copernicus Marine, INSITU_GLO_PHY_UV_DISCRETE_NRT_013_048 (monthly
files). Model: Copernicus Marine, SMOC (GLOBAL_ANALYSISFORECAST_PHY_001_024).
Both free to reuse with credit. Credentials: ``COPERNICUSMARINE_SERVICE_*``.

Which buoys: every month of a stratified draw, so that no ocean outweighs the
others. ``COASTS`` (where people sail) are drawn densely, then six months of
buoy per ten-degree square of the rest of the world. ``--also`` adds a list of
files (the 2026-12 European set).

    python scripts/build_buoy_benchmark.py --out build/bouees [--also list.txt]

Every step skips what is already on disk: run it again after a failure.
"""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

DRIFTERS = "cmems_obs-ins_glo_phy-cur_nrt_drifter_irr"
SMOC = "cmems_mod_glo_phy_anfc_merged-uv_PT1H-i"
# SMOC starts on 2020-11-01; the monthly files are complete from the year after.
FIRST_MONTH = "2021"
MS_TO_KN = 1 / 0.514444
SEED = 3
PER_COAST, PER_SQUARE = 200, 6
# Name: south, north, west, east, the longitude past 180 in the east.
COASTS: dict[str, tuple[float, float, float, float]] = {
    "europe_nord": (44, 63, -16, 13),
    "mediterranee_ouest": (35, 44.5, -5.5, 16),
    "mediterranee_est": (30, 46, 12, 36),
    "iberie_canaries": (26, 44.5, -22, -5.5),
    "gulf_stream": (25, 45, -82, -58),
    "caraibes": (8, 28, -98, -58),
    "californie": (22, 50, -135, -108),
    "bresil": (-40, -5, -55, -30),
    "aiguilles": (-42, -22, 10, 40),
    "mozambique": (-26, 0, 32, 60),
    "kuroshio": (20, 42, 118, 150),
    "asie_sud_est": (-12, 22, 95, 130),
    "australie_est": (-45, -10, 140, 162),
    "australie_ouest": (-40, -10, 108, 140),
    "nouvelle_zelande": (-50, -32, 162, 185),
    "inde": (0, 25, 50, 95),
}


def drift_name(path: str) -> str:
    return path.rsplit("/", 1)[-1]


def select(out: Path, also: Path | None) -> dict[str, str]:
    """File path in the product to region name."""
    index = out / "index" / "index_monthly.txt"
    if not index.exists():
        import copernicusmarine as cm

        cm.get(
            dataset_id=DRIFTERS,
            index_parts=True,
            output_directory=str(out / "index"),
            no_directories=True,
            disable_progress_bar=True,
        )
    pools: dict[str, list[str]] = {}
    region_of: dict[str, str] = {}
    for line in index.read_text().splitlines():
        cells = line.split(",")
        if line.startswith("#") or "EWCT" not in line or cells[6] < FIRST_MONTH:
            continue
        try:
            south, north, west, east = map(float, cells[2:6])
        except ValueError:
            continue
        if east - west > 180:  # crosses the antimeridian
            continue
        name = next(
            (
                z
                for z, (s, n, w, e) in COASTS.items()
                if south >= s and north <= n and west >= w and east <= e
            ),
            None,
        )
        square = f"{int((south + north) / 2 // 10) * 10:+d}_{int((west + east) / 2 // 10) * 10:+d}"
        key = name or f"large_{square}"
        pools.setdefault(key, []).append(cells[1])
        region_of[cells[1]] = name or "large"
    rng = np.random.default_rng(SEED)
    kept: dict[str, str] = {}
    for key in sorted(pools):
        files = sorted(pools[key])
        size = PER_SQUARE if key.startswith("large_") else PER_COAST
        for i in rng.permutation(len(files))[:size]:
            kept[files[i]] = region_of[files[i]]
    if also is not None:
        for f in also.read_text().split():
            kept.setdefault(f, region_of.get(f, "europe_nord"))
    return kept


def download_drifters(out: Path, files: list[str], jobs: int) -> None:
    """In several processes: the client fetches a list one file at a time."""
    folder = out / "drifters"
    folder.mkdir(parents=True, exist_ok=True)
    missing = [f for f in files if not (folder / drift_name(f)).exists()]
    print(f"buoys: {len(files)} monthly files, {len(missing)} to download", flush=True)
    running = []
    for i in range(jobs):
        part = missing[i::jobs]
        if not part:
            continue
        listing = out / f"files_{i}.txt"
        listing.write_text("\n".join(part) + "\n")
        code = (
            "import copernicusmarine as cm; cm.get("
            f"dataset_id={DRIFTERS!r}, dataset_part='monthly', file_list={str(listing)!r}, "
            f"output_directory={str(folder)!r}, no_directories=True, "
            "disable_progress_bar=True, overwrite=True)"
        )
        running.append(
            subprocess.Popen(
                [sys.executable, "-W", "ignore", "-c", code],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        )
    for p in running:
        p.wait()
    got = sum((folder / drift_name(f)).exists() for f in files)
    print(f"buoys: {got}/{len(files)} on disk", flush=True)


def read_drifters(out: Path, kept: dict[str, str]):
    """Hourly, quality-controlled, and coherent with the buoy's own track."""
    import polars as pl
    import xarray as xr

    region = {drift_name(f): r for f, r in kept.items()}
    frames = []
    for path in sorted((out / "drifters").glob("*.nc")):
        if path.name not in region:
            continue
        try:
            with xr.open_dataset(path) as ds:
                if "EWCT" not in ds:
                    continue
                e, n = ds.EWCT.values, ds.NSCT.values
                k = int(np.isfinite(e).sum(0).argmax()) if e.ndim == 2 else None

                def level(name: str, size: int, ds=ds, k=k) -> np.ndarray | None:
                    if name not in ds:
                        return None
                    v = ds[name].values
                    v = v[:, k] if v.ndim == 2 and k is not None else v
                    return v if v.shape == (size,) else None

                if k is not None:
                    e, n = e[:, k], n[:, k]
                lat, lon = ds.LATITUDE.values, ds.LONGITUDE.values
                t = ds.TIME.values.astype("datetime64[s]").astype("int64")
                if lat.shape != e.shape or lon.shape != e.shape:
                    continue
                ok = np.isfinite(e) & np.isfinite(n) & (t % 3600 == 0)
                for flag in ("EWCT_QC", "NSCT_QC", "POSITION_QC"):
                    q = level(flag, len(e))
                    if q is not None:
                        ok &= np.isin(q, (0, 1, 2))
                depth = level("DEPH", len(e))
                off = str(ds.attrs.get("estimated_drogue_off_date", "")).strip().rstrip("Z")
        except (OSError, ValueError, KeyError):
            continue
        # 1: the 15 m drogue still holds; 0: lost, the buoy follows the
        # surface; -1: the file does not say.
        try:
            drogue = (t < np.datetime64(off, "s").astype("int64")).astype(np.int8)
        except ValueError:
            drogue = np.full(len(e), -1, np.int8)
        frames.append(
            pl.DataFrame(
                {
                    "platform": path.name.split("_DC_")[1].rsplit("_", 1)[0],
                    "region": region[path.name],
                    "time": t[ok],
                    "lat": lat[ok].astype(np.float64),
                    "lon": lon[ok].astype(np.float64),
                    "depth_m": (depth if depth is not None else np.full(len(e), np.nan))[ok].astype(
                        np.float32
                    ),
                    "drogue": drogue[ok],
                    "u_obs": (e[ok] * MS_TO_KN).astype(np.float32),
                    "v_obs": (n[ok] * MS_TO_KN).astype(np.float32),
                }
            )
        )
    d = pl.concat(frames).unique(["platform", "time"]).sort("platform", "time")
    # A velocity the track contradicts by more than 0.7 kt is a bad fix.
    over = (pl.col("time").shift(-1) - pl.col("time").shift(1)).over("platform")
    cos = pl.col("lat").radians().cos()
    vx = (pl.col("lon").shift(-1) - pl.col("lon").shift(1)).over("platform") * 111200 * cos / over
    vy = (pl.col("lat").shift(-1) - pl.col("lat").shift(1)).over("platform") * 111200 / over
    gap = ((vx * MS_TO_KN - pl.col("u_obs")) ** 2 + (vy * MS_TO_KN - pl.col("v_obs")) ** 2).sqrt()
    allowed = 0.7 + 0.2 * ((vx * MS_TO_KN) ** 2 + (vy * MS_TO_KN) ** 2).sqrt()
    return d.filter(over.is_between(7200, 6 * 7200) & (gap < allowed))


def in_turn(pieces: list, wanted: int) -> list:
    """The pieces to read: regions take turns, and within one, buoys do.

    Two pieces out of three from buoys on the surface (drogue lost), which is
    where a boat floats, as long as the region has some.
    """
    queues: dict[tuple[str, bool], list] = {}
    seen: dict[tuple[str, str], int] = {}
    shuffled = [pieces[i] for i in np.random.default_rng(SEED).permutation(len(pieces))]
    for p in shuffled:
        key = p["region"][0], bool((p["drogue"] == 0).mean() > 0.5)
        buoy = key[0], p["platform"][0]
        seen[buoy] = seen.get(buoy, 0) + 1
        queues.setdefault(key, []).append((seen[buoy], len(queues.get(key, [])), p))
    for q in queues.values():
        q.sort(key=lambda x: x[:2], reverse=True)
    regions = sorted({r for r, _ in queues})
    kept: list = []
    while len(kept) < wanted and any(queues.values()):
        for region in regions:
            for surface in (True, True, False):
                q = queues.get((region, surface)) or queues.get((region, not surface))
                if q:
                    kept.append(q.pop()[2])
    return kept[:wanted]


def model_parts(out: Path, d, jobs: int, wanted: int) -> None:
    """The global model's parts, at the nearest cell, by pieces of ten days.

    Read from the store laid out by time series, without dask: only the chunks
    under the buoy are fetched, about 15 MB per piece.
    """
    import copernicusmarine as cm
    import polars as pl
    import xarray as xr

    logging.getLogger("copernicusmarine").setLevel(logging.ERROR)
    folder = out / "model"
    folder.mkdir(exist_ok=True)
    d = d.with_columns((pl.col("time") // (10 * 86400)).alias("piece"))
    pieces = [p for p in d.partition_by("platform", "piece") if len(p) >= 24]
    total = len(pieces)
    pieces = in_turn(pieces, wanted)
    print(f"model: {len(pieces)} pieces out of {total}", flush=True)
    started = time.time()
    model = cm.open_dataset(
        dataset_id=SMOC,
        service="arco-time-series",
        variables=["utide", "vtide", "uo", "vo", "vsdx", "vsdy"],
        chunk_size_limit=0,
    ).isel(depth=0)

    def one(p) -> str:
        path = folder / f"{p['platform'][0]}_{p['piece'][0]}.parquet"
        if path.exists():
            return ""
        at = {
            "time": xr.DataArray(p["time"].to_numpy().astype("datetime64[s]"), dims="p"),
            "latitude": xr.DataArray(p["lat"].to_numpy(), dims="p"),
            "longitude": xr.DataArray(p["lon"].to_numpy(), dims="p"),
        }
        error = ""
        for _ in range(3):
            try:
                r = model.sel(at, method="nearest").load()
                v = {k: r[k].values * MS_TO_KN for k in r.data_vars}
                fresh = path.with_suffix(".tmp")
                p.drop("piece").with_columns(
                    pl.Series("u_tide", v["utide"], dtype=pl.Float32),
                    pl.Series("v_tide", v["vtide"], dtype=pl.Float32),
                    pl.Series("u_general", v["uo"], dtype=pl.Float32),
                    pl.Series("v_general", v["vo"], dtype=pl.Float32),
                    pl.Series("u_waves", v["vsdx"], dtype=pl.Float32),
                    pl.Series("v_waves", v["vsdy"], dtype=pl.Float32),
                ).write_parquet(fresh)
                fresh.replace(path)
                return ""
            except Exception as exc:  # noqa: BLE001
                error = f"{path.stem}: {type(exc).__name__} {str(exc)[:100]}"
        return error

    failed = 0
    with ThreadPoolExecutor(jobs) as pool:
        for i, error in enumerate(pool.map(one, pieces)):
            if error:
                failed += 1
                print("failed", error, flush=True)
            if i % 1000 == 0:
                print(
                    f"model: {i}/{len(pieces)}, {time.time() - started:.0f} s",
                    flush=True,
                )
    print(f"model: done, {failed} failed", flush=True)


def name_regions(d):
    """The first box that holds a whole month of the buoy, "large" without one.

    From the positions themselves. The bounds of the product's index are wrong
    for a buoy that crosses the antimeridian: 54 of the Pacific were filed under
    Europe that way.
    """
    import polars as pl

    month = [pl.col("platform"), pl.from_epoch("time").dt.truncate("1mo")]
    lat = [pl.col("lat").min().over(month), pl.col("lat").max().over(month)]
    name = pl.lit("large")
    for region, (south, north, west, east) in reversed(COASTS.items()):
        lon = (pl.col("lon") - west) % 360 + west
        inside = (lat[0] >= south) & (lat[1] <= north) & (lon.max().over(month) <= east)
        name = pl.when(inside).then(pl.lit(region)).otherwise(name)
    return d.with_columns(name.alias("region"))


def pack(out: Path) -> Path:
    import polars as pl

    d = pl.read_parquet(sorted((out / "model").glob("*.parquet")))
    parts = ["u_tide", "v_tide", "u_general", "v_general", "u_waves", "v_waves"]
    d = d.filter(pl.all_horizontal(pl.col(c).is_finite() for c in parts))
    d = name_regions(d).sort("region", "platform", "time")
    path = out / "buoys.parquet"
    d.write_parquet(path, compression="zstd", compression_level=12)
    print(
        d.group_by("region")
        .agg(
            pl.len().alias("hours"),
            pl.col("platform").n_unique().alias("buoys"),
            (pl.col("drogue") == 0).sum().alias("surface_h"),
            (pl.col("drogue") == 1).sum().alias("drogued_h"),
        )
        .sort("region")
    )
    print(f"{path}: {len(d)} h, {path.stat().st_size / 1e6:.0f} MB")
    return path


def main() -> None:
    warnings.filterwarnings("ignore")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--also", type=Path, help="more files of the product, one path per line")
    ap.add_argument("--pieces", type=int, default=5000, help="ten-day pieces of buoy to keep")
    ap.add_argument("--jobs", type=int, default=24)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    kept = select(args.out, args.also)
    download_drifters(args.out, sorted(kept), args.jobs)
    model_parts(args.out, read_drifters(args.out, kept), args.jobs, args.pieces)
    pack(args.out)


if __name__ == "__main__":
    main()
