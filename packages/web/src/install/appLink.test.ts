// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import { appLinkTarget } from "./appLink";
import { STORE_URLS } from "./stores";

const ORIGIN = "https://ohmywind.fr/app";

describe("appLinkTarget", () => {
  it("sends Android to Google Play", () => {
    const ua = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36";
    expect(appLinkTarget(ua, ORIGIN)).toBe(STORE_URLS.android);
  });

  it("sends an iPhone to the App Store", () => {
    const ua = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1";
    expect(appLinkTarget(ua, ORIGIN)).toBe(STORE_URLS.ios);
  });

  it("sends an iPad that says so to the App Store", () => {
    const ua = "Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1";
    expect(appLinkTarget(ua, ORIGIN)).toBe(STORE_URLS.ios);
  });

  it("sends a computer to the site, on the origin it came from", () => {
    const ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36";
    expect(appLinkTarget(ua, ORIGIN)).toBe("https://ohmywind.fr/");
    expect(appLinkTarget(ua, "https://dev.ohmywind.fr/app")).toBe("https://dev.ohmywind.fr/");
  });

  it("sends a visitor without user agent to the site", () => {
    expect(appLinkTarget("", ORIGIN)).toBe("https://ohmywind.fr/");
  });
});
