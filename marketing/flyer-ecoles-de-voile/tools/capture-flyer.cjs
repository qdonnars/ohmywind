// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars
//
// Les quatre écrans du flyer sobre (flyer-sobre.html), pris pour l'impression :
// un grand téléphone (430 × 932 points en ×3) pour avoir plus de cases
// dans les tableaux ; flyer-sobre.html en rogne le haut (carte, recherche).
//
//   node tools/capture-flyer.cjs record   # enregistre les prévisions (HAR)
//   node tools/capture-flyer.cjs          # rejoue l'enregistrement
//
// Attend le build de production servi en local (BASE, par défaut
// http://127.0.0.1:4319) et Playwright (PLAYWRIGHT_DIR si besoin).
const { chromium } = require(process.env.PLAYWRIGHT_DIR || "playwright");
const fs = require("fs");
const record = process.argv[2] === "record";
const W = 430, H = 932, DSF = 3, INSET_TOP = 50;
const OUT = __dirname + "/../assets/ecrans/";
const HAR = __dirname + "/flyer.har";
const BASE = process.env.BASE || "http://127.0.0.1:4319";
const API = /open-meteo\.com|hf\.space|mcp(-dev)?\.ohmywind\.fr/;
fs.mkdirSync(OUT, { recursive: true });

async function open(browser, url, ls = {}) {
  const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: DSF, isMobile: true, hasTouch: true, serviceWorkers: "block", locale: "fr", timezoneId: "Europe/Paris", colorScheme: "light" });
  await ctx.routeFromHAR(HAR, record ? { url: API, update: true, updateContent: "embed" } : { url: API, notFound: "fallback" });
  const all = { ...ls, ow_theme: "light", ow_lang: "fr", "ohmywind:onboarding-v1": "done", ow_install_invite_v1: String(Date.now()), ow_whats_new_seen_v1: "9.9.9" };
  await ctx.addInitScript((all) => { if (sessionStorage.getItem("__s")) return; sessionStorage.setItem("__s", "1"); localStorage.clear(); for (const [k, v] of Object.entries(all)) localStorage.setItem(k, v); }, all);
  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  await cdp.send("Emulation.setSafeAreaInsetsOverride", { insets: { top: INSET_TOP, bottom: 0 } });
  await page.goto(url);
  await page.addStyleTag({ url: "https://fonts.googleapis.com/css2?family=Noto+Color+Emoji&display=block" }).catch(() => {});
  await page.addStyleTag({ content: ":root{--font-sans:'Inter','Noto Color Emoji',system-ui,sans-serif;--ow-font-ui:'Inter','Noto Color Emoji',system-ui,sans-serif;--ow-font-mono:'JetBrains Mono','Noto Color Emoji',monospace}" });
  return { ctx, page };
}
async function drawerTo(page, y) {
  const h = await page.locator('[role="separator"][aria-orientation="horizontal"]').boundingBox();
  const x = h.x + h.width / 2, y0 = h.y + h.height / 2;
  await page.mouse.move(x, y0); await page.mouse.down();
  for (let i = 1; i <= 8; i++) await page.mouse.move(x, y0 + ((y - y0) * i) / 8);
  await page.mouse.up(); await page.waitForTimeout(800);
}
// La barre du haut (menu, recherche, réglages) n'apprend rien sur un flyer :
// elle est masquée juste avant la prise, l'écran garde toute sa hauteur.
const HIDE_CHROME = ".ow-chrome-left,.ow-chrome-search,.ow-chrome-end,.ow-chrome-bar,.ow-statusbar-veil{visibility:hidden!important}";
const shot = async (page, name) => { await page.addStyleTag({ content: HIDE_CHROME }); await page.evaluate(() => document.fonts.ready); await page.waitForTimeout(800); await page.screenshot({ path: OUT + name + ".png" }); console.log("shot", name); };

