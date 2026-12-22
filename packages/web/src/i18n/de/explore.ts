// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { explore as frExplore } from "../fr/explore";

export const explore: Record<keyof typeof frExplore, string> = {
  // App
  "explore.emptyState.touch":
    "Karte antippen für das Wetter, lange drücken zum Speichern eines Spots",
  "explore.emptyState.click":
    "Karte klicken für das Wetter, Rechtsklick zum Speichern eines Spots",

  // Info button
  "explore.infoButton.title": "Über",

  // Info panel
  "explore.infoPanel.title": "Über OhMyWind",
  "explore.infoPanel.disclaimer.title": "Entscheidungshilfe, kein Navigationsinstrument.",
  "explore.infoPanel.disclaimer.body":
    "OhMyWind ersetzt weder den amtlichen Seewetterbericht noch aktuelle Seekarten noch Ihr eigenes Urteil als Skipper. Modelle liegen manchmal falsch: Die Verantwortung für Ihre Navigation bleibt bei Ihnen.",
  "explore.infoPanel.project.title": "Das Projekt",
  "explore.infoPanel.project.body":
    "OhMyWind macht gutes Seewetter für Segler zugänglich. Die Modelle AROME, ICON, GFS und ECMWF sowie die Daten zu Wellen, Strom und Tiden sind öffentlich und kostenlos. Diese App bringt sie in einer lesbaren Ansicht zusammen, ohne Konto und ohne Installation.",
  "explore.infoPanel.project.link": "Mehr über den Verein Libramer",
  "explore.infoPanel.privacy.title": "Ihre Daten",
  "explore.infoPanel.privacy.body":
    "Kein Tracking, kein Konto, keine Akte über Sie. Ihre Spots und Einstellungen bleiben auf Ihrem Gerät; Wetteranfragen und Routenberechnungen gehen an die in der Datenschutzerklärung aufgeführten Dienste.",
  "explore.infoPanel.privacy.link": "Datenschutzerklärung lesen",
  "explore.infoPanel.privacy.termsLink": "Nutzungsbedingungen lesen",
  "explore.infoPanel.sources.title": "Datenquellen und Methodik",
  "explore.infoPanel.sources.body":
    "Woher die Vorhersagen für Wind, Wellen, Gezeiten und Strömungen stammen, wie der Planer sie kombiniert und wie er die Komplexität eines Törns bewertet.",
  "explore.infoPanel.sources.link": "Die vollständige Methodik lesen",
  "explore.infoPanel.press.title": "In der Presse",
  "explore.infoPanel.press.body":
    "Was die Wassersportpresse über das Projekt geschrieben hat, mit Link zu jedem Artikel.",
  "explore.infoPanel.press.link": "Zum Pressespiegel",
  "explore.infoPanel.licence.title": "Lizenz und Marke",
  "explore.infoPanel.licence.body":
    "Der Code von OhMyWind ist Open Source, unter der <licence>Lizenz AGPL-3.0</licence>. Sie dürfen ihn forken, ändern und weitergeben. Wenn Sie eine geänderte Fassung über das Netz bereitstellen, müssen Sie deren Quelltext veröffentlichen. Der Name „OhMyWind“ ist dagegen als Marke beim INPI angemeldet, und die visuelle Identität (Logo, Symbole) bleibt urheberrechtlich geschützt: Ein Fork erscheint unter eigenem Namen und mit eigenen Symbolen. Einzelheiten in der <trademark>Markenrichtlinie</trademark>.",
  "explore.infoPanel.support.title": "Das Projekt unterstützen",
  "explore.infoPanel.support.body":
    "Wenn Sie diese App so mögen wie ich, sollten Sie wissen, dass es bald eigene Server braucht, um sie am Laufen zu halten. Ich möchte keine Werbung in dieser App. Wenn es Ihnen genauso geht, helfen Sie mir gern dabei.",
  "explore.infoPanel.support.cta": "Auf Ko-fi unterstützen",
  "explore.infoPanel.credits.basemap":
    "Kartengrundlagen: <osm>© OpenStreetMap-Mitwirkende</osm> (Daten unter der Lizenz ODbL), Kacheln <ofm>OpenFreeMap</ofm> nach dem Schema <omt>© OpenMapTiles</omt>. Seezeichen (Tonnen, Baken, Leuchttürme, Feuer): <seamap>© OpenSeaMap-Mitwirkende</seamap>, Kacheln unter der Lizenz CC BY-SA auf OpenStreetMap-Daten. Diese Ebene hilft bei der Vorbereitung, sie ist kein Navigationsdokument: Sie ersetzt weder die amtlichen Seekarten des SHOM noch die Nachrichten für Seefahrer. Ortssuche: <photon>Photon</photon> und Open-Meteo Geocoding, beide auf OpenStreetMap-Daten.",
  "explore.infoPanel.credits.bathymetry":
    "Wassertiefen unter den Wegpunkten: <emodnet>EMODnet Bathymetry</emodnet> (CC BY 4.0), bezogen auf Kartennull wie auf einer Seekarte. Das Gitter misst rund 115 m: Es beantwortet gut „wie viel Wasser auf diesem Schlag“, und es ist blind für den einzelnen Felsen zwischen zwei Gitterpunkten. Nicht für die Navigation verwenden.",

  // Metric pills
  "explore.pills.groupLabel": "Art der Vorhersage",
  "explore.pills.wind": "Wind",
  "explore.pills.waves": "Wellen",
  "explore.pills.tides": "Tiden",
  "explore.pills.currents": "Strom",
  "explore.pills.onLand": "Punkt an Land: keine Wellen, keine Strömung, keine Gezeiten",

  // Wind table
  "explore.windTable.empty": "Für diesen Punkt sind keine Daten verfügbar.",
  "explore.windTable.fallbackTitle":
    "{description} (anstelle von {model} angezeigt, das diesen Punkt nicht abdeckt).",
  "explore.windTable.fallbackBadge": "Fallback von {model}",
  "explore.windTable.unit": "Knoten",
  "explore.windTable.direction": "Richtung",
  "explore.windTable.meanDirection": "Mittlere Richtung der Modelle, aus {dir}°",
  "explore.windTable.spread": "Modelle uneinig: {deg}° Abweichung",
  "explore.timeline.now": "Jetzt",

  // Wind cell
  "explore.windCell.aria.speed": "{speed} Knoten",
  "explore.windCell.aria.speedGusts": "{speed} Knoten, Böen {gusts}",
  "explore.windCell.aria.speedDirection": "{speed} Knoten, Richtung {direction}°",
  "explore.windCell.aria.speedGustsDirection":
    "{speed} Knoten, Böen {gusts}, Richtung {direction}°",

  // Marine table
  "explore.marineTable.row.hs": "Höhe",
  "explore.marineTable.row.direction": "Setzt nach",
  "explore.marineTable.row.waveFrom": "Aus Richtung",
  "explore.marineTable.row.period": "Periode",
  "explore.marineTable.row.tide": "Tide",
  "explore.marineTable.row.current": "Stärke",
  "explore.marineTable.aria.hs": "Hs {value} m",
  "explore.marineTable.aria.hsFrom": "Hs {value} m, aus {dir}°",
  "explore.marineTable.aria.waveDirection": "Wellenrichtung, aus {dir}°",
  "explore.marineTable.aria.currentDirection": "Strom setzt nach {dir}°",
  "explore.marineTable.aria.wavePeriod": "Wellenperiode {value} s",
  "explore.marineTable.aria.tide": "Tide {value} {unit}",
  "explore.marineTable.aria.tideRising": "Tide {value} {unit}, auflaufend",
  "explore.marineTable.aria.tideFalling": "Tide {value} {unit}, ablaufend",
  "explore.marineTable.aria.current": "Strom {value} kn",

  // Hinweis unter der Stromtabelle: die Quelle und die eine Zahl, die sie einordnet
  // The one line of a currents warning; the sentences below are what it
  // unfolds into.
  "explore.marineTable.caveat.tidalGapPass": "Strömungen hier wahrscheinlich falsch · {zone} · Gitter von {size}",
  "explore.marineTable.caveat.tidalGapZone": "Strömungen hier wahrscheinlich falsch · Gitter von {size}",
  "explore.marineTable.caveat.unknownAt": "Strömung hier unbekannt · {zone}",
  "explore.marineTable.unreachable.current": "Unsere Gezeitenatlanten antworten nicht. Strömung des globalen Modells, in Küstennähe oft zu schwach: Versuchen Sie es in einer Minute erneut.",
  "explore.marineTable.unreachable.tide": "Unsere Gezeitenatlanten antworten nicht. Höhe des globalen Modells, bezogen auf den mittleren Meeresspiegel: Versuchen Sie es in einer Minute erneut.",
  "explore.marineTable.caveat.unknown": "Strömung hier unbekannt",
  "explore.marineTable.caveat.method": "Wie die Strömungen berechnet werden",
  "explore.marineTable.caveat.underestimated": "Strömung hier unterschätzt · {zone} · bis zu {kt} kn veröffentlicht",
  "explore.marineTable.tidalGap.pass": "Achtung: Die hier angezeigten Strömungen sind wahrscheinlich falsch. {zone} ist ein Gebiet mit starkem Gezeitenstrom, und die Berechnung verfügt hier nur über ein Gitter von {size}, das ihn nicht auflöst. Wir arbeiten daran, unsere Abdeckung zu erweitern, aber nicht alle Daten sind frei zugänglich.",
  "explore.marineTable.tidalGap.zone": "Achtung: Die hier angezeigten Strömungen sind wahrscheinlich falsch. Der Gezeitenstrom übersteigt hier 1,5 kn, und die Berechnung verfügt nur über ein Gitter von {size}, das ihn nicht auflöst. Wir arbeiten daran, unsere Abdeckung zu erweitern, aber nicht alle Daten sind frei zugänglich.",
  "explore.marineTable.underestimated": "{zone}: Die veröffentlichte Strömung erreicht bei Springtide {kt} kn, unsere Quelle erfasst davon hier nur etwa {percent}\u00a0%. Die tatsächliche Strömung ist also stärker als die angezeigten Werte. Ziehen Sie das Seehandbuch oder örtliche Strömungstafeln zu Rate.",
  "explore.marineTable.unknown.managed": "Strömung hier unbekannt ({zone}): Ein Bauwerk regelt hier Strömung und Wasserstand, nicht die Gezeiten, und keine unserer Quellen beschreibt es. Statt einer falschen Zahl zeigen wir nichts an. Wenden Sie sich an den Betreiber des Bauwerks und ziehen Sie das Seehandbuch zu Rate.",
  "explore.marineTable.unknown.unresolved": "Strömung hier unbekannt: {zone} ist eine Engstelle mit starker Strömung, die das Gitter unserer Quellen nicht erfasst. Statt einer falschen Zahl zeigen wir nichts an. Ziehen Sie örtliche Strömungstafeln oder das Seehandbuch zu Rate.",
  "explore.marineTable.unknown.non_tidal": "Strömung hier unbekannt ({zone}): Die Strömung hängt hier von etwas anderem als den Gezeiten ab (Abfluss, Wind), das keine unserer Quellen beschreibt. Statt einer falschen Zahl zeigen wir nichts an. Ziehen Sie das Seehandbuch zu Rate.",
  "explore.marineTable.unknown.model_edge": "Strömung hier unbekannt: Das Gezeitenmodell beschreibt dieses Gewässer nicht (Fluss jenseits seines Gebiets, Becken, Schleuse), und keine unserer anderen Quellen erfasst es. Statt einer falschen Zahl zeigen wir nichts an. Ziehen Sie das Seehandbuch oder örtliche Gezeitentafeln zu Rate.",
  "explore.marineTable.sources": "Quellen",
  "explore.marineTable.currentSource.smoc":
    "Globales Modell, 8-km-Gitter: Tide, Zirkulation, Wind und Wellen zusammen, zu grob für die Passagen.",
  "explore.marineTable.currentSource.marc": "Nur Gezeitenstrom, Gitter {res}: ohne Wind und allgemeine Strömung.",
  "explore.marineTable.currentSource.shom": "Nur Gezeitenstrom, berechnet (SHOM-Atlas), Punkt in {m} m: ohne Wind und allgemeine Strömung.",
  "explore.marineTable.currentSource.shomClose": "Nur Gezeitenstrom, genau hier berechnet (SHOM-Atlas): ohne Wind und allgemeine Strömung.",
  "explore.marineTable.currentSource.shomNoDistance":
    "Nur Gezeitenstrom, am nächsten Punkt berechnet (SHOM-Atlas): ohne Wind und allgemeine Strömung.",

  // Tide curve
  "explore.tideChart.curve": "Tidenkurve",
  "explore.tideChart.datum.zh": "Höhen über Kartennull (ZH), keine Wassertiefen: zur Kartentiefe addieren.",
  "explore.tideChart.datum.msl": "Höhen bezogen auf den mittleren Meeresspiegel (MSL), keine Wassertiefen.",

  // Onboarding
  "explore.onboarding.title": "Eine Route planen?",
  "explore.onboarding.body":
    "Um einen Weg zwischen zwei Spots zu zeichnen und die Dauer abzuschätzen, öffnen Sie das Menü und wählen Sie Planen.",
  "explore.onboarding.dismiss": "Verstanden",

  // Spot search
  "explore.spotSearch.label": "Ort suchen",
  "explore.spotSearch.placeholder": "Hafen, Kap, Fahrwasser oder Koordinaten",
  "explore.spotSearch.results": "Suchergebnisse",
  "explore.spotSearch.searching": "Suche...",
  "explore.spotSearch.failed": "Suche nicht verfügbar. Prüfen Sie Ihre Verbindung.",
  "explore.spotSearch.empty": "Kein Ort gefunden.",
  "explore.spotSearch.goToPosition": "Zu dieser Position springen",
  "explore.spotSearch.mySpots": "Meine Spots",
  "explore.spotSearch.clear": "Suche löschen",

  // Spot dialogs
  "explore.spotDialogs.options": "Spot-Optionen",
  "explore.spotDialogs.rename": "Umbenennen",
  "explore.spotDialogs.delete": "Löschen",
  "explore.spotDialogs.renameTitle": "Spot umbenennen",
  "explore.spotDialogs.createTitle": "Neuer Spot",
  "explore.spotDialogs.nameLabel": "Name des Spots",
  "explore.spotDialogs.create": "Erstellen",

  // Locate button
  "explore.locate.label": "Auf meine Position zentrieren",
  "explore.locate.dismiss": "Diese Meldung schließen",

  // Zoom buttons
  "explore.zoom.group": "Kartenzoom",
  "explore.zoom.in": "Vergrößern",
  "explore.zoom.out": "Verkleinern",

  // Geolocation
  "explore.geoloc.denied":
    "Standort abgelehnt. Erlauben Sie die Standortbestimmung in den Einstellungen Ihres Browsers.",
  "explore.geoloc.unavailable":
    "Standort nicht verfügbar. Prüfen Sie, ob die Standortbestimmung auf Ihrem Gerät aktiviert ist.",
  "explore.geoloc.timeout": "Der Standort braucht zu lange. Versuchen Sie es erneut.",

  // Place results
  "explore.places.saved": "Gespeicherter Spot",
  "explore.places.distanceUnderOne": "weniger als 1 nm entfernt",
  "explore.places.distance": "{value} nm entfernt",

  // Coordinates typed into the search box
  "explore.coordinates.north": "N",
  "explore.coordinates.south": "S",
  "explore.coordinates.east": "E",
  "explore.coordinates.west": "W",

  // Place kinds returned by the geocoder
  "explore.geocoding.context": "{feature}, {admin}",
  "explore.geocoding.feature.fairway": "Fahrwasser",
  "explore.geocoding.feature.strait": "Meerenge",
  "explore.geocoding.feature.cape": "Kap",
  "explore.geocoding.feature.bay": "Bucht",
  "explore.geocoding.feature.reef": "Riff",
  "explore.geocoding.feature.shoal": "Untiefe",
  "explore.geocoding.feature.peninsula": "Halbinsel",
  "explore.geocoding.feature.beach": "Strand",
  "explore.geocoding.feature.island": "Insel",
  "explore.geocoding.feature.islet": "Eiland",
  "explore.geocoding.feature.archipelago": "Archipel",

  // Modèles météo : la note sous le tableau du vent quand un modèle
  // affiché ne couvre pas le point et qu'un ignoré le remplace.
  "explore.windTable.coverageNote":
    "{model} deckt diesen Punkt nicht ab: {fallback} ersetzt es (↳). Anderes Modell wählen: {settings} › {view}.",
};
