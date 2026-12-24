// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { common as frCommon } from "../fr/common";

export const common: Record<keyof typeof frCommon, string> = {
  // Title of the tab, and heading of the map
  "common.siteTitle": "OhMyWind: Seewetter und Törns unter Segeln",
  "common.loading": "Wird geladen…",
  "common.close": "Schließen",
  "common.cancel": "Abbrechen",
  "common.back": "Zurück",
  "common.retry": "Erneut versuchen",
  // The passing note of a request made without a network (offline/offlineNotice.ts).
  "common.offline.toast": "Offline: Aktualisierung nicht möglich",
  "common.days.one": "{count} Tag",
  "common.days.other": "{count} Tage",

  // Forecasts kept on the device (offline): their date, and the warning.
  "common.forecast.dateAtTime": "{day} um {time}",
  "common.forecast.credit": "Vorhersagen: <om>Open-Meteo.com</om>",
  "common.forecast.from": "Vorhersage vom {when}",
  "common.forecast.stale":
    "Vorhersage älter als {hours} h: Aktualisieren Sie sie, sobald Sie wieder Netz haben.",

  // Navigation menu
  "common.nav.open": "Menü öffnen",
  "common.nav.close": "Menü schließen",
  "common.nav.label": "Navigation",
  "common.nav.explore.title": "Erkunden",
  "common.nav.explore.desc": "Die Karte und das Wetter am Spot",
  "common.nav.plan.title": "Planen",
  "common.nav.plan.desc": "Route simulieren, Zeitfenster vergleichen",
  "common.nav.compare.title": "Meine Spots vergleichen",
  "common.nav.compare.desc": "Meine Favoriten nebeneinander",
  "common.nav.settings": "Einstellungen",
  "common.nav.sourcesNote":
    "Vorhersagen von <om>Open-Meteo</om> (<cc>CC BY 4.0</cc>). Das sind keine Beobachtungen: Hören Sie vor dem Auslaufen den Wetterbericht.",

  "common.version": "Version {version}",
  "common.nav.whatsNew.title": "Neuigkeiten",
  "common.nav.whatsNew.unseen": "Neue Version",
  "common.whatsNew.intro":
    "Was sich in OhMyWind geändert hat, von der neuesten Version bis zur ältesten. Website und MCP-Server teilen eine Versionsnummer, die mobilen Apps haben ihre eigene. Die Versionshinweise sind auf Englisch.",
  "common.whatsNew.current": "Aktuelle Version",
  "common.whatsNew.upcoming": "In Vorbereitung",
  "common.whatsNew.allReleases": "Alle Versionen auf GitHub",

  "common.quota.connection":
    "Der kostenlose Wetterdienst (Open-Meteo) hat sein Anfragelimit {window} für Ihre Verbindung erreicht. {reset}",
  "common.quota.server":
    "Der kostenlose Wetterdienst (Open-Meteo) hat sein Anfragelimit {window} für unseren Server erreicht. Das hat nichts mit Ihrer Nutzung zu tun. {reset}",
  "common.quota.window.minute": "pro Minute",
  "common.quota.window.hour": "pro Stunde",
  "common.quota.window.day": "pro Tag",
  "common.quota.reset.soon": "Zurücksetzung in weniger als einer Minute.",
  "common.quota.reset.minutes.one": "Zurücksetzung in {count} Minute.",
  "common.quota.reset.minutes.other": "Zurücksetzung in {count} Minuten.",
  "common.quota.reset.hours.one": "Zurücksetzung in etwa {count} Stunde.",
  "common.quota.reset.hours.other": "Zurücksetzung in etwa {count} Stunden.",

  "common.install.title": "OhMyWind als App",
  "common.install.body":
    "Öffnen Sie die Karte mit einem Tipp vom Startbildschirm, im Vollbild und ohne Adressleiste. Kostenlos, ohne Konto und Open Source.",
  "common.install.open.android": "Google Play öffnen",
  "common.install.open.ios": "App Store öffnen",
  "common.install.later": "Später",
};
