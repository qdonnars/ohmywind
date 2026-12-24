#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The three pictures of the currents page on the weights of the surface current.

``coefficients-monde``: the weight of the general circulation and of the wave
drift, left free to vary smoothly over the sea and fitted on the surface buoys
of the evaluation set (``build_buoy_benchmark.py``). In the Mediterranean it
shows the weights the server uses: they belong to the regional model served
there, and those of the global model would contradict the next picture.
``coefficients-europe``: the weights the server uses, everywhere it uses them.
``coefficients-servis``: the same around Brittany, where they fall near the
coast. The first two share one scale of colours.

    python scripts/build_coefficient_maps.py --buoys build/bouees/buoys.parquet \\
        --ocean build/natural_earth/ne_10m_ocean.geojson --parts <a run> \\
        --out packages/web/public/methodologie/tidal
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib
import numpy as np
import polars as pl

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages/data-adapters/src"))

INK, MUTED, SURFACE, LAND, DOT = "#0b0b0b", "#52514e", "#fcfcfb", "#c9c5b8", "#eb6834"
BLUES = LinearSegmentedColormap.from_list(
    "b", ["#f2f6fc", "#b7d3f6", "#6da7ec", "#2a78d6", "#184f95", "#0d366b"]
)
EARTH_KM = 6371.0
SPACING_KM, FAR_KM = 900.0, 700.0
FOLDS, PENALTIES = 5, (3.0, 10.0, 30.0, 100.0, 300.0, 1000.0)
# Brest and Quiberon, the area of the second picture.
SCALE = (0, 0.25, 0.5, 0.75, 1)
ZOOM = (47.2, 49.0, -5.6, -2.4)
EUROPE = (28.0, 65.5, -20.0, 41.0)
WORDS = {
    "fr": {
        "general": "Courant général",
        "waves": "Dérive des vagues",
        "buoys": "Points orange : les bouées. Hachures : aucune bouée à moins de 700 km.",
        "dots": "Points orange : les bouées",
        "scale": "Poids le plus juste, d'après les bouées",
        "served": "Poids utilisé par OhMyWind",
        "suffix": "",
    },
    "en": {
        "general": "General current",
        "waves": "Wave drift",
        "buoys": "Orange dots: the buoys. Hatching: no buoy within 700 km.",
        "dots": "Orange dots: the buoys",
        "scale": "Most accurate weight, from the buoys",
        "served": "Weight used by OhMyWind",
        "suffix": ".en",
    },
}


def unit(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    la, lo = np.radians(lat), np.radians(lon)
    return np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], -1)


def centres() -> np.ndarray:
    """About one point per ``SPACING_KM`` over the sphere (Fibonacci)."""
    n = int(4 * np.pi * EARTH_KM**2 / SPACING_KM**2)
    k = np.arange(n) + 0.5
    lat = np.degrees(np.arcsin(1 - 2 * k / n))
    return unit(lat, (np.degrees(np.pi * (1 + 5**0.5) * k) + 180) % 360 - 180)


