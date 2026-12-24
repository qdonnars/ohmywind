# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The current in its parts, from Copernicus Marine to our disk.

Open-Meteo serves the total of the same model (SMOC) and nothing else. The
equation of ``openwind_data.currents.surface`` needs the tide, the general
circulation and the wave drift apart, so this deployment fetches them itself,
for Europe, twice a day: ten days, 370 MB on disk, read by memory map.

The general circulation comes from the model that the drifting buoys prefer in
each sea (``docs/tidal-world/surface-current.md``): a regional one where it does
better (``REGIONAL``), brought to the global grid, the global model elsewhere.

Run as a process of its own by ``GlobalPartsRefresher``: the download takes
under a minute and 0.9 GB, given back when it exits. By hand::

    python fetch_global_parts.py /some/dir [2026-03-01 15]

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
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import numpy as np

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


@dataclass(frozen=True)
class Regional:
    """A model that gives the general circulation better than the global one.

    ``fade`` is where it comes in, from west to east: nothing at the first
    longitude, whole at the second. ``without`` is a corner of the box that
    another sea fills: what lies north of its latitude and west of its longitude.
    """

    ident: str
    dataset: str
    south: float
    north: float
    east: float
    fade: tuple[float, float]
    without: tuple[float, float] | None = None

    def share(self, lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
        """0 to 1 on the grid of ``lat`` and ``lon``."""
        import numpy as np

        west, whole = self.fade
        ramp = np.clip((lon - west) / (whole - west), 0, 1) * (lon <= self.east)
        inside = ((lat >= self.south) & (lat <= self.north))[:, None]
        share = inside * ramp[None, :]
        if self.without:
            north, west = self.without
            share[np.ix_(lat > north, lon < west)] = 0
        return share


# Hourly means at the surface, tide included. In the Atlantic the regional
# models of Copernicus (NWS, IBI) were tried too: the buoys prefer the global one.
REGIONAL = (
    Regional(
        "cmems_med",
        "cmems_mod_med_phy-cur_anfc_4.2km-2D_PT1H-m",
        30.2,
        45.9,
        36.2,
        fade=(-6.5, -5.9),
        without=(42.5, 0.0),  # the Bay of Biscay
    ),
)
# The regional forecast hands over to the global one before it ends.
HANDOVER_H = 24


def to_nodes(
    lat: np.ndarray, lon: np.ndarray, to_lat: np.ndarray, to_lon: np.ndarray, step: float
) -> Callable[[np.ndarray], np.ndarray]:
    """From a finer grid to coarser nodes: a mean that falls to zero one coarse
    step away. NaN where less than a quarter of it is water."""
    import numpy as np

    wy = np.clip(1 - np.abs(to_lat[:, None] - lat) / step, 0, None)
    wx = np.clip(1 - np.abs(to_lon[:, None] - lon) / step, 0, None)
    whole = wy.sum(1)[:, None] * wx.sum(1)[None, :]

    def bring(field: np.ndarray) -> np.ndarray:
        wet = np.isfinite(field)
        water = wy @ wet @ wx.T
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(water > whole / 4, wy @ np.nan_to_num(field) @ wx.T / water, np.nan)

    return bring


class RegionalFlow:
    """One regional model over the window, read an instant at a time."""

    def __init__(self, cm: Any, model: Regional, lat: np.ndarray, lon: np.ndarray) -> None:
        import numpy as np

        share = model.share(lat, lon)
        self.rows = np.flatnonzero(share.any(1))
        self.cols = np.flatnonzero(share.any(0))
        self.box = np.ix_(self.rows, self.cols)
        self.share = share[self.box]
        self.model = model
        to_lat, to_lon = lat[self.rows], lon[self.cols]
        step = float(lat[1] - lat[0])
        self.ds = cm.open_dataset(
            dataset_id=model.dataset,
            service="arco-geo-series",
            chunk_size_limit=0,
            variables=["uo", "vo"],
            minimum_latitude=float(to_lat[0]) - step,
            maximum_latitude=float(to_lat[-1]) + step,
            minimum_longitude=float(to_lon[0]) - step,
            maximum_longitude=float(to_lon[-1]) + step,
        )
        self.hours = self.ds.time.values.astype("datetime64[s]").astype("int64")
        self.bring = to_nodes(
            self.ds.latitude.values.astype(float),
            self.ds.longitude.values.astype(float),
            to_lat,
            to_lon,
            step,
        )
        # The hours of the last day may read as empty while they are written.
        self.end = int(self.hours[-1])
        while not np.isfinite(self._hour("uo", self.end)).any():
            self.end -= 3 * 3600
            if self.end < self.hours[-1] - 5 * 86400:
                raise RuntimeError(f"{model.ident}: five empty days")
        known = np.isfinite(self.bring(self._hour("uo", self.end)))
        # Where the circulation is mostly this model's.
        self.speaks = np.zeros((len(lat), len(lon)), bool)
        self.speaks[self.box] = known & (self.share >= 0.5)

    def _hour(self, name: str, start: int) -> np.ndarray:
        """The mean of the hour that begins at ``start``."""
        i = int((start - self.hours[0]) // 3600)
        if not 0 <= i < len(self.hours) or self.hours[i] != start:
            raise RuntimeError(f"{self.model.ident}: hour {start} is missing")
        return self.ds[name].isel(time=i).values

    def blend(self, when: int, general: dict[str, np.ndarray], tide: dict[str, np.ndarray]) -> None:
        """Put this model's current less the tide in ``general``, in place, in m/s.

        The tide taken off is the global model's own: the sum then puts back
        exactly it where no atlas knows better.
        """
        import numpy as np

        left = (self.end - when) / (HANDOVER_H * 3600)
        if left <= 0:
            return
        for name, tidal in (("uo", "utide"), ("vo", "vtide")):
            # Hourly means: the two around the instant.
            mean = (self._hour(name, when - 3600) + self._hour(name, when)) / 2
            here = general[name][self.box]
            flow = self.bring(mean) - tide[tidal][self.box]
            share = np.where(np.isfinite(flow), self.share * min(left, 1.0), 0)
            general[name][self.box] = here + share * (np.nan_to_num(flow) - np.nan_to_num(here))


def fetch(root: Path, since: datetime | None = None, days: int | None = None) -> Path:
    """Download the window and put it in place. Returns the directory written.

    The window runs from yesterday to the end of the forecast; ``since`` and
    ``days`` ask for a past one, for the pictures of the currents map.
    """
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
    since_now = since is None
    if since is None:
        today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        since = today - timedelta(days=1)
    until = since + timedelta(days=days) if days else None
    ds = ds.sel(time=slice(since.replace(tzinfo=None), until and until.replace(tzinfo=None)))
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
    rows = np.full(wet.shape, -1, dtype=np.int32)
    rows[wet] = np.arange(cells, dtype=np.int32)

    # What a run stopped half-way (the forty minutes, a crash) left behind.
    for left in root.glob(".run-*"):
        shutil.rmtree(left, ignore_errors=True)
    regional = []
    for model in REGIONAL:
        try:
            regional.append(RegionalFlow(cm, model, lat, lon))
        except Exception as exc:
            # The run in place, made with it, is better than one without it.
            if (root / CURRENT_LINK).exists():
                raise
            _logger.error("%s left out: %s", model.ident, exc)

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
            fields = {k: ds[k].isel(time=i).values for k in names}
            if whole and all(np.isfinite(fields[k]).any() for k in names):
                for flow in regional:
                    flow.blend(int(hours[i]), fields, fields)
            v = {k: a[wet] for k, a in fields.items()}
            for k in ("vsdx", "vsdy") if whole else ():
                # The wave model stops short of some straits (Gibraltar) and of
                # the ice, which comes and goes: no drift there, at that hour.
                if np.isfinite(v[k]).any():
                    v[k] = np.nan_to_num(v[k])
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
        # The last hour the reader may use: whole steps of the slow parts.
        last_h = (good - 1) // SLOW_STEP_H * SLOW_STEP_H
        in_place = root / CURRENT_LINK / "meta.json"
        if since_now and in_place.exists():
            # A delivery cut short must not replace nine days with one. The run
            # in place ages: in the end the shorter one is the longer.
            old = json.loads(in_place.read_text())
            if hours[0] + 3600 * last_h < old["start_unix"] + 3600 * old["last_h"]:
                raise RuntimeError(f"only {good} complete hours, less than the run in place")
        tide.flush()
        slow.flush()
        np.save(part / "rows.npy", rows)
        # Whose general circulation each cell holds: 0 the global model, else the
        # place in ``regional`` below, from 1.
        source = np.zeros(cells, dtype=np.uint8)
        for k, flow in enumerate(regional, 1):
            source[flow.speaks[wet]] = k
        np.save(part / "source.npy", source)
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
            "last_h": last_h,
            "regional": [f.model.ident for f in regional],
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
    # By hand, a past window: the directory, its first day, how many days.
    past = sys.argv[2:]
    fetch(
        Path(sys.argv[1]),
        datetime.fromisoformat(past[0]).replace(tzinfo=UTC) if past else None,
        int(past[1]) if past else None,
    )
