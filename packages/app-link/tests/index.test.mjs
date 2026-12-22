// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * Worker tests, on the Node test runner and nothing else: `node --test` from
 * this directory, no dependency, no wrangler. What this cannot cover is the
 * custom domain itself; after a deploy, check with curl (see README).
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, test } from "node:test";

import worker, { APPLE_APP_SITE_ASSOCIATION, STORE_URLS, SITE_URL, languageFor, storeFor } from "../src/index.js";

const UA = {
  android: "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36",
  iphone: "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1",
  ipad: "Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
  mac: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15",
  windows: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
};

const get = (ua, lang = "fr-FR,fr;q=0.9", method = "GET", path = "/") =>
  worker.fetch(new Request("https://go.ohmywind.fr" + path, { method, headers: { "user-agent": ua, "accept-language": lang } }));

describe("store links", () => {
  test("are the ones of the web app (packages/web/src/install/stores.ts)", () => {
    const src = readFileSync(new URL("../../web/src/install/stores.ts", import.meta.url), "utf8");
    assert.ok(src.includes(`android: "${STORE_URLS.android}"`), "Google Play link differs from stores.ts");
    assert.ok(src.includes(`ios: "${STORE_URLS.ios}"`), "App Store link differs from stores.ts");
  });
});

describe("storeFor", () => {
  test("Android goes to Google Play", () => assert.equal(storeFor(UA.android), STORE_URLS.android));
  test("iPhone and a declared iPad go to the App Store", () => {
    assert.equal(storeFor(UA.iphone), STORE_URLS.ios);
    assert.equal(storeFor(UA.ipad), STORE_URLS.ios);
  });
  test("a computer, an iPad dressed as a Mac or no User-Agent get the page", () => {
    assert.equal(storeFor(UA.windows), null);
    assert.equal(storeFor(UA.mac), null);
    assert.equal(storeFor(""), null);
    assert.equal(storeFor(null), null);
  });
});

describe("languageFor", () => {
  test("French only when asked first", () => {
    assert.equal(languageFor("fr-FR,fr;q=0.9,en;q=0.8"), "fr");
    assert.equal(languageFor("de-DE,fr;q=0.8"), "en");
    assert.equal(languageFor(""), "en");
  });
});

describe("fetch", () => {
  test("phones get a 302 that no browser keeps", async () => {
    for (const [ua, to] of [[UA.android, STORE_URLS.android], [UA.iphone, STORE_URLS.ios]]) {
      const r = await get(ua);
      assert.equal(r.status, 302);
      assert.equal(r.headers.get("location"), to);
      assert.equal(r.headers.get("cache-control"), "no-store");
    }
  });

  test("a computer gets the page with the three buttons, in its language", async () => {
    const fr = await get(UA.windows);
    assert.equal(fr.status, 200);
    assert.match(fr.headers.get("content-type"), /text\/html/);
    const html = await fr.text();
    for (const href of [STORE_URLS.ios, STORE_URLS.android, SITE_URL]) assert.ok(html.includes(`href="${href}"`), href);
    assert.match(html, /<html lang="fr">/);
    assert.match(html, /Ouvrir sur ordinateur/);
    assert.match(html, /maxTouchPoints > 1/, "the iPad-as-Mac script is on the page");

    const en = await (await get(UA.mac, "en-GB,en;q=0.9")).text();
    assert.match(en, /<html lang="en">/);
    assert.match(en, /Open on a computer/);
  });

  test("HEAD has no body, other methods are refused, robots are kept out", async () => {
    const head = await get(UA.windows, "fr", "HEAD");
    assert.equal(head.status, 200);
    assert.equal(await head.text(), "");
    assert.equal((await get(UA.windows, "fr", "POST")).status, 405);
    const robots = await get(UA.windows, "fr", "GET", "/robots.txt");
    assert.equal(await robots.text(), "User-agent: *\nDisallow: /\n");
  });

  test("the iOS app finds its universal link file, for the prod app and the root only", async () => {
    const r = await get(UA.iphone, "fr", "GET", "/.well-known/apple-app-site-association");
    assert.equal(r.status, 200, "served even to an iPhone, before the redirect");
    assert.equal(r.headers.get("content-type"), "application/json");
    const body = await r.json();
    assert.deepEqual(body, APPLE_APP_SITE_ASSOCIATION);
    assert.deepEqual(body.applinks.details[0].appIDs, ["Z2M67M742P.fr.ohmywind.app"]);
  });

  test("the iOS app claims go.ohmywind.fr", () => {
    const ent = readFileSync(new URL("../../mobile/ios/App/App/App.entitlements", import.meta.url), "utf8");
    assert.ok(ent.includes("<string>applinks:go.ohmywind.fr</string>"));
  });
});
