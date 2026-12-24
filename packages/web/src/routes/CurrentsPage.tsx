// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * /methodologie/courants: what current we announce at a place, and how far to
 * trust it. A map, the card of a point beside it, the sources under them,
 * then, folded, the text on how we choose and calculate. « Détail » under a
 * spot's currents opens it on that spot, and its address keeps the point.
 */

import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { fetchPointAnswer, fetchPointHours, loadPasses, loadServedSources, type PointAnswer } from "../api/currentsMap";
import {
  CURRENTS_METHOD_ANCHOR,
  currentsHref,
  currentsReturnPath,
  keepReturnView,
  parseCurrentsPoint,
  type CurrentsPoint,
} from "../config/currentsLinks";
import { loadLastSpot } from "../config/lastSpot";
import { CurrentsMap } from "../currents/CurrentsMap";
import { answerSource, describePoint, passAnswer, sourceRowId, type SheetAnswer } from "../currents/describe";
import { PointSheet, PointSummary } from "../currents/PointSheet";
import { SourceList } from "../currents/SourceList";
import { passAt, type Pass, type ServedSource } from "../domain/currentPasses";
import type { CurrentHours } from "../domain/currentHours";
import { underestimatedPassAt, type UnderestimatedPass } from "../domain/tidalGaps";
import type { CurrentSourceId } from "../domain/currentSource";
import { useDocumentTitle } from "../hooks/useDocumentTitle";
import { useT } from "../i18n";
import { navigate } from "../navigation";
import { ChevronIcon } from "../plan/compare/icons";
import "./currents.css";

// The text brings the formulas' typesetting with it: loaded once unfolded.
const CurrentsMethod = lazy(() => import("../currents/CurrentsMethod").then((m) => ({ default: m.CurrentsMethod })));

const anchorOf = (hash: string) => {
  try {
    return decodeURIComponent(hash.slice(1));
  } catch {
    return hash.slice(1);
  }
};

const scrollBehavior = (): ScrollBehavior =>
  window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";

/** The card's answer for a pass: the server's when it answered, else what the
    file says of it. */
function mergePass(pass: Pass, server: PointAnswer | null): PointAnswer {
  const known = passAnswer(pass);
  if (!server || server.kind === "unreachable" || server.kind === "land") return known;
  if (server.kind === "value") {
    // The map says this pass is unknown: the card does not contradict it,
    // whichever of the file and the server is the older.
    return known.kind === "value" ? { ...known, ...server } : known;
  }
  return server;
}

