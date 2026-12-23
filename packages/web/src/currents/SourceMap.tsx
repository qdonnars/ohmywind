// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef, useState } from "react";

import { useTheme } from "../design/useTheme";
import type { Pass } from "../domain/currentPasses";
import { currentSourceId, type CurrentSourceId } from "../domain/currentSource";
import { servedExtent } from "../domain/tidalRaster";
import { addCurrentsChart } from "../utils/currentsChart";
import { loadSourceRasters } from "../utils/speedRasters";

/** No closer than this: a few countries around, to know where one is. */
const MAX_ZOOM = 5;

const mark = (at: [number, number], className: string) =>
  L.marker(at, { icon: L.divIcon({ className: "cur-mark", html: `<span class="${className}"></span>`, iconSize: [0, 0] }), interactive: false, keyboard: false });

/** Where a source answers: its speeds, and the passes it serves. A picture,
    not a map to handle. Nothing for a source with neither. */
export function SourceMap({ id, passes }: { id: CurrentSourceId; passes: readonly Pass[] }) {
  const boxRef = useRef<HTMLDivElement>(null);
  const { resolvedTheme } = useTheme();
  const [empty, setEmpty] = useState(false);
  const world = id === "smoc";
  useEffect(() => {
    let map: L.Map | null = null;
    let gone = false;
    const speeds = loadSourceRasters(id);
    void speeds.then((rasters) => {
      const box = boxRef.current;
      if (gone || !box) return;
      const extents = world ? [] : rasters.map(servedExtent);
      // On the whole world the passes would cover the coasts they are on.
      const served = world ? [] : passes.filter((p) => p.source && currentSourceId(p.source) === id);
      const bounds = L.latLngBounds([]);
      for (const p of served) bounds.extend([p.lat, p.lon]);
      for (const e of extents) if (e.box) bounds.extend(L.latLngBounds(e.box));
      if (world ? !rasters.length : !bounds.isValid()) {
        setEmpty(true);
        return;
      }
      map = L.map(box, {
        zoomControl: false,
        dragging: false,
        touchZoom: false,
        doubleClickZoom: false,
        scrollWheelZoom: false,
        boxZoom: false,
        keyboard: false,
        fadeAnimation: false,
        zoomSnap: 0,
      });
      map.attributionControl.setPrefix(false);
      // The world once across, 256 px of it at zoom 0.
      if (world) map.setView([14, 0], Math.log2(box.clientWidth / 256));
      else map.fitBounds(bounds, { paddingTopLeft: [22, 22], paddingBottomRight: [22, 34], maxZoom: MAX_ZOOM });
      addCurrentsChart(map, resolvedTheme, speeds);
      // A source of a few narrows: rings, its cells are too small to be seen.
      const narrow = extents.every((e) => !e.box || e.places.length);
      for (const e of narrow ? extents : []) for (const at of e.places) mark(at, "cur-pin").addTo(map);
      for (const p of served) mark([p.lat, p.lon], "cur-dot").addTo(map);
    });
    return () => {
      gone = true;
      map?.remove();
    };
  }, [id, passes, resolvedTheme, world]);
  return empty ? null : <div ref={boxRef} className={world ? "cur-source-map cur-source-world" : "cur-source-map"} aria-hidden="true" />;
}
