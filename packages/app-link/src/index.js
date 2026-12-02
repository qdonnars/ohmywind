// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * go.ohmywind.fr: the one link, and the one QR code, of every flyer.
 *
 *   - Android: 302 to Google Play;
 *   - iPhone, iPod, and an iPad that says so: 302 to the App Store;
 *   - anything else (a computer, an iPad that presents itself as a Mac, an
 *     unknown browser): a page with three buttons, App Store, Google Play and
 *     the site. A small script on it still sends an iPad dressed as a Mac to
 *     the App Store (a touch screen on a "Macintosh").
 *
 * With the iOS app installed, the scan does not even reach this Worker: the
 * app claims go.ohmywind.fr as a universal link (applinks:go.ohmywind.fr in
 * packages/mobile/ios/App/App/App.entitlements, checked by iOS against
 * /.well-known/apple-app-site-association served below) and opens. The link
 * reaches the site as appUrlOpen, and the site, seeing another origin, leaves
 * the app where it was.
 *
 * 302 and not 301, and `Cache-Control: no-store`: no browser keeps the answer,
 * so the links can change. The page works without JavaScript: the buttons are
 * plain links.
 *
 * The Worker reads the User-Agent and Accept-Language headers, and nothing
 * else. It writes no log.
 */

/** Must match packages/web/src/install/stores.ts (a test holds them together). */
export const STORE_URLS = {
  android: "https://play.google.com/store/apps/details?id=fr.ohmywind.app",
  ios: "https://apps.apple.com/app/id6838474525",
};

export const SITE_URL = "https://ohmywind.fr/";

/**
 * The prod iOS app only (team Z2M67M742P), and only the root, the QR code's
 * address. The dev app claims the domain too (one entitlements file for both)
 * but is not listed here, so iOS does not give it the link.
 */
export const APPLE_APP_SITE_ASSOCIATION = {
  applinks: {
    details: [{ appIDs: ["Z2M67M742P.fr.ohmywind.app"], components: [{ "/": "/" }] }],
  },
};

/** Where a visitor with this User-Agent goes: a store, or null for the page. */
export function storeFor(userAgent) {
  const ua = userAgent || "";
  if (/Android/i.test(ua)) return STORE_URLS.android;
  if (/iPhone|iPad|iPod/i.test(ua)) return STORE_URLS.ios;
  return null;
}

/** French when the browser asks for it first, English otherwise. */
export function languageFor(acceptLanguage) {
  const first = (acceptLanguage || "").split(",")[0].trim().toLowerCase();
  return first.startsWith("fr") ? "fr" : "en";
}

const TEXT = {
  fr: {
    title: "OhMyWind, la météo marine sans abonnement",
    lead: "La météo marine sans abonnement, par une association de marins.",
    ios: "Télécharger dans l'App Store",
    android: "Disponible sur Google Play",
    site: "Ouvrir sur ordinateur",
    siteNote: "ohmywind.fr fonctionne aussi dans le navigateur.",
  },
  en: {
    title: "OhMyWind, marine weather with no subscription",
    lead: "Marine weather with no subscription, by a non-profit of sailors.",
    ios: "Download on the App Store",
    android: "Get it on Google Play",
    site: "Open on a computer",
    siteNote: "ohmywind.fr also works in the browser.",
  },
};

const NO_STORE = { "Cache-Control": "no-store", Vary: "User-Agent, Accept-Language" };

/** The page with three buttons. */
export function page(lang) {
  const t = TEXT[lang] || TEXT.en;
  return `<!doctype html>
<html lang="${lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>${t.title}</title>
<style>
  :root { --ink: #0d1117; --ink-2: #3a4250; --teal: #0f766e; --paper: #ffffff; --paper-2: #f4f6fb; --line: rgba(0,0,0,.12); --on-teal: #ffffff; }
  @media (prefers-color-scheme: dark) { :root { --ink: #f3f4f6; --ink-2: #b9c2d2; --teal: #2dd4bf; --paper: #030712; --paper-2: #0d1117; --line: rgba(255,255,255,.14); --on-teal: #06312f; } }
  * { box-sizing: border-box; }
  body { margin: 0; min-height: 100vh; display: grid; place-items: center; padding: 24px 16px; background: var(--paper); color: var(--ink); font: 16px/1.45 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
  main { width: 100%; max-width: 380px; text-align: center; }
  .brand { display: inline-flex; align-items: center; gap: 10px; font-size: 26px; font-weight: 700; letter-spacing: -0.01em; }
  .brand b { color: var(--teal); }
  .brand svg { width: 30px; height: 30px; }
  p.lead { margin: 12px 0 28px; color: var(--ink-2); }
  a.btn { display: block; margin: 0 0 12px; padding: 15px 18px; border-radius: 14px; border: 1px solid var(--line); background: var(--paper-2); color: var(--ink); font-weight: 600; text-decoration: none; }
  a.btn.primary { background: var(--teal); border-color: var(--teal); color: var(--on-teal); }
  p.note { margin: 6px 0 0; font-size: 14px; color: var(--ink-2); }
</style>
</head>
<body>
<main>
  <div class="brand">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="color: var(--teal)"><path d="M17.7 7.7a2.5 2.5 0 1 1 1.8 4.3H2"/><path d="M9.6 4.6A2 2 0 1 1 11 8H2"/><path d="M12.6 19.4A2 2 0 1 0 14 16H2"/></svg>
    <span>Oh<b>My</b>Wind</span>
  </div>
  <p class="lead">${t.lead}</p>
  <a class="btn" id="ios" href="${STORE_URLS.ios}">${t.ios}</a>
  <a class="btn" id="android" href="${STORE_URLS.android}">${t.android}</a>
  <a class="btn primary" id="site" href="${SITE_URL}">${t.site}</a>
  <p class="note">${t.siteNote}</p>
</main>
<script>
  // An iPad that presents itself as a Mac: a touch screen on a "Macintosh".
  if (/Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1) {
    location.replace(${JSON.stringify(STORE_URLS.ios)});
  }
</script>
</body>
</html>
`;
}

export default {
  async fetch(request) {
    const url = new URL(request.url);
    if (url.pathname === "/robots.txt") {
      return new Response("User-agent: *\nDisallow: /\n", { headers: { "Content-Type": "text/plain; charset=utf-8" } });
    }
    if (url.pathname === "/.well-known/apple-app-site-association") {
      return new Response(JSON.stringify(APPLE_APP_SITE_ASSOCIATION), {
        headers: { "Content-Type": "application/json", "Cache-Control": "public, max-age=3600" },
      });
    }
    if (request.method !== "GET" && request.method !== "HEAD") {
      return new Response(null, { status: 405, headers: { Allow: "GET, HEAD" } });
    }
    const store = storeFor(request.headers.get("user-agent"));
    if (store) {
      return new Response(null, { status: 302, headers: { Location: store, ...NO_STORE } });
    }
    const lang = languageFor(request.headers.get("accept-language"));
    return new Response(request.method === "HEAD" ? null : page(lang), {
      status: 200,
      headers: { "Content-Type": "text/html; charset=utf-8", ...NO_STORE },
    });
  },
};
