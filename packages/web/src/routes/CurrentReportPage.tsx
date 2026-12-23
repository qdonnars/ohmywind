// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";
import { sendCurrentReport } from "../api/currentReports";
import { useTimezone } from "../hooks/useTimezone";
import { getLang, rich, tn, useT } from "../i18n";
import { getLocation, navigate, previousPageOf } from "../navigation";
import { setUnsavedInput } from "../offline/unsavedInput";
import { numFixed } from "../plan/format";
import { announcedAt, loadAnnouncedCurrent, type AnnouncedAt, type AnnouncedCurrent } from "../report/announced";
import { MINUTE_STEP, notAfterNow, wallNow, wallToUtcMs, type Day, type WallTime } from "../report/clock";
import { queueReport } from "../report/queue";
import {
  buildReport,
  canSend,
  drawReportNumber,
  NOTE_MAX_CHARS,
  parseSpeed,
  type Answers,
  type Compared,
  type Method,
  type Seen,
  type Toward,
  type Turn,
  type TurnGap,
} from "../report/report";
import { formatHourMinute } from "../utils/format";
import { NotFoundPage } from "./NotFoundPage";
import "./current-report.css";

/**
 * /courants/retour?lat=&lon=&nom= : « Votre retour ».
 *
 * What a sailor saw of the current at one place and one hour, set beside what
 * the app announced. It changes no value on its own. Reached from the page of
 * the currents, which hands over the point, and given back to it.
 */

const COMPARED: Compared[] = ["as_announced", "weaker", "stronger", "opposite"];
/** Size of the arrow next to each answer, against the announced one. */
const ARROW_SCALE: Record<Compared, number> = { as_announced: 0.75, weaker: 0.45, stronger: 1, opposite: 0.75 };
const SEEN: Seen[] = ["almost_none", "some", "strong"];
const TOWARD: Toward[] = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
const TURNS: Turn[] = ["on_time", "earlier", "later"];
const GAPS: TurnGap[] = ["under_1h", "over_1h"];
const METHODS: Method[] = ["log_and_gps", "by_eye", "at_anchor"];
/** Times a number already taken is drawn again before giving up. */
const MAX_DRAWS = 3;

interface Place {
  lat: number;
  lon: number;
  name: string;
}

function placeFrom(search: string): Place | null {
  const params = new URLSearchParams(search);
  const rawLat = params.get("lat");
  const rawLon = params.get("lon");
  if (!rawLat?.trim() || !rawLon?.trim()) return null;
  const lat = Number(rawLat);
  const lon = Number(rawLon);
  if (!(Math.abs(lat) <= 90) || !(Math.abs(lon) <= 180)) return null;
  const name = params.get("nom")?.trim().slice(0, 80);
  return { lat, lon, name: name || `${lat.toFixed(3)}, ${lon.toFixed(3)}` };
}

function Arrow({ deg, scale = 1, size = 26 }: { deg: number; scale?: number; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      style={{ transform: `rotate(${deg}deg) scale(${scale})` }}
      aria-hidden="true"
      className="report-arrow"
    >
      <path d="M12 1.5 19 22l-7-5-7 5z" fill="currentColor" />
    </svg>
  );
}

interface Option<T extends string> {
  value: T;
  label: string;
  /** Said in full to a screen reader when the label is an abbreviation. */
  spoken?: string;
  icon?: ReactNode;
}

/**
 * One question, one answer at most. Real radio buttons under the drawn ones:
 * the arrow keys and a screen reader work as anywhere else. A second tap
 * takes the answer back, since none of them is required.
 */
