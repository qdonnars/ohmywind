#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars
"""The maximum current of the global model, cell by cell, over 15 days hourly.

The same measure as the atlas images (``build_tidal_world_raster.py``: the
fastest hour of one spring/neap cycle from 1 March 2026), read here from the
model itself: Copernicus Marine SMOC, total current (tide, circulation, wind
and waves), 1/12 degree, the one Open-Meteo serves. No cell is altered.

One day at a time, each kept as its own maximum, so an interrupted run goes on
where it stopped. Offline; Copernicus credentials in ``.env``.

Usage, from ``packages/data-adapters``::

    env -u VIRTUAL_ENV uv run --with copernicusmarine --with xarray \\
        --with netcdf4 python ../../scripts/fetch_global_max_current.py OUT_DIR
"""

from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np

DATASET = "cmems_mod_glo_phy_anfc_merged-uv_PT1H-i"
START = date(2026, 3, 1)
DAYS = 15


def main() -> int:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    from bench_observations import _load_credentials

    _load_credentials()
    import copernicusmarine as cm
    import xarray as xr

    best = None
    for k in range(DAYS):
        day = START + timedelta(days=k)
        kept = out / f"max_{day}.npz"
        if not kept.exists():
            raw = out / f"raw_{day}.nc"
            cm.subset(
                dataset_id=DATASET,
                variables=["utotal", "vtotal"],
                start_datetime=f"{day}T00:00:00",
                end_datetime=f"{day}T23:59:59",
                output_directory=str(out),
                output_filename=raw.name,
                overwrite=True,
                disable_progress_bar=True,
            )
            with xr.open_dataset(raw) as ds:
                top = None
                for t in range(ds.sizes["time"]):
                    now = ds.isel(time=t)
                    ms = np.hypot(
                        now["utotal"].squeeze().values, now["vtotal"].squeeze().values
                    )
                    top = ms if top is None else np.fmax(top, ms)
                np.savez_compressed(
                    kept,
                    lat=ds["latitude"].values,
                    lon=ds["longitude"].values,
                    ms=top.astype("float32"),
                    hours=ds.sizes["time"],
                )
            raw.unlink()
        with np.load(kept) as z:
            lat, lon, ms, hours = z["lat"], z["lon"], z["ms"], int(z["hours"])
        print(f"{day}: {hours} h, max {np.nanmax(ms):.2f} m/s", flush=True)
        best = ms if best is None else np.fmax(best, ms)
    np.savez_compressed(out / "global_max.npz", lat=lat, lon=lon, ms=best)
    print("done", best.shape, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
