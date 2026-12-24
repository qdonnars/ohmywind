// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * What a search engine and a shared link read of the site. Until these files
 * existed, /robots.txt and /sitemap.xml answered with the app.
 */

import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

import { LEGAL_PAGES } from "../plugins/legalPages";
import { NAVIGATE_FALLBACK_DENYLIST, PRECACHE_GLOB_IGNORES } from "../plugins/precache";
import { common } from "../src/i18n/fr/common";

const at = (path: string) => fileURLToPath(new URL(`../${path}`, import.meta.url));
const read = (path: string) => readFileSync(at(path), "utf8");
const SITE = "https://ohmywind.fr";
const meta = (key: string) => read("index.html").match(new RegExp(`<meta (?:name|property)="${key}" content="([^"]*)">`))?.[1];

describe("the site to a robot", () => {
  it("lists the home page and every page with an address of its own", () => {
    const listed = [...read("public/sitemap.xml").matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
    const canonical = new Set(["/", ...LEGAL_PAGES.map((p) => p.canonicalPath)].map((p) => SITE + p));
    expect(new Set(listed)).toEqual(canonical);
    expect(listed).toHaveLength(canonical.size);
    expect(read("public/robots.txt")).toContain(`Sitemap: ${SITE}/sitemap.xml`);
  });

  it("keeps the previews out of the index", () => {
    for (const host of ["dev.ohmywind.fr", "*.openwind.pages.dev"]) {
      expect(read("public/_headers")).toContain(`https://${host}/*\n  X-Robots-Tag: noindex, nofollow`);
    }
  });

  it("reads in French, as the page says it is", () => {
    expect(read("index.html")).toContain(`<title>${common["common.siteTitle"]}</title>`);
    expect(meta("description")).toMatch(/^Quand partir à la voile/);
    expect(meta("og:description")).toBe(meta("description"));
  });

  it("shares a picture of the size it announces", () => {
    expect(meta("twitter:card")).toBe("summary_large_image");
    expect(meta("og:image")).toBe(`${SITE}/partage.png`);
    expect(meta("twitter:image")).toBe(meta("og:image"));
    const png = readFileSync(at("public/partage.png"));
    expect([png.readUInt32BE(16), png.readUInt32BE(20)]).toEqual([Number(meta("og:image:width")), Number(meta("og:image:height"))]);
    expect(PRECACHE_GLOB_IGNORES).toContain("partage.png");
  });
});

describe("the service worker's fallback", () => {
  const denied = (path: string) => NAVIGATE_FALLBACK_DENYLIST.some((re) => re.test(path));

  it("leaves the files and the redirections to the network", () => {
    for (const path of ["/robots.txt", "/sitemap.xml", "/partage.png", "/youtube", "/app"]) expect(denied(path), path).toBe(true);
  });

  it("keeps the pages of the app, with their query", () => {
    for (const path of ["/", "/plan?wpts=48.38,-4.49;48.28,-4.60", "/a-propos", "/libramer/recherche", "/?center=48.38,-4.49&zoom=11"]) {
      expect(denied(path), path).toBe(false);
    }
  });
});
