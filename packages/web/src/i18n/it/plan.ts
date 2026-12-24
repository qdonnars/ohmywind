// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { plan as frPlan } from "../fr/plan";

export const plan: Record<keyof typeof frPlan, string> = {
  // ── PlanPage ──────────────────────────────────────────────────────────────
  "plan.page.urlError.title": "URL non valido",
  "plan.page.urlError.back": "← Esplorare il meteo",
  "plan.page.hint.placeStart.click": "Cliccare per posizionare la partenza",
  "plan.page.hint.placeStart.touch": "Toccare per posizionare la partenza",
  "plan.page.hint.drawRoute.click": "Cliccare per tracciare la rotta",
  "plan.page.hint.drawRoute.touch": "Toccare per tracciare la rotta",
  "plan.panel.resize": "Ridimensionare il pannello",

  // ── Totals: panel block and mobile strip ──────────────────────────────────
  "plan.hero.distance": "Distanza",
  "plan.hero.duration": "Durata",
  "plan.hero.arrival": "Arrivo",

  // ── Segment bar, under the totals ─────────────────────────────────────────
  "plan.segmentBar.groupLabel": "Tappe della traversata, un clic apre la tappa",
  "plan.segmentBar.progressLabel": "Distribuzione del vento per segmento",
  "plan.segmentBar.stepLabel":
    "Tratta {from}→{to}, tappa {index} di {total}, {start} → {end}, {tws} kn",
  "plan.segmentBar.timeLabel": "{start} → {end}, {tws} kn",

  // ── Panel states ──────────────────────────────────────────────────────────
  "plan.states.empty.title": "Tracciare il percorso",
  "plan.states.empty.body.click":
    "Clicchi sulla mappa per posizionare una partenza e un arrivo. Potrà poi calcolare il passaggio, quindi confrontare altre partenze o altre rotte.",
  "plan.states.empty.body.touch":
    "Tocchi la mappa per posizionare una partenza e un arrivo. Potrà poi calcolare il passaggio, quindi confrontare altre partenze o altre rotte.",
  "plan.states.error.title": "Errore",
  "plan.states.computing.title": "Calcolo in corso",
  "plan.states.computing.slow":
    "Ci vuole più del solito. Forse il server si sta riavviando, il che richiede uno o due minuti, oppure la connessione è lenta.",
  "plan.states.waking.title": "Il server meteo si sta riavviando",
  "plan.states.waking.body":
    "Era in pausa: il calcolo riparte da solo tra {seconds} s (tentativo {attempt} di {max}).",
  "plan.states.waking.retryNow": "Riprovare ora",
  "plan.recap.edit": "Modifica",

  // ── Mode picker and time anchor ───────────────────────────────────────────
  "plan.timeAnchor.tablist": "Ancoraggio orario",
  "plan.timeAnchor.departure.title": "Definire la partenza",
  "plan.timeAnchor.departure.sub": "Capire la durata del percorso",
  "plan.timeAnchor.arrival.title": "Definire l'arrivo",
  "plan.timeAnchor.arrival.sub": "Quando partire al più tardi?",

  // ── Steps of a leg ────────────────────────────────────────────────────────
  "plan.steps.stepLabel": "Tappa {index} di {total}, {time}",
  "plan.steps.wholeLeg": "Tutta la tratta",
  "plan.steps.all": "Tutto",
  "plan.steps.table.label": "Tappe della tratta, ora per ora",
  "plan.steps.prev": "Tappa precedente",
  "plan.steps.next": "Tappa successiva",
  "plan.steps.more": "Vedere le tappe successive",
  "plan.steps.swipeHint": "Scorra verso sinistra per vedere ogni tappa",
  "plan.steps.carousel": "carosello",
  "plan.steps.carouselLabel": "Dettaglio della tratta, tappa per tappa",

  // ── Map ───────────────────────────────────────────────────────────────────
  "plan.map.waypoint.remove": "Eliminare questo punto",
  "plan.map.waypoint.removed": "Punto {n} eliminato",
  "plan.map.waypoint.undo": "Annulla",
  "plan.map.windScale": "Scala del vento del tracciato, in nodi: {bounds}",

  // ── Azioni del piano sulla mappa (telefono) ───────────────────────────────
  "plan.actions.compare": "Confrontare",
  "plan.actions.newRoute": "Nuovo itinerario",
  "plan.actions.slotsSub": "Stesso tracciato, altri orari",
  "plan.actions.tracksSub": "Stessa ora, un altro tracciato",
  "plan.stale.title": "La rotta è cambiata",
  "plan.stale.body": "Durate e condizioni da aggiornare.",
  "plan.results.refresh": "Aggiornare",
  "plan.toast.routeCleared": "Tracciato cancellato",
  "plan.toast.routeRestored": "Tracciato ripristinato",
  // ── Un'altra rotta (telefono) ─────────────────────────────────────────────
  "plan.tracks.intro": "Tocchi un'opzione per vederla sulla mappa, poi <b>scelga quella che fa per Lei</b>.",
  "plan.tracks.pending": "selezionata",
  "plan.tracks.vsPlan": "Rispetto al piano:",
  "plan.tracks.earlier": "{time} prima",
  "plan.tracks.later": "{time} dopo",
  "plan.tracks.back": "Tornare al piano",
  "plan.tracks.retain": "Scegliere l'opzione {n}",
  "plan.tracks.retainNamed": "Scegliere «{name}»",
  "plan.toast.optionKept": "Opzione {n} scelta",
  "plan.toast.namedOptionKept": "Rotta scelta: {name}",
  "plan.toast.optionRestored": "Rotta precedente ripristinata",
  // ── Altre partenze (telefono) ─────────────────────────────────────────────
  "plan.departures.frozenRoute": "Rotta fissa",
  "plan.departures.legs.one": "{count} tratta",
  "plan.departures.legs.other": "{count} tratte",
  "plan.departures.pending": "selezionata",
  "plan.departures.shorter": "{time} in meno",
  "plan.departures.longer": "{time} in più",
  "plan.departures.retain": "Scegliere le {time}",
  "plan.toast.departureKept": "Partenza delle {time} scelta",
  "plan.toast.departureRestored": "Partenza precedente ripristinata",

  // ── Comparison window validation ──────────────────────────────────────────
  "plan.sweep.errors.missingWindow": "Indicare una finestra di partenza.",
  "plan.sweep.errors.invalidDates": "Date non valide.",
  "plan.sweep.errors.latestBeforeEarliest":
    "Il «più tardi» deve essere successivo al «più presto».",
  "plan.sweep.errors.beyondHorizon":
    "Le previsioni sono affidabili solo su {days} giorni. Scegliere una data più vicina.",
  "plan.sweep.errors.tooManyWindows":
    "Troppe finestre da confrontare ({windows}). Ridurre la finestra o aumentare il passo.",

  // ── URL parsing ───────────────────────────────────────────────────────────
  "plan.url.errors.tooFewWaypoints": "Servono almeno 2 waypoint",
  "plan.url.errors.invalidWaypoint": 'waypoint non valido: "{value}"',
  "plan.url.errors.latitudeOutOfRange": "latitudine fuori intervallo: {value}",
  "plan.url.errors.longitudeOutOfRange": "longitudine fuori intervallo: {value}",
  "plan.url.errors.invalidWaypoints": "Waypoint non validi: {detail}",

  // ── Passage API errors ────────────────────────────────────────────────────
  "plan.api.errors.retryDelay.vague": "Attendere qualche minuto prima di rilanciare il calcolo.",
  "plan.api.errors.retryDelay.seconds.one":
    "Attendere {count} secondo prima di rilanciare il calcolo.",
  "plan.api.errors.retryDelay.seconds.other":
    "Attendere {count} secondi prima di rilanciare il calcolo.",
  "plan.api.errors.retryDelay.minutes.one":
    "Attendere {count} minuto prima di rilanciare il calcolo.",
  "plan.api.errors.retryDelay.minutes.other":
    "Attendere {count} minuti prima di rilanciare il calcolo.",
  "plan.api.errors.serverStatus": "Errore del server {status}",
  "plan.api.errors.forecastHorizon":
    "Il servizio meteo non ha potuto coprire questo periodo. Scegliere una data più vicina (fino a circa 10 giorni a seconda del modello). Per non perdere la pianificazione, non ricaricare la pagina prima di aver corretto la data.",
  "plan.api.errors.noModelCovered":
    "Nessun modello meteo fornisce il vento su una parte di questa rotta, che probabilmente esce dalla loro area di copertura. Controllare la posizione dei waypoint, poi rilanciare il calcolo.",
  "plan.api.errors.tooFewWaypoints":
    "Posizionare almeno 2 waypoint sulla mappa per calcolare una rotta.",
  "plan.api.errors.waypointOutOfRange":
    "Un waypoint è fuori dalle coordinate valide. Riposizionarlo sulla mappa.",
  "plan.api.errors.tooManyWaypoints":
    "Troppi waypoint su questa rotta. Toglierne alcuni per semplificarla.",
  "plan.api.errors.routeTooLong":
    "Questa rotta è troppo lunga per essere pianificata in una volta sola. Divida il viaggio in più tappe e le pianifichi una alla volta.",
  "plan.api.errors.rateLimited": "Troppi calcoli lanciati uno dopo l'altro. {delay}",
  "plan.api.errors.unknownArchetype":
    "Tipo di barca sconosciuto. Selezionare un tipo di barca dall'elenco.",
  "plan.api.errors.invalidDatetime": "Data non valida. Verificare il formato dei campi data.",
  "plan.api.errors.naiveDatetime": "L'ora di arrivo deve includere il fuso orario.",
  "plan.api.errors.sweepTooLarge":
    "Troppe finestre da confrontare. Ridurre la finestra o aumentare il passo di campionamento.",
  "plan.api.errors.upstreamTimeout":
    "Il servizio meteo ha impiegato troppo tempo a rispondere. Riprovare tra qualche istante.",
  "plan.api.errors.upstreamRateLimited":
    "Il servizio meteo limita temporaneamente le nostre richieste. Non dipende dal suo utilizzo, riprovare tra qualche minuto.",
  "plan.api.errors.upstreamUnavailable":
    "Il server è momentaneamente irraggiungibile, forse si sta riavviando. {delay}",
  "plan.api.errors.bodyTooLarge":
    "La rotta è troppo dettagliata per essere inviata. Togliere qualche waypoint o accorciare il periodo.",
  "plan.api.errors.invalidForecastCache":
    "I dati meteo preparati dal browser sono stati rifiutati. Riprovare: il calcolo ripartirà dai dati del server.",
  "plan.api.errors.serverUnavailable":
    "Il server meteo non è disponibile. Riprovare tra qualche istante.",
  "plan.api.errors.networkUnreachable":
    "Impossibile raggiungere il server. Verificare la connessione e riprovare.",
  "plan.api.errors.invalidResponse":
    "Il server ha restituito una risposta inattesa. Riprovare tra qualche istante.",
  "plan.notice.passage.long_route":
    "rotta lunga ({route_nm} nm): {points} punti meteo campionati (~{spacing_nm} nm tra i punti) invece di {requested_nm} nm, per limitare le richieste API.",
  "plan.notice.passage.light_wind":
    "vento debole: velocità minima {min_speed_kn} kn, traversata molto lenta",
  "plan.notice.passage.outdated_forecast":
    "il servizio meteo non risponde: questo calcolo usa l'ultima previsione ricevuta, alle {time} UTC. Ripetetelo un po' più tardi per averne una più recente.",
  "plan.notice.passage.stale_wind":
    "la previsione del vento utilizzata finisce prima di questa rotta: su {nm} nm il calcolo ne mantiene le ultime ore, vecchie al massimo di {gap_h} h. Durata e difficoltà vi sono approssimative. Ripetete il calcolo più vicino alla partenza.",
  "plan.notice.passage.model_fallback":
    "modello {model} senza dati su {fallback_count}/{total} punti (probabilmente fuori copertura); ripiego automatico su {others}",
  "plan.notice.currents.tide_only":
    "corrente generale e deriva delle onde non disponibili su {nm} nm: vi è conteggiata solo la marea, l'orario di arrivo è un po' meno sicuro. Ripetete il calcolo più tardi.",
  "plan.notice.currents.underestimated": "Corrente più forte del previsto ({zones}): vi raggiunge {spring_range} kn nelle sizigie e le nostre fonti ne vedono molta meno. L'orario di arrivo è calcolato con il loro valore, troppo debole. Consultate il portolano o le tavole locali.",
  "plan.notice.currents.unknown": "Corrente sconosciuta ({zones}): nessuna delle nostre fonti vi descrive la corrente reale, l'orario di arrivo vi è calcolato senza corrente. Consultate il portolano o le tavole locali.",
  "plan.notice.currents.unknown_water": "Corrente sconosciuta su {count} tratto/i: il modello di marea non descrive queste acque (fiume oltre il suo dominio, bacino, chiusa), l'orario di arrivo vi è calcolato senza corrente. Consultate il portolano o le tavole locali.",
  "plan.notice.currents.overpowered":
    "corrente più forte della barca: {current_range} kn su {nm} nm, per {speed_range} kn nell'acqua. La rotta tracciata non può essere mantenuta finché dura questa corrente, la durata vi è approssimativa.",
  "plan.notice.complexity.wind.3": "Vento teso: TWS {tws_range} kn su {nm} nm",
  "plan.notice.complexity.wind.4": "Vento forte: TWS {tws_range} kn su {nm} nm",
  "plan.notice.complexity.wind.5": "Vento molto forte: TWS {tws_range} kn su {nm} nm",
  "plan.notice.complexity.wind.3.gusts":
    "Vento teso: TWS {tws_range} kn, raffiche {gust_range} kn su {nm} nm",
  "plan.notice.complexity.wind.4.gusts":
    "Vento forte: TWS {tws_range} kn, raffiche {gust_range} kn su {nm} nm",
  "plan.notice.complexity.wind.5.gusts":
    "Vento molto forte: TWS {tws_range} kn, raffiche {gust_range} kn su {nm} nm",
  "plan.notice.strong_gust": "Forti raffiche: {gust_range} kn su {nm} nm",
  "plan.notice.complexity.sea.3": "Mare molto mosso: Hs {hs_range} m su {nm} nm",
  "plan.notice.complexity.sea.4": "Mare agitato: Hs {hs_range} m su {nm} nm",
  "plan.notice.complexity.sea.5": "Mare molto agitato: Hs {hs_range} m su {nm} nm",
  "plan.notice.complexity.current":
    "Vento contro corrente: su tratti di {nm} nm in totale, corrente opposta al vento, {current_range} kn al massimo, mare corto probabile",
  "plan.notice.complexity.chop_short":
    "Mare corto: Hs {hs_range} m a Tp {tp_range} s su {nm} nm, mare sgradevole",
  "plan.notice.complexity.chop_following":
    "Mare corto di poppa: Hs {hs_range} m a Tp {tp_range} s su {nm} nm",
  "plan.notice.sweep.widened_interval":
    "campionamento allargato a {effective_h} h (invece di {requested_h} h): la rotta conta {segments} tratti, troppi per simulare tante finestre.",
  "plan.notice.sweep.skipped_windows":
    "{skipped} finestra/e ignorata/e per mancanza di copertura meteo (orizzonte superato): mostrate le {kept} restanti.",
  "plan.notice.sweep.no_window_near_eta":
    "nessuna finestra arriva entro ±2 h da target_eta={target_eta}; restituite tutte le {count} finestre",
  "plan.notice.route.departure_moved":
    "La partenza era a terra: è stata spostata di {distance_m} m verso l'acqua libera più vicina.",
  "plan.notice.route.arrival_moved":
    "L'arrivo era a terra: è stato spostato di {distance_m} m verso l'acqua libera più vicina.",
  "plan.notice.route.leg_retraced":
    "La tratta {leg} tagliava la terra: è stata ritracciata in mare, {retraced_nm} nm invece di {straight_nm} nm in linea retta.",
};
