// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/** La page d'exploration : carte, recherche de spot, tables vent et marine,
    panneau d'information. */
export const explore = {
  // App
  "explore.emptyState.touch":
    "Touchez la carte pour la météo, appui long pour enregistrer un spot",
  "explore.emptyState.click":
    "Cliquez la carte pour la météo, clic droit pour enregistrer un spot",

  // Bouton d'information
  "explore.infoButton.title": "À propos",

  // Panneau d'information
  "explore.infoPanel.title": "À propos d'OhMyWind",
  "explore.infoPanel.disclaimer.title":
    "Aide à la décision, pas un instrument de navigation.",
  "explore.infoPanel.disclaimer.body":
    "OhMyWind ne remplace ni le bulletin météo marine officiel, ni des cartes à jour, ni votre jugement de chef de bord. Les modèles se trompent parfois : vous restez responsable de votre navigation.",
  "explore.infoPanel.project.title": "Le projet",
  "explore.infoPanel.project.body":
    "OhMyWind rend accessible une météo marine de qualité aux voileux. Les modèles AROME, ICON, GFS, ECMWF et les données de vagues, courants et marées sont publics et gratuits. Cette app les rassemble dans une vue lisible, sans compte ni installation.",
  "explore.infoPanel.project.link": "Découvrir l'association Libramer",
  "explore.infoPanel.privacy.title": "Vos données",
  "explore.infoPanel.privacy.body":
    "Aucun tracking, aucun compte, aucun fichier vous concernant. Vos spots et vos réglages restent sur votre appareil ; les requêtes météo et les calculs de trajet partent vers les services listés dans la politique de confidentialité.",
  "explore.infoPanel.privacy.link": "Lire la politique de confidentialité",
  "explore.infoPanel.privacy.termsLink": "Lire les conditions d'utilisation",
  "explore.infoPanel.sources.title": "Sources des données et méthodologie",
  "explore.infoPanel.sources.body":
    "D'où viennent les prévisions de vent, de vagues, de marées et de courants, comment le planificateur les combine, et comment il note la complexité d'une navigation.",
  "explore.infoPanel.sources.link": "Voir la méthodologie complète",
  "explore.infoPanel.press.title": "Dans la presse",
  "explore.infoPanel.press.body":
    "Ce que la presse nautique a écrit sur le projet, avec le lien vers chaque article.",
  "explore.infoPanel.press.link": "Voir la revue de presse",
  "explore.infoPanel.licence.title": "Licence et marque",
  "explore.infoPanel.licence.body":
    "Le code d'OhMyWind est open source, sous <licence>licence AGPL-3.0</licence>. Vous pouvez le forker, le modifier et le redistribuer. Si vous exposez une version modifiée sur le réseau, vous devez en publier les sources. En revanche, le nom « OhMyWind » fait l'objet d'un dépôt de marque à l'INPI, et l'identité visuelle (logo, icônes) reste protégée par le droit d'auteur : un fork se publie sous son propre nom et ses propres icônes. Détails dans la <trademark>politique de marque</trademark>.",
  "explore.infoPanel.support.title": "Soutenir le projet",
  "explore.infoPanel.support.body":
    "Si vous adorez cette appli autant que moi, sachez qu'il faudra bientôt des serveurs dédiés pour la maintenir. Je n'ai pas envie de mettre de la pub dans cette app. Si vous non plus, n'hésitez pas à m'aider.",
  "explore.infoPanel.support.cta": "Soutenir sur Ko-fi",
  "explore.infoPanel.credits.basemap":
    "Fonds de carte : <osm>© les contributeurs OpenStreetMap</osm> (données sous licence ODbL), tuiles <ofm>OpenFreeMap</ofm> sur le schéma <omt>© OpenMapTiles</omt>. Amers (bouées, balises, phares, feux) : <seamap>© les contributeurs OpenSeaMap</seamap>, tuiles sous licence CC BY-SA sur données OpenStreetMap. Cette couche est une aide à la préparation, pas un document de navigation : elle ne remplace pas les cartes officielles du SHOM ni les avis aux navigateurs. Recherche de lieux : <photon>Photon</photon> et Open-Meteo Geocoding, tous deux sur données OpenStreetMap.",
  "explore.infoPanel.credits.bathymetry":
    "Sondes sous les points de route : <emodnet>EMODnet Bathymetry</emodnet> (CC BY 4.0), rapportées au zéro hydrographique comme sur une carte marine. La grille fait environ 115 m : elle répond bien à « combien d'eau sur ce bord », et elle est aveugle au caillou isolé entre deux nœuds. À ne pas utiliser pour la navigation.",

  // Onglets de métrique
  "explore.pills.groupLabel": "Type de prévision",
  "explore.pills.wind": "Vent",
  "explore.pills.waves": "Vagues",
  "explore.pills.tides": "Marées",
  "explore.pills.currents": "Courants",
  "explore.pills.onLand": "Point à terre : ni vagues, ni courant, ni marée",

  // Table du vent
  "explore.windTable.empty": "Aucune donnée disponible pour ce point.",
  "explore.windTable.fallbackTitle":
    "{description} (affiché à la place de {model}, qui ne couvre pas ce point).",
  "explore.windTable.fallbackBadge": "fallback depuis {model}",
  "explore.windTable.unit": "nœuds",
  "explore.windTable.direction": "Direction",
  "explore.windTable.meanDirection": "Direction moyenne des modèles, venant de {dir}°",
  "explore.windTable.spread": "Modèles en désaccord : écart {deg}°",
  "explore.timeline.now": "Maint.",

  // Cellule de vent
  "explore.windCell.aria.speed": "{speed} nœuds",
  "explore.windCell.aria.speedGusts": "{speed} nœuds, rafales {gusts}",
  "explore.windCell.aria.speedDirection": "{speed} nœuds, direction {direction}°",
  "explore.windCell.aria.speedGustsDirection":
    "{speed} nœuds, rafales {gusts}, direction {direction}°",

  // Table marine
  "explore.marineTable.row.hs": "Hauteur",
  "explore.marineTable.row.direction": "Portant vers",
  "explore.marineTable.row.waveFrom": "Venant de",
  "explore.marineTable.row.period": "Période",
  "explore.marineTable.row.tide": "Marée",
  "explore.marineTable.row.current": "Vitesse",
  "explore.marineTable.aria.hs": "Hs {value} m",
  "explore.marineTable.aria.hsFrom": "Hs {value} m, venant de {dir}°",
  "explore.marineTable.aria.waveDirection": "Direction des vagues, venant de {dir}°",
  "explore.marineTable.aria.currentDirection": "Courant portant vers {dir}°",
  "explore.marineTable.aria.wavePeriod": "Période des vagues {value} s",
  "explore.marineTable.aria.tide": "Marée {value} {unit}",
  "explore.marineTable.aria.tideRising": "Marée {value} {unit}, montante",
  "explore.marineTable.aria.tideFalling": "Marée {value} {unit}, descendante",
  "explore.marineTable.aria.current": "Courant {value} kn",

  // Légende sous le tableau des courants : la source et le chiffre qui la qualifie
  // The one line of a currents warning; the sentences below are what it
  // unfolds into.
  "explore.marineTable.caveat.tidalGapPass": "Courants probablement faux ici · {zone} · maille de {size}",
  "explore.marineTable.caveat.tidalGapZone": "Courants probablement faux ici · maille de {size}",
  "explore.marineTable.caveat.unknownAt": "Courant inconnu ici · {zone}",
  "explore.marineTable.unreachable.current": "Nos atlas de marée ne répondent pas. Courant du modèle global, souvent trop faible près des côtes : réessayez dans une minute.",
  "explore.marineTable.unreachable.tide": "Nos atlas de marée ne répondent pas. Hauteur du modèle global, autour du niveau moyen de la mer : réessayez dans une minute.",
  "explore.marineTable.caveat.unknown": "Courant inconnu ici",
  "explore.marineTable.caveat.method": "Comment les courants sont calculés",
  "explore.marineTable.caveat.underestimated": "Courant sous-estimé ici · {zone} · jusqu'à {kt} kt publiés",
  "explore.marineTable.tidalGap.pass": "Attention : les courants annoncés ici sont probablement faux. {zone} est une zone de fort courant de marée et le calcul ne dispose ici que d'une maille de {size}, qui ne la voit pas. Nous travaillons à élargir la couverture, mais les données ne sont pas toutes en libre accès.",
  "explore.marineTable.tidalGap.zone": "Attention : les courants annoncés ici sont probablement faux. Le courant de marée y dépasse 1,5 kt et le calcul ne dispose ici que d'une maille de {size}, qui ne le voit pas. Nous travaillons à élargir la couverture, mais les données ne sont pas toutes en libre accès.",
  "explore.marineTable.underestimated": "{zone} : le courant publié atteint {kt} kt en vive-eau, et notre source n'en voit ici qu'environ {percent}\u00a0%. Le courant réel est donc plus fort que les valeurs affichées. Consultez les instructions nautiques ou les tables de courant locales.",
  "explore.marineTable.unknown.managed": "Courant inconnu ici ({zone}) : un ouvrage y règle les courants et le niveau, pas la marée, et aucune de nos sources ne le décrit. Plutôt qu'un chiffre faux, nous n'affichons rien. Consultez l'exploitant de l'ouvrage et les instructions nautiques.",
  "explore.marineTable.unknown.unresolved": "Courant inconnu ici : {zone} est un passage de fort courant que la maille de nos sources ne voit pas. Plutôt qu'un chiffre faux, nous n'affichons rien. Consultez les tables de courant locales ou les instructions nautiques.",
  "explore.marineTable.unknown.non_tidal": "Courant inconnu ici ({zone}) : le courant y dépend d'autre chose que la marée (débit, vent), qu'aucune de nos sources ne décrit. Plutôt qu'un chiffre faux, nous n'affichons rien. Consultez les instructions nautiques.",
  "explore.marineTable.unknown.model_edge": "Courant inconnu ici : le modèle de marée ne décrit pas cette eau (rivière en amont de son domaine, bassin, écluse), et aucune autre de nos sources ne la voit. Plutôt qu'un chiffre faux, nous n'affichons rien. Consultez les instructions nautiques ou les tables locales.",
  "explore.marineTable.sources": "Sources",
  "explore.marineTable.currentSource.smoc":
    "Modèle global, maille 8 km : marée, circulation, vent et vagues ensemble, trop grossier pour les passes.",
  "explore.marineTable.currentSource.marc": "Courant de marée seul, maille {res} : ni vent ni courant général.",
  "explore.marineTable.currentSource.shom": "Courant de marée seul, calculé (atlas SHOM), point à {m} m : ni vent ni courant général.",
  "explore.marineTable.currentSource.shomClose": "Courant de marée seul, calculé ici même (atlas SHOM) : ni vent ni courant général.",
  "explore.marineTable.currentSource.shomNoDistance":
    "Courant de marée seul, calculé au point le plus proche (atlas SHOM) : ni vent ni courant général.",

  // Courbe de marée
  "explore.tideChart.curve": "Courbe de marée",
  "explore.tideChart.datum.zh": "Hauteurs au-dessus du zéro des cartes marines (ZH), pas des profondeurs : à ajouter à la sonde.",
  "explore.tideChart.datum.msl": "Hauteurs par rapport au niveau moyen de la mer (MSL), pas des profondeurs.",

  // Onboarding
  "explore.onboarding.title": "Planifier une route ?",
  "explore.onboarding.body":
    "Pour tracer un trajet entre deux spots et estimer la durée, ouvrez le menu et choisissez Planifier.",
  "explore.onboarding.dismiss": "Compris",

  // Recherche de spot
  "explore.spotSearch.label": "Rechercher un lieu",
  "explore.spotSearch.placeholder": "Port, cap, chenal ou coordonnées",
  "explore.spotSearch.results": "Résultats de recherche",
  "explore.spotSearch.searching": "Recherche...",
  "explore.spotSearch.failed": "Recherche indisponible. Vérifiez votre connexion.",
  "explore.spotSearch.empty": "Aucun lieu trouvé.",
  "explore.spotSearch.goToPosition": "Aller à cette position",
  "explore.spotSearch.mySpots": "Mes spots",
  "explore.spotSearch.clear": "Effacer la recherche",

  // Dialogues de spot
  "explore.spotDialogs.options": "Options du spot",
  "explore.spotDialogs.rename": "Renommer",
  "explore.spotDialogs.delete": "Supprimer",
  "explore.spotDialogs.renameTitle": "Renommer le spot",
  "explore.spotDialogs.createTitle": "Nouveau spot",
  "explore.spotDialogs.nameLabel": "Nom du spot",
  "explore.spotDialogs.create": "Créer",

  // Bouton de localisation
  "explore.locate.label": "Centrer sur ma position",
  "explore.locate.dismiss": "Fermer ce message",

  // Boutons de zoom
  "explore.zoom.group": "Zoom de la carte",
  "explore.zoom.in": "Zoom avant",
  "explore.zoom.out": "Zoom arrière",

  // Géolocalisation
  "explore.geoloc.denied":
    "Position refusée. Autorisez la localisation dans les réglages de votre navigateur.",
  "explore.geoloc.unavailable":
    "Position indisponible. Vérifiez que la localisation est activée sur votre appareil.",
  "explore.geoloc.timeout": "La position met trop de temps à arriver. Réessayez.",

  // Résultats de lieux
  "explore.places.saved": "Spot enregistré",
  "explore.places.distanceUnderOne": "à moins d'1 nm",
  "explore.places.distance": "à {value} nm",

  // Coordonnées saisies dans la recherche
  "explore.coordinates.north": "N",
  "explore.coordinates.south": "S",
  "explore.coordinates.east": "E",
  "explore.coordinates.west": "O",

  // Types de lieux renvoyés par le géocodeur
  "explore.geocoding.context": "{feature}, {admin}",
  "explore.geocoding.feature.fairway": "Chenal",
  "explore.geocoding.feature.strait": "Passage",
  "explore.geocoding.feature.cape": "Cap",
  "explore.geocoding.feature.bay": "Baie",
  "explore.geocoding.feature.reef": "Récif",
  "explore.geocoding.feature.shoal": "Haut-fond",
  "explore.geocoding.feature.peninsula": "Presqu'île",
  "explore.geocoding.feature.beach": "Plage",
  "explore.geocoding.feature.island": "Île",
  "explore.geocoding.feature.islet": "Îlot",
  "explore.geocoding.feature.archipelago": "Archipel",

  // Modèles météo : la note sous le tableau du vent quand un modèle
  // affiché ne couvre pas le point et qu'un ignoré le remplace.
  "explore.windTable.coverageNote":
    "{model} ne couvre pas ce point : {fallback} le remplace (↳). Pour choisir un autre modèle : {settings} › {view}.",
} as const;
