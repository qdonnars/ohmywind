// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * The five views of the panel, mounted for real.
 *
 * The point is the branch, not the pixels: each view is reached by one shape
 * of the session, and reaching it must not need a prop bag. These tests are
 * also what makes the split safe to keep going: a sub-component that reaches
 * for something the context does not carry fails here rather than at runtime.
 */
import { describe, it, expect, vi, afterEach, beforeEach } from "vitest";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { PlanSidebar } from "./PlanSidebar";
import { ReturnBanner } from "./ReturnBanner";
import { DepartureSlider } from "./sidebar/DepartureSlider";
import { StatBand } from "./PlanStates";
import { PlanProvider } from "./session/PlanProvider";
import type { PlanContextValue } from "./session/planContext";
import { createInitialState, type PlanState } from "./session/reducer";
import type { InitialSession } from "./session/initial";
import type { PlanActions } from "./session/usePlanSession";
import type { PassageReport, PassageTide, ComplexityScore, PassageWindow, Archetype } from "./types";
import { saveAvoidNight } from "../config/avoidNightPreference";
import { resetPolarConfigSnapshot } from "../config/usePolarConfig";
import { capitalise, fmtClock, fmtDay, toNaiveLocal, toTzAware } from "../domain/datetime";
import { presetLatest } from "./compare/slots";
import type { ReactNode } from "react";
import { LG_MEDIA_QUERY } from "../hooks/useMediaQuery";
import { RouteChangedBanner } from "./sidebar/parts";
import { initialStack, hideSettings, isSettingsOpen } from "../settings/settingsStore";

const MARSEILLE: [number, number] = [43.29, 5.37];
const PORQUEROLLES: [number, number] = [43.0, 6.2];
const MID: [number, number] = [43.15, 5.8];

const passage = (): PassageReport => ({
  archetype: "cruiser_30ft",
  departure_time: "2026-09-10T08:00:00+02:00",
  arrival_time: "2026-09-10T18:00:00+02:00",
  duration_h: 10,
  distance_nm: 55,
  efficiency: 0.75,
  model: "meteofrance_arome_france_hd",
  segments: [
    {
      start: { lat: 43.29, lon: 5.37 },
      end: { lat: 43.0, lon: 6.2 },
      distance_nm: 55,
      bearing_deg: 128,
      start_time: "2026-09-10T08:00:00+02:00",
      end_time: "2026-09-10T18:00:00+02:00",
      tws_kn: 12,
      twd_deg: 300,
      twa_deg: 170,
      polar_speed_kn: 5.5,
      boat_speed_kn: 5.5,
      duration_h: 10,
      hs_m: 0.6,
      wave_derate_factor: 1,
    },
  ],
  warnings: ["vent faible : passage très lent"],
});

const complexity = (): ComplexityScore => ({
  level: 2,
  label: "Modéré",
  wind_level: 2,
  wind_label: "Modéré",
  sea_level: 1,
  sea_label: "Calme",
  tws_max_kn: 14,
  hs_max_m: 0.8,
  rationale: "",
});

const aWindow = (): PassageWindow => ({
  departure: "2026-09-11T06:00:00+02:00",
  arrival: "2026-09-11T16:00:00+02:00",
  duration_h: 10,
  distance_nm: 55,
  complexity: { level: 2, label: "Modéré", tws_max_kn: 14, rationale: "" },
  conditions_summary: {
    tws_min_kn: 8,
    tws_max_kn: 14,
    predominant_sail_angle: "largue",
    hs_min_m: 0.3,
    hs_max_m: 0.8,
  },
  warnings: [],
});

const ARCHETYPES: Archetype[] = [
  {
    slug: "cruiser_30ft",
    name: "Croiseur 30 pieds",
    length_ft: 30,
    type: "monocoque",
    category: "croisière",
    examples: ["Sun Odyssey 32"],
    performance_class: "standard",
  },
];

const baseSession: InitialSession = {
  waypoints: [MARSEILLE, PORQUEROLLES],
  originWaypoints: [MARSEILLE, PORQUEROLLES],
  archetype: "cruiser_30ft",
  departure: "2026-09-10T08:00",
  timeAnchor: "departure",
  mode: "single",
  compareAxis: "slots",
  sweepEarliest: "2026-09-10T08:00",
  sweepLatest: "2026-09-12T08:00",
  sweepIntervalHours: 3,
  fromCompareLink: false,
  tracks: [],
  tracksStale: false,
  passage: null,
  complexity: null,
  windows: null,
  metaWarnings: [],
  forecastUpdatedAt: null,
  windowsUpdatedAt: null,
  isStale: false,
  actionTaken: true,
  center: null,
  link: null,
  urlError: null,
  mount: { rewriteUrl: false, fetch: null },
  sources: { route: "url", boat: "url", departure: "url" },
};

function stubActions(): PlanActions {
  return {
    appendWaypoint: vi.fn(),
    moveWaypoint: vi.fn(),
    insertWaypoint: vi.fn(),
    deleteWaypoint: vi.fn(),
    setArchetype: vi.fn(),
    selectPerso: vi.fn(),
    setDeparture: vi.fn(),
    setTimeAnchor: vi.fn(),
    clearLinkSettings: vi.fn(),
    revertRouteRepair: vi.fn(),
    openForm: vi.fn(),
    openCompare: vi.fn(),
    closeCompare: vi.fn(),
    keepPlan: vi.fn(),
    applySweep: vi.fn(),
    startVariant: vi.fn(),
    addVariantPoint: vi.fn(),
    moveVariantPoint: vi.fn(),
    insertVariantPoint: vi.fn(),
    deleteVariantPoint: vi.fn(),
    cancelVariant: vi.fn(),
    finishVariant: vi.fn(),
    computeTracks: vi.fn(),
    computeTrack: vi.fn(),
    rerun: vi.fn(),
    openTrack: vi.fn(),
    selectTrack: vi.fn(),
    removeTrack: vi.fn(),
    highlightTrack: vi.fn(),
    applyTrackDeparture: vi.fn(),
    selectLeg: vi.fn(),
    selectStep: vi.fn(),
    compute: vi.fn(),
    computeWindows: vi.fn(),
    selectWindow: vi.fn(),
    reset: vi.fn(),
    restorePlan: vi.fn(),
    pickTrack: vi.fn(),
    pickWindow: vi.fn(),
  };
}

function mountWith(
  children: ReactNode,
  state: Partial<PlanState> = {},
  extra: Partial<PlanContextValue> = {},
): PlanContextValue {
  const value: PlanContextValue = {
    state: { ...createInitialState(baseSession), ...state },
    actions: stubActions(),
    archetypes: ARCHETYPES,
    isLoading: false,
    compute: vi.fn(),
    computeWindows: vi.fn(),
    notify: vi.fn(),
    ...extra,
  };
  render(<PlanProvider value={value}>{children}</PlanProvider>);
  return value;
}

function mount(state: Partial<PlanState> = {}, extra: Partial<PlanContextValue> = {}): PlanContextValue {
  return mountWith(<PlanSidebar />, state, extra);
}

beforeEach(() => {
  localStorage.clear();
  resetPolarConfigSnapshot();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

/** From lg up: jsdom has no matchMedia, and without one the panel lays
    itself out for a phone. */
function asDesktop() {
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: query === LG_MEDIA_QUERY,
    addEventListener: () => {},
    removeEventListener: () => {},
  }));
}

