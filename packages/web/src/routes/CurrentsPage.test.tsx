// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { clearMarineCache } from "../api/marine";
import { CurrentsPage } from "./CurrentsPage";

// The way to a report is off until the server can keep one: on here, so that
// the card is tested as it will be.
vi.mock("../config/currentsLinks", async (original) => ({
  ...(await original<typeof import("../config/currentsLinks")>()),
  CURRENT_REPORT_ENABLED: true,
}));
vi.mock("../utils/currentsChart", () => ({ addCurrentsChart: () => ({ setTheme: () => undefined }) }));
vi.mock("../utils/speedRasters", () => ({ loadSpeedRasters: async () => [], loadSourceRasters: async () => [] }));

// Shapes of the contract, with made-up figures.
const TRUST = { place: "Raz de Sein", basis: "published", speed: { level: "good", error_pct: 20 }, timing: { level: "fair" } };
const PASSES = {
  passes: [
    { name: "Raz de Sein", lat: 48.0345, lon: -4.7722, source: "shom_c2d_560_sein", peak_kt: 5, confidence: TRUST },
    { name: "Barre d'Étel", lat: 47.6401, lon: -3.2142, source: "marc_sudbzh_250m", unknown: { reason: "too_weak" } },
  ],
};
const SOURCES = {
  sources: [
    { id: "marc", labels: ["marc_sudbzh_250m"], area_km2: 9, counts: { good: 1, fair: 0, poor: 2, unknown: 1 } },
    { id: "shom", labels: ["shom_c2d_"], area_km2: 5, counts: { good: 0, fair: 0, poor: 0, unknown: 0 } },
  ],
};

let explain: (lat: number, lon: number) => object | null;
/** What `/marine/marc?parts=1` answers, of the hours asked. */
let hours: (times: string[]) => object | null;
let files: boolean;

const flow = (n: number, speed_kn: number, direction_to_deg: number) => ({
  speed_kn: Array.from({ length: n }, () => speed_kn),
  direction_to_deg: Array.from({ length: n }, () => direction_to_deg),
});
/** A tide to the east, a general current to the north, no waves. */
const summed = (mix: object) => (times: string[]) => {
  const n = times.length;
  return {
    times,
    current_speed_kn: flow(n, 0.5, 0).speed_kn,
    current_direction_to_deg: flow(n, 0, 53).direction_to_deg,
    mix,
    parts: { tide: flow(n, 0.4, 90), general: flow(n, 0.3, 0), waves: flow(n, 0, 0) },
  };
};

beforeEach(() => {
  files = true;
  hours = () => null;
  sessionStorage.clear();
  localStorage.clear();
  clearMarineCache();
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: false, media: query, addEventListener: () => undefined, removeEventListener: () => undefined }));
  Element.prototype.scrollIntoView = vi.fn();
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const url = new URL(String(input), "http://localhost");
    const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
    // The host answers a missing file with its own page.
    if (url.pathname.endsWith("passes.json")) return files ? json(PASSES) : new Response("<!doctype html>");
    if (url.pathname.endsWith("served_sources.json")) return files ? json(SOURCES) : new Response("<!doctype html>");
    if (url.pathname.endsWith("/explain")) {
      const body = explain(Number(url.searchParams.get("lat")), Number(url.searchParams.get("lon")));
      return body ? json(body) : json({}, 503);
    }
    if (url.pathname.endsWith("/marine/marc")) {
      expect(url.searchParams.get("parts")).toBe("1");
      const [start, end] = ["start", "end"].map((k) => Date.parse(url.searchParams.get(k)!));
      const times = Array.from({ length: (end - start) / 3_600_000 + 1 }, (_, i) => new Date(start + i * 3_600_000).toISOString());
      const body = hours(times);
      return body ? json(body) : json({}, 503);
    }
    return json({}, 404);
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function open(address: string) {
  window.history.replaceState(null, "", address);
  const view = render(<CurrentsPage />);
  await act(async () => {
    await new Promise((r) => setTimeout(r, 0));
  });
  return view;
}
const sheet = () => document.querySelector(".cur-sheet") as HTMLElement;
/** The grid of the source is the one figure of the card: no speed, no error. */
const withoutResolution = () => (sheet().textContent ?? "").replace(/Résolution(point à moins de )?[\d,]+\u00a0k?m/, "");

