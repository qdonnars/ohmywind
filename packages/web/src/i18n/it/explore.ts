// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { explore as frExplore } from "../fr/explore";

export const explore: Record<keyof typeof frExplore, string> = {
  // App
  "explore.emptyState.touch": "Toccare la mappa per il meteo, tenere premuto per salvare uno spot",
  "explore.emptyState.click": "Cliccare sulla mappa per il meteo, clic destro per salvare uno spot",

  // Info button
  "explore.infoButton.title": "Informazioni",

  // Info panel
  "explore.infoPanel.title": "Informazioni su OhMyWind",
  "explore.infoPanel.disclaimer.title":
    "Un supporto alla decisione, non uno strumento di navigazione.",
  "explore.infoPanel.disclaimer.body":
    "OhMyWind non sostituisce né il bollettino meteo marino ufficiale, né carte aggiornate, né il suo giudizio di skipper. I modelli a volte sbagliano: la responsabilità della navigazione resta sua.",
  "explore.infoPanel.project.title": "Il progetto",
  "explore.infoPanel.project.body":
    "OhMyWind rende accessibile ai velisti un meteo marino di qualità. I modelli AROME, ICON, GFS, ECMWF e i dati di onde, correnti e maree sono pubblici e gratuiti. Questa app li riunisce in una vista leggibile, senza account né installazione.",
  "explore.infoPanel.project.link": "Scoprire l'associazione Libramer",
  "explore.infoPanel.privacy.title": "I suoi dati",
  "explore.infoPanel.privacy.body":
    "Nessun tracciamento, nessun account, nessuna schedatura che la riguardi. I suoi spot e le sue impostazioni restano sul dispositivo; le richieste meteo e i calcoli di rotta vanno ai servizi elencati nell'informativa sulla privacy.",
  "explore.infoPanel.privacy.link": "Leggere l'informativa sulla privacy",
  "explore.infoPanel.privacy.termsLink": "Leggere le condizioni d'uso",
  "explore.infoPanel.sources.title": "Fonti dei dati e metodologia",
  "explore.infoPanel.sources.body":
    "Da dove vengono le previsioni di vento, onde, maree e correnti, come il pianificatore le combina e come valuta la complessità di una traversata.",
  "explore.infoPanel.sources.link": "Vedere la metodologia completa",
  "explore.infoPanel.press.title": "Sulla stampa",
  "explore.infoPanel.press.body":
    "Cosa ha scritto la stampa nautica sul progetto, con il link a ogni articolo.",
  "explore.infoPanel.press.link": "Vedere la rassegna stampa",
  "explore.infoPanel.licence.title": "Licenza e marchio",
  "explore.infoPanel.licence.body":
    "Il codice di OhMyWind è open source, sotto <licence>licenza AGPL-3.0</licence>. È possibile forkarlo, modificarlo e ridistribuirlo. Chi espone in rete una versione modificata ne deve pubblicare i sorgenti. Il nome «OhMyWind», invece, è oggetto di un deposito di marchio presso l'INPI, e l'identità visiva (logo, icone) resta protetta dal diritto d'autore: un fork si pubblica con un proprio nome e proprie icone. Dettagli nella <trademark>politica di marchio</trademark>.",
  "explore.infoPanel.support.title": "Sostenere il progetto",
  "explore.infoPanel.support.body":
    "Se questa app le piace quanto piace a me, sappia che presto serviranno server dedicati per mantenerla in vita. Non ho voglia di mettere pubblicità in questa app. Se nemmeno lei ne ha voglia, non esiti ad aiutarmi.",
  "explore.infoPanel.support.cta": "Sostenere su Ko-fi",
  "explore.infoPanel.credits.basemap":
    "Sfondi cartografici: <osm>© i contributori di OpenStreetMap</osm> (dati con licenza ODbL), tile <ofm>OpenFreeMap</ofm> sullo schema <omt>© OpenMapTiles</omt>. Segnalamenti marittimi (boe, mede, fari, fanali): <seamap>© i contributori di OpenSeaMap</seamap>, tile con licenza CC BY-SA su dati OpenStreetMap. Questo livello è un aiuto alla preparazione, non un documento di navigazione: non sostituisce né le carte ufficiali dello SHOM né gli avvisi ai naviganti. Ricerca di luoghi: <photon>Photon</photon> e Open-Meteo Geocoding, entrambi su dati OpenStreetMap.",
  "explore.infoPanel.credits.bathymetry":
    "Fondali sotto i waypoint: <emodnet>EMODnet Bathymetry</emodnet> (CC BY 4.0), riferiti al livello di riferimento delle carte come su una carta nautica. La griglia è di circa 115 m: risponde bene alla domanda «quanta acqua c'è su questa tratta», ed è cieca allo scoglio isolato tra due nodi. Da non utilizzare per la navigazione.",

  // Metric pills
  "explore.pills.groupLabel": "Tipo di previsione",
  "explore.pills.wind": "Vento",
  "explore.pills.waves": "Onde",
  "explore.pills.tides": "Maree",
  "explore.pills.currents": "Correnti",
  "explore.pills.onLand": "Punto a terra: niente onde, corrente o marea",

  // Wind table
  "explore.windTable.empty": "Nessun dato disponibile per questo punto.",
  "explore.windTable.fallbackTitle":
    "{description} (visualizzato al posto di {model}, che non copre questo punto).",
  "explore.windTable.fallbackBadge": "fallback da {model}",
  "explore.windTable.unit": "nodi",
  "explore.windTable.direction": "Direzione",
  "explore.windTable.meanDirection": "Direzione media dei modelli, da {dir}°",
  "explore.windTable.spread": "Modelli in disaccordo: scarto di {deg}°",
  "explore.timeline.now": "Ora",

  // Wind cell
  "explore.windCell.aria.speed": "{speed} nodi",
  "explore.windCell.aria.speedGusts": "{speed} nodi, raffiche {gusts}",
  "explore.windCell.aria.speedDirection": "{speed} nodi, direzione {direction}°",
  "explore.windCell.aria.speedGustsDirection":
    "{speed} nodi, raffiche {gusts}, direzione {direction}°",

  // Marine table
  "explore.marineTable.row.hs": "Altezza",
  "explore.marineTable.row.direction": "Verso",
  "explore.marineTable.row.waveFrom": "Provenienza",
  "explore.marineTable.row.period": "Periodo",
  "explore.marineTable.row.tide": "Marea",
  "explore.marineTable.row.current": "Velocità",
  "explore.marineTable.aria.hs": "Hs {value} m",
  "explore.marineTable.aria.hsFrom": "Hs {value} m, proveniente da {dir}°",
  "explore.marineTable.aria.waveDirection": "Direzione delle onde, proveniente da {dir}°",
  "explore.marineTable.aria.currentDirection": "Corrente diretta verso {dir}°",
  "explore.marineTable.aria.wavePeriod": "Periodo delle onde {value} s",
  "explore.marineTable.aria.tide": "Marea {value} {unit}",
  "explore.marineTable.aria.tideRising": "Marea {value} {unit}, montante",
  "explore.marineTable.aria.tideFalling": "Marea {value} {unit}, calante",
  "explore.marineTable.aria.current": "Corrente {value} kn",

  // Nota sotto la tabella delle correnti: la fonte e il numero che la qualifica
  // The one line of a currents warning; the sentences below are what it
  // unfolds into.
  "explore.marineTable.caveat.tidalGapPass": "Correnti probabilmente sbagliate qui · {zone} · maglia di {size}",
  "explore.marineTable.caveat.tidalGapZone": "Correnti probabilmente sbagliate qui · maglia di {size}",
  "explore.marineTable.caveat.unknownAt": "Corrente sconosciuta qui · {zone}",
  "explore.marineTable.unreachable.current": "I nostri atlanti di marea non rispondono. Corrente del modello globale, spesso troppo debole vicino alla costa: riprovi tra un minuto.",
  "explore.marineTable.unreachable.tide": "I nostri atlanti di marea non rispondono. Altezza del modello globale, intorno al livello medio del mare: riprovi tra un minuto.",
  "explore.marineTable.caveat.unknown": "Corrente sconosciuta qui",
  "explore.marineTable.caveat.method": "Come sono calcolate le correnti",
  "explore.marineTable.caveat.underestimated": "Corrente sottostimata qui · {zone} · fino a {kt} kn pubblicati",
  "explore.marineTable.tidalGap.pass": "Attenzione: le correnti indicate qui sono probabilmente sbagliate. {zone} è una zona di forte corrente di marea e il calcolo dispone qui solo di una maglia di {size}, che non la vede. Stiamo lavorando per estendere la copertura, ma non tutti i dati sono in libero accesso.",
  "explore.marineTable.tidalGap.zone": "Attenzione: le correnti indicate qui sono probabilmente sbagliate. La corrente di marea supera qui 1,5 kn e il calcolo dispone solo di una maglia di {size}, che non la vede. Stiamo lavorando per estendere la copertura, ma non tutti i dati sono in libero accesso.",
  "explore.marineTable.underestimated": "{zone}: la corrente pubblicata raggiunge {kt} kn nelle sizigie e la nostra fonte ne vede qui solo circa il {percent}\u00a0%. La corrente reale è quindi più forte dei valori mostrati. Consultate il portolano o le tavole di corrente locali.",
  "explore.marineTable.unknown.managed": "Corrente sconosciuta qui ({zone}): un'opera regola le correnti e il livello, non la marea, e nessuna delle nostre fonti la descrive. Piuttosto che un numero sbagliato, non mostriamo nulla. Consultate il gestore dell'opera e il portolano.",
  "explore.marineTable.unknown.unresolved": "Corrente sconosciuta qui: {zone} è un passaggio di forte corrente che la maglia delle nostre fonti non vede. Piuttosto che un numero sbagliato, non mostriamo nulla. Consultate le tavole di corrente locali o il portolano.",
  "explore.marineTable.unknown.non_tidal": "Corrente sconosciuta qui ({zone}): la corrente dipende da altro che dalla marea (portata, vento), che nessuna delle nostre fonti descrive. Piuttosto che un numero sbagliato, non mostriamo nulla. Consultate il portolano.",
  "explore.marineTable.unknown.model_edge": "Corrente sconosciuta qui: il modello di marea non descrive queste acque (fiume oltre il suo dominio, bacino, chiusa) e nessuna delle nostre altre fonti le vede. Piuttosto che un numero sbagliato, non mostriamo nulla. Consultate il portolano o le tavole locali.",
  "explore.marineTable.sources": "Fonti",
  "explore.marineTable.currentSource.smoc":
    "Modello globale, griglia di 8 km: marea, circolazione, vento e onde insieme, troppo grossolano per i passaggi.",
  "explore.marineTable.currentSource.marc": "Solo corrente di marea, griglia {res}: né vento né corrente generale.",
  "explore.marineTable.currentSource.shom": "Solo corrente di marea, calcolata (atlante SHOM), punto a {m} m: né vento né corrente generale.",
  "explore.marineTable.currentSource.shomClose": "Solo corrente di marea, calcolata proprio qui (atlante SHOM): né vento né corrente generale.",
  "explore.marineTable.currentSource.shomNoDistance":
    "Solo corrente di marea, calcolata al punto più vicino (atlante SHOM): né vento né corrente generale.",

  // Tide curve
  "explore.tideChart.curve": "Curva di marea",
  "explore.tideChart.datum.zh": "Altezze sopra lo zero delle carte nautiche (ZH), non profondità: da sommare al fondale della carta.",
  "explore.tideChart.datum.msl": "Altezze rispetto al livello medio del mare (MSL), non profondità.",

  // Onboarding
  "explore.onboarding.title": "Pianificare una rotta?",
  "explore.onboarding.body":
    "Per tracciare un percorso tra due spot e stimarne la durata, aprire il menu e scegliere Pianificare.",
  "explore.onboarding.dismiss": "Capito",

  // Spot search
  "explore.spotSearch.label": "Cercare un luogo",
  "explore.spotSearch.placeholder": "Porto, capo, canale o coordinate",
  "explore.spotSearch.results": "Risultati della ricerca",
  "explore.spotSearch.searching": "Ricerca in corso...",
  "explore.spotSearch.failed": "Ricerca non disponibile. Verificare la connessione.",
  "explore.spotSearch.empty": "Nessun luogo trovato.",
  "explore.spotSearch.goToPosition": "Andare a questa posizione",
  "explore.spotSearch.mySpots": "I miei spot",
  "explore.spotSearch.clear": "Cancellare la ricerca",

  // Spot dialogs
  "explore.spotDialogs.options": "Opzioni dello spot",
  "explore.spotDialogs.rename": "Rinominare",
  "explore.spotDialogs.delete": "Eliminare",
  "explore.spotDialogs.renameTitle": "Rinominare lo spot",
  "explore.spotDialogs.createTitle": "Nuovo spot",
  "explore.spotDialogs.nameLabel": "Nome dello spot",
  "explore.spotDialogs.create": "Creare",

  // Locate button
  "explore.locate.label": "Centrare sulla mia posizione",
  "explore.locate.dismiss": "Chiudere questo messaggio",

  // Zoom buttons
  "explore.zoom.group": "Zoom della mappa",
  "explore.zoom.in": "Ingrandire",
  "explore.zoom.out": "Ridurre",

  // Geolocation
  "explore.geoloc.denied":
    "Posizione rifiutata. Autorizzare la geolocalizzazione nelle impostazioni del browser.",
  "explore.geoloc.unavailable":
    "Posizione non disponibile. Verificare che la geolocalizzazione sia attiva sul dispositivo.",
  "explore.geoloc.timeout": "La posizione impiega troppo tempo ad arrivare. Riprovare.",

  // Place results
  "explore.places.saved": "Spot salvato",
  "explore.places.distanceUnderOne": "a meno di 1 nm",
  "explore.places.distance": "a {value} nm",

  // Coordinates typed into the search box
  "explore.coordinates.north": "N",
  "explore.coordinates.south": "S",
  "explore.coordinates.east": "E",
  "explore.coordinates.west": "O",

  // Place kinds returned by the geocoder
  "explore.geocoding.context": "{feature}, {admin}",
  "explore.geocoding.feature.fairway": "Canale",
  "explore.geocoding.feature.strait": "Stretto",
  "explore.geocoding.feature.cape": "Capo",
  "explore.geocoding.feature.bay": "Baia",
  "explore.geocoding.feature.reef": "Scogliera",
  "explore.geocoding.feature.shoal": "Secca",
  "explore.geocoding.feature.peninsula": "Penisola",
  "explore.geocoding.feature.beach": "Spiaggia",
  "explore.geocoding.feature.island": "Isola",
  "explore.geocoding.feature.islet": "Isolotto",
  "explore.geocoding.feature.archipelago": "Arcipelago",

  // Modèles météo : la note sous le tableau du vent quand un modèle
  // affiché ne couvre pas le point et qu'un ignoré le remplace.
  "explore.windTable.coverageNote":
    "{model} non copre questo punto: lo sostituisce {fallback} (↳). Per scegliere un altro modello: {settings} › {view}.",
};
