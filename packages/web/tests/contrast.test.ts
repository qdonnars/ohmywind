// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { waveInk, waveLevel } from "../src/domain/thresholds";

/** The colour pairs that carry small type, held to the 4.5:1 of WCAG AA. */
const AA = 4.5;

const css = readFileSync("src/design/tokens.css", "utf8");
const [darkCss, lightCss] = css.split('[data-theme="light"] {');

function token(theme: "dark" | "light", name: string): string {
  const value = new RegExp(`${name}:\\s*(#[0-9a-fA-F]{6});`);
  const found = value.exec(theme === "light" ? lightCss : darkCss) ?? value.exec(darkCss);
  if (!found) throw new Error(`${name} is not a plain colour`);
  return found[1];
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const v = parseInt(hex.slice(i, i + 2), 16) / 255;
    return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

describe.each(["dark", "light"] as const)("contrast of the %s theme", (theme) => {
  it("tertiary text reads on a panel", () => {
    expect(contrast(token(theme, "--ow-fg-2"), token(theme, "--ow-bg-1"))).toBeGreaterThanOrEqual(AA);
  });

  it("type reads on a filled accent control", () => {
    expect(contrast(token(theme, "--ow-on-accent"), token(theme, "--ow-accent-strong"))).toBeGreaterThanOrEqual(AA);
  });

  it("the title of an error reads on a panel", () => {
    expect(contrast(token(theme, "--ow-err"), token(theme, "--ow-bg-1"))).toBeGreaterThanOrEqual(AA);
  });

  it.each([0.1, 0.4, 0.8, 1.2, 2, 3])("a sea of %s m reads on its colour", (hs) => {
    const ink = /var\((.+)\)/.exec(waveInk(hs))![1];
    expect(contrast(token(theme, ink), token(theme, `--ow-wave-${waveLevel(hs)}`))).toBeGreaterThanOrEqual(AA);
  });

  it.each([0, 1, 2, 3, 4, 5, 7, 8])("a wind of level %s reads on its colour", (level) => {
    expect(contrast(token(theme, `--ow-cell-text-${level}`), token(theme, `--ow-w-${level}`))).toBeGreaterThanOrEqual(AA);
  });
});
