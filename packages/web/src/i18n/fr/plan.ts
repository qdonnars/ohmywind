// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * Le coeur du planificateur `/plan` : la page, ses etats, la carte, le
 * selecteur de mode, la bande des pas, la lecture de l'URL et les erreurs de
 * l'API passage. Le panneau lui-meme (`plan/sidebar/`) porte ses cles dans
 * `panel`.
 */
export const plan = {
  // ── PlanPage ──────────────────────────────────────────────────────────────
  "plan.page.urlError.title": "URL invalide",
  "plan.page.urlError.back": "← Explorer la météo",
  "plan.page.hint.placeStart.click": "Cliquez pour placer le départ",
  "plan.page.hint.placeStart.touch": "Touchez pour placer le départ",
  "plan.page.hint.drawRoute.click": "Cliquez pour tracer votre route",
  "plan.page.hint.drawRoute.touch": "Touchez pour tracer votre route",
  "plan.panel.resize": "Redimensionner le panneau",

  // ── Totaux : bloc du panneau et bandeau mobile ────────────────────────────
  "plan.hero.distance": "Distance",
  "plan.hero.duration": "Durée",
  "plan.hero.arrival": "Arrivée",

  // ── Barre des segments, sous les totaux ───────────────────────────────────
  "plan.segmentBar.groupLabel": "Pas du passage, un clic ouvre le pas",
  "plan.segmentBar.progressLabel": "Distribution du vent par segment",
  "plan.segmentBar.stepLabel":
    "Tronçon {from}→{to}, pas {index} sur {total}, {start} → {end}, {tws} kn",
  "plan.segmentBar.timeLabel": "{start} → {end}, {tws} kn",

  // ── Etats du panneau ──────────────────────────────────────────────────────
  "plan.states.empty.title": "Tracez votre trajet",
  "plan.states.empty.body.click":
    "Cliquez sur la carte pour placer un départ et une arrivée. Vous pourrez ensuite calculer le passage, puis comparer d'autres départs ou d'autres itinéraires.",
  "plan.states.empty.body.touch":
    "Touchez la carte pour placer un départ et une arrivée. Vous pourrez ensuite calculer le passage, puis comparer d'autres départs ou d'autres itinéraires.",
  "plan.states.error.title": "Erreur",
  "plan.states.computing.title": "Calcul en cours",
  "plan.states.computing.slow":
    "C'est plus long que d'habitude. Le serveur se réveille peut-être, ce qui prend une à deux minutes, ou votre connexion est lente.",
  "plan.states.waking.title": "Le serveur météo se réveille",
  "plan.states.waking.body":
    "Il était en veille : le calcul repart tout seul dans {seconds} s (essai {attempt} sur {max}).",
  "plan.states.waking.retryNow": "Réessayer maintenant",
  "plan.recap.edit": "Modifier",

  // ── Selecteur de mode et ancrage horaire ──────────────────────────────────
  "plan.timeAnchor.tablist": "Ancrage horaire",
  "plan.timeAnchor.departure.title": "Définir le départ",
  "plan.timeAnchor.departure.sub": "Comprendre le temps de trajet",
  "plan.timeAnchor.arrival.title": "Définir l'arrivée",
  "plan.timeAnchor.arrival.sub": "Quand partir au plus tard ?",

  // ── Bande des pas d'un tronçon ────────────────────────────────────────────
  "plan.steps.stepLabel": "Pas {index} sur {total}, {time}",
  "plan.steps.wholeLeg": "Tout le tronçon",
  "plan.steps.all": "Tout",
  "plan.steps.table.label": "Pas du tronçon, heure par heure",
  "plan.steps.prev": "Pas précédent",
  "plan.steps.next": "Pas suivant",
  "plan.steps.more": "Voir les pas suivants",
  "plan.steps.swipeHint": "Glissez vers la gauche pour voir chaque pas",
  "plan.steps.carousel": "carrousel",
  "plan.steps.carouselLabel": "Détail du tronçon, pas par pas",

  // ── Carte ─────────────────────────────────────────────────────────────────
  "plan.map.waypoint.remove": "Supprimer ce point",
  "plan.map.waypoint.removed": "Point {n} retiré",
  "plan.map.waypoint.undo": "Annuler",
  "plan.map.windScale": "Échelle du vent du tracé, en nœuds : {bounds}",

  // ── Actions du plan sur la carte (téléphone) ──────────────────────────────
  "plan.actions.compare": "Comparer",
  "plan.actions.newRoute": "Nouvel itinéraire",
  "plan.actions.slotsSub": "Même tracé, d'autres heures",
  "plan.actions.tracksSub": "Même heure, un autre tracé",
  "plan.stale.title": "La route a changé",
  "plan.stale.body": "Durées et conditions à mettre à jour.",
  "plan.results.refresh": "Actualiser",
  "plan.toast.routeCleared": "Tracé effacé",
  "plan.toast.routeRestored": "Tracé rétabli",
  // ── Un autre itinéraire (téléphone) ───────────────────────────────────────
  "plan.tracks.intro": "Touchez une option pour la voir sur la carte, puis <b>retenez celle qui vous convient</b>.",
  "plan.tracks.pending": "sélectionnée",
  "plan.tracks.vsPlan": "Par rapport au plan :",
  "plan.tracks.earlier": "{time} plus tôt",
  "plan.tracks.later": "{time} plus tard",
  "plan.tracks.back": "Retour au plan",
  "plan.tracks.retain": "Retenir l'option {n}",
  "plan.tracks.retainNamed": "Retenir «\u00a0{name}\u00a0»",
  "plan.toast.optionKept": "Option {n} retenue",
  "plan.toast.namedOptionKept": "Itinéraire retenu : {name}",
  "plan.toast.optionRestored": "Itinéraire précédent rétabli",
  // ── D'autres départs (téléphone) ──────────────────────────────────────────
  "plan.departures.frozenRoute": "Itinéraire figé",
  "plan.departures.legs.one": "{count} tronçon",
  "plan.departures.legs.other": "{count} tronçons",
  "plan.departures.pending": "sélectionné",
  "plan.departures.shorter": "{time} de moins",
  "plan.departures.longer": "{time} de plus",
  "plan.departures.retain": "Retenir {time}",
  "plan.toast.departureKept": "Départ {time} retenu",
  "plan.toast.departureRestored": "Départ précédent rétabli",

  // ── Validation de la fenêtre de comparaison ───────────────────────────────
  "plan.sweep.errors.missingWindow": "Renseignez une fenêtre de départ.",
  "plan.sweep.errors.invalidDates": "Dates invalides.",
  "plan.sweep.errors.latestBeforeEarliest":
    "Le « plus tard » doit être après le « plus tôt ».",
  "plan.sweep.errors.beyondHorizon":
    "La météo n'est fiable que sur {days} jours. Choisissez une date plus tôt.",
  "plan.sweep.errors.tooManyWindows":
    "Trop de créneaux à comparer ({windows}). Réduisez la fenêtre ou augmentez le pas.",

  // ── Lecture de l'URL ──────────────────────────────────────────────────────
  "plan.url.errors.tooFewWaypoints": "Au moins 2 waypoints requis",
  "plan.url.errors.invalidWaypoint": 'waypoint invalide: "{value}"',
  "plan.url.errors.latitudeOutOfRange": "latitude hors plage: {value}",
  "plan.url.errors.longitudeOutOfRange": "longitude hors plage: {value}",
  "plan.url.errors.invalidWaypoints": "Waypoints invalides: {detail}",

  // ── Erreurs de l'API passage ──────────────────────────────────────────────
  "plan.api.errors.retryDelay.vague": "Patientez quelques minutes avant de relancer.",
  "plan.api.errors.retryDelay.seconds.one": "Patientez {count} seconde avant de relancer.",
  "plan.api.errors.retryDelay.seconds.other": "Patientez {count} secondes avant de relancer.",
  "plan.api.errors.retryDelay.minutes.one": "Patientez {count} minute avant de relancer.",
  "plan.api.errors.retryDelay.minutes.other": "Patientez {count} minutes avant de relancer.",
  "plan.api.errors.serverStatus": "Erreur serveur {status}",
  "plan.api.errors.forecastHorizon":
    "Le service météo n'a pas pu couvrir cette période. Choisissez une date plus proche (jusqu'à environ 10 jours selon le modèle). Pour préserver votre planification, ne rechargez pas la page tant que vous n'avez pas ajusté la date.",
  "plan.api.errors.noModelCovered":
    "Aucun modèle météo ne fournit de vent sur une partie de cette route, qui sort sans doute de leur zone de couverture. Vérifiez la position des waypoints, puis relancez le calcul.",
  "plan.api.errors.tooFewWaypoints":
    "Placez au moins 2 waypoints sur la carte pour calculer une route.",
  "plan.api.errors.waypointOutOfRange":
    "Un waypoint est hors des coordonnées valides. Replacez-le sur la carte.",
  "plan.api.errors.tooManyWaypoints":
    "Trop de waypoints sur cette route. Retirez-en quelques-uns pour la simplifier.",
  "plan.api.errors.routeTooLong":
    "Cette route est trop longue pour être planifiée d'un seul tenant. Découpez le voyage en plusieurs étapes et planifiez-les une par une.",
  "plan.api.errors.rateLimited": "Trop de calculs lancés coup sur coup. {delay}",
  "plan.api.errors.unknownArchetype":
    "Type de bateau inconnu. Sélectionnez un archétype dans la liste.",
  "plan.api.errors.invalidDatetime": "Date invalide. Vérifiez le format des champs date.",
  "plan.api.errors.naiveDatetime": "L'heure d'arrivée doit inclure le fuseau horaire.",
  "plan.api.errors.sweepTooLarge":
    "Trop de créneaux à comparer. Réduisez la fenêtre ou augmentez le pas d'échantillonnage.",
  "plan.api.errors.upstreamTimeout":
    "Le service météo a mis trop de temps à répondre. Réessayez dans quelques instants.",
  "plan.api.errors.upstreamRateLimited":
    "Le service météo limite temporairement nos requêtes. Ce n'est pas lié à votre usage, réessayez dans quelques minutes.",
  "plan.api.errors.upstreamUnavailable":
    "Le serveur est momentanément injoignable, il redémarre peut-être. {delay}",
  "plan.api.errors.bodyTooLarge":
    "La route est trop détaillée pour être envoyée. Retirez quelques waypoints ou raccourcissez la période.",
  "plan.api.errors.invalidForecastCache":
    "Les données météo préparées par le navigateur ont été refusées. Réessayez : le calcul repartira des données du serveur.",
  "plan.api.errors.serverUnavailable":
    "Le serveur météo est indisponible. Réessayez dans quelques instants.",
  "plan.api.errors.networkUnreachable":
    "Impossible de joindre le serveur. Vérifiez votre connexion puis réessayez.",
  "plan.api.errors.invalidResponse":
    "Le serveur a renvoyé une réponse inattendue. Réessayez dans quelques instants.",
  // The passage engine's warnings, by the code the server sends with each
  // one (see plan/notices.ts). Word for word the sentences the server itself
  // writes in French, so a French reader sees no change; the values are the
  // server's, already formatted.
  "plan.notice.passage.long_route":
    "trajet long ({route_nm} nm) : {points} points météo échantillonnés (~{spacing_nm} nm entre points) au lieu de {requested_nm} nm pour limiter les requêtes API.",
  "plan.notice.passage.light_wind":
    "vent faible : vitesse mini {min_speed_kn} kn, passage très lent",
  "plan.notice.passage.outdated_forecast":
    "le service météo ne répond pas : ce calcul utilise la dernière prévision reçue, à {time} UTC. Refaites-le un peu plus tard pour en avoir une plus récente.",
  "plan.notice.passage.stale_wind":
    "la prévision de vent utilisée s'arrête avant la fin de cette route : sur {nm} nm, le calcul garde ses dernières heures, vieilles de {gap_h} h au plus. La durée et la difficulté y sont approximatives. Refaites le calcul plus près du départ.",
  "plan.notice.passage.model_fallback":
    "modèle {model} sans données sur {fallback_count}/{total} points (probable hors zone de couverture) ; fallback automatique sur {others}",
  "plan.notice.currents.tide_only":
    "courant général et dérive des vagues indisponibles sur {nm} nm : seule la marée y est comptée, l'heure d'arrivée est un peu moins sûre. Refaites le calcul plus tard.",
  "plan.notice.currents.underestimated": "courant plus fort qu'annoncé ({zones}) : il y atteint {spring_range} kn en vives-eaux, et nos sources en voient bien moins. L'heure d'arrivée est calculée avec leur valeur, trop faible. Consultez les instructions nautiques ou les tables locales.",
  "plan.notice.currents.unknown": "courant inconnu ({zones}) : aucune de nos sources n'y décrit le courant réel, l'heure d'arrivée y est calculée sans courant. Consultez les instructions nautiques ou les tables locales.",
  "plan.notice.currents.unknown_water": "courant inconnu sur {count} tronçon(s) : le modèle de marée ne décrit pas cette eau (rivière en amont de son domaine, bassin, écluse), l'heure d'arrivée y est calculée sans courant. Consultez les instructions nautiques ou les tables locales.",
  "plan.notice.currents.overpowered":
    "courant plus fort que le bateau : {current_range} kn sur {nm} nm, pour {speed_range} kn dans l'eau. La route tracée ne peut pas être tenue tant que ce courant dure, la durée y est approximative.",
  "plan.notice.complexity.wind.3": "Vent soutenu : TWS {tws_range} kn sur {nm} nm",
  "plan.notice.complexity.wind.4": "Vent fort : TWS {tws_range} kn sur {nm} nm",
  "plan.notice.complexity.wind.5": "Vent très fort : TWS {tws_range} kn sur {nm} nm",
  "plan.notice.complexity.wind.3.gusts":
    "Vent soutenu : TWS {tws_range} kn, rafales {gust_range} kn sur {nm} nm",
  "plan.notice.complexity.wind.4.gusts":
    "Vent fort : TWS {tws_range} kn, rafales {gust_range} kn sur {nm} nm",
  "plan.notice.complexity.wind.5.gusts":
    "Vent très fort : TWS {tws_range} kn, rafales {gust_range} kn sur {nm} nm",
  "plan.notice.strong_gust": "Fortes rafales : {gust_range} kn sur {nm} nm",
  "plan.notice.complexity.sea.3": "Mer formée : Hs {hs_range} m sur {nm} nm",
  "plan.notice.complexity.sea.4": "Mer forte : Hs {hs_range} m sur {nm} nm",
  "plan.notice.complexity.sea.5": "Mer très forte : Hs {hs_range} m sur {nm} nm",
  "plan.notice.complexity.current":
    "Vent contre courant : sur des tronçons de {nm} nm au total, courant opposé au vent, {current_range} kn au plus fort, mer hachée probable",
  "plan.notice.complexity.chop_short":
    "Clapot court : Hs {hs_range} m à Tp {tp_range} s sur {nm} nm, mer désagréable",
  "plan.notice.complexity.chop_following":
    "Clapot suiveur : Hs {hs_range} m à Tp {tp_range} s sur {nm} nm",
  "plan.notice.sweep.widened_interval":
    "pas d'échantillonnage élargi à {effective_h} h (au lieu de {requested_h} h) : la route compte {segments} tronçons, trop pour simuler autant de créneaux.",
  "plan.notice.sweep.skipped_windows":
    "{skipped} fenêtre(s) ignorée(s) faute de couverture météo (horizon dépassé) : affichage des {kept} restantes.",
  "plan.notice.sweep.no_window_near_eta":
    "aucune fenêtre n'arrive dans ±2h de target_eta={target_eta} ; toutes les {count} fenêtres retournées",
  "plan.notice.route.departure_moved":
    "Le départ était à terre : il a été déplacé de {distance_m} m vers l'eau la plus proche.",
  "plan.notice.route.arrival_moved":
    "L'arrivée était à terre : elle a été déplacée de {distance_m} m vers l'eau la plus proche.",
  "plan.notice.route.leg_retraced":
    "Le tronçon {leg} coupait la terre : il a été retracé en mer, {retraced_nm} nm au lieu de {straight_nm} nm en ligne droite.",
} as const;
