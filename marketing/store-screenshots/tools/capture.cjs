// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars
//
// Les six captures des visuels de fiche, dans une langue :
//
//   node capture.cjs fr record     # première langue : enregistre les prévisions
//   node capture.cjs en            # les suivantes : rejouent le même enregistrement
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
const HAR = __dirname + "/forecasts.har";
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
  async modeles(b) {
    const spot = JSON.stringify({ name: "Île de Groix", latitude: 47.64, longitude: -3.42 });
    const { page, ctx } = await open(b, { url: BASE + "/?center=47.60,-3.30&zoom=9", ls: { ow_last_spot_v1: spot } });
    await page.waitForTimeout(9000); await shot(page, "modeles"); await ctx.close();
  },
  async courants(b) {
    const spot = JSON.stringify({ name: "Port-Navalo", latitude: 47.548, longitude: -2.925 });
    const { page, ctx } = await open(b, { url: BASE + "/?center=47.56,-2.90&zoom=11", ls: { ow_last_spot_v1: spot } });
    await page.waitForTimeout(8000);
    await page.getByRole("tab").nth(2).click({ timeout: 8000 }).catch((e) => console.log("tab 2", e.message.slice(0, 80)));
    await page.waitForTimeout(6000);
    await page.getByRole("tab").nth(3).click({ timeout: 8000 }).catch((e) => console.log("tab 3", e.message.slice(0, 80)));
    await page.waitForTimeout(8000); await shot(page, "courants"); await ctx.close();
  },
  async spots(b) {
    const spots = JSON.stringify([{ name: "Île de Groix", latitude: 47.64, longitude: -3.42 }, { name: "Port-Louis", latitude: 47.70, longitude: -3.36 }, { name: "Étel", latitude: 47.64, longitude: -3.22 }, { name: "Port-Haliguen", latitude: 47.49, longitude: -3.09 }, { name: "Sauzon", latitude: 47.38, longitude: -3.22 }, { name: "Le Palais", latitude: 47.35, longitude: -3.14 }, { name: "Île d'Houat", latitude: 47.39, longitude: -2.95 }, { name: "Hoëdic", latitude: 47.34, longitude: -2.87 }]);
    const { page, ctx } = await open(b, { url: BASE + "/comparer", ls: { ohmywind_custom_spots: spots } });
    await page.waitForTimeout(14000); await shot(page, "spots"); await ctx.close();
  },
};
(async () => {
  const browser = await chromium.launch({ channel: "chromium" });
  for (const [k, f] of Object.entries(scenes)) { try { await f(browser); } catch (e) { console.log(lang, k, "FAILED", e.message.split("\n")[0]); } }
  await browser.close();
  console.log(lang, "api requests seen:", net);
})();