export function CurrentsPage() {
  const { t } = useT();
  useDocumentTitle(`${t("currents.title")} · OhMyWind`);
  const [back] = useState(currentsReturnPath);
  useEffect(keepReturnView, []);
  const [point, setPoint] = useState<CurrentsPoint | null>(() => parseCurrentsPoint(window.location.search));
  // Without a point, the map opens on the last spot looked at.
  const [opening] = useState<CurrentsPoint | null>(() => {
    const last = loadLastSpot();
    return point ?? (last && { lat: last.latitude, lon: last.longitude });
  });
  const [passes, setPasses] = useState<readonly Pass[]>([]);
  const [sources, setSources] = useState<readonly ServedSource[]>([]);
  useEffect(() => {
    let gone = false;
    void loadPasses().then((p) => !gone && setPasses(p));
    void loadServedSources().then((s) => !gone && setSources(s));
    return () => {
      gone = true;
    };
  }, []);

  const [answered, setAnswered] = useState<{ point: CurrentsPoint; answer: PointAnswer } | null>(null);
  const [read, setRead] = useState<{ point: CurrentsPoint; hours: CurrentHours | null } | null>(null);
  useEffect(() => {
    if (!point) return;
    let gone = false;
    void fetchPointAnswer(point.lat, point.lon).then((answer) => !gone && setAnswered({ point, answer }));
    void fetchPointHours(point.lat, point.lon).then((hours) => !gone && setRead({ point, hours }));
    return () => {
      gone = true;
    };
  }, [point]);

  // The same warning as on the spot: the source reads this pass too low.
  const [lowAt, setLowAt] = useState<{ point: CurrentsPoint; low: UnderestimatedPass | null } | null>(null);
  const sourceHere = answered?.point === point && answered?.answer.kind === "value" ? answered.answer.source : undefined;
  useEffect(() => {
    if (!point || !sourceHere) return;
    let gone = false;
    underestimatedPassAt(point.lat, point.lon, sourceHere).then(
      (low) => !gone && setLowAt({ point, low }),
      () => {},
    );
    return () => {
      gone = true;
    };
  }, [point, sourceHere]);

  const select = useCallback(({ lat, lon }: CurrentsPoint) => {
    // A new object each time: the same point touched again asks again.
    const next = { lat, lon };
    setPoint(next);
    navigate(currentsHref(next), { replace: true, preserveState: true });
  }, []);

  // Full screen is an entry of its own in the history: leaving it goes back to
  // the address of before, whatever was chosen meanwhile.
  useEffect(() => {
    if (!point) return;
    const href = currentsHref(point);
    const keep = () => {
      const { pathname, search, hash } = window.location;
      const there = new URL(href, window.location.href);
      if (pathname === there.pathname && search !== there.search) navigate(href + hash, { replace: true, preserveState: true });
    };
    window.addEventListener("popstate", keep);
    return () => window.removeEventListener("popstate", keep);
  }, [point]);

  const pass = useMemo(() => (point ? passAt(point.lat, point.lon, passes) : null), [point, passes]);
  const sheet = useMemo(() => {
    if (!point) return null;
    const server = answered?.point === point ? answered.answer : null;
    const answer: SheetAnswer = pass ? mergePass(pass, server) : (server ?? { kind: "loading" });
    return describePoint(point, pass, answer);
  }, [point, pass, answered]);

  const [showConfidence, setShowConfidence] = useState(true);
  const [openSource, setOpenSource] = useState<CurrentSourceId | null>(null);
  const scrollTimer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(scrollTimer.current), []);
  const showSource = useCallback((id: CurrentSourceId) => {
    setOpenSource(id);
    window.clearTimeout(scrollTimer.current);
    // Once the row is unfolded: its own height would otherwise move it.
    scrollTimer.current = window.setTimeout(() => document.getElementById(sourceRowId(id))?.scrollIntoView({ behavior: scrollBehavior(), block: "start" }), 60);
  }, []);
  const usedId = sheet ? answerSource(sheet.answer) : null;

  // The anchors of the text keep working: naming one unfolds the text, then
  // brings it on screen.
  const [methodOpen, setMethodOpen] = useState(() => window.location.hash.length > 1);
  const pendingAnchor = useRef(anchorOf(window.location.hash));
  const goToAnchor = useCallback(() => {
    // Kept until the text is there: the first link to it also loads it.
    const heading = pendingAnchor.current && document.getElementById(pendingAnchor.current);
    if (!heading) return;
    heading.scrollIntoView();
    pendingAnchor.current = "";
  }, []);
  useEffect(() => {
    const onHash = () => {
      pendingAnchor.current = anchorOf(window.location.hash);
      if (!pendingAnchor.current) return;
      setMethodOpen(true);
      goToAnchor();
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, [goToAnchor]);

  return (
    <div className="cur-page ow-page-end">
      <header className="cur-top">
        <a href={back} className="cur-back" aria-label={t("currents.back")}>
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
            <path d="M20 12H5M11 5l-7 7 7 7" />
          </svg>
        </a>
        <h1>{t("currents.title")}</h1>
      </header>
      <main>
        <button type="button" role="switch" aria-checked={showConfidence} className="cur-switch" onClick={() => setShowConfidence((v) => !v)}>
          <span>{t("currents.map.show")}</span>
          <span className="cur-switch-track" aria-hidden="true">
            <span />
          </span>
        </button>
        <div className="cur-main">
          <CurrentsMap
            passes={passes}
            point={point}
            selected={pass}
            opening={opening}
            showConfidence={showConfidence}
            onSelect={select}
            summary={sheet && <PointSummary sheet={sheet} />}
          />
          <PointSheet
            sheet={sheet}
            hours={read?.point === point ? read?.hours : undefined}
            low={lowAt?.point === point ? lowAt?.low : null}
            onOpenSource={showSource}
          />
        </div>
        <SourceList
          sources={sources}
          passes={passes}
          open={openSource}
          onToggle={(id) => setOpenSource((was) => (was === id ? null : id))}
          used={sheet && usedId ? { id: usedId, place: sheet.name } : null}
        />
        <section className="cur-method" id={CURRENTS_METHOD_ANCHOR}>
          <button type="button" className="cur-method-toggle" aria-expanded={methodOpen} onClick={() => setMethodOpen((v) => !v)}>
            <span>{t("currents.method")}</span>
            <ChevronIcon direction={methodOpen ? "down" : "right"} size={12} />
          </button>
          {methodOpen && (
            <Suspense fallback={<p className="cur-says">{t("common.loading")}</p>}>
              <CurrentsMethod onShown={goToAnchor} />
            </Suspense>
          )}
        </section>
      </main>
    </div>
  );
}