describe("the card of a point", () => {
  it("gives an assessed pass its trust, its source and its two ways out", async () => {
    explain = () => ({ answer: { kind: "atlas", source: "shom_c2d_560_sein" }, confidence: TRUST });
    await open("/methodologie/courants?lat=48.0345&lon=-4.7722");
    expect(within(sheet()).getByRole("heading", { name: "Raz de Sein" })).toBeTruthy();
    expect(sheet().textContent).not.toMatch(/nœud|annonc/);
    expect(sheet().textContent).toMatch(/Pour la vitesse.*bonne.*Pour les horaires.*moyenne/);
    expect(withoutResolution()).not.toMatch(/%|\d/);
    expect(within(sheet()).getByRole("button", { name: /Source\s*SHOM/ })).toBeTruthy();
    expect(within(sheet()).getByRole("link", { name: "Voir les prévisions" }).getAttribute("href")).toBe("/?center=48.03450,-4.77220&zoom=11");
    expect(within(sheet()).getByRole("link", { name: /Vous y étiez/ }).getAttribute("href")).toBe("/courants/retour?lat=48.0345&lon=-4.7722&nom=Raz%20de%20Sein");
  });

  it("warns, as the spot does, where the source reads the pass too low", async () => {
    explain = () => ({ answer: { kind: "atlas", source: "cmems_nws_1500m" } });
    await open("/methodologie/courants?lat=58.7&lon=-3.2");
    await waitFor(() => expect(sheet().textContent).toMatch(/Courant plus fort qu'annoncé ici.*Pentland.*16\skn/));
  });

  it("says why a pass is unknown, and gives no figure at all", async () => {
    explain = () => ({ answer: { kind: "unknown", source: "marc_sudbzh_250m" }, unknown: { zone: "Barre d'Étel", reason: "too_weak", fields: ["current"], max_spring_kt: 6 } });
    await open("/methodologie/courants?lat=47.6401&lon=-3.2142");
    expect(within(sheet()).getByText("Inconnu")).toBeTruthy();
    expect(within(sheet()).getByText("Un courant passe ici, parfois fort, mais notre source ne le voit presque pas.")).toBeTruthy();
    expect(withoutResolution()).not.toMatch(/\d/);
  });

  it("does not contradict the hatching of the map with a server older than the file", async () => {
    explain = () => ({ answer: { kind: "atlas", source: "marc_sudbzh_250m", max_tide_kt: 0.2 } });
    await open("/methodologie/courants?lat=47.6401&lon=-3.2142");
    expect(within(sheet()).getByText("Inconnu")).toBeTruthy();
    expect(withoutResolution()).not.toMatch(/\d/);
  });

  it("gives a point at sea the card of a pass, by its coordinates, and says what was not assessed without a gauge", async () => {
    explain = () => ({ answer: { kind: "atlas", source: "marc_finis_250m", max_tide_kt: 2.14 } });
    await open("/methodologie/courants?lat=48.3&lon=-5.2");
    expect(sheet().textContent).not.toMatch(/nœud|annonc/);
    expect(sheet().textContent).toContain("À quel point s'y fier ?Pour la vitessepas encore évaluéPour les horairespas encore évalué");
    expect(sheet().querySelector(".ow-gauge")).toBeNull();
    expect(within(sheet()).getByRole("button", { name: /Source\s*Ifremer/ })).toBeTruthy();
    expect(sheet().textContent).toContain("Résolution250\u00a0m");
    expect(within(sheet()).getByRole("link", { name: "Voir les prévisions" })).toBeTruthy();
    expect(within(sheet()).getByRole("link", { name: /Vous y étiez/ })).toBeTruthy();
    expect(within(sheet()).getByRole("heading", { level: 2 }).textContent).toMatch(/48/);
  });

  const rows = () =>
    within(sheet())
      .getAllByRole("row")
      .slice(1)
      .map((row) => `${within(row).getByRole("rowheader").textContent} | ${within(row).getAllByRole("cell")[0].querySelector(".sr-only")?.textContent}`);

  it("shows the coming hours at once, and folds what they are made of", async () => {
    explain = () => ({ answer: { kind: "atlas", source: "marc_manga_700m" } });
    hours = summed({ tide: 1, general: 0.6, waves: 0.7, general_source: "smoc" });
    await open("/methodologie/courants?lat=47.5&lon=-5&zoom=9");
    expect(rows()).toEqual(["Courantnœuds | 0,5 nœuds, vers 53°"]);
    expect(within(sheet()).getAllByRole("columnheader")).toHaveLength(48);
    expect(within(sheet()).getAllByRole("columnheader")[0].textContent).toBe("Maint.");
    const button = within(sheet()).getByRole("button", { name: "Voir les composantes" });
    expect(button.getAttribute("aria-expanded")).toBe("false");
    fireEvent.click(button);
    expect(within(sheet()).getByRole("button", { name: "Masquer les composantes" }).getAttribute("aria-expanded")).toBe("true");
    expect(rows()).toEqual([
      "Courantnœuds | 0,5 nœuds, vers 53°",
      "MaréeIfremer ×\u00a01 | 0,4 nœuds, vers 90°",
      "Courant généralMercator ×\u00a00,6 | 0,3 nœuds, vers 0°",
      "VaguesMercator ×\u00a00,7 | presque nul",
    ]);
    expect(within(sheet()).getByRole("link", { name: "Comprendre le calcul" }).getAttribute("href")).toBe("#les-trois-parts-du-courant");
  });

  it("names the regional model where the general current is its own", async () => {
    explain = () => ({ answer: { kind: "global", source: "openmeteo_smoc" } });
    hours = summed({ tide: 1, general: 0.72, waves: 0, general_source: "cmems_med" });
    await open("/methodologie/courants?lat=39.5&lon=2&zoom=9");
    fireEvent.click(within(sheet()).getByRole("button", { name: "Voir les composantes" }));
    expect(rows()[2]).toContain("Courant généralCopernicus ×\u00a00,72");
  });

  it("keeps the anchor of a link of the text, on an address it did not write itself", async () => {
    explain = () => ({ answer: { kind: "atlas", source: "marc_manga_700m" } });
    await open("/methodologie/courants?lat=47.5&lon=-5&zoom=9");
    window.history.pushState(null, "", `${window.location.search}#les-trois-parts-du-courant`);
    act(() => void window.dispatchEvent(new PopStateEvent("popstate")));
    expect(window.location.hash).toBe("#les-trois-parts-du-courant");
    act(() => void window.dispatchEvent(new HashChangeEvent("hashchange")));
    const heading = await screen.findByRole("heading", { name: "Les trois parts du courant" }, { timeout: 5000 });
    // The scroll is an effect: it may come just after the heading itself.
    await waitFor(() => expect(vi.mocked(Element.prototype.scrollIntoView).mock.contexts).toContain(heading));
  });

  it("says that only the tide counts in enclosed water", async () => {
    explain = () => ({ answer: { kind: "shom", source: "shom_c2d_560_rade_brest" } });
    hours = summed({ tide: 1, general: 0, waves: 0, general_source: "smoc" });
    await open("/methodologie/courants?lat=48.335&lon=-4.45&zoom=11");
    fireEvent.click(within(sheet()).getByRole("button", { name: "Voir les composantes" }));
    expect(sheet().textContent).toContain("seule la marée compte");
  });

  it("says when the tide is alone for want of the rest", async () => {
    explain = () => ({ answer: { kind: "shom", source: "shom_c2d_560_rade_brest" } });
    hours = (times) => ({ ...summed({})(times), mix: undefined, parts: undefined, tide_only: true });
    await open("/methodologie/courants?lat=48.2&lon=-5.6&zoom=11");
    expect(sheet().textContent).toContain("sont indisponibles pour l'instant : seule la marée est comptée");
  });

  it("shows a current without parts alone, and no hours where the current is unknown", async () => {
    explain = () => ({ answer: { kind: "shom", source: "shom_c2d_560_rade_brest" } });
    hours = (times) => ({ ...summed({})(times), mix: undefined, parts: undefined });
    await open("/methodologie/courants?lat=48.336&lon=-4.45&zoom=11");
    expect(rows()).toHaveLength(1);
    expect(within(sheet()).queryByRole("button", { name: "Voir les composantes" })).toBeNull();
    cleanup();
    explain = () => ({ answer: { kind: "unknown", reason: "too_weak", zone: "Barre d'Étel" } });
    await open("/methodologie/courants?lat=47.6401&lon=-3.2142&zoom=12");
    expect(within(sheet()).queryByRole("table")).toBeNull();
  });

  it("trusts the source where nothing was compared, whatever an older server supposes", async () => {
    // Off Norfolk: a strong tide, a 1.5 km grid, no measurement.
    explain = () => ({
      answer: { kind: "atlas", source: "cmems_nws_1500m", max_tide_kt: 2.9 },
      plan: { tidal_gap: { zone: "zone > 1,5 kt", kind: "mask", km: 0 } },
    });
    await open("/methodologie/courants?lat=53.415&lon=1.548");
    expect(sheet().textContent).not.toMatch(/faux|faible|pas assez fine/);
    expect(sheet().textContent).toContain("Pour la vitessepas encore évalué");
  });

  it("chooses the centre of the map with Enter", async () => {
    explain = () => ({ answer: { kind: "atlas", source: "marc_finis_250m", max_tide_kt: 2 } });
    await open("/methodologie/courants");
    fireEvent.keyDown(document.querySelector(".cur-canvas")!, { key: "Enter" });
    expect(window.location.search).toMatch(/^\?lat=50(\.0\d*)?&lon=-2(\.0\d*)?$/);
  });

  it("says « on land », with nothing to follow", async () => {
    explain = () => ({ answer: { kind: "land" } });
    await open("/methodologie/courants?lat=48.2&lon=-3.5");
    expect(sheet().textContent).toBe("À terre. Touchez une passe ou un point en mer.");
  });

  it("says plainly that the server does not answer, and makes nothing up", async () => {
    explain = () => null;
    await open("/methodologie/courants?lat=48.3&lon=-5.2");
    expect(within(sheet()).getByText(/Nous n'arrivons pas à lire le courant ici/)).toBeTruthy();
    expect(within(sheet()).queryByRole("link", { name: /Vous y étiez/ })).toBeNull();
    cleanup();
    // A pass keeps what the file says of it.
    await open("/methodologie/courants?lat=48.0345&lon=-4.7722");
    expect(sheet().textContent).toMatch(/Pour la vitesse.*bonne/);
  });
});

describe("the page around it", () => {
  beforeEach(() => {
    explain = () => ({ answer: { kind: "atlas", source: "marc_finis_250m", max_tide_kt: 2 } });
  });

  it("does without its two files", async () => {
    files = false;
    await open("/methodologie/courants?lat=48.3&lon=-5.2");
    expect(sheet().textContent).toContain("À quel point s'y fier ?");
    expect(document.querySelectorAll(".cur-source-row")).toHaveLength(7);
    expect(screen.queryByText("Pas encore évaluée")).toBeNull();
  });

  it("puts every pass on the map as a button that chooses it, and keeps it in the address", async () => {
    await open("/methodologie/courants?lat=48.3&lon=-5.2");
    fireEvent.click(document.querySelector('[aria-label="Barre d\'Étel, courant inconnu"]')!);
    expect(window.location.search).toBe("?lat=47.6401&lon=-3.2142");
    expect(within(sheet()).getByRole("heading", { name: "Barre d'Étel" })).toBeTruthy();
  });

  it("keeps the point chosen in full screen in the address once out of it", async () => {
    await open("/methodologie/courants?lat=48.0345&lon=-4.7722");
    // Full screen is one more entry of the history, left by going back.
    window.history.pushState({ layer: 1 }, "");
    fireEvent.click(screen.getByRole("button", { name: /Barre d'Étel/ }));
    await act(async () => {
      const left = new Promise((r) => window.addEventListener("popstate", r, { once: true }));
      window.history.back();
      await left;
    });
    expect(window.location.search).toBe("?lat=47.6401&lon=-3.2142");
  });

  it("turns the chips into plain dots, and nothing else, when the trust is hidden", async () => {
    await open("/methodologie/courants?lat=48.3&lon=-5.2");
    expect(document.querySelectorAll(".cur-canvas .cur-chip")).toHaveLength(2);
    fireEvent.click(screen.getByRole("switch", { name: "Afficher la confiance" }));
    expect(document.querySelectorAll(".cur-canvas .cur-chip")).toHaveLength(0);
    expect(document.querySelectorAll(".cur-canvas .cur-dot")).toHaveLength(2);
  });

  it("unfolds the source of the card, which says it is the one used here", async () => {
    await open("/methodologie/courants?lat=48.3&lon=-5.2");
    fireEvent.click(within(sheet()).getByRole("button", { name: /Ifremer/ }));
    const row = document.getElementById("source-marc")!;
    expect(row.textContent).toContain("Utilisée ici");
    expect(row.textContent).toContain("4 lieux évalués");
    expect(row.textContent).toContain("bonne 1, faible 2, inconnu 1");
    expect(document.getElementById("source-shom")!.textContent).toContain("Pas encore évaluée");
  });

  it("scrolls to nothing once the page is left", async () => {
    await open("/methodologie/courants?lat=48.3&lon=-5.2");
    vi.useFakeTimers();
    try {
      fireEvent.click(within(sheet()).getByRole("button", { name: /Ifremer/ }));
      cleanup();
      expect(vi.getTimerCount()).toBe(0);
    } finally {
      vi.useRealTimers();
    }
  });

  it("goes back where one came from, home after a direct link", async () => {
    await open("/methodologie/courants");
    expect(screen.getByRole("link", { name: "Retour" }).getAttribute("href")).toBe("/");
    expect(sheet().textContent).toBe("Touchez une passe ou un point en mer.");
    cleanup();
    sessionStorage.setItem("ow_currents_return_to", "/?lat=48&lon=-5");
    await open("/methodologie/courants?lat=48&lon=-5");
    expect(screen.getByRole("link", { name: "Retour" }).getAttribute("href")).toBe("/?lat=48&lon=-5");
  });
});
