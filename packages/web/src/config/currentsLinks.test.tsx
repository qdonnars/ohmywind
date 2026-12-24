// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { beforeEach, describe, expect, it } from "vitest";
import {
  clearExplorerView,
  currentsHref,
  currentsReturnPath,
  keepReturnView,
  openExplorerOnCurrents,
  parseCurrentsPoint,
  readExplorerView,
  rememberCurrentsReturnPath,
  reportHref,
} from "./currentsLinks";

beforeEach(() => {
  sessionStorage.clear();
  window.history.replaceState(null, "", "/");
});

describe("the addresses of the currents pages", () => {
  it("gives the point back as it left", () => {
    const point = { lat: 48.0345, lon: -4.7722 };
    const href = currentsHref(point);
    expect(href).toBe("/methodologie/courants?lat=48.0345&lon=-4.7722");
    expect(parseCurrentsPoint(href.split("?")[1])).toEqual(point);
  });

  it("carries the point and its name to the sailor's report", () => {
    expect(reportHref({ lat: 47.64, lon: -3.21 }, "Barre d'Étel & co")).toBe("/courants/retour?lat=47.64&lon=-3.21&nom=Barre%20d'%C3%89tel%20%26%20co");
  });

  it.each(["", "?lat=48", "?lat=&lon=", "?lat=x&lon=2", "?lat=91&lon=2", "?lat=48&lon=181"])("reads no point in « %s »", (search) => {
    expect(parseCurrentsPoint(search)).toBeNull();
  });
});

describe("the way back", () => {
  it("is the page one came from, query included", () => {
    window.history.replaceState(null, "", "/plan?wpts=1");
    rememberCurrentsReturnPath("/methodologie/courants?lat=1&lon=2");
    expect(currentsReturnPath()).toBe("/plan?wpts=1");
  });

  it("is home after a direct link, and untouched by other navigations", () => {
    expect(currentsReturnPath()).toBe("/");
    rememberCurrentsReturnPath("/plan");
    expect(currentsReturnPath()).toBe("/");
  });

  it("is never the page itself, nor the report under it", () => {
    window.history.replaceState(null, "", "/plan");
    rememberCurrentsReturnPath("/methodologie/courants#methode");
    for (const from of ["/methodologie/courants?lat=1&lon=2", "/courants/retour?lat=1&lon=2"]) {
      window.history.replaceState(null, "", from);
      rememberCurrentsReturnPath("/methodologie/courants");
      expect(currentsReturnPath()).toBe("/plan");
    }
  });

  it("finds the currents of the spot again after a forecast opened from the page", () => {
    openExplorerOnCurrents();
    rememberCurrentsReturnPath("/methodologie/courants?lat=1&lon=2");
    // The page, then a forecast that uses the note up, then the page again.
    keepReturnView();
    openExplorerOnCurrents();
    clearExplorerView();
    keepReturnView();
    expect(readExplorerView()).toBe("currents");
  });

  it("leaves the explorer on the wind for who did not come from the currents", () => {
    openExplorerOnCurrents();
    rememberCurrentsReturnPath("/methodologie/courants?lat=1&lon=2");
    clearExplorerView();
    rememberCurrentsReturnPath("/methodologie/courants?lat=1&lon=2");
    keepReturnView();
    expect(readExplorerView()).toBe("wind");
  });

  it("opens the explorer on the currents once", () => {
    expect(readExplorerView()).toBe("wind");
    openExplorerOnCurrents();
    expect(readExplorerView()).toBe("currents");
    clearExplorerView();
    expect(readExplorerView()).toBe("wind");
  });
});
