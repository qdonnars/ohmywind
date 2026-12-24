#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The buoys of the notebook ``docs/recherche/courant-sans-bouee.ipynb``.

The surface buoys of every ocean with the three parts of the global model, plus:

- ``u_regional``, ``v_regional``: the general circulation of the regional model,
  in the Mediterranean since November 2024;
- ``u_local``, ``v_local``, ``local_source``: the tide of a local atlas, only
  those we may hand on (BSH, Copernicus). The atlases of Ifremer and SHOM are
  left out, and so is every value computed from them.

    python scripts/build_public_buoys.py build/bouees/buoys.parquet \\
        --served build/bouees/buoys-served.parquet --atlases <atlas dir> \\
        --out build/bouees/buoys-public.parquet
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import polars as pl
from build_weight_grid import sea_of
from fit_current_weights import cascade_tide

SURFACE = (pl.col("drogue") == 0) | ((pl.col("drogue") == -1) & (pl.col("depth_m").abs() <= 1.5))
KEY = ["platform", "time"]
OURS_TO_SHARE = ("bsh", "cmems")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("buoys", type=Path)
    ap.add_argument("--served", type=Path, required=True, help="what add_regional_current.py wrote")
    ap.add_argument("--atlases", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    d = pl.read_parquet(args.buoys).filter(SURFACE)
    assert not d.select(KEY).is_duplicated().any()
    med = pl.read_parquet(args.served).filter(SURFACE)
    med = med.filter(pl.Series(sea_of(med["lat"].to_numpy(), med["lon"].to_numpy()) == 1))
    d = d.join(med.select(*KEY, u_regional="u_general", v_regional="v_general"), on=KEY, how="left")
    tide, source = cascade_tide(d, args.atlases)
    shared = np.array([str(s).startswith(OURS_TO_SHARE) for s in source])
    tide[~shared] = np.nan
    d = d.with_columns(
        pl.Series("u_local", tide[:, 0]).fill_nan(None),
        pl.Series("v_local", tide[:, 1]).fill_nan(None),
        pl.Series(
            "local_source", [str(s) if ok else None for s, ok in zip(source, shared, strict=True)]
        ),
    ).with_columns(pl.col("^[uv]_.*$").cast(pl.Float32).round(4))
    d = d.drop("depth_m", "drogue").sort("region", *KEY)
    d.write_parquet(args.out, compression="zstd", compression_level=15)
    print(
        f"{len(d)} hours, {d['platform'].n_unique()} buoys, {args.out.stat().st_size / 1e6:.1f} MB"
    )
    print(d.group_by("local_source").len().sort("len"))


if __name__ == "__main__":
    main()
