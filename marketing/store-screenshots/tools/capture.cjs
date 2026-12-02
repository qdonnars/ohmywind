// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars
//
// Les six captures des visuels de fiche, dans une langue :
//
//   node capture.cjs fr record     # première langue : enregistre les prévisions
//   node capture.cjs en            # les suivantes : rejouent le même enregistrement
//   SCENES=variantes,marees HAR=forecasts-2.har node capture.cjs fr record
//                                  # quelques scènes, dans un autre enregistrement
//
// 390 x 844 points en x3. La première langue enregistre les requêtes de
// prévision dans forecasts.har (non versionné) ; les autres le rejouent : toutes
// les langues montrent les mêmes chiffres, et le quota Open-Meteo n'est dépensé
// qu'une fois. Le plan vient de seed-plan.json et seed-departs.json, l'état
// enregistré d'un plan calculé (aucun calcul n'est relancé).
//
// Attend le build de production servi en local (BASE, par défaut
// http://127.0.0.1:4319, `npx vite preview --port 4319` dans packages/web) et
// Playwright (PLAYWRIGHT_DIR si le module n'est pas résolu par Node).
const { chromium } = require(process.env.PLAYWRIGHT_DIR || "playwright");
const fs = require("fs");
const lang = process.argv[2] || "fr";
const record = process.argv[3] === "record";
// DEVICE=ipad : la même suite sur une tablette en portrait (834 x 1194 points
// en x2, la mise en page téléphone y est gardée), rangée dans captures-ipad/.
// DEVICE peut aussi donner une taille libre, « nom:largeur:hauteur:échelle:marge ».
const DEVICES = { phone: [390, 844, 3, 50, "captures"], ipad: [834, 1194, 2, 24, "captures-ipad"] };
const dev = process.env.DEVICE || "phone";
const [W, H, DSF, INSET_TOP, DIR] = DEVICES[dev] || (([n, w, h, d, t]) => [+w, +h, +d, +t, "captures-" + n])(dev.split(":"));
const OUT = __dirname + "/../" + DIR + "/" + lang + "/";
const HAR = __dirname + "/" + (process.env.HAR || "forecasts.har");
const ONLY = process.env.SCENES ? process.env.SCENES.split(",") : null;
const BASE = process.env.BASE || "http://127.0.0.1:4319";
const API = /open-meteo\.com|hf\.space|mcp(-dev)?\.ohmywind\.fr/;
fs.mkdirSync(OUT, { recursive: true });
let net = 0;
async function open(browser, { seed, url, ls = {} }) {
  const S = seed ? JSON.parse(fs.readFileSync(__dirname + "/" + seed, "utf8")) : { ls: {} };
  const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: DSF, isMobile: true, hasTouch: true, serviceWorkers: "block", locale: lang, timezoneId: "Europe/Paris", colorScheme: "light" });
  await ctx.routeFromHAR(HAR, record ? { url: API, update: true, updateContent: "embed" } : { url: API, notFound: "fallback" });
  const all = { ...S.ls, ...ls, ow_theme: "light", ow_lang: lang, "ohmywind:onboarding-v1": "done", ow_install_invite_v1: String(Date.now()), ow_whats_new_seen_v1: "9.9.9" };
  await ctx.addInitScript((all) => { if (sessionStorage.getItem("__seeded")) return; sessionStorage.setItem("__seeded", "1"); localStorage.clear(); for (const [k, v] of Object.entries(all)) localStorage.setItem(k, v); }, all);
  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  await cdp.send("Emulation.setSafeAreaInsetsOverride", { insets: { top: INSET_TOP, bottom: 0 } });
  page.on("request", (r) => { if (API.test(r.url())) net++; });
  page.on("pageerror", (e) => console.log("pageerror", e.message));
  await page.goto(url || S.url.replace("http://127.0.0.1:4319", BASE));
  await page.addStyleTag({ url: "https://fonts.googleapis.com/css2?family=Noto+Color+Emoji&display=block" }).catch(() => {});
  await page.addStyleTag({ content: ":root{--font-sans:'Inter','Noto Color Emoji',system-ui,sans-serif;--ow-font-ui:'Inter','Noto Color Emoji',system-ui,sans-serif;--ow-font-mono:'JetBrains Mono','Noto Color Emoji',monospace}" });
  return { ctx, page };
}
// Les hauteurs de tiroir sont données pour un écran de 844 points de haut.
async function drawerTo(page, y844) {
  const y = (y844 * H) / 844;
  const h = await page.locator('[role="separator"][aria-orientation="horizontal"]').boundingBox();
  const x = h.x + h.width / 2, y0 = h.y + h.height / 2;
  await page.mouse.move(x, y0); await page.mouse.down();
  for (let i = 1; i <= 8; i++) await page.mouse.move(x, y0 + ((y - y0) * i) / 8);
  await page.mouse.up(); await page.waitForTimeout(600);
}
async function tideScene(b, tab, name) {
  const spot = JSON.stringify({ name: "Port-Navalo", latitude: 47.548, longitude: -2.925 });
  const { page, ctx } = await open(b, { url: BASE + "/?center=47.50,-2.92&zoom=11", ls: { ow_last_spot_v1: spot } });
  await page.waitForTimeout(8000);
  await page.getByRole("tab").nth(tab).click({ timeout: 8000 });
  await page.waitForTimeout(8000);
  await drawerTo(page, 470).catch((e) => console.log("drawer", e.message.slice(0, 80)));
  await page.waitForTimeout(1500); await shot(page, name); await ctx.close();
}
const FINISH = { fr: /Terminer et comparer/, en: /Finish and compare/, de: /vergleichen/i, it: /confronta/i, es: /compar/i };
const COMPUTING = "calcul en cours|computing|wird berechnet|calcolo in corso|calculando|en cálculo";
const shot = async (page, name) => { await page.evaluate(() => document.fonts.ready); await page.waitForTimeout(700); await page.screenshot({ path: OUT + name + ".png" }); console.log(lang, "shot", name); };
const scenes = {
  async plan(b) {
    const { page, ctx } = await open(b, { seed: "seed-plan.json" });
    await page.waitForSelector("[data-plan-actions]", { timeout: 30000 }); await page.waitForTimeout(2500);
    await drawerTo(page, 478); await shot(page, "plan"); await ctx.close();
  },
  async troncon(b) {
    const { page, ctx } = await open(b, { seed: "seed-plan.json" });
    await page.waitForSelector("[data-plan-actions]", { timeout: 30000 }); await page.waitForTimeout(2500);
    await drawerTo(page, 300);
    await page.locator("tr[aria-expanded]").nth(1).click(); await page.waitForTimeout(2400); await shot(page, "troncon"); await ctx.close();
  },
  async departs(b) {
    const { page, ctx } = await open(b, { seed: "seed-departs.json" });
    await page.waitForSelector("[data-plan-actions]", { timeout: 30000 }); await page.waitForTimeout(2000);
    await drawerTo(page, 420);
    await page.locator("[data-plan-actions] button[aria-haspopup=menu]").click(); await page.waitForTimeout(500);
    await page.getByRole("menuitem").first().click();
    await page.waitForSelector('[role="radio"]', { timeout: 180000 }); await page.waitForTimeout(2000);
    await drawerTo(page, 300);
    await page.locator('[role="radio"]').nth(2).click(); await page.waitForTimeout(800); await shot(page, "departs"); await ctx.close();
  },
  // Brest → Camaret par le Goulet, samedi 5 décembre 2026 : le courant de
  // marée fait l'écart d'un départ à l'autre (6 h : 2 h 24, 9 h : 3 h 57).
  async "departs-brest"(b) {
    const W = "48.362,-4.492;48.350,-4.538;48.335,-4.585;48.322,-4.620;48.295,-4.625;48.292,-4.599;48.283,-4.597";
    const { page, ctx } = await open(b, { url: `${BASE}/plan?wpts=${W}&departure=2026-12-05T06%3A00&archetype=cruiser_30ft` });
    await page.waitForSelector("[data-plan-actions]", { timeout: 90000 }); await page.waitForTimeout(2500);
    await page.locator("[data-plan-actions] button[aria-haspopup=menu]").click(); await page.waitForTimeout(500);
    await page.getByRole("menuitem").first().click();
    await page.waitForSelector('[role="radio"]', { timeout: 180000 }); await page.waitForTimeout(2500);
    await drawerTo(page, 250).catch((e) => console.log("drawer", e.message.slice(0, 80)));
    await page.waitForTimeout(1500); await shot(page, "departs-brest"); await ctx.close();
  },
  async modeles(b) {
    const spot = JSON.stringify({ name: "Île de Groix", latitude: 47.64, longitude: -3.42 });
    const { page, ctx } = await open(b, { url: BASE + "/?center=47.60,-3.30&zoom=9", ls: { ow_last_spot_v1: spot } });
    await page.waitForTimeout(9000); await shot(page, "modeles"); await ctx.close();
  },
  // Marées puis courants au même endroit, le tiroir remonté : le bas de
  // l'application (la table heure par heure) est ce qu'il faut voir.
  async marees(b) { await tideScene(b, 2, "marees"); },
  async courants(b) { await tideScene(b, 3, "courants"); },
  // Deux itinéraires entre Port-Crouesty et Le Palais, même départ : par la
  // Teignouse (le plan) ou entre Houat et Hoëdic (la variante, posée à la main).
  async variantes(b) {
    const A = [47.540, -2.905], B = [47.350, -3.150];
    const { page, ctx } = await open(b, { url: `${BASE}/plan?wpts=${A};47.435,-3.035;${B}&departure=2026-12-03T10%3A00&archetype=cruiser_30ft` });
    await page.waitForSelector("[data-plan-actions]", { timeout: 90000 }); await page.waitForTimeout(3000);
    await page.locator("[data-plan-actions] button[aria-haspopup=menu]").click(); await page.waitForTimeout(500);
    await page.getByRole("menuitem").nth(1).click(); await page.waitForTimeout(1500);
    // Le départ et l'arrivée sont les deux repères : longitude linéaire,
    // latitude en Mercator, la carte ne bouge pas pendant le tracé.
    const m = await page.$$eval(".leaflet-marker-icon", (els) => els.map((e) => { const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }));
    const p1 = m[0], p3 = m[m.length - 1];
    const merc = (lat) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));
    for (const [la, lo] of [[47.42, -2.86], [47.365, -2.91], [47.31, -3.01]]) {
      await page.touchscreen.tap(p1[0] + ((lo - A[1]) / (B[1] - A[1])) * (p3[0] - p1[0]), p1[1] + ((merc(la) - merc(A[0])) / (merc(B[0]) - merc(A[0]))) * (p3[1] - p1[1]));
      await page.waitForTimeout(700);
    }
    await page.getByRole("button", { name: FINISH[lang] }).click();
    await page.waitForTimeout(3000);
    await page.waitForFunction((re) => !new RegExp(re, "i").test(document.body.innerText), COMPUTING, { timeout: 120000 });
    await page.waitForTimeout(2500); await shot(page, "variantes"); await ctx.close();
  },
  async spots(b) {
    // Quatre spots de voile légère autour de la baie de Quiberon.
    const spots = JSON.stringify([{ name: "Carnac", latitude: 47.568, longitude: -3.075 }, { name: "La Trinité-sur-Mer", latitude: 47.565, longitude: -3.02 }, { name: "Penthièvre", latitude: 47.53, longitude: -3.155 }, { name: "Port-Navalo", latitude: 47.545, longitude: -2.925 }]);
    const { page, ctx } = await open(b, { url: BASE + "/comparer", ls: { ohmywind_custom_spots: spots, ow_compare_v1: JSON.stringify({ sheet: 50, wave: true }) } });
    // Tiroir à 50 % (78 par défaut) : juste les quatre lignes, plus de carte.
    await page.waitForTimeout(14000);
    await page.waitForTimeout(4000);
    await shot(page, "spots"); await ctx.close();
  },
};
(async () => {
  const browser = await chromium.launch({ channel: "chromium", args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
  for (const [k, f] of Object.entries(scenes)) { if (ONLY && !ONLY.includes(k)) continue; try { await f(browser); } catch (e) { console.log(lang, k, "FAILED", e.message.split("\n")[0]); } }
  await browser.close();
  console.log(lang, "api requests seen:", net);
})();
