// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/** The content policy of `public/_headers`, held to what the app really does. */

import { createHash } from "node:crypto";
import { readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const at = (path: string) => fileURLToPath(new URL(`../${path}`, import.meta.url));
const read = (path: string) => readFileSync(at(path), "utf8");

const headers = read("public/_headers");
const line = headers.split("\n").find((l) => l.trim().startsWith("Content-Security-Policy-Report-Only:"))!;
const policy = new Map(
  line
    .slice(line.indexOf(":") + 1)
    .split(";")
    .map((d) => d.trim().split(/\s+/))
    .map(([name, ...sources]) => [name, sources] as const),
);

describe("Content-Security-Policy-Report-Only", () => {
  it("fits on a line Cloudflare Pages accepts", () => {
    for (const l of headers.split("\n")) expect(l.length).toBeLessThanOrEqual(2000);
  });

  it("knows the inline script of index.html, and no other is there", () => {
    const inline = [...read("index.html").matchAll(/<script(?![^>]*(?:src=|ld\+json))[^>]*>([\s\S]*?)<\/script>/g)];
    const hashes = inline.map((m) => `'sha256-${createHash("sha256").update(m[1]).digest("base64")}'`);
    expect(policy.get("script-src")).toEqual(["'self'", ...hashes]);
  });

  it("lists every host the code asks for data, a tile or an address", () => {
    const sources = (readdirSync(at("src"), { recursive: true }) as string[])
      .filter((f) => /\.tsx?$/.test(f) && !f.includes(".test."))
      .map((f) => read(`src/${f}`))
      .join("\n");
    // The other addresses of the code are links and credits.
    const asked = sources.match(
      /https:\/\/(?:[\w-]+\.)*(?:open-meteo\.com|komoot\.io|hf\.space|tiles?\.[\w.]+|nominatim\.[\w.]+)(?=\/v1|\/api|\/styles|\/seamark|\/\{|\/search|\/reverse|"|`)/g,
    );
    const hosts = new Set(asked!.filter((url) => url !== "https://open-meteo.com"));
    expect(hosts.size).toBeGreaterThanOrEqual(8);
    for (const host of hosts) expect(policy.get("connect-src")).toContain(host);
  });

  it("leaves other pages free to show the plan in a frame", () => {
    expect(headers).not.toMatch(/^\s+[^#]*(?:frame-ancestors|X-Frame-Options)/m);
  });
});
