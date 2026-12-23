// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * The map of the currents page. The colour says the speed, the chip laid on
 * it says how far to trust it: the two are never mixed. One chip per assessed
 * pass, a plain dot for the others, no « zone of confidence »: nothing in the
 * data would draw one.
 */

import L from "leaflet";
import "leaflet/dist/leaflet.css";
import type { FeatureCollection } from "geojson";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import type { CurrentsPoint } from "../config/currentsLinks";
import { useTheme } from "../design/useTheme";
import { CONFIDENCE_NOTCHES } from "../domain/currentConfidence";
import { nearestWithin, visibleChips, type Pass } from "../domain/currentPasses";
import { rampGradient } from "../domain/tidalRaster";
import unknownZones from "../domain/unknownZones.json";
import { useBackDismiss } from "../hooks/useBackDismiss";
import { t, tn, useLang } from "../i18n";
import { numFixed } from "../plan/format";
import { addCurrentsChart } from "../utils/currentsChart";
import { confidenceInWords } from "./describe";

/** A touch this close to a pass, in pixels, is for the pass, not the sea. */
const PASS_REACH_PX = 20;
/** Where the map opens without a point: the coasts it is made for. */
const EUROPE = { lat: 50, lon: -2, zoom: 5 };

const HATCH_ID = "currents-hatch";

/** The hatching of the zones where no current is given, as an SVG pattern in
    Leaflet's own drawing. */