class Smooth:
    """Two weights that vary over the sphere, by penalised least squares."""

    def __init__(self, d: pl.DataFrame) -> None:
        self.at = unit(d["lat"].to_numpy(), d["lon"].to_numpy())
        c = centres()
        near = self._raw(self.at, c)
        self.c = c[near.max(0) > 0.3]
        f = self.basis(self.at)
        obs = d.select("u_obs", "v_obs").to_numpy() - d.select("u_tide", "v_tide").to_numpy()
        parts = np.stack(
            [
                d.select("u_general", "v_general").to_numpy(),
                d.select("u_waves", "v_waves").to_numpy(),
            ],
            2,
        ).astype(np.float64)
        _, self.buoy = np.unique(d["platform"].to_numpy(), return_inverse=True)
        n, j = self.buoy.max() + 1, f.shape[1]
        w = 1 / np.sqrt(np.bincount(self.buoy))[self.buoy]
        self.fold = np.random.default_rng(0).integers(0, FOLDS, n)[self.buoy]
        self.a = np.zeros((FOLDS, 2 * j, 2 * j))
        self.b = np.zeros((FOLDS, 2 * j))
        self.yy = np.zeros(FOLDS)
        for k in range(FOLDS):
            m = self.fold == k
            for comp in range(2):
                x = (parts[m, comp, :, None] * f[m, None, :]).reshape(m.sum(), -1)
                self.a[k] += (x * w[m, None]).T @ x
                self.b[k] += x.T @ (w[m] * obs[m, comp])
                self.yy[k] += (w[m] * obs[m, comp] ** 2).sum()
        self.pen = np.tile(np.r_[0, np.ones(j - 1)], 2)

    @staticmethod
    def _raw(at: np.ndarray, c: np.ndarray) -> np.ndarray:
        km = EARTH_KM * np.arccos(np.clip(at.astype(np.float32) @ c.T.astype(np.float32), -1, 1))
        return np.exp(-0.5 * (km / SPACING_KM) ** 2)

    def basis(self, at: np.ndarray) -> np.ndarray:
        return np.concatenate([np.ones((len(at), 1)), self._raw(at, self.c)], 1)

    def solve(self, folds: list[int], penalty: float) -> np.ndarray:
        a, b = self.a[folds].sum(0), self.b[folds].sum(0)
        return np.linalg.solve(a + np.diag(penalty * self.pen + 1e-6), b)

    def best(self) -> np.ndarray:
        """The penalty that predicts the buoys left aside best."""

        def loss(penalty: float) -> float:
            total = 0.0
            for k in range(FOLDS):
                x = self.solve([i for i in range(FOLDS) if i != k], penalty)
                total += self.yy[k] - 2 * x @ self.b[k] + x @ self.a[k] @ x
            return total

        losses = {p: loss(p) for p in PENALTIES}
        constant = loss(1e9)
        chosen = min(losses, key=lambda p: losses[p])
        gain = 100 * (1 - (losses[chosen] / constant) ** 0.5)
        print(f"penalty {chosen:g}; error {gain:.1f} % under one weight for all seas")
        return self.solve(list(range(FOLDS)), chosen).reshape(2, -1)


def style(ax) -> None:
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color("#c3c2b7")


def decimal(value: float, lang: str) -> str:
    text = f"{value:g}"
    return text.replace(".", ",") if lang == "fr" else text


def bar(fig, image, box, label: str, ticks, lang: str) -> None:
    b = fig.colorbar(image, cax=fig.add_axes(box), orientation="horizontal")
    b.set_ticks(ticks, labels=[decimal(t, lang) for t in ticks])
    b.ax.tick_params(labelsize=26, length=0, colors=INK)
    b.outline.set_visible(False)
    b.ax.set_title(label, fontsize=28, loc="left", pad=12, color=INK)


