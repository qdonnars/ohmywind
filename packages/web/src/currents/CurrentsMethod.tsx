// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useEffect } from "react";

import courantsFr from "../content/methodologie-courants.md?raw";
import courantsEn from "../content/methodologie-courants.en.md?raw";
import { useT } from "../i18n";
import { MethodologyText } from "../routes/MethodologyText";

/** How the currents are chosen and calculated: French original, English
    translation for the other languages, as for the main methodology. */
export function CurrentsMethod({ onShown }: { onShown: () => void }) {
  const { lang } = useT();
  // Once the text is on the page, its anchors exist: the address may name one.
  useEffect(onShown, [onShown]);
  return (
    <div className="prose-methodo cur-method-text">
      <MethodologyText md={lang === "fr" ? courantsFr : courantsEn} />
    </div>
  );
}