function addHatch(map: L.Map): void {
  const svg = map.getPanes().overlayPane.querySelector("svg");
  if (!svg || svg.querySelector(`#${HATCH_ID}`)) return;
  const ns = "http://www.w3.org/2000/svg";
  const el = (name: string, attrs: Record<string, string>) => {
    const node = document.createElementNS(ns, name);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    return node;
  };
  const pattern = el("pattern", { id: HATCH_ID, width: "4", height: "4", patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" });
  pattern.append(el("rect", { width: "4", height: "4", class: "cur-hatch-ground" }), el("rect", { width: "1.2", height: "4", class: "cur-hatch-line" }));
  const defs = el("defs", {});
  defs.append(pattern);
  svg.prepend(defs);
}

/** What a chip shows: an assessed speed, an unknown current, or a dot. */
type ChipKind = "gauge" | "unknown" | "dot";

const chipKind = (pass: Pass, showConfidence: boolean): ChipKind =>
  !showConfidence ? "dot" : pass.unknown ? "unknown" : pass.confidence?.speed ? "gauge" : "dot";

/** Drawn sizes, in pixels: what the overlap is worked out from. */
const CHIP_SIZE: Record<ChipKind, { width: number; height: number }> = {
  gauge: { width: 32, height: 17 },
  unknown: { width: 24, height: 17 },
  dot: { width: 13, height: 13 },
};

function chipHtml(pass: Pass, kind: ChipKind): string {
  if (kind === "unknown") return "?";
  if (kind === "dot" || !pass.confidence?.speed) return "";
  const filled = CONFIDENCE_NOTCHES[pass.confidence.speed.level];
  return [1, 2, 3].map((n) => `<i${n <= filled ? ' class="is-on"' : ""}></i>`).join("");
}

function passLabel(pass: Pass): string {
  if (pass.unknown) return t("currents.pass.unknown", { name: pass.name });
  const words = confidenceInWords(pass.confidence);
  const value =
    pass.peakKt != null
      ? t("currents.pass.value", { name: pass.name, kt: numFixed(pass.peakKt, 1), unit: tn("currents.knot", pass.peakKt) })
      : pass.name;
  return words ? `${value}. ${words}` : value;
}

/** The capsule of the map, drawn in the legend. */
function LegendChip({ filled }: { filled: 0 | 1 | 2 | 3 }) {
  return filled === 0 ? (
    <span className="cur-chip is-unknown ow-hatch" aria-hidden="true">
      ?
    </span>
  ) : (
    <span className="cur-chip" aria-hidden="true">
      {[1, 2, 3].map((n) => (
        <i key={n} className={n <= filled ? "is-on" : undefined} />
      ))}
    </span>
  );
}

function Legend({ showConfidence }: { showConfidence: boolean }) {
  const { resolvedTheme } = useTheme();
  return (
    <div className="cur-legend">
      <span className="cur-legend-item">
        <span>{t("currents.map.rampMin")}</span>
        <span className="cur-ramp" style={{ background: rampGradient(resolvedTheme) }} aria-hidden="true" />
        <span>{t("currents.map.rampMax")}</span>
      </span>
      {showConfidence && (
        <span className="cur-legend-levels">
          {([["good", 3], ["fair", 2], ["poor", 1], ["unknown", 0]] as const).map(([level, filled]) => (
            <span key={level} className="cur-legend-item">
              <LegendChip filled={filled} />
              <span>{t(`currents.level.${level}`)}</span>
            </span>
          ))}
        </span>
      )}
      <span className="cur-legend-none">{t("currents.map.noColour")}</span>
    </div>
  );
}

interface CurrentsMapProps {
  passes: readonly Pass[];
  /** The point on the card, and the pass it is, if it is one. */
  point: CurrentsPoint | null;
  selected: Pass | null;
  /** Where the map opens. Read once. */
  opening: CurrentsPoint | null;
  showConfidence: boolean;
  onSelect: (point: CurrentsPoint) => void;
  /** Said at the foot of the full screen, where the card is out of sight. */
  summary: ReactNode;
}

export function CurrentsMap({ passes, point, selected, opening, showConfidence, onSelect, summary }: CurrentsMapProps) {
  useLang();
  const { resolvedTheme } = useTheme();
  const boxRef = useRef<HTMLDivElement>(null);
  const buttonsRef = useRef(new Map<Pass, HTMLButtonElement>());
  const [map, setMap] = useState<L.Map | null>(null);
  const chartRef = useRef<ReturnType<typeof addCurrentsChart> | null>(null);
  // What the map's own handlers read, which are set once.
  const live = useRef({ passes, onSelect, theme: resolvedTheme });
  useEffect(() => {
    live.current = { passes, onSelect, theme: resolvedTheme };
  }, [passes, onSelect, resolvedTheme]);

  useEffect(() => {
    const box = boxRef.current;
    if (!box) return;
    const buttons = buttonsRef.current;
    const at = opening ?? EUROPE;
    const m = L.map(box, {
      center: [at.lat, at.lon],
      zoom: opening ? (box.clientWidth > 600 ? 8 : 7) : EUROPE.zoom,
      zoomControl: false,
      scrollWheelZoom: false,
      worldCopyJump: true,
    });
    m.attributionControl.setPrefix(false);
    chartRef.current = addCurrentsChart(m, live.current.theme);
    // The box settles after the map is made (fonts, the phone's toolbars),
    // and Leaflet keeps the size it first read: see SpotMap.
    const resizer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(() => m.invalidateSize({ animate: false }));
    resizer?.observe(box);
    const pick = (at: L.Point) => {
      // Only the chips one sees: the ones left out for want of room come with
      // the zoom, and must not answer for the chip drawn over them.
      const items = live.current.passes
        .filter((pass) => !buttons.get(pass)?.classList.contains("is-hidden"))
        .map((pass) => {
          const { x, y } = m.latLngToContainerPoint([pass.lat, pass.lon]);
          return { pass, x, y };
        });
      const near = nearestWithin(at, items, PASS_REACH_PX);
      const sea = m.containerPointToLatLng(at).wrap();
      live.current.onSelect(near ? near.pass : { lat: sea.lat, lon: sea.lng });
    };
    m.on("click", (e: L.LeafletMouseEvent) => pick(e.containerPoint));
    // The arrows move the map, Enter chooses its centre, marked by a cross.
    const onEnter = (e: KeyboardEvent) => {
      if (e.key !== "Enter" || e.target !== box) return;
      e.preventDefault();
      pick(m.getSize().divideBy(2));
    };
    box.addEventListener("keydown", onEnter);
    L.geoJSON(unknownZones as unknown as FeatureCollection, {
      style: { className: "cur-unknown-zone", weight: 1, fillColor: `url(#${HATCH_ID})`, fillOpacity: 1, interactive: false },
    }).addTo(m);
    addHatch(m);
    setMap(m);
    return () => {
      resizer?.disconnect();
      box.removeEventListener("keydown", onEnter);
      chartRef.current = null;
      m.remove();
      setMap(null);
    };
    // Made once: where it opens is read at that moment only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const themeShown = useRef(resolvedTheme);
  useEffect(() => {
    if (themeShown.current === resolvedTheme) return;
    themeShown.current = resolvedTheme;
    chartRef.current?.setTheme(resolvedTheme);
  }, [resolvedTheme]);

  // One button per pass. The mouse and the finger go through the map (the
  // nearest pass wins, whatever chip is on top); the button is what a
  // keyboard and a screen reader reach.
  const selectedRef = useRef<Pass | null>(selected);
  const arrangeRef = useRef<() => void>(() => undefined);
  const lang = useLang();
  useEffect(() => {
    if (!map) return;
    const buttons = buttonsRef.current;
    const markers = passes.map((pass) => {
      const kind = chipKind(pass, showConfidence);
      const button = document.createElement("button");
      button.type = "button";
      button.className = kind === "dot" ? "cur-dot" : `cur-chip${kind === "unknown" ? " is-unknown ow-hatch" : ""}`;
      button.innerHTML = chipHtml(pass, kind);
      button.setAttribute("aria-label", passLabel(pass));
      button.addEventListener("click", (e) => {
        e.stopPropagation();
        live.current.onSelect(pass);
      });
      button.addEventListener("focus", () => map.panInside([pass.lat, pass.lon], { padding: [40, 40] }));
      buttons.set(pass, button);
      const icon = L.divIcon({ className: "cur-mark", html: button, iconSize: [0, 0] });
      return L.marker([pass.lat, pass.lon], { icon, interactive: false, keyboard: false }).addTo(map);
    });
    // On every zoom, the chips that fit; and only those on screen take a
    // turn in the tab order, or the keyboard would walk every pass of Europe
    // before reaching the card.
    const arrange = () => {
      const view = map.getBounds();
      const chips = passes.map((pass) => {
        const { x, y } = map.project([pass.lat, pass.lon]);
        return { pass, x, y, ...CHIP_SIZE[chipKind(pass, showConfidence)], selected: pass === selectedRef.current, peakKt: pass.peakKt ?? 0 };
      });
      const shown = visibleChips(chips);
      for (const chip of chips) {
        const button = buttons.get(chip.pass);
        if (!button) continue;
        button.classList.toggle("is-hidden", !shown.has(chip));
        button.classList.toggle("is-selected", chip.selected);
        button.setAttribute("aria-pressed", String(chip.selected));
        button.tabIndex = view.contains([chip.pass.lat, chip.pass.lon]) ? 0 : -1;
      }
    };
    arrangeRef.current = arrange;
    arrange();
    map.on("zoomend moveend", arrange);
    return () => {
      map.off("zoomend moveend", arrange);
      arrangeRef.current = () => undefined;
      markers.forEach((m) => m.remove());
      buttons.clear();
    };
  }, [map, passes, showConfidence, lang]);

  useEffect(() => {
    selectedRef.current = selected;
    arrangeRef.current();
  }, [selected]);

  // A point that is no pass gets a mark of its own.
  useEffect(() => {
    if (!map || !point || selected) return;
    const icon = L.divIcon({ className: "cur-mark", html: '<span class="cur-pin"></span>', iconSize: [0, 0] });
    const marker = L.marker([point.lat, point.lon], { icon, interactive: false, keyboard: false }).addTo(map);
    return () => void marker.remove();
  }, [map, point, selected]);

  // Full screen: pinned over the page by CSS everywhere (the iPhone has no
  // element full screen), with the browser's own on top where it exists.
  // Escape, the button and the system's back all leave it.
  const stageRef = useRef<HTMLDivElement>(null);
  const [fullscreen, setFullscreen] = useState(false);
  const leave = useCallback(() => setFullscreen(false), []);
  useBackDismiss(fullscreen, leave);
  useEffect(() => {
    if (!map) return;
    if (!fullscreen) {
      map.scrollWheelZoom.disable();
      if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
      return;
    }
    map.scrollWheelZoom.enable();
    const stage = stageRef.current;
    if (stage?.requestFullscreen && !document.fullscreenElement) {
      void stage.requestFullscreen({ navigationUI: "hide" }).catch(() => undefined);
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") leave();
    };
    const onChange = () => {
      if (!document.fullscreenElement) leave();
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("fullscreenchange", onChange);
    document.documentElement.classList.add("cur-locked");
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("fullscreenchange", onChange);
      document.documentElement.classList.remove("cur-locked");
    };
  }, [fullscreen, leave, map]);

  const fullscreenLabel = t(fullscreen ? "currents.map.fullscreen.exit" : "currents.map.fullscreen.enter");
  return (
    <div ref={stageRef} className={`cur-stage${fullscreen ? " is-fullscreen" : ""}`}>
      <div className="cur-canvas-box">
        <div ref={boxRef} className="cur-canvas" role="region" aria-label={t("currents.map.label")} />
        <div className="cur-controls">
          <button type="button" className="cur-control" aria-label={fullscreenLabel} title={fullscreenLabel} aria-pressed={fullscreen} onClick={() => setFullscreen((v) => !v)}>
            <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d={fullscreen ? "M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5" : "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"} />
            </svg>
          </button>
          <button type="button" className="cur-control cur-zoom" aria-label={t("currents.map.zoomIn")} title={t("currents.map.zoomIn")} onClick={() => map?.zoomIn()}>
            <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
              <path d="M12 5v14M5 12h14" />
            </svg>
          </button>
          <button type="button" className="cur-control cur-zoom" aria-label={t("currents.map.zoomOut")} title={t("currents.map.zoomOut")} onClick={() => map?.zoomOut()}>
            <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
              <path d="M5 12h14" />
            </svg>
          </button>
        </div>
      </div>
      <div className="cur-foot">
        <Legend showConfidence={showConfidence} />
        {fullscreen && summary && (
          <button type="button" className="cur-summary" onClick={leave}>
            {summary}
          </button>
        )}
      </div>
    </div>
  );
}
