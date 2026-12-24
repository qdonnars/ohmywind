// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { ConfidenceGauge } from "../components/ConfidenceGauge";
import { CurrentCaveat } from "../components/CurrentCaveat";
import { CURRENT_REPORT_ENABLED, openExplorerOnCurrents, reportHref } from "../config/currentsLinks";
import { saveLastSpot } from "../config/lastSpot";
import type { ConfidenceLevel, CurrentConfidence } from "../domain/currentConfidence";
import type { CurrentHours } from "../domain/currentHours";
import { CURRENT_SOURCE_NAME, type CurrentSourceId } from "../domain/currentSource";
import type { UnderestimatedPass } from "../domain/tidalGaps";
import { t, useLang } from "../i18n";
import { ChevronIcon } from "../plan/compare/icons";
import { springKt } from "../plan/format";
import { mapViewQuery } from "../utils/mapViewParams";
import { answerSource, resolutionAt, type SheetAnswer, type SheetPoint } from "./describe";
import { HourlyCurrent } from "./HourlyCurrent";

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
        {speed ? <Level level={speed.level} /> : <em>{t("currents.sheet.notYet")}</em>}
      </p>
      <p className="cur-row is-next">
        <span>{t("currents.sheet.timing")}</span>
        {timing ? <Level level={timing.level} /> : <em>{t("currents.sheet.notYet")}</em>}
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

function Says({ answer }: { answer: SheetAnswer }) {
  switch (answer.kind) {
    case "loading":
      return <p className="cur-says">{t("currents.sheet.loading")}</p>;
    case "unreachable":
      return <p className="cur-says">{t("currents.sheet.unreachable")}</p>;
    case "land":
    case "value":
      return null;
    case "unknown":
      return (
        <>
          <p className="cur-unknown">{t("currents.unknown")}</p>
          <p className="cur-says">{t(`currents.reason.${answer.reason}`)}</p>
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
      {answer.kind === "value" && answer.confidence?.speed && (
        <span className="cur-summary-level">
          {t("currents.confidence.label")}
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
  /** Its coming hours: `undefined` while they are read, `null` without any. */
  hours: CurrentHours | null | undefined;
  /** The pass whose current this source reads too low, when it is one. */
  low?: UnderestimatedPass | null;
  onOpenSource: (id: CurrentSourceId) => void;
}

/** The card of the point: how far to trust its current, its coming hours and
    what they are made of, who says it, and the way to its forecast. */
export function PointSheet({ sheet, hours, low, onOpenSource }: PointSheetProps) {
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
  const resolution = "source" in answer ? resolutionAt(answer.source) : null;
  const settled = answer.kind === "value" || answer.kind === "unknown";
  return (
    <section className="cur-sheet">
      <div aria-live="polite">
        <h2 className="cur-place">{name}</h2>
        {under && <p className="cur-under">{under}</p>}
        <Says answer={answer} />
      </div>
      {answer.kind === "value" && low && (
        <div className="cur-box cur-caveat">
          <CurrentCaveat headline={t("explore.marineTable.caveat.underestimated", { zone: low.zone, kt: springKt(low.maxSpringKt) })}>
            {t("explore.marineTable.underestimated", { zone: low.zone })}
          </CurrentCaveat>
        </div>
      )}
      {answer.kind === "value" && <Trust confidence={answer.confidence} />}
      {answer.kind === "value" && source && hours !== null && (
        hours ? (
          <HourlyCurrent key={`${point.lat},${point.lon}`} hours={hours} source={source} />
        ) : (
          <div className="cur-box cur-hours is-waiting">{t("currents.sheet.loading")}</div>
        )
      )}
      {source && (
        <div className="cur-box">
          <button type="button" className="cur-source" onClick={() => onOpenSource(source)}>
            <span>{t("currents.source.label")}</span>
            <b>{CURRENT_SOURCE_NAME[source]}</b>
            <ChevronIcon direction="down" size={13} />
          </button>
          {resolution && (
            <p className="cur-row is-next">
              <span>{t("currents.resolution.label")}</span>
              <b>{resolution}</b>
            </p>
          )}
        </div>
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