def world(d: pl.DataFrame, ocean: Path, out: Path) -> None:
    import geopandas
    from build_weight_grid import sea_of
    from openwind_data.currents.surface import shipped_weights
    from rasterio.features import rasterize
    from rasterio.transform import from_origin

    fit = Smooth(d)
    x = fit.best()
    step = 0.5
    lat, lon = np.arange(-60, 72, step) + step / 2, np.arange(-180, 180, step) + step / 2
    gx, gy = np.meshgrid(lon, lat)
    at = unit(gy.ravel(), gx.ravel())
    value = (fit.basis(at) @ x.T).T.reshape(2, *gx.shape)
    med = sea_of(gy, gx) == 1
    value[:, med] = np.array(
        [shipped_weights().at(a, b) for a, b in zip(gy[med], gx[med], strict=True)]
    ).T
    seen = np.unique(np.round(fit.at * 40), axis=0) / 40
    seen /= np.linalg.norm(seen, axis=1, keepdims=True)
    far = np.concatenate([(p @ seen.T).max(1) for p in np.array_split(at, 200)])
    far = EARTH_KM * np.arccos(np.clip(far, -1, 1)).reshape(gx.shape) > FAR_KM
    fine = 0.125
    shape = round(132 / fine), round(360 / fine)
    sea = rasterize(
        geopandas.read_file(ocean).geometry,
        out_shape=shape,
        transform=from_origin(-180, 72, fine, fine),
        dtype=np.uint8,
    )
    dots = d.group_by("platform").agg(pl.col("lat").first(), pl.col("lon").first())
    for lang, words in WORDS.items():
        fig = plt.figure(figsize=(12, 13.6), facecolor=SURFACE)
        for i, name in enumerate(("general", "waves")):
            ax = fig.add_axes((0.01, 0.585 - 0.42 * i, 0.98, 0.365))
            v = np.ma.array(value[i], mask=far)
            ax.set_facecolor(SURFACE)
            ax.contourf(lon, lat, far, [0.5, 1.5], colors="none", hatches=["///"], zorder=0)
            image = ax.imshow(
                v,
                origin="lower",
                extent=(-180, 180, -60, 72),
                cmap=BLUES,
                vmin=0,
                vmax=1,
                interpolation="bilinear",
                aspect="auto",
            )
            ax.imshow(
                np.ma.masked_equal(sea, 1),
                extent=(-180, 180, -60, 72),
                cmap=LinearSegmentedColormap.from_list("l", [LAND, LAND]),
                aspect="auto",
                interpolation="nearest",
            )
            ax.plot(dots["lon"], dots["lat"], ".", ms=4.5, color=DOT, alpha=0.8)
            ax.set_xlim(-180, 180)
            ax.set_ylim(-60, 72)
            ax.set_title(words[name], fontsize=32, loc="left", color=INK, pad=10)
            style(ax)
        bar(fig, image, (0.03, 0.075, 0.6, 0.02), words["scale"], SCALE, lang)
        fig.text(0.03, 0.012, words["buoys"], fontsize=20, color=MUTED)
        save(fig, out / f"coefficients-monde{words['suffix']}.webp")
    near = ~far
    for i, name in enumerate(("general", "waves")):
        print(name, np.percentile(value[i][near], [5, 25, 50, 75, 95]).round(2))


def europe(parts_dir: Path, d: pl.DataFrame, ocean: Path, out: Path) -> None:
    import geopandas
    from openwind_data.currents.surface import GlobalParts
    from rasterio.features import rasterize
    from rasterio.transform import from_origin

    parts = GlobalParts(parts_dir)
    south, north, west, east = EUROPE
    step, fine = 0.1, 0.05
    lat, lon = np.arange(south, north, step), np.arange(west, east, step)
    rows = [[parts.weights_at(float(a), float(b), atlas=True) for b in lon] for a in lat]
    fields = [np.array([[getattr(w, k) for w in r] for r in rows]) for k in ("general", "waves")]
    sea = rasterize(
        geopandas.read_file(ocean).geometry,
        out_shape=(round((north - south) / fine), round((east - west) / fine)),
        transform=from_origin(west, north, fine, fine),
        dtype=np.uint8,
    )
    dots = d.group_by("platform").agg(pl.col("lat").first(), pl.col("lon").first())
    stretch = 1 / np.cos(np.radians((south + north) / 2))
    for lang, words in WORDS.items():
        fig = plt.figure(figsize=(12, 22.6), facecolor=SURFACE)
        for i, name in enumerate(("general", "waves")):
            ax = fig.add_axes((0.02, 0.535 - 0.452 * i, 0.96, 0.425))
            image = ax.imshow(
                fields[i],
                origin="lower",
                extent=(west, east, south, north),
                cmap=BLUES,
                vmin=0,
                vmax=1,
                interpolation="bilinear",
            )
            ax.imshow(
                np.ma.masked_equal(sea, 1),
                extent=(west, east, south, north),
                cmap=LinearSegmentedColormap.from_list("l", [LAND, LAND]),
                interpolation="nearest",
            )
            ax.plot(dots["lon"], dots["lat"], ".", ms=6, color=DOT, alpha=0.8)
            ax.set_aspect(stretch)
            ax.set_xlim(west, east)
            ax.set_ylim(south, north)
            ax.set_title(words[name], fontsize=32, loc="left", color=INK, pad=10)
            style(ax)
        bar(fig, image, (0.03, 0.044, 0.6, 0.012), words["served"], SCALE, lang)
        fig.text(0.03, 0.005, words["dots"], fontsize=24, color=MUTED)
        save(fig, out / f"coefficients-europe{words['suffix']}.webp")


