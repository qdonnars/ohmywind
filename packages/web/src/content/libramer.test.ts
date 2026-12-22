// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { expect, it } from "vitest";
import de from "./libramer.de.md?raw";
import en from "./libramer.en.md?raw";
import es from "./libramer.es.md?raw";
import fr from "./libramer.md?raw";
import itMd from "./libramer.it.md?raw";

/** The copy may say "no subscription"; it may not promise there will never be ads. */
const NO_ADS = /sans pub|ad-free|no ads|no advertis|werbefrei|ohne werbung|senza pubblicit|sin publicidad/i;

it.each([
  ["fr", fr, "sans compte ni abonnement"],
  ["en", en, "no account and no subscription"],
  ["de", de, "ohne Konto und ohne Abonnement"],
  ["es", es, "sin cuenta ni suscripción"],
  ["it", itMd, "senza account né abbonamento"],
])("%s: the association's page promises no subscription, not the absence of ads", (_lang, md, claim) => {
  expect(md).not.toMatch(NO_ADS);
  expect(md).toContain(claim);
});
