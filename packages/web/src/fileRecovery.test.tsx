// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import html from "../index.html?raw";

const source = /<script id="file-recovery">([\s\S]*?)<\/script>/.exec(html)![1];

const answer = (type: string) => ({ ok: true, headers: new Headers({ "content-type": type }) }) as Response;

/** Runs the script of index.html in a page whose one file is asked for. */
function page() {
  const reload = vi.fn();
  const win = { addEventListener: vi.fn() } as unknown as Window;
  const doc = { querySelectorAll: () => [{ src: "https://x.fr/assets/index-a.js" }] };
  new Function("window", "document", "location", "performance", source)(win, doc, { origin: "https://x.fr", reload }, { getEntriesByType: () => [] });
  return { recover: () => win.owRecoverFiles!(), reload };
}

describe("a file of the site kept broken by the browser", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    sessionStorage.clear();
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("asks the network again, waits for the real file, then reloads", async () => {
    const fetched = vi.fn().mockResolvedValueOnce(answer("text/html; charset=utf-8")).mockResolvedValue(answer("application/javascript"));
    vi.stubGlobal("fetch", fetched);
    const { recover, reload } = page();
    const done = recover();
    await vi.advanceTimersByTimeAsync(100);
    expect(reload).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(5000);
    expect(await done).toBe(true);
    expect(fetched).toHaveBeenCalledWith("https://x.fr/assets/index-a.js", { cache: "reload" });
    expect(reload).toHaveBeenCalledTimes(1);
  });

  it("never reloads for ever", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(answer("application/javascript")));
    const { recover, reload } = page();
    for (let i = 0; i < 5; i++) await recover();
    expect(reload).toHaveBeenCalledTimes(3);
  });
});
