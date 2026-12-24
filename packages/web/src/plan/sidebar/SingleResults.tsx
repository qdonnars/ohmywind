// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useCallback, useMemo, useState, type ReactNode } from "react";
import type { ComplexityScore, PassageReport } from "../types";
import { computeLegSegmentRanges, focusedSegmentIndex } from "../aggregateLegs";
import { TimeAnchorToggle } from "../ModeToggle";
import { RecapButton, HeroStats } from "../PlanStates";
import { usePlan } from "../session/planContext";
import { useAvoidNight } from "../useAvoidNight";
import { ResetButton } from "./ResetButton";
import { CompareDoor } from "../CompareDoor";
import { Warnings } from "./Warnings";
import { alertsOf } from "./alerts";
import { DepartureSlider } from "./DepartureSlider";
import { ArchetypeSelector } from "./ArchetypeSelector";
import { LegList } from "./LegList";
import { LinkSettingsRow } from "./LinkSettingsRow";
import { RepairStats } from "./RepairStats";
import { RouteRepairRow } from "./RouteRepairRow";
import { RecomputeButton, RefreshIcon, ResultsAnchor, RouteChangedBanner, StalePlaceholder } from "./parts";
import { DepartureRow } from "./DepartureRow";
import { DepartureWater } from "./WaterLevel";
import { isRouteStale } from "../session/reducer";
import { hasDeparted } from "../session/underWay";
import { useNow } from "../../hooks/useNow";
import { LG_MEDIA_QUERY, useMediaQuery } from "../../hooks/useMediaQuery";
import { capitalise, fmtClock, fmtDay } from "../../domain/datetime";
import { useT } from "../../i18n";
import { formatForecastWhen } from "../../offline/freshness";
import { ForecastStaleNote } from "../../components/ForecastStamp";

/** Single mode with a passage behind it: recap, totals, warnings, legs.

    Two shapes, one per layout. From lg up, the recap row carries the
    recompute and the trash and the comparison doors close the list. On a
    phone the map carries « Comparer » and « Nouvel itinéraire »
    (`PlanMapActions`): the row says the departure alone (`DepartureRow`),
    a route edited since the result gets a banner with « Recalculer » next
    to its message, at the head of the drawer when it is the route that
    moved (above the departure, the drawer folded to it) and under the
    departure when it is the departure or the boat, and the forecast line
    ends on « Actualiser ». */