const scenes = {
  async vent(b) {
    const spot = JSON.stringify({ name: "Île de Groix", latitude: 47.64, longitude: -3.42 });
    const { page, ctx } = await open(b, BASE + "/?center=47.62,-3.40&zoom=10", { ow_last_spot_v1: spot });
    await page.waitForTimeout(10000);
    // L'heure des deux jours à venir où les modèles divergent le plus en direction (cellule « Δ »
    // de la ligne Direction) : on la sélectionne, les flèches de la carte
    // s'écartent, et le tableau défile pour la montrer.
    const i = await page.evaluate(() => {
      const cells = [...document.querySelectorAll('.wind-table-scroll td[role="cell"]')];
      // Dans les 48 heures qui suivent « Maint. », où AROME couvre encore.
      const hours = [...document.querySelectorAll(".wind-table-scroll tr")][2];
      const now = [...hours.children].slice(1).findIndex((c) => /Maint/.test(c.textContent));
      let best = -1, max = 0;
      cells.forEach((c, k) => { if (k < now || k > now + 48) return; const m = /écart (\d+)/.exec(c.getAttribute("aria-label") || ""); if (m && +m[1] > max) { max = +m[1]; best = k; } });
      return best;
    });
    console.log("vent: colonne", i);
    if (i >= 0) {
      const cell = page.locator('.wind-table-scroll td[role="cell"]').nth(i);
      await cell.evaluate((c) => { const sc = c.closest(".wind-table-scroll"); sc.scrollLeft = c.offsetLeft - 3 * c.offsetWidth - 40; });
      await page.waitForTimeout(500);
      await cell.click(); await page.waitForTimeout(2500);
    }
    await shot(page, "vent"); await ctx.close();
  },
  async courant(b) {
    const spot = JSON.stringify({ name: "Goulet de Brest", latitude: 48.342, longitude: -4.565 });
    const { page, ctx } = await open(b, BASE + "/?center=48.33,-4.55&zoom=11", { ow_last_spot_v1: spot });
    await page.waitForTimeout(8000);
    await page.getByRole("tab").nth(3).click({ timeout: 8000 }).catch((e) => console.log("tab", e.message.slice(0, 80)));
    await page.waitForTimeout(8000); await shot(page, "courant"); await ctx.close();
  },
  // Brest → Camaret par le Goulet, samedi 5 décembre 2026, départs toutes les 3 h.
  async navs(b) {
    const Wp = "48.362,-4.492;48.350,-4.538;48.335,-4.585;48.322,-4.620;48.295,-4.625;48.292,-4.599;48.283,-4.597";
    const { page, ctx } = await open(b, `${BASE}/plan?wpts=${Wp}&departure=2026-12-05T06%3A00&archetype=cruiser_30ft`);
    await page.waitForSelector("[data-plan-actions]", { timeout: 90000 }); await page.waitForTimeout(2500);
    await page.locator("[data-plan-actions] button[aria-haspopup=menu]").click(); await page.waitForTimeout(500);
    await page.getByRole("menuitem").first().click();
    await page.waitForSelector('[role="radio"]', { timeout: 180000 }); await page.waitForTimeout(2500);
    // Un départ par heure : on voit le moment où le courant bascule.
    await page.getByRole("button", { name: /^1\s*h$/ }).click();
    await page.waitForTimeout(1500);
    await page.waitForFunction(() => document.querySelectorAll('[role="radio"]').length > 20, null, { timeout: 180000 });
    await page.waitForTimeout(2500);
    await drawerTo(page, 150).catch((e) => console.log("drawer", e.message.slice(0, 80)));
    // Faire défiler la liste jusqu'aux créneaux du samedi.
    // La liste commence à 6 h : 6 h, 9 h et 14 h, les trois départs de
    // l'exemple du flyer, sont à l'écran.
    await page.evaluate(() => { const r = document.querySelectorAll('[role="radio"]')[0]; let el = r && r.parentElement; while (el && el.scrollHeight <= el.clientHeight + 4) el = el.parentElement; if (el) el.scrollTop += r.getBoundingClientRect().top - el.getBoundingClientRect().top - 34; });
    await page.waitForTimeout(1200); await shot(page, "navs"); await ctx.close();
  },
  async spots(b) {
    // Des expositions différentes, pour que les cases se distinguent :
    // côte sauvage, baie, entrée et fond du golfe du Morbihan, île.
    const spots = JSON.stringify([{ name: "Penthièvre", latitude: 47.53, longitude: -3.155 }, { name: "Carnac", latitude: 47.568, longitude: -3.075 }, { name: "Port-Navalo", latitude: 47.545, longitude: -2.925 }, { name: "Arradon", latitude: 47.615, longitude: -2.83 }, { name: "Groix", latitude: 47.64, longitude: -3.47 }]);
    const { page, ctx } = await open(b, BASE + "/comparer", { ohmywind_custom_spots: spots, ow_compare_v1: JSON.stringify({ sheet: 62, wave: true }) });
    await page.waitForTimeout(16000); await shot(page, "spots"); await ctx.close();
  },
};
(async () => {
  const browser = await chromium.launch({ channel: "chromium", args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
  const only = process.env.SCENES ? process.env.SCENES.split(",") : null;
  for (const [k, f] of Object.entries(scenes)) { if (only && !only.includes(k)) continue; try { await f(browser); } catch (e) { console.log(k, "FAILED", e.message.split("\n")[0]); } }
  await browser.close();
})();
