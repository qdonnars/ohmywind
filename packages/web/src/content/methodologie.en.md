# Methodology

*This page is an English translation of the French original ([méthodologie](/methodologie)), which remains the reference version.*

OhMyWind is an open source sailing passage planner, usable anywhere in the world, with enhanced accuracy along the French Atlantic coast. This page explains where the data comes from, how a passage is estimated, and what the tool deliberately does not try to do.

## Contents

- [The data sources](#the-data-sources)
  - [Wind: multi-model cascade](#wind-multi-model-cascade)
  - [Waves and sea level](#waves-and-sea-level)
  - [Currents: the sum of three parts](#currents-the-sum-of-three-parts)
  - [Tidal currents](/methodologie/courants) (page of its own)
- [How a passage is estimated](#how-a-passage-is-estimated)
  - [1. Choosing the reference boat](#1-choosing-the-reference-boat)
  - [2. Splitting the route](#2-splitting-the-route)
  - [3. Wind at the middle of each sub-segment](#3-wind-at-the-middle-of-each-sub-segment)
  - [4. Polar, wind angle and upwind tactics](#4-polar-wind-angle-and-upwind-tactics)
  - [5. Speed through the water (STW)](#5-speed-through-the-water-stw-efficiency-and-the-wave-reduction)
  - [6. Speed over the ground (SOG), current and duration](#6-speed-over-the-ground-sog-current-and-duration)
- [How complexity is rated](#how-complexity-is-rated)
- [The conventions of the domain](#the-conventions-of-the-domain)
- [What OhMyWind does not do](#what-ohmywind-does-not-do)
- [Sources and licences](#sources-and-licences)
- [Hosting](#hosting)
- [Code and contributions](#code-and-contributions)

## The data sources

### Wind: multi-model cascade

Every wind forecast comes through the **Open-Meteo Forecast API** (API = Application Programming Interface), with no access key, following a cascade by forecast horizon:

- **AROME** (Application of Research to Operations at Mesoscale, Météo-France, 1.3 km), a high-resolution model over the French Atlantic coast and the Mediterranean, out to about 48 h. It is the one that captures thermal winds, the strengthening around headlands and local effects.
- **ICON-EU** (Icosahedral Nonhydrostatic, DWD = Deutscher Wetterdienst, the German weather service, 7 km) takes over out to 5 days.
- **ECMWF IFS** (European Centre for Medium-Range Weather Forecasts, Integrated Forecasting System, 25 km) covers the 10-day horizon.
- **GFS** (Global Forecast System, NOAA = National Oceanic and Atmospheric Administration, the American ocean and atmosphere agency, 25 km) acts as a safety net out to 16 days.

When Open-Meteo stops answering, the last forecast received still serves for six hours at most, and a warning gives its time.

Speeds always in knots. Directions always in the meteorological **TWD** convention (True Wind Direction, "where the wind is coming from").

### Waves and sea level

**Open-Meteo Marine API**, a keyless redistribution of wave models (among them the one of Météo-France, distributed by Copernicus) and of the Copernicus model for sea level:

- Height, period and direction of the total sea, plus the split into wind waves and swell.
- Sea level relative to MSL (Mean Sea Level), signed values.

Enough for open-water planning and for most of the Mediterranean.

### Currents: the sum of three parts

The current is the sum of three parts: the tide, the general current and the wave drift. The tide comes from the best source known at each place. The other two come from the **SMOC product** (Surface Merged Ocean Currents) distributed by the Copernicus Marine Service. In the Mediterranean, the general current comes from a more accurate regional model by Copernicus. These two parts count according to weights set on drifting buoys, which change from place to place, and fade out near the coast and in enclosed water. The calculation and its evidence are described on the **[Currents](/methodologie/courants#the-three-parts-of-the-current)** page. SMOC gives its parts at 1/12° resolution (about 8 km):

- The tidal stream predicted by harmonic modelling.
- The general circulation, wind included (from the global Mercator NEMO model = Nucleus for European Modelling of the Ocean, at 1/12°, assimilating satellite SST (Sea Surface Temperature), altimetry and Argo floats).
- The Stokes drift induced by the waves.

Academic reference: **Lellouche, J.-M. et al. (2018)**. *Recent updates to the Copernicus Marine Service global ocean monitoring and forecasting real-time 1/12° high-resolution system*. Ocean Science, 14, 1093 to 1126. [doi.org/10.5194/os-14-1093-2018](https://doi.org/10.5194/os-14-1093-2018)

A limitation we accept: 8 km is enough offshore but stays too coarse for the narrow passes of the French Atlantic coast, where the tide comes from the atlases described on the [Currents](/methodologie/courants) page.

### Tidal currents

Near the coast, SMOC at 8 km is not enough: OhMyWind serves tidal currents from a cascade of harmonic atlases (SHOM, MARC, BSH, Copernicus), chosen point by point. The sources, the priority rule, the precision of each, the coverage map and how the current is computed at a point are described on a page of their own: **[Currents](/methodologie/courants)**.

## How a passage is estimated

When you ask "how long does it take to get from Marseille to Porquerolles in a 40-foot cruiser", OhMyWind works in six steps.

### 1. Choosing the reference boat

We start by matching the boat to a standard **archetype**. Each archetype carries a theoretical **ORC** (Offshore Racing Congress, the international rating body) polar, that is, the boat's speed for every combination of **TWS** (True Wind Speed) and **TWA** (True Wind Angle, the angle between the true wind and the boat's heading). OhMyWind does not map a production model to an archetype server-side: the match is made from the text descriptions published for each archetype.

The polar of each reference boat can be viewed in the app, on the [Configuration](/config) page (the gear at the top of the screen), **Boat** tab: the **Resulting polar** tile draws the one for the boat chosen under "My boat", with the performance coefficient applied. The diagram is drawn as a half circle (right-hand side): boat speed is the distance from the centre (in knots), the wind angle TWA is read around the circumference (0° = head to wind at the top, 90° = beam reach on the right, 180° = dead run at the bottom). One curve per TWS value, with the one picked above the diagram highlighted.

> **Reading note.** The polars do not run all the way down to TWA = 0°. By convention, ORC tables only define speed from the boat's minimum upwind angle (typically 40° to 45°). In the "forbidden" zone closer to the wind than that angle, OhMyWind does not read a zero from the polar (which would cancel the planning speed): it switches to the tacking calculation by VMG projection described in [step 4 below](#4-polar-wind-angle-and-upwind-tactics). That is why the curves stop short of the top of the diagram, at the edge of a shaded sector.

The source files (JSON) are in the repository under [`packages/data-adapters/src/openwind_data/routing/polars/`](https://github.com/qdonnars/ohmywind/tree/main/packages/data-adapters/src/openwind_data/routing/polars). Each file holds the raw TWS x TWA table, the performance class and the example boats.

### 2. Splitting the route

The route is a polyline of waypoints (departure point, stopovers, arrival). For each **leg** (a pair of consecutive waypoints) of length $d$, OhMyWind computes a number of sub-segments:

$$
n = \max\bigl(1,\ \lceil d / L \rceil\bigr)
$$

where $L$ is the target length of a sub-segment (10 nautical miles by default, stretched to as much as 30 nautical miles if the whole route would otherwise exceed 10 sampling points). The leg is then cut into $n$ sub-segments of equal length along the great circle.

In practice: an 8-mile leg stays whole (1 segment, wind taken in the middle). A 25-mile leg is cut into 3 segments of about 8 miles. A 200-mile route sees `L` stretched to 20 miles, so as not to saturate the Open-Meteo server.

![Splitting a route into sub-segments: a short leg stays whole, a medium leg is cut into three, a long route sees L stretched so that it stays under 10 segments.](./segmentation.svg)

### 3. Wind at the middle of each sub-segment

For each sub-segment, we read the wind and the sea at the **geographic middle** (the midpoint on the great circle) and at **the time the boat is there**. The actual speed is then computed from the interpolated polar. The current changes within a mile in a race: where a tidal atlas answers, it is read **every half mile along the route**, at the time the boat is there. On a very long route, the readings are spaced further apart. Elsewhere, it is the global model's, at the middle of the sub-segment.

That time depends on the duration of the sub-segment, which itself depends on the wind and the current of the moment. So OhMyWind moves forward one sub-segment at a time: it computes the duration in the wind of an assumed hour, works out the time of passage, and starts again if the wind at that time is not the same. The next sub-segment starts from the time obtained this way, so the error does not build up along the route. For a chosen arrival, the same calculation runs back from the arrival to the departure.

The wind and the waves are those of the closest hour of the forecast. The current can reverse within an hour in a tidal race, so it is followed hour by hour all along the sub-segment (see [step 6](#6-speed-over-the-ground-sog-current-and-duration)). If the passage lasts longer than the wind model's forecast, its last hours are kept for the end of the route.

### 4. Polar, wind angle and upwind tactics

For each sub-segment, we first compute the **wind angle** TWA from the wind direction TWD and the heading of the segment:

$$
\text{TWA} = \bigl|\,\bigl((\text{TWD} - \text{heading} + 540) \bmod 360\bigr) - 180\,\bigr|
$$

that is, the absolute value of the angular difference brought back into $[0,\ 180]$. The polars are symmetric port/starboard in V1 (no explicit handling of tack).

We then read the polar speed $v_{\text{polar}} = \text{polar}(\text{TWS},\ \text{TWA})$ by bilinear interpolation in the archetype's JSON table.

**The close-hauled case.** If the wind angle asked for is closer to the wind than the polar's optimum upwind angle (typically $\text{TWA} < 40\degree$ to $45\degree$), the boat cannot hold the heading directly: it has to tack. OhMyWind sweeps TWA over $[30\degree,\ 90\degree]$ to find the angle that maximises **VMG** (Velocity Made Good, the projection of the polar speed onto the wind axis: $v \cdot \cos(\text{TWA})$), then projects the polar speed at that optimum angle onto the actual heading:

$$
v_{\text{eff}} = v_{\text{polar}}(\text{TWA}_{\text{opt}}) \cdot \cos(\text{TWA}_{\text{opt}} - \text{TWA})
$$

This correction accounts for the extra distance sailed while tacking.

### 5. Speed through the water (STW): efficiency and the wave reduction

Speed through the water (**STW** = Speed Through Water, speed relative to the body of water) combines three factors:

$$
\text{STW} = v_{\text{eff}} \cdot \eta \cdot k_{\text{waves}}
$$

where:

- **`η` (efficiency)**: a multiplicative factor that brings the theoretical ORC polar back to real-world sailing. **OhMyWind uses 0.75 by default**, server-side as well as in the web interface: it is the "performance coefficient", adjustable from 50 to 100 % in the Boat tab, and the plan shows the value used next to the boat's name. Reference values for adjusting it:
  - `0.85` racing (clean hull, fresh sails, attentive crew)
  - `0.75` cruising (standard trim, comfort margins, OhMyWind default)
  - `0.65` family cruising with the boat loaded (water, diesel, gear, fouled hull)
  - `0.55` rough sea, neglected hull, short-handed crew

- **$k_{\text{waves}}$**: a multiplicative reduction factor when there is a sea running, parameterised by the significant wave height $H_s$ and the wind angle:

$$
k_{\text{waves}} = \max\!\left(0.5,\ 1 - 0.05 \cdot H_s^{1.75} \cdot \cos^2\!\left(\frac{\text{TWA}}{2}\right)\right)
$$

Three mechanisms sit behind this equation:

1. **Power law $H_s^{1.75}$**. The energy carried by the swell grows as $H_s^2$ but the speed loss saturates (a boat does not stop linearly): an exponent of $1.75$, calibrated empirically, reproduces sea trials well.
2. **Angular weighting $\cos^2(\text{TWA}/2)$**. It is worth $1$ in a head sea ($\text{TWA} = 0$, maximum impact: slamming, a marked slowdown), and $0$ in a following sea ($\text{TWA} = 180\degree$, surfing possible, negligible impact).
3. **Floor at $0.5$**. In practice, in extreme conditions the sailor shortens sail or heaves to; we do not go below 50 % of the polar speed.

The angle is the one the boat sails: when tacking, its optimal VMG angle (about 45° off the wind), not the route's. The sea is taken to come from the wind's direction.

Worked example: $H_s = 2\text{ m}$ hard on the wind ($\text{TWA} = 40\degree$) gives $k_{\text{waves}} = 1 - 0.05 \cdot 2^{1.75} \cdot \cos^2(20\degree) \approx 1 - 0.05 \cdot 3.36 \cdot 0.883 \approx 0.85$, about 15 % less speed.

**The engine case (optional).** From the **Config** page, the user can enter two values for their boat:

- a **threshold speed for starting the engine** (for example $2$ knots), below which we switch to the engine;
- a **motoring speed** (for example $5$ knots), the speed applied for as long as the engine is running.

Both fields have to be filled in together for the switch to be active; otherwise the simulation stays 100 % under sail (the default behaviour). On each sub-segment, we first compute the STW under sail with the formula above; if that STW falls below the threshold, the speed through the water is replaced by the motoring speed. In that case the efficiency $\eta$ and the wave factor $k_{\text{waves}}$ no longer apply: they are proxies for sail trim and for heel and slamming, which make no sense for an engine turning at constant revs. **The current, on the other hand, is still taken into account** in the next step (SOG): a foul current cancels motoring speed just as much as it would cancel sailing speed.

On the display side, the point of sail of the leg (Upwind / Beam reach / Broad reach / Run) is replaced by **Motoring** as soon as more than half the distance of the leg has been covered under engine. Below that threshold, the sailing point of sail prevails even if a few sub-segments have switched.

This model is deliberately simple: no fuel management, no threshold per wind angle, no modulation of the engine by the sea. The aim is to make estimates realistic in light airs (typically the Mediterranean in summer) without turning OhMyWind into an onboard manager.

### 6. Speed over the ground (SOG), current and duration

Speed over the ground (**SOG** = Speed Over Ground, speed relative to the seabed) comes from the current triangle. The current has two effects: one part sets along the route, the other across it. To stay on the drawn route, the boat offsets the part across by correcting its heading, and what it spends on that no longer moves it forward:

$$
\text{SOG} = \sqrt{\text{STW}^2 - V_{\text{across}}^2} + V_{\text{along}}
$$

$$
V_{\text{along}} = V_{\text{current}} \cdot \cos(\text{route} - \theta_{\text{current}})
$$

$$
V_{\text{across}} = V_{\text{current}} \cdot \sin(\text{route} - \theta_{\text{current}})
$$

The current direction $\theta_{\text{current}}$ is in the oceanographic convention ("where it sets towards"): a current along the route adds to the speed, an opposing one subtracts from it, a current across always slows the boat. At $5$ knots through the water, $3$ knots of current square across leave $4$ knots over the ground.

- **When beating**, the boat sails faster through the water than it makes good towards its destination. It offsets the current across by making one tack longer and the other shorter, at no cost in time, up to what its tacks allow.
- **Under engine**, the speed through the water is the motoring speed you have set.
- **If the current is stronger than the boat**, no heading keeps it on the drawn route. A warning says so, with the figures. The duration there is approximate: SOG is what the current gives along the route, with a minimum of $0.5$ knot to avoid an infinite duration.

The current changes while the boat is moving. So OhMyWind sails the sub-segment in steps of one hour, each with the current of the moment, interpolated between two hours of the forecast, until the distance is covered. A foul current that turns on the way first slows the boat, then helps it. The duration of the sub-segment is the sum of those steps, such that:

$$
\sum \text{SOG}(t) \cdot \Delta t = \text{distance}
$$

**The duration is prudent when a current across the route turns on the way.** The calculation assumes the boat stays on the route at every moment, so it offsets the current one way, then the other. On a long crossing, a crew can let the boat drift and let the two tides cancel out: it then arrives earlier, away from the drawn route.

The speed over the ground shown is the mean over the sub-segment, the current shown is that of the middle of the passage. The warnings take the strongest current met on the way into account. The total duration of the passage is the sum of the durations of the sub-segments.

## How complexity is rated

The complexity of a passage is read on **two independent axes**:

- **Wind**: maximum TWS over the segments, classified into 5 bands from "calm" to "very strong".
- **Sea**: maximum **Hs** (significant wave height, that is, the mean of the highest third of the waves observed over a given window), classified into 5 bands on the edges of the Douglas scale used by marine bulletins: flat (under 0.5 m), slight (0.5 to 1.25 m), moderate (1.25 to 2.5 m), rough (2.5 to 4 m), very rough (4 m and over), the words of the bulletins. From "moderate" up, the sea raises a warning.

The level of the passage is `max(wind_level, sea_level)`. No magic average, no composite score. It is the harder axis that dictates the difficulty.

| Level | Label      |
|-------|------------|
| 1     | easy       |
| 2     | moderate   |
| 3     | sustained  |
| 4     | demanding  |
| 5     | dangerous  |

Two distinct signals then **raise the level by +1** (capped at 5) when the sea is broken:

- **Wind against tide**: current ≥ 1.5 kt opposing the wind by ≥ 120° (typical of the Atlantic tidal passes: Goulet de Brest, Raz de Sein, Raz Blanchard).
- **Short chop**: steepness $H_s / T_p^2 > 0.05$ with $H_s \geq 0.8$ m. This detects a wind sea raised at short period: Hs 1.2 m at Tp 4.5 s, for example. A long swell at the same Hs (Hs 1.8 m at Tp 11 s, steepness ≈ 0.015) **does not trigger** this bump and keeps its "rough sea" label: big, but comfortable. When **all** the segments concerned are on a run ($|TWA| \geq 120°$), we call it "following chop": the warning is still issued (risk of broaching, of an accidental gybe) but the +1 is **not applied**: the boat is running with the sea rather than into it.

The two signals can coexist on the same passage, but they **share a single bump** (+1 in total): they describe the same physical phenomenon of a broken sea, and they do not stack.

**Gusts** are stated, not scored: the wind band stays that of the mean wind. When the forecast gives them and they exceed the mean wind, they appear in the wind warning, and from 34 knots (force 8) they get a warning of their own, whatever the size of the boat.

The warnings (strong wind, strong gusts, rough sea, wind against tide, short chop) are attached to the stretch of route concerned and reported as they are. The sea state of each step of the route (its band, a chop, a wind against tide) is decided once, by the server: the app and the assistant read the same decision, in the same words.

## The conventions of the domain

Directions are mixed by phenomenon; that is the professional standard:

- **Wind and swell**: "where it comes from" (TWD = True Wind Direction and TWA = True Wind Angle, meteorological convention).
- **Current**: "where it sets towards" (oceanographic convention).

The server normalises explicitly when it compares wind and current (wind-against-tide detection for complexity).

On sea levels:

- In the Mediterranean and offshore, the display stays in MSL.
- In the MARC area (Atlantic, Channel), the height of water is given above **chart datum**. The atlas gives a first value (the lowest tide predicted over 19 years), adjusted to the levels the Shom publishes port by port. Out of reach of those ports, the atlas value stands as it is.
- At the back of a harbour, the atlas cells that dry out hold a cut tide. The height is then read in the nearest cell whose tide is whole, 5 km away at most. Where there is none, OhMyWind answers that the height is unknown. The current is still read as close as possible.
- Expect about 30 cm of difference with a tide table, and more in the Arcachon basin and the Gironde, where the atlas underestimates the range. Wind and pressure, which raise or lower the sea, are not included.

## What OhMyWind does not do

By design:

- **No optimising router.** OhMyWind does not look for the "best route" or the "best window". It reports the raw data; the interpretation belongs to the sailor.
- **A route repair, not a router.** On the coasts of France and its neighbours (Lisbon to Rotterdam with the south coast of England, Alicante to Naples with the Balearics, Corsica and Sardinia), a route that crosses land is retraced at sea on an OpenStreetMap shoreline at about 45 m, and a departure or an arrival placed ashore is moved to the nearest open water. That trace avoids the land, nothing more: it reads no chart, no rocks, no depths, and the nearest open water is not always the harbour. The app computes it in your browser, says what changed and lets you go back to your own route.
- **Not a substitute for a SHOM atlas or a paper chart** in a narrow pass. It is a tool for planning, not for pilotage.

Limitations of the data that we accept:

- **MARC only captures the tide**: the general current and the wave drift come from other models. It serves the critical passes of the French Atlantic coast (Channel, Finistère, south Brittany, Aquitaine) where tidal ranges often exceed 5 m and currents can exceed 5 knots in the narrow passes. It is this high-precision tidal data that justifies the MARC → SMOC cascade. A storm surge (a non-periodic atmospheric component) will not be modelled.
- **Open-Meteo SMOC at 8 km** is not sufficient in the narrow passes of the Atlantic coast. This is flagged explicitly in the output.
- **MARC atlases frozen in 2013.** The harmonic amplitudes are stable over time (millimetre-scale variation over 10 years), but no update is carried out.

## Sources and licences

<div class="methodo-credits">

| Source | Licence | Credit and link |
|---|---|---|
| Open-Meteo (wind, waves, sea level, currents of the global model) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | [Weather data by Open-Meteo.com](https://open-meteo.com/) |
| AROME (via Open-Meteo) | [Licence Ouverte 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence) | Météo-France |
| SHOM Atlas C2D, 2005 edition | [Licence Ouverte 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence) | SHOM, [Courants de marée des côtes de France, produit numérique](https://www.data.gouv.fr/datasets/courants-de-maree-des-cotes-de-france-manche-atlantique-produit-numerique-1). Data modified by OhMyWind: interpolated in time and by tidal coefficient. Not to be used for navigation. |
| Shom maritime altimetric references (port levels) | [Licence Ouverte 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence) | Shom, 2025, [doi.org/10.17183/MAREE_COURANTS_RAM](https://doi.org/10.17183/MAREE_COURANTS_RAM) |
| MARC PREVIMER (Ifremer, SHOM) | Redistribution of the original files not allowed | [Pineau-Guillou (2013)](http://archimer.ifremer.fr/doc/00157/26801/) |
| BSH, current forecasts (German Bight, Elbe) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Data provided by Bundesamt für Seeschifffahrt und Hydrographie (BSH), CC BY 4.0. Data modified by OhMyWind: harmonic analysis of the forecasts, only the tide is kept. |
| Copernicus Marine, regional current models | [Copernicus Marine licence](https://marine.copernicus.eu/user-corner/service-commitments-and-licence) | Generated using E.U. Copernicus Marine Service Information: North-West European Shelf (NWS) [doi.org/10.48670/moi-00054](https://doi.org/10.48670/moi-00054), Iberia, Biscay and Ireland (IBI) [doi.org/10.48670/moi-00027](https://doi.org/10.48670/moi-00027), Mediterranean (MED) [doi.org/10.48670/mds-00359](https://doi.org/10.48670/mds-00359). Data modified by OhMyWind: harmonic analysis, only the tide is kept; in the Mediterranean the general current is computed too, forecast less tide. |
| Copernicus Marine, global models (via Open-Meteo) | [Copernicus Marine licence](https://marine.copernicus.eu/user-corner/service-commitments-and-licence) | Generated using E.U. Copernicus Marine Service Information: currents and sea level [doi.org/10.48670/moi-00016](https://doi.org/10.48670/moi-00016), waves [doi.org/10.48670/moi-00017](https://doi.org/10.48670/moi-00017) |
| REFMAR tide gauges (validation) | Free, source must be cited | REFMAR, [doi.org/10.17183/REFMAR#RONIM](https://doi.org/10.17183/REFMAR#RONIM) |
| Shoreline (route repair) | ODbL 1.0 | © OpenStreetMap contributors |
| OhMyWind code | AGPL-3.0-or-later, except the name and visual identity | [TRADEMARK.md](https://github.com/qdonnars/ohmywind/blob/main/TRADEMARK.md) |

</div>


Academic reference for MARC: Pineau-Guillou Lucia (2013). PREVIMER, Validation des atlas de composantes harmoniques de hauteurs et courants de marée. Ifremer report, 89 pp. [archimer.ifremer.fr/doc/00157/26801](http://archimer.ifremer.fr/doc/00157/26801/)

## Hosting

OhMyWind is open source and runs entirely on free platforms. It is made of three distinct parts:

- **The web app** [ohmywind.fr](https://ohmywind.fr) is a static site served by **Cloudflare Pages**, which hosts the public pages of an open source repository free of charge, with HTTPS and a custom domain included. The forecast tables are requested by your browser directly from Open-Meteo; passage estimates and tidal currents go through the API below.
- **The REST API** (`/api/v1/`) is the service the web app calls to estimate a passage, list the reference boats and read the tidal current atlases.
- **The MCP server** (`https://mcp.ohmywind.fr/mcp`) is the entry point for conversational assistants that support MCP (Model Context Protocol): it exposes the same calculations as tools the assistant calls to answer a request phrased in natural language.

The API and the MCP server are two doors into one service: they share the calculation engine and run in a single Docker container on **Hugging Face Spaces**, which provides a public Linux container free of charge, HTTPS, and a private Dataset for the pre-computed tidal current atlases, pulled when the image is built. Both are reachable under the `mcp.ohmywind.fr` domain, which a **Cloudflare** Worker relays to the Space: moving to another host would not change the address saved in MCP clients.

Keeping an open source marine weather planner alive, free and without an account, would be significantly more expensive without these infrastructures. Thanks to Cloudflare and to Hugging Face for making them available to everyone.

## Code and contributions

The OhMyWind code is entirely open source, under the AGPL-3.0-or-later licence: forking and redistribution remain free, and any modified instance exposed on a network must publish its sources. The code, the polars, the harmonic predictor and the routing cascade are in the GitHub repository. Contributions are welcome, in particular on polars for new archetypes and on extending the MARC coverage.

Two things are not covered by the AGPL licence: the name "OhMyWind", which is the subject of a trade mark registration at the INPI (the French industrial property office), and the visual identity (logo, icons), which remains protected by copyright. You are free to fork the project and republish it, under your own name and your own icons. The details are in the [trade mark policy](https://github.com/qdonnars/ohmywind/blob/main/TRADEMARK.md).