export function SingleResults({
  passage,
  complexity,
  boatLabel,
  notice,
}: {
  passage: PassageReport;
  complexity: ComplexityScore;
  boatLabel: string;
  /** Where the computation of newer figures is, over the ones on screen. */
  notice?: ReactNode;
}) {
  const { t } = useT();
  const { state, actions, compute, isLoading } = usePlan();
  const isDesktop = useMediaQuery(LG_MEDIA_QUERY);
  const routeStale = !isDesktop && isRouteStale(state);
  const { departure, timeAnchor, isStale, forecastUpdatedAt, waypoints, selectedLegIdx, selectedStepIdx } = state;
  const [isEditingParams, setIsEditingParams] = useState(false);

  // The bar under the totals opens a step from the overview: the leg it
  // belongs to unfolds and the card lands on that step. A click on the step
  // already open returns to the leg average, as in the strip.
  const legRanges = useMemo(
    () => computeLegSegmentRanges(passage.segments, waypoints),
    [passage.segments, waypoints],
  );
  const focusedSegmentIdx = focusedSegmentIndex(legRanges, selectedLegIdx, selectedStepIdx);
  const onSegmentClick = useCallback(
    (segIdx: number, legIdx: number) => {
      if (legIdx < 0) return;
      if (segIdx === focusedSegmentIdx) {
        actions.selectStep(null);
        return;
      }
      // Two intents, one after the other: the reducer drops the step with
      // the leg, so the leg has to be opened first.
      actions.selectLeg(legIdx);
      actions.selectStep(segIdx - legRanges[legIdx][0]);
    },
    [actions, focusedSegmentIdx, legRanges],
  );

  const avoidNight = useAvoidNight();
  const now = useNow();
  const { ends } = passage;

  return (
    <div className="animate-fade-in">
      {/* The row the drawer opens on. From lg up, the recap: click to edit
          the departure and the boat inline, then the one line of controls,
          Recalculer, filled in accent once the route was edited, and the
          trash. On a phone, the departure alone (see the doc above). */}
      <ResultsAnchor />
      {notice && <div className="px-4 pt-3 pb-3.5">{notice}</div>}
      {isDesktop ? (
        <>
          <RecapButton
            primary={t(
              timeAnchor === "arrival"
                ? "panel.results.recapArrival"
                : "panel.results.recapDeparture",
              { day: capitalise(fmtDay(departure)), time: fmtClock(departure) },
            )}
            secondary={boatLabel}
            // The departure's water, on the departure as computed only.
            note={!isStale && <DepartureWater ends={ends} timeAnchor={timeAnchor} className="basis-full px-4 pb-2.5 -mt-1" />}
            isOpen={isEditingParams}
            onClick={() => setIsEditingParams((v) => !v)}
            trailing={
              <>
                <RecomputeButton
                  onClick={compute}
                  style={{
                    background: isStale ? "var(--ow-accent)" : "var(--ow-bg-2)",
                    color: isStale ? "var(--ow-on-accent)" : "var(--ow-fg-1)",
                    border: `1px solid ${isStale ? "transparent" : "var(--ow-line)"}`,
                  }}
                />
                <ResetButton />
              </>
            }
          />
          {isEditingParams && (
            <div className="px-4 py-3 space-y-3" style={{ borderBottom: "1px solid var(--ow-line)", background: "var(--ow-bg-2)" }}>
              <TimeAnchorToggle value={timeAnchor} onChange={actions.setTimeAnchor} />
              <DepartureSlider />
              <ArchetypeSelector />
            </div>
          )}
        </>
      ) : (
        <>
          {/* The route moved: the banner heads the drawer, in the place of
              the totals, and the drawer folds to it (PlanPage); the
              departure comes under it, reached by pulling the drawer up. */}
          {routeStale && <RouteChangedBanner onRecompute={compute} busy={isLoading} />}
          <DepartureRow
            boatLabel={boatLabel}
            note={!isStale && <DepartureWater ends={ends} timeAnchor={timeAnchor} className="pl-[44px] pr-4 pb-2 -mt-1" />}
          />
        </>
      )}

      {/* Under way: said, never replaced by a coming date. Recomputing stays
          the reader's own gesture. */}
      {!isStale && hasDeparted(passage, now) && (
        <p
          className="px-4 py-2 text-[12.5px] leading-snug"
          style={{ background: "var(--ow-bg-2)", color: "var(--ow-fg-1)", borderBottom: "1px solid var(--ow-line)" }}
        >
          {t("panel.results.departed")}
        </p>
      )}

      {/* The link's engine and efficiency, when this plan runs on them. */}
      <LinkSettingsRow />

      {/* The route on the map is the repair of the one drawn. */}
      <RouteRepairRow />
      {/* What that repair cost, for whoever asked to see it. */}
      <RepairStats />

      {/* Total route stats (Distance / Durée / Arrivée + segment bar).
          Desktop only: on mobile the same three totals are the head of the
          drawer (StatBand, mounted by PlanPage), where they stay on screen
          however low the drawer sits. Hidden entirely when the route was
          edited without recalculating, same rule as the band. */}
      {!isStale && (
        <div className="hidden lg:block px-4 py-3.5" style={{ borderBottom: "1px solid var(--ow-line)" }}>
          <HeroStats
            passage={passage}
            legRanges={legRanges}
            focusedSegmentIdx={focusedSegmentIdx}
            onSegmentClick={onSegmentClick}
          />
        </div>
      )}

      {/* The alerts belong to the passage as computed: once the route moved
          they describe a plan that is gone, like the legs below. */}
      {!isStale && <Warnings alerts={alertsOf(passage, complexity, avoidNight)} />}

      {/* Legs. Click any row to see the build-up.
          Hidden while the plan is stale: re-mapping old segments to a freshly
          edited waypoint list is unsafe (cf. aggregateLegs's index juggling)
          and a silent gray-out could be missed on a quick glance. Showing a
          placeholder is plainer and forces a recompute before the user reads
          numbers that no longer match the route on the map. */}
      {isStale ? (
        isDesktop ? (
          <StalePlaceholder>{t("panel.results.stale")}</StalePlaceholder>
        ) : (
          // Stale by the departure or the boat: under the departure, where
          // the finger is, so nothing above it moves.
          !routeStale && <RouteChangedBanner onRecompute={compute} busy={isLoading} />
        )
      ) : (
        <LegList passage={passage} />
      )}

      {/* On a phone the line goes with the legs once the route moved: the
          banner's « Recalculer » is then the one on screen. */}
      {forecastUpdatedAt && (isDesktop || !isStale) && (
        <div
          className={isDesktop ? "px-4 py-2" : "flex items-center gap-2 pl-4 pr-2"}
          style={{ borderTop: "1px solid var(--ow-line)" }}
        >
          <div className={isDesktop ? undefined : "flex-1 min-w-0 py-2"}>
            {/* Dated, not just timed: a plan reopened from the device (issue
                #537) may have been computed days ago. */}
            <p className={isDesktop ? "text-[10px]" : "text-[11.5px]"} style={{ color: "var(--ow-fg-2)" }}>
              {t("panel.results.forecastUpdated", { when: formatForecastWhen(forecastUpdatedAt) })}
            </p>
            <ForecastStaleNote fetchedAt={forecastUpdatedAt} className="mt-1" />
            <p className={isDesktop ? "text-[10px]" : "text-[11.5px]"} style={{ color: "var(--ow-fg-2)" }}>
              {t("panel.results.decisionAid")}
            </p>
          </div>
          {/* The same computation on the same route, for newer forecasts:
              the one way to ask for it on a phone while the route is
              unchanged. */}
          {!isDesktop && (
            <button
              type="button"
              onClick={compute}
              className="shrink-0 h-11 px-2 flex items-center gap-1.5 text-[13px] font-bold"
              style={{ color: "var(--ow-accent)" }}
            >
              <RefreshIcon size={14} />
              {t("plan.results.refresh")}
            </button>
          )}
        </div>
      )}

      {/* The comparison, last: after the figures and the legs, at the end
          of what scrolls rather than pinned over it. From lg up only: on a
          phone it opens from the « Comparer » pill over the map. */}
      {isDesktop && !isStale && <CompareDoor />}
    </div>
  );
}
