// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { common as frCommon } from "../fr/common";

export const common: Record<keyof typeof frCommon, string> = {
  // Title of the tab, and heading of the map
  "common.siteTitle": "OhMyWind: meteorología marina y travesías a vela",
  "common.loading": "Cargando…",
  "common.close": "Cerrar",
  "common.cancel": "Cancelar",
  "common.back": "Volver",
  "common.retry": "Reintentar",
  // The passing note of a request made without a network (offline/offlineNotice.ts).
  "common.offline.toast": "Sin conexión: no se puede actualizar",
  "common.days.one": "{count} día",
  "common.days.other": "{count} días",

  // Forecasts kept on the device (offline): their date, and the warning.
  "common.forecast.dateAtTime": "{day} a las {time}",
  "common.forecast.credit": "Previsiones: <om>Open-Meteo.com</om>",
  "common.forecast.from": "Previsiones del {when}",
  "common.forecast.stale":
    "Previsiones de hace más de {hours} h: actualícelas en cuanto vuelva la conexión.",

  // Navigation menu
  "common.nav.open": "Abrir el menú",
  "common.nav.close": "Cerrar el menú",
  "common.nav.label": "Navegación",
  "common.nav.explore.title": "Explorar",
  "common.nav.explore.desc": "El mapa y el tiempo del spot",
  "common.nav.plan.title": "Planificar",
  "common.nav.plan.desc": "Simular una ruta, comparar ventanas",
  "common.nav.compare.title": "Comparar mis spots",
  "common.nav.compare.desc": "Mis favoritos lado a lado",
  "common.nav.settings": "Ajustes",
  "common.nav.sourcesNote":
    "Previsiones de <om>Open-Meteo</om> (<cc>CC BY 4.0</cc>). No son observaciones: escuche el boletín antes de salir.",

  "common.version": "Versión {version}",
  "common.nav.whatsNew.title": "Novedades",
  "common.nav.whatsNew.unseen": "Nueva versión",
  "common.whatsNew.intro":
    "Lo que ha cambiado en OhMyWind, de la versión más reciente a la más antigua. El sitio y el servidor MCP comparten un mismo número de versión, las apps móviles tienen el suyo. Las notas de versión están en inglés.",
  "common.whatsNew.current": "Versión actual",
  "common.whatsNew.upcoming": "En preparación",
  "common.whatsNew.allReleases": "Todas las versiones en GitHub",

  "common.quota.connection":
    "El servicio meteorológico gratuito (Open-Meteo) ha alcanzado su límite de peticiones {window} para su conexión. {reset}",
  "common.quota.server":
    "El servicio meteorológico gratuito (Open-Meteo) ha alcanzado su límite de peticiones {window} para nuestro servidor. No tiene relación con su uso. {reset}",
  "common.quota.window.minute": "por minuto",
  "common.quota.window.hour": "por hora",
  "common.quota.window.day": "por día",
  "common.quota.reset.soon": "Se restablece en menos de un minuto.",
  "common.quota.reset.minutes.one": "Se restablece en {count} minuto.",
  "common.quota.reset.minutes.other": "Se restablece en {count} minutos.",
  "common.quota.reset.hours.one": "Se restablece en {count} hora aproximadamente.",
  "common.quota.reset.hours.other": "Se restablece en {count} horas aproximadamente.",

  "common.install.title": "OhMyWind como aplicación",
  "common.install.body":
    "Abra el mapa con un toque desde la pantalla de inicio, a pantalla completa y sin barra de direcciones. Gratuita, sin cuenta y de código abierto.",
  "common.install.open.android": "Abrir Google Play",
  "common.install.open.ios": "Abrir la App Store",
  "common.install.later": "Más tarde",
};
