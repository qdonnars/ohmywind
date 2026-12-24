# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Build ``port_levels.csv``: the published tide levels of the French ports.

Reads the SHOM's « Références altimétriques maritimes » (RAM), a tab-separated
file under Licence Ouverte 2.0 (https://dx.doi.org/10.17183/MAREE_COURANTS_RAM,
also on data.gouv.fr), and the harmonic atlases, and writes one row per port of
the Atlantic, Channel and North Sea coasts:

- ``mean_level_m``: the mean level above chart datum (NM);
- ``mean_range_m``: the mean of the spring and neap ranges;
- ``shift_m``: how much lower than the atlas's lowest predicted tide the
  chart datum lies there. Left empty where the atlas has no sound cell near the
  port, or one whose range is more than 10 % off the published one: such a cell
  says nothing about the datum.

Run again when the SHOM updates the file or when an atlas is rebuilt::

    uv run --project packages/data-adapters python scripts/build_port_levels.py \
        --ram RAM.csv --atlas-dir build/marc
"""

from __future__ import annotations

import argparse
import csv
import io
from pathlib import Path

from openwind_data.currents.marc_atlas import MarcAtlasRegistry
from openwind_data.currents.port_levels import _RANGE_PER_M2

OUT = (
    Path(__file__).resolve().parents[1]
    / "packages/data-adapters/src/openwind_data/currents/port_levels.csv"
)
# The coasts the height atlases hold: neither the Mediterranean nor overseas.
BOX = (42.0, 52.0, -6.0, 3.0)
MAX_RANGE_GAP = 0.10


def _number(raw: str | None) -> float | None:
    try:
        return float((raw or "").strip().replace(",", "."))
    except ValueError:
        return None


def _shift(
    registry: MarcAtlasRegistry, lat: float, lon: float, level: float, rng: float
):
    atlas = registry.covers(lat, lon)
    if atlas is None:
        return None
    nearest = registry._best_cell(
        atlas, lat, lon, required_col="M2_h_amp", neighbours=True
    )
    found = registry._sound_height_cell(atlas, lat, lon, nearest) if nearest else None
    if found is None:
        return None
    df, idx = found
    if abs(df["M2_h_amp"][idx] * _RANGE_PER_M2 / rng - 1.0) > MAX_RANGE_GAP:
        return None
    return level + float(df["z0_hydro_m"][idx])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ram", type=Path, required=True)
    parser.add_argument("--atlas-dir", type=Path, required=True)
    args = parser.parse_args()
    raw = args.ram.read_bytes()
    text = raw.decode("utf-8") if b"\xc3\xa9" in raw else raw.decode("latin-1")
    registry = MarcAtlasRegistry.from_directory(args.atlas_dir)
    rows = []
    for r in csv.DictReader(io.StringIO(text), delimiter="\t"):
        lat, lon = _number(r["LATITUDE"]), _number(r["LONGITUDE"])
        levels = [_number(r[k]) for k in ("PMVE", "BMVE", "PMME", "BMME", "NM")]
        if lat is None or lon is None or None in levels:
            continue
        if not (BOX[0] < lat < BOX[1] and BOX[2] < lon < BOX[3]):
            continue
        pmve, bmve, pmme, bmme, nm = levels
        rng = (pmve - bmve + pmme - bmme) / 2.0
        shift = _shift(registry, lat, lon, nm, rng)
        rows.append(
            [r["SITE"].strip(), f"{lat:.5f}", f"{lon:.5f}", f"{nm:.2f}", f"{rng:.3f}"]
            + ["" if shift is None else f"{shift:.2f}"]
        )
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(
            ["name", "lat", "lon", "mean_level_m", "mean_range_m", "shift_m"]
        )
        writer.writerows(rows)
    print(
        f"{len(rows)} ports, {sum(1 for r in rows if r[-1])} with a datum shift -> {OUT}"
    )


if __name__ == "__main__":
    main()
