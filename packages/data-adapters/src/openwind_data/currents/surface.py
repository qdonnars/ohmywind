# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The surface current a boat meets: the tide, the general circulation, the waves.

A tidal atlas holds the tide alone. The rest of the current (the Norwegian
Coastal Current, the eddies of the Bay of Biscay, the drift the waves carry)
is in the ocean models only. One equation puts them together, everywhere::

    current = tide + a x general circulation + c x wave drift

The tide is the one of the best source at the place, untouched: SHOM, a tidal
atlas, else the global model's own. ``a`` and ``c`` change from place to place:
two smooth maps, ``weights.npz``, fitted on drifting buoys
(``scripts/build_weight_grid.py``, ``docs/tidal-world/surface-current.md``).
They are under 1 because the model often puts an eddy in the wrong place. Far
from any buoy they come back to ``GENERAL_WEIGHT`` and ``WAVES_WEIGHT``. The
general circulation is that of the global model, or of a regional one where the
buoys prefer it (the Mediterranean): the writer of the file decides, cell by cell.

Near the shore the two parts added to an atlas fade out, continuously:

- a cell of the global model is about 8 km wide. Its land cells count for
  zero in the interpolation, so what it does not see it does not add;
- ``a`` falls to zero at the shore over ``COAST_KM``;
- both vanish in enclosed water: in the Rade de Brest the tide is all there is.

Where no atlas speaks, nothing fades: the tide is the model's too, and what is
left of it alone is wrong. The Oresund and the Dardanelles hardly have a tide,
their current is all general circulation. The narrower the water, the closer
both weights come to 1, the model's own total: between two shores a current has
no eddy to put in the wrong place, and no buoy says otherwise.

Distance to the shore and openness of the water come from ``shore.npz``, built
from the OpenStreetMap coastline (``scripts/build_shore_grid.py``).

