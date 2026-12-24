// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * Whatever is anchored to the bottom of the screen stays clear of what the
 * system draws there.
 *
 * In the apps the page runs edge to edge (`viewport-fit=cover`, and the
 * `SystemBars` plugin on a WebView 140 or later): the three buttons of an
 * Android phone (48 px), its gesture bar or the iPhone's home indicator sit
 * over the bottom of the page, and `env(safe-area-inset-bottom)` is the only
 * thing that says how tall they are. The sheets of the phone layout did not
 * read it: « Annuler » and « Terminer et comparer » of the planner, the feet
 * of the comparisons and the last row of the explorer's table were drawn
 * under the buttons of the system (a Samsung with three buttons, 2026-11-30).
 *
 * jsdom has no layout and drops `env()`, and the emulator of the mobile smoke
 * runs a WebView 124, which Capacitor pads instead: neither can measure this.
 * So the rule is checked in the source, as `scrollContainers.test.ts` does:
 * each known sheet reserves the inset, and a new element anchored to the
 * bottom of the screen has to be added to the list below, which is the moment
 * to decide how it clears the bar.
 *
 * The sheets reserve it on Android only. On an iPhone the home indicator is
 * a thin line the content runs under, and the strip kept empty above it read
 * as a footer (2026-11-30): the sheets read `--ow-sheet-inset-bottom`, which
 * is the inset everywhere but under `data-ow-platform="ios"`, where it is 0.
 * The pages to read and the invitation to install keep the inset itself.
 */

import { readFileSync, readdirSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const SRC = fileURLToPath(new URL("../src", import.meta.url));
const read = (file: string) => readFileSync(join(SRC, file), "utf8");
const INSET = "env(safe-area-inset-bottom, 0px)";
/** What the sheets read: the inset, or nothing on iOS. */
const SHEET_INSET = "var(--ow-sheet-inset-bottom)";

function sourceFiles(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name);
    if (entry.isDirectory()) return sourceFiles(path);
    return /\.tsx$/.test(entry.name) && !/\.test\.tsx$/.test(entry.name) ? [path] : [];
  });
}

/** How many class lists per file pin an element to a bottom edge. */
function bottomAnchored(): Record<string, number> {
  const found: Record<string, number> = {};
  for (const file of sourceFiles(SRC)) {
    for (const m of readFileSync(file, "utf8").matchAll(/className=\{?(["`])([^"`\n]*)\1/g)) {
      const classes = m[2].split(/\s+/);
      const pinned = classes.some((c) => /^(absolute|fixed|sticky)$/.test(c));
      if (pinned && classes.includes("bottom-0")) {
        const name = relative(SRC, file);
        found[name] = (found[name] ?? 0) + 1;
      }
    }
  }
  return found;
}

describe("the bottom safe area", () => {
  it("is reserved by the planner's drawer, feet of the comparisons included", () => {
    const source = read("routes/PlanPage.tsx");
    const drawer = source.slice(source.indexOf("export function ResizableMobileDrawer"), source.indexOf("// ── FloatingDesktopPanel"));
    expect(drawer).toContain(`paddingBottom: "${SHEET_INSET}"`);
    // The fold measures the chrome from the DOM, which counts that padding:
    // it adds only the part of the inset the drawer does not pad (the home
    // indicator of an iPhone), never the whole inset a second time.
    expect(drawer).toContain("chromePx + bannerPx + unpaddedBottomInsetPx(outer)");
    expect(source).toMatch(/return Math\.max\(0, insetPx - paddedPx\);/);
  });

  it("is reserved by the explorer's sheet, under the table and under the hint", () => {
    const app = read("App.tsx");
    expect(app).toContain("ow-explorer-sheet");
    expect(app).toContain("ow-safe-bottom-strip");
    expect(app).toContain(`paddingBottom: "calc(24px + ${SHEET_INSET})"`);
    const css = read("index.css");
    expect(css).toMatch(/\.ow-explorer-sheet \{\s*max-height: calc\(44vh \+ var\(--ow-sheet-inset-bottom\)\);/);
    expect(css).toMatch(/\.ow-safe-bottom-strip \{\s*height: var\(--ow-sheet-inset-bottom\);/);
  });

  it("is reserved by the sheet of the spots compared", () => {
    expect(read("routes/ComparePage.tsx")).toContain(`paddingBottom: "${SHEET_INSET}"`);
  });

  it("is what the sheets keep clear, except on iOS where they run to the edge", () => {
    const css = read("index.css");
    expect(css).toMatch(/:root \{\s*--ow-sheet-inset-bottom: env\(safe-area-inset-bottom, 0px\);\s*\}/);
    expect(css).toMatch(/:root\[data-ow-platform="ios"\] \{\s*--ow-sheet-inset-bottom: 0px;\s*\}/);
    // Written before the first render, so no sheet paints with the strip and
    // repaints without it.
    const main = read("main.tsx");
    expect(main.indexOf("markMobilePlatform();")).toBeGreaterThan(-1);
    expect(main.indexOf("markMobilePlatform();")).toBeLessThan(main.indexOf("createRoot("));
  });

  it("is reserved at the end of the pages to read", () => {
    expect(read("index.css")).toMatch(/\.ow-page-end \{\s*padding-bottom: env\(safe-area-inset-bottom, 0px\);/);
    for (const page of ["AboutPage", "MethodologiePage", "ConfidentialitePage", "ConditionsPage", "LibramerLayout", "WhatsNewPage", "PressPage", "PressReleasePage"]) {
      expect(read(`routes/${page}.tsx`), page).toContain("min-h-screen ow-page-end");
    }
  });

  it("is reserved by the invitation to install", () => {
    expect(read("install/InstallInvite.tsx")).toContain(`paddingBottom: "calc(16px + ${INSET})"`);
  });

  it("knows every element pinned to a bottom edge", () => {
    // A new entry here is a new sheet, foot or band at the bottom of
    // something. If that something reaches the bottom of the screen, it has
    // to end above the inset (pad it, or sit inside a sheet that does).
    expect(bottomAnchored()).toEqual({
      // The explorer's sheet: padded by .ow-safe-bottom-strip and the hint.
      "App.tsx": 1,
      // The room of the sheet (transparent, takes no tap) and the sheet.
      "routes/ComparePage.tsx": 2,
      // A fade over the end of a list, inside the sheet above.
      "compare/SpotPicker.tsx": 1,
      // The feet of the comparisons, inside the planner's drawer.
      "plan/compare/choice.tsx": 1,
      // A cell of the steps table, inside the planner's drawer.
      "plan/StepTable.tsx": 1,
      // The invitation to install: pads its own foot with the inset.
      "install/InstallInvite.tsx": 1,
    });
  });
});
