// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/** La page /config (modèles météo, bateau), les pages de documentation, la
    page 404 et l'écran d'attente des pages chargées à la demande. */
export const config = {
  "config.lang.label": "Langue",

  // Réglage « écran allumé » (voir native/keepAwake.ts).
  "config.keepAwake.label": "Garder l'écran allumé",
  "config.keepAwake.hint":
    "Tant qu'un plan calculé est affiché, l'écran ne se met pas en veille, si l'appareil le permet.",
  "config.keepAwake.on": "Activé",
  "config.keepAwake.off": "Désactivé",

  "config.header.title": "Configuration",
  "config.reset": "Réinitialiser",
  "config.saved": "· enregistré",
  "config.storageNote":
    "OhMyWind ne propose volontairement pas de comptes utilisateurs : aucune donnée n'est envoyée sur un serveur pour identifier qui vous êtes. Vos préférences (modèles, polaire perso) restent enregistrées sur cet appareil. Si vous changez d'appareil ou de navigateur, ou si vous effacez les données d'OhMyWind sur cet appareil, ces ajustements seront perdus.",

  // Onglet « Modèles météo » : intro, bracket des zones, horizon.
  "config.models.title": "Modèles météo",
  "config.models.intro":
    "Les {limit} premiers modèles sont affichés dans la table de prévision, dans cet ordre. Glissez-déposez pour réordonner (sur mobile, appui maintenu sur une ligne, ou directement la poignée ⋮⋮). Cette configuration ne touche pas les plans de passage.",
  "config.models.zoneActive": "Utilisé dans l'app",
  "config.models.zoneIgnored": "Ignorés",
  "config.models.horizonHours": "{hours} h",
  "config.models.horizonDays": "{days} j",

  // Un couple description / couverture par modèle (MODEL_META y renvoie).
  "config.models.arome.description":
    "Haute résolution Météo-France, capte les effets thermiques et l'abri côtier.",
  "config.models.arome.coverage": "France",
  "config.models.arpegeEu.description": "Modèle français moyenne échéance, prolonge AROME.",
  "config.models.arpegeEu.coverage": "Europe",
  "config.models.arpegeW.description": "Pilote global de Météo-France, basse résolution.",
  "config.models.arpegeW.coverage": "Global",
  "config.models.icon.description": "Modèle régional européen, bon compromis portée / précision.",
  "config.models.icon.coverage": "Europe",
  "config.models.iconGlobal.description": "Version globale d'ICON, portée étendue.",
  "config.models.iconGlobal.coverage": "Global",
  "config.models.iconD2.description":
    "Très haute résolution DWD, marges utiles sur l'est français.",
  "config.models.iconD2.coverage": "Allemagne + frontières",
  "config.models.ecmwf.description": "Référence à moyenne échéance, résolution plus grossière.",
  "config.models.ecmwf.coverage": "Global",
  "config.models.ecmwfAifs.description": "Modèle IA d'ECMWF, performances proches de l'IFS.",
  "config.models.ecmwfAifs.coverage": "Global (IA)",
  "config.models.gfs.description": "Très longue portée, rafales peu fiables en faible vent.",
  "config.models.gfs.coverage": "Global",
  "config.models.ukmo.description": "Modèle global du Met Office, bon sur l'Atlantique nord.",
  "config.models.ukmo.coverage": "Global",
  "config.models.ukmoUk.description": "Haute résolution UK, utile sur la Manche occidentale.",
  "config.models.ukmoUk.coverage": "Îles Britanniques + Manche",
  "config.models.gem.description": "Modèle global canadien, complément utile.",
  "config.models.gem.coverage": "Global",
  "config.models.dmiHarmonie.description":
    "Haute résolution scandinave, utile en Manche et Mer du Nord.",
  "config.models.dmiHarmonie.coverage": "Europe du Nord + Manche",
  "config.models.metnoNordic.description":
    "Modèle norvégien très haute résolution sur la Mer du Nord.",
  "config.models.metnoNordic.coverage": "Scandinavie + Mer du Nord",

  // Onglet « Bateau » : intro et tuiles de réglage.
  "config.boat.title": "Bateau",
  "config.boat.intro":
    "Décrivez votre bateau : ces réglages nourrissent tous vos plans de passage. L'essentiel suffit pour bien commencer ; la tuile Avancé permet d'importer votre propre polaire et d'affiner le comportement au près et sous spi.",
  "config.boat.resetAll": "Tout réinitialiser",

  // Les archétypes livrés avec l'app (polarConfig.ARCHETYPE_LABELS).
  "config.boat.archetype.cruiser20ft": "Croiseur 20 pieds",
  "config.boat.archetype.cruiser25ft": "Croiseur 25 pieds",
  "config.boat.archetype.cruiser30ft": "Croiseur 30 pieds",
  "config.boat.archetype.cruiser40ft": "Croiseur 40 pieds",
  "config.boat.archetype.cruiser50ft": "Croiseur 50 pieds",
  "config.boat.archetype.racerCruiser": "Racer-cruiser",
  "config.boat.archetype.catamaran40ft": "Catamaran 40 pieds",
  "config.boat.archetype.voileAviron16ft": "Voile-aviron (~5 m)",
  "config.boat.archetype.imoca": "IMOCA 60 (course au large)",

  // Tuile « Essentiel ».
  "config.boat.essentials.title": "Essentiel",
  "config.boat.essentials.myBoat": "Mon bateau",
  "config.boat.essentials.importedActive":
    "Polaire importée active : le choix du bateau s'applique en mode archétype.",
  "config.boat.essentials.coefficient": "Coefficient de performance ({percent} %)",
  "config.boat.essentials.coefficientHint":
    "Les 100 % correspondent à la polaire théorique, calculée bateau à vide avec des voiles de course : en pratique on navigue en dessous. La valeur par défaut est un bon point de départ ; baissez-la si le bateau est chargé ou les voiles fatiguées.",
  "config.boat.essentials.coefficientHintImported":
    "Polaire mesurée sur votre propre bateau ? Là, 100 % se justifie.",

  // La nuit, entre l'essentiel et le moteur.
  "config.boat.night.legend": "Nuit (optionnel)",
  "config.boat.night.avoid": "Éviter la nuit",
  "config.boat.night.avoidSubtitle": "Départ et arrivée",
  "config.boat.night.hint":
    "Un départ ou une arrivée de nuit s'ajoute alors aux alertes du plan, avec l'heure du lever ou du coucher du soleil. Le calcul du passage ne change pas.",

  // Moteur, dans la tuile « Essentiel ».
  "config.boat.motor.legend": "Moteur (optionnel)",
  "config.boat.motor.thresholdLabel": "Vitesse seuil (kn)",
  "config.boat.motor.thresholdSubtitle": "Sous cette vitesse à la voile, on allume le moteur",
  "config.boat.motor.speedLabel": "Vitesse moteur (kn)",
  "config.boat.motor.thresholdPlaceholder": "ex. 2",
  "config.boat.motor.speedPlaceholder": "ex. 5",
  // Espaces insécables avant kn et %, comme les &nbsp; du JSX d'origine.
  "config.boat.motor.hint":
    "Sous la vitesse seuil calculée par la polaire, on bascule au moteur (jusqu'à {max} kn). Laissez les deux champs vides pour rester 100 % voile (comportement par défaut).",
  "config.boat.motor.clamped":
    "Valeur ramenée à {max} kn, le plafond du simulateur : au-delà, l'estimation météo par tronçon n'est plus fiable.",
  "config.boat.motor.halfSet":
    "Renseignez les deux valeurs pour activer le moteur. Tant qu'un seul champ est rempli, la simulation reste 100 % voile.",
  "config.boat.motor.inverted":
    "La vitesse seuil dépasse la vitesse moteur : sur les tronçons naviguant entre les deux, le moteur ralentirait le bateau. Vérifiez les deux valeurs.",

  // Tuile « Avancé » : import de fichier, angle de près, spi, ajustement.
  "config.boat.advanced.title": "Avancé",
  "config.boat.advanced.subtitle": "polaire perso, angle de près, spi",
  "config.boat.advanced.polarFile": "Fichier de polaire",
  "config.boat.advanced.importFile": "Importer un fichier…",
  "config.boat.advanced.replaceFile": "Remplacer le fichier…",
  "config.boat.advanced.removeFile": "Supprimer",
  "config.boat.advanced.activePolar": "Polaire active",
  "config.boat.advanced.sourceImported": "Polaire importée",
  "config.boat.advanced.sourceArchetype": "Archétype ajusté",
  "config.boat.advanced.formatHint":
    "Format standard (qtVlm, Expedition, MaxSea) : première ligne = vitesses de vent (TWS), une ligne par angle (TWA), séparées par tabulations, points-virgules ou virgules. Extensions .pol, .csv ou .txt.",
  "config.boat.advanced.exampleFile":
    "<a>Télécharger un fichier d'exemple (.csv)</a> : la polaire du croiseur 30 pieds, à ouvrir dans un tableur et remplacer par les valeurs de votre bateau.",
  "config.boat.advanced.minUpwind": "Angle de près minimal",
  "config.boat.advanced.minUpwindPlaceholder": "auto ({deg}°)",
  "config.boat.advanced.minUpwindAuto": "Auto",
  "config.boat.advanced.minUpwindHint":
    "En dessous de cet angle du vent, le bateau ne remonte plus : le simulateur tire des bords à l'angle de VMG optimal et le diagramme grise la zone morte. Auto = valeur de l'archétype ({archetype}), ou premier angle du fichier importé. Un angle plus serré que les données de la polaire prolonge la courbe à VMG constant, sans améliorer les vitesses simulées.",
  "config.boat.advanced.spinnaker": "Spinnaker",
  "config.boat.advanced.spiKind": "Type de spi",
  "config.boat.advanced.spiOff": "Aucun",
  "config.boat.advanced.spiAsymmetric": "Asymétrique",
  "config.boat.advanced.spiAsymmetricTitle":
    "Asymétrique : sweet spot reaching 110-135°, utile jusqu'à 150° en heat-up",
  "config.boat.advanced.spiSymmetric": "Symétrique",
  "config.boat.advanced.spiSymmetricTitle":
    "Symétrique : optimal au plein-vent arrière, 135-165° (pole requis)",
  "config.boat.advanced.spiDouse": "Affaler au-dessus de",
  "config.boat.advanced.spiLocked":
    "Polaire importée active : le réglage spi est verrouillé, votre fichier est supposé refléter déjà votre garde-robe de voiles.",
  "config.boat.advanced.spiThresholdHint":
    "Le gain de vitesse au portant ne s'applique qu'aux courbes de vent inférieures ou égales à ce seuil.",
  "config.boat.advanced.tuning": "Ajustement manuel",
  "config.boat.advanced.tunedPoints": "{count} point(s) ajusté(s)",
  "config.boat.advanced.tuningHint":
    "Glissez un point de la courbe sélectionnée pour fixer sa vitesse (valeurs brutes, avant coefficient). Les points ajustés restent quand vous changez de spi.",
  "config.boat.advanced.rawSubtitle": "valeurs brutes · glisser pour ajuster",
  "config.boat.advanced.clearTuning": "Effacer les ajustements",

  // Tuile « Polaire résultante ».
  "config.boat.result.title": "Polaire résultante",
  "config.boat.result.tileSubtitle": "ce que le planificateur utilisera",
  "config.boat.result.subtitle": "polaire résultante · coefficient ×{coefficient} · près {upwind}°",
  "config.boat.result.spiAsymmetric": "spi asymétrique ≤ {tws} kn",
  "config.boat.result.spiSymmetric": "spi symétrique ≤ {tws} kn",

  // Diagramme polaire, partagé par les deux tuiles.
  "config.polar.curveShown": "Courbe affichée (TWS)",
  "config.polar.curveEditable": "Courbe éditable (TWS)",
  "config.polar.diagram": "Diagramme polaire : {title}",
  "config.polar.handle": "TWA {twa}° · {speed} kn",
  "config.polar.handleEditable": "TWA {twa}° · {speed} kn (glisser pour ajuster)",

  // Import d'un fichier de polaire : ce que l'utilisateur lit en retour.
  "config.polarImport.defaultName": "Polaire importée",
  "config.polarImport.ok": "« {name} » importée ({tws} vitesses de vent × {twa} angles).",
  "config.polarImport.tooLarge":
    "Fichier trop volumineux : une polaire fait quelques ko, vérifiez que c'est le bon fichier.",
  "config.polarImport.unreadable":
    "Impossible de lire ce fichier. Format attendu : texte avec une ligne d'en-tête TWS puis une ligne par angle TWA.",
  "config.polarImport.errors.empty": "Fichier vide : aucune ligne de données trouvée.",
  "config.polarImport.errors.badHeader":
    'Première ligne illisible : elle doit lister les vitesses de vent (TWS), par exemple "TWA\\TWS  6  8  10  12  16  20".',
  "config.polarImport.errors.badTws":
    "Ligne {line} : TWS invalide « {value} » (attendu un nombre entre 0 et {max} kn).",
  "config.polarImport.errors.tooFewTws": "Il faut au moins 2 colonnes de vent (TWS) dans le fichier.",
  "config.polarImport.errors.tooManyTws": "Trop de colonnes TWS ({count}, maximum {max}).",
  "config.polarImport.errors.badTwa":
    "Ligne {line} : angle TWA invalide « {value} » (attendu un nombre entre 0 et 180°).",
  "config.polarImport.errors.speedCount":
    "Ligne {line} : {found} vitesse(s) trouvée(s), {expected} attendue(s) (une par colonne TWS).",
  "config.polarImport.errors.badSpeed":
    "Ligne {line} : vitesse bateau invalide « {value} » (attendu un nombre ≥ 0).",
  "config.polarImport.errors.tooFewTwa": "Il faut au moins 2 lignes d'angles (TWA) dans le fichier.",
  "config.polarImport.errors.tooManyTwa": "Trop de lignes TWA ({count}, maximum {max}).",
  "config.polarImport.errors.duplicateTws": "Colonne TWS en double : {tws} kn apparaît deux fois.",
  "config.polarImport.errors.duplicateTwa": "Ligne {line} : angle TWA en double ({twa}°).",
  "config.polarImport.warnings.clamped":
    "{count} vitesse(s) supérieure(s) à {max} kn ramenée(s) à {max} kn.",

  // Pages de documentation : seul l'habillage est traduit, le markdown aura
  // ses propres fichiers par langue.
  "config.docs.methodology": "Méthodologie",
  "config.docs.tidalCurrents": "Courants de marée",

  // La carte des sources de courants de marée de /methodologie (TidalSourcesMap).
  "config.methodo.tidal.hint": "Choisissez un point en mer : la fiche indique la source que l'application utilise à cet endroit, telle que le serveur la choisit.",
  "config.methodo.tidal.fullscreen.enter": "Afficher la carte en plein écran",
  "config.methodo.tidal.fullscreen.exit": "Quitter le plein écran",
  "config.methodo.tidal.fullscreen.ramp": "0,5 à 5 kt et plus",
  "config.methodo.tidal.legend.title": "Ce que l'application utilise ici",
  "config.methodo.tidal.legend.covered": "Courant de marée seul (atlas), là où l'on suppose qu'il l'emporte sur le courant général : du clair à 0,5 kt au foncé à 5 kt et plus",
  "config.methodo.tidal.legend.calm": "Courant de marée seul, faible (moins de 0,5 kt)",
  "config.methodo.tidal.legend.target": "Marée de plus de 1,5 kt qu'aucune source fine ne résout : source ouverte identifiée",
  "config.methodo.tidal.legend.blocked": "Marée de plus de 1,5 kt qu'aucune source fine ne résout : données existantes mais fermées ou à clarifier",
  "config.methodo.tidal.legend.unknown": "Marée de plus de 1,5 kt qu'aucune source fine ne résout : aucune source connue",
  "config.methodo.tidal.legend.passes": "Passes et raz connus, même code couleur ; une passe n'est couverte qu'à 1 km ou mieux, même au milieu d'une zone verte",
  "config.methodo.tidal.legend.negligible": "Modèle global Copernicus à 8 km (marée, circulation, vent et vagues ensemble) : partout ailleurs, et là où la marée reste sous 0,2 kt",
  "config.methodo.tidal.legend.objective": "Zone objectif",
  "config.methodo.tidal.note": "Ailleurs, l'application utilise le modèle global Open-Meteo SMOC à 8 km. Le calcul « où il y a du courant » vient de l'atlas le plus fin disponible à chaque endroit (MARC 250 à 700 m, BSH 90 à 926 m, Copernicus 1,5 à 4 km, ATLNE 2 km, FES2014 7 km) : une passe plus étroite que la maille n'y apparaît pas, les passes connues complètent.",
  "config.methodo.tidal.popup.title": "Ici, l'application utilise",
  "config.methodo.tidal.popup.loading": "Interrogation du serveur…",
  "config.methodo.tidal.popup.error": "Serveur injoignable : réponse indisponible pour ce point.",
  "config.methodo.tidal.popup.source": "Source",
  "config.methodo.tidal.popup.passedOver": "Aussi disponibles ici, écartées",
  "config.methodo.tidal.reason.noShomPoint": "aucun point de l'atlas à moins de 500 m",
  "config.methodo.tidal.reason.afterShom": "SHOM d'abord",
  "config.methodo.tidal.reason.lowerRank": "rang inférieur",
  "config.methodo.tidal.reason.coarser": "maille plus grossière",
  "config.methodo.tidal.reason.tie": "même rang, second",
  "config.methodo.tidal.reason.fallback": "dernier repli",
  "config.methodo.tidal.reason.noCell": "pas de cellule ici",
  "config.methodo.tidal.popup.smoc": "Modèle global Copernicus (SMOC à 8 km, via Open-Meteo) : marée, circulation, vent et vagues ensemble, trop grossier pour les passes",
  "config.methodo.tidal.popup.land": "Point à terre : aucun courant de marée, rien n'est renvoyé",
  "config.methodo.tidal.popup.springTide": "courant de marée de vives-eaux ici : {kt} kt au plus",
  "config.methodo.tidal.reason.outsideValidity": "hors de la zone où son producteur l'a validé",
  "config.methodo.tidal.reason.deadWater": "eau morte du modèle : aucune cellule vivante à proximité",
  "config.methodo.tidal.popup.plan": "Sur un plan",
  "config.methodo.tidal.plan.blindPass": "à {km} km de {name}, que cette source ne voit pas : un tronçon passant ici affiche « courant inconnu »",
  "config.methodo.tidal.plan.tidalGap": "à {km} km de {zone} : un tronçon passant ici porte l'avertissement « courants de marée probablement forts »",
  "config.methodo.tidal.plan.tidalGapZone": "dans une zone de plus de 1,5 kt que cette source ne voit pas : un tronçon passant ici porte l'avertissement « courants de marée probablement forts »",
  "config.methodo.tidal.reason.weakTide": "marée de {kt} kt seulement : sous 0,2 kt, le courant général compte plus",
  "config.methodo.tidal.reason.weakTideBuild": "marée sous 0,2 kt, cellule écartée dès la construction de l'atlas : le courant général compte plus",
  "config.methodo.tidal.reason.excludedBox": "écarté ici ({box}) : sa marée seule y effacerait le courant général",
  "config.methodo.tidal.box.gibraltar": "détroit de Gibraltar",
  "config.methodo.tidal.reason.modelEdgeBox": "écarté ici ({box}) : ce modèle s'y arrête et n'y voit presque plus la marée",
  "config.methodo.tidal.box.bristol": "canal de Bristol et nord de la Cornouailles",
  "config.methodo.tidal.reason.noAtlas": "aucun atlas de marée ici : le modèle global répond, marée comprise",
  "config.methodo.tidal.status.weakTide": "modèle global : {kt} kt de marée au plus ({atlas}), le courant général compte plus",
  "config.methodo.tidal.popup.unknownTitle": "Ici, l'application n'affiche aucun courant",
  "config.methodo.tidal.popup.why": "Pourquoi",
  "config.methodo.tidal.status.unknownZone": "courant inconnu, zone documentée",
  "config.methodo.tidal.reason.unknownZone": "écartée : zone où le courant est inconnu",
  "config.methodo.tidal.legend.unknownZone": "Courant inconnu : zone documentée où aucune source ne décrit le courant réel (ouvrage, chenal étroit), aucune valeur n'est affichée",
  "config.methodo.tidal.popup.atlas": "Atlas harmonique, maille {size}",
  "config.methodo.tidal.popup.shom": "SHOM Atlas C2D, courant calculé, point à {distance} m",
  "config.methodo.tidal.popup.precision": "Précision",
  "config.methodo.tidal.precision.fine": "fine (500 m ou mieux)",
  "config.methodo.tidal.precision.medium": "moyenne (jusqu'à 1 km)",
  "config.methodo.tidal.precision.coarse": "grossière (1 à 3 km)",
  "config.methodo.tidal.precision.global": "large (plus de 3 km, ou modèle global)",
  "config.methodo.tidal.popup.status": "Statut de la zone",
  "config.methodo.tidal.status.covered": "couverte",
  "config.methodo.tidal.legend.underestimated": "Passe servie mais sous-estimée : notre source y voit moins de 60 % du courant publié",
  "config.methodo.tidal.status.underestimated": "servie, mais courant sous-estimé",
  "config.methodo.tidal.status.coveredValue": "couverte, courant de marée maximal {kt} kt ({atlas})",
  "config.methodo.tidal.status.calmValue": "couverte, marée faible : {kt} kt au maximum ({atlas})",
  "config.methodo.tidal.status.negligible": "modèle global : la marée y reste sous 0,2 kt (0,5 kt en Baltique), le courant général compte plus",
  "config.methodo.tidal.status.calm": "couverte, courant de marée faible",
  "config.methodo.tidal.status.target": "non couverte, source ouverte identifiée",
  "config.methodo.tidal.status.blocked": "non couverte, données fermées ou à clarifier",
  "config.methodo.tidal.status.unknown": "non couverte, aucune source connue",
  "config.methodo.tidal.status.none": "hors des zones à fort courant calculées",
  "config.methodo.tidal.popup.pass": "Passe connue la plus proche",
  "config.methodo.tidal.popup.passValue": "{name}, {kt} kt publiés, à {km} km",
  "config.methodo.tidal.popup.candidates": "Sources candidates ici",
  "config.methodo.tidal.popup.fallback": "Repli mondial",
  "config.methodo.tidal.popup.fallbackNote": "ne compte pas comme couverture",
  "config.methodo.tidal.popup.none": "aucune identifiée",
  "config.methodo.tidal.popup.objective": "Zone objectif",
  "config.methodo.tidal.popup.yes": "oui",
  "config.methodo.tidal.popup.no": "non",
  "config.methodo.tidal.pass.published": "Courant de vive-eau publié",
  "config.methodo.tidal.pass.confidence": "Fiabilité du chiffre",
  "config.methodo.tidal.pass.coverage": "Couverture actuelle",
  "config.methodo.tidal.pass.underestimated": "environ {percent}\u00a0% du courant publié",
  "config.methodo.tidal.pass.coverageNone": "aucune, modèle global seulement",
  "config.methodo.tidal.popup.sourcesHere": "Sources ici",
  "config.methodo.tidal.popup.sourcesHint": "Un clic sur une source ouvre son détail dans le registre, sous la carte.",
  "config.methodo.tidal.here.maxKt": "{kt} kt au plus",
  "config.methodo.tidal.here.used": "utilisée",
  "config.methodo.tidal.here.fallback": "en secours",
  "config.methodo.tidal.here.passed": "intégrée, écartée ici",
  "config.methodo.tidal.here.ok": "manquante : à intégrer",
  "config.methodo.tidal.here.clarify": "manquante : licence à clarifier",
  "config.methodo.tidal.here.blocked": "manquante : licence",
  "config.methodo.tidal.here.passedLower": "intégrée, une source plus précise répond",
  "config.methodo.tidal.here.passedWeak": "intégrée, marée trop faible ici",
  "config.methodo.tidal.here.passedDead": "intégrée, eau morte ici",
  "config.methodo.tidal.here.passedInflow": "intégrée, marée seule, sans le flux atlantique",
  "config.methodo.tidal.popup.passNear": "Passe à {km} km",
  "config.methodo.tidal.popup.passNearValue": "{name}, jusqu'à {kt} kt selon la référence publiée",
  "config.methodo.tidal.pass.reference": "Référence",
  "config.methodo.tidal.source.status.ok": "licence compatible",
  "config.methodo.tidal.source.status.clarify": "à clarifier",
  "config.methodo.tidal.source.status.blocked": "bloquée",
  "config.methodo.tidal.source.status.no_currents": "sans courants",
  "config.methodo.tidal.source.status.current": "dans la cascade",
  "config.methodo.tidal.source.resolution": "Résolution",
  "config.methodo.tidal.source.access": "Accès",
  "config.methodo.tidal.source.licence": "Licence",
  "config.methodo.tidal.source.readAt": "lue le {date}",
  "config.methodo.tidal.sources.title": "Registre des sources : nom, producteur, licence lue et datée ; « dans la cascade » vient du serveur",
  "config.methodo.tidal.sources.show": "Afficher",
  "config.methodo.tidal.sources.name": "Source",
  "config.methodo.tidal.sources.grid": "Maille",
  "config.methodo.tidal.sources.provider": "Producteur",
  "config.methodo.tidal.sources.licence": "Licence",
  "config.methodo.tidal.sources.status": "Statut",
  "config.methodo.tidal.sources.accessHow": "Accès",
  "config.methodo.tidal.sources.updateHow": "Mise à jour",
  "config.methodo.tidal.sources.accessKind": "Accès et licence",
  "config.methodo.tidal.sources.automation": "Automatisable",
  "config.methodo.tidal.sources.cadence": "Mise à jour",
  "config.methodo.tidal.sources.freshness": "État des données",
  "config.methodo.tidal.sources.how": "Comment",
  "config.methodo.tidal.access.keyless": "sans clé",
  "config.methodo.tidal.access.free_account": "compte gratuit",
  "config.methodo.tidal.access.api_key": "clé API gratuite",
  "config.methodo.tidal.access.sftp_account": "SFTP avec compte",
  "config.methodo.tidal.access.on_request": "sur demande",
  "config.methodo.tidal.access.paid": "payant",
  "config.methodo.tidal.access.none": "aucun accès ouvert",
  "config.methodo.tidal.licenceClass.open": "ouverte",
  "config.methodo.tidal.licenceClass.non_commercial": "non commerciale",
  "config.methodo.tidal.licenceClass.paid": "payante",
  "config.methodo.tidal.licenceClass.other": "autre, à clarifier",
  "config.methodo.tidal.automation.auto": "oui",
  "config.methodo.tidal.automation.auto_secret": "oui, avec un secret",
  "config.methodo.tidal.automation.manual": "manuel",
  "config.methodo.tidal.automation.none": "non",
  "config.methodo.tidal.cadence.live": "à chaque requête",
  "config.methodo.tidal.cadence.daily": "chaque jour",
  "config.methodo.tidal.cadence.weekly": "chaque semaine",
  "config.methodo.tidal.cadence.monthly": "chaque mois",
  "config.methodo.tidal.cadence.yearly": "chaque année",
  "config.methodo.tidal.cadence.decade": "tous les 10 ans",
  "config.methodo.tidal.cadence.frozen": "figée",
  "config.methodo.tidal.cadence.none": "non prévue",
  "config.methodo.tidal.freshness.live": "en direct",
  "config.methodo.tidal.freshness.fresh": "à jour",
  "config.methodo.tidal.freshness.late": "en retard",
  "config.methodo.tidal.freshness.frozen": "édition figée",
  "config.methodo.tidal.freshness.undated": "non datée",
  "config.methodo.tidal.freshness.unserved": "non servie",
  "config.methodo.tidal.freshness.note": "« À jour » : notre copie a été reconstruite dans le délai prévu par sa fréquence de mise à jour (date de la fin de la période analysée). « En retard » : la dernière mise à jour prévue n'a pas eu lieu. Un atlas de marée en retard reste servi : ses constantes harmoniques restent valables des années, le signal sert à repérer une chaîne de mise à jour arrêtée.",
  "config.methodo.tidal.sources.propose": "Vous connaissez une source ouverte qui manque ici ? Écrivez-nous",
  "config.methodo.tidal.sources.proposeSubject": "Proposition de source de courants de marée",
  "config.docs.privacy": "Confidentialité",
  "config.docs.terms": "Conditions d'utilisation",
  "config.docs.association": "Association",
  "config.docs.associationTitle": "Libramer, l'association qui édite OhMyWind",

  // Aucune route ne correspond.
  "config.notFound.title": "Cette page n'existe pas",
  "config.notFound.body": "Le lien est peut-être incomplet, ou la page a changé d'adresse.",
  "config.notFound.back": "Retour à la carte",

  // /transfert : la page que l'application ouvre dans Chrome pour reprendre
  // les données de l'ancienne application Android (sans le nommer : la page
  // est aussi servie dans les applications, voir install/storeMentions.ts).
  "config.transfer.working": "Reprise de vos spots et réglages…",
  "config.transfer.button": "Terminer dans l'application",
  "config.transfer.unavailable":
    "Cette page ne sert qu'à l'application mobile, pour reprendre vos spots et réglages. Il n'y a rien à faire ici.",

  // Le chunk d'une page de documentation n'est jamais arrivé.
  "config.lazyPage.offlineTitle": "Cette page nécessite une connexion.",
  "config.lazyPage.offlineBody": "Reconnectez-vous puis rechargez, ou revenez à la carte.",
  "config.lazyPage.errorTitle": "Cette page n'a pas pu s'afficher.",
  "config.lazyPage.errorBody": "Rechargez la page, ou revenez à la carte.",
  "config.lazyPage.reload": "Recharger",
  "config.lazyPage.backToMap": "Revenir à la carte",
  "config.models.provider.meteoFrance": "Météo-France",
  "config.models.provider.dwd": "DWD (Allemagne)",
  "config.models.provider.ecmwf": "Centre européen",
  "config.models.provider.noaa": "NOAA (États-Unis)",
  "config.models.provider.metOffice": "Met Office (UK)",
  "config.models.provider.envCanada": "Env. Canada",
  "config.models.provider.dmi": "DMI (Danemark)",
  "config.models.provider.metNorway": "MET Norway",
} as const;
