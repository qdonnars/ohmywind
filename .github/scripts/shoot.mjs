// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

// Photograph the production build of the web app, on a phone and a computer.
// One process does it all (serve, open, act, shoot, stop), so an agent has no
// server to start or forget. See .claude/skills/voir-app/SKILL.md.
//
//   node .github/scripts/shoot.mjs --name apres-reglages --path /config
//        [--steps /tmp/steps.mjs]   export default async (page, {device}) => {}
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
// The one local port the API relays accept (packages/edge-proxy).
const PORT = 4173;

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
      page.on("pageerror", (e) => errors.add(`page: ${e.message}`));
      page.on("response", (r) => {
        if (r.status() >= 400) errors.add(`${r.status()} ${new URL(r.url()).host}`);
      });
      await page.goto(`http://localhost:${PORT}${arg.path}`);
      await settled(page);
      await steps(page, { device, colorScheme });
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
