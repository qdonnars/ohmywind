// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { hasUnsavedInput } from "../offline/unsavedInput";
import { navigate } from "../navigation";
import type { AnnouncedCurrent, AnnouncedHour } from "../report/announced";
import { LOCAL_STORAGE_KEYS } from "../storage/keys";

const loadAnnouncedCurrent = vi.hoisted(() => vi.fn());
vi.mock("../report/announced", async (original) => ({
  ...(await original<typeof import("../report/announced")>()),
  loadAnnouncedCurrent,
}));
const { CurrentReportPage } = await import("./CurrentReportPage");

const HOUR = 3_600_000;
const NOW = new Date(2026, 6, 29, 14, 13).getTime();
const TIDE = 12.42 * HOUR;
const TURN = new Date(2026, 6, 29, 10, 10).getTime();

function hours(speed: (at: number) => number): AnnouncedHour[] {
  const top = Math.floor(NOW / HOUR) * HOUR;
  return Array.from({ length: 60 }, (_, i) => top + (i - 50) * HOUR).map((at) => {
    const v = speed(at);
    return {
      at, speedKn: Math.abs(v), directionToDeg: v >= 0 ? 0 : 180,
      source: "marc_finis_250m", atlasVersion: null, loadedAt: NOW, origin: "displayed" as const,
    };
  });
}
const regular: AnnouncedCurrent = {
  withheld: false,
  hours: hours((at) => 4 * Math.sin(((at - TURN) / TIDE) * 2 * Math.PI)),
};

let online = true;
let answers: (Response | Error)[] = [];
const sent: Record<string, unknown>[] = [];