describe("PlanSidebar views", () => {
  it("shows a skeleton while computing, and no result", () => {
    mount({ passage: passage(), complexity: complexity(), isStale: true }, { isLoading: true });
    expect(screen.queryByText(/Recalculer/)).toBeNull();
    expect(screen.queryByRole("button", { name: "Nouveau plan" })).toBeNull();
  });

  it.each([
    ["while newer figures are computed", {}, { isLoading: true }, "Calcul en cours"],
    ["while the server wakes up", { retry: { at: Date.now() + 20_000, attempt: 1, max: 4 } }, {}, "Le serveur météo se réveille"],
    ["when that computation fails", { apiError: "Impossible de joindre le serveur." }, {}, "Impossible de joindre le serveur."],
  ])("keeps the plan on screen %s", (_label, over, context, said) => {
    asDesktop();
    mount({ passage: passage(), complexity: complexity(), ...over }, context);
    expect(screen.getByText(said)).toBeTruthy();
    expect(screen.getByRole("button", { name: /^1 → 2/ })).toBeTruthy();
  });

  it("says after a while that the server may be waking up, with a way to ask again", () => {
    vi.useFakeTimers();
    try {
      const value = mount({ pending: { id: 1, kind: "single", editSeq: 0 } }, { isLoading: true });
      expect(screen.queryByRole("button", { name: "Réessayer" })).toBeNull();
      act(() => vi.advanceTimersByTime(10_000));
      expect(screen.getByText(/Le serveur se réveille peut-être/)).toBeTruthy();
      fireEvent.click(screen.getByRole("button", { name: "Réessayer" }));
      expect(value.actions.rerun).toHaveBeenCalledTimes(1);
    } finally {
      vi.useRealTimers();
    }
  });

  it("shows the error over the form, so the date it complains about can be changed", async () => {
    const value = mount({ apiError: "Choisissez un départ plus proche." });
    expect(screen.getByRole("alert").textContent).toContain("Choisissez un départ plus proche.");
    expect(screen.getByRole("slider", { name: /départ/i })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Nouveau plan" })).toBeTruthy();
    // One way to ask again, not two.
    expect(screen.queryByRole("button", { name: "Réessayer" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /Calculer le passage/ }));
    expect(value.compute).toHaveBeenCalledTimes(1);
  });

  it("shows the error under the comparison head, with the way back, when it failed there", async () => {
    const value = mount({ mode: "compare", apiError: "boom" });
    expect(screen.getByText("boom")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Revenir au plan" }));
    expect(value.actions.closeCompare).toHaveBeenCalledTimes(1);
  });

  it("shows the empty state under two waypoints, with no mode to pick and nothing to reset", () => {
    mount({ waypoints: [MARSEILLE] });
    expect(screen.getByText("Tracez votre trajet")).toBeTruthy();
    expect(screen.queryByRole("tab")).toBeNull();
    expect(screen.queryByRole("button", { name: "Nouveau plan" })).toBeNull();
  });

  it("offers to compute or to open the form before anything was asked", async () => {
    const value = mount({ actionTaken: false });
    // The compact step and the form are both in the DOM: CSS picks one per
    // layout, jsdom shows both.
    const calculate = screen.getAllByRole("button", { name: /Calculer le passage/ });
    expect(calculate.length).toBeGreaterThanOrEqual(1);
    await userEvent.click(screen.getByRole("button", { name: "Régler le départ ou le bateau" }));
    expect(value.actions.openForm).toHaveBeenCalledTimes(1);
    await userEvent.click(calculate[0]);
    expect(value.compute).toHaveBeenCalledTimes(1);
  });

  it("shows the single form and computes on demand, the trash beside the action", async () => {
    const value = mount();
    expect(screen.getByRole("button", { name: "Nouveau plan" })).toBeTruthy();
    const button = screen.getByRole("button", { name: /Calculer le passage/ });
    await userEvent.click(button);
    expect(value.compute).toHaveBeenCalledTimes(1);
  });

  it("shows the passage from lg up, its alerts folded with their kinds, its legs, and the doors last", async () => {
    asDesktop();
    const value = mount({ passage: passage(), complexity: complexity(), forecastUpdatedAt: "2026-09-09T06:00:00Z" });
    // Folded: one line saying how many and about what, unfolded on a tap.
    expect(screen.queryByText("Vent faible : passage très lent")).toBeNull();
    // The name computation drops the spaces around the middle dot.
    await userEvent.click(screen.getByRole("button", { name: /1 alerte.vent/ }));
    expect(screen.getByText("Vent faible : passage très lent")).toBeTruthy();
    expect(screen.getByText(/Croiseur 30 pieds/)).toBeTruthy();
    // Recalculer and the trash at the end of the one recap row.
    expect(screen.getByRole("button", { name: "Recalculer" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Nouveau plan" })).toBeTruthy();
    // One row per leg, opening the build-up on click.
    expect(screen.getByRole("button", { name: /^1 → 2/ })).toBeTruthy();
    // Dated, since a plan may be reopened from the device days later; and
    // that one, computed long ago, carries the warning.
    expect(screen.getByText(/Prévisions du .*9 sept.* à \d\d:\d\d/)).toBeTruthy();
    expect(screen.getByRole("note").textContent).toMatch(/plus de 48 h/);
    // The two doors, after everything else.
    await userEvent.click(screen.getByRole("button", { name: "D'autres départs" }));
    expect(value.actions.openCompare).toHaveBeenCalledWith("slots");
    await userEvent.click(screen.getByRole("button", { name: "Un autre itinéraire" }));
    expect(value.actions.openCompare).toHaveBeenCalledWith("tracks");
    expect(value.actions.startVariant).toHaveBeenCalledTimes(1);
  });

  it.each([
    ["once the departure has passed", "2026-09-10T09:00:00+02:00", true],
    ["not while it is ahead", "2026-09-10T07:00:00+02:00", false],
  ])("says that the departure has passed, %s", (_label, now, said) => {
    asDesktop();
    vi.spyOn(Date, "now").mockReturnValue(Date.parse(now));
    mount({ passage: passage(), complexity: complexity(), forecastUpdatedAt: "2026-09-09T06:00:00Z" });
    expect(screen.queryByText(/^Départ passé/) !== null).toBe(said);
    vi.restoreAllMocks();
  });

  it("says at once that the drawn route cannot be held, on the leg and by the arrival too", () => {
    asDesktop();
    const p = passage();
    const message = "courant plus fort que le bateau : 9.3 kt";
    mount({
      passage: { ...p, segments: p.segments.map((s) => ({ ...s, overpowered: true, current_speed_kn: 9.3 })), warnings: [...p.warnings, message], notices: undefined },
      complexity: complexity(),
    });
    // An older server's sentence has no code: it stays folded with the rest.
    expect(screen.queryByText(/9\.3 kt/)).toBeNull();
    cleanup();
    mount({
      passage: {
        ...p,
        segments: p.segments.map((s) => ({ ...s, overpowered: true, current_speed_kn: 9.3 })),
        warnings: [message],
        notices: [{ code: "currents.overpowered", params: { current_range: "9.3", nm: "12", speed_range: "5.5" }, message }],
      },
      complexity: { ...complexity(), warnings: [] },
    });
    expect(screen.getByText(/^Courant plus fort que le bateau : 9,3 kn sur 12 nm/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /alerte/ })).toBeNull();
    expect(screen.getAllByText(/Courant plus fort que le bateau/).length).toBeGreaterThan(1);
    expect(screen.getByText(/^≈/)).toBeTruthy();
  });

  it("hides the legs, the alerts and the doors behind a recompute prompt from lg up once the route moved", () => {
    asDesktop();
    mount({ passage: passage(), complexity: complexity(), isStale: true });
    expect(screen.getByText(/Itinéraire modifié/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /^1 → 2/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /alerte/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "D'autres départs" })).toBeNull();
  });

  it("opens a leg through the session, not through local state", async () => {
    const value = mount({ passage: passage(), complexity: complexity() });
    await userEvent.click(screen.getByRole("button", { name: /^1 → 2/ }));
    expect(value.actions.selectLeg).toHaveBeenCalledWith(0);
  });

  it("offers the reset only once there is something to clear", () => {
    const withRoute = mount();
    expect(screen.getByRole("button", { name: "Nouveau plan" })).toBeTruthy();
    expect(withRoute.actions.reset).not.toHaveBeenCalled();
  });
});

// ── On a phone: the departure line, the banner, « Actualiser » ─────────────

describe("the plan on a phone", () => {
  const computed = { passage: passage(), complexity: complexity(), forecastUpdatedAt: "2026-09-09T06:00:00Z" };

  it("says the departure on one line, without the boat, the recompute, the trash or the doors", () => {
    mount(computed);
    expect(screen.getByText("Départ")).toBeTruthy();
    expect(screen.getByText(`${capitalise(fmtDay("2026-09-10T08:00"))} · ${fmtClock("2026-09-10T08:00")}`)).toBeTruthy();
    expect(screen.queryByText(/Croiseur 30 pieds/)).toBeNull();
    expect(screen.queryByRole("button", { name: "Recalculer" })).toBeNull();
    // The trash is a lg-only control (CSS), and the results do not mount it.
    expect(screen.queryByRole("button", { name: "Nouveau plan" })).toBeNull();
    expect(screen.queryByRole("button", { name: "D'autres départs" })).toBeNull();
    expect(screen.getByRole("button", { name: /^1 → 2/ })).toBeTruthy();
  });

  it("names the arrival when the plan is anchored on it", () => {
    mount({ ...computed, timeAnchor: "arrival" });
    expect(screen.queryByText("Départ")).toBeNull();
    expect(screen.getAllByText("Arrivée").length).toBeGreaterThan(0);
  });

  it("unfolds the departure, the anchor and the boat under « Modifier », the boat opening the settings on « Bateau »", async () => {
    mount(computed);
    const edit = screen.getByRole("button", { name: /Modifier/ });
    expect(edit.getAttribute("aria-expanded")).toBe("false");
    await userEvent.click(edit);
    expect(screen.getByRole("button", { name: /Fermer/ }).getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByRole("tablist", { name: "Ancrage horaire" })).toBeTruthy();
    const boat = screen.getByRole("button", { name: /Bateau.*Croiseur 30 pieds.*Réglages/ });
    await userEvent.click(boat);
    expect(isSettingsOpen()).toBe(true);
    expect(initialStack()).toEqual(["root", "boat"]);
    hideSettings();
  });

  it("ends the list on the forecast's date and « Actualiser », which computes again", async () => {
    const value = mount(computed);
    expect(screen.getByText(/Prévisions du .*9 sept/)).toBeTruthy();
    expect(screen.getByText(/^Aide à la décision/)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Actualiser" }));
    expect(value.compute).toHaveBeenCalledTimes(1);
  });

  it("puts « Recalculer » next to the message once the route moved, and nothing else of the plan", async () => {
    const value = mount({ ...computed, isStale: true });
    const banner = screen.getByRole("status");
    expect(within(banner).getByText("La route a changé")).toBeTruthy();
    expect(within(banner).getByText("Durées et conditions à mettre à jour.")).toBeTruthy();
    // One « Recalculer » on screen, the banner's; the forecast line and its
    // « Actualiser » go with the legs.
    expect(screen.getAllByRole("button", { name: /Recalculer/ })).toHaveLength(1);
    expect(screen.queryByRole("button", { name: "Actualiser" })).toBeNull();
    expect(screen.queryByRole("button", { name: /^1 → 2/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /alerte/ })).toBeNull();
    await userEvent.click(within(banner).getByRole("button", { name: "Recalculer" }));
    expect(value.compute).toHaveBeenCalledTimes(1);
  });

  it("heads the drawer with the banner when the route moved, the departure under it", () => {
    mount({ ...computed, isStale: true, waypoints: [MARSEILLE, MID, PORQUEROLLES] });
    const banner = screen.getByText("La route a changé");
    const departure = screen.getByText("Départ");
    expect(banner.compareDocumentPosition(departure) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getAllByRole("button", { name: /Recalculer/ })).toHaveLength(1);
  });

  it("keeps the banner under the departure when the departure or the boat made the plan stale", () => {
    mount({ ...computed, isStale: true });
    const banner = screen.getByText("La route a changé");
    const departure = screen.getByText("Départ");
    expect(banner.compareDocumentPosition(departure) & Node.DOCUMENT_POSITION_PRECEDING).toBeTruthy();
    expect(screen.getAllByRole("button", { name: /Recalculer/ })).toHaveLength(1);
  });

  it("drops the banner once the plan is computed again", () => {
    const value = mount({ ...computed, isStale: true });
    expect(screen.getByText("La route a changé")).toBeTruthy();
    cleanup();
    mountWith(<PlanSidebar />, { ...value.state, isStale: false });
    expect(screen.queryByText("La route a changé")).toBeNull();
    expect(screen.getByRole("button", { name: /^1 → 2/ })).toBeTruthy();
  });

  it("disables the banner's button while the computation runs", () => {
    // The panel swaps to its skeleton while loading; the banner itself
    // still says it waits, for the frame in between.
    render(<RouteChangedBanner onRecompute={vi.fn()} busy />);
    expect((screen.getByRole("button", { name: "Recalculer" }) as HTMLButtonElement).disabled).toBe(true);
  });
});

// ── « Comparer ce trajet » ───────────────────────────────────────────────────

describe("the comparison", () => {
  it("lists the slots by day and opens one in the plan, from lg up", async () => {
    asDesktop();
    const value = mount({ mode: "compare", windows: [aWindow()] });
    // The head names the axis entered from the plan; there is no switch.
    expect(screen.getByText("D'autres départs")).toBeTruthy();
    expect(screen.queryByRole("tab")).toBeNull();
    expect(screen.getAllByText("1 créneau").length).toBeGreaterThanOrEqual(1);
    // The column header carries the words and the units, once.
    for (const head of ["Départ", "Arrivée", "Durée", "Allure", "Vent", "Mer"]) {
      expect(screen.getAllByText(head).length).toBeGreaterThanOrEqual(1);
    }
    expect(screen.getByText("kn")).toBeTruthy();
    expect(screen.getByText("m")).toBeTruthy();
    // The day, as the formatter writes it (the capitals are the stylesheet's).
    expect(screen.getByText(fmtDay(aWindow().departure))).toBeTruthy();
    // The line: aligned figures, no unit in the cells.
    expect(screen.getByText("10h")).toBeTruthy();
    expect(screen.getByText("Largue")).toBeTruthy();
    expect(screen.getByText("8–14")).toBeTruthy();
    expect(screen.getByText("0,3–0,8")).toBeTruthy();
    expect(screen.queryByText("vent 8–14 kn")).toBeNull();
    // No complexity index on the line.
    expect(screen.queryByText("⚡")).toBeNull();
    // The button still says every figure in words.
    const row = screen.getByRole("button", { name: /Ouvrir ce créneau dans le plan/ });
    const name = row.getAttribute("aria-label") ?? "";
    expect(name).toContain(`Départ ${fmtClock(aWindow().departure)}, arrivée ${fmtClock(aWindow().arrival)}, durée 10h`);
    expect(name).toContain("Largue, vent 8–14 kn, mer 0,3–0,8 m");
    await userEvent.click(row);
    expect(value.actions.selectWindow).toHaveBeenCalled();
  });

  it("marks the plan's own departure with the accent rule, not a label, from lg up", () => {
    asDesktop();
    // The slot is an instant, the plan's departure a naive local time: built
    // from the same local value so the match holds on a UTC runner too.
    const mine = { ...aWindow(), departure: toTzAware("2026-09-11T06:00") };
    const other = { ...aWindow(), departure: toTzAware("2026-09-11T09:00") };
    mount({ mode: "compare", windows: [mine, other], departure: "2026-09-11T06:00" });
    const [first, second] = screen.getAllByRole("button", { name: /Ouvrir ce créneau dans le plan/ });
    expect(first.getAttribute("aria-current")).toBe("true");
    expect(first.style.boxShadow).toContain("var(--ow-accent)");
    expect(first.style.background).toContain("var(--ow-accent-soft)");
    expect(second.getAttribute("aria-current")).toBeNull();
    expect(second.style.boxShadow).toBe("");
    expect(screen.queryByText("sélectionné")).toBeNull();
  });

  it("counts the alerts and the engine share on the sub-line, from lg up", () => {
    asDesktop();
    const motorPassage = passage();
    motorPassage.segments = [
      { ...motorPassage.segments[0], distance_nm: 46, motor_used: false },
      { ...motorPassage.segments[0], distance_nm: 4, motor_used: true },
    ];
    const w = { ...aWindow(), warnings: ["a", "b"], passage: motorPassage };
    mount({ mode: "compare", windows: [w] });
    expect(screen.getByText("2 alertes")).toBeTruthy();
    expect(screen.getByText("moteur 8 %")).toBeTruthy();
    const row = screen.getByRole("button", { name: /Ouvrir ce créneau dans le plan/ });
    expect(row.getAttribute("aria-label")).toContain("2 alertes, moteur 8 %");
  });

  it("leaves the sub-line out of a slot with no alert and no engine", () => {
    const sailing = passage();
    sailing.segments = [{ ...sailing.segments[0], motor_used: false }];
    mount({ mode: "compare", windows: [{ ...aWindow(), passage: sailing }] });
    expect(screen.queryByText(/alerte/)).toBeNull();
    expect(screen.queryByText(/moteur/)).toBeNull();
  });

  it("goes back to the plan from the head, from lg up", async () => {
    asDesktop();
    const value = mount({ mode: "compare", windows: [aWindow()] });
    await userEvent.click(screen.getByRole("button", { name: "Revenir au plan" }));
    expect(value.actions.closeCompare).toHaveBeenCalledTimes(1);
  });

  it("on a phone, selects a slot without changing the plan, and retains it from the foot", async () => {
    const mine = { ...aWindow(), departure: toTzAware("2026-09-11T06:00"), arrival: toTzAware("2026-09-11T16:00") };
    const other = { ...aWindow(), departure: toTzAware("2026-09-11T09:00"), arrival: toTzAware("2026-09-11T18:37") };
    const planPassage = { ...passage(), departure_time: mine.departure, arrival_time: mine.arrival };
    const value = mount({ mode: "compare", windows: [mine, other], departure: "2026-09-11T06:00", passage: planPassage, complexity: complexity() });
    // The head says where one is, the way back is the foot's, and the
    // route the slots share is said frozen.
    expect(screen.getByRole("heading", { name: "D'autres départs" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Revenir au plan" })).toBeNull();
    expect(screen.getByText("Itinéraire figé")).toBeTruthy();
    expect(screen.getByText("55,0 nm · 1 tronçon")).toBeTruthy();
    const radios = within(screen.getByRole("radiogroup", { name: "D'autres départs" })).getAllByRole("radio");
    expect(radios.map((r) => r.getAttribute("aria-checked"))).toEqual(["true", "false"]);
    expect(radios[0].getAttribute("aria-label")).toMatch(/^Départ .*, dans le plan$/);
    expect(screen.getByText("dans le plan").style.color).toBe("var(--ow-accent)");
    // Alone, « Retour au plan ».
    expect(screen.queryByRole("button", { name: /Retenir/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Retour au plan" }));
    expect(value.actions.closeCompare).toHaveBeenCalledTimes(1);
    // A tap selects; the plan stays as it is.
    await userEvent.click(radios[1]);
    expect(value.actions.pickWindow).toHaveBeenCalledWith(other.departure);
    expect(value.actions.selectWindow).not.toHaveBeenCalled();
  });

  it("on a phone, says the slot touched and how long it sails, and « Retenir » makes it the plan's, with « Annuler »", async () => {
    const mine = { ...aWindow(), departure: toTzAware("2026-09-11T06:00"), arrival: toTzAware("2026-09-11T16:00") };
    const other = { ...aWindow(), departure: toTzAware("2026-09-11T09:00"), arrival: toTzAware("2026-09-11T18:37") };
    const planPassage = { ...passage(), departure_time: mine.departure, arrival_time: mine.arrival };
    const value = mount({
      mode: "compare",
      windows: [mine, other],
      departure: "2026-09-11T06:00",
      passage: planPassage,
      complexity: complexity(),
      pendingWindowAt: other.departure,
    });
    const radios = screen.getAllByRole("radio");
    expect(radios.map((r) => r.getAttribute("aria-checked"))).toEqual(["false", "true"]);
    const status = screen.getByText("sélectionné · 23 mn de moins");
    expect(status.style.color).toBe("var(--ow-warn-ink)");
    const time = fmtClock(other.departure);
    await userEvent.click(screen.getByRole("button", { name: `Retenir ${time}` }));
    expect(value.actions.selectWindow).toHaveBeenCalledWith(other);
    expect(value.actions.keepPlan).toHaveBeenCalledTimes(1);
    expect(value.notify).toHaveBeenCalledWith(`Départ ${time} retenu`, expect.any(Function));
    vi.mocked(value.notify).mock.calls[0][1]!();
    const restored = vi.mocked(value.actions.restorePlan).mock.calls[0][0];
    expect(restored.departure).toBe("2026-09-11T06:00");
    expect(restored.mode).toBe("single");
    expect(restored.passage).toBe(planPassage);
    expect(value.notify).toHaveBeenLastCalledWith("Départ précédent rétabli");
  });

  it("on a phone, keeps no way back to the comparison over the map", () => {
    mountWith(<ReturnBanner />, { returnTo: "slots", windows: [aWindow()], passage: passage(), complexity: complexity() });
    expect(screen.queryByRole("button", { name: "Garder" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Revenir à la comparaison" })).toBeNull();
  });

  it("hides the list behind a recompute prompt once the route moved", async () => {
    const value = mount({ mode: "compare", windows: [aWindow()], isStale: true });
    expect(screen.getByText(/comparer les créneaux du nouveau trajet/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Ouvrir ce créneau/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Recalculer" }));
    expect(value.computeWindows).toHaveBeenCalledTimes(1);
  });

  it("sets the window from the chips at the top of the list, applied at once", async () => {
    const departure = "2026-09-10T08:00";
    const value = mount({ mode: "compare", windows: [aWindow()], departure });
    // The presets, and the step already deduced from the span. No 12 days:
    // too far out to plan a departure on.
    expect(screen.getByRole("button", { name: "48 h" }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByRole("button", { name: "3 h" }).getAttribute("aria-pressed")).toBe("true");
    expect(screen.queryByRole("button", { name: "12 j" })).toBeNull();
    // A span, from the plan's departure, at the step it proposes.
    await userEvent.click(screen.getByRole("button", { name: "7 j" }));
    expect(value.actions.applySweep).toHaveBeenLastCalledWith({
      earliest: departure,
      latest: presetLatest(departure, 168, Date.now()),
      intervalHours: 6,
    });
    // A step alone, on the window as it stands. No 12 h: a day says it.
    expect(screen.queryByRole("button", { name: "12 h" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "6 h" }));
    expect(value.actions.applySweep).toHaveBeenLastCalledWith({
      earliest: departure,
      latest: "2026-09-12T08:00",
      intervalHours: 6,
    });
    // The exact dates, under a link, applied with a button.
    expect(screen.queryByLabelText("Du")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Ajuster les dates" }));
    const from = screen.getByLabelText("Du") as HTMLInputElement;
    expect(from.value).toBe(departure);
    expect((screen.getByRole("button", { name: "Appliquer" }) as HTMLButtonElement).disabled).toBe(true);
    const soon = new Date(Date.now() + 86_400_000);
    soon.setMinutes(0, 0, 0);
    const later = new Date(soon.getTime() + 2 * 86_400_000);
    fireEvent.change(from, { target: { value: toNaiveLocal(soon) } });
    fireEvent.change(screen.getByLabelText("Au"), { target: { value: toNaiveLocal(later) } });
    await userEvent.click(screen.getByRole("button", { name: "Appliquer" }));
    expect(value.actions.applySweep).toHaveBeenLastCalledWith({
      earliest: toNaiveLocal(soon),
      latest: toNaiveLocal(later),
      intervalHours: 3,
    });
  });

  it("keeps the head and the chips while the sweep runs, the list alone waiting", () => {
    mount({ mode: "compare", windows: [aWindow()], pending: { id: 1, kind: "sweep", editSeq: 0 } }, { isLoading: true });
    expect(screen.getByText("D'autres départs")).toBeTruthy();
    expect(screen.getByRole("button", { name: "48 h" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Ouvrir ce créneau/ })).toBeNull();
  });

  it("lists the plan's route as option 1, in the plan, with its alerts said in full, from lg up", async () => {
    asDesktop();
    const scored: ComplexityScore = {
      ...complexity(),
      warnings: [
        {
          kind: "sea",
          level: 3,
          message: "Mer formée : Hs 1.1-1.4 m sur 13.8 nm",
          affected_segments: [0],
          code: "complexity.sea.3",
          params: { hs_range: "1.1-1.4", nm: "13.8" },
        },
      ],
    };
    const value = mount({ mode: "compare", compareAxis: "tracks", passage: passage(), complexity: scored });
    // The header, the units once.
    for (const head of ["Option", "Arrivée", "Durée", "Dist.", "Mer max"]) {
      expect(screen.getAllByText(head).length).toBeGreaterThanOrEqual(1);
    }
    expect(screen.getByText("nm")).toBeTruthy();
    // The plan's own option: named, marked, with the accent rule.
    expect(screen.getByText("Option 1")).toBeTruthy();
    expect(screen.getByText("dans le plan")).toBeTruthy();
    const row = screen.getByRole("button", { name: /Choisir l'option 1 pour le plan/ });
    expect(row.getAttribute("aria-pressed")).toBe("true");
    expect(row.parentElement!.style.boxShadow).toContain("var(--ow-accent)");
    const name = row.getAttribute("aria-label") ?? "";
    expect(name).toContain(`Option 1, dans le plan, arrivée ${fmtClock(passage().arrival_time)}, durée 10h, 55,0 nm, mer max 0,6 m`);
    expect(name).toContain("2 alertes");
    // Figures without units; the sea in the warning ink, the alert behind it.
    expect(screen.getByText("55,0")).toBeTruthy();
    expect(screen.getByText("0,6").style.color).toBe("var(--ow-warn-ink)");
    // What, how much, where, from the server's own figures; the engine's
    // sentence is counted on top.
    expect(screen.getByText("Mer formée : Hs 1,1–1,4 m sur 13,8 nm")).toBeTruthy();
    expect(screen.getByText("+1 alerte")).toBeTruthy();
    // No removal of the plan's own route, and no second button beside the
    // row: the row itself is what one taps.
    expect(screen.queryByRole("button", { name: /Supprimer/ })).toBeNull();
    expect(screen.queryByText("sélectionné")).toBeNull();
    expect(screen.queryByText(/Voir sur la carte/)).toBeNull();
    // The dashed door to a new option.
    await userEvent.click(screen.getByRole("button", { name: "+ Tracer une variante" }));
    expect(value.actions.startVariant).toHaveBeenCalledTimes(1);
  });

  it("chooses, removes, points at and opens a variant from its row, from lg up", async () => {
    asDesktop();
    const variantWaypoints: [number, number][] = [MARSEILLE, MID, PORQUEROLLES];
    const tracks = [
      { id: "plan", waypoints: [MARSEILLE, PORQUEROLLES] as [number, number][], createdAt: "", passage: passage(), complexity: complexity(), forecastUpdatedAt: null, error: null },
      { id: "v1", waypoints: variantWaypoints, createdAt: "", passage: { ...passage(), warnings: [] }, complexity: complexity(), forecastUpdatedAt: null, error: null },
    ];
    const value = mount({ mode: "compare", compareAxis: "tracks", tracks, passage: passage(), complexity: complexity() });
    const row = screen.getByRole("button", { name: /Choisir l'option 2 pour le plan/ });
    expect(row.getAttribute("aria-pressed")).toBe("false");
    expect(row.parentElement!.style.boxShadow).toBe("");
    // Only the plan's option says « dans le plan ».
    expect(screen.getAllByText("dans le plan")).toHaveLength(1);
    // No alert, no engine: nothing under the figures but the actions.
    expect(screen.getAllByText(/alerte/)).toHaveLength(1);
    await userEvent.click(row);
    expect(value.actions.selectTrack).toHaveBeenCalledWith("v1");
    await userEvent.hover(row);
    expect(value.actions.highlightTrack).toHaveBeenCalledWith("v1");
    await userEvent.click(screen.getByRole("button", { name: "Supprimer l'option 2" }));
    expect(value.actions.removeTrack).toHaveBeenCalledWith("v1");
  });

  it("keeps the computing and the failed states of an option on its sub-row, from lg up", async () => {
    asDesktop();
    const tracks = [
      { id: "plan", waypoints: [MARSEILLE, PORQUEROLLES] as [number, number][], createdAt: "", passage: passage(), complexity: complexity(), forecastUpdatedAt: null, error: null },
      { id: "v1", waypoints: [MARSEILLE, MID, PORQUEROLLES] as [number, number][], createdAt: "", passage: null, complexity: null, forecastUpdatedAt: null, error: null },
      { id: "v2", waypoints: [MARSEILLE, [43.1, 5.6], PORQUEROLLES] as [number, number][], createdAt: "", passage: null, complexity: null, forecastUpdatedAt: null, error: "Le serveur météo est indisponible." },
    ];
    const value = mount({
      mode: "compare",
      compareAxis: "tracks",
      tracks,
      passage: passage(),
      complexity: complexity(),
      trackRequests: { v1: { id: 3, editSeq: 0 } },
    });
    expect(screen.getByText("calcul en cours…")).toBeTruthy();
    expect(screen.getByText("Le serveur météo est indisponible.")).toBeTruthy();
    // The failed option, and it alone, can be computed again.
    expect(screen.getAllByRole("button", { name: /^Réessayer/ })).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: "Réessayer, Option 3" }));
    expect(value.actions.computeTrack).toHaveBeenCalledWith("v2");
    // Nothing to choose until a passage lands; removal stays.
    expect((screen.getByRole("button", { name: /Choisir l'option 2/ }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByRole("button", { name: "Supprimer l'option 3" })).toBeTruthy();
    // Three options: the door to a fourth is closed, and says why.
    expect((screen.getByRole("button", { name: "+ Tracer une variante" }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText("Trois options au plus.")).toBeTruthy();
  });

  it("on a phone, selects an option without changing the plan, and retains it from the foot", async () => {
    const variantWaypoints: [number, number][] = [MARSEILLE, MID, PORQUEROLLES];
    const later = { ...passage(), arrival_time: "2026-09-10T17:51:00+02:00", distance_nm: 55.5, warnings: [] };
    const tracks = [
      { id: "plan", waypoints: [MARSEILLE, PORQUEROLLES] as [number, number][], createdAt: "", passage: passage(), complexity: complexity(), forecastUpdatedAt: null, error: null },
      { id: "v1", waypoints: variantWaypoints, createdAt: "", passage: later, complexity: complexity(), forecastUpdatedAt: null, error: null },
    ];
    const value = mount({ mode: "compare", compareAxis: "tracks", tracks, passage: passage(), complexity: complexity() });
    // The head says where one is; the way back is the foot's.
    expect(screen.getByRole("heading", { name: "Un autre itinéraire" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Revenir au plan" })).toBeNull();
    expect(screen.getByText(/Touchez une option pour la voir sur la carte/)).toBeTruthy();
    const group = screen.getByRole("radiogroup", { name: "Un autre itinéraire" });
    const radios = within(group).getAllByRole("radio");
    expect(radios.map((r) => r.getAttribute("aria-checked"))).toEqual(["true", "false"]);
    expect(radios[0].getAttribute("aria-label")).toContain("Option 1, dans le plan, arrivée");
    // How option 2 differs from the plan, before anything is touched.
    expect(screen.getByText(/Par rapport au plan/).textContent).toBe("Par rapport au plan : 9 mn plus tôt · +0,5 nm");
    expect(screen.getByText("9 mn plus tôt").style.color).toBe("var(--ow-accent)");
    // Alone, « Retour au plan », and no « Retenir ».
    expect(screen.queryByRole("button", { name: /Retenir/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Retour au plan" }));
    expect(value.actions.closeCompare).toHaveBeenCalledTimes(1);
    // A tap shows the option; the plan stays as it is.
    await userEvent.click(radios[1]);
    expect(value.actions.pickTrack).toHaveBeenCalledWith("v1");
    expect(value.actions.selectTrack).not.toHaveBeenCalled();
  });

  it("on a phone, says the option touched, keeps it from removal, and « Retenir » makes it the plan's, with « Annuler »", async () => {
    const tracks = [
      { id: "plan", waypoints: [MARSEILLE, PORQUEROLLES] as [number, number][], createdAt: "", passage: passage(), complexity: complexity(), forecastUpdatedAt: null, error: null },
      { id: "v1", waypoints: [MARSEILLE, MID, PORQUEROLLES] as [number, number][], createdAt: "", passage: passage(), complexity: complexity(), forecastUpdatedAt: null, error: null },
    ];
    const value = mount({ mode: "compare", compareAxis: "tracks", tracks, passage: passage(), complexity: complexity(), pendingTrackId: "v1" });
    const radios = screen.getAllByRole("radio");
    expect(radios.map((r) => r.getAttribute("aria-checked"))).toEqual(["false", "true"]);
    expect(screen.getByText("sélectionnée").style.color).toBe("var(--ow-warn-ink)");
    expect(screen.getByText("dans le plan")).toBeTruthy();
    // Neither the plan's option nor the one selected can go.
    expect(screen.queryByRole("button", { name: /Supprimer/ })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Retenir l'option 2" }));
    expect(value.actions.selectTrack).toHaveBeenCalledWith("v1");
    expect(value.actions.closeCompare).toHaveBeenCalledTimes(1);
    expect(value.notify).toHaveBeenCalledWith("Option 2 retenue", expect.any(Function));
    vi.mocked(value.notify).mock.calls[0][1]!();
    expect(value.actions.selectTrack).toHaveBeenLastCalledWith("plan");
    expect(value.notify).toHaveBeenLastCalledWith("Itinéraire précédent rétabli");
  });

  it("calls the options of a link by their names, and says which were retraced at sea", async () => {
    const repair = { original: [MARSEILLE, PORQUEROLLES] as [number, number][], changes: [] };
    const tracks = [
      { id: "plan", name: "Par le nord", waypoints: [MARSEILLE, PORQUEROLLES] as [number, number][], createdAt: "", passage: passage(), complexity: complexity(), forecastUpdatedAt: null, error: null },
      { id: "link1", name: "Par le sud", waypoints: [MARSEILLE, MID, PORQUEROLLES] as [number, number][], createdAt: "", passage: passage(), complexity: complexity(), forecastUpdatedAt: null, error: null, repair },
    ];
    const value = mount({ mode: "compare", compareAxis: "tracks", tracks, passage: passage(), complexity: complexity(), pendingTrackId: "link1" });
    const radios = screen.getAllByRole("radio");
    expect(radios[0].getAttribute("aria-label")).toMatch(/^Par le nord, dans le plan/);
    expect(radios[1].getAttribute("aria-label")).toMatch(/^Par le sud, sélectionnée/);
    expect(screen.queryByText(/^Option \d$/)).toBeNull();
    expect(screen.getAllByText("Route ajustée pour rester en mer")).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: "Retenir «\u00a0Par le sud\u00a0»" }));
    expect(value.notify).toHaveBeenCalledWith("Itinéraire retenu : Par le sud", expect.any(Function));
  });

  it("says a window no chip stands for, and only that one", () => {
    mount({ mode: "compare", windows: [aWindow()], sweepEarliest: "2026-09-10T07:00", sweepLatest: "2026-09-10T18:00", sweepIntervalHours: 1 });
    expect(screen.getByText("jeu. 10 sept. 07:00 – 18:00")).toBeTruthy();
    cleanup();
    mount({ mode: "compare", windows: [aWindow()], sweepEarliest: "2026-09-10T07:00", sweepLatest: "2026-09-12T18:00", sweepIntervalHours: 1 });
    expect(screen.getByText("jeu. 10 sept. 07:00 – sam. 12 sept. 18:00")).toBeTruthy();
    cleanup();
    mount({ mode: "compare", windows: [aWindow()], sweepEarliest: "2026-09-10T07:00", sweepLatest: "2026-09-12T07:00", sweepIntervalHours: 3 });
    expect(screen.queryByText(/jeu. 10 sept. 07:00/)).toBeNull();
  });

  it("on a phone, says a later arrival in hours past the hour, out of the accent", () => {
    const tracks = [
      { id: "plan", waypoints: [MARSEILLE, PORQUEROLLES] as [number, number][], createdAt: "", passage: passage(), complexity: complexity(), forecastUpdatedAt: null, error: null },
      { id: "v1", waypoints: [MARSEILLE, MID, PORQUEROLLES] as [number, number][], createdAt: "", passage: { ...passage(), arrival_time: "2026-09-10T20:05:00+02:00" }, complexity: complexity(), forecastUpdatedAt: null, error: null },
    ];
    mount({ mode: "compare", compareAxis: "tracks", tracks, passage: passage(), complexity: complexity() });
    const later = screen.getByText("2h05 plus tard");
    expect(later.style.color).toBe("var(--ow-fg-1)");
  });

  it("on a phone, keeps the way back in the head while a variant is drawn", () => {
    mount({ mode: "compare", compareAxis: "tracks", passage: passage(), complexity: complexity(), variant: [MARSEILLE, PORQUEROLLES] });
    expect(screen.getByRole("button", { name: "Revenir au plan" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Retour au plan" })).toBeNull();
  });

  it("keeps a way back over the map while a slot is open in the plan, from lg up", async () => {
    asDesktop();
    const value = mountWith(<ReturnBanner />, { returnTo: "slots", windows: [aWindow()], passage: passage(), complexity: complexity() });
    await userEvent.click(screen.getByRole("button", { name: "Revenir à la comparaison" }));
    expect(value.actions.openCompare).toHaveBeenCalledWith("slots");
    await userEvent.click(screen.getByRole("button", { name: "Garder" }));
    expect(value.actions.keepPlan).toHaveBeenCalledTimes(1);
    cleanup();
    mountWith(<ReturnBanner />, { returnTo: null });
    expect(screen.queryByRole("button")).toBeNull();
  });
});

// ── The open leg: average by default, one step on demand ─────────────────────
// Two server segments between the two waypoints, so the single leg has two
// steps whose wind disagrees. The actions are stubs: each test mounts the
// session in the state the previous click would have produced.

const twoStepPassage = (): PassageReport => {
  const base = passage();
  const [only] = base.segments;
  return {
    ...base,
    segments: [
      {
        ...only,
        end: { lat: MID[0], lon: MID[1] },
        distance_nm: 27,
        end_time: "2026-09-10T13:00:00+02:00",
        duration_h: 5,
        tws_kn: 6,
        twd_deg: 290,
      },
      {
        ...only,
        start: { lat: MID[0], lon: MID[1] },
        distance_nm: 28,
        start_time: "2026-09-10T13:00:00+02:00",
        duration_h: 5,
        tws_kn: 9,
        twd_deg: 330,
        gust_kn: 18,
        hs_m: 1.5,
        wave_period_s: 8,
        sea_level: 3,
      },
    ],
  };
};

describe("leg alerts", () => {
  const withSegment = (over: Partial<PassageReport["segments"][number]>): PassageReport => {
    const base = passage();
    return { ...base, segments: [{ ...base.segments[0], ...over }] };
  };

  it("says a sustained wind and a formed sea by their figures, with no chip", () => {
    mount({ passage: withSegment({ tws_kn: 18, hs_m: 1.6, wave_period_s: 9, sea_level: 3 }), complexity: complexity() });
    const wind = screen.getByText("18").closest("td") as HTMLElement;
    expect(wind.style.color).toBe("var(--ow-warn-ink)");
    expect(wind.textContent).toBe("18, Vent soutenu");
    const sea = screen.getByText("1,6").closest("td") as HTMLElement;
    expect(sea.style.color).toBe("var(--ow-warn-ink)");
    expect(sea.textContent).toBe("1,6, Mer formée");
    expect(document.querySelector(".ow-alert-chip")).toBeNull();
  });

  it("keeps a chip for a chop, which no figure says", () => {
    mount({
      passage: withSegment({ tws_kn: 9, hs_m: 0.9, wave_period_s: 4, sea_level: 2, sea_flag: "chop_following" }),
      complexity: complexity(),
    });
    expect(screen.getByText("Clapot suiveur · période 4 s")).toBeTruthy();
    // The server puts 0,9 m under the formed-sea mark: the figure stays plain.
    expect((screen.getByText("0,9").closest("td") as HTMLElement).style.color).toBe("var(--ow-fg-0)");
  });

  it("flags nothing the server did not flag", () => {
    // The same sea from a server that stamps no verdict (an older one): the
    // app does not judge a height or a period itself.
    mount({ passage: withSegment({ tws_kn: 9, hs_m: 1.6, wave_period_s: 4 }), complexity: complexity() });
    expect((screen.getByText("1,6").closest("td") as HTMLElement).style.color).toBe("var(--ow-fg-0)");
    expect(document.querySelector(".ow-alert-chip")).toBeNull();
  });
});

describe("open leg", () => {
  it("opens on the whole leg from lg up: every step in the table, the average in the card", async () => {
    asDesktop();
    const value = mount({ passage: twoStepPassage(), complexity: complexity(), selectedLegIdx: 0 });
    expect(screen.getByText(/^Tout le tronçon · /)).toBeTruthy();
    expect(screen.getByText(/moyenne de 2 pas/)).toBeTruthy();
    // The row gives the leg's sea as a range, its unit in the column header.
    expect(screen.getByText("0,6–1,5")).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "Mer m" })).toBeTruthy();
    // The card is compact under the table: what the table says (the wind,
    // the sea, the current of each step) it does not repeat.
    expect(screen.queryByText("6–9 (18) kn")).toBeNull();
    expect(screen.queryByText(/⚠ Mer formée/)).toBeNull();
    // The direction of the leg on the chart, said as a route, not a heading
    // to steer, with a hint that it ignores current and leeway.
    const route = screen.getByText(/^Route /);
    expect(route.getAttribute("title")).toMatch(/pas un cap à barrer/);
    // No build-up on the average.
    expect(screen.queryByText(/polaire/)).toBeNull();
    // No arrows to walk the steps: the table is how a step is picked.
    expect(screen.queryByRole("button", { name: /Pas (précédent|suivant)/ })).toBeNull();

    // The steps are there from the start, none picked, and there is no
    // choice of view to make first, nor a way back to show.
    const table = screen.getByRole("table", { name: "Pas du tronçon, heure par heure" });
    const heads = within(table).getAllByRole("button", { name: /^Pas \d sur 2/ });
    expect(heads.map((h) => h.getAttribute("aria-pressed"))).toEqual(["false", "false"]);
    expect(screen.queryByRole("button", { name: "Tout le tronçon" })).toBeNull();
    // The whole leg is what the card reads, so the whole row is ringed.
    const wind = within(table).getByText("↑18").parentElement as HTMLElement;
    expect(wind.style.boxShadow).toContain("var(--ow-accent)");

    await userEvent.click(heads[1]);
    expect(value.actions.selectStep).toHaveBeenCalledWith(1);
  });

  it("opens the step picked in the table from lg up, and returns to the whole leg", async () => {
    asDesktop();
    const value = mount({
      passage: twoStepPassage(),
      complexity: complexity(),
      selectedLegIdx: 0,
      selectedStepIdx: 1,
    });
    const table = screen.getByRole("table", { name: "Pas du tronçon, heure par heure" });
    const heads = within(table).getAllByRole("button", { name: /^Pas \d sur 2/ });
    // The hour of each step, with its wind's direction said to a screen
    // reader (the arrow beside the hour is only drawn).
    expect(heads.map((h) => h.textContent)).toEqual([
      fmtClock("2026-09-10T08:00:00+02:00"),
      fmtClock("2026-09-10T13:00:00+02:00"),
    ]);
    expect(heads[1].getAttribute("aria-label")).toMatch(/, 330°$/);
    expect(heads.map((h) => h.getAttribute("aria-pressed"))).toEqual(["false", "true"]);
    // Each row says its unit once, and the cells carry bare figures: the
    // wind over its gust, the sea, the speed.
    expect(within(table).getByRole("rowheader", { name: "Vent kn" })).toBeTruthy();
    expect(within(table).getByRole("rowheader", { name: "Mer m" })).toBeTruthy();
    expect(within(table).getByText("↑18")).toBeTruthy();
    expect(within(table).getByText("1,5")).toBeTruthy();
    // The formed sea of step 2 is the tint of its cell: no marker, which is
    // kept for what a figure cannot say (a chop, a wind against the current).
    expect(within(table).queryByRole("img")).toBeNull();
    // No current on this passage: no current row.
    expect(within(table).queryByRole("rowheader", { name: "Courant kn" })).toBeNull();
    // The card is the picked step's: its hours, and how its speed adds up.
    // Rendered through the same formatter as the card: the runner's clock is
    // not Paris (a CI box sits on UTC), so the literal would read two hours off.
    expect(screen.getByText(`${fmtClock("2026-09-10T13:00:00+02:00")} → ${fmtClock("2026-09-10T18:00:00+02:00")}`)).toBeTruthy();
    expect(screen.getByText(/polaire/)).toBeTruthy();
    // Only its column is ringed.
    expect((within(table).getByText("↑18").parentElement as HTMLElement).style.boxShadow).toContain("var(--ow-accent)");

    await userEvent.click(heads[0]);
    expect(value.actions.selectStep).toHaveBeenCalledWith(0);

    // Back to the whole leg, from the corner of the table or by a second
    // tap on the column.
    await userEvent.click(within(table).getByRole("button", { name: "Tout le tronçon" }));
    expect(value.actions.selectStep).toHaveBeenLastCalledWith(null);
    await userEvent.click(heads[0]);
    await userEvent.click(heads[1]);
    expect(value.actions.selectStep).toHaveBeenLastCalledWith(null);
  });

  it("opens a step from the bar under the totals, and closes it from there too", async () => {
    const value = mount({ passage: twoStepPassage(), complexity: complexity() });
    const cells = screen.getAllByRole("button", { name: /^Tronçon 1→2, pas \d sur 2/ });
    expect(cells).toHaveLength(2);
    await userEvent.click(cells[1]);
    expect(value.actions.selectLeg).toHaveBeenCalledWith(0);
    expect(value.actions.selectStep).toHaveBeenCalledWith(1);

    cleanup();
    const open = mount({
      passage: twoStepPassage(),
      complexity: complexity(),
      selectedLegIdx: 0,
      selectedStepIdx: 1,
    });
    const ringed = screen.getByRole("button", { name: /^Tronçon 1→2, pas 2 sur 2/ });
    expect(ringed.getAttribute("aria-pressed")).toBe("true");
    await userEvent.click(ringed);
    expect(open.actions.selectStep).toHaveBeenCalledWith(null);
    expect(open.actions.selectLeg).not.toHaveBeenCalled();
  });

  it("on a phone, lays the whole leg and each step out as cards to swipe, under a pointer from the table", async () => {
    const value = mount({ passage: twoStepPassage(), complexity: complexity(), selectedLegIdx: 0 });
    const carousel = screen.getByRole("region", { name: "Détail du tronçon, pas par pas" });
    expect(carousel.getAttribute("aria-roledescription")).toBe("carrousel");
    const cards = within(carousel).getAllByRole("article");
    expect(cards.map((c) => c.getAttribute("aria-label"))).toEqual([
      expect.stringMatching(/^Tout le tronçon · /),
      `Pas 1 sur 2, ${fmtClock("2026-09-10T08:00:00+02:00")}`,
      `Pas 2 sur 2, ${fmtClock("2026-09-10T13:00:00+02:00")}`,
    ]);
    // The page on screen, said as it changes; the first arrow is spent.
    expect(screen.getByText("Tout le tronçon", { selector: "[aria-live]" })).toBeTruthy();
    expect((screen.getByRole("button", { name: "Pas précédent" }) as HTMLButtonElement).disabled).toBe(true);
    // The pointer runs under every column for the whole leg.
    expect(document.querySelectorAll('[data-step-pointer="all"]')).toHaveLength(2);
    // The first time, a line says the cards can be swiped.
    expect(screen.getByText("Glissez vers la gauche pour voir chaque pas")).toBeTruthy();

    await userEvent.click(screen.getByRole("button", { name: "Pas suivant" }));
    expect(value.actions.selectStep).toHaveBeenCalledWith(0);
    // A first gesture: the line goes, for good.
    expect(screen.queryByText("Glissez vers la gauche pour voir chaque pas")).toBeNull();
    expect(localStorage.getItem("ow_steps_swipe_hint_v1")).toBe("done");
  });

  it("on a phone, points at the step on screen and walks the steps with the arrows", async () => {
    const value = mount({ passage: twoStepPassage(), complexity: complexity(), selectedLegIdx: 0, selectedStepIdx: 1 });
    expect(screen.getByText(`Pas 2 sur 2, ${fmtClock("2026-09-10T13:00:00+02:00")}`, { selector: "[aria-live]" })).toBeTruthy();
    expect(document.querySelectorAll('[data-step-pointer="on"]')).toHaveLength(1);
    expect((screen.getByRole("button", { name: "Pas suivant" }) as HTMLButtonElement).disabled).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Pas précédent" }));
    expect(value.actions.selectStep).toHaveBeenLastCalledWith(0);
    // A column of the table picks its step as before; a second tap lets go.
    const table = screen.getByRole("table", { name: "Pas du tronçon, heure par heure" });
    // No « ‹ Tout » in its corner: the first card and the arrow lead back.
    expect(within(table).queryByRole("button", { name: "Tout le tronçon" })).toBeNull();
    await userEvent.click(within(table).getAllByRole("button", { name: /^Pas \d sur 2/ })[1]);
    expect(value.actions.selectStep).toHaveBeenLastCalledWith(null);
  });

  it("on a phone, fades a table wider than the panel on its right, with a « › » that scrolls it by three columns", async () => {
    // jsdom lays nothing out: the table's scroller is given its widths.
    const widths = { scrollWidth: 620, clientWidth: 358 };
    for (const [k, v] of Object.entries(widths)) {
      vi.spyOn(HTMLElement.prototype, k as "scrollWidth" | "clientWidth", "get").mockImplementation(function (this: HTMLElement) {
        return this.style.contain === "inline-size" ? v : 0;
      });
    }
    const scrollBy = vi.fn();
    HTMLElement.prototype.scrollBy = scrollBy;
    mount({ passage: twoStepPassage(), complexity: complexity(), selectedLegIdx: 0 });
    const more = screen.getByRole("button", { name: "Voir les pas suivants" });
    await userEvent.click(more);
    expect(scrollBy).toHaveBeenCalledWith(expect.objectContaining({ left: 168 }));
    // At the end of its run, the fade and the button go.
    const scroller = document.querySelector<HTMLElement>('[style*="inline-size"]')!;
    scroller.scrollLeft = 262;
    fireEvent.scroll(scroller);
    expect(screen.queryByRole("button", { name: "Voir les pas suivants" })).toBeNull();
    vi.restoreAllMocks();
    delete (HTMLElement.prototype as Partial<HTMLElement>).scrollBy;
  });

  it("on a phone, says nothing of swiping once the reader has moved through the steps before", () => {
    localStorage.setItem("ow_steps_swipe_hint_v1", "done");
    mount({ passage: twoStepPassage(), complexity: complexity(), selectedLegIdx: 0 });
    expect(screen.queryByText("Glissez vers la gauche pour voir chaque pas")).toBeNull();
  });

  it("shows a single-step leg as the step itself: no average, no table, no arrows", () => {
    mount({ passage: passage(), complexity: complexity(), selectedLegIdx: 0 });
    expect(screen.queryByText(/Moyenne/)).toBeNull();
    expect(screen.getByText(`${fmtClock("2026-09-10T08:00:00+02:00")} → ${fmtClock("2026-09-10T18:00:00+02:00")}`)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Tout le tronçon" })).toBeNull();
    expect(screen.queryByRole("table", { name: "Pas du tronçon, heure par heure" })).toBeNull();
    expect(screen.queryByRole("button", { name: /^Pas / })).toBeNull();
  });
});

// ── The arrival's day, in the totals ─────────────────────────────────────────
// The expected day goes through the same formatter rather than being written
// out: the instants carry their offset, the runner's timezone stays free.

describe("arrival day", () => {
  const overnight = (): PassageReport => ({
    ...passage(),
    arrival_time: "2026-09-11T08:07:00+02:00",
    duration_h: 24.1,
  });
  const nextDay = capitalise(fmtDay("2026-09-11T08:07:00+02:00"));

  it("names the day of an arrival that is not the departure's, in both totals", () => {
    mount({ passage: overnight(), complexity: complexity() });
    expect(screen.getByText(nextDay)).toBeTruthy();
    cleanup();
    render(<StatBand passage={overnight()} />);
    expect(screen.getByText(nextDay)).toBeTruthy();
    expect(screen.getByText(fmtClock("2026-09-11T08:07:00+02:00"))).toBeTruthy();
  });

  it("gives the hour alone when the passage ends on its departure day", () => {
    render(<StatBand passage={passage()} />);
    expect(screen.queryByText(capitalise(fmtDay("2026-09-10T18:00:00+02:00")))).toBeNull();
  });
});

// ── The height of water at the two ends ──────────────────────────────────────

describe("height of water", () => {
  const tide = (over: Partial<Extract<PassageTide, { height_m: number }>> = {}): PassageTide => ({
    height_m: 4.84,
    datum: "ZH",
    trend: "rising",
    range_m: 9.8,
    ...over,
  });
  const withTides = (departure: PassageTide | null, arrival: PassageTide | null): PassageReport => ({
    ...passage(),
    ends: {
      departure: { tide: departure, night: false, sun: null },
      arrival: { tide: arrival, night: false, sun: null },
    },
  });
  const lines = () => screen.queryAllByTestId("water-level").map((e) => e.textContent?.replace(/\u00a0/g, " "));

  it("sits under the departure and under the arrival, on a phone and from lg up", () => {
    const p = withTides(tide({ height_m: 5.9, trend: "falling" }), tide());
    mount({ passage: p, complexity: complexity() });
    // The totals of a phone are the head of the drawer; those of the panel
    // are in the DOM too, hidden by CSS.
    expect(lines()).toEqual(["hauteur d'eau 5,9 m, descendante", "hauteur d'eau 4,8 m, montante"]);
    cleanup();
    render(<StatBand passage={p} />);
    expect(lines()).toEqual(["hauteur d'eau 4,8 m, montante"]);
    cleanup();
    asDesktop();
    mount({ passage: p, complexity: complexity() });
    expect(lines()).toEqual(["hauteur d'eau 5,9 m, descendante", "hauteur d'eau 4,8 m, montante"]);
  });

  it("goes with the figures once the plan is stale, the date on screen being another one", () => {
    mount({ passage: withTides(tide(), tide()), complexity: complexity(), isStale: true });
    expect(lines()).toEqual([]);
  });

  it("says which end it is for when the row gives the arrival", () => {
    mount({ passage: withTides(tide(), null), complexity: complexity(), timeAnchor: "arrival" });
    expect(lines()).toEqual(["au départ : hauteur d'eau 4,8 m, montante"]);
  });

  it.each<[string, PassageTide | null, string[]]>([
    ["an older server", null, []],
    ["no atlas", { unknown: "no_atlas" }, []],
    ["a tide too small to matter", tide({ range_m: 0.4 }), []],
    ["a coast whose height is not healthy", { unknown: "no_healthy_cell" }, ["hauteur d'eau inconnue"]],
    ["a zone documented as unknown", { unknown: "unknown_zone" }, ["hauteur d'eau inconnue"]],
    ["a level around the mean", tide({ datum: "MSL", height_m: 1.2 }), ["eau à 1,2 m au-dessus du niveau moyen, montante"]],
    ["a level under the mean", tide({ datum: "MSL", height_m: -0.8, trend: "falling" }), ["eau à 0,8 m sous le niveau moyen, descendante"]],
    ["a hair under chart datum", tide({ height_m: -0.04 }), ["hauteur d'eau 0,0 m, montante"]],
  ])("%s", (_name, arrival, expected) => {
    render(<StatBand passage={withTides(null, arrival)} />);
    expect(lines()).toEqual(expected);
  });

  it("is absent from a passage that says nothing of its ends", () => {
    mount({ passage: passage(), complexity: complexity() });
    expect(lines()).toEqual([]);
  });
});

// ── « Éviter la nuit », in the plan and in the comparison ────────────────────

describe("the night to avoid", () => {
  const sun = { sunrise: "2026-09-10T05:15:00Z", sunset: "2026-09-10T18:00:00Z" };
  const late = (): PassageReport => ({
    ...passage(),
    warnings: [],
    arrival_time: "2026-09-10T21:00:00Z",
    ends: { departure: { tide: null, night: false, sun }, arrival: { tide: null, night: true, sun } },
  });
  const line = `Arrivée de nuit : coucher du soleil à ${fmtClock(sun.sunset)}`;

  it("joins the alerts of the plan, alone if need be, and only when asked", async () => {
    mount({ passage: late(), complexity: complexity() });
    expect(screen.queryByRole("button", { name: /alerte/ })).toBeNull();
    act(() => saveAvoidNight(true));
    await userEvent.click(screen.getByRole("button", { name: /1 alerte.nuit/ }));
    expect(screen.getByText(line)).toBeTruthy();
  });

  it("follows the link over the setting", () => {
    saveAvoidNight(true);
    mount({ passage: late(), complexity: complexity(), link: { motor: null, efficiency: 0.8, avoidNight: false } });
    expect(screen.queryByRole("button", { name: /alerte/ })).toBeNull();
  });

  it("counts on a slot and is said on an option", () => {
    saveAvoidNight(true);
    mount({ mode: "compare", windows: [{ ...aWindow(), passage: late() }] });
    expect(screen.getByText("1 alerte")).toBeTruthy();
    cleanup();
    mount({ mode: "compare", compareAxis: "tracks", passage: late(), complexity: complexity() });
    expect(screen.getByText(line)).toBeTruthy();
    cleanup();
    saveAvoidNight(false);
    mount({ mode: "compare", windows: [{ ...aWindow(), passage: late() }] });
    expect(screen.queryByText("1 alerte")).toBeNull();
  });
});

// ── The day word beside the departure ────────────────────────────────────────
// Absolute instants, never a Paris clock time: the CI runner sits in UTC.
// toNaiveLocal writes the runner's own clock, the one the control reads back.

describe("departure day word", () => {
  afterEach(() => vi.useRealTimers());

  function mountAt(nowUtc: string, departureUtc: string) {
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(nowUtc));
    mountWith(<DepartureSlider value={toNaiveLocal(new Date(departureUtc))} onChange={vi.fn()} />);
  }

  it("calls yesterday « Hier », not « Aujourd'hui »", () => {
    mountAt("2026-10-11T10:00:00Z", "2026-10-10T10:00:00Z");
    expect(screen.getByText("Hier")).toBeTruthy();
    expect(screen.queryByText("Aujourd'hui")).toBeNull();
  });

  it("counts the days further back", () => {
    mountAt("2026-10-11T10:00:00Z", "2026-10-08T10:00:00Z");
    expect(screen.getByText("Il y a 3 jours")).toBeTruthy();
  });

  it("calls tomorrow morning « Demain », seen from the evening", () => {
    mountAt("2026-10-11T18:00:00Z", "2026-10-12T06:00:00Z");
    expect(screen.getByText("Demain")).toBeTruthy();
  });
});

// ── « Ajuster » ───────────────────────────────────────────────────────────────

describe("departure « Ajuster »", () => {
  afterEach(() => {
    delete (HTMLInputElement.prototype as { showPicker?: unknown }).showPicker;
  });

  it("opens the calendar in the same tap, not a field to tap again", () => {
    const showPicker = vi.fn();
    Object.defineProperty(HTMLInputElement.prototype, "showPicker", { value: showPicker, configurable: true });
    mountWith(<DepartureSlider value="2026-10-12T10:00" onChange={vi.fn()} />);

    fireEvent.click(screen.getByRole("button", { name: "Ajuster" }));
    const field = screen.getByLabelText("Date de départ") as HTMLInputElement;
    expect(field.type).toBe("datetime-local");
    expect(document.activeElement).toBe(field);
    expect(showPicker).toHaveBeenCalledTimes(1);
  });

  it("leaves the field focused where the browser has no picker to open", () => {
    mountWith(<DepartureSlider value="2026-10-12T10:00" onChange={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Ajuster" }));
    expect(document.activeElement).toBe(screen.getByLabelText("Date de départ"));
  });
});

describe("the settings a link carries (#534)", () => {
  const LINK = { motor: { thresholdKn: 4, speedKn: 5.5 }, efficiency: 0.85 };

  it("says nothing when the plan runs on the reader's own settings", () => {
    mount({ passage: passage(), complexity: complexity() });
    expect(screen.queryByTestId("link-settings")).toBeNull();
  });

  it("names the link's engine and efficiency once, with the way back", async () => {
    const value = mount({ passage: passage(), complexity: complexity(), link: LINK });
    const row = screen.getByTestId("link-settings");
    expect(row.textContent).toContain("Réglages du lien");
    expect(row.textContent).toContain("moteur à 5,5 kn quand la voile fait moins de 4 kn");
    expect(row.textContent).toContain("coefficient de performance 85 %");
    expect(screen.getAllByTestId("link-settings")).toHaveLength(1);
    await userEvent.click(within(row).getByRole("button", { name: "Revenir à mes réglages" }));
    expect(value.actions.clearLinkSettings).toHaveBeenCalledTimes(1);
  });

  it("names only what the link carries", () => {
    mount({ passage: passage(), complexity: complexity(), link: { motor: null, efficiency: 0.9 } });
    const row = screen.getByTestId("link-settings");
    expect(row.textContent).toContain("coefficient de performance 90 %");
    expect(row.textContent).not.toContain("moteur");
  });

  it("names the night only when it is not what the reader already set", () => {
    const link = { motor: null, efficiency: null, avoidNight: true };
    mount({ passage: passage(), complexity: complexity(), link });
    expect(screen.getByTestId("link-settings").textContent).toContain("nuit à éviter");
    act(() => saveAvoidNight(true));
    expect(screen.queryByTestId("link-settings")).toBeNull();
  });

  it("shows in the form too, before the plan has a result", () => {
    mount({ link: LINK });
    expect(screen.getByTestId("link-settings")).toBeTruthy();
  });
});
