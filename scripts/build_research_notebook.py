#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Write and run the notebooks that go with the article on the buoys.

    python scripts/build_research_notebook.py --out docs/recherche

It reads the public set of buoys, the file ``build_public_buoys.py`` writes.
One set of cells, two languages. The outputs saved in the files are those of
this run: a cell that fails stops the script.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import nbformat
from nbclient import NotebookClient

REPO = "https://github.com/qdonnars/ohmywind"
TITLES = {"fr": "courant-sans-bouee.ipynb", "en": "courant-sans-bouee.en.ipynb"}

# A string is code. A pair is text: French, English.
CELLS: list[str | tuple[str, str]] = [
    (
        f"""# Calculer le courant là où aucune bouée n'est passée : le carnet

Ce carnet refait l'essentiel de l'épreuve de [l'article](https://ohmywind.fr/libramer/recherche/courant-sans-bouee), en moins d'une minute sur un ordinateur ordinaire. Changez un chiffre, une bouée, une source de marée, et relancez.

**Ce qu'il ne contient pas.** Les atlas de marée de l'Ifremer et du SHOM ne sont pas dans les données : nous n'avons pas le droit de redistribuer les premiers. Là où ils répondent, le carnet garde la marée du modèle mondial. Ses chiffres sont donc proches de ceux de l'article, pas identiques. L'épreuve complète est dans [`validate_surface_current.py`]({REPO}/blob/dev/scripts/validate_surface_current.py).

**Il utilise deux poids par mer**, et non les cartes de poids de l'application : l'article montre qu'elles ne changent presque rien.""",
        f"""# Working out the current where no buoy has been: the notebook

This notebook redoes the core of the trial told in [the article](https://ohmywind.fr/libramer/recherche/courant-sans-bouee), in under a minute on an ordinary computer. Change a figure, a buoy, a tide source, and run it again.

**What it leaves out.** The tidal atlases of Ifremer and SHOM are not in the data: we may not hand on the former. Where they answer, the notebook keeps the tide of the global model. Its figures are therefore close to those of the article, not identical. The full trial is in [`validate_surface_current.py`]({REPO}/blob/dev/scripts/validate_surface_current.py).

**It uses two weights per sea**, not the maps of weights of the application: the article shows that they hardly change anything.""",
    ),
    (
        """## 1. Les données

Une ligne par heure et par bouée. `u` va vers l'est, `v` vers le nord, en nœuds.

| Colonnes | Contenu | Source |
|---|---|---|
| `u_obs`, `v_obs` | vitesse mesurée | bouées dérivantes de surface, Copernicus |
| `u_tide`, `u_general`, `u_waves` | les trois parts du modèle mondial | SMOC, Copernicus |
| `u_regional` | courant général du modèle régional | Copernicus, Méditerranée depuis novembre 2024 |
| `u_local`, `local_source` | marée d'un atlas local | BSH et Copernicus nord-ouest, notre analyse |

Le fichier (10 Mo) vient de [Hugging Face](https://huggingface.co/datasets/Qdonnars/ohmywind-buoys), où ses colonnes et ses licences sont décrites. Le carnet le télécharge tout seul.""",
        """## 1. The data

One row per hour and per buoy. `u` points east, `v` north, in knots.

| Columns | Content | Source |
|---|---|---|
| `u_obs`, `v_obs` | measured velocity | surface drifting buoys, Copernicus |
| `u_tide`, `u_general`, `u_waves` | the three parts of the global model | SMOC, Copernicus |
| `u_regional` | general circulation of the regional model | Copernicus, Mediterranean since November 2024 |
| `u_local`, `local_source` | tide of a local atlas | BSH and Copernicus north-west, our analysis |

The file (10 MB) comes from [Hugging Face](https://huggingface.co/datasets/Qdonnars/ohmywind-buoys), where its columns and licences are described. The notebook downloads it by itself.""",
    ),
    """# pip install numpy polars scipy matplotlib
from pathlib import Path
from urllib.request import urlretrieve

import matplotlib.pyplot as plt
import numpy as np
import polars as pl
from scipy.spatial import cKDTree

URL = "https://huggingface.co/datasets/Qdonnars/ohmywind-buoys/resolve/main/buoys.parquet"
if not Path("buoys.parquet").exists():
    urlretrieve(URL, "buoys.parquet")
world = pl.read_parquet("buoys.parquet")
print(f"{len(world):,} hours, {world['platform'].n_unique()} buoys, {world['region'].n_unique()} regions")
world.head(3)""",
    (
        """## 2. Une seule addition

> courant = marée + A × courant général + B × dérive des vagues

La classe ci-dessous tient toute la méthode. Le réglage est une régression par moindres carrés sur A et B. Chaque bouée y compte pour la racine de son nombre d'heures : une bouée qui a dérivé un an ne décide pas seule.""",
        """## 2. A single addition

> current = tide + A × general circulation + B × wave drift

The class below holds the whole method. The tuning is a least squares regression on A and B. Each buoy counts as the square root of its hours: one that drifted for a year does not decide alone.""",
    ),
    '''def pair(d, name):
    return d.select(f"u_{name}", f"v_{name}").to_numpy().astype(float)


class Trial:
    """Rows of buoys, a tide, a general circulation, a wave drift."""

    def __init__(self, d, tide, general, waves, model):
        self.d, self.obs = d, pair(d, "obs")
        self.tide, self.general, self.waves, self.model = tide, general, waves, model
        _, self.buoy = np.unique(d["platform"].to_numpy(), return_inverse=True)
        self.n = self.buoy.max() + 1
        self.w = 1 / np.sqrt(np.bincount(self.buoy))[self.buoy]
        # Sums per buoy: to fit without some of them is then to leave them out.
        x, left = np.stack([general, waves], 2), self.obs - tide
        self.a = self._sums(np.einsum("ncp,ncq->npq", x, x))
        self.b = self._sums(np.einsum("ncp,nc->np", x, left))
        self.mm = self._sums((model**2).sum(1))
        self.mo = self._sums((model * self.obs).sum(1))

    def _sums(self, v):
        out = np.zeros((self.n, *v.shape[1:]))
        np.add.at(out, self.buoy, v * self.w.reshape(-1, *[1] * (v.ndim - 1)))
        return out

    def weights(self, kept):
        """A and B from the buoys of `kept`, none of them negative."""
        a, b = self.a[kept].sum(0), self.b[kept].sum(0)
        best = np.linalg.solve(a + 1e-9 * np.eye(2), b)
        if best.min() < 0:
            k = best.argmax()
            best = np.zeros(2)
            best[k] = b[k] / a[k, k]
        return best

    def factor(self, kept):
        """The rival: one number for the whole ocean model."""
        return self.mo[kept].sum() / self.mm[kept].sum()

    def current(self, weights, rows=slice(None), tide=None):
        tide = self.tide if tide is None else tide
        return tide[rows] + weights[0] * self.general[rows] + weights[1] * self.waves[rows]


def error(obs, current):
    """Mean length of the difference between two arrows, in knots."""
    return np.hypot(*(obs - current).T).mean()


def versus(buoy, obs, ours, rival, draws=400, seed=0):
    """Change of the mean error in %, with its 95 % interval, drawing buoys."""
    n = buoy.max() + 1
    e = np.bincount(buoy, np.hypot(*(obs - ours).T), n)
    r = np.bincount(buoy, np.hypot(*(obs - rival).T), n)
    there = np.flatnonzero(np.bincount(buoy, minlength=n))
    rng = np.random.default_rng(seed)
    many = [(e[k].sum() / r[k].sum() - 1) * 100 for k in (rng.choice(there, len(there)) for _ in range(draws))]
    low, high = np.percentile(many, [2.5, 97.5])
    return f"{100 * (e.sum() / r.sum() - 1):+5.1f} % [{low:+.1f} ; {high:+.1f}]"''',
    (
        """## 3. L'Europe, en deux mers

En Méditerranée le courant général vient d'un modèle régional, ailleurs du modèle mondial. Un poids appartient au modèle sur lequel il est réglé : chaque mer a donc les siens.""",
        """## 3. Europe, in two seas

In the Mediterranean the general circulation comes from a regional model, elsewhere from the global one. A weight belongs to the model it was fitted on: each sea therefore has its own.""",
    ),
    """def mediterranean(lat, lon):
    inside = (lat > 30) & (lat < 46) & (lon > -6.2) & (lon < 36.5)
    biscay, black_sea = (lat > 42.5) & (lon < 0), (lat > 40.2) & (lon > 26.3)
    return inside & ~biscay & ~black_sea


lat, lon = world["lat"].to_numpy(), world["lon"].to_numpy()
europe = (lat >= 27) & (lat <= 66) & (lon >= -32) & (lon <= 42)
med = mediterranean(lat, lon)
regional = world["u_regional"].is_not_null().to_numpy()

seas = {}
for name, rows in (("Atlantic and north", europe & ~med), ("Mediterranean", europe & med & regional)):
    d = world.filter(pl.Series(rows))
    smoc, waves = pair(d, "tide"), pair(d, "waves")
    local = pair(d, "local")
    tide = np.where(np.isfinite(local), local, smoc)
    if name == "Mediterranean":
        general = pair(d, "regional")
        model = smoc + general  # this model carries no wave drift
    else:
        general = pair(d, "general")
        model = smoc + general + waves
    seas[name] = Trial(d, tide, general, waves, model)

for name, s in seas.items():
    a, b = s.weights(np.ones(s.n, bool))
    print(f"{name}: {s.n} buoys, {len(s.obs):,} hours, A = {a:.2f}, B = {b:.2f}")""",
    (
        """## 4. L'épreuve : retirer les bouées

Chaque bouée est retirée du réglage avec toutes celles passées à moins de tant de kilomètres de sa route, puis prédite. En face :

- la marée seule ;
- le modèle d'océan, tel que Copernicus le publie ;
- **ce même modèle multiplié par un seul nombre**, réglé lui aussi sur les autres bouées. C'est le rival le plus dangereux : il dit ce que nous devons au simple fait d'adoucir le modèle.""",
        """## 4. The trial: removing the buoys

Each buoy leaves the tuning with all those that passed within so many kilometres of its track, then it is predicted. Against us:

- the tide alone;
- the ocean model, as Copernicus publishes it;
- **that same model times a single number**, also tuned on the other buoys. It is the most dangerous rival: it tells what we owe to merely softening the model.""",
    ),
    """RADII_KM = (0, 50, 100, 200, 400, 800)


def nearest(s):
    \"\"\"Shortest distance between every two tracks, in km.\"\"\"
    la, lo = np.radians(s.d["lat"].to_numpy()), np.radians(s.d["lon"].to_numpy())
    at = 6371 * np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], 1)
    tracks = [cKDTree(at[s.buoy == b][::3]) for b in range(s.n)]
    return np.array([[other.query(track.data)[0].min() for other in tracks] for track in tracks])


ours = {km: [] for km in RADII_KM}
rival = {km: [] for km in RADII_KM}
for s in seas.values():
    km_between = nearest(s)
    for km in RADII_KM:
        c, f = np.empty_like(s.obs), np.empty_like(s.obs)
        for b in range(s.n):
            kept = km_between[b] > km
            kept[b] = False
            kept = kept if kept.any() else np.arange(s.n) != b
            rows = s.buoy == b
            c[rows] = s.current(s.weights(kept), rows)
            f[rows] = s.factor(kept) * s.model[rows]
        ours[km].append(c)
        rival[km].append(f)

obs = np.concatenate([s.obs for s in seas.values()])
model = np.concatenate([s.model for s in seas.values()])
tide = np.concatenate([s.tide for s in seas.values()])
offset = np.cumsum([0] + [s.n for s in seas.values()])
buoy = np.concatenate([s.buoy + o for s, o in zip(seas.values(), offset, strict=False)])

print(f"tide alone   {error(obs, tide):.3f} kn")
print(f"ocean model  {error(obs, model):.3f} kn")
for km in RADII_KM:
    c, f = np.concatenate(ours[km]), np.concatenate(rival[km])
    print(f"{km:4d} km  ours {error(obs, c):.3f}   model x factor {error(obs, f):.3f}"
          f"   ours against model x factor {versus(buoy, obs, c, f)}")""",
    """fig, ax = plt.subplots(figsize=(7.5, 3.4))
ax.plot(range(6), [error(obs, np.concatenate(ours[km])) for km in RADII_KM], "o-", color="#2a78d6")
ax.plot(range(6), [error(obs, np.concatenate(rival[km])) for km in RADII_KM], "o-", color="#eb6834")
lines = (("tide alone", error(obs, tide)), ("ocean model", error(obs, model)))
for text, v in lines:
    ax.axhline(v, color="#898781", lw=1.5)
    ax.text(5.35, v, text, va="center")
ax.text(5.35, error(obs, np.concatenate(ours[800])), "our addition", va="center")
ax.text(5.35, error(obs, np.concatenate(rival[800])), "model x factor", va="center")
ax.set_xticks(range(6), RADII_KM)
ax.set_xlabel("buoys removed within, km")
ax.set_ylabel("mean error, kn (not from zero)")
ax.spines[["top", "right"]].set_visible(False)""",
    (
        """## 5. D'où vient l'avance ?

Par mer, puis selon la force du courant mesuré.""",
        """## 5. Where does the lead come from?

By sea, then by strength of the measured current.""",
    ),
    """c, f = np.concatenate(ours[0]), np.concatenate(rival[0])
speed = np.hypot(*obs.T)
is_med = buoy >= offset[1]
groups = {"Atlantic and north": ~is_med, "Mediterranean": is_med}
groups |= {f"{lo} to {hi} kn": (speed >= lo) & (speed < hi) for lo, hi in ((0, 0.5), (0.5, 1), (1, 9))}
print(f"{'':20s}{'hours':>8s}{'model':>8s}{'factor':>8s}{'ours':>8s}   ours against the model")
for name, m in groups.items():
    e = [error(obs[m], x[m]) for x in (model, f, c)]
    print(f"{name:20s}{m.sum():8,d}" + "".join(f"{v:8.3f}" for v in e) + f"   {versus(buoy[m], obs[m], c[m], model[m])}")""",
    (
        """## 6. Brancher une marée locale

Les poids sont réglés avec la marée du modèle mondial, puis cette marée est remplacée par celle d'un atlas local, **sans refaire le réglage**. Chaque bouée est prédite par des poids qui ne l'ont pas vue.

Pour essayer votre propre marée, remplacez `local` : une ligne par ligne de `s.d`, vers l'est et vers le nord, en nœuds.""",
        """## 6. Plugging in a local tide

The weights are tuned with the tide of the global model, then a local atlas replaces that tide, **without a new tuning**. Each buoy is predicted by weights that never saw it.

To try your own tide, replace `local`: one line per row of `s.d`, east and north, in knots.""",
    ),
    """s = seas["Atlantic and north"]
smoc, local = pair(s.d, "tide"), pair(s.d, "local")
plain = Trial(s.d, smoc, s.general, s.waves, s.model)
before, after = np.empty_like(s.obs), np.empty_like(s.obs)
for b in range(s.n):
    rows = s.buoy == b
    w = plain.weights(np.arange(s.n) != b)
    before[rows], after[rows] = plain.current(w, rows), plain.current(w, rows, local)

source = s.d["local_source"].fill_null("").to_numpy().astype(str)
known = np.isfinite(local).all(1)
groups = {
    "BSH": np.char.startswith(source, "bsh"),
    "Copernicus north-west": np.char.startswith(source, "cmems_nws"),
    "local tide over 0.5 kn": known & (np.hypot(*np.nan_to_num(local).T) >= 0.5),
}
for name, m in groups.items():
    print(f"{name:24s}{len(np.unique(s.buoy[m])):4d} buoys  {error(s.obs[m], before[m]):.3f} -> "
          f"{error(s.obs[m], after[m]):.3f} kn  {versus(s.buoy[m], s.obs[m], after[m], before[m])}")""",
    (
        """## 7. Les autres océans

Le modèle mondial partout, et chaque région prédite avec un seul couple de poids réglé sur toutes les autres. Aucune marée locale ici : la méthode ne peut qu'adoucir le modèle, et un simple facteur fait aussi bien.""",
        """## 7. The other oceans

The global model everywhere, and each region predicted with a single pair of weights tuned on all the others. No local tide here: the method can only soften the model, and a single factor does just as well.""",
    ),
    """parts = [pair(world, p) for p in ("tide", "general", "waves")]
s = Trial(world, *parts, sum(parts))
region = world["region"].to_numpy()
c, f = np.empty_like(s.obs), np.empty_like(s.obs)
hours_in = {r: np.bincount(s.buoy[region == r], minlength=s.n) > 0 for r in np.unique(region)}
for r, touched in hours_in.items():
    rows = region == r
    c[rows] = s.current(s.weights(~touched), rows)
    f[rows] = s.factor(~touched) * s.model[rows]
print(f"{'':20s}{'buoys':>6s}   against the model        against model x factor")
for r, touched in sorted(hours_in.items()):
    m = region == r
    print(f"{r:20s}{touched.sum():6d}   {versus(s.buoy[m], s.obs[m], c[m], s.model[m]):24s} {versus(s.buoy[m], s.obs[m], c[m], f[m])}")""",
    (
        f"""## À vous

- Une autre source de marée ? Section 6, remplacez `local`.
- Une autre mer ? Changez `europe` ou `mediterranean` dans la section 3.
- D'autres poids ? `s.current((0.6, 0.7))` donne le courant avec les valeurs de votre choix.

Un résultat différent du nôtre nous intéresse, surtout s'il est moins bon : [contact@ohmywind.fr](mailto:contact@ohmywind.fr), ou une [issue]({REPO}/issues).

**Sources.** Bouées dérivantes ([10.48670/moi-00041](https://doi.org/10.48670/moi-00041)), modèle mondial SMOC (GLOBAL_ANALYSISFORECAST_PHY_001_024, [10.48670/moi-00016](https://doi.org/10.48670/moi-00016)), modèles régionaux de la Méditerranée ([10.48670/mds-00359](https://doi.org/10.48670/mds-00359)) et du plateau nord-ouest ([10.48670/moi-00054](https://doi.org/10.48670/moi-00054)) : Generated using E.U. Copernicus Marine Service Information. Marées de la baie allemande : BSH, CC BY 4.0, analysées et modifiées par nos soins. Aucun de ces organismes n'a relu ce travail. Code : AGPL-3.0.""",
        f"""## Your turn

- Another tide source? Section 6, replace `local`.
- Another sea? Change `europe` or `mediterranean` in section 3.
- Other weights? `s.current((0.6, 0.7))` gives the current with the values you choose.

A result that differs from ours is of interest, above all if it is worse: [contact@ohmywind.fr](mailto:contact@ohmywind.fr), or an [issue]({REPO}/issues).

**Sources.** Drifting buoys ([10.48670/moi-00041](https://doi.org/10.48670/moi-00041)), global model SMOC (GLOBAL_ANALYSISFORECAST_PHY_001_024, [10.48670/moi-00016](https://doi.org/10.48670/moi-00016)), regional models of the Mediterranean ([10.48670/mds-00359](https://doi.org/10.48670/mds-00359)) and of the north-west shelf ([10.48670/moi-00054](https://doi.org/10.48670/moi-00054)): Generated using E.U. Copernicus Marine Service Information. Tides of the German Bight: BSH, CC BY 4.0, analysed and modified by us. None of these bodies has reviewed this work. Code: AGPL-3.0.""",
    ),
]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    v4 = nbformat.v4
    args.out.mkdir(parents=True, exist_ok=True)
    done = None
    for i, (lang, name) in enumerate(TITLES.items()):
        nb = v4.new_notebook(
            cells=[
                v4.new_code_cell(c, id=f"c{k}")
                if isinstance(c, str)
                else v4.new_markdown_cell(c[i], id=f"c{k}")
                for k, c in enumerate(CELLS)
            ],
            metadata={
                "kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}
            },
        )
        if done is None:
            with TemporaryDirectory() as empty:
                resources = {"metadata": {"path": empty}}
                NotebookClient(nb, timeout=900, record_timing=False, resources=resources).execute()
            nb.metadata.pop("language_info", None)
            done = nb
        for cell, run in zip(nb.cells, done.cells, strict=True):
            if cell.cell_type == "code":
                cell.outputs, cell.execution_count = run.outputs, run.execution_count
        nbformat.write(nb, args.out / name)
        print(args.out / name, lang)


if __name__ == "__main__":
    main()