beforeEach(() => {
  vi.useFakeTimers({ now: NOW, toFake: ["Date"] });
  localStorage.clear();
  online = true;
  answers = [];
  sent.length = 0;
  vi.spyOn(navigator, "onLine", "get").mockImplementation(() => online);
  vi.stubGlobal("fetch", async (_url: string, init: RequestInit) => {
    sent.push(JSON.parse(init.body as string));
    const answer = answers.shift() ?? new Response("{}", { status: 201 });
    if (answer instanceof Error) throw answer;
    return answer;
  });
  window.scrollTo = () => undefined;
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

async function open(current: AnnouncedCurrent = regular, search = "?lat=48.04&lon=-4.73&nom=Raz%20de%20Sein") {
  loadAnnouncedCurrent.mockResolvedValue(current);
  window.history.replaceState(null, "", `/courants/retour${search}`);
  render(<CurrentReportPage />);
  await screen.findByText(/Comment l'avez-vous vu/);
}
const button = (name: string) => screen.getByRole("button", { name }) as HTMLButtonElement;

describe("« Votre retour »", () => {
  it("shows what was announced for the hour, and waits for an answer", async () => {
    await open();
    expect(screen.getByRole("heading", { level: 1, name: "Raz de Sein" })).toBeTruthy();
    expect(screen.getByText("Aujourd'hui, 14:10")).toBeTruthy();
    expect(screen.getByText("Annoncé pour 14:00")).toBeTruthy();
    expect(screen.getByText("vers le nord")).toBeTruthy();
    expect(screen.getByText("annoncée vers 10:10")).toBeTruthy();
    expect(button("Envoyer").disabled).toBe(true);
    // How it was seen says nothing of the current by itself.
    fireEvent.click(screen.getByLabelText("À l'œil"));
    expect(button("Envoyer").disabled).toBe(true);
    fireEvent.click(screen.getByLabelText("Dans l'autre sens"));
    expect(button("Envoyer").disabled).toBe(false);
    // A second tap takes it back.
    fireEvent.click(screen.getByLabelText("Dans l'autre sens"));
    expect(button("Envoyer").disabled).toBe(true);
  });

  it("sends once and gives the number", async () => {
    await open();
    fireEvent.click(screen.getByLabelText("Dans l'autre sens"));
    fireEvent.click(screen.getByLabelText("Plus tôt"));
    fireEvent.click(screen.getByLabelText("Plus d'une heure"));
    expect(hasUnsavedInput()).toBe(true);
    fireEvent.click(button("Envoyer"));
    fireEvent.submit(document.querySelector("form")!);
    await screen.findByRole("heading", { level: 1, name: "Merci." });
    expect(sent).toHaveLength(1);
    expect(sent[0]).toMatchObject({
      lat: 48.04, lon: -4.73, at: new Date(2026, 6, 29, 14, 10).toISOString().replace(".000", ""),
      answers: { current: "opposite", turn: "earlier", turn_gap: "over_1h" },
    });
    expect(screen.getByText(sent[0].number as string)).toBeTruthy();
    expect(JSON.stringify(sent[0])).not.toContain("Raz de Sein");
    // Released by an effect, which may run just after the thanks are shown.
    await waitFor(() => expect(hasUnsavedInput()).toBe(false));
  });

  it("follows the hour chosen, never an hour to come", async () => {
    await open();
    fireEvent.click(button("Modifier"));
    const hour = screen.getByLabelText("Heure") as HTMLSelectElement;
    expect([...hour.options].at(-1)!.text).toBe("14");
    fireEvent.change(hour, { target: { value: "7" } });
    expect(screen.getByText("Annoncé pour 07:00")).toBeTruthy();
    expect(screen.getByText("vers le sud")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Hier"));
    fireEvent.change(hour, { target: { value: "23" } });
    expect(screen.getByText("Hier, 23:10")).toBeTruthy();
    fireEvent.click(screen.getByLabelText("Aujourd'hui"));
    expect(screen.getByText("Aujourd'hui, 14:10")).toBeTruthy();
  });

  it("does not ask about the change where there is no rhythm", async () => {
    await open({ withheld: false, hours: hours(() => 1) });
    expect(screen.queryByText("L'heure où il change")).toBeNull();
  });

  it("asks what was seen where nothing is announced", async () => {
    await open({ withheld: true, hours: [] });
    expect(screen.getByText("Nous n'annonçons pas de valeur ici.")).toBeTruthy();
    expect(screen.queryByText("Il portait vers")).toBeNull();
    fireEvent.click(screen.getByLabelText("Beaucoup de courant"));
    fireEvent.click(within(screen.getByRole("group", { name: /Il portait vers/ })).getByLabelText("vers le nord-ouest"));
    fireEvent.click(button("Envoyer"));
    await screen.findByText("Merci.");
    expect(sent[0]).toMatchObject({ announced: null, series: null, answers: { seen: "strong", toward: "NW" } });
  });

  it("does not claim to announce nothing where it only lost the value", async () => {
    await open({ withheld: false, hours: [] });
    expect(screen.getByText("Nous n'avons plus la valeur annoncée à cette heure.")).toBeTruthy();
  });

  it("keeps the answers through a failure, then the report on the device", async () => {
    await open();
    answers = [new Response("{}", { status: 503 }), new TypeError("down")];
    fireEvent.click(screen.getByLabelText("Plus fort"));
    fireEvent.click(button("Envoyer"));
    expect((await screen.findByRole("alert")).textContent).toContain("L'envoi n'a pas marché.");
    expect((screen.getByLabelText("Plus fort") as HTMLInputElement).checked).toBe(true);
    fireEvent.click(button("Réessayer"));
    await screen.findByRole("heading", { level: 1, name: "Gardé sur votre appareil." });
    // One report, under one number, both times.
    expect(sent[0]).toEqual(sent[1]);
    expect(localStorage.getItem(LOCAL_STORAGE_KEYS.reportQueue)).toContain(sent[0].number as string);
  });

  it("without a network, keeps it at once and asks nobody", async () => {
    await open();
    online = false;
    fireEvent.click(screen.getByLabelText("Plus faible"));
    fireEvent.click(button("Envoyer"));
    await screen.findByText("Gardé sur votre appareil.");
    expect(sent).toEqual([]);
  });

  it("draws another number when the first is taken", async () => {
    await open();
    answers = [new Response("{}", { status: 409 })];
    fireEvent.click(screen.getByLabelText("Plus faible"));
    fireEvent.click(button("Envoyer"));
    await screen.findByText("Merci.");
    expect(sent[1].number).not.toBe(sent[0].number);
    expect(screen.getByText(sent[1].number as string)).toBeTruthy();
  });

  it("does not send a speed that is no speed", async () => {
    await open();
    fireEvent.click(screen.getByLabelText("Plus fort"));
    fireEvent.click(button("Ajouter une vitesse, une précision"));
    fireEvent.change(screen.getByLabelText("La vitesse vue, en nœuds"), { target: { value: "beaucoup" } });
    expect(button("Envoyer").disabled).toBe(true);
    fireEvent.change(screen.getByLabelText("La vitesse vue, en nœuds"), { target: { value: "2,5" } });
    expect(button("Envoyer").disabled).toBe(false);
  });

  it("goes back to where the reader came from, with the same point", async () => {
    window.history.replaceState(null, "", "/methodologie/courants?lat=48.04&lon=-4.73&z=9");
    navigate("/courants/retour?lat=48.04&lon=-4.73");
    loadAnnouncedCurrent.mockResolvedValue(regular);
    render(<CurrentReportPage />);
    // No name in the link: the coordinates.
    expect(screen.getByRole("heading", { level: 1, name: "48.040, -4.730" })).toBeTruthy();
    fireEvent.click(screen.getByRole("link", { name: "Retour" }));
    await waitFor(() => expect(window.location.search).toBe("?lat=48.04&lon=-4.73&z=9"));
    expect(window.location.pathname).toBe("/methodologie/courants");
  });

  it("is no page without a point", () => {
    window.history.replaceState(null, "", "/courants/retour?lat=x&lon=");
    render(<CurrentReportPage />);
    expect(screen.queryByText("Votre retour")).toBeNull();
  });
});
