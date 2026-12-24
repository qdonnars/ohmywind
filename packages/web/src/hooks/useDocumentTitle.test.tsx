// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { setLang, t } from "../i18n";
import { followShellTitle, useDocumentTitle } from "./useDocumentTitle";

describe("useDocumentTitle", () => {
  afterEach(() => setLang("fr"));

  it("shows the page's title, then gives the shell's back", () => {
    document.title = "Terms of use · OhMyWind";
    const { unmount } = renderHook(() => useDocumentTitle("Confidentialité · OhMyWind"));
    expect(document.title).toBe("Confidentialité · OhMyWind");
    unmount();
    expect(document.title).toBe(t("common.siteTitle"));
  });

  it("follows the language, but leaves a page its own title", async () => {
    const stop = followShellTitle();
    expect(document.title).toMatch(/^OhMyWind : .*à la voile$/);
    await setLang("en");
    expect(document.title).toMatch(/^OhMyWind: .*sailing/);
    renderHook(() => useDocumentTitle("Libramer"));
    await setLang("fr");
    expect(document.title).toBe("Libramer");
    stop();
  });
});
