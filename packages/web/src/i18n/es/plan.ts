// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { plan as frPlan } from "../fr/plan";

export const plan: Record<keyof typeof frPlan, string> = {
  // ── PlanPage ──────────────────────────────────────────────────────────────
  "plan.page.urlError.title": "URL no válida",
  "plan.page.urlError.back": "← Explorar la meteorología",
  "plan.page.hint.placeStart.click": "Haga clic para situar la salida",
  "plan.page.hint.placeStart.touch": "Toque para situar la salida",
  "plan.page.hint.drawRoute.click": "Haga clic para trazar su ruta",
  "plan.page.hint.drawRoute.touch": "Toque para trazar su ruta",
  "plan.panel.resize": "Redimensionar el panel",

  // ── Totals: panel block and mobile strip ──────────────────────────────────
  "plan.hero.distance": "Distancia",
  "plan.hero.duration": "Duración",
  "plan.hero.arrival": "Llegada",

  // ── Segment bar, under the totals ─────────────────────────────────────────
  "plan.segmentBar.groupLabel": "Pasos de la travesía, un clic abre el paso",
  "plan.segmentBar.progressLabel": "Distribución del viento por segmento",
  "plan.segmentBar.stepLabel":
    "Tramo {from}→{to}, paso {index} de {total}, {start} → {end}, {tws} kn",
  "plan.segmentBar.timeLabel": "{start} → {end}, {tws} kn",

  // ── Panel states ──────────────────────────────────────────────────────────
  "plan.states.empty.title": "Trace su trayecto",
  "plan.states.empty.body.click":
    "Haga clic en el mapa para colocar una salida y una llegada. Después podrá calcular el paso y luego comparar otras salidas u otras rutas.",
  "plan.states.empty.body.touch":
    "Toque el mapa para colocar una salida y una llegada. Después podrá calcular el paso y luego comparar otras salidas u otras rutas.",
  "plan.states.error.title": "Error",
  "plan.states.computing.title": "Cálculo en curso",
  "plan.states.computing.slow":
    "Está tardando más de lo habitual. Puede que el servidor se esté reactivando, lo que lleva uno o dos minutos, o que su conexión sea lenta.",
  "plan.states.waking.title": "El servidor meteorológico se está reactivando",
  "plan.states.waking.body":
    "Estaba en reposo: el cálculo se reanuda solo en {seconds} s (intento {attempt} de {max}).",
  "plan.states.waking.retryNow": "Reintentar ahora",
  "plan.recap.edit": "Modificar",

  // ── Mode picker and time anchor ───────────────────────────────────────────
  "plan.timeAnchor.tablist": "Anclaje horario",
  "plan.timeAnchor.departure.title": "Definir la salida",
  "plan.timeAnchor.departure.sub": "Entender la duración del trayecto",
  "plan.timeAnchor.arrival.title": "Definir la llegada",
  "plan.timeAnchor.arrival.sub": "¿Cuándo salir como muy tarde?",

  // ── Steps of a leg ────────────────────────────────────────────────────────
  "plan.steps.stepLabel": "Paso {index} de {total}, {time}",
  "plan.steps.wholeLeg": "Todo el tramo",
  "plan.steps.all": "Todo",
  "plan.steps.table.label": "Pasos del tramo, hora por hora",
  "plan.steps.prev": "Paso anterior",
  "plan.steps.next": "Paso siguiente",
  "plan.steps.more": "Ver los pasos siguientes",
  "plan.steps.swipeHint": "Deslice hacia la izquierda para ver cada paso",
  "plan.steps.carousel": "carrusel",
  "plan.steps.carouselLabel": "Detalle del tramo, paso a paso",

  // ── Map ───────────────────────────────────────────────────────────────────
  "plan.map.waypoint.remove": "Eliminar este punto",
  "plan.map.waypoint.removed": "Punto {n} eliminado",
  "plan.map.waypoint.undo": "Deshacer",
  "plan.map.windScale": "Escala de viento del trazado, en nudos: {bounds}",

  // ── Acciones del plan sobre el mapa (teléfono) ────────────────────────────
  "plan.actions.compare": "Comparar",
  "plan.actions.newRoute": "Nuevo itinerario",
  "plan.actions.slotsSub": "Mismo trazado, otras horas",
  "plan.actions.tracksSub": "Misma hora, otro trazado",
  "plan.stale.title": "La ruta ha cambiado",
  "plan.stale.body": "Duraciones y condiciones por actualizar.",
  "plan.results.refresh": "Actualizar",
  "plan.toast.routeCleared": "Trazado borrado",
  "plan.toast.routeRestored": "Trazado restablecido",
  // ── Otra ruta (teléfono) ──────────────────────────────────────────────────
  "plan.tracks.intro": "Toque una opción para verla en el mapa y luego <b>quédese con la que le convenga</b>.",
  "plan.tracks.pending": "seleccionada",
  "plan.tracks.vsPlan": "Respecto al plan:",
  "plan.tracks.earlier": "{time} antes",
  "plan.tracks.later": "{time} después",
  "plan.tracks.back": "Volver al plan",
  "plan.tracks.retain": "Elegir la opción {n}",
  "plan.tracks.retainNamed": "Elegir «{name}»",
  "plan.toast.optionKept": "Opción {n} elegida",
  "plan.toast.namedOptionKept": "Ruta elegida: {name}",
  "plan.toast.optionRestored": "Ruta anterior restablecida",
  // ── Otras salidas (teléfono) ──────────────────────────────────────────────
  "plan.departures.frozenRoute": "Ruta fija",
  "plan.departures.legs.one": "{count} tramo",
  "plan.departures.legs.other": "{count} tramos",
  "plan.departures.pending": "seleccionada",
  "plan.departures.shorter": "{time} menos",
  "plan.departures.longer": "{time} más",
  "plan.departures.retain": "Elegir las {time}",
  "plan.toast.departureKept": "Salida de las {time} elegida",
  "plan.toast.departureRestored": "Salida anterior restablecida",

  // ── Comparison window validation ──────────────────────────────────────────
  "plan.sweep.errors.missingWindow": "Indique una ventana de salida.",
  "plan.sweep.errors.invalidDates": "Fechas no válidas.",
  "plan.sweep.errors.latestBeforeEarliest": "El «más tarde» debe ser posterior al «más pronto».",
  "plan.sweep.errors.beyondHorizon":
    "La previsión solo es fiable a {days} días. Elija una fecha anterior.",
  "plan.sweep.errors.tooManyWindows":
    "Demasiadas ventanas que comparar ({windows}). Reduzca la ventana o aumente el paso.",

  // ── URL parsing ───────────────────────────────────────────────────────────
  "plan.url.errors.tooFewWaypoints": "Se requieren al menos 2 waypoints",
  "plan.url.errors.invalidWaypoint": 'waypoint no válido: "{value}"',
  "plan.url.errors.latitudeOutOfRange": "latitud fuera de rango: {value}",
  "plan.url.errors.longitudeOutOfRange": "longitud fuera de rango: {value}",
  "plan.url.errors.invalidWaypoints": "Waypoints no válidos: {detail}",

  // ── Passage API errors ────────────────────────────────────────────────────
  "plan.api.errors.retryDelay.vague": "Espere unos minutos antes de volver a lanzar el cálculo.",
  "plan.api.errors.retryDelay.seconds.one":
    "Espere {count} segundo antes de volver a lanzar el cálculo.",
  "plan.api.errors.retryDelay.seconds.other":
    "Espere {count} segundos antes de volver a lanzar el cálculo.",
  "plan.api.errors.retryDelay.minutes.one":
    "Espere {count} minuto antes de volver a lanzar el cálculo.",
  "plan.api.errors.retryDelay.minutes.other":
    "Espere {count} minutos antes de volver a lanzar el cálculo.",
  "plan.api.errors.serverStatus": "Error del servidor {status}",
  "plan.api.errors.forecastHorizon":
    "El servicio meteorológico no ha podido cubrir este periodo. Elija una fecha más próxima (hasta unos 10 días según el modelo). Para conservar su planificación, no recargue la página mientras no haya ajustado la fecha.",
  "plan.api.errors.noModelCovered":
    "Ningún modelo meteorológico ofrece viento en una parte de esta ruta, que probablemente queda fuera de su zona de cobertura. Compruebe la posición de los waypoints y vuelva a lanzar el cálculo.",
  "plan.api.errors.tooFewWaypoints":
    "Sitúe al menos 2 waypoints en el mapa para calcular una ruta.",
  "plan.api.errors.waypointOutOfRange":
    "Un waypoint está fuera de las coordenadas válidas. Vuelva a situarlo en el mapa.",
  "plan.api.errors.tooManyWaypoints":
    "Demasiados waypoints en esta ruta. Quite algunos para simplificarla.",
  "plan.api.errors.routeTooLong":
    "Esta ruta es demasiado larga para planificarla de una sola vez. Divida el viaje en varias etapas y planifíquelas una a una.",
  "plan.api.errors.rateLimited": "Demasiados cálculos lanzados uno tras otro. {delay}",
  "plan.api.errors.unknownArchetype":
    "Tipo de barco desconocido. Seleccione un tipo de barco de la lista.",
  "plan.api.errors.invalidDatetime":
    "Fecha no válida. Compruebe el formato de los campos de fecha.",
  "plan.api.errors.naiveDatetime": "La hora de llegada debe incluir la zona horaria.",
  "plan.api.errors.sweepTooLarge":
    "Demasiadas ventanas que comparar. Reduzca la ventana o aumente el paso de muestreo.",
  "plan.api.errors.upstreamTimeout":
    "El servicio meteorológico ha tardado demasiado en responder. Inténtelo de nuevo dentro de unos instantes.",
  "plan.api.errors.upstreamRateLimited":
    "El servicio meteorológico limita temporalmente nuestras peticiones. No tiene que ver con su uso, inténtelo de nuevo dentro de unos minutos.",
  "plan.api.errors.upstreamUnavailable":
    "El servidor está momentáneamente inaccesible, puede que se esté reiniciando. {delay}",
  "plan.api.errors.bodyTooLarge":
    "La ruta es demasiado detallada para enviarla. Quite algunos waypoints o acorte el periodo.",
  "plan.api.errors.invalidForecastCache":
    "Los datos meteorológicos preparados por el navegador han sido rechazados. Inténtelo de nuevo: el cálculo partirá de los datos del servidor.",
  "plan.api.errors.serverUnavailable":
    "El servidor meteorológico no está disponible. Inténtelo de nuevo dentro de unos instantes.",
  "plan.api.errors.networkUnreachable":
    "No se puede contactar con el servidor. Compruebe su conexión y vuelva a intentarlo.",
  "plan.api.errors.invalidResponse":
    "El servidor ha devuelto una respuesta inesperada. Inténtelo de nuevo dentro de unos instantes.",
  "plan.notice.passage.long_route":
    "ruta larga ({route_nm} nm): {points} puntos meteorológicos muestreados (~{spacing_nm} nm entre puntos) en lugar de {requested_nm} nm, para limitar las peticiones a la API.",
  "plan.notice.passage.light_wind":
    "viento flojo: velocidad mínima {min_speed_kn} kn, travesía muy lenta",
  "plan.notice.passage.outdated_forecast":
    "el servicio meteorológico no responde: este cálculo usa la última previsión recibida, a las {time} UTC. Repítalo un poco más tarde para tener una más reciente.",
  "plan.notice.passage.stale_wind":
    "la previsión de viento utilizada termina antes que esta ruta: en {nm} nm el cálculo conserva sus últimas horas, con hasta {gap_h} h de antigüedad. La duración y la dificultad allí son aproximadas. Repita el cálculo más cerca de la salida.",
  "plan.notice.passage.model_fallback":
    "modelo {model} sin datos en {fallback_count}/{total} puntos (probablemente fuera de cobertura); recurso automático a {others}",
  "plan.notice.currents.tide_only":
    "corriente general y deriva de las olas no disponibles en {nm} nm: allí solo se cuenta la marea y la hora de llegada es algo menos segura. Repita el cálculo más tarde.",
  "plan.notice.currents.underestimated": "Corriente más fuerte de lo previsto ({zones}): alcanza allí {spring_range} kn en mareas vivas y nuestras fuentes ven mucha menos. La hora de llegada se calcula con su valor, demasiado débil. Consulte el derrotero o las tablas locales.",
  "plan.notice.currents.unknown": "Corriente desconocida ({zones}): ninguna de nuestras fuentes describe allí la corriente real, la hora de llegada se calcula allí sin corriente. Consulte el derrotero o las tablas locales.",
  "plan.notice.currents.unknown_water": "Corriente desconocida en {count} tramo(s): el modelo de marea no describe estas aguas (río más allá de su dominio, dársena, esclusa), la hora de llegada se calcula allí sin corriente. Consulte el derrotero o las tablas locales.",
  "plan.notice.currents.overpowered":
    "corriente más fuerte que el barco: {current_range} kn en {nm} nm, para {speed_range} kn en el agua. La ruta trazada no puede mantenerse mientras dure esa corriente, la duración allí es aproximada.",
  "plan.notice.complexity.wind.3": "Viento fresco: TWS {tws_range} kn en {nm} nm",
  "plan.notice.complexity.wind.4": "Viento fuerte: TWS {tws_range} kn en {nm} nm",
  "plan.notice.complexity.wind.5": "Viento muy fuerte: TWS {tws_range} kn en {nm} nm",
  "plan.notice.complexity.wind.3.gusts":
    "Viento fresco: TWS {tws_range} kn, rachas {gust_range} kn en {nm} nm",
  "plan.notice.complexity.wind.4.gusts":
    "Viento fuerte: TWS {tws_range} kn, rachas {gust_range} kn en {nm} nm",
  "plan.notice.complexity.wind.5.gusts":
    "Viento muy fuerte: TWS {tws_range} kn, rachas {gust_range} kn en {nm} nm",
  "plan.notice.strong_gust": "Rachas fuertes: {gust_range} kn en {nm} nm",
  "plan.notice.complexity.sea.3": "Marejada: Hs {hs_range} m en {nm} nm",
  "plan.notice.complexity.sea.4": "Fuerte marejada: Hs {hs_range} m en {nm} nm",
  "plan.notice.complexity.sea.5": "Mar gruesa: Hs {hs_range} m en {nm} nm",
  "plan.notice.complexity.current":
    "Viento contra corriente: en tramos de {nm} nm en total, corriente opuesta al viento, {current_range} kn como máximo, mar corta probable",
  "plan.notice.complexity.chop_short":
    "Mar corta: Hs {hs_range} m a Tp {tp_range} s en {nm} nm, mar incómoda",
  "plan.notice.complexity.chop_following":
    "Mar corta de popa: Hs {hs_range} m a Tp {tp_range} s en {nm} nm",
  "plan.notice.sweep.widened_interval":
    "muestreo ampliado a {effective_h} h (en lugar de {requested_h} h): la ruta cuenta {segments} tramos, demasiados para simular tantas franjas.",
  "plan.notice.sweep.skipped_windows":
    "{skipped} franja(s) omitida(s) por falta de cobertura meteorológica (horizonte superado): se muestran las {kept} restantes.",
  "plan.notice.sweep.no_window_near_eta":
    "ninguna franja llega dentro de ±2 h de target_eta={target_eta}; se devuelven las {count} franjas",
  "plan.notice.route.departure_moved":
    "La salida estaba en tierra: se ha desplazado {distance_m} m hacia el agua libre más cercana.",
  "plan.notice.route.arrival_moved":
    "La llegada estaba en tierra: se ha desplazado {distance_m} m hacia el agua libre más cercana.",
  "plan.notice.route.leg_retraced":
    "El tramo {leg} cortaba la tierra: se ha vuelto a trazar en el mar, {retraced_nm} nm en lugar de {straight_nm} nm en línea recta.",
};
