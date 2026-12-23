// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef, useState } from "react";

import { useTheme } from "../design/useTheme";
import type { Pass } from "../domain/currentPasses";
import { currentSourceId, type CurrentSourceId } from "../domain/currentSource";
import { addBasemap } from "../utils/basemapLayer";
import { addSpeedRasters, loadSpeedRasters } from "../utils/speedRasters";

/** Where a source answers: its speeds, and the passes it serves. A picture,
    not a map to handle. Nothing for a source with neither. */
export function SourceMap({ id, passes }: { id: CurrentSourceId; passes: readonly Pass[] }) {
  const boxRef = useRef<HTMLDivElement>(null);
  const { resolvedTheme } = useTheme();
  const [empty, setEmpty] = useState(false);
  useEffect(() => {
    let map: L.Map | null = null;
    let gone = false;
    void loadSpeedRasters().then((all) => {
      const box = boxRef.current;
      if (gone || !box) return;
      const rasters = all.filter((r) => r.sourceId === id);
      const served = passes.filter((p) => p.source && currentSourceId(p.source) === id);
      const bounds = L.latLngBounds([]);
      // The passes frame the picture where there are some: an ocean atlas
      // answers near a few coasts, not over the whole of its extent.
      for (const p of served) bounds.extend([p.lat, p.lon]);
      if (served.length < 2) for (const r of rasters) bounds.extend(L.latLngBounds(r.entry.bounds));
      if (!bounds.isValid()) {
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
      });
      map.attributionControl.setPrefix(false);
      map.fitBounds(bounds, { padding: [16, 16], maxZoom: 8 });
      addBasemap(map, resolvedTheme);
      addSpeedRasters(map, rasters, resolvedTheme);
      for (const p of served) {
        const icon = L.divIcon({ className: "cur-mark", html: '<span class="cur-dot"></span>', iconSize: [0, 0] });
        L.marker([p.lat, p.lon], { icon, interactive: false, keyboard: false }).addTo(map);
      }
    });
    return () => {
      gone = true;
      map?.remove();
    };
  }, [id, passes, resolvedTheme]);
  return empty ? null : <div ref={boxRef} className="cur-source-map" aria-hidden="true" />;
}
