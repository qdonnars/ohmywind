// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import textEn from "../content/recherche/courant-sans-bouee.en.md?raw";
import found from "../content/recherche/courant-sans-bouee.json";
import textFr from "../content/recherche/courant-sans-bouee.md?raw";
import { setLang } from "../i18n/store";
import { ResearchBuoysPage } from "./ResearchBuoysPage";

afterEach(async () => {
  cleanup();
  await setLang("fr");
});

describe("the article on the removed buoys", () => {
  it("draws its three figures from the report, and leaves no raw image", async () => {
    await setLang("fr");
    const { container } = render(<ResearchBuoysPage />);
    const figures = screen.getAllByRole("img").filter((e) => e.tagName === "FIGURE");
    expect(figures).toHaveLength(3);
    expect(figures[0].textContent).toContain("0,336 nd");
    expect(figures[2].querySelectorAll(".dots-row")).toHaveLength(17);
    expect(container.querySelector('img[src^="#"]')).toBeNull();
    expect(container.querySelector("p figure")).toBeNull();
  });

  it("is read in English in the other languages", async () => {
    await setLang("de");
    render(<ResearchBuoysPage />);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Predicting the current where nobody measures it");
    expect(screen.getByRole("link", { name: "← Forschung" }).getAttribute("href")).toBe("/libramer/recherche");
  });

  // The report is written again whenever a source joins: the text must follow.
  it.each([
    ["fr", textFr, ","],
    ["en", textEn, "."],
  ])("%s: the figures of the text are those of the report", (_lang, text, point) => {
    const { removed, plugged, halves, oceans, future } = found;
    const written = (v: number, digits: number) => Math.abs(v).toFixed(digits).replace(".", point);
    const percent = (v: number) => new RegExp(`(^|[^\\d.,])${Math.round(Math.abs(v))}\\s?%`);
    for (const row of [removed.rows[0], removed.rows.at(-1)!, removed.global_model, removed.tide_alone]) expect(text).toContain(written(row.error, 3));
    expect(text).toContain(written(removed.own_weights.error, 2));
    for (const v of [halves.own_first_half.error, halves.maps_without_it.error]) expect(text).toContain(written(v, 3));
    for (const v of [
      removed.rows[0].change, removed.rows.at(-1)!.change, removed.rows[0].peaks, removed.global_model.peaks, removed.worse_than_model_pct,
      plugged.all.after.change, plugged.strong.after.change, oceans.outside_europe.change, future[0].past.change, future[1].past.change,
    ]) expect(text).toMatch(percent(v));
  });
});
