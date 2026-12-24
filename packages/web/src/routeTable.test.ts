// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import { matchRoute } from "./routeTable";

describe("matchRoute", () => {
  it("resolves every page the app publishes", () => {
    expect(matchRoute("/")).toBe("explore");
    expect(matchRoute("/plan")).toBe("plan");
    expect(matchRoute("/comparer")).toBe("compare");
    expect(matchRoute("/config")).toBe("config");
    expect(matchRoute("/methodologie")).toBe("methodologie");
    expect(matchRoute("/methodologie/courants")).toBe("methodologie-courants");
    expect(matchRoute("/courants/retour")).toBe("current-report");
    expect(matchRoute("/confidentialite")).toBe("confidentialite");
    expect(matchRoute("/conditions")).toBe("conditions");
    expect(matchRoute("/terms")).toBe("conditions");
    expect(matchRoute("/libramer")).toBe("libramer");
    expect(matchRoute("/libramer/recherche")).toBe("research");
    expect(matchRoute("/libramer/recherche/courant-sans-bouee")).toBe("research-buoys");
    expect(matchRoute("/presse")).toBe("press");
    expect(matchRoute("/a-propos")).toBe("about");
    expect(matchRoute("/a-propos/nouveautes")).toBe("whats-new");
    expect(matchRoute("/nouveautes")).toBe("whats-new");
    expect(matchRoute("/presse/communique")).toBe("press-release");
    expect(matchRoute("/transfert")).toBe("transfer");
  });

  it("answers not-found for an unknown path", () => {
    // Was the explore map, under an address that does not exist.
    expect(matchRoute("/plans")).toBe("not-found");
    expect(matchRoute("/PLAN")).toBe("not-found");
    expect(matchRoute("/plan/leg/2")).toBe("not-found");
    expect(matchRoute("/wp-admin")).toBe("not-found");
  });

  it("does not answer from the prototype chain", () => {
    // A path is untrusted input. With an object literal these would still be
    // safe thanks to the leading slash; the Map makes it true without the
    // reasoning.
    expect(matchRoute("/constructor")).toBe("not-found");
    expect(matchRoute("constructor")).toBe("not-found");
    expect(matchRoute("__proto__")).toBe("not-found");
  });
});