The parts come from a file refreshed daily (:class:`GlobalParts`), written by
the deployment. Without it, or outside its days or its area, nothing is added
and the cascade answers as it did before: the tide where an atlas speaks, the
global model's total elsewhere.
"""

from __future__ import annotations

import json
import math
import os
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

import numpy as np

# Where no buoy speaks: the mean over the buoys of Europe.
GENERAL_WEIGHT = 0.6
WAVES_WEIGHT = 0.7
# Over this distance from the shore the general circulation comes in.
COAST_KM = 3.0
# Share of the directions along which 20 km of water lie free: a straight coast
# has a half, the Strait of Gibraltar 0.4, the Goulet de Brest 0.13, the Rade
# none. Up to the first figure the water is enclosed, from the second it is open.
ENCLOSED, OPEN = 0.10, 0.30

# What a distance of 100 stands for in the file.
_FAR_KM = 10.0
SHORE_FILE = Path(__file__).with_name("shore.npz")
WEIGHTS_FILE = Path(__file__).with_name("weights.npz")

META_NAME = "meta.json"
GLOBAL_MODEL = "smoc"
FORMAT_VERSION = 1
KT_PER_UNIT = 0.001
# The weight from which the absence of a part is worth a word. The general
# circulation and the wave drift of European waters are a quarter of a knot as a
# rule: under a fifth of that, nothing a plan can tell from its own error.
MISSED_FROM = 0.2
# The writer runs twice a day: past three runs missed, the file is an old one.
_OLD_FILE_S = 36 * 3600.0
# How often the file on disk is looked at for a newer one.
_RECHECK_S = 60.0
# The parts added to an atlas fade out over the last hours of the file.
_FADE_S = 24 * 3600.0

Vector = tuple[np.ndarray, np.ndarray]


@dataclass(frozen=True, slots=True)
class Weights:
    """What each part counts for at a place."""

    general: float
    waves: float
    tide: float = 1.0
    # Whose general circulation: "smoc", or a regional model the buoys prefer.
    general_source: str = GLOBAL_MODEL

    def as_json(self) -> dict[str, float | str]:
        return {
            "tide": self.tide,
            "general": round(self.general, 2),
            "waves": round(self.waves, 2),
            "general_source": self.general_source,
        }


class ShoreGrid:
    """How far the shore and how open the water, bilinear between nodes."""

    def __init__(
        self, distance_km: np.ndarray, openness: np.ndarray, lat0: float, lon0: float, step: float
    ) -> None:
        self._distance, self._openness = distance_km, openness
        self._lat0, self._lon0, self._step = lat0, lon0, step

    @classmethod
    def load(cls, path: Path = SHORE_FILE) -> ShoreGrid:
        with np.load(path) as z:
            meta = json.loads(str(z["meta"]))
            # A byte a node: hundredths of the range.
            grids = z["distance"], z["openness"]
        return cls(*grids, float(meta["lat0"]), float(meta["lon0"]), float(meta["step_deg"]))

    def holds(self, lat: float, lon: float) -> bool:
        """Whether the point is in the grid, which spans the area the parts are fetched for."""
        n_lat, n_lon = self._distance.shape
        y, x = (lat - self._lat0) / self._step, (lon - self._lon0) / self._step
        return 0 <= y < n_lat - 1 and 0 <= x < n_lon - 1

    def at(self, lat: float, lon: float) -> tuple[float, float]:
        """Kilometres to the shore, at most ``_FAR_KM``, and openness, 0 to 1.

        Outside the grid the sea is taken as open.
        """
        y, x = (lat - self._lat0) / self._step, (lon - self._lon0) / self._step
        n_lat, n_lon = self._distance.shape
        j, i = math.floor(y), math.floor(x)
        if not (0 <= j < n_lat - 1 and 0 <= i < n_lon - 1):
            return _FAR_KM, 1.0
        fy, fx = y - j, x - i
        w = np.outer((1 - fy, fy), (1 - fx, fx)) / 100
        here = slice(j, j + 2), slice(i, i + 2)
        return (
            _FAR_KM * float((self._distance[here] * w).sum()),
            float((self._openness[here] * w).sum()),
        )


@lru_cache(maxsize=1)
def shipped_shore() -> ShoreGrid:
    return ShoreGrid.load()


class WeightGrid:
    """What the buoys say the two parts count for in open water, place by place."""

    def __init__(
        self, general: np.ndarray, waves: np.ndarray, lat0: float, lon0: float, step: float
    ) -> None:
        self._grids = np.stack([general, waves]).astype(np.float64)
        self._lat0, self._lon0, self._step = lat0, lon0, step

    @classmethod
    def load(cls, path: Path = WEIGHTS_FILE) -> WeightGrid:
        with np.load(path) as z:
            meta = json.loads(str(z["meta"]))
            general, waves = (z[k] / float(meta["units"]) for k in ("general", "waves"))
        where = float(meta["lat0"]), float(meta["lon0"]), float(meta["step_deg"])
        return cls(general, waves, *where)

    def at(self, lat: float, lon: float) -> tuple[float, float]:
        """General and waves, bilinear; the defaults outside the grid."""
        y, x = (lat - self._lat0) / self._step, (lon - self._lon0) / self._step
        _, n_lat, n_lon = self._grids.shape
        j, i = math.floor(y), math.floor(x)
        if not (0 <= j < n_lat - 1 and 0 <= i < n_lon - 1):
            return GENERAL_WEIGHT, WAVES_WEIGHT
        w = np.outer((1 - (y - j), y - j), (1 - (x - i), x - i))
        general, waves = (self._grids[:, j : j + 2, i : i + 2] * w).sum((1, 2))
        return float(general), float(waves)


@lru_cache(maxsize=1)
def shipped_weights() -> WeightGrid:
    return WeightGrid.load()


class _File:
    """One written directory, memory-mapped: a point reads a few kilobytes."""

    def __init__(self, root: Path) -> None:
        meta = json.loads((root / META_NAME).read_text())
        if meta.get("version") != FORMAT_VERSION:
            raise ValueError(f"unsupported version {meta.get('version')!r}")
        self.run: str = str(meta.get("run", ""))
        self.lat0, self.lon0 = float(meta["lat0"]), float(meta["lon0"])
        self.step = float(meta["step_deg"])
        self.start = float(meta["start_unix"])
        self.tide_h, self.slow_h = float(meta["tide_step_h"]), float(meta["slow_step_h"])
        # Row of each cell in the arrays below, -1 on land.
        self.rows = np.load(root / "rows.npy", mmap_mode="r")
        # (cell, hour, 2) and (cell, hour, 4), in thousandths of a knot.
        self.tide = np.load(root / "tide.npy", mmap_mode="r")
        self.slow = np.load(root / "slow.npy", mmap_mode="r")
        self.end = self.start + 3600 * float(meta["last_h"])
        # Whose general circulation each cell holds: 0 the global model, else a
        # place in this list. A file from before the regional models has neither.
        self.models = (GLOBAL_MODEL, *(str(r) for r in meta.get("regional", ())))
        self.source = np.load(root / "source.npy", mmap_mode="r") if len(self.models) > 1 else None

    def general_source(self, corners: list[tuple[int, float]]) -> str:
        """The model of the nearest sea cell."""
        wet = [(w, row) for row, w in corners if row >= 0]
        if self.source is None or not wet:
            return GLOBAL_MODEL
        return self.models[self.source[max(wet)[1]]]

    def corners(self, lat: float, lon: float) -> list[tuple[int, float]] | None:
        """The four cells around a point with their bilinear weights, None outside.

        A cell on land has the row -1 and keeps its weight.
        """
        y, x = (lat - self.lat0) / self.step, (lon - self.lon0) / self.step
        n_lat, n_lon = self.rows.shape
        j, i = math.floor(y), math.floor(x)
        if not (0 <= j < n_lat - 1 and 0 <= i < n_lon - 1):
            return None
        fy, fx = y - j, x - i
        return [
            (int(self.rows[j + dj, i + di]), wy * wx)
            for dj, wy in ((0, 1 - fy), (1, fy))
            for di, wx in ((0, 1 - fx), (1, fx))
        ]

    def mean(
        self, array: np.ndarray, step_h: float, wet: list[tuple[int, float]], t: np.ndarray
    ) -> np.ndarray:
        """The cells ``wet`` averaged by weight at the times ``t`` (unix), in knots.

        Linear between their steps.
        """
        at = (t - self.start) / (3600 * step_h)
        k = np.minimum(np.maximum(np.floor(at).astype(np.int64), 0), array.shape[1] - 2)
        after = (at - k)[:, None]
        before = 1 - after
        lo, hi = int(k.min()), int(k.max()) + 2
        k -= lo
        total = np.zeros((len(t), array.shape[2]))
        for row, weight in wet:
            cell = np.asarray(array[row, lo:hi], dtype=np.float64) * KT_PER_UNIT
            total += weight * (cell[k] * before + cell[k + 1] * after)
        return total / sum(w for _, w in wet)


class GlobalParts:
    """The global model's current in its parts, wherever the file covers.

    Built on a directory that may not exist yet, or may be replaced while the
    server runs: the writer puts a new directory in place with one rename, and
    this looks for it once a minute. Always callable; answers ``None`` when it
    has nothing.
    """

    def __init__(self, root: Path | str | None, shore: ShoreGrid | None = None) -> None:
        self._root = Path(root) if root else None
        self._shore = shore
        self._file: _File | None = None
        self._stamp: tuple[int, int] | None = None
        self._checked = -math.inf
        self._lock = threading.Lock()
        self._weights = lru_cache(maxsize=8192)(self._weights_uncached)
        self._matters = lru_cache(maxsize=8192)(self._matters_uncached)

    def _current(self) -> _File | None:
        now = time.monotonic()
        if self._root is None or now - self._checked < _RECHECK_S:
            return self._file
        with self._lock:
            # Those who waited for the first reading come out with the file.
            if now <= self._checked:
                return self._file
            try:
                # A link is replaced as a whole: read through it once.
                root = self._root.resolve(strict=True)
                stat = os.stat(root / META_NAME)
                stamp = (stat.st_ino, stat.st_mtime_ns)
                if stamp != self._stamp:
                    self._file, self._stamp = _File(root), stamp
                    self._weights.cache_clear()
            except (OSError, ValueError, KeyError):
                # No file, or one half written: keep what is in hand.
                pass
            self._checked = time.monotonic()
        return self._file

    @property
    def status(self) -> dict[str, object]:
        """For the health route."""
        f = self._current()
        if f is None or self._stamp is None:
            return {"loaded": False, "state": "missing"}
        now = time.time()
        old = now - self._stamp[1] / 1e9 > _OLD_FILE_S
        return {
            "loaded": True,
            "state": "expired" if now > f.end else "old" if old else "ok",
            "run": f.run,
            "until": datetime.fromtimestamp(f.end, UTC).isoformat(),
        }

    @property
    def bounds(self) -> tuple[float, float, float, float] | None:
        """South, west, north, east of the area covered, None without a file."""
        f = self._current()
        if f is None:
            return None
        n_lat, n_lon = f.rows.shape
        north, east = f.lat0 + (n_lat - 1) * f.step, f.lon0 + (n_lon - 1) * f.step
        return f.lat0, f.lon0, north, east

    def _weights_uncached(self, lat: float, lon: float, atlas: bool) -> Weights | None:
        f = self._file
        corners = f.corners(lat, lon) if f is not None else None
        if f is None or corners is None:
            return None
        seen = sum(w for row, w in corners if row >= 0)
        is_open, offshore = self._openness(lat, lon)
        general, waves = shipped_weights().at(lat, lon)
        if atlas:
            general *= seen * is_open * offshore
            waves *= seen * is_open
        else:
            general, waves = (1 - is_open * (1 - w) for w in (general, waves))
        return Weights(general=general, waves=waves, general_source=f.general_source(corners))

    def _openness(self, lat: float, lon: float) -> tuple[float, float]:
        """How open the water is, and how far the shore, each from 0 to 1."""
        km, openness = (self._shore or shipped_shore()).at(lat, lon)
        return min(max((openness - ENCLOSED) / (OPEN - ENCLOSED), 0.0), 1.0), min(
            km / COAST_KM, 1.0
        )

    def _matters_uncached(self, lat: float, lon: float) -> bool:
        if not (self._shore or shipped_shore()).holds(lat, lon):
            return False
        is_open, offshore = self._openness(lat, lon)
        general, waves = shipped_weights().at(lat, lon)
        return is_open * max(general * offshore, waves) >= MISSED_FROM

    def missed(self, lat: float, lon: float, when: datetime) -> bool:
        """Whether the tide of an atlas stands alone there for want of the file.

        True when no file holds that hour (none yet after a restart, an old
        one, a date past its last day) and the other parts would count: not in
        a harbour, nor under a shore, where the tide is the whole current.
        """
        f = self._current()
        if f is not None and f.start <= when.timestamp() <= f.end:
            return False
        return self._matters(lat, lon)

    def sees(self, lat: float, lon: float) -> bool:
        """Whether the global model has a sea cell around the point."""
        f = self._current()
        corners = f.corners(lat, lon) if f is not None else None
        return corners is not None and any(row >= 0 and w > 0 for row, w in corners)

    def weights_at(self, lat: float, lon: float, *, atlas: bool) -> Weights | None:
        """What each part counts for at a point, None where nothing is added.

        ``atlas``: whether the tide there is an atlas's, or the model's own.
        """
        return None if self._current() is None else self._weights(lat, lon, atlas)

    def added(
        self, lat: float, lon: float, times: Sequence[datetime], tide: Vector
    ) -> Vector | None:
        """What to add to the ``tide`` of an atlas, east and north in knots.

        Hours outside the file come back as zero, after a day of fading: the
        tide then stands alone, as it does without a file. ``None`` when the
        point is not covered.
        """
        shares = self.shares(lat, lon, times, tide)
        if shares is None:
            return None
        return shares[:, 0] + shares[:, 2], shares[:, 1] + shares[:, 3]

    def shares(
        self, lat: float, lon: float, times: Sequence[datetime], tide: Vector | None
    ) -> np.ndarray | None:
        """The two added parts apart, each already multiplied by its weight.

        One line per time: general circulation east and north, then wave drift
        east and north, in knots: those of :meth:`added` to the ``tide`` of an
        atlas, those within :meth:`total` with None.
        """
        got = self._parts(lat, lon, times, tide)
        return None if got is None else got[1]

    def total(self, lat: float, lon: float, times: Sequence[datetime]) -> Vector | None:
        """The whole equation on the global model's own tide, in knots.

        For the water no atlas speaks for. ``None`` where the model has no sea
        cell around the point; NaN at the hours outside the file: the caller
        keeps the total it already has.
        """
        got = self._parts(lat, lon, times, None)
        if got is None:
            return None
        tide, shares = got
        if tide is None:
            return None
        return (
            tide[:, 0] + shares[:, 0] + shares[:, 2],
            tide[:, 1] + shares[:, 1] + shares[:, 3],
        )

    def _parts(
        self, lat: float, lon: float, times: Sequence[datetime], atlas: Vector | None
    ) -> tuple[np.ndarray | None, np.ndarray] | None:
        """The model's own tide, and the two other parts under their weights."""
        f = self._current()
        weights = self.weights_at(lat, lon, atlas=atlas is not None)
        corners = f.corners(lat, lon) if f is not None else None
        if f is None or weights is None or corners is None or not times:
            return None
        t = np.array([x.timestamp() for x in times], dtype=np.float64)
        inside = (t >= f.start) & (t <= f.end)
        wet = [(row, w) for row, w in corners if row >= 0 and w > 0]
        shares = np.zeros((len(t), 4))
        if not wet:
            return None, shares
        own = np.full((len(t), 2), np.nan)
        if not inside.any():
            return own, shares

        # Over the sea around: the land cells are already in the weights.
        slow = f.mean(f.slow, f.slow_h, wet, t[inside])
        regional = weights.general_source != GLOBAL_MODEL
        if atlas is None or regional:
            own[inside] = f.mean(f.tide, f.tide_h, wet, t[inside])
        if atlas is not None and regional:
            # The file took the global tide off the regional model, to give it
            # back in ``total``. On top of an atlas, it is the atlas's to take
            # off: the difference between the two would count as a current.
            slow[:, :2] += own[inside] - np.stack(atlas, 1)[inside]
        shares[inside] = slow * np.repeat((weights.general, weights.waves), 2)
        if atlas is not None:
            shares *= np.clip((f.end - t) / _FADE_S, 0, 1)[:, None]
        return own, shares
