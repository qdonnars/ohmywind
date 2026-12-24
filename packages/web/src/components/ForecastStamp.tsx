// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useNow } from "../hooks/useNow";
import { useT } from "../i18n";
import type { SpotForecast } from "../offline/spotForecast";
import {
  FORECAST_STALE_WARNING_HOURS,
  formatForecastWhen,
  isForecastStale,
} from "../offline/freshness";

/**
 * The warning a forecast past `FORECAST_STALE_WARNING_HOURS` carries, on the
 * warning tokens (both themes). Nothing below the threshold.
 *
 * On the running clock: an app left open lets its forecast age.
 */
export function ForecastStaleNote({ fetchedAt, className = "" }: { fetchedAt: number | string; className?: string }) {
  const { t } = useT();
  const now = useNow();
  const at = typeof fetchedAt === "number" ? fetchedAt : new Date(fetchedAt).getTime();
  if (!Number.isFinite(at) || !isForecastStale(at, now)) return null;
  return (
    <p
      role="note"
      className={`px-2 py-1 rounded-md text-[11px] font-medium ${className}`}
      style={{
        background: "var(--ow-warn-soft)",
        border: "1px solid var(--ow-warn-line)",
        color: "var(--ow-warn-ink)",
      }}
    >
      {t("common.forecast.stale", { hours: FORECAST_STALE_WARNING_HOURS })}
    </p>
  );
}

/** Asks for the forecast again; faded while the answer is on its way. */
function RetryButton({ onRetry, retrying, className = "" }: { onRetry: () => void; retrying: boolean; className?: string }) {
  const { t } = useT();
  return (
    <button
      type="button"
      onClick={onRetry}
      disabled={retrying}
      className={`shrink-0 min-h-11 -my-2 px-2 text-[11.5px] font-bold disabled:opacity-50 ${className}`}
      style={{ color: "var(--ow-accent)" }}
    >
      {t("common.retry")}
    </button>
  );
}

/**
 * Where the sea stands when it is not simply there with the wind: on its way,
 * without an answer, or the last one kept, under its own date. Said on every
 * view, since the wind table alone would read as « nothing at sea here ».
 */
export function SeaStatus({
  sea,
  seaCachedAt,
  onRetry,
  retrying,
  className = "",
}: {
  sea: SpotForecast["sea"];
  seaCachedAt: number | null;
  onRetry: () => void;
  retrying: boolean;
  className?: string;
}) {
  const { t } = useT();
  if (sea === "ready" && seaCachedAt === null) return null;
  const text =
    sea === "pending"
      ? t("explore.sea.pending")
      : seaCachedAt !== null
        ? t("explore.sea.from", { when: formatForecastWhen(seaCachedAt) })
        : t("explore.sea.failed");
  return (
    <div
      role="status"
      className={`shrink-0 flex items-center gap-2 pl-2.5 min-h-8 text-[11.5px] leading-snug ${className}`}
      style={{ background: "var(--ow-bg-1)", color: "var(--ow-fg-1)", borderBottom: "1px solid var(--ow-line)" }}
    >
      <span className="py-1">{text}</span>
      {sea !== "pending" && <RetryButton onRetry={onRetry} retrying={retrying} />}
    </div>
  );
}

/**
 * « Prévisions du mar. 17 nov. à 09:00 », on a forecast read from the device
 * rather than just fetched, plus the warning when it has aged. One line on
 * the explorer's panel, over the tables it dates. `onRetry` when there is a
 * network to ask again.
 */
export function ForecastStamp({
  fetchedAt,
  onRetry,
  retrying = false,
}: {
  fetchedAt: number;
  onRetry?: () => void;
  retrying?: boolean;
}) {
  const { t } = useT();
  return (
    <div className="shrink-0 flex flex-col gap-1 px-2 pb-1">
      <div
        className="self-start flex items-center rounded-md text-[11px]"
        style={{ background: "var(--ow-surface-pop)", color: "var(--ow-fg-1)", border: "1px solid var(--ow-line)" }}
      >
        <p className="px-2 py-0.5 font-medium tabular-nums">
          {t("common.forecast.from", { when: formatForecastWhen(fetchedAt) })}
        </p>
        {onRetry && <RetryButton onRetry={onRetry} retrying={retrying} />}
      </div>
      <ForecastStaleNote fetchedAt={fetchedAt} />
    </div>
  );
}
