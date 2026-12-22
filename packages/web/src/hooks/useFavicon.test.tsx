// @vitest-environment jsdom
// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, expect, it } from "vitest";
import { useFavicon } from "./useFavicon";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function Page() {
  useFavicon("/libramer-favicon.svg");
  return null;
}

afterEach(() => {
  document.head.innerHTML = "";
});

it("shows the page's icon, then the app's once the page is left", () => {
  // Landed on the page itself: the served HTML already links its icon.
  document.head.innerHTML = '<link rel="icon" type="image/svg+xml" href="/libramer-favicon.svg">';
  const icon = () => document.querySelector('link[rel="icon"]')!.getAttribute("href");
  const root = createRoot(document.createElement("div"));
  act(() => root.render(<Page />));
  expect(icon()).toBe("/libramer-favicon.svg");
  act(() => root.unmount());
  expect(icon()).toBe("/favicon.svg");
});
