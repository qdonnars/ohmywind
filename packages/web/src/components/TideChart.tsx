// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useMemo } from "react";
import type { MarineHourly, ModelForecast } from "../types";
import { TimelineHeader } from "./TimelineHeader";
import { PanelNote } from "./PanelNote";
import { useTimezone } from "../hooks/useTimezone";
import { nowParisHourPrefix, parisIsoToUtcMs } from "../domain/datetime";
import { shareOfHour } from "../domain/marineNow";
import { findTideExtrema } from "../domain/tideExtrema";
import { formatHourMinute } from "../utils/format";
import { useHourKeys } from "../hooks/useHourKeys";
import { useTimelineScroll } from "../hooks/useTimelineScroll";
import { LG_MEDIA_QUERY, useMediaQuery } from "../hooks/useMediaQuery";
import { useT } from "../i18n";
import { numFixed } from "../plan/format";

// Column widths of the explore wind and sea tables (their cells are
// `min-w-[38px] lg:min-w-[52px]`), so the hours stand at the same place when
// the reader goes from the sea to the tide, under the same header. The curve
// is drawn in pixels, so the table below is laid out `fixed` on exactly these
// widths: a header word wider than its column cannot push the hours off the
// curve.
const CELL_W_MOBILE = 38;
const CELL_W_DESKTOP = 52;
// The sticky label column, the minimum the harmonised header gives its corner.
const STICKY_W_MOBILE = 54;
const STICKY_W_DESKTOP = 78;

const SVG_HEIGHT = 110;
const PAD_TOP = 18;
const PAD_BOTTOM = 26;

interface TideChartProps {
  marine: MarineHourly;
  // Wind forecasts power TimelineHeader's weather icons + day grouping; reuse
  // them so the header is consistent with the other views.
  forecasts: ModelForecast[];
  selectedHour: string | null;
  onSelectHour: (time: string) => void;
}

