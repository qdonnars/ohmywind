// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/** The planner's side panel: the form, the results, the windows table, the
    leg list and the card under an open leg. */
export const panel = {
  // ── PlanForm ───────────────────────────────────────────────────────────────
  "panel.form.calculate": "Calculer le passage",
  "panel.form.waypointsNeeded": "{count}/2 waypoints",

  // ── PlanHeaderRow ──────────────────────────────────────────────────────────
  "panel.header.newPlan": "Nouveau plan",

  // ── parts ──────────────────────────────────────────────────────────────────
  "panel.parts.recompute": "Recalculer",

  // ── ArchetypeSelector / boatLabel ──────────────────────────────────────────
  "panel.boat.custom": "Perso",
  "panel.boat.polarFallback": "polaire",
  "panel.boat.detailImported": "{name} · importée",
  "panel.boat.detailAdjusted": "{base} · ajustée",
  "panel.boat.customActiveTitle": "Polaire personnalisée active ({detail})",
  "panel.boat.changeTitle": "Changer le type de bateau",
  "panel.boat.edit": "éditer",
  "panel.boat.reset": "réinitialiser",
  "panel.boat.type.monohull": "monocoque",
  "panel.boat.type.catamaran": "catamaran",
  "panel.boat.recapImported": "{name} (importée)",
  "panel.boat.recapAdjusted": "{base} (ajustée)",

  // ── DepartureSlider (shared with DepartureRangeSlider) ─────────────────────
  "panel.departure.arrival": "Arrivée",
  "panel.departure.departure": "Départ",
  "panel.departure.ariaArrival": "Heure d'arrivée souhaitée",
  "panel.departure.ariaDeparture": "Date de départ",
  "panel.departure.slider": "Slider",
  "panel.departure.adjust": "Ajuster",
  "panel.departure.daysAgo.one": "Il y a {count} jour",
  "panel.departure.daysAgo.other": "Il y a {count} jours",
  "panel.departure.yesterday": "Hier",
  "panel.departure.today": "Aujourd'hui",
  "panel.departure.tomorrow": "Demain",
  "panel.departure.inDays.one": "Dans {count} jour",
  "panel.departure.inDays.other": "Dans {count} jours",
  "panel.departure.dayPlus": "J+{count}",
  "panel.departure.now": "Maintenant",
  "panel.departure.plusOneWeek": "+1 sem.",
  "panel.departure.plusTwoWeeks": "+2 sem.",

  // ── SingleResults ──────────────────────────────────────────────────────────
  "panel.results.departed": "Départ passé. Voici votre plan tel qu'il a été calculé.",
  "panel.results.recapDeparture": "Départ : {day} · {time}",
  "panel.results.recapArrival": "Arrivée : {day} · {time}",
  "panel.results.stale":
    "Itinéraire modifié. Recalculez pour mettre à jour les détails.",
  "panel.results.forecastUpdated": "Prévisions du {when}",
  "panel.results.decisionAid":
    "Aide à la décision : lisez le bulletin officiel et vos cartes avant de partir.",

  // ── LinkSettingsRow ───────────────────────────────────────────────────────
  // What a /plan link imposes on its plan (#534), over the saved settings.
  "panel.link.lead": "Réglages du lien",
  "panel.link.motor":
    "moteur à {speed} kn quand la voile fait moins de {threshold} kn",
  "panel.link.efficiency": "coefficient de performance {percent} %",
  "panel.link.avoidNight": "nuit à éviter",
  "panel.link.nightOk": "nuit acceptée",
  "panel.link.useMine": "Revenir à mes réglages",
  // ── RouteRepairRow ────────────────────────────────────────────────────────
  // The server repaired a route that crossed land; the changes themselves are
  // the plan.notice.route.* entries.
  "panel.routeRepair.lead": "Route ajustée pour rester en mer",
  "panel.routeRepair.check":
    "Ce tracé automatique évite la terre, rien de plus : il ne voit ni les roches ni les hauts-fonds. Étudiez la route sur la carte avant de vous fier aux horaires.",
  "panel.routeRepair.revert": "Revenir à mon tracé",

  // ── LegList / aggregateLegs ────────────────────────────────────────────────
  "panel.legs.colLeg": "Tronçon",
  "panel.legs.durationMinutes": "{minutes} mn",
  "panel.legs.durationHours": "{hours} h",
  "panel.legs.colDuration": "Durée",
  "panel.legs.colPointOfSail": "Allure",
  "panel.legs.colWind": "Vent",
  "panel.legs.colSea": "Mer",
  "panel.legs.pointOfSail.upwindTacking": "Près (louvoyage)",
  "panel.legs.pointOfSail.upwind": "Près",
  "panel.legs.pointOfSail.beamReach": "Travers",
  "panel.legs.pointOfSail.broadReach": "Largue",
  "panel.legs.pointOfSail.run": "Arrière",
  "panel.legs.pointOfSail.motor": "Moteur",
  "panel.legs.overpowered": "Courant plus fort que le bateau",
  "panel.legs.seaFlag.windAgainstCurrent": "Vent contre courant",
  "panel.legs.seaFlag.heavySea": "Mer forte",
  "panel.legs.seaFlag.veryHeavySea": "Mer très forte",
  "panel.legs.seaFlag.chop": "Clapot",
  "panel.legs.seaFlag.followingChop": "Clapot suiveur",
  "panel.legs.seaFlag.roughSea": "Mer formée",
  // What an orange wind figure stands for, said to a screen reader.
  "panel.legs.windFlag": "Vent soutenu",
  // The alerts that keep a chip under a leg: the flag and the one number
  // the row does not show.
  "panel.legs.alert.chop": "{flag} · période {period} s",
  "panel.legs.alert.current": "{flag} · {speed} kn",

  // ── LegDetailCard / LegExpanded ────────────────────────────────────────────
  "panel.legDetail.rowWind": "Vent",
  "panel.legDetail.rowSea": "Mer",
  "panel.legDetail.rowCurrent": "Courant",
  "panel.legDetail.rowRoute": "Route",
  "panel.legDetail.routeHint": "Direction de la route tracée sur la carte, sans courant ni dérive : ce n'est pas un cap à barrer.",
  "panel.legDetail.rowSpeed": "Vitesse",
  "panel.legDetail.seaNotObserved": "non observée",
  "panel.legDetail.speedUnit": "kn abs.",
  "panel.legDetail.compassAria": "Vent, vagues et courant autour du bateau, Nord en haut",
  "panel.legDetail.routeValue": "{deg}° · {sail}",
  "panel.legDetail.currentFair": "{speed} kn portant",
  "panel.legDetail.currentFoul": "{speed} kn contraire",
  "panel.legDetail.currentAcross": "{speed} kn de travers",
  "panel.legDetail.currentPlain": "{speed} kn",
  "panel.legDetail.currentPeak": "{current}, jusqu'à {peak} kn",
  "panel.legDetail.currentUnknown": "inconnu",
  "panel.legDetail.buildUpPolar": "{value} polaire",
  "panel.legDetail.buildUpSea": "{value} mer",
  "panel.legDetail.buildUpCurrent": "{value} courant",
  "panel.legDetail.buildUpMotor": "{value} moteur",
  "panel.legDetail.noteMotorOnStep": "au moteur sur ce pas",
  "panel.legDetail.noteAverage.one": "moyenne de {count} pas",
  "panel.legDetail.noteAverage.other": "moyenne de {count} pas",

  // ── ReadyStep, CompareDoor, CompareScreen, WindowChips, ReturnBanner ──
  "panel.ready.adjust": "Régler le départ ou le bateau",
  "panel.door.title": "Comparer ce trajet",
  "panel.compare.back": "Plan",
  "panel.compare.backAria": "Revenir au plan",
  "panel.compare.slots.one": "{count} créneau",
  "panel.compare.slots.other": "{count} créneaux",
  "panel.compare.tracks.one": "{count} option",
  "panel.compare.tracks.other": "{count} options",
  "panel.compare.sort.label": "Trier",
  "panel.compare.sort.departure": "Départ",
  "panel.compare.sort.order": "Ordre",
  "panel.compare.sort.duration": "Durée",
  "panel.compare.sort.sea": "Mer",
  "panel.compare.row.open": "Ouvrir ce créneau dans le plan",
  "panel.compare.row.alerts.one": "{count} alerte",
  "panel.compare.row.alerts.other": "{count} alertes",
  "panel.compare.row.wind": "vent {range} kn",
  "panel.compare.row.sea": "mer {range} m",
  "panel.compare.row.motor": "moteur {pct} %",
  "panel.compare.row.aria": "Départ {departure}, arrivée {arrival}, durée {duration}",
  "panel.compare.col.departure": "Départ",
  "panel.compare.col.arrival": "Arrivée",
  "panel.compare.col.duration": "Durée",
  "panel.compare.col.sail": "Allure",
  "panel.compare.col.wind": "Vent",
  "panel.compare.col.sea": "Mer",
  "panel.compare.col.option": "Option",
  "panel.compare.col.distance": "Dist.",
  "panel.compare.col.seaMax": "Mer max",
  "panel.compare.sailUpwind": "Près",
  "panel.compare.sailBeamReach": "Travers",
  "panel.compare.sailBroadReach": "Largue",
  "panel.compare.sailDownwind": "Portant",
  "panel.compare.stale": "Itinéraire modifié. Recalculez pour comparer les créneaux du nouveau trajet.",
  "panel.compare.empty": "Aucun créneau à comparer pour l'instant. Réglez la fenêtre puis appliquez.",
  "panel.compare.frozen.departure": "Départ figé",
  "panel.compare.frozen.edit": "Modifier",
  "panel.compare.tracksEmpty": "Aucune variante pour l'instant. Tracez-en une pour la comparer à l'itinéraire du plan.",
  "panel.compare.tracksDraw": "Tracer une variante",
  "panel.window.title": "Fenêtre de départ",
  "panel.window.from": "Du",
  "panel.window.to": "Au",
  "panel.window.lead": "Les prochaines",
  "panel.window.spanHours": "{count} h",
  "panel.window.spanDays": "{count} j",
  "panel.window.apply": "Appliquer",
  "panel.return.slots": "Comparaison · {slots}",
  "panel.return.tracks": "Comparaison · {tracks}",
  "panel.return.back": "Revenir à la comparaison",
  "panel.return.keep": "Garder",

  // ── TrackList, DeparturePanel ──
  "panel.tracks.option": "Option {n}",
  "panel.tracks.planSub": "itinéraire du plan",
  "panel.tracks.drawnAt": "variante tracée à {time}",
  "panel.tracks.max": "Trois options au plus.",
  "panel.tracks.drawing.title": "Option {n} · itinéraire en cours",
  "panel.tracks.drawing.points.one": "{count} point posé",
  "panel.tracks.drawing.points.other": "{count} points posés",
  "panel.tracks.drawing.hint.touch": "Touchez la carte pour poser un point entre le départ et l'arrivée du plan.",
  "panel.tracks.drawing.hint.click": "Cliquez sur la carte pour poser un point entre le départ et l'arrivée du plan.",
  "panel.tracks.drawing.finish": "Terminer et comparer",
  "panel.tracks.row.computing": "calcul en cours…",
  "panel.tracks.row.notComputed": "non calculé",
  "panel.tracks.stale": "Départ ou bateau modifié. Recalculez pour comparer les itinéraires.",
  "panel.tracks.departure.title": "Départ, commun à tous les itinéraires",
  "panel.tracks.departure.note": "Changer ce départ recalcule tous les itinéraires. Pour tester plusieurs heures sur un seul itinéraire, revenez au plan et choisissez « D'autres départs ».",
  "panel.tracks.departure.recompute.one": "Recalcul de {count} itinéraire",
  "panel.tracks.departure.recompute.other": "Recalcul de {count} itinéraires",

  // ── two doors, track selection, folded alerts ──
  "panel.door.slots": "D'autres départs",
  "panel.door.tracks": "Un autre itinéraire",
  "panel.tracks.row.select": "Choisir l'option {n} pour le plan",
  "panel.tracks.row.remove": "Supprimer l'option {n}",
  "panel.tracks.row.inPlan": "dans le plan",
  "panel.tracks.row.removeShort": "Supprimer",
  "panel.tracks.row.moreAlerts.one": "+{count} alerte",
  "panel.tracks.row.moreAlerts.other": "+{count} alertes",
  "panel.tracks.row.aria": "{option}, arrivée {arrival}, durée {duration}, {distance} nm, mer max {sea} m",
  "panel.results.alertsToggle": "Alertes du passage",
  "panel.results.alertKind.wind": "vent",
  "panel.results.alertKind.sea": "mer",
  "panel.results.alertKind.current": "courant",
  "panel.results.alertKind.night": "nuit",
  "panel.results.alertKind.other": "autre",
  // The ends of the passage at night, when the reader avoids it.
  "panel.results.night.departure.sunrise": "Départ de nuit : lever du soleil à {time}",
  "panel.results.night.departure.sunset": "Départ de nuit : coucher du soleil à {time}",
  "panel.results.night.departure.noSun": "Départ de nuit : le soleil ne se lève pas ce jour-là",
  "panel.results.night.arrival.sunrise": "Arrivée de nuit : lever du soleil à {time}",
  "panel.results.night.arrival.sunset": "Arrivée de nuit : coucher du soleil à {time}",
  "panel.results.night.arrival.noSun": "Arrivée de nuit : le soleil ne se lève pas ce jour-là",

  // ── WaterLevel ────────────────────────────────────────────────────────────
  // The height of water under a clock. `chart`: above chart datum; `mean`:
  // around the mean level, no height to add to a sounding.
  "panel.water.atDeparture": "au départ :",
  "panel.water.unknown": "hauteur d'eau inconnue",
  "panel.water.chart.rising": "hauteur d'eau {height}\u00a0m, montante",
  "panel.water.chart.falling": "hauteur d'eau {height}\u00a0m, descendante",
  "panel.water.mean.above.rising": "eau à {height}\u00a0m au-dessus du niveau moyen, montante",
  "panel.water.mean.above.falling": "eau à {height}\u00a0m au-dessus du niveau moyen, descendante",
  "panel.water.mean.below.rising": "eau à {height}\u00a0m sous le niveau moyen, montante",
  "panel.water.mean.below.falling": "eau à {height}\u00a0m sous le niveau moyen, descendante",

  "panel.window.every": "Toutes les",
  "panel.window.adjustDates": "Ajuster les dates",
} as const;
