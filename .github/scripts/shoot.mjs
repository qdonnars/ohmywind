// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

// Photograph the production build of the web app, on a phone and a computer.
// One process does it all (serve, open, act, shoot, stop), so an agent has no
// server to start or forget. See .claude/skills/voir-app/SKILL.md.
//
//   node .github/scripts/shoot.mjs --name apres-reglages --path /config
//        [--steps /tmp/steps.mjs]   export default async (page, {device, touch}) => {}
//        [--inset 48]               the phone's system bar, in px, at the bottom
//        [--port 4173]
//        [--devices phone,desktop] [--schemes light,dark] [--lang fr]
//        [--dist packages/web/dist] [--out /tmp/agent/shots] [--wait 1500]
//
// Prints one line per shot, then the page errors: a blank or broken page must
// not pass for a proof.

import { spawn } from "node:child_process";
import { mkdirSync, realpathSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { parseArgs } from "node:util";

const { values: arg } = parseArgs({
  options: {
    name: { type: "string" },
    path: { type: "string", default: "/" },
    steps: { type: "string" },
    devices: { type: "string", default: "phone,desktop" },
    schemes: { type: "string", default: "light" },
    lang: { type: "string", default: "fr" },
    dist: { type: "string", default: "packages/web/dist" },
    out: { type: "string", default: "/tmp/agent/shots" },
    wait: { type: "string", default: "1500" },
    inset: { type: "string", default: "0" },
    port: { type: "string", default: "4173" },
  },
});
if (!/^(avant|apres)-[a-z0-9-]{1,40}$/.test(arg.name ?? "")) {
  console.error("--name must read avant-<sujet> or apres-<sujet>, in a-z 0-9 -");
  process.exit(2);
}

const DEVICES = {
  phone: {
    viewport: { width: 360, height: 780 },
    deviceScaleFactor: 2,
    isMobile: true,
    hasTouch: true,
  },
  desktop: { viewport: { width: 1280, height: 800 } },
};
const PORT = Number(arg.port);
const INSET = Number(arg.inset);

const here = dirname(realpathSync(fileURLToPath(import.meta.url)));
const load = createRequire(import.meta.url);
const { chromium } = load(process.env.PLAYWRIGHT_CORE ?? "playwright-core");
const steps = arg.steps
  ? (await import(pathToFileURL(resolve(arg.steps)).href)).default
  : async () => {};

mkdirSync(arg.out, { recursive: true });
const server = spawn(
  process.execPath,
  [join(here, "../../packages/mobile/smoke/serve.mjs"), arg.dist, String(PORT)],
  { stdio: ["ignore", "ignore", "inherit"] },
);
const errors = new Set();
let browser;
let failed = false;
try {
  await ready();
  browser = await chromium.launch(
    process.env.PLAYWRIGHT_CORE ? {} : { channel: "chrome" },
  );
  for (const device of arg.devices.split(",")) {
    for (const colorScheme of arg.schemes.split(",")) {
      const context = await browser.newContext({
        ...DEVICES[device],
        colorScheme,
        locale: "fr-FR",
        timezoneId: "Europe/Paris",
        serviceWorkers: "block",
      });
      // Past the welcome hint, in the wanted language.
      await context.addInitScript((lang) => {
        localStorage.setItem("ow_lang", lang);
        localStorage.setItem("ohmywind:onboarding-v1", "done");
      }, arg.lang);
      const page = await context.newPage();
      const cdp = await context.newCDPSession(page);
      if (INSET > 0 && device === "phone") await systemBar(page, cdp);
      page.on("pageerror", (e) => errors.add(`page: ${e.message}`));
      page.on("response", (r) => {
        if (r.status() >= 400) errors.add(`${r.status()} ${new URL(r.url()).host}`);
      });
      await page.goto(`http://localhost:${PORT}${arg.path}`);
      await settled(page);
      await steps(page, { device, colorScheme, touch: fingers(page, cdp) });
      await settled(page);
      const file = join(arg.out, `${arg.name}-${device}-${colorScheme}.png`);
      await page.screenshot({ path: file });
      console.log(file);
      await context.close();
    }
  }
} catch (e) {
  failed = true;
  console.error(String(e));
} finally {
  await browser?.close();
  server.kill();
}
for (const e of errors) console.log(`erreur vue: ${e}`);
process.exit(failed ? 1 : 0);

/** What Android draws over the page: `env(safe-area-inset-bottom)` answers its
    height, and a translucent band shows on the picture what it would hide. */
async function systemBar(page, cdp) {
  await cdp.send("Emulation.setSafeAreaInsetsOverride", { insets: { bottom: INSET } });
  await page.addInitScript((height) => {
    addEventListener("DOMContentLoaded", () => {
      const band = document.createElement("div");
      band.style.cssText = `position:fixed;inset:auto 0 0 0;height:${height}px;background:#f0f6;z-index:2147483647;pointer-events:none`;
      document.documentElement.append(band);
    });
  }, INSET);
}

/** Real fingers, through the browser's own gesture recogniser: Playwright's
    mouse gives neither the slop of a tap, nor a scroll, nor a pinch. */
function fingers(page, cdp) {
  const send = (type, points) =>
    cdp.send("Input.dispatchTouchEvent", {
      type,
      touchPoints: points.map(([x, y], id) => ({ x, y, id })),
    });
  const move = async (from, to, { hold = 0, ms = 300 } = {}) => {
    const n = Math.max(2, Math.round(ms / 16));
    await send("touchStart", from);
    await page.waitForTimeout(hold);
    for (let i = 1; i <= n; i++) {
      await send("touchMove", from.map(([x, y], k) => [
        x + ((to[k][0] - x) * i) / n,
        y + ((to[k][1] - y) * i) / n,
      ]));
      await page.waitForTimeout(16);
    }
    await send("touchEnd", []);
  };
  return {
    tap: async (x, y, hold = 50) => {
      await send("touchStart", [[x, y]]);
      await page.waitForTimeout(hold);
      await send("touchEnd", []);
    },
    // hold: how long the finger rests before it moves, ms.
    drag: (from, to, options) => move([from], [to], options),
    // scale > 1 opens the fingers (zoom in), < 1 closes them.
    pinch: ([x, y], scale, options) => {
      const apart = scale > 1 ? 40 : 40 / scale;
      const at = (d) => [[x - d, y], [x + d, y]];
      return move(at(apart), at(apart * scale), options);
    },
  };
}

/** Requests done and no loading placeholder left, or the time is up: a page
    stuck loading is worth a picture too. */
async function settled(page) {
  await page.waitForLoadState("networkidle", { timeout: 15000 }).catch(() => {});
  await page
    .waitForFunction(() => !document.querySelector('.skeleton, [aria-busy="true"]'), null, { timeout: 30000 })
    .catch(() => console.log("erreur vue : la page charge encore après 30 s"));
  await page.waitForTimeout(Number(arg.wait));
}

async function ready() {
  for (let i = 0; i < 50; i++) {
    if (server.exitCode !== null) throw new Error(`port ${PORT} already taken, or no build`);
    try {
      const r = await fetch(`http://localhost:${PORT}/`);
      if (r.ok) return;
    } catch {
      /* not up yet */
    }
    await new Promise((r) => setTimeout(r, 100));
  }
  throw new Error("the build is not served: run npm run build in packages/web first");
}
