// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * Which source the currents on screen come from.
 *
 * The cascade behind ``/api/v1/marine/marc`` is SHOM Atlas C2D when one of
 * its points lies within 500 m, a tidal atlas (MARC, BSH, Copernicus, any
 * label ending in its pitch) inside its grid, the global model otherwise. The
 * line under the currents table and the page /methodologie/courants name it
 * through ``currentSourceId``; ``describeCurrentSource`` gives the pitch the
 * rule of the blind passes reads.
 *
 * The web only ever sees ``current_source`` when the overlay merged
 * (``mergeMarcOverlay``); on the plain Open-Meteo path the field is absent,
 * and ``null`` once it went through the forecast cache.
 */

/** The sources, as ``served_sources.json`` identifies them. */
export const CURRENT_SOURCE_IDS = ["shom", "marc", "bsh", "cmems_nws", "cmems_ibi", "cmems_med", "smoc"] as const;
export type CurrentSourceId = (typeof CURRENT_SOURCE_IDS)[number];

/** The name under the table: a proper noun, the same in every language. The
    three Copernicus models share it, the list of sources tells them apart. */
export const CURRENT_SOURCE_NAME: Record<CurrentSourceId, string> = {
  shom: "SHOM",
  marc: "Ifremer",
  bsh: "BSH",
  cmems_nws: "Copernicus",
  cmems_ibi: "Copernicus",
  cmems_med: "Copernicus",
  smoc: "Mercator",
};

/** The source behind a ``current_source`` label. No label is the global
    model's; ``null`` for a label this build does not know, or for a current
    that no source gives (``unknown``): better no name than the wrong one. */
export function currentSourceId(label: string | null | undefined): CurrentSourceId | null {
  if (!label || label === "openmeteo_smoc") return "smoc";
  const id = CURRENT_SOURCE_IDS.find((s) => label === s || label.startsWith(`${s}_`));
  return id ?? null;
}

/** Pitch of the global model's grid, 1/12 of a degree. Its label does not say
    it, the atlases' labels do. */
const GLOBAL_RESOLUTION_M = 8000;

/** The SHOM publishes points, not a grid: one answers no further than this. */
export const SHOM_REACH_M = 500;

/** The distance between two values of a source, in metres, read from its
    label; `null` for the SHOM's points and for a label that does not say. */
export function sourceResolutionM(label: string | null | undefined): number | null {
  if (currentSourceId(label) === "smoc") return GLOBAL_RESOLUTION_M;
  const pitch = /_(\d+)m$/.exec(label ?? "");
  return pitch ? Number(pitch[1]) : null;
}

export type CurrentSourceKind =
  | { kind: "smoc" }
  | { kind: "marc"; resolutionM: number }
  | { kind: "shom" };

export function describeCurrentSource(
  source: string | null | undefined,
  marcResolutionM: number | null | undefined,
): CurrentSourceKind {
  if (!source) return { kind: "smoc" };
  if (source.startsWith("shom_c2d_")) {
    return { kind: "shom" };
  }
  // Every atlas in the standard format ends its label with its pitch:
  // ``marc_finis_250m``, ``bsh_ausalt_90m``, ``cmems_nws_1500m``,
  // ``norkyst_lofoten_800m``. The suffix is the fallback when the overlay
  // did not carry ``atlas_resolution_m`` separately; the legacy ``marc_``
  // prefix alone still counts when the overlay carried the resolution.
  const fromLabel = /_(\d+)m$/.exec(source);
  if (fromLabel || source.startsWith("marc_")) {
    const res = marcResolutionM ?? (fromLabel ? Number(fromLabel[1]) : null);
    if (res != null && res > 0) return { kind: "marc", resolutionM: res };
  }
  return { kind: "smoc" };
}
