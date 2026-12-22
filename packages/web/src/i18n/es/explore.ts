// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { explore as frExplore } from "../fr/explore";

export const explore: Record<keyof typeof frExplore, string> = {
  // App
  "explore.emptyState.touch":
    "Toque el mapa para ver la previsión, mantenga pulsado para guardar un spot",
  "explore.emptyState.click":
    "Haga clic en el mapa para ver la previsión, clic derecho para guardar un spot",

  // Info button
  "explore.infoButton.title": "Acerca de",

  // Info panel
  "explore.infoPanel.title": "Acerca de OhMyWind",
  "explore.infoPanel.disclaimer.title": "Una ayuda a la decisión, no un instrumento de navegación.",
  "explore.infoPanel.disclaimer.body":
    "OhMyWind no sustituye ni al boletín meteorológico marino oficial, ni a unas cartas actualizadas, ni a su criterio como patrón. Los modelos se equivocan a veces: la responsabilidad de su navegación sigue siendo suya.",
  "explore.infoPanel.project.title": "El proyecto",
  "explore.infoPanel.project.body":
    "OhMyWind pone una meteorología marina de calidad al alcance de los navegantes a vela. Los modelos AROME, ICON, GFS, ECMWF y los datos de olas, corrientes y mareas son públicos y gratuitos. Esta app los reúne en una vista legible, sin cuenta ni instalación.",
  "explore.infoPanel.project.link": "Conocer la asociación Libramer",
  "explore.infoPanel.privacy.title": "Sus datos",
  "explore.infoPanel.privacy.body":
    "Sin rastreo, sin cuenta, sin ningún fichero sobre usted. Sus spots y ajustes se quedan en su dispositivo; las peticiones meteorológicas y los cálculos de ruta van a los servicios indicados en la política de privacidad.",
  "explore.infoPanel.privacy.link": "Leer la política de privacidad",
  "explore.infoPanel.privacy.termsLink": "Leer las condiciones de uso",
  "explore.infoPanel.sources.title": "Fuentes de datos y metodología",
  "explore.infoPanel.sources.body":
    "De dónde vienen las previsiones de viento, olas, mareas y corrientes, cómo las combina el planificador y cómo valora la complejidad de una travesía.",
  "explore.infoPanel.sources.link": "Ver la metodología completa",
  "explore.infoPanel.press.title": "En la prensa",
  "explore.infoPanel.press.body":
    "Lo que la prensa náutica ha escrito sobre el proyecto, con el enlace a cada artículo.",
  "explore.infoPanel.press.link": "Ver la revista de prensa",
  "explore.infoPanel.licence.title": "Licencia y marca",
  "explore.infoPanel.licence.body":
    "El código de OhMyWind es open source, bajo <licence>licencia AGPL-3.0</licence>. Puede hacer un fork, modificarlo y redistribuirlo. Si expone en la red una versión modificada, debe publicar sus fuentes. En cambio, el nombre «OhMyWind» es objeto de un registro de marca en el INPI, y la identidad visual (logotipo, iconos) sigue protegida por el derecho de autor: un fork se publica con su propio nombre y sus propios iconos. Detalles en la <trademark>política de marca</trademark>.",
  "explore.infoPanel.support.title": "Apoyar el proyecto",
  "explore.infoPanel.support.body":
    "Si esta app le gusta tanto como a mí, sepa que pronto harán falta servidores dedicados para mantenerla. No me apetece meter publicidad en esta app. Si a usted tampoco, no dude en ayudarme.",
  "explore.infoPanel.support.cta": "Apoyar en Ko-fi",
  "explore.infoPanel.credits.basemap":
    "Mapas base: <osm>© los colaboradores de OpenStreetMap</osm> (datos con licencia ODbL), teselas <ofm>OpenFreeMap</ofm> sobre el esquema <omt>© OpenMapTiles</omt>. Balizamiento (boyas, balizas, faros, luces): <seamap>© los colaboradores de OpenSeaMap</seamap>, teselas con licencia CC BY-SA sobre datos de OpenStreetMap. Esta capa es una ayuda a la preparación, no un documento de navegación: no sustituye ni a las cartas oficiales del SHOM ni a los avisos a los navegantes. Búsqueda de lugares: <photon>Photon</photon> y Open-Meteo Geocoding, ambos sobre datos de OpenStreetMap.",
  "explore.infoPanel.credits.bathymetry":
    "Sondas bajo los waypoints: <emodnet>EMODnet Bathymetry</emodnet> (CC BY 4.0), referidas al cero hidrográfico como en una carta náutica. La retícula mide unos 115 m: responde bien a «cuánta agua hay en este tramo», y es ciega a la piedra aislada entre dos nodos. No debe utilizarse para la navegación.",

  // Metric pills
  "explore.pills.groupLabel": "Tipo de previsión",
  "explore.pills.wind": "Viento",
  "explore.pills.waves": "Olas",
  "explore.pills.tides": "Mareas",
  "explore.pills.currents": "Corrientes",
  "explore.pills.onLand": "Punto en tierra: sin olas, corriente ni marea",

  // Wind table
  "explore.windTable.empty": "No hay datos disponibles para este punto.",
  "explore.windTable.fallbackTitle":
    "{description} (mostrado en lugar de {model}, que no cubre este punto).",
  "explore.windTable.fallbackBadge": "fallback desde {model}",
  "explore.windTable.unit": "nudos",
  "explore.windTable.direction": "Dirección",
  "explore.windTable.meanDirection": "Dirección media de los modelos, desde {dir}°",
  "explore.windTable.spread": "Modelos en desacuerdo: {deg}° de diferencia",
  "explore.timeline.now": "Ahora",

  // Wind cell
  "explore.windCell.aria.speed": "{speed} nudos",
  "explore.windCell.aria.speedGusts": "{speed} nudos, rachas {gusts}",
  "explore.windCell.aria.speedDirection": "{speed} nudos, dirección {direction}°",
  "explore.windCell.aria.speedGustsDirection":
    "{speed} nudos, rachas {gusts}, dirección {direction}°",

  // Marine table
  "explore.marineTable.row.hs": "Altura",
  "explore.marineTable.row.direction": "Hacia",
  "explore.marineTable.row.waveFrom": "Procedencia",
  "explore.marineTable.row.period": "Periodo",
  "explore.marineTable.row.tide": "Marea",
  "explore.marineTable.row.current": "Velocidad",
  "explore.marineTable.aria.hs": "Hs {value} m",
  "explore.marineTable.aria.hsFrom": "Hs {value} m, procedente de {dir}°",
  "explore.marineTable.aria.waveDirection": "Dirección de las olas, procedente de {dir}°",
  "explore.marineTable.aria.currentDirection": "Corriente que tira hacia {dir}°",
  "explore.marineTable.aria.wavePeriod": "Periodo de las olas {value} s",
  "explore.marineTable.aria.tide": "Marea {value} {unit}",
  "explore.marineTable.aria.tideRising": "Marea {value} {unit}, creciente",
  "explore.marineTable.aria.tideFalling": "Marea {value} {unit}, vaciante",
  "explore.marineTable.aria.current": "Corriente {value} kn",

  // Nota bajo la tabla de corrientes: la fuente y la cifra que la matiza
  // The one line of a currents warning; the sentences below are what it
  // unfolds into.
  "explore.marineTable.caveat.tidalGapPass": "Corrientes probablemente falsas aquí · {zone} · malla de {size}",
  "explore.marineTable.caveat.tidalGapZone": "Corrientes probablemente falsas aquí · malla de {size}",
  "explore.marineTable.caveat.unknownAt": "Corriente desconocida aquí · {zone}",
  "explore.marineTable.unreachable.current": "Nuestros atlas de marea no responden. Corriente del modelo global, a menudo demasiado débil cerca de la costa: vuelva a intentarlo en un minuto.",
  "explore.marineTable.unreachable.tide": "Nuestros atlas de marea no responden. Altura del modelo global, en torno al nivel medio del mar: vuelva a intentarlo en un minuto.",
  "explore.marineTable.caveat.unknown": "Corriente desconocida aquí",
  "explore.marineTable.caveat.method": "Cómo se calculan las corrientes",
  "explore.marineTable.caveat.underestimated": "Corriente subestimada aquí · {zone} · hasta {kt} kn publicados",
  "explore.marineTable.tidalGap.pass": "Atención: las corrientes indicadas aquí son probablemente falsas. {zone} es una zona de fuerte corriente de marea y el cálculo solo dispone aquí de una malla de {size}, que no la ve. Trabajamos para ampliar la cobertura, pero no todos los datos son de libre acceso.",
  "explore.marineTable.tidalGap.zone": "Atención: las corrientes indicadas aquí son probablemente falsas. La corriente de marea supera aquí 1,5 kn y el cálculo solo dispone de una malla de {size}, que no la ve. Trabajamos para ampliar la cobertura, pero no todos los datos son de libre acceso.",
  "explore.marineTable.underestimated": "{zone}: la corriente publicada alcanza {kt} kn en mareas vivas y nuestra fuente solo ve aquí alrededor del {percent}\u00a0%. La corriente real es, por tanto, más fuerte que los valores mostrados. Consulte el derrotero o las tablas de corrientes locales.",
  "explore.marineTable.unknown.managed": "Corriente desconocida aquí ({zone}): una obra regula las corrientes y el nivel, no la marea, y ninguna de nuestras fuentes la describe. En lugar de una cifra falsa, no mostramos nada. Consulte al operador de la obra y el derrotero.",
  "explore.marineTable.unknown.unresolved": "Corriente desconocida aquí: {zone} es un paso de fuerte corriente que la malla de nuestras fuentes no ve. En lugar de una cifra falsa, no mostramos nada. Consulte las tablas de corrientes locales o el derrotero.",
  "explore.marineTable.unknown.non_tidal": "Corriente desconocida aquí ({zone}): la corriente depende de algo distinto de la marea (caudal, viento), que ninguna de nuestras fuentes describe. En lugar de una cifra falsa, no mostramos nada. Consulte el derrotero.",
  "explore.marineTable.unknown.model_edge": "Corriente desconocida aquí: el modelo de marea no describe estas aguas (río más allá de su dominio, dársena, esclusa) y ninguna de nuestras otras fuentes las ve. En lugar de una cifra falsa, no mostramos nada. Consulte el derrotero o las tablas locales.",
  "explore.marineTable.sources": "Fuentes",
  "explore.marineTable.currentSource.smoc":
    "Modelo global, malla de 8 km: marea, circulación, viento y olas juntos, demasiado gruesa para los pasos.",
  "explore.marineTable.currentSource.marc": "Solo corriente de marea, malla {res}: ni viento ni corriente general.",
  "explore.marineTable.currentSource.shom": "Solo corriente de marea, calculada (atlas SHOM), punto a {m} m: ni viento ni corriente general.",
  "explore.marineTable.currentSource.shomClose": "Solo corriente de marea, calculada aquí mismo (atlas SHOM): ni viento ni corriente general.",
  "explore.marineTable.currentSource.shomNoDistance":
    "Solo corriente de marea, calculada en el punto más cercano (atlas SHOM): ni viento ni corriente general.",

  // Tide curve
  "explore.tideChart.curve": "Curva de marea",
  "explore.tideChart.datum.zh": "Alturas sobre el cero hidrográfico (ZH), no profundidades: súmelas a la sonda de la carta.",
  "explore.tideChart.datum.msl": "Alturas respecto al nivel medio del mar (MSL), no profundidades.",

  // Onboarding
  "explore.onboarding.title": "¿Planificar una ruta?",
  "explore.onboarding.body":
    "Para trazar un trayecto entre dos spots y estimar la duración, abra el menú y elija Planificar.",
  "explore.onboarding.dismiss": "Entendido",

  // Spot search
  "explore.spotSearch.label": "Buscar un lugar",
  "explore.spotSearch.placeholder": "Puerto, cabo, canal o coordenadas",
  "explore.spotSearch.results": "Resultados de la búsqueda",
  "explore.spotSearch.searching": "Buscando...",
  "explore.spotSearch.failed": "Búsqueda no disponible. Compruebe su conexión.",
  "explore.spotSearch.empty": "No se ha encontrado ningún lugar.",
  "explore.spotSearch.goToPosition": "Ir a esta posición",
  "explore.spotSearch.mySpots": "Mis spots",
  "explore.spotSearch.clear": "Borrar la búsqueda",

  // Spot dialogs
  "explore.spotDialogs.options": "Opciones del spot",
  "explore.spotDialogs.rename": "Renombrar",
  "explore.spotDialogs.delete": "Eliminar",
  "explore.spotDialogs.renameTitle": "Renombrar el spot",
  "explore.spotDialogs.createTitle": "Nuevo spot",
  "explore.spotDialogs.nameLabel": "Nombre del spot",
  "explore.spotDialogs.create": "Crear",

  // Locate button
  "explore.locate.label": "Centrar en mi posición",
  "explore.locate.dismiss": "Cerrar este mensaje",

  // Zoom buttons
  "explore.zoom.group": "Zoom del mapa",
  "explore.zoom.in": "Acercar",
  "explore.zoom.out": "Alejar",

  // Geolocation
  "explore.geoloc.denied":
    "Posición denegada. Autorice la localización en los ajustes de su navegador.",
  "explore.geoloc.unavailable":
    "Posición no disponible. Compruebe que la localización está activada en su dispositivo.",
  "explore.geoloc.timeout": "La posición tarda demasiado en llegar. Inténtelo de nuevo.",

  // Place results
  "explore.places.saved": "Spot guardado",
  "explore.places.distanceUnderOne": "a menos de 1 nm",
  "explore.places.distance": "a {value} nm",

  // Coordinates typed into the search box
  "explore.coordinates.north": "N",
  "explore.coordinates.south": "S",
  "explore.coordinates.east": "E",
  "explore.coordinates.west": "O",

  // Place kinds returned by the geocoder
  "explore.geocoding.context": "{feature}, {admin}",
  "explore.geocoding.feature.fairway": "Canal",
  "explore.geocoding.feature.strait": "Estrecho",
  "explore.geocoding.feature.cape": "Cabo",
  "explore.geocoding.feature.bay": "Bahía",
  "explore.geocoding.feature.reef": "Arrecife",
  "explore.geocoding.feature.shoal": "Bajío",
  "explore.geocoding.feature.peninsula": "Península",
  "explore.geocoding.feature.beach": "Playa",
  "explore.geocoding.feature.island": "Isla",
  "explore.geocoding.feature.islet": "Islote",
  "explore.geocoding.feature.archipelago": "Archipiélago",

  // Modèles météo : la note sous le tableau du vent quand un modèle
  // affiché ne couvre pas le point et qu'un ignoré le remplace.
  "explore.windTable.coverageNote":
    "{model} no cubre este punto: lo sustituye {fallback} (↳). Para elegir otro modelo: {settings} › {view}.",
};
