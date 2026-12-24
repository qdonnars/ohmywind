// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useEffect, useState } from "react";
import { usePlan } from "../session/planContext";
import { useT } from "../../i18n";

/** A computation answers in a few seconds. Past this one, something is slow:
    a thin link, or the server waking up. */
const SLOW_AFTER_MS = 10_000;

const FRAME = "rounded-xl p-4 text-sm";
const BUTTON = "mt-3 min-h-11 rounded-xl px-4 py-2.5 text-sm font-bold";
const ACCENT = { background: "var(--ow-accent-strong)", color: "var(--ow-on-accent)" };

/**
 * What a computation has to say, beside the plan when there is one: running,
 * waiting for the server to wake up, or failed. Null when it is done.
 */
export function ComputeNotice() {
  const { state, actions, isLoading } = usePlan();
  if (isLoading) return <ComputingNotice key={state.pending?.id} />;
  if (state.retry) return <WakingNotice retry={state.retry} />;
  if (state.apiError) return <FailureNotice message={state.apiError} onRetry={actions.rerun} />;
  return null;
}

/** Nothing for a few seconds, then why it may take long and a way to ask
    again. « Computing » itself is said by the skeleton, or by `label` when a
    plan stays on screen. */
export function ComputingNotice({ label = false }: { label?: boolean }) {
  const { t } = useT();
  const { actions } = usePlan();
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const id = setTimeout(() => setSlow(true), SLOW_AFTER_MS);
    return () => clearTimeout(id);
  }, []);
  if (!slow && !label) return null;
  return (
    <div role="status" className={FRAME} style={{ background: "var(--ow-bg-2)", color: "var(--ow-fg-1)", border: "1px solid var(--ow-line)" }}>
      <p className="font-semibold" style={{ color: "var(--ow-fg-0)" }}>{t("plan.states.computing.title")}</p>
      {slow && (
        <>
          <p className="mt-1 leading-relaxed">{t("plan.states.computing.slow")}</p>
          <button type="button" onClick={actions.rerun} className={BUTTON} style={ACCENT}>
            {t("common.retry")}
          </button>
        </>
      )}
    </div>
  );
}

/** Why it failed, and « Réessayer » where no other button asks again. */
export function FailureNotice({ message, onRetry }: { message: string; onRetry?: () => void }) {
  const { t } = useT();
  return (
    <div>
      <div role="alert" className={FRAME} style={{ background: "var(--ow-err-soft)", color: "var(--ow-err)", border: "1px solid var(--ow-err-line)" }}>
        <p className="font-semibold mb-1">{t("plan.states.error.title")}</p>
        <p className="leading-relaxed" style={{ color: "var(--ow-fg-0)" }}>{message}</p>
      </div>
      {onRetry && (
        <button type="button" onClick={onRetry} className={`${BUTTON} w-full`} style={ACCENT}>
          {t("common.retry")}
        </button>
      )}
    </div>
  );
}

/**
 * Shown while the backend wakes up (usePlanSession retries by itself). A
 * countdown so the wait is visibly finite, and a button for the reader who
 * would rather not wait for it.
 */
function WakingNotice({ retry }: { retry: { at: number; attempt: number; max: number } }) {
  const { t } = useT();
  const { actions } = usePlan();
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  const seconds = Math.max(0, Math.ceil((retry.at - now) / 1000));
  return (
    <div
      className={`${FRAME} animate-fade-in`}
      style={{ background: "var(--ow-bg-1)", color: "var(--ow-fg-1)", border: "1px solid var(--ow-line-2)" }}
    >
      <p className="font-semibold mb-1" style={{ color: "var(--ow-fg-0)" }}>
        {t("plan.states.waking.title")}
      </p>
      <p className="leading-relaxed">
        {t("plan.states.waking.body", { seconds, attempt: retry.attempt, max: retry.max })}
      </p>
      <button type="button" onClick={actions.rerun} className={BUTTON} style={ACCENT}>
        {t("plan.states.waking.retryNow")}
      </button>
    </div>
  );
}
