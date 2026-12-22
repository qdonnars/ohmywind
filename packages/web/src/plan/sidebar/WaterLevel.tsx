// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { t, useT } from "../../i18n";
import { num1 } from "../format";
import type { TimeAnchor } from "../ModeToggle";
import type { PassageReport, PassageTide } from "../types";

/**
 * The height of water at one end of the plan, under its clock: « hauteur
 * d'eau 4,8 m, montante ». A fact to set against the harbour's soundings,
 * which the app does not know: no word on whether it is enough.
 */

/**
 * Range of the day, in metres, under which the height is not said. The
 * heights are right to about 30 cm: with half a metre between the day's high
 * and low water, the level never strays from its mean by more than that
 * error, and the line would tell the reader nothing.
 */
const MIN_RANGE_M = 0.5;

/** The line, or null when there is nothing to say: no field (an older server,
    a cached plan), no atlas (`no_atlas`: the Mediterranean, mostly), or a
    tide too small to matter. The other reasons are a coast with a tide whose
    height we do not have, and that is said. */
function waterLine(tide: PassageTide | null | undefined): string | null {
  if (!tide) return null;
  if ("unknown" in tide) return tide.unknown === "no_atlas" ? null : t("panel.water.unknown");
  if (tide.range_m < MIN_RANGE_M) return null;
  // Rounded before it is signed: a hair under zero is « 0,0 », never « -0,0 ».
  const h = Math.round(tide.height_m * 10) / 10 || 0;
  if (tide.datum === "ZH") return t(`panel.water.chart.${tide.trend}`, { height: num1(h) });
  // Around the mean level the figure is no height above chart datum: said
  // with what it is measured from, so nobody adds it to a sounding.
  const side = h < 0 ? "below" : "above";
  return t(`panel.water.mean.${side}.${tide.trend}`, { height: num1(Math.abs(h)) });
}

const ARROW = {
  rising: "M12 14V3M7.3 7.7L12 3l4.7 4.7",
  falling: "M12 2.5v11M7.3 9l4.7 4.7L16.7 9",
};

/** Waves, and the arrow of the tide over them when it is known. */
function WaterIcon({ trend }: { trend: keyof typeof ARROW | null }) {
  return (
    <svg
      width="13"
      height="13"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className="inline-block align-[-2px] mr-1"
      style={{ color: "var(--ow-current)" }}
    >
      <path d="M2 20.5c2.5 0 2.5-2 5-2s2.5 2 5 2 2.5-2 5-2 2.5 2 5 2" />
      {trend && <path d={ARROW[trend]} />}
    </svg>
  );
}

export function WaterLevel({
  tide,
  at,
  className,
}: {
  tide: PassageTide | null | undefined;
  /** Said first, when the clock above is not the one the height is for. */
  at?: string;
  className: string;
}) {
  const { t } = useT();
  const line = waterLine(tide);
  if (line === null || !tide) return null;
  const known = "unknown" in tide ? null : tide;
  return (
    <span
      data-testid="water-level"
      // The icon runs in the text: a line that breaks keeps it at its start.
      className={`block text-balance text-xs font-semibold leading-snug tabular-nums ${className}`}
      style={{ color: "var(--ow-fg-1)" }}
      title={known ? t(known.datum === "ZH" ? "explore.tideChart.datum.zh" : "explore.tideChart.datum.msl") : undefined}
    >
      <WaterIcon trend={known?.trend ?? null} />
      {at ? `${at} ${line}` : line}
    </span>
  );
}

/**
 * What the figures above are worth, said once for the two ends: the atlases
 * compute the open coast, and the water inside a harbour can be metres away
 * from it. Shown with a figure only.
 */
export function WaterCaution({ ends }: { ends: PassageReport["ends"] }) {
  const { t } = useT();
  const shown = [ends?.departure.tide, ends?.arrival.tide].some(
    (tide) => tide && !("unknown" in tide) && waterLine(tide) !== null,
  );
  if (!shown) return null;
  return (
    <p
      data-testid="water-caution"
      className="flex items-start gap-2 px-4 py-2 text-xs font-medium leading-snug"
      style={{ color: "var(--ow-warn-ink)", borderBottom: "1px solid var(--ow-line)" }}
    >
      <svg
        width="14"
        height="14"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
        className="shrink-0 mt-px"
      >
        <path d="M12 3.5 22 20.5H2zM12 10v5M12 17.8v.2" />
      </svg>
      <span>{t("panel.water.caution")}</span>
    </p>
  );
}

/**
 * The water at the departure, on the line that says the departure. A plan
 * anchored on its arrival shows the arrival's date there: the height then
 * says which end it is for.
 */
export function DepartureWater({
  ends,
  timeAnchor,
  className,
}: {
  ends: PassageReport["ends"];
  timeAnchor: TimeAnchor;
  /** The paddings of the row it closes: with no height, no empty strip. */
  className: string;
}) {
  const { t } = useT();
  return (
    <WaterLevel
      tide={ends?.departure.tide}
      at={timeAnchor === "arrival" ? t("panel.water.atDeparture") : undefined}
      className={className}
    />
  );
}
