# Currents

*This page is an English translation of the French original ([courants de marée](/methodologie/courants)), which remains the reference version.*

This page complements the OhMyWind [methodology](/methodologie). It describes what the current used to estimate a passage is made of, where the tidal currents come from, how the source is chosen at each point of the route, what each source can see, and where the coverage stops.

## Contents

- [The three parts of the current](#the-three-parts-of-the-current)
- [How we choose a source](#how-we-choose-a-source)
- [Sources, priority and coverage](#sources-priority-and-coverage)
- [Where the displayed value comes from](#where-the-displayed-value-comes-from)
- [How the current is derived at an atlas point](#how-the-current-is-derived-at-an-atlas-point)

## The three parts of the current

What carries a boat at the surface is the sum of three currents:

- **the tide**, which turns with the moon;
- **the general current**, which follows the large movements of the ocean and the wind of the last few days, as along Norway or at the entrance to Gibraltar;
- **the wave drift**, which pushes the surface the way the swell goes.

OhMyWind makes the same sum everywhere:

> current = tide + A × general current + B × wave drift

**The tide** comes from the best source known at that place ([see below](#sources-priority-and-coverage)). It is never altered. **The other two parts** come from the Copernicus models: the regional one for the general current in the Mediterranean, the global one everywhere else. Their weights, A and B, **change from place to place**: offshore, from about 0.5 to 0.8 for the general current, from 0 to 0.8 for the waves. They stay under 1 because these models often put an eddy in the wrong place: counting them in full adds more errors than it removes.

**Near the coast**, these two parts fade out. The global model has an 8 km grid: it sees neither a roadstead nor a narrow entrance. The general current therefore falls to zero over the last three kilometres. In enclosed water, such as the Rade de Brest or the Golfe du Morbihan, only the tide counts. Where no atlas answers, as in the Øresund or the Dardanelles, we keep the model's whole current instead: the tide is next to nothing there.

![Map of Brittany. The general current counts for a little over half offshore, fades out along the coast, and falls to zero in the Rade de Brest and the Golfe du Morbihan.](/methodologie/tidal/coefficients-servis.en.webp)

On the map at the top of this page, tap a point at sea: "Show the components" gives each part hour by hour, and its weight there.

### How the model of the general current is chosen

A finer model is not always a more accurate one. We tried three Copernicus models made for a single region against the global model, on the same drifting buoys.

- **In the Mediterranean**, the regional model at 4 km clearly wins. The global model draws eddies of the right strength there, but often in the wrong place. On 38 buoys that were not used for the setting, the mean error falls from 0.37 to 0.31 knots, and the wrong way when the current is strong from 15% to 5%.
- **In the Atlantic, the Channel and the North Sea**, the two regional models do worse than the global one, despite their finer grid. We therefore keep the global model.

Between the two, west of Gibraltar, one hands over to the other gradually.

### How these weights were set

Buoys drift on every sea and measure the current that carries them. We gathered 945,000 hours of their measurements, from 2021 to 2026, in sixteen coastal regions and offshore, then looked for the weights that come closest to what they went through. The result is always judged on buoys that were not used for the setting.

The setting looks for two maps, A and B, that meet two demands at once:

- **stick to the measurements**: the gap between the computed current and that of the buoys must be as small as possible;
- **stay continuous**: two neighbouring points at sea must have close weights. A place without a buoy thus takes the value of its neighbours. Continuity stops at Gibraltar and at the Dardanelles, where the model of the general current changes. Within 50 km of the coast it is looser, because the water changes there within a few miles: the buoys kept out of the setting confirm it.

Far from any buoy, as in the Black Sea, the weights come back to the mean of Europe: 0.6 for the general current and 0.7 for the waves. In the Mediterranean the waves count for zero: next to the regional model, adding them took the result away from the buoys. The tide keeps a weight of 1 everywhere. Buoys almost never go through the passes: we do not let them weaken the atlases where those are the reference.

![Two maps of Europe. The general current counts for a little more in the Mediterranean than in the Atlantic. The wave drift counts most west of Ireland and in the Bay of Biscay, and for zero in the Mediterranean. The orange dots are the buoys.](/methodologie/tidal/coefficients-europe.en.webp)

We did the same work with the 1,402 surface buoys of the whole world, for the day the app goes further than Europe. Outside Europe both weights are a little higher, around 0.75. In the Mediterranean, the maps show the weights the app uses, those of the regional model: the waves count for zero here too.

![Two maps of the world. The most accurate weight of the general current mostly runs from 0.6 to 0.85, that of the wave drift from 0.6 to 1, except in the Mediterranean where it is zero. The orange dots are the buoys, the hatching the seas with no buoy nearby.](/methodologie/tidal/coefficients-monde.en.webp)

**What it changes**, on 182 surface buoys between the Bay of Biscay and Norway:

| Calculation | Mean error | Wrong way when the current is strong |
|---|---|---|
| The tide alone | 0.46 knots | 22% |
| The global model alone | 0.44 knots | 8% |
| The sum | 0.37 knots | 4% |

**Its limits.** Far from the coast the calculation stays cautious: it finds three quarters of the strength of the peaks on these same buoys, and a little over 60% in the Mediterranean, where the general current dominates. Buoys seldom go through the passes: there, the tidal atlases and their checks are what counts. When a new source of currents comes in, we redo the setting on the same buoys. The method and the full results are [published with the code](https://github.com/qdonnars/ohmywind/blob/main/docs/tidal-world/surface-current.md) (in French).

Buoy measurements: "Generated using E.U. Copernicus Marine Service Information", [doi.org/10.48670/moi-00041](https://doi.org/10.48670/moi-00041).

## How we choose a source

There are often several computations of the tide for the same place, and they disagree. We decide between them with the same questions everywhere, asked in this order.

1. **Are we allowed to use it?** We read the licence at the producer's and note the date. If it does not let us publish values derived from the source, we may use it to check, never to answer you.
2. **Can it see this water?** In a narrow pass, it takes a grid point every 500 m or better. Along a coast, a few kilometres will do. Offshore, when the tide is weak, the global model's own is enough.
3. **What can be checked?** A source is worth the evidence we have on the spot (see below).
4. **Is it right on what matters at sea?** First the direction when the current is strong, then the strength of the peaks, then their hour, and only then the mean error. A mean error alone misleads: a source that announces next to nothing looks good and misses every peak.

**The evidence, from strongest to weakest.**

| Evidence | What it is |
|---|---|
| A measurement | A coastal radar or a current meter has measured the current there |
| A published stream and turning time | From a hydrographic office or sailing directions |
| A published stream, with no time | From a guide, a harbour or a study: the strength can be checked, not the hour |
| None | All we have is the detail of the source and the reputation of its producer |

**Where there are measurements**, 27 places today, we score every source we could serve. The rule that decides between them is written beforehand, and a change needs winter and summer measurements that agree. The scores, place by place, and the limits of the exercise are [published with the code](https://github.com/qdonnars/ohmywind/blob/main/docs/tidal-world/evaluation.md) (in French).

**In narrow passes**, a radar sees nothing: we compare with the published stream. We expect the stream to turn within an hour of the published time, and a peak of at least 60% of the published one. Otherwise, the app warns you or withholds the value, as explained [further down](#sources-priority-and-coverage).

**When confidence drops.** We start from the best source known at each place, and we trust it. Confidence only drops in two cases:

1. **An official reference says otherwise**: a hydrographic office, a port, a radar or a current meter.
2. **Two trusted sources contradict each other.** We compare Ifremer with SHOM, Copernicus with Ifremer or the BSH. Another model never takes SHOM below "fair": it is the reference in France. Two atlases from the same model do not count as two opinions, and a grid too coarse to see a narrow channel does not contradict a fine one.

The BSH publishes forecasts, and we work out the tide from them: what we grade is our own calculation, against its forecasts. A figure found on a sailing website corrects neither an official service nor two fine sources that agree. It still serves as a warning where our source is too coarse to see the pass.

On the whole, Ifremer matches SHOM well: over 8,706 shared points where the current reaches 0.8 knots, its peaks are 93% of SHOM's (median). The gap is small at 69% of the points, medium at 21% and large at 9%. We measured this over the first two weeks of March 2026.

**Almost everywhere else, there is no local evidence.** The same rule applies, but nobody has checked the result at that spot. We then trust the source, and the card of the point says "not assessed yet". A warning takes a comparison.

## Sources, priority and coverage

For the critical passes, OhMyWind does not settle for SMOC at 8 km. Tidal currents come from a **cascade of atlases**: each atlas is a precomputed set of harmonic constants described by its metadata (source, licence, resolution, priority rank, validity area), and the engine only knows that format. Adding a region of the world means adding an atlas, not code.

**The sources in production.**

**1. SHOM Atlas C2D (Service Hydrographique et Océanographique de la Marine, the French naval hydrographic office).** The digital edition of the tidal-stream atlases of the French coast (Channel and Atlantic). These are not measurements: according to the product notice (2005 edition), they are outputs of tide models computed between 1988 and 2002 (TELEMAC-2D for most areas, finite differences for the Dover Strait and the Iroise), depth-averaged, adjusted on a few point measurements, and resampled on a grid of points looser than the model. That grid is finer than a kilometre in a few insets (Golfe du Morbihan 0.55 km, Rade de Brest and Sein 0.6 km, north Brittany insets) and 1.3 to 20 km elsewhere (Ouessant 1.3 km, Iroise and Hague 2.7 km, Pertuis 2.8 km, south Brittany 4.5 km, Channel 17 km, Biscay 20 km). Accuracy stated by SHOM: mean error below 15 % on maximum speeds at coefficient 95, phase offset of 30 to 60 min depending on the area, not assessed for the Iroise, Ouessant and the Rade de Brest. 9 atlases, about 13,000 points. Distributed [on data.gouv.fr](https://www.data.gouv.fr/datasets/courants-de-maree-des-cotes-de-france-manche-atlantique-produit-numerique-1) under the Licence Ouverte 2.0, with the notice "Ne pas utiliser pour la navigation" (not to be used for navigation). At each point, two hourly series of 13 U/V values, one for spring tides (coefficient 95), one for neap tides (coefficient 45), from -6 h to +6 h around high water at the area's reference port.

**2. MARC PREVIMER (Modélisation et Analyse pour la Recherche Côtière, Ifremer + SHOM).** Continuous harmonic atlases on a regular grid, from the MARS 2D model on recent bathymetry. Resolutions: 250 m over Finistère, south Brittany, the Channel and Aquitaine, 700 m over the Channel and Bay of Biscay shelf, 2 km over the North-East Atlantic (the ATLNE atlas). 17 to 38 harmonic constituents per cell, Schureman/Cartwright predictor. Validation against the REFMAR tide gauge at Brest (2008, 8,000 hourly observations): RMSE 14 cm, r² 0.99 on height.

**3. BSH (Bundesamt für Seeschifffahrt und Hydrographie, the German hydrographic office).** The German Bight at 926 m and the Elbe at 90 m, from its mouth to Brunsbüttel. These are surface current forecasts (0 to 5 m), from which we extract the tide by harmonic analysis. The series analysed runs from 21 October to 22 December 2026 (from 19 October for the Elbe), two months. Credit: "Data provided by Bundesamt für Seeschifffahrt und Hydrographie (BSH), CC BY 4.0", [licence text](https://creativecommons.org/licenses/by/4.0/), data modified.

**4. Copernicus Marine, three regional models.** The North-West European Shelf at 1.5 km (NWS), Iberia, Biscay and Ireland at 3 km (IBI), the Mediterranean at 4.2 km (MED). We analyse one year of hourly surface currents and keep only the tide. In the Mediterranean we also read the forecast twice a day, for its general current. Credit: "Generated using E.U. Copernicus Marine Service Information", [NWS, doi.org/10.48670/moi-00054](https://doi.org/10.48670/moi-00054), [IBI, doi.org/10.48670/moi-00027](https://doi.org/10.48670/moi-00027), [MED, doi.org/10.48670/mds-00359](https://doi.org/10.48670/mds-00359), [Copernicus Marine licence](https://marine.copernicus.eu/user-corner/service-commitments-and-licence), data modified.

**5. The global SMOC model.** An 8 km grid. It gives the tide (from FES2014), the general current, wind included, and the wave drift separately. We read these three parts twice a day, for nine days. Its tide serves where no atlas answers, its other two parts are added everywhere, except in the Mediterranean where the general current comes from the regional model. Beyond those nine days, or outside Europe, we take its total current, read through [Open-Meteo](https://open-meteo.com/) (CC BY 4.0). Credit: "Generated using E.U. Copernicus Marine Service Information", [global model, doi.org/10.48670/moi-00016](https://doi.org/10.48670/moi-00016).

All the licences are gathered in the "Sources and licences" table of the [methodology](/methodologie).

**The priority rule.** At every route point, the engine picks the source of the tide as follows:

```
if a SHOM C2D point lies within 500 m                →  SHOM
else, among the atlases whose validity area           →  the atlas with the highest rank,
      contains the point                                 then the finest (250 m, 700 m, 2 km)
else                                                  →  the tide of the global model (8 km)
```

The rank is a decision written in the atlas metadata, not a deduction: 3 estuary or pass, 2 coastal, 1 shelf, 0 basin. At equal rank the finest resolution wins. The **validity area** confines an atlas to the waters its producer validated it in: ATLNE technically reaches the North Sea, but PREVIMER only validated it on the French coasts, and a comparison against three years of HF radar in the German Bight measured it 21 to 39 % under the observed currents, with 8 to 37° of phase lag. It is therefore confined to the Bay of Biscay, the Channel and the Celtic Sea; elsewhere the global fallback, whose tide comes from a globally validated model, is the honest answer.

Why 500 m for SHOM rather than "wherever it has a point": a bench over 750 shelf points, 16 passes and 1,500 random points (docs/bench/currents_resolution_2026-09-12_1347.md) showed that SHOM and MARC agree offshore whatever the distance (median gap 0.15 kt), that MARC recovers the peaks of the wide races and matches the Fromveur HF radars better, and that SHOM keeps the edge only where its model went down to 50 or 150 m, that is the sub-kilometre insets. The 500 m threshold covers those insets almost entirely. Elsewhere it only keeps the immediate surroundings of each point: about two points in three belong to insets with a pitch of 1.3 km or more.

**Where an atlas does not answer.** An open-sea atlas (basin or shelf: ATLNE, MANGA, BSH at 926 m, Copernicus) gives the tide only where it is strong enough at springs: 1 kt for the ocean models (ATLNE, Copernicus Iberia and Mediterranean), 0.2 kt for the shelf ones (MANGA, BSH, Copernicus North Sea). Below that, the tide of the global model is enough. Coastal and pass atlases keep every cell: near the coast, the 8 km grid does not see the geometry. The comparisons that follow were made with the tide alone, before we added the other two parts. The Strait of Gibraltar is cut out of the Copernicus atlases: the tide alone erases the inflow of Atlantic water there. Against the strait's radar, the atlas gives only 39% of the current peaks and points the wrong way 34% of the time when the current is strong, against 82% and 8% for the global model. Even that one falls short in the strongest part of the strait, where the published current reaches 4 kt and more: the app reminds you of it. The north of Cornwall also answers from the global model, which gives 88% of the peaks there against 74% for the best atlas. So does western Norway, from Haugesund to Stad: the tide alone gave only 22% of the peaks there and pointed the wrong way 40% of the time, against 68% and 16% for the global model. Norway further north, and Iceland, answer from the global model: atlases exist, but they are outside our scope, the French coast and its neighbours, and the Norwegian one erased the coastal current without beating the global model.

**Precision.** The grid size of an atlas says what it can see: at 500 m or better, a pass; up to 1 km, an estuary; at 2 km, only "there is tide here"; at 8 km, the open sea. Under a spot's currents table, one line names the source and, where we have assessed it, how far to trust the speed and the timing.

**What is covered, what is missing.** The map at the top of this page shows the current at its strongest over fifteen days, from 1 to 15 March 2026, which include a spring tide. It is the same sum as in the app: the tide of the source served at each place, a share of the general current and a share of the wave drift. Outside Europe it is the total current of the global model. A straight edge sometimes separates two colours: two sources of tide meet there and do not say quite the same. The known passes and races are laid on it one by one, with the confidence we give them. A pass takes a grid of 1 km or finer, because a 3 km grid does not see a strait 3 km wide: it can therefore be unknown in the middle of a coloured area. Tapping the sea asks the server and gives the source it picks at that point. The list of sources, under the map, is ordered by the area served and ends with an address to propose one: not all of them are open data, and that is what paces the extension of the coverage.

**Where we know that we do not know.** A wrong figure presented as reliable is worse than no figure. Two cases therefore withhold the current instead of showing it. First, a list of documented zones where none of our sources describes the real stream: the first is the Rance above its tidal power plant, whose level and streams follow EDF's operating orders, not the tide (one atlas reads dead water there, another a free tide, and neither is true). Each zone carries its reason and its source, and corrects no value: it withholds it. Second, within 3 km of a known pass the source cannot see: a fine grid the map measured missing the published current, or any coarse grid where no fine source serves. There is one exception: when the source turns within an hour of the published time or, where no time is published, when nothing suggests it runs the wrong way, its value is kept even if too weak. Under 60% of the published stream, the app warns you and gives that stream (Pentland Firth, Lundy). A value too weak but the right way round is better than none; one the wrong way round is dangerous. A third case has no name: dead water in a coastal atlas, a river beyond the tidal model (the Seine above Tancarville), a basin, a lock, where the atlas holds a zero current. In all these cases the leg is computed without current, the card reads "unknown", and a notice names the place. A zone to add (lock, dam, river-dominated estuary, narrow channel) can be proposed as an issue on the repository, with the source that justifies it.

## Where the displayed value comes from

This table is about the tide, to which [the other two parts](#the-three-parts-of-the-current) are added. A value is either **directly available** or **computed from** something else. Directly available: it is the figure the source publishes for that hour and that grid cell, only the unit changes. Computed: the source gives no value for that hour, and OhMyWind works it out.

| Source | Origin of the hourly value |
|---|---|
| Global model (Copernicus) | Calculated: its three parts, with their weights. Beyond nine days or outside Europe, its total is directly available |
| SHOM | Computed from SHOM's tables: between the spring and neap series, following the tidal coefficient of the day, and extended beyond them |
| MARC | Computed from the tidal constants published by Ifremer |
| BSH | Computed from two months of BSH forecasts |
| Copernicus NWS, IBI and MED | Computed from one year of hourly currents of the Copernicus models (eleven months for IBI, where December 2025 is missing) |

Along a route, the current is then interpolated between two hours, whatever the source.

## How the current is derived at an atlas point

Every atlas of the cascade, except SHOM which publishes hourly series, shares the same format: the harmonic amplitudes and phases of the **U** (east-west) and **V** (north-south) components of the current are stored per cell (90 m to 4.2 km depending on the atlas), one value per astronomical constituent. To evaluate the current at a time $t$ and a given position, OhMyWind runs the Schureman/Cartwright predictor separately on U and V:

$$
U(t) = \sum_{i=1}^{N} H_i^U \cdot f_i(t) \cdot \cos\bigl(\sigma_i \cdot (t - t_0) + V_{0,i}(t_0) + u_i(t) - G_i^U\bigr)
$$

and symmetrically for $V(t)$, where:

- $H_i^{U/V}$ and $G_i^{U/V}$: amplitude (m/s) and Greenwich phase (degrees) of constituent $i$ for the component considered, read from the atlas cell;
- $\sigma_i$: angular speed of constituent $i$ (degrees per hour, for example $\sigma_{M_2} = 28.9841$ °/h);
- $V_{0,i}(t_0)$: equilibrium astronomical argument at the start of the day of prediction, computed from the astronomical longitudes of Cartwright (1985);
- $f_i(t),\ u_i(t)$: nodal corrections (a slow variation over 18.6 years, tied to the motions of the moon).

The result is the tide alone, the first part of [the current displayed](#the-three-parts-of-the-current). The MARC atlases also publish a mean, non-tidal current: it is not added, the general current of the day takes its place.

OhMyWind reconstructs $U$ and $V$ this way for each sample, then derives the **speed** and the **direction** of the tidal current:

$$
V_{\text{current}} = \sqrt{U^2 + V^2}, \qquad \theta_{\text{current}} = \operatorname{atan2}(U,\ V)
$$

Oceanographic convention: $\theta_{\text{current}}$ gives the direction the current sets towards, in degrees true (0° = North, 90° = East). It is this value that is then projected onto the heading of the segment in the SOG calculation (step 6).

Constituents: 17 to 38 for MARC PREVIMER, 17 for BSH and 18 for Copernicus, which we analyse ourselves. For MARC, the set is a subset of the standard set of 60 constituents (dominated by M2, S2, N2, K2, K1, O1, P1: the semi-diurnal tide accounts for most of the signal on the French Atlantic coast). At Brest, more than 90 % of the variance of the horizontal current is carried by the tidal component, which justifies the native accuracy obtained (RMSE 14 cm on height, comparable ratios on the current).

### When we compute the tide ourselves

BSH and Copernicus publish currents hour by hour, without the tidal constants. We compute them, always in the same way.

1. **Start from the original series.** No value is touched.
2. **Separate the components of the tide** by least squares. The longer the series, the more of them can be told apart: we keep only those its length can separate. It takes at least 30 days, and we aim for a year.
3. **Predict** the current at the requested time, with the formula above.
4. **Check.** For BSH, we set aside eight days, four at springs and four at neaps, then compared the computation with its forecasts for those days: the stream mostly turned within half an hour of the forecast time, and the peak was 3 to 25% too low depending on the area. The Copernicus atlases are compared with the radars, where there are any.
5. **Publish** the length, the dates and the number of components: they are on this page.

### What we allow ourselves to adjust

We never change a speed or a direction to bring it closer to a published stream. When a source is too weak, the gap is shown, not hidden. The list of allowed adjustments is closed.

- **The unit** (everywhere). From metres per second or kilometres per hour to knots.
- **The zero of water heights** (France, MARC atlases). The atlas does not give chart datum: we set it on the levels published by SHOM. Heights only, never the current.
- **A tidal component too close to another for the length of the series** (BSH). Four components out of seventeen (K2, P1, 2N2, MK4) are deduced from a neighbour, with the ratio read in another atlas (MARC).
- **The date of a file** (BSH, Elbe). Some of the Elbe files are dated one day too early, as the comparison with neighbouring files shows. We correct the date, not the values.
