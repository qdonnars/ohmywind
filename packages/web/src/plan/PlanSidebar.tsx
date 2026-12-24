// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * The planner panel: which of its views is on screen, and nothing else.
 *
 * This file used to be 1253 lines and take 33 props, with nine sub-components
 * inlined (annexe B, C2). Each of them now lives in its own file under
 * `sidebar/` or `compare/` and reads the session from `PlanContext`, so what
 * is left here is the branch itself.
 *
 * Its order is load-bearing: every view assumes the ones above it did not
 * match.
 *
 * 0. a plan computed again as it stands: it stays on screen until the new
 *    figures land, under a line that says where the computation is. Waiting,
 *    waking up and failing never take a good plan away;
 * 1. computing: a skeleton, so the panel never shows half a plan;
 * 2. failed: the error over the form, or in the comparison with « Réessayer »
 *    and the way back still reachable
 *    (a request that found no network is not a failure: the panel stays
 *    where it was, and a passing toast says why);
 * 3. no route yet: the empty state;
 * 4. a route but nothing asked yet: on a phone the compact step, on desktop
 *    the form;
 * 5. the comparison, when it is open over the plan;
 * 6. the plan, filled when it has a result, as a form otherwise.
 */

import { EmptyState } from "./PlanStates";
import { usePolarConfig } from "../config/usePolarConfig";
import { usePlan } from "./session/planContext";
import { ResetButton } from "./sidebar/ResetButton";
import { PlanForm } from "./sidebar/PlanForm";
import { ReadyStep } from "./sidebar/ReadyStep";
import { SingleResults } from "./sidebar/SingleResults";
import { boatLabel } from "./sidebar/boatLabel";
import { CompareHead, CompareScreen } from "./compare/CompareScreen";
import { ComputeNotice, ComputingNotice, FailureNotice } from "./sidebar/ComputeNotice";

/** Placeholder while a computation runs, so the panel never shows half a plan. */
function LoadingSkeleton() {
  return (
    <div className="p-4 space-y-4 animate-fade-in">
      <div className="skeleton h-8 w-48 rounded-lg" />
      <div className="skeleton h-5 w-32 rounded" />
      <div className="grid grid-cols-4 gap-2">
        {[0, 1, 2, 3].map((i) => <div key={i} className="skeleton h-14 rounded-lg" />)}
      </div>
      <div className="skeleton h-2.5 rounded-full" />
      {[0, 1, 2].map((i) => <div key={i} className="skeleton h-10 rounded-lg" />)}
    </div>
  );
}

export function PlanSidebar() {
  const { state, archetypes, isLoading } = usePlan();
  const {
    passage,
    complexity,
    apiError,
    retry,
    mode,
    actionTaken,
    waypoints,
    archetype,
  } = state;
  const polarConfig = usePolarConfig();
  const canCalculate = waypoints.length >= 2;
  // Above an error: in the comparison its head, with the way back to the
  // plan; in the plan, the trash, so a broken plan can still be discarded.
  const head =
    mode === "compare" ? (
      <CompareHead />
    ) : (
      <div className="flex justify-end">
        <ResetButton />
      </div>
    );

  // 0. a plan still about what is on the map.
  const planStands =
    mode === "single" && passage !== null && complexity !== null && !state.isStale && waypoints.length >= 2;
  if (planStands && (isLoading || retry || apiError)) {
    return (
      <SingleResults
        passage={passage}
        complexity={complexity}
        boatLabel={boatLabel(polarConfig, archetype, archetypes)}
        notice={isLoading ? <ComputingNotice key={state.pending?.id} label /> : <ComputeNotice />}
      />
    );
  }

  // 1. computing. On the departure axis the list waits on its own (see
  // SlotList), so the chips that launched the sweep stay under the hand.
  if (isLoading && !(mode === "compare" && state.compareAxis === "slots")) {
    return (
      <>
        <div className="px-4 pt-4 empty:hidden">
          <ComputeNotice />
        </div>
        <LoadingSkeleton />
      </>
    );
  }

  // 2. the computation failed, the network present (without one the panel
  // goes back to its button, see FETCH_OFFLINE). The form stays under the
  // reason, for what has to change is often in it: a date past the forecast.
  if (apiError && !retry && mode === "single" && canCalculate) {
    return (
      <>
        <div className="px-4 pt-4">
          <FailureNotice message={apiError} />
        </div>
        <PlanForm canCalculate />
      </>
    );
  }

  // Or the backend is waking up (the request goes again on its own), or it
  // failed in the comparison. « Réessayer » runs the same computation on the
  // plan as it stands.
  if (retry || apiError) {
    return (
      <div className="p-4">
        {head}
        <div className="mt-4">
          <ComputeNotice />
        </div>
      </div>
    );
  }

  // 3. no route yet
  if (waypoints.length < 2) {
    return (
      <div className="p-4 animate-fade-in">
        <EmptyState />
      </div>
    );
  }

  // 4. a route, nothing asked yet. On a phone the drawer only opens enough
  // for the compact step, so the map stays the focus while the route is
  // still being traced; desktop has room for the form itself.
  if (!actionTaken) {
    return (
      <>
        <div className="lg:hidden">
          <ReadyStep canCalculate={canCalculate} />
        </div>
        <div className="hidden lg:block">
          <PlanForm canCalculate={canCalculate} />
        </div>
      </>
    );
  }

  // 5. the comparison, open over the plan
  if (mode === "compare") return <CompareScreen />;

  // 6. the plan
  if (!passage || !complexity) return <PlanForm canCalculate={canCalculate} />;
  const label = boatLabel(polarConfig, archetype, archetypes);
  return <SingleResults passage={passage} complexity={complexity} boatLabel={label} />;
}
