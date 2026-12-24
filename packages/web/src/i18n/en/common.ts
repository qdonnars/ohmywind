// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { common as frCommon } from "../fr/common";

export const common: Record<keyof typeof frCommon, string> = {
  // Title of the tab, and heading of the map
  "common.siteTitle": "OhMyWind: marine forecasts and sailing passages",
  "common.loading": "Loading…",
  "common.close": "Close",
  "common.cancel": "Cancel",
  "common.back": "Back",
  "common.retry": "Retry",
  // The passing note of a request made without a network (offline/offlineNotice.ts).
  "common.offline.toast": "Offline: unable to update",
  "common.days.one": "{count} day",
  "common.days.other": "{count} days",

  // Forecasts kept on the device (offline): their date, and the warning.
  "common.forecast.dateAtTime": "{day} at {time}",
  "common.forecast.credit": "Forecasts: <om>Open-Meteo.com</om>",
  "common.forecast.from": "Forecast from {when}",
  "common.forecast.stale":
    "Forecast more than {hours} h old: refresh it as soon as you have a connection again.",

  // Navigation menu: the burger and its three destinations
  "common.nav.open": "Open the menu",
  "common.nav.close": "Close the menu",
  "common.nav.label": "Navigation",
  "common.nav.explore.title": "Explore",
  "common.nav.explore.desc": "The map and the spot's forecast",
  "common.nav.plan.title": "Plan",
  "common.nav.plan.desc": "Simulate a route, compare windows",
  "common.nav.compare.title": "Compare my spots",
  "common.nav.compare.desc": "My favourites side by side",
  "common.nav.settings": "Settings",
  "common.nav.sourcesNote":
    "Forecasts from <om>Open-Meteo</om> (<cc>CC BY 4.0</cc>). They are not observations: listen to the bulletin before you set sail.",

  "common.version": "Version {version}",
  "common.nav.whatsNew.title": "What's new",
  "common.nav.whatsNew.unseen": "New version",
  "common.whatsNew.intro":
    "What has changed in OhMyWind, from the newest release to the oldest. The site and the MCP server share one version number, the mobile apps keep their own.",
  "common.whatsNew.current": "Current version",
  "common.whatsNew.upcoming": "In preparation",
  "common.whatsNew.allReleases": "All releases on GitHub",

  "common.quota.connection":
    "The free weather service (Open-Meteo) has reached its {window} request limit for your connection. {reset}",
  "common.quota.server":
    "The free weather service (Open-Meteo) has reached its {window} request limit for our server. This is unrelated to your usage. {reset}",
  "common.quota.window.minute": "per-minute",
  "common.quota.window.hour": "hourly",
  "common.quota.window.day": "daily",
  "common.quota.reset.soon": "It resets in under a minute.",
  "common.quota.reset.minutes.one": "It resets in {count} minute.",
  "common.quota.reset.minutes.other": "It resets in {count} minutes.",
  "common.quota.reset.hours.one": "It resets in about {count} hour.",
  "common.quota.reset.hours.other": "It resets in about {count} hours.",

  "common.install.title": "OhMyWind as an app",
  "common.install.body":
    "Open the map in one tap from your home screen, full screen, with no address bar. Free, no account, open source.",
  "common.install.open.android": "Open Google Play",
  "common.install.open.ios": "Open the App Store",
  "common.install.later": "Later",
};