def served(parts_dir: Path, out: Path) -> None:
    from openwind_data.currents.surface import GlobalParts
    from openwind_data.routing.auto_route import land_tiles as lt
    from openwind_data.routing.auto_route.repair import BUNDLED_GRIDS_DIR

    parts = GlobalParts(parts_dir)
    south, north, west, east = ZOOM
    lat, lon = np.arange(south, north, 0.01), np.arange(west, east, 0.01)
    rows = [[parts.weights_at(float(a), float(b), atlas=True) for b in lon] for a in lat]
    field = np.array([[w.general if w else 0 for w in r] for r in rows])
    tiles = lt.LandTiles(BUNDLED_GRIDS_DIR / "france.owlt")
    fine_lat, fine_lon = np.linspace(south, north, 1300), np.linspace(west, east, 1600)
    r, c = np.meshgrid(lt.rows_of(fine_lat), lt.cols_of(fine_lon), indexing="ij")
    land = tiles.land_at(r.astype(np.int64), c.astype(np.int64))
    stretch = 1 / np.cos(np.radians((south + north) / 2))
    for lang, words in WORDS.items():
        fig = plt.figure(figsize=(12, 12.6), facecolor=SURFACE)
        ax = fig.add_axes((0.02, 0.17, 0.96, 0.765))
        image = ax.imshow(
            field,
            origin="lower",
            extent=(west, east, south, north),
            cmap=BLUES,
            vmin=0,
            vmax=0.8,
            interpolation="bilinear",
        )
        ax.imshow(
            np.ma.masked_equal(land.astype(int), 0),
            origin="lower",
            extent=(west, east, south, north),
            cmap=LinearSegmentedColormap.from_list("l", [LAND, LAND]),
        )
        for place, a, b, dx, dy in (
            ("Rade de Brest", 48.33, -4.45, 0.35, 0.12),
            ("Golfe du Morbihan", 47.58, -2.83, -1.05, 0.28),
        ):
            ax.annotate(
                place,
                (b, a),
                xytext=(b + dx, a + dy),
                fontsize=27,
                color=INK,
                arrowprops={"arrowstyle": "-", "color": INK, "lw": 1.6},
            )
        ax.set_aspect(stretch)
        ax.set_xlim(west, east)
        ax.set_ylim(south, north)
        ax.set_title(words["general"], fontsize=32, loc="left", color=INK, pad=10)
        style(ax)
        bar(fig, image, (0.03, 0.06, 0.6, 0.02), words["served"], (0, 0.2, 0.4, 0.6, 0.8), lang)
        save(fig, out / f"coefficients-servis{words['suffix']}.webp")


def save(fig, path: Path) -> None:
    fig.savefig(path, dpi=90, facecolor=SURFACE, pil_kwargs={"quality": 82, "method": 6})
    plt.close(fig)
    print(path, f"{path.stat().st_size / 1000:.0f} kB")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--buoys", type=Path, required=True)
    ap.add_argument("--served", type=Path, required=True, help="what add_regional_current.py wrote")
    ap.add_argument("--ocean", type=Path, required=True, help="Natural Earth 10 m ocean, GeoJSON")
    ap.add_argument("--parts", type=Path, required=True, help="what fetch_global_parts.py wrote")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    plt.rcParams |= {"font.family": "DejaVu Sans", "hatch.color": "#b9b7ae", "hatch.linewidth": 0.8}
    d = pl.read_parquet(args.buoys).filter(pl.col("drogue") == 0)
    world(d, args.ocean, args.out)
    used = pl.read_parquet(args.served).filter(pl.col("drogue") == 0)
    europe(args.parts, used, args.ocean, args.out)
    served(args.parts, args.out)


if __name__ == "__main__":
    main()
