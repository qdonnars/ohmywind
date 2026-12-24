# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The global model's current in its parts, from Copernicus Marine to our disk.

Open-Meteo serves the total of the same model (SMOC) and nothing else. The
equation of ``openwind_data.currents.surface`` needs the tide, the general
circulation and the wave drift apart, so this deployment fetches them itself,
for Europe, twice a day: ten days, 370 MB on disk, read by memory map.

Run as a process of its own by ``GlobalPartsRefresher``: the download takes
half a minute and 0.8 GB, given back when it exits. By hand::

    python fetch_global_parts.py /some/dir

Needs ``COPERNICUSMARINE_SERVICE_USERNAME`` and ``..._PASSWORD`` (a free
account). ``dir/current`` is a link to the last complete run, replaced in one
rename: a reader never sees half a file.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

DATASET = "cmems_mod_glo_phy_anfc_merged-uv_PT1H-i"
# South, west, north, east: the Canaries, the Azores, Lofoten's south, Batumi.
AREA = (27.0, -32.0, 66.0, 42.0)
# Each part as the model gives it. Never the total less the others: while the
# producer writes a new forecast, the total and its parts are not of one run.
TIDE = ("utide", "vtide")
SLOW = ("uo", "vo", "vsdx", "vsdy")
SLOW_STEP_H = 3
JOBS = 8
MS_TO_KT = 1 / 0.514444
UNITS_PER_KT = 1000.0
CURRENT_LINK = "current"
USERNAME_ENV = "COPERNICUSMARINE_SERVICE_USERNAME"
PASSWORD_ENV = "COPERNICUSMARINE_SERVICE_PASSWORD"
REFRESH_S = 12 * 3600
RETRY_S = 30 * 60
FETCH_TIMEOUT_S = 40 * 60

_logger = logging.getLogger(__name__)


