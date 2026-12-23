// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { ConfidenceGauge } from "../components/ConfidenceGauge";
import { CURRENT_REPORT_ENABLED, openExplorerOnCurrents, reportHref } from "../config/currentsLinks";
import { saveLastSpot } from "../config/lastSpot";
import type { ConfidenceLevel, CurrentConfidence } from "../domain/currentConfidence";
import { CURRENT_SOURCE_NAME, type CurrentSourceId } from "../domain/currentSource";
import { t, tn, useLang } from "../i18n";
import { ChevronIcon } from "../plan/compare/icons";
import { numFixed } from "../plan/format";
import { mapViewQuery } from "../utils/mapViewParams";
import { answerSource, type SheetAnswer, type SheetPoint } from "./describe";

/** Zoom of the explorer opened on a point: the pass and its approaches. */
const FORECAST_ZOOM = 11;

/** How far to trust the speed and the hours, at any point at sea: what was
    not assessed says so in words, without a gauge, an empty one being read as
    « very poor ». */
function Trust({ confidence }: { confidence: CurrentConfidence | undefined }) {
  const speed = confidence?.speed;
  const timing = confidence?.timing;
  return (
    <section className="cur-box">
      <h3>{t("currents.sheet.trust")}</h3>
      <p className="cur-row">
        <span>{t("currents.sheet.speed")}</span>
        {speed ? <Level level={speed.level} /> : <em>{t("currents.sheet.speedNotYet")}</em>}
      </p>
      {speed?.errorPct != null && (
        <p className="cur-row is-under">
          <span>{t("currents.sheet.error")}</span>
          <b>{t(speed.errorOver ? "currents.sheet.errorOver" : "currents.sheet.errorPct", { percent: speed.errorPct })}</b>
        </p>
      )}
      <p className="cur-row is-next">
        <span>{t("currents.sheet.timing")}</span>
        {timing ? <Level level={timing.level} /> : <em>{t("currents.sheet.timingNotYet")}</em>}
      </p>
    </section>
  );
}

function Level({ level }: { level: ConfidenceLevel }) {
  return (
    <>
      <ConfidenceGauge level={level} size="sheet" />
      <b>{t(`currents.level.${level}`)}</b>
    </>
  );
}

function Value({ answer }: { answer: SheetAnswer }) {
  switch (answer.kind) {
    case "loading":
      return <p className="cur-says">{t("currents.sheet.loading")}</p>;
    case "unreachable":
      return <p className="cur-says">{t("currents.sheet.unreachable")}</p>;
    case "land":
      return null;
    case "unknown":
      return (
        <>
          <p className="cur-unknown">{t("currents.unknown")}</p>
          <p className="cur-says">{t(`currents.reason.${answer.reason}`)}</p>
        </>
      );
    case "value":
      return answer.peakKt == null ? (
        <p className="cur-says">{t("currents.sheet.noValue")}</p>
      ) : (
        <>
          <p className="cur-value">
            {numFixed(answer.peakKt, 1)} <span>{tn("currents.knot", answer.peakKt)}</span>
          </p>
          <p className="cur-says">{tn(answer.over === "week" ? "currents.week" : "currents.peak", answer.peakKt)}</p>
          {answer.doubtful && <p className="cur-doubt">{t(`currents.sheet.doubtful.${answer.doubtful}`)}</p>}
        </>
      );
  }
}

/** One line of the card, for the foot of the full-screen map. */
export function PointSummary({ sheet }: { sheet: SheetPoint }) {
  useLang();
  const { answer, name } = sheet;
  if (answer.kind === "land") return <span>{t("currents.sheet.land")}</span>;
  return (
    <>
      <span className="cur-summary-name">{name}</span>
      {answer.kind === "unknown" && <b>{t("currents.unknown")}</b>}
      {answer.kind === "value" && answer.peakKt != null && (
        <b>
          {numFixed(answer.peakKt, 1)} {tn("currents.knot", answer.peakKt)}
        </b>
      )}
      {answer.kind === "value" && answer.confidence?.speed && (
        <span className="cur-summary-level">
          <ConfidenceGauge level={answer.confidence.speed.level} />
          {t(`currents.level.${answer.confidence.speed.level}`)}
        </span>
      )}
      <ChevronIcon direction="right" size={12} />
    </>
  );
}

interface PointSheetProps {
  /** Null before a point is chosen. */
  sheet: SheetPoint | null;
  onOpenSource: (id: CurrentSourceId) => void;
}

/** The card of the point: how strong it gets, how far to trust it, who says
    so, and the way to its forecast. */
export function PointSheet({ sheet, onOpenSource }: PointSheetProps) {
  useLang();
  if (!sheet || sheet.answer.kind === "land") {
    return (
      <section className="cur-sheet" aria-live="polite">
        <p className="cur-says">{t(sheet ? "currents.sheet.land" : "currents.sheet.pick")}</p>
      </section>
    );
  }
  const { point, name, under, answer } = sheet;
  const source = answerSource(answer);
  const settled = answer.kind === "value" || answer.kind === "unknown";
  return (
    <section className="cur-sheet">
      <div aria-live="polite">
        <h2 className="cur-place">{name}</h2>
        {under && <p className="cur-under">{under}</p>}
        <Value answer={answer} />
      </div>
      {answer.kind === "value" && <Trust confidence={answer.confidence} />}
      {source && (
        <button type="button" className="cur-box cur-source" onClick={() => onOpenSource(source)}>
          <span>{t("currents.source.label")}</span>
          <b>{CURRENT_SOURCE_NAME[source]}</b>
          <ChevronIcon direction="down" size={13} />
        </button>
      )}
      <a
        className="cur-go"
        href={`/${mapViewQuery({ ...point, zoom: FORECAST_ZOOM })}`}
        onClick={() => {
          saveLastSpot({ name, latitude: point.lat, longitude: point.lon });
          openExplorerOnCurrents();
        }}
      >
        {t("currents.sheet.forecast")}
      </a>
      {CURRENT_REPORT_ENABLED && settled && (
        <a className="cur-report" href={reportHref(point, name)}>
          <span>{t("currents.sheet.report")}</span>
          <ChevronIcon direction="right" size={12} />
        </a>
      )}
    </section>
  );
}
