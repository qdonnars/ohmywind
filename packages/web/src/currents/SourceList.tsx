// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import type { ReactNode } from "react";

import { COUNT_LEVELS, type Pass, type ServedSource } from "../domain/currentPasses";
import type { CurrentSourceId } from "../domain/currentSource";
import { rich, t, tn, useLang, type Key } from "../i18n";
import { ChevronIcon } from "../plan/compare/icons";
import { resolutionRange, sourceRowId } from "./describe";
import { SourceMap } from "./SourceMap";

const CONTACT = "contact@ohmywind.fr";

const COMPUTED: Record<Exclude<CurrentSourceId, "smoc">, Key> = {
  shom: "currents.sources.computed.shom",
  marc: "currents.sources.computed.marc",
  bsh: "currents.sources.computed.bsh",
  cmems_nws: "currents.sources.computed.cmems",
  cmems_ibi: "currents.sources.computed.cmems",
  cmems_med: "currents.sources.computed.cmems",
};

const Out = ({ href, children }: { href: string; children: ReactNode }) => (
  <a href={href} target="_blank" rel="noreferrer">
    {children}
  </a>
);

const COPERNICUS_DOI: Record<"cmems_nws" | "cmems_ibi" | "cmems_med" | "smoc", string> = {
  cmems_nws: "10.48670/moi-00054",
  cmems_ibi: "10.48670/moi-00027",
  cmems_med: "10.48670/mds-00359",
  smoc: "10.48670/moi-00016",
};

/**
 * What each licence asks to be shown with its data, beside the source it is
 * about. The wordings imposed by a producer stay in its own language.
 */
function Credit({ id }: { id: CurrentSourceId }) {
  switch (id) {
    case "shom":
      return (
        <>
          <Out href="https://www.data.gouv.fr/datasets/courants-de-maree-des-cotes-de-france-manche-atlantique-produit-numerique-1">
            SHOM, Courants de marée des côtes de France, 2005
          </Out>
          . {t("currents.credit.licence")} :{" "}
          <Out href="https://www.etalab.gouv.fr/licence-ouverte-open-licence">Licence Ouverte 2.0</Out>. {t("currents.credit.modified")}{" "}
          {t("currents.credit.notNavigation")}
        </>
      );
    case "marc":
      return (
        <>
          Ifremer, MARC PREVIMER. <Out href="http://archimer.ifremer.fr/doc/00157/26801/">Pineau-Guillou Lucia (2013)</Out>.
        </>
      );
    case "bsh":
      return (
        <>
          Data provided by Bundesamt für Seeschifffahrt und Hydrographie (BSH),{" "}
          <Out href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</Out>. {t("currents.credit.modified")}
        </>
      );
    default:
      return (
        <>
          Generated using E.U. Copernicus Marine Service Information,{" "}
          <Out href={`https://doi.org/${COPERNICUS_DOI[id]}`}>doi.org/{COPERNICUS_DOI[id]}</Out>.{" "}
          <Out href="https://marine.copernicus.eu/user-corner/service-commitments-and-licence">{t("currents.credit.licence")}</Out>.{" "}
          {id === "smoc"
            ? rich(t("currents.credit.viaOpenMeteo"), { om: (c) => <Out href="https://open-meteo.com/">{c}</Out> })
            : t("currents.credit.modified")}
        </>
      );
  }
}

const total = (source: ServedSource) => COUNT_LEVELS.reduce((n, l) => n + (source.counts?.[l] ?? 0), 0);

/** How the assessed places split, by level. Patterns, not colours. */
function Split({ source }: { source: ServedSource }) {
  if (!source.counts) return null;
  if (total(source) === 0) return <span className="cur-none">{t("currents.sources.notYet")}</span>;
  return (
    <span className="cur-split" aria-hidden="true">
      {COUNT_LEVELS.map((l) => (source.counts?.[l] ? <span key={l} className={`cur-level-${l}`} style={{ flexGrow: source.counts[l] }} /> : null))}
    </span>
  );
}

interface SourceListProps {
  sources: readonly ServedSource[];
  passes: readonly Pass[];
  open: CurrentSourceId | null;
  onToggle: (id: CurrentSourceId) => void;
  /** The source of the point on the card, and the point's name. */
  used: { id: CurrentSourceId; place: string } | null;
}

/** The sources, the widest served first, each unfolding into where it
    answers, how its hourly value is obtained, what was assessed and what its
    licence asks to say. */
export function SourceList({ sources, passes, open, onToggle, used }: SourceListProps) {
  useLang();
  const mailto = `mailto:${CONTACT}?subject=${encodeURIComponent(t("currents.sources.subject"))}`;
  return (
    <section className="cur-sources">
      <h2>{t("currents.sources.title")}</h2>
      {sources.some((s) => total(s) > 0) && (
        <p className="cur-sources-legend">
          <span>{t("currents.sources.legend")}</span>
          {COUNT_LEVELS.map((l) => (
            <span key={l} className="cur-legend-item">
              <span className={`cur-swatch cur-level-${l}`} aria-hidden="true" />
              {t(`currents.level.${l}`)}
            </span>
          ))}
        </p>
      )}
      <ul>
        {sources.map((s) => {
          const isOpen = open === s.id;
          const resolution = resolutionRange(s);
          return (
            <li key={s.id} id={sourceRowId(s.id)}>
              <button type="button" className="cur-source-row" aria-expanded={isOpen} onClick={() => onToggle(s.id)}>
                <b>{t(`currents.sources.name.${s.id}`)}</b>
                <span className="cur-area">
                  {t(`currents.sources.area.${s.id}`)}
                  {resolution && <span className="cur-resolution">{resolution}</span>}
                </span>
                <Split source={s} />
                <ChevronIcon direction={isOpen ? "down" : "right"} size={12} />
              </button>
              {isOpen && (
                <div className="cur-source-detail">
                  <SourceMap id={s.id} passes={passes} />
                  <div>
                    {used?.id === s.id && <p className="cur-used">{t("currents.sources.usedHere", { place: used.place })}</p>}
                    <dl>
                      <dt>{t("currents.sources.origin")}</dt>
                      <dd>{s.origin === "direct" || s.id === "smoc" ? t("currents.sources.direct") : t(COMPUTED[s.id])}</dd>
                      {resolution && (
                        <>
                          <dt>{t("currents.resolution.label")}</dt>
                          <dd>{s.id === "shom" ? t("currents.resolution.explainPoints") : t("currents.resolution.explain", { size: resolution })}</dd>
                        </>
                      )}
                      {s.counts && (
                        <>
                          <dt>{t("currents.confidence.label")}</dt>
                          <dd>
                            {total(s) === 0 ? (
                              `${t("currents.sources.notYet")}.`
                            ) : (
                              <>
                                {tn("currents.sources.count", total(s))} :{" "}
                                {COUNT_LEVELS.filter((l) => s.counts?.[l])
                                  .map((l) => `${t(`currents.level.${l}`)} ${s.counts?.[l]}`)
                                  .join(", ")}
                                .
                              </>
                            )}
                          </dd>
                        </>
                      )}
                      <dt>{t("currents.sources.credit")}</dt>
                      <dd>
                        <Credit id={s.id} />
                      </dd>
                    </dl>
                  </div>
                </div>
              )}
            </li>
          );
        })}
      </ul>
      <p className="cur-write">{rich(t("currents.sources.write"), { a: (c) => <a href={mailto}>{c}</a> })}</p>
    </section>
  );
}