def fetch(root: Path) -> Path:
    """Download the window and put it in place. Returns the directory written."""
    import copernicusmarine as cm
    import numpy as np

    south, west, north, east = AREA
    ds = cm.open_dataset(
        dataset_id=DATASET,
        # The copy cut by hour: the client would pick the one cut by place, which
        # takes minutes for each field of a whole area.
        service="arco-geo-series",
        # Without dask: it would read fifty hours of the world to give one.
        chunk_size_limit=0,
        variables=list(TIDE + SLOW),
        minimum_latitude=south,
        maximum_latitude=north,
        minimum_longitude=west,
        maximum_longitude=east,
    )
    ds = ds.isel(depth=0) if "depth" in ds.dims else ds
    today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    ds = ds.sel(time=slice((today - timedelta(days=1)).replace(tzinfo=None), None))
    hours = ds.time.values.astype("datetime64[s]").astype("int64")
    # Whole blocks of three hours, both ends included.
    n = (len(hours) - 1) // SLOW_STEP_H * SLOW_STEP_H + 1
    if n < 48 or np.any(np.diff(hours[:n]) != 3600):
        raise RuntimeError(f"unexpected hours: {len(hours)} steps")
    lat, lon = ds.latitude.values.astype(float), ds.longitude.values.astype(float)

    def ints(a: np.ndarray) -> np.ndarray:
        return np.rint(a * MS_TO_KT * UNITS_PER_KT).astype(np.int16)

    first = ds.isel(time=0).load()
    wet = np.logical_and.reduce([np.isfinite(first[k].values) for k in (*TIDE, "uo", "vo")])
    cells = int(wet.sum())
    if cells < 100_000:
        raise RuntimeError(f"only {cells} sea cells")
    # The wave model stops short of some straits (Gibraltar): no drift there.
    calm = ~np.isfinite(first["vsdx"].values[wet])
    rows = np.full(wet.shape, -1, dtype=np.int32)
    rows[wet] = np.arange(cells, dtype=np.int32)

    # What a run stopped half-way (the forty minutes, a crash) left behind.
    for left in root.glob(".run-*"):
        shutil.rmtree(left, ignore_errors=True)
    name = f"run-{datetime.now(UTC):%Y%m%dT%H%M%S}"
    part = root / f".{name}"
    part.mkdir(parents=True)
    try:
        mode = np.lib.format.open_memmap
        tide = mode(part / "tide.npy", "w+", np.int16, (cells, n, 2))
        slow = mode(part / "slow.npy", "w+", np.int16, (cells, (n - 1) // SLOW_STEP_H + 1, 4))

        def one_hour(i: int) -> bool:
            """The tide of each hour; the rest, slower, every third one.

            False when the hour is not there yet: while the producer writes a
            new forecast, its last day reads as empty, not as still water.
            """
            whole = i % SLOW_STEP_H == 0
            names = TIDE + SLOW if whole else TIDE
            v = {k: ds[k].isel(time=i).values[wet] for k in names}
            for k in ("vsdx", "vsdy") if whole else ():
                v[k][calm] = 0.0
            if not all(np.isfinite(a).all() for a in v.values()):
                return False
            for k, field in enumerate(TIDE):
                tide[:, i, k] = ints(v[field])
            if whole:
                for k, field in enumerate(SLOW):
                    slow[:, i // SLOW_STEP_H, k] = ints(v[field])
            return True

        with ThreadPoolExecutor(JOBS) as pool:
            there = list(pool.map(one_hour, range(n)))
        good = there.index(False) if False in there else n
        if good < 48:
            raise RuntimeError(f"only {good} complete hours")
        tide.flush()
        slow.flush()
        np.save(part / "rows.npy", rows)
        meta = {
            "version": 1,
            "run": f"{datetime.now(UTC):%Y-%m-%dT%H:%MZ}",
            "dataset": DATASET,
            "credit": "Generated using E.U. Copernicus Marine Service Information",
            "lat0": lat[0],
            "lon0": lon[0],
            "step_deg": float((lat[-1] - lat[0]) / (len(lat) - 1)),
            "start_unix": int(hours[0]),
            "tide_step_h": 1,
            "slow_step_h": SLOW_STEP_H,
            # The last hour the reader may use: whole steps of the slow parts.
            "last_h": (good - 1) // SLOW_STEP_H * SLOW_STEP_H,
        }
        (part / "meta.json").write_text(json.dumps(meta))
        done = root / name
        part.rename(done)
    except BaseException:
        shutil.rmtree(part, ignore_errors=True)
        raise
    link, fresh = root / CURRENT_LINK, root / f".{CURRENT_LINK}"
    before = link.resolve() if link.is_symlink() else None
    fresh.unlink(missing_ok=True)
    fresh.symlink_to(name)
    fresh.replace(link)
    # The run just replaced may still be mapped: it goes at the next refresh.
    for old in root.glob("run-*"):
        if old != done and old != before:
            shutil.rmtree(old, ignore_errors=True)
    return done


class GlobalPartsRefresher:
    """Runs :func:`fetch` in a process of its own, now and twice a day."""

    def __init__(self, root: Path) -> None:
        self.root = root

    @classmethod
    def from_env(cls, root: Path) -> GlobalPartsRefresher | None:
        """None, said once in the log, without an account to download with."""
        for name in (USERNAME_ENV, PASSWORD_ENV):
            # A value copied from a .env file often keeps its quotes.
            value = os.environ.get(name, "").strip()
            if len(value) > 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            if value:
                os.environ[name] = value
        if os.environ.get(USERNAME_ENV) and os.environ.get(PASSWORD_ENV):
            return cls(root)
        _logger.warning(
            "no Copernicus Marine account (%s): the currents are the tide alone where an atlas "
            "answers, Open-Meteo's total elsewhere",
            USERNAME_ENV,
        )
        return None

    def start(self) -> None:
        threading.Thread(target=self._run, name="global-parts", daemon=True).start()

    def _run(self) -> None:
        while True:
            time.sleep(REFRESH_S if self.refresh() else RETRY_S)

    def refresh(self) -> bool:
        started = time.perf_counter()
        try:
            done = subprocess.run(
                [sys.executable, __file__, str(self.root)],
                capture_output=True,
                text=True,
                timeout=FETCH_TIMEOUT_S,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            _logger.error("global current not refreshed: %s", type(exc).__name__)
            return False
        if done.returncode != 0:
            last = done.stderr.strip().splitlines()[-1:] or ["no message"]
            _logger.error("global current not refreshed: %s", last[0][:300])
            return False
        _logger.info("global current refreshed in %.0f s", time.perf_counter() - started)
        return True


if __name__ == "__main__":
    fetch(Path(sys.argv[1]))
