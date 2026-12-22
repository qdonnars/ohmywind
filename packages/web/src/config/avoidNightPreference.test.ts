// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { describe, expect, it } from "vitest";
import { LOCAL_STORAGE_KEYS } from "../storage/keys";
import { loadAvoidNight, saveAvoidNight, subscribeAvoidNight } from "./avoidNightPreference";

function memory(initial: Record<string, string> = {}): Pick<Storage, "getItem" | "setItem"> {
  const m = new Map(Object.entries(initial));
  return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => void m.set(k, v) };
}

describe("the night to avoid", () => {
  it("is off by default, and remembered once chosen", () => {
    const s = memory();
    expect(loadAvoidNight(s)).toBe(false);
    saveAvoidNight(true, s);
    expect(s.getItem(LOCAL_STORAGE_KEYS.avoidNight)).toBe("1");
    expect(loadAvoidNight(s)).toBe(true);
    saveAvoidNight(false, s);
    expect(loadAvoidNight(s)).toBe(false);
  });

  it("is off when the storage throws or holds garbage", () => {
    expect(loadAvoidNight({ getItem: () => { throw new Error("blocked"); } })).toBe(false);
    expect(loadAvoidNight(memory({ [LOCAL_STORAGE_KEYS.avoidNight]: "maybe" }))).toBe(false);
    expect(() => saveAvoidNight(true, { setItem: () => { throw new Error("quota"); } })).not.toThrow();
  });

  it("tells its readers of a change", () => {
    const heard: number[] = [];
    const off = subscribeAvoidNight(() => heard.push(1));
    saveAvoidNight(true, memory());
    off();
    saveAvoidNight(false, memory());
    expect(heard).toHaveLength(1);
  });
});
