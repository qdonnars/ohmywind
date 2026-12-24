// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { plan as frPlan } from "../fr/plan";

export const plan: Record<keyof typeof frPlan, string> = {
  // ── PlanPage ──────────────────────────────────────────────────────────────
  "plan.page.urlError.title": "Ungültige URL",
  "plan.page.urlError.back": "← Wetter erkunden",
  "plan.page.hint.placeStart.click": "Klicken, um die Abfahrt zu setzen",
  "plan.page.hint.placeStart.touch": "Tippen, um die Abfahrt zu setzen",
  "plan.page.hint.drawRoute.click": "Klicken, um Ihre Route zu zeichnen",
  "plan.page.hint.drawRoute.touch": "Tippen, um Ihre Route zu zeichnen",
  "plan.panel.resize": "Panelgröße ändern",

  // ── Totals: panel block and mobile strip ──────────────────────────────────
  "plan.hero.distance": "Distanz",
  "plan.hero.duration": "Dauer",
  "plan.hero.arrival": "Ankunft",

  // ── Segment bar, under the totals ─────────────────────────────────────────
  "plan.segmentBar.groupLabel": "Abschnitte des Törns, ein Klick öffnet den Abschnitt",
  "plan.segmentBar.progressLabel": "Windverteilung je Segment",
  "plan.segmentBar.stepLabel":
    "Teilstrecke {from}→{to}, Abschnitt {index} von {total}, {start} → {end}, {tws} kn",
  "plan.segmentBar.timeLabel": "{start} → {end}, {tws} kn",

  // ── Panel states ──────────────────────────────────────────────────────────
  "plan.states.empty.title": "Zeichnen Sie Ihre Route",
  "plan.states.empty.body.click":
    "Klicken Sie auf die Karte, um Abfahrt und Ankunft zu setzen. Danach können Sie den Törn berechnen und dann andere Abfahrten oder andere Routen vergleichen.",
  "plan.states.empty.body.touch":
    "Tippen Sie auf die Karte, um Abfahrt und Ankunft zu setzen. Danach können Sie den Törn berechnen und dann andere Abfahrten oder andere Routen vergleichen.",
  "plan.states.error.title": "Fehler",
  "plan.states.computing.title": "Berechnung läuft",
  "plan.states.computing.slow":
    "Es dauert länger als sonst. Vielleicht wacht der Server gerade auf, das braucht ein bis zwei Minuten, oder Ihre Verbindung ist langsam.",
  "plan.states.waking.title": "Der Wetterserver wacht auf",
  "plan.states.waking.body":
    "Er war im Ruhezustand: die Berechnung startet in {seconds} s von selbst neu (Versuch {attempt} von {max}).",
  "plan.states.waking.retryNow": "Jetzt erneut versuchen",
  "plan.recap.edit": "Ändern",

  // ── Mode picker and time anchor ───────────────────────────────────────────
  "plan.timeAnchor.tablist": "Zeitbezug",
  "plan.timeAnchor.departure.title": "Abfahrt festlegen",
  "plan.timeAnchor.departure.sub": "Die Fahrtzeit verstehen",
  "plan.timeAnchor.arrival.title": "Ankunft festlegen",
  "plan.timeAnchor.arrival.sub": "Wann spätestens ablegen?",

  // ── Steps of a leg ────────────────────────────────────────────────────────
  "plan.steps.stepLabel": "Abschnitt {index} von {total}, {time}",
  "plan.steps.wholeLeg": "Ganze Teilstrecke",
  "plan.steps.all": "Gesamt",
  "plan.steps.table.label": "Abschnitte der Teilstrecke, Stunde für Stunde",
  "plan.steps.prev": "Vorheriger Abschnitt",
  "plan.steps.next": "Nächster Abschnitt",
  "plan.steps.more": "Weitere Abschnitte anzeigen",
  "plan.steps.swipeHint": "Wischen Sie nach links, um jeden Abschnitt zu sehen",
  "plan.steps.carousel": "Karussell",
  "plan.steps.carouselLabel": "Teilstrecke im Detail, Abschnitt für Abschnitt",

  // ── Map ───────────────────────────────────────────────────────────────────
  "plan.map.waypoint.remove": "Diesen Wegpunkt entfernen",
  "plan.map.waypoint.removed": "Wegpunkt {n} entfernt",
  "plan.map.waypoint.undo": "Rückgängig",
  "plan.map.windScale": "Windskala der Route, in Knoten: {bounds}",

  // ── Aktionen des Plans auf der Karte (Telefon) ────────────────────────────
  "plan.actions.compare": "Vergleichen",
  "plan.actions.newRoute": "Neue Route",
  "plan.actions.slotsSub": "Gleiche Route, andere Zeiten",
  "plan.actions.tracksSub": "Gleiche Zeit, andere Route",
  "plan.stale.title": "Die Route hat sich geändert",
  "plan.stale.body": "Dauer und Bedingungen sind zu aktualisieren.",
  "plan.results.refresh": "Aktualisieren",
  "plan.toast.routeCleared": "Route gelöscht",
  "plan.toast.routeRestored": "Route wiederhergestellt",
  // ── Eine andere Route (Telefon) ───────────────────────────────────────────
  "plan.tracks.intro": "Tippen Sie auf eine Option, um sie auf der Karte zu sehen, und <b>übernehmen Sie dann die passende</b>.",
  "plan.tracks.pending": "ausgewählt",
  "plan.tracks.vsPlan": "Im Vergleich zum Plan:",
  "plan.tracks.earlier": "{time} früher",
  "plan.tracks.later": "{time} später",
  "plan.tracks.back": "Zurück zum Plan",
  "plan.tracks.retain": "Option {n} übernehmen",
  "plan.tracks.retainNamed": "„{name}“ übernehmen",
  "plan.toast.optionKept": "Option {n} übernommen",
  "plan.toast.namedOptionKept": "Route übernommen: {name}",
  "plan.toast.optionRestored": "Vorherige Route wiederhergestellt",
  // ── Andere Abfahrten (Telefon) ────────────────────────────────────────────
  "plan.departures.frozenRoute": "Route fest",
  "plan.departures.legs.one": "{count} Teilstrecke",
  "plan.departures.legs.other": "{count} Teilstrecken",
  "plan.departures.pending": "ausgewählt",
  "plan.departures.shorter": "{time} kürzer",
  "plan.departures.longer": "{time} länger",
  "plan.departures.retain": "{time} übernehmen",
  "plan.toast.departureKept": "Abfahrt {time} übernommen",
  "plan.toast.departureRestored": "Vorherige Abfahrt wiederhergestellt",

  // ── Comparison window validation ──────────────────────────────────────────
  "plan.sweep.errors.missingWindow": "Geben Sie ein Abfahrtsfenster an.",
  "plan.sweep.errors.invalidDates": "Ungültige Datumsangaben.",
  "plan.sweep.errors.latestBeforeEarliest":
    "Das „spätestens“ muss nach dem „frühestens“ liegen.",
  "plan.sweep.errors.beyondHorizon":
    "Die Vorhersage ist nur über {days} Tage verlässlich. Wählen Sie ein früheres Datum.",
  "plan.sweep.errors.tooManyWindows":
    "Zu viele Fenster zum Vergleichen ({windows}). Verkleinern Sie das Fenster oder vergrößern Sie die Schrittweite.",

  // ── URL parsing ───────────────────────────────────────────────────────────
  "plan.url.errors.tooFewWaypoints": "Mindestens 2 Wegpunkte erforderlich",
  "plan.url.errors.invalidWaypoint": 'ungültiger Wegpunkt: "{value}"',
  "plan.url.errors.latitudeOutOfRange": "Breitengrad außerhalb des Bereichs: {value}",
  "plan.url.errors.longitudeOutOfRange": "Längengrad außerhalb des Bereichs: {value}",
  "plan.url.errors.invalidWaypoints": "Ungültige Wegpunkte: {detail}",

  // ── Passage API errors ────────────────────────────────────────────────────
  "plan.api.errors.retryDelay.vague": "Warten Sie einige Minuten, bevor Sie neu starten.",
  "plan.api.errors.retryDelay.seconds.one": "Warten Sie {count} Sekunde, bevor Sie neu starten.",
  "plan.api.errors.retryDelay.seconds.other": "Warten Sie {count} Sekunden, bevor Sie neu starten.",
  "plan.api.errors.retryDelay.minutes.one": "Warten Sie {count} Minute, bevor Sie neu starten.",
  "plan.api.errors.retryDelay.minutes.other": "Warten Sie {count} Minuten, bevor Sie neu starten.",
  "plan.api.errors.serverStatus": "Serverfehler {status}",
  "plan.api.errors.forecastHorizon":
    "Der Wetterdienst konnte diesen Zeitraum nicht abdecken. Wählen Sie ein näheres Datum (bis etwa 10 Tage, je nach Modell). Damit Ihre Planung erhalten bleibt, laden Sie die Seite erst neu, wenn Sie das Datum angepasst haben.",
  "plan.api.errors.noModelCovered":
    "Kein Wettermodell liefert Wind für einen Teil dieser Route, die vermutlich außerhalb ihres Abdeckungsgebiets liegt. Prüfen Sie die Lage der Wegpunkte und starten Sie die Berechnung dann erneut.",
  "plan.api.errors.tooFewWaypoints":
    "Setzen Sie mindestens 2 Wegpunkte auf die Karte, um eine Route zu berechnen.",
  "plan.api.errors.waypointOutOfRange":
    "Ein Wegpunkt liegt außerhalb gültiger Koordinaten. Setzen Sie ihn erneut auf die Karte.",
  "plan.api.errors.tooManyWaypoints":
    "Zu viele Wegpunkte auf dieser Route. Entfernen Sie einige, um sie zu vereinfachen.",
  "plan.api.errors.routeTooLong":
    "Diese Route ist zu lang, um sie in einem Stück zu planen. Teilen Sie die Reise in mehrere Etappen auf und planen Sie sie einzeln.",
  "plan.api.errors.rateLimited": "Zu viele Berechnungen kurz hintereinander gestartet. {delay}",
  "plan.api.errors.unknownArchetype":
    "Unbekannter Bootstyp. Wählen Sie einen Bootstyp aus der Liste.",
  "plan.api.errors.invalidDatetime":
    "Ungültiges Datum. Prüfen Sie das Format der Datumsfelder.",
  "plan.api.errors.naiveDatetime": "Die Ankunftszeit muss die Zeitzone enthalten.",
  "plan.api.errors.sweepTooLarge":
    "Zu viele Fenster zum Vergleichen. Verkleinern Sie das Fenster oder vergrößern Sie den Abtastschritt.",
  "plan.api.errors.upstreamTimeout":
    "Der Wetterdienst hat zu lange für die Antwort gebraucht. Versuchen Sie es in Kürze erneut.",
  "plan.api.errors.upstreamRateLimited":
    "Der Wetterdienst drosselt vorübergehend unsere Anfragen. Das liegt nicht an Ihrer Nutzung, versuchen Sie es in einigen Minuten erneut.",
  "plan.api.errors.upstreamUnavailable":
    "Der Server ist derzeit nicht erreichbar, vielleicht startet er gerade neu. {delay}",
  "plan.api.errors.bodyTooLarge":
    "Die Route ist zu detailliert, um gesendet zu werden. Entfernen Sie einige Wegpunkte oder verkürzen Sie den Zeitraum.",
  "plan.api.errors.invalidForecastCache":
    "Die vom Browser vorbereiteten Wetterdaten wurden abgelehnt. Versuchen Sie es erneut: Die Berechnung startet dann mit den Daten des Servers.",
  "plan.api.errors.serverUnavailable":
    "Der Wetterserver ist nicht verfügbar. Versuchen Sie es in Kürze erneut.",
  "plan.api.errors.networkUnreachable":
    "Der Server ist nicht erreichbar. Prüfen Sie Ihre Verbindung und versuchen Sie es erneut.",
  "plan.api.errors.invalidResponse":
    "Der Server hat eine unerwartete Antwort geliefert. Versuchen Sie es in Kürze erneut.",
  "plan.notice.passage.long_route":
    "lange Route ({route_nm} nm): {points} Wetterpunkte abgetastet (~{spacing_nm} nm Abstand) statt alle {requested_nm} nm, um API-Anfragen zu begrenzen.",
  "plan.notice.passage.light_wind":
    "schwacher Wind: Mindestgeschwindigkeit {min_speed_kn} kn, sehr langsame Passage",
  "plan.notice.passage.outdated_forecast":
    "der Wetterdienst antwortet nicht: Diese Berechnung nutzt die letzte empfangene Vorhersage, von {time} UTC. Berechnen Sie etwas später neu, um eine aktuellere zu erhalten.",
  "plan.notice.passage.stale_wind":
    "die verwendete Windvorhersage endet vor dieser Route: Auf {nm} nm rechnet die Planung mit ihren letzten Stunden weiter, die bis zu {gap_h} h alt sind. Dauer und Schwierigkeit sind dort nur ungefähr. Berechnen Sie die Route kurz vor der Abfahrt neu.",
  "plan.notice.passage.model_fallback":
    "Modell {model} ohne Daten an {fallback_count}/{total} Punkten (vermutlich außerhalb der Abdeckung); automatischer Rückgriff auf {others}",
  "plan.notice.currents.tide_only":
    "allgemeine Strömung und Wellendrift auf {nm} nm nicht verfügbar: Dort zählen nur die Gezeiten, die Ankunftszeit ist etwas weniger sicher. Berechnen Sie die Route später neu.",
  "plan.notice.currents.underestimated": "Strömung stärker als angesagt ({zones}): Sie erreicht dort bei Springtide {spring_range} kn, unsere Quellen erfassen deutlich weniger. Die Ankunftszeit wird mit deren zu schwachem Wert berechnet. Ziehen Sie das Seehandbuch oder örtliche Gezeitentafeln zu Rate.",
  "plan.notice.currents.unknown": "Strömung unbekannt ({zones}): Keine unserer Quellen beschreibt dort die tatsächliche Strömung, die Ankunftszeit wird dort ohne Strömung berechnet. Ziehen Sie das Seehandbuch oder örtliche Gezeitentafeln zu Rate.",
  "plan.notice.currents.unknown_water": "Strömung unbekannt auf {count} Abschnitt(en): Das Gezeitenmodell beschreibt dieses Gewässer nicht (Fluss jenseits seines Gebiets, Becken, Schleuse), die Ankunftszeit wird dort ohne Strömung berechnet. Ziehen Sie das Seehandbuch oder örtliche Gezeitentafeln zu Rate.",
  "plan.notice.currents.overpowered":
    "Strömung stärker als das Boot: {current_range} kn auf {nm} nm, bei {speed_range} kn Fahrt durchs Wasser. Die gezeichnete Route lässt sich nicht halten, solange diese Strömung anhält, die Dauer ist dort nur ungefähr.",
  "plan.notice.complexity.wind.3": "Frischer Wind: TWS {tws_range} kn auf {nm} nm",
  "plan.notice.complexity.wind.4": "Starker Wind: TWS {tws_range} kn auf {nm} nm",
  "plan.notice.complexity.wind.5": "Sehr starker Wind: TWS {tws_range} kn auf {nm} nm",
  "plan.notice.complexity.wind.3.gusts":
    "Frischer Wind: TWS {tws_range} kn, Böen {gust_range} kn auf {nm} nm",
  "plan.notice.complexity.wind.4.gusts":
    "Starker Wind: TWS {tws_range} kn, Böen {gust_range} kn auf {nm} nm",
  "plan.notice.complexity.wind.5.gusts":
    "Sehr starker Wind: TWS {tws_range} kn, Böen {gust_range} kn auf {nm} nm",
  "plan.notice.strong_gust": "Starke Böen: {gust_range} kn auf {nm} nm",
  "plan.notice.complexity.sea.3": "Mäßig bewegte See: Hs {hs_range} m auf {nm} nm",
  "plan.notice.complexity.sea.4": "Grobe See: Hs {hs_range} m auf {nm} nm",
  "plan.notice.complexity.sea.5": "Hohe See: Hs {hs_range} m auf {nm} nm",
  "plan.notice.complexity.current":
    "Wind gegen Strom: auf Teilstrecken von insgesamt {nm} nm Strom gegen den Wind, {current_range} kn in der Spitze, kabbelige See wahrscheinlich",
  "plan.notice.complexity.chop_short":
    "Kurze Kabbelsee: Hs {hs_range} m bei Tp {tp_range} s auf {nm} nm, unangenehme See",
  "plan.notice.complexity.chop_following":
    "Mitlaufende Kabbelsee: Hs {hs_range} m bei Tp {tp_range} s auf {nm} nm",
  "plan.notice.sweep.widened_interval":
    "Abtastung auf alle {effective_h} h erweitert (statt {requested_h} h): die Route hat {segments} Abschnitte, zu viele, um so viele Zeitfenster zu simulieren.",
  "plan.notice.sweep.skipped_windows":
    "{skipped} Zeitfenster ohne Wetterabdeckung übersprungen (Horizont überschritten): die restlichen {kept} werden angezeigt.",
  "plan.notice.sweep.no_window_near_eta":
    "kein Zeitfenster kommt innerhalb von ±2 h um target_eta={target_eta} an; alle {count} Zeitfenster zurückgegeben",
  "plan.notice.route.departure_moved":
    "Der Start lag an Land: Er wurde um {distance_m} m zum nächsten offenen Wasser verschoben.",
  "plan.notice.route.arrival_moved":
    "Das Ziel lag an Land: Es wurde um {distance_m} m zum nächsten offenen Wasser verschoben.",
  "plan.notice.route.leg_retraced":
    "Teilstrecke {leg} führte über Land: Sie wurde auf See neu gezogen, {retraced_nm} nm statt {straight_nm} nm in gerader Linie.",
};
