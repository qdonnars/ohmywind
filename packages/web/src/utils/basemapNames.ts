// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

const ENGLISH = '["get","name_en"]';
const LOCAL = '["get","name"]';

/**
 * The text of a basemap label, in the reader's language.
 *
 * OpenFreeMap's styles write every name in English first. The tiles carry
 * OpenStreetMap's translations beside it (`name:fr`, `name:de`...), so the
 * reader's own costs no byte more. A place without one keeps its local name,
 * as the signs ashore give it, with its Latin form first where the style
 * already did so.
 *
 * Null for a label that holds no name (the number of a road).
 */
export function namesIn(field: unknown, lang: string): unknown {
  const text = JSON.stringify(field);
  if (!text?.includes(LOCAL)) return null;
  return ["coalesce", ["get", `name:${lang}`], JSON.parse(text.replaceAll(ENGLISH, LOCAL))];
}
