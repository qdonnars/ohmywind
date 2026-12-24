# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Which published atlases the cascade serves, and where it must not.

The dataset ``Qdonnars/openwind-tidal-atlas`` is shared by the dev and prod
Spaces, so what it holds is not a decision: this module is. An atlas can be
built, published and still withheld here, which keeps the decision in a
reviewed diff and makes it reversible without touching the dataset.

Decided at the 2026-10-11 review of the tidal work (``docs/tidal-world/
README.md``, "Périmètre servi"):

- **NorKyst (Norway) and Copernicus Arctic (Iceland) are withheld.** Out of
  the mission (the French coast and its neighbours), and NorKyst replaces
  the total current with the tide alone where the tide explains 7 to 44 % of
  the variance: the bench against the regional model put it level with the
  global model at best (0.30 kt against 0.29 along the route). The Iceland
  atlas was 0.02 kt better than the global model; out of scope all the same.
  Outside every atlas the cascade answers Open-Meteo SMOC, and the passes
  there (Saltstraumen, Moskstraumen) fall to the unknown-current rule.
- **An open-sea atlas does not answer where the tide is weak**
  (``weak_tide_kt`` below): the general current, which only the global model
  holds, matters more there.
- **The Mediterranean atlas stays in the Mediterranean**: its model's
  domain reaches the Bay of Biscay, where the bench against observations
  measured it at 1.7 to 3.1 times the observed M2.
- **Gibraltar is cut out of the Copernicus IBI and MED atlases.** The atlas
  holds the tide alone and erases the Atlantic inflow: against the strait's
  radar over four months it points the wrong way 32 % of the time in strong
  current and gives 46 % of the peaks; the global model, which keeps the
  circulation, 5 % and 85 %.
