// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { explore as frExplore } from "../fr/explore";

export const explore: Record<keyof typeof frExplore, string> = {
  // App
  "explore.emptyState.touch":
    "Tap the map for the forecast, press and hold to save a spot",
  "explore.emptyState.click":
    "Click the map for the forecast, right-click to save a spot",

  // Info button
  "explore.infoButton.title": "About",

  // Info panel
  "explore.infoPanel.title": "About OhMyWind",
  "explore.infoPanel.disclaimer.title":
    "A decision aid, not a navigation instrument.",
  "explore.infoPanel.disclaimer.body":
    "OhMyWind replaces neither the official marine weather bulletin, nor up-to-date charts, nor your own judgement as skipper. Models get it wrong sometimes: you remain responsible for your navigation.",
  "explore.infoPanel.project.title": "The project",
  "explore.infoPanel.project.body":
    "OhMyWind puts good marine weather within reach of sailors. The AROME, ICON, GFS and ECMWF models, along with wave, current and tide data, are public and free. This app brings them together in one readable view, with no account and no install.",
  "explore.infoPanel.project.link": "About the association Libramer",
  "explore.infoPanel.privacy.title": "Your data",
  "explore.infoPanel.privacy.body":
    "No tracking, no account, no file on you. Your spots and settings stay on your device; weather requests and route calculations go to the services listed in the privacy policy.",
  "explore.infoPanel.privacy.link": "Read the privacy policy",
  "explore.infoPanel.privacy.termsLink": "Read the terms of use",
  "explore.infoPanel.sources.title": "Data sources and methodology",
  "explore.infoPanel.sources.body":
    "Where the wind, wave, tide and current forecasts come from, how the planner combines them, and how it rates the complexity of a passage.",
  "explore.infoPanel.sources.link": "Read the full methodology",
  "explore.infoPanel.press.title": "In the press",
  "explore.infoPanel.press.body":
    "What the sailing press has written about the project, with a link to each article.",
  "explore.infoPanel.press.link": "See the press coverage",
  "explore.infoPanel.licence.title": "Licence and trade mark",
  "explore.infoPanel.licence.body":
    "The OhMyWind code is open source, under the <licence>AGPL-3.0 licence</licence>. You may fork it, modify it and redistribute it. If you expose a modified version over the network, you must publish its sources. The name “OhMyWind”, however, is the subject of a trade mark filing with the INPI, and the visual identity (logo, icons) remains protected by copyright: a fork is published under its own name and its own icons. Details in the <trademark>trade mark policy</trademark>.",
  "explore.infoPanel.support.title": "Support the project",
  "explore.infoPanel.support.body":
    "If you love this app as much as I do, know that dedicated servers will soon be needed to keep it running. I have no wish to put adverts in it. If you feel the same, your help is welcome.",
  "explore.infoPanel.support.cta": "Support on Ko-fi",
  "explore.infoPanel.credits.basemap":
    "Base maps: <osm>© OpenStreetMap contributors</osm> (data under the ODbL licence), tiles <ofm>OpenFreeMap</ofm> on the <omt>© OpenMapTiles</omt> schema. Sea marks (buoys, beacons, lighthouses, lights): <seamap>© OpenSeaMap contributors</seamap>, tiles under CC BY-SA on OpenStreetMap data. This layer is an aid to preparation, not a navigation document: it replaces neither the official SHOM charts nor the notices to mariners. Place search: <photon>Photon</photon> and Open-Meteo Geocoding, both on OpenStreetMap data.",
  "explore.infoPanel.credits.bathymetry":
    "Soundings under the waypoints: <emodnet>EMODnet Bathymetry</emodnet> (CC BY 4.0), referenced to chart datum as on a nautical chart. The grid is about 115 m: it answers “how much water on this leg” well, and it is blind to the isolated rock between two nodes. Not to be used for navigation.",

  // Metric pills
  "explore.pills.groupLabel": "Forecast metric",
  "explore.pills.wind": "Wind",
  "explore.pills.waves": "Waves",
  "explore.pills.tides": "Tides",
  "explore.pills.currents": "Currents",
  "explore.pills.onLand": "Inland point: no waves, current or tide",

  // Wind table
  "explore.windTable.empty": "No data available for this point.",
  "explore.windTable.fallbackTitle":
    "{description} (shown in place of {model}, which does not cover this point).",
  "explore.windTable.fallbackBadge": "fallback from {model}",
  "explore.windTable.unit": "knots",
  "explore.windTable.direction": "Direction",
  "explore.windTable.meanDirection": "Mean direction of the models, from {dir}°",
  "explore.windTable.spread": "Models disagree: {deg}° apart",
  "explore.timeline.now": "Now",

  // Wind cell
  "explore.windCell.aria.speed": "{speed} knots",
  "explore.windCell.aria.speedGusts": "{speed} knots, gusts {gusts}",
  "explore.windCell.aria.speedDirection": "{speed} knots, direction {direction}°",
  "explore.windCell.aria.speedGustsDirection":
    "{speed} knots, gusts {gusts}, direction {direction}°",

  // Marine table
  "explore.marineTable.row.hs": "Height",
  "explore.marineTable.row.direction": "Setting to",
  "explore.marineTable.row.waveFrom": "From",
  "explore.marineTable.row.period": "Period",
  "explore.marineTable.row.tide": "Tide",
  "explore.marineTable.row.current": "Speed",
  "explore.marineTable.aria.hs": "Hs {value} m",
  "explore.marineTable.aria.hsFrom": "Hs {value} m, from {dir}°",
  "explore.marineTable.aria.waveDirection": "Wave direction, from {dir}°",
  "explore.marineTable.aria.currentDirection": "Current setting towards {dir}°",
  "explore.marineTable.aria.wavePeriod": "Wave period {value} s",
  "explore.marineTable.aria.tide": "Tide {value} {unit}",
  "explore.marineTable.aria.tideRising": "Tide {value} {unit}, rising",
  "explore.marineTable.aria.tideFalling": "Tide {value} {unit}, falling",
  "explore.marineTable.aria.current": "Current {value} kn",

  // Caption under the currents table: the source and the one number that qualifies it
  // The one line of a currents warning; the sentences below are what it
  // unfolds into.
  "explore.marineTable.caveat.tidalGapPass": "Currents probably wrong here · {zone} · {size} grid",
  "explore.marineTable.caveat.tidalGapZone": "Currents probably wrong here · {size} grid",
  "explore.marineTable.caveat.unknownAt": "Current unknown here · {zone}",
  "explore.marineTable.unreachable.current": "Our tidal atlases are not answering. This is the global model's current, often too weak near the coast: try again in a minute.",
  "explore.marineTable.unreachable.tide": "Our tidal atlases are not answering. This is the global model's height, around mean sea level: try again in a minute.",
  "explore.marineTable.caveat.unknown": "Current unknown here",
  "explore.marineTable.caveat.method": "How the currents are computed",
  "explore.marineTable.caveat.underestimated": "Current underestimated here · {zone} · up to {kt} kt published",
  "explore.marineTable.tidalGap.pass": "Warning: the currents shown here are probably wrong. {zone} is a strong tidal-stream area and the calculation only has a {size} grid here, which cannot see it. We are working to extend our coverage, but not all the data is open.",
  "explore.marineTable.tidalGap.zone": "Warning: the currents shown here are probably wrong. The tidal stream exceeds 1.5 kt here and the calculation only has a {size} grid, which cannot see it. We are working to extend our coverage, but not all the data is open.",
  "explore.marineTable.underestimated": "{zone}: the published stream reaches {kt} kt at springs, and our source only sees about {percent}% of it here. The real stream is therefore stronger than the values shown. Check the sailing directions or local tidal stream tables.",
  "explore.marineTable.unknown.managed": "Current unknown here ({zone}): an engineering work sets the streams and the water level, not the tide, and none of our sources describes it. Rather than a wrong figure, we show nothing. Check with the operator of the work and the sailing directions.",
  "explore.marineTable.unknown.unresolved": "Current unknown here: {zone} is a strong-stream passage that the grid of our sources cannot see. Rather than a wrong figure, we show nothing. Check local tidal stream tables or the sailing directions.",
  "explore.marineTable.unknown.non_tidal": "Current unknown here ({zone}): the stream depends on something other than the tide (river flow, wind), which none of our sources describes. Rather than a wrong figure, we show nothing. Check the sailing directions.",
  "explore.marineTable.unknown.model_edge": "Current unknown here: the tidal model does not describe this water (a river beyond its domain, a basin, a lock), and none of our other sources sees it. Rather than a wrong figure, we show nothing. Check the sailing directions or local tidal tables.",
  "explore.marineTable.sources": "Sources",
  "explore.marineTable.currentSource.smoc":
    "Global model, 8 km grid: tide, circulation, wind and waves together, too coarse for the passes.",
  "explore.marineTable.currentSource.marc": "Tidal stream only, {res} grid: no wind, no general current.",
  "explore.marineTable.currentSource.shom": "Tidal stream only, computed (SHOM atlas), point {m} m away: no wind, no general current.",
  "explore.marineTable.currentSource.shomClose": "Tidal stream only, computed right here (SHOM atlas): no wind, no general current.",
  "explore.marineTable.currentSource.shomNoDistance":
    "Tidal stream only, computed at the nearest point (SHOM atlas): no wind, no general current.",

  // Tide curve
  "explore.tideChart.curve": "Tide curve",
  "explore.tideChart.datum.zh": "Heights above chart datum (ZH), not depths: add to the charted sounding.",
  "explore.tideChart.datum.msl": "Heights relative to mean sea level (MSL), not depths.",

  // Onboarding
  "explore.onboarding.title": "Plan a route?",
  "explore.onboarding.body":
    "To lay out a passage between two spots and estimate how long it takes, open the menu and choose Plan.",
  "explore.onboarding.dismiss": "Got it",

  // Spot search
  "explore.spotSearch.label": "Search for a place",
  "explore.spotSearch.placeholder": "Harbour, cape, channel or coordinates",
  "explore.spotSearch.results": "Search results",
  "explore.spotSearch.searching": "Searching...",
  "explore.spotSearch.failed": "Search unavailable. Check your connection.",
  "explore.spotSearch.empty": "No place found.",
  "explore.spotSearch.goToPosition": "Go to this position",
  "explore.spotSearch.mySpots": "My spots",
  "explore.spotSearch.clear": "Clear the search",

  // Spot dialogs
  "explore.spotDialogs.options": "Spot options",
  "explore.spotDialogs.rename": "Rename",
  "explore.spotDialogs.delete": "Delete",
  "explore.spotDialogs.renameTitle": "Rename spot",
  "explore.spotDialogs.createTitle": "New spot",
  "explore.spotDialogs.nameLabel": "Spot name",
  "explore.spotDialogs.create": "Create",

  // Locate button
  "explore.locate.label": "Centre on my position",
  "explore.locate.dismiss": "Dismiss this message",

  // Zoom buttons
  "explore.zoom.group": "Map zoom",
  "explore.zoom.in": "Zoom in",
  "explore.zoom.out": "Zoom out",

  // Geolocation
  "explore.geoloc.denied":
    "Location refused. Allow location access in your browser settings.",
  "explore.geoloc.unavailable":
    "Location unavailable. Check that location services are on for your device.",
  "explore.geoloc.timeout": "The position is taking too long to arrive. Try again.",

  // Place results
  "explore.places.saved": "Saved spot",
  "explore.places.distanceUnderOne": "less than 1 nm away",
  "explore.places.distance": "{value} nm away",

  // Coordinates typed into the search box
  "explore.coordinates.north": "N",
  "explore.coordinates.south": "S",
  "explore.coordinates.east": "E",
  "explore.coordinates.west": "W",

  // Place kinds returned by the geocoder
  "explore.geocoding.context": "{feature}, {admin}",
  "explore.geocoding.feature.fairway": "Fairway",
  "explore.geocoding.feature.strait": "Strait",
  "explore.geocoding.feature.cape": "Cape",
  "explore.geocoding.feature.bay": "Bay",
  "explore.geocoding.feature.reef": "Reef",
  "explore.geocoding.feature.shoal": "Shoal",
  "explore.geocoding.feature.peninsula": "Peninsula",
  "explore.geocoding.feature.beach": "Beach",
  "explore.geocoding.feature.island": "Island",
  "explore.geocoding.feature.islet": "Islet",
  "explore.geocoding.feature.archipelago": "Archipelago",

  // Modèles météo : la note sous le tableau du vent quand un modèle
  // affiché ne couvre pas le point et qu'un ignoré le remplace.
  "explore.windTable.coverageNote":
    "{model} does not cover this point: {fallback} replaces it (↳). To choose another model: {settings} › {view}.",
};
