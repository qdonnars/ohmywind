// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useT } from "../i18n";

interface WelcomeCardProps {
  /** Camera hand-over for the planner ("?center=…&zoom=…"). */
  mapQuery: string;
  onPlan: () => void;
  onForecast: () => void;
  onClose: () => void;
}

/**
 * What the app is and where to start, for a reader who has done nothing yet
 * (`config/firstVisit`). Hung under the search (`MapTopBar` `under`), over the
 * land the first view opens on: the sea stays clear, and the map takes every
 * gesture around the card.
 */
export function WelcomeCard({ mapQuery, onPlan, onForecast, onClose }: WelcomeCardProps) {
  const { t } = useT();
  return (
    <section data-ow-welcome="" aria-labelledby="ow-welcome-title" className="ow-welcome pointer-events-auto rounded-2xl p-3 pl-3.5">
      <div className="flex items-center">
        <h2 id="ow-welcome-title" className="text-[17px] font-extrabold tracking-tight">
          OhMy<span style={{ color: "var(--ow-accent)" }}>Wind</span>
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label={t("explore.welcome.close")}
          className="ml-auto -my-2.5 -mr-2 w-11 h-11 rounded-full flex items-center justify-center cursor-pointer"
          style={{ color: "var(--ow-fg-1)" }}
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
            <path d="M6 6l12 12M18 6L6 18" />
          </svg>
        </button>
      </div>
      <p className="mt-1 text-[13px] leading-snug text-pretty" style={{ color: "var(--ow-fg-1)" }}>
        {t("explore.welcome.promise")}
      </p>
      <div className="mt-2.5 flex flex-wrap gap-2 text-[13px] font-semibold">
        <a href={`/plan${mapQuery}`} onClick={onPlan} className="ow-plan-button grow h-11 px-3 rounded-xl flex items-center justify-center">
          {t("explore.welcome.plan")}
        </a>
        <button
          type="button"
          onClick={onForecast}
          className="grow h-11 px-3 rounded-xl flex items-center justify-center cursor-pointer"
          style={{ border: "1px solid var(--ow-line-2)", color: "var(--ow-fg-0)" }}
        >
          {t("explore.welcome.forecast")}
        </button>
      </div>
    </section>
  );
}