- **MANGA is cut out of the Bristol Channel and the north coast of Cornwall
  and Devon.** The Channel model closes there: along that edge it holds 3 to
  25 % of the stream of its neighbours and a third to 85 % of their range
  (0.3 kt against 4.4 kt off Minehead, checked on 2026-12-22 against the
  Copernicus shelf model and MARC's own ATLNE, which agree with each other).
- **MANGA is cut out of the Dutch Scheldts**, where the same model ends too.
  In the Westerschelde it holds half of the stream of the Copernicus shelf
  model off Flushing, a third at Terneuzen, and turns against it at Hansweert;
  Rijkswaterstaat's stream atlas gives 1 to 2 m/s all along, as Copernicus
  does as far as Terneuzen. In the Oosterschelde it holds a quarter to a third. Its height is
  right up to Terneuzen (8 % under the gauge), then loses half of the range at
  Hansweert and two thirds at Bath: there the height goes too (2026-12-24).
- **The global model answers off the north coast of Cornwall**, where a radar
  measured every source over a summer and a winter month: it gives 88 % of the
  peaks, the Copernicus shelf model 74 %, ATLNE 60 %.
- **It answers off western Norway too**, for the same reason as at Gibraltar:
  the Norwegian coastal current is stronger than the tide. The Copernicus
  tide gave 22 % of the peaks the radar measured and the wrong way 40 % of the
  time in strong current, the global model 68 % and 16 %.

Every one of these choices is scored against measurements by
``scripts/score_currents.py``, with a rule written before the results: see
``docs/tidal-world/evaluation.md``. ``tests/currents/test_serving_policy.py``
fails when the policy and the published scores no longer agree.
"""

from __future__ import annotations

Box = tuple[float, float, float, float]  # (lat_min, lon_min, lat_max, lon_max)

# Where the tide is too weak to matter, the general current matters more,
# and only the global model holds it. An open-sea atlas (rank 0 basin or 1
# shelf: ATLNE, MANGA, BSH 926 m, the Copernicus atlases) answers only where
# its spring tidal current reaches ``WEAK_TIDE_KT``; below, the global model
# answers with the general current (tide and circulation together). Same
# threshold the Copernicus builders already applied when they dropped their
# weak cells (``--min-speed-kt 0.2``): ATLNE and MANGA kept every cell, so a
# 0.06 to 0.1 kt tide replaced the general current all over the open
# Atlantic and the deep Bay of Biscay. Coastal and pass atlases (rank 2 and
# 3: MARC 250 m, BSH 90 m) keep every cell: there the 8 km global model does
# not see the geometry, and a weak tide in a sheltered bay is information.
WEAK_TIDE_KT = 0.2
OPEN_SEA_MAX_RANK = 1

# Three atlases face the ocean or the Mediterranean, where the general current
# is as strong as the tide until the tide is fairly strong itself. Scored by
# strength of the tide against six radars (Basque coast, Galicia, Lisbon,
# Algarve, Malta, Trieste): under 1 kt the atlas points the wrong way two to
# four times as often in strong current as the global model, and gives half of
# its peaks. From 1 kt up the atlases win off Brittany. The shelf atlases (MANGA,
# Copernicus NWS, BSH 926 m) keep the low threshold: at the one current meter
# of the shelf (Oléron, 0.7 kt of tide) both are as good.
OCEAN_WEAK_TIDE_KT = 1.0
OCEAN_ATLASES: frozenset[str] = frozenset({"ATLNE", "CMEMS_IBI", "CMEMS_MED"})


def weak_tide_kt(atlas: str) -> float:
    """The spring tidal current under which open-sea atlas ``atlas`` does not answer."""
    return OCEAN_WEAK_TIDE_KT if atlas in OCEAN_ATLASES else WEAK_TIDE_KT


# Dead water in a coastal atlas (rank 2 and up, MARC 250 m, BSH 90 m): an M2
# current under 1 cm/s (0.02 kt) or an M2 height under 5 cm, on a coast where
# the tide runs in metres. The lattice holds such cells on its land fringe
# and wherever the model cut the water off from the tide: the Rance above its
# barrage, the Seine above Tancarville (a zero at Rouen, served with a high
# confidence). The cascade first looks for a living cell within three cells,
# and withholds the value when there is none. Not applied to open-sea atlases:
# a near-zero tide in the Baltic is physics, and the weak-tide rule already
# hands those waters to the global model.
COASTAL_MIN_RANK = 2
DEAD_CURRENT_M2_MS = 0.01
DEAD_HEIGHT_M2_M = 0.05

# A height cell that dries out holds a cut tide: the model's low waters stop
# at the seabed. Its heights are anomalies around its own mean, which the cut
# raises, so both the range and the level come out wrong (Les Sables: an M2
# of 0.56 m for 1.6 in the harbour; 440 m east of Saint-Malo's marina, a high
# water 5.4 m short). Three signs, set against the 176 French ports of the
# SHOM's reference levels (``port_levels``), where they bring the ports off by
# more than 20 % from 16 down to 3:
#
# - the tide is lopsided: M4 / M2 times the cosine of their relative phase
#   (2 g_M2 - g_M4) says how much both high and low waters are lifted. Up to
#   0.05 at every sound French port, 0.18 to 0.38 where the cell dries. True of
#   the fine atlases, all on French coasts; the tide of the southern North Sea
#   is lopsided by nature (0.06 to 0.25 at the Dutch gauges), so a coarser
#   atlas is judged against its strongest neighbour instead;
# - M2 is weaker than in the water around it;
# - the lowest predicted tide does not go as low as around it, the first thing
#   to go when only the spring low waters are cut.
#
# A basin whose tide is really damped (the Gulf of Morbihan) has none of the
# first sign and runs late on the water outside: a neighbour whose M2 phase is
# too far is another tide, not a sounder reading of this one.
HEIGHT_MAX_SKEW = 0.06
HEIGHT_MIN_M2_RATIO = 0.90
HEIGHT_MIN_LOW_RATIO = 0.98
HEIGHT_MAX_PHASE_GAP_DEG = 12.0
HEIGHT_RADIUS_M = 2000.0
# Where the nearest cell of a fine atlas dries and nothing within that radius
# has the tide of the open water (the Fier d'Ars, the Trieux at Lézardrieux),
# a sound cell this far answers: the high water of a drying bay is the one of
# the water that fills it.
HEIGHT_FAR_RADIUS_M = 5000.0
# Last check, against the port itself: a cell this far from the published
# range of a port at its doorstep describes other water (Rochefort and the
# Loire above Donges in the coarse atlases, Étel behind its bar).
HEIGHT_MAX_PORT_GAP = 0.20
HEIGHT_PORT_RADIUS_M = 1000.0
HEIGHT_PORT_RADIUS_COARSE_M = 3000.0

WITHHELD_ATLASES: frozenset[str] = frozenset(
    {
        "NORKYST_SKAGERRAK",
        "NORKYST_ROGALAND",
        "NORKYST_VESTLAND",
        "NORKYST_TRONDELAG",
        "NORKYST_HELGELAND",
        "NORKYST_LOFOTEN",
        "NORKYST_TROMS",
        "NORKYST_FINNMARK",
        "CMEMS_ARC_ICELAND",
    }
)

# A cell of an atlas on its native grid at this resolution or finer proves
# water to the land mask (``land_mask.load_land_mask``): the Natural Earth
# shoreline ends at Övelgönne, the BSH 90 m model of the Elbe runs to
# Hamburg. Coarser native grids (Copernicus 1.5 to 4 km, BSH 926 m) draw a
# coast of their own a cell wide, and the regridded MARC lattices extrapolate
# inland: neither may overrule the shoreline.
WATER_EVIDENCE_MAX_RESOLUTION_M = 250

# The strait from Cape Trafalgar and Cape Spartel to the Alboran Sea, where the
# inflow the tidal atlases cannot hold is strongest. East of Gibraltar the jet
# goes on: between 5.2 and 5.0 W the Copernicus tide gave 19 % of the measured
# peaks and the wrong way 44 % of the time, the global model 70 % and 18 %. The
# radar sees no further west than 5.85 W; the box runs to 6.50 W all the same,
# where the same inflow adds up to a knot the tide alone does not have.
GIBRALTAR: Box = (35.70, -6.50, 36.25, -5.00)

# The Atlantic part of the Mediterranean model's domain (it reaches the Bay
# of Biscay and the Iberian and Moroccan coasts as a boundary buffer). The
# 2026-10-11 bench against observations caught the MED atlas answering in
# the Bay of Biscay (52 radar cells and the Cabo Peñas buoy) with 1.7 to 3.1
# times the measured M2 (docs/tidal-world/bench-observations.md). North of
# 42.5 N the Mediterranean starts east of 3 E, south of it east of the
# Gibraltar box: two boxes keep the atlas in its own sea.
ATLANTIC_NORTH: Box = (42.5, -20.0, 48.0, 0.5)
ATLANTIC_SOUTH: Box = (30.0, -20.0, 42.5, -5.95)

# Three boxes that follow the land bridge of Cornwall and Devon, so the south
# coast (Penzance, Falmouth, Plymouth, Lyme Bay), where MANGA is sound, keeps
# it: the channel itself, then the north coast west and east of Perranporth.
BRISTOL_CHANNEL: Box = (50.85, -7.5, 52.5, -2.0)
CORNWALL_NORTH_WEST: Box = (50.17, -7.5, 50.85, -5.10)
CORNWALL_NORTH_EAST: Box = (50.42, -5.10, 50.85, -4.45)

# The two Scheldts. Off Flushing the box starts where MANGA leaves its usual 80
# to 90 % of the Copernicus stream; in the Oosterschelde, behind the barrier.
# The third box holds the head of both, where the height is wrong as well: at
# the gauges, 1.0 m of M2 for 2.0 at Hansweert, 0.7 for 2.0 at Bath, 0 to 0.3
# for 1.5 at the eastern end of the Oosterschelde.
WESTERSCHELDE: Box = (51.20, 3.30, 51.47, 3.97)
OOSTERSCHELDE: Box = (51.47, 3.73, 51.69, 3.97)
SCHELDT_HEAD: Box = (51.20, 3.97, 51.69, 4.40)

# The water the WHub radar measured, from St Ives to Hartland Point: the global
# model answers for the current. ATLNE keeps the height there, which is right.
CORNWALL_RADAR: Box = (50.17, -6.20, 51.02, -5.08)

# Western Norway, from the Utsira High to Stad. The radar measured the water
# from 59.38 to 61.89 N and from 1.0 to 4.6 E; in every band of longitude and in
# both months the global model did better. The box runs on to the shore and to
# the northern edge of the atlas (62.74 N): the same coastal current flows
# there, unmeasured. South of it (Jaeren) nothing was measured either, and the
# atlas stays.
NORWAY_WEST: Box = (59.35, 1.00, 63.00, 7.00)

# Stable ids, translated by the clients.
BOX_NAMES: dict[Box, str] = {
    GIBRALTAR: "gibraltar",
    CORNWALL_RADAR: "cornwall",
    NORWAY_WEST: "norway",
    ATLANTIC_NORTH: "atlantic",
    ATLANTIC_SOUTH: "atlantic",
    BRISTOL_CHANNEL: "bristol",
    CORNWALL_NORTH_WEST: "bristol",
    CORNWALL_NORTH_EAST: "bristol",
    WESTERSCHELDE: "scheldt",
    OOSTERSCHELDE: "scheldt",
    SCHELDT_HEAD: "scheldt",
}

EXCLUDED_BOXES: dict[str, tuple[Box, ...]] = {
    "CMEMS_IBI": (GIBRALTAR,),
    "CMEMS_MED": (GIBRALTAR, ATLANTIC_NORTH, ATLANTIC_SOUTH),
    "MANGA": (
        BRISTOL_CHANNEL,
        CORNWALL_NORTH_WEST,
        CORNWALL_NORTH_EAST,
        WESTERSCHELDE,
        OOSTERSCHELDE,
        SCHELDT_HEAD,
    ),
    "ATLNE": (CORNWALL_RADAR,),
    "CMEMS_NWS": (CORNWALL_RADAR, NORWAY_WEST),
}

# Boxes where only the current of the atlas is set aside: its tide height is
# right, and stays. In the others the whole tide is wrong.
CURRENT_ONLY_BOXES: frozenset[Box] = frozenset(
    {GIBRALTAR, CORNWALL_RADAR, NORWAY_WEST, WESTERSCHELDE, OOSTERSCHELDE}
)