export function TideChart({
  marine,
  forecasts,
  selectedHour,
  onSelectHour,
}: TideChartProps) {
  const { t } = useT();
  const [timezoneMode] = useTimezone();
  const isDesktop = useMediaQuery(LG_MEDIA_QUERY);
  const CELL_W = isDesktop ? CELL_W_DESKTOP : CELL_W_MOBILE;
  const STICKY_W = isDesktop ? STICKY_W_DESKTOP : STICKY_W_MOBILE;

  const masterTimeline = useMemo(() => marine.time, [marine.time]);

  const nowHour = nowParisHourPrefix();
  const { scrollRef, scrolledEnd, dayStarts } = useTimelineScroll(
    masterTimeline,
    CELL_W,
    nowHour,
    timezoneMode,
  );
  const hourKeys = useHourKeys(masterTimeline, selectedHour, nowHour, onSelectHour, scrollRef);
  // Tide curve geometry. Prefer the chart-datum (ZH) series when MARC covers
  // the spot — that's what nautical charts and SHOM annuals display, and it's
  // always ≥ 0 so users don't see negative heights at low tide.
  const useZh = marine.tide_height_zh_m != null;
  const tides = useZh ? (marine.tide_height_zh_m as (number | null)[]) : marine.tide_height_m;
  const refLabel = useZh ? "ZH" : "MSL";
  const unitLabel = useZh ? "m ZH" : "m";
  const valid = tides.filter((v): v is number => v != null);
  const hasData = valid.length >= 2;
  // High and low waters, located between the hourly samples (see
  // domain/tideExtrema). Their vertices sit a few centimetres beyond the
  // extreme samples, so the band is sized on both. One pass over the series
  // per render, not worth a memo (and the compiler lint refuses one here).
  const extrema = findTideExtrema(tides);
  const vertices = extrema.map((e) => e.height);
  const tideMin = hasData ? Math.min(...valid, ...vertices) : -1;
  const tideMax = hasData ? Math.max(...valid, ...vertices) : 1;
  // Clamp range so a totally flat tide line still renders inside the band.
  const range = Math.max(0.05, tideMax - tideMin);

  const xForIdx = (i: number) => i * CELL_W + CELL_W / 2;
  // Instant of an extremum found at sample `idx`, `offset` steps away: the
  // step is read off the neighbours (both exist: extrema are interior) so the
  // arithmetic holds whatever the sampling.
  const extremumMs = (idx: number, offset: number) => {
    const at = parisIsoToUtcMs(masterTimeline[idx]);
    const step =
      (parisIsoToUtcMs(masterTimeline[idx + 1]) - parisIsoToUtcMs(masterTimeline[idx - 1])) / 2;
    return at + offset * step;
  };
  const yForTide = (h: number) =>
    PAD_TOP + (1 - (h - tideMin) / range) * (SVG_HEIGHT - PAD_TOP - PAD_BOTTOM);

  // Linear path through every hour. At hourly resolution the natural ~12h
  // tidal period is sampled densely enough that straight segments read smooth.
  let pathLine = "";
  const pathPoints: [number, number][] = [];
  let started = false;
  for (let i = 0; i < tides.length; i++) {
    const h = tides[i];
    if (h == null) continue;
    const x = xForIdx(i);
    const y = yForTide(h);
    pathPoints.push([x, y]);
    pathLine += started ? ` L ${x},${y}` : `M ${x},${y}`;
    started = true;
  }

  // Filled "water" area below the curve, closed at the bottom.
  const fillPath =
    pathPoints.length >= 2
      ? `${pathLine} L ${pathPoints[pathPoints.length - 1][0]},${SVG_HEIGHT - PAD_BOTTOM + 4} L ${pathPoints[0][0]},${SVG_HEIGHT - PAD_BOTTOM + 4} Z`
      : "";

  const svgWidth = masterTimeline.length * CELL_W;

  // Index of the "now" cell (or -1) for the vertical guide line.
  const nowIdx = masterTimeline.findIndex((t) => t.startsWith(nowHour));
  // The hour under way is drawn at this very minute: the sea can rise by two
  // metres within it.
  const share = shareOfHour();
  const nowAt = nowIdx + (nowIdx + 1 < masterTimeline.length ? share : 0);
  const selectedIdx = selectedHour ? masterTimeline.indexOf(selectedHour) : -1;
  const selectedAt = selectedIdx >= 0 && selectedIdx === nowIdx ? nowAt : selectedIdx;
  const heightAt = (at: number): number | null => {
    const i = Math.floor(at);
    const [from, to] = [tides[i] ?? null, tides[i + 1] ?? null];
    return from == null || at === i ? from : to == null ? null : from + (at - i) * (to - from);
  };
  const selectedHeight = heightAt(selectedAt);

  return (
    // Flex column down to the scroller, no percentage height: see WindTable.
    <div className="animate-fade-in flex-1 min-h-0 flex flex-col">
      <div className={`scroll-container flex-1 min-h-0 flex flex-col ${scrolledEnd ? "scrolled-end" : ""}`}>
        <div ref={scrollRef} {...hourKeys} className="relative flex-1 min-h-0 overflow-auto wind-table-scroll">
          <table
            className="border-collapse"
            role="table"
            style={{
              tableLayout: "fixed",
              width: STICKY_W + masterTimeline.length * CELL_W,
              background: "var(--ow-bg-1)",
            }}
          >
            <colgroup>
              <col style={{ width: STICKY_W }} />
              {masterTimeline.map((_, i) => (
                <col key={i} style={{ width: CELL_W }} />
              ))}
            </colgroup>
            <thead className="sticky top-0 z-20">
              <TimelineHeader
                times={masterTimeline}
                selectedHour={selectedHour}
                onSelectHour={onSelectHour}
                forecasts={forecasts}
                nowHour={nowHour}
                timezoneMode={timezoneMode}
              />
            </thead>
            <tbody>
              <tr>
                <td
                  className="sticky left-0 z-10 px-2 whitespace-nowrap border-r"
                  style={{
                    background: "var(--ow-bg-1)",
                    borderColor: "var(--ow-line-2)",
                    height: SVG_HEIGHT,
                  }}
                  role="rowheader"
                >
                  <div className="flex flex-col items-center justify-center leading-none gap-[2px] h-full">
                    <span
                      className="text-[11px] lg:text-[12px] font-bold tracking-wide"
                      style={{ color: "var(--ow-fg-0)" }}
                    >
                      {t("explore.marineTable.row.tide")}
                    </span>
                    <span
                      className="text-[8px] font-medium"
                      style={{ color: "var(--ow-fg-2)" }}
                    >
                      {unitLabel}
                    </span>
                  </div>
                </td>
                <td
                  colSpan={masterTimeline.length}
                  className="p-0 align-bottom"
                  style={{ height: SVG_HEIGHT, background: "var(--ow-bg-1)" }}
                >
                  <svg
                    width={svgWidth}
                    height={SVG_HEIGHT}
                    style={{ display: "block" }}
                    role="img"
                    aria-label={t("explore.tideChart.curve")}
                  >
                    {/* Opaque backdrop: this panel floats over the map (see
                        App.tsx), and unlike WindTable/MarineTable cells (each
                        colored solid) this SVG has no per-cell fill, so
                        without it the map showed through the curve and its
                        labels — read as bathymetry, not tide height (#388). */}
                    <rect
                      x={0}
                      y={0}
                      width={svgWidth}
                      height={SVG_HEIGHT}
                      fill="var(--ow-bg-1)"
                    />
                    <defs>
                      <linearGradient id="tide-water" x1="0" y1="0" x2="0" y2="1">
                        <stop
                          offset="0%"
                          stopColor="var(--ow-accent)"
                          stopOpacity="0.35"
                        />
                        <stop
                          offset="100%"
                          stopColor="var(--ow-accent)"
                          stopOpacity="0.04"
                        />
                      </linearGradient>
                    </defs>

                    {/* Day separators — thin vertical lines at each day boundary. */}
                    {masterTimeline.map((t, i) =>
                      i > 0 && dayStarts.has(t) ? (
                        <line
                          key={`day-${i}`}
                          x1={i * CELL_W}
                          y1={0}
                          x2={i * CELL_W}
                          y2={SVG_HEIGHT}
                          stroke="var(--ow-line)"
                          strokeWidth={1}
                          opacity={0.6}
                        />
                      ) : null,
                    )}

                    {/* Reference line (zero of the dataset). In ZH mode this is
                        chart datum / lowest astronomical tide; in MSL mode it's
                        mean sea level. Drawn only when 0 is inside the displayed
                        range. */}
                    {tideMin <= 0 && tideMax >= 0 && (
                      <>
                        <line
                          x1={0}
                          y1={yForTide(0)}
                          x2={svgWidth}
                          y2={yForTide(0)}
                          stroke="var(--ow-fg-3)"
                          strokeWidth={1}
                          strokeDasharray="3 3"
                          opacity={0.4}
                        />
                        <text
                          x={4}
                          y={yForTide(0) - 3}
                          fontSize="9"
                          fill="var(--ow-fg-2)"
                          opacity={0.7}
                          style={{
                            paintOrder: "stroke",
                            stroke: "var(--ow-bg-0)",
                            strokeWidth: 3,
                            strokeLinejoin: "round",
                          }}
                        >
                          {refLabel}
                        </text>
                      </>
                    )}

                    {hasData && (
                      <>
                        <path d={fillPath} fill="url(#tide-water)" stroke="none" />
                        <path
                          d={pathLine}
                          stroke="var(--ow-accent)"
                          strokeWidth={2}
                          fill="none"
                          strokeLinecap="round"
                          strokeLinejoin="round"
                        />
                      </>
                    )}

                    {/* "Now" indicator — vertical teal line. */}
                    {nowIdx >= 0 && (
                      <line
                        x1={xForIdx(nowAt)}
                        y1={0}
                        x2={xForIdx(nowAt)}
                        y2={SVG_HEIGHT}
                        stroke="var(--ow-accent)"
                        strokeWidth={1.5}
                        opacity={0.5}
                      />
                    )}

                    {/* Selected-hour marker — emphasised vertical line + dot
                        + value label. Label flips to the left of the dot when
                        the selection is within 4 cells of the right edge so
                        the text doesn't get clipped at the SVG boundary. */}
                    {selectedIdx >= 0 && selectedHeight != null && (
                      (() => {
                        const sx = xForIdx(selectedAt);
                        const sh = selectedHeight;
                        const sy = yForTide(sh);
                        const onRight = selectedIdx <= tides.length - 4;
                        const labelX = onRight ? sx + 9 : sx - 9;
                        const labelAnchor = onRight ? "start" : "end";
                        const labelText = useZh
                          ? `${numFixed(sh, 2)} m`
                          : `${sh >= 0 ? "+" : ""}${numFixed(sh, 2)} m`;
                        return (
                          <>
                            <line
                              x1={sx}
                              y1={0}
                              x2={sx}
                              y2={SVG_HEIGHT}
                              stroke="var(--ow-accent)"
                              strokeWidth={1.5}
                            />
                            <circle
                              cx={sx}
                              cy={sy}
                              r={4.5}
                              fill="var(--ow-accent)"
                              stroke="var(--ow-bg-0)"
                              strokeWidth={2}
                            />
                            <text
                              x={labelX}
                              y={sy + 4}
                              textAnchor={labelAnchor}
                              fontSize="11"
                              fontWeight={700}
                              fill="var(--ow-accent)"
                              style={{
                                paintOrder: "stroke",
                                stroke: "var(--ow-bg-0)",
                                strokeWidth: 3,
                                strokeLinejoin: "round",
                              }}
                            >
                              {labelText}
                            </text>
                          </>
                        );
                      })()
                    )}

                    {/* Extrema markers + labels, at the vertex between two
                        cells rather than on the nearest sample: the hourly
                        sample read "19, 6.89 m" for a high water the vertex
                        puts at 18:38, 6.94 m (#388). High tides labelled above,
                        low tides below, so they don't collide with the curve;
                        the low labels sit 15 and 25 px under the dot so the
                        height line stays inside the SVG on the lowest tide. */}
                    {extrema.map((e) => {
                      const h = e.height;
                      const x = xForIdx(e.idx) + e.offset * CELL_W;
                      const y = yForTide(h);
                      const time = formatHourMinute(extremumMs(e.idx, e.offset), timezoneMode);
                      const heightLabel = useZh
                        ? `${numFixed(h, 2)} m`
                        : `${h >= 0 ? "+" : ""}${numFixed(h, 2)} m`;
                      const labelY = e.type === "high" ? y - 10 : y + 15;
                      return (
                        <g key={`ext-${e.idx}`}>
                          <circle
                            cx={x}
                            cy={y}
                            r={3}
                            fill="var(--ow-accent)"
                            stroke="var(--ow-bg-0)"
                            strokeWidth={1.5}
                          />
                          <text
                            x={x}
                            y={labelY}
                            textAnchor="middle"
                            fontSize="10"
                            fontWeight={700}
                            fill="var(--ow-fg-0)"
                            style={{
                              paintOrder: "stroke",
                              stroke: "var(--ow-bg-0)",
                              strokeWidth: 3,
                              strokeLinejoin: "round",
                            }}
                          >
                            {time}
                          </text>
                          <text
                            x={x}
                            y={labelY + (e.type === "high" ? 11 : 10)}
                            textAnchor="middle"
                            fontSize="9"
                            fill="var(--ow-fg-1)"
                            style={{
                              paintOrder: "stroke",
                              stroke: "var(--ow-bg-0)",
                              strokeWidth: 3,
                              strokeLinejoin: "round",
                            }}
                          >
                            {heightLabel}
                          </text>
                        </g>
                      );
                    })}
                  </svg>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      {/* Which zero the heights count from, and that they are not depths.
          The wording follows the series actually drawn (ZH from MARC, else
          MSL from Open-Meteo): a note about chart datum over an MSL curve
          would be the very confusion it is here to prevent (#388). */}
      {marine.atlas_unreachable && <PanelNote>{t("explore.marineTable.unreachable.tide")}</PanelNote>}
      <PanelNote>
        {t(useZh ? "explore.tideChart.datum.zh" : "explore.tideChart.datum.msl")}
      </PanelNote>
    </div>
  );
}