function Choice<T extends string>({ legend, heading, hint, options, value, onChange, look }: {
  legend: string;
  /** Drawn as a question of the page; hidden, for a follow-up of the one above. */
  heading?: boolean;
  hint?: string;
  options: Option<T>[];
  value: T | undefined;
  onChange: (next: T | undefined) => void;
  look: "cards" | "pairs" | "chips" | "compass";
}) {
  const name = useId();
  return (
    <fieldset className="report-question">
      <legend className={heading ? "report-legend" : "sr-only"}>
        {legend}
        {hint && <small> {hint}</small>}
      </legend>
      <div className={`report-options report-${look}`}>
        {options.map((o) => (
          <label key={o.value} className="report-option">
            <input
              type="radio"
              name={name}
              className="sr-only"
              aria-label={o.spoken}
              checked={value === o.value}
              onChange={() => onChange(o.value)}
              onClick={() => value === o.value && onChange(undefined)}
            />
            {o.icon}
            <span>{o.label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

type Phase = "form" | "sending" | "failed" | "sent" | "kept";

export function CurrentReportPage() {
  const [place] = useState(() => placeFrom(window.location.search));
  if (!place) return <NotFoundPage />;
  return <ReportScreen place={place} />;
}

function ReportScreen({ place }: { place: Place }) {
  const { t } = useT();
  const [phase, setPhase] = useState<Phase>("form");
  const [number, setNumber] = useState<string | null>(null);
  // Back to where the reader came from, point included. Opened directly, the
  // page of the currents at the same point.
  const [back] = useState(() => {
    const params = new URLSearchParams({ lat: String(place.lat), lon: String(place.lon) });
    return previousPageOf(getLocation().path) ?? `/methodologie/courants?${params}`;
  });
  // In place of this page rather than on top of it: a back press from the
  // currents must not come back to a form that was sent.
  const leave = (e: { preventDefault: () => void }) => {
    e.preventDefault();
    navigate(back, { replace: true });
    window.scrollTo(0, 0);
  };
  const done = phase === "sent" || phase === "kept";

  return (
    <div className="report-root min-h-screen ow-page-end">
      <header className="report-bar">
        <a href={back} onClick={leave} className="report-back" aria-label={t("report.back")}>
          <span aria-hidden="true">←</span>
        </a>
        <span>{t("report.title")}</span>
      </header>
      <main className="report-main">
        {done && number ? (
          <Receipt kept={phase === "kept"} number={number} back={back} onLeave={leave} />
        ) : (
          <ReportForm place={place} phase={phase} setPhase={setPhase} number={number} setNumber={setNumber} />
        )}
      </main>
    </div>
  );
}

function Receipt({ kept, number, back, onLeave }: {
  kept: boolean;
  number: string;
  back: string;
  onLeave: (e: { preventDefault: () => void }) => void;
}) {
  const { t } = useT();
  const [copied, setCopied] = useState(false);
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    window.scrollTo(0, 0);
    title.current?.focus();
  }, []);
  return (
    <>
      <h1 ref={title} tabIndex={-1}>{t(kept ? "report.kept" : "report.thanks")}</h1>
      <p className="report-lead">{t(kept ? "report.keptBody" : "report.thanksBody")}</p>
      <div className="report-receipt">
        <p>{rich(t("report.erase"), { a: (c) => <a href={`mailto:contact@ohmywind.fr?subject=${number}`}>{c}</a> })}</p>
        <strong className="report-number">{number}</strong>
        <button
          type="button"
          className="report-link"
          onClick={() => {
            navigator.clipboard?.writeText(number).then(() => setCopied(true), () => undefined);
          }}
        >
          <span aria-live="polite">{t(copied ? "report.copied" : "report.copy")}</span>
        </button>
      </div>
      <a href={back} onClick={onLeave} className="report-send report-return">{t("report.return")}</a>
    </>
  );
}

/** What the app announced at the place, null while it is being read. */
function useAnnounced(place: Place, now: number): AnnouncedCurrent | null {
  const [current, setCurrent] = useState<AnnouncedCurrent | null>(null);
  // `now` moves when the page is looked at again hours later; the day it
  // belongs to is what the data depend on, and that is read once.
  const [loadedAt] = useState(now);
  useEffect(() => {
    let cancelled = false;
    loadAnnouncedCurrent(place.lat, place.lon, { now: loadedAt, online: navigator.onLine })
      .catch((): AnnouncedCurrent => ({ withheld: false, hours: [] }))
      .then((c) => {
        if (!cancelled) setCurrent(c);
      });
    return () => {
      cancelled = true;
    };
  }, [place, loadedAt]);
  return current;
}

function ReportForm({ place, phase, setPhase, number, setNumber }: {
  place: Place;
  phase: Phase;
  setPhase: (p: Phase) => void;
  number: string | null;
  setNumber: (n: string) => void;
}) {
  const { t } = useT();
  const [mode] = useTimezone();
  const [now, setNow] = useState(() => Date.now());
  const [wall, setWall] = useState<WallTime>(() => wallNow(Date.now(), mode));
  const [editing, setEditing] = useState(false);
  const [more, setMore] = useState(false);
  const [answers, setAnswers] = useState<Answers>({});
  const moreId = useId();
  const speedHintId = useId();
  const current = useAnnounced(place, now);
  const at = wallToUtcMs(wall, now, mode);
  const announced = useMemo(() => (current ? announcedAt(current, at) : null), [current, at]);
  const time = formatHourMinute(at, mode);

  const touched = Object.values(answers).some((v) => v != null && v !== "");
  useEffect(() => {
    setUnsavedInput(touched);
    return () => setUnsavedInput(false);
  }, [touched]);

  const sending = phase === "sending";
  const set = (change: Partial<Answers>) => {
    setAnswers((a) => ({ ...a, ...change }));
    if (phase === "failed") setPhase("form");
  };
  const pickTime = (next: WallTime) => {
    const fresh = Date.now();
    // Past midnight « today » is another day: the choice stays on the day the
    // page was opened on, which is the one its data are about.
    const sameDay = wallToUtcMs({ day: "today", hour: 12, minute: 0 }, fresh, mode)
      === wallToUtcMs({ day: "today", hour: 12, minute: 0 }, now, mode);
    const reference = sameDay ? fresh : now;
    setNow(reference);
    setWall(notAfterNow(next, reference, mode));
    if (phase === "failed") setPhase("form");
  };

  const speedText = answers.speed?.trim() ?? "";
  const speedBad = speedText !== "" && parseSpeed(speedText) == null;
  const ready = current != null && canSend(answers, announced) && !speedBad;

  const send = async () => {
    if (!ready || sending) return;
    const retrying = phase === "failed";
    setPhase("sending");
    const report = buildReport({
      number: number ?? drawReportNumber(),
      lat: place.lat,
      lon: place.lon,
      at,
      answers,
      announced,
      lang: getLang(),
    });
    let outcome = navigator.onLine ? await sendCurrentReport(report) : "unreachable";
    for (let draw = 1; outcome === "taken" && draw < MAX_DRAWS; draw++) {
      report.number = drawReportNumber();
      outcome = await sendCurrentReport(report);
    }
    setNumber(report.number);
    if (outcome === "sent") {
      setPhase("sent");
      return;
    }
    // Without a network, or when a second try did no better than the first,
    // the device keeps it. A first failure with one is worth telling: the
    // reader can try again at once.
    const worthKeeping = outcome === "unreachable" || outcome === "later";
    if (worthKeeping && (!navigator.onLine || retrying) && queueReport(report)) setPhase("kept");
    else setPhase("failed");
  };

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        void send();
      }}
      noValidate
    >
      <h1>{place.name}</h1>
      <WhenLine
        wall={wall}
        latest={wallNow(now, mode)}
        time={time}
        editing={editing}
        disabled={sending}
        onEdit={() => {
          if (!editing) pickTime(wall);
          setEditing((v) => !v);
        }}
        onPick={pickTime}
      />
      {current == null ? (
        <p className="report-announced" role="status">{t("common.loading")}</p>
      ) : (
        // One block to disable while it leaves: what is sent is what was read.
        <fieldset disabled={sending} className="report-body">
          <AnnouncedCard current={current} announced={announced} />
          {announced ? (
            <ComparedQuestions announced={announced} time={time} answers={answers} set={set} />
          ) : (
            <SeenQuestions time={time} answers={answers} set={set} />
          )}
          <Choice
            heading
            legend={t("report.q.method")}
            look="chips"
            value={answers.method}
            onChange={(method) => set({ method })}
            options={METHODS.map((value) => ({ value, label: t(`report.method.${value}`) }))}
          />
          <button
            type="button"
            className="report-link report-more"
            aria-expanded={more}
            aria-controls={moreId}
            onClick={() => setMore((v) => !v)}
          >
            {t("report.more")}
            <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" style={{ transform: more ? "rotate(180deg)" : undefined }}>
              <path d="m3 6 5 5 5-5" fill="none" stroke="currentColor" strokeWidth="1.8" />
            </svg>
          </button>
          <div id={moreId} hidden={!more} className="report-extra">
            <label>
              {t("report.speed")}
              <input
                type="text"
                inputMode="decimal"
                autoComplete="off"
                maxLength={6}
                value={answers.speed ?? ""}
                aria-invalid={speedBad}
                aria-describedby={speedBad ? speedHintId : undefined}
                onChange={(e) => set({ speed: e.target.value })}
              />
            </label>
            {speedBad && <p id={speedHintId} className="report-hint" role="alert">{t("report.speedInvalid")}</p>}
            <label>
              {t("report.note")}
              <textarea
                rows={3}
                maxLength={NOTE_MAX_CHARS}
                value={answers.note ?? ""}
                onChange={(e) => set({ note: e.target.value })}
              />
            </label>
          </div>
        </fieldset>
      )}
      {phase === "failed" && (
        <p className="report-failed" role="alert">
          <b>{t("report.failed")}</b> {t("report.failedKept")}
        </p>
      )}
      <button type="submit" className="report-send" disabled={!ready && !sending} aria-disabled={sending}>
        {sending && <span className="report-spinner" aria-hidden="true" />}
        {t(sending ? "report.sending" : phase === "failed" ? "report.retry" : "report.send")}
      </button>
      <p className="report-privacy">{t(announced ? "report.privacy" : "report.privacyNoValue")}</p>
    </form>
  );
}

const twoDigits = (n: number) => String(n).padStart(2, "0");

function WhenLine({ wall, latest, time, editing, disabled, onEdit, onPick }: {
  wall: WallTime;
  latest: WallTime;
  time: string;
  editing: boolean;
  disabled: boolean;
  onEdit: () => void;
  onPick: (next: WallTime) => void;
}) {
  const { t } = useT();
  const editorId = useId();
  const dayName = useId();
  const today = wall.day === "today";
  const hours = Array.from({ length: today ? latest.hour + 1 : 24 }, (_, h) => h);
  const lastMinute = today && wall.hour === latest.hour ? latest.minute : 59;
  const minutes = Array.from({ length: Math.floor(lastMinute / MINUTE_STEP) + 1 }, (_, i) => i * MINUTE_STEP);
  const dayLabel = (day: Day) => t(day === "today" ? "report.today" : "report.yesterday");
  return (
    <>
      <p className="report-when">
        <span aria-live="polite">{dayLabel(wall.day)}, {time}</span>
        <button type="button" className="report-link" disabled={disabled} aria-expanded={editing} aria-controls={editorId} onClick={onEdit}>
          {t(editing ? "report.close" : "report.edit")}
        </button>
      </p>
      <div id={editorId} hidden={!editing} className="report-editor">
        <div className="report-days">
          {(["today", "yesterday"] as const).map((day) => (
            <label key={day}>
              <input
                type="radio"
                name={dayName}
                className="sr-only"
                disabled={disabled}
                checked={wall.day === day}
                onChange={() => onPick({ ...wall, day })}
              />
              <span>{dayLabel(day)}</span>
            </label>
          ))}
        </div>
        <div className="report-time">
          <select
            aria-label={t("report.hour")}
            disabled={disabled}
            value={wall.hour}
            onChange={(e) => onPick({ ...wall, hour: Number(e.target.value) })}
          >
            {hours.map((h) => <option key={h} value={h}>{twoDigits(h)}</option>)}
          </select>
          <span aria-hidden="true">:</span>
          <select
            aria-label={t("report.minutes")}
            disabled={disabled}
            value={wall.minute}
            onChange={(e) => onPick({ ...wall, minute: Number(e.target.value) })}
          >
            {minutes.map((m) => <option key={m} value={m}>{twoDigits(m)}</option>)}
          </select>
        </div>
      </div>
    </>
  );
}

function AnnouncedCard({ current, announced }: { current: AnnouncedCurrent; announced: AnnouncedAt | null }) {
  const { t } = useT();
  const [mode] = useTimezone();
  if (!announced) {
    return <p className="report-announced">{t(current.withheld ? "report.noValue" : "report.notAvailable")}</p>;
  }
  const { at, speedKn, directionToDeg } = announced.hour;
  const toward = TOWARD[Math.round(directionToDeg / 45) % 8];
  // Counted on the figure as it is printed: 1,96 reads « 2,0 nœuds ».
  const rounded = Math.round(speedKn * 10) / 10;
  return (
    <div className="report-announced">
      <Arrow deg={directionToDeg} />
      <p>
        <small>{t("report.announced", { time: formatHourMinute(at, mode) })}</small>
        <strong>{tn("report.knots", rounded, { value: numFixed(speedKn, 1) })}</strong>{" "}
        <span>{t(`report.towards.${toward}`)}</span>
      </p>
    </div>
  );
}

interface QuestionProps {
  time: string;
  answers: Answers;
  set: (change: Partial<Answers>) => void;
}

function ComparedQuestions({ announced, time, answers, set }: QuestionProps & { announced: AnnouncedAt }) {
  const { t } = useT();
  const [mode] = useTimezone();
  const { directionToDeg } = announced.hour;
  return (
    <>
      <Choice
        heading
        legend={t("report.q.current", { time })}
        look="cards"
        value={answers.current}
        onChange={(current) => set({ current })}
        options={COMPARED.map((value) => ({
          value,
          label: t(`report.current.${value}`),
          icon: (
            <Arrow size={22} scale={ARROW_SCALE[value]} deg={directionToDeg + (value === "opposite" ? 180 : 0)} />
          ),
        }))}
      />
      {announced.turnAt != null && (
        <Choice
          heading
          legend={t("report.q.turn")}
          hint={t("report.turnAnnounced", { time: formatHourMinute(announced.turnAt, mode) })}
          look="pairs"
          value={answers.turn ?? "unknown"}
          onChange={(turn) => set({ turn: turn === "unknown" ? undefined : turn })}
          options={(["unknown", ...TURNS] as const).map((value) => ({ value, label: t(`report.turn.${value}`) }))}
        />
      )}
      {announced.turnAt != null && (answers.turn === "earlier" || answers.turn === "later") && (
        <Choice
          legend={t(`report.turn.${answers.turn}`)}
          look="pairs"
          value={answers.turnGap}
          onChange={(turnGap) => set({ turnGap })}
          options={GAPS.map((value) => ({ value, label: t(`report.gap.${value}`) }))}
        />
      )}
    </>
  );
}

function SeenQuestions({ time, answers, set }: QuestionProps) {
  const { t } = useT();
  return (
    <>
      <Choice
        heading
        legend={t("report.q.seen", { time })}
        look="cards"
        value={answers.seen}
        onChange={(seen) => set({ seen })}
        options={SEEN.map((value) => ({ value, label: t(`report.seen.${value}`) }))}
      />
      {answers.seen != null && answers.seen !== "almost_none" && (
        <Choice
          heading
          legend={t("report.q.toward")}
          hint={t("report.optional")}
          look="compass"
          value={answers.toward}
          onChange={(toward) => set({ toward })}
          options={TOWARD.map((value) => ({
            value,
            label: t(`report.toward.${value}`),
            spoken: t(`report.towards.${value}`),
          }))}
        />
      )}
    </>
  );
}
