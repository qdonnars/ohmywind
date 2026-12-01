// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import { useCallback, useRef, useState } from "react";
import { LOCAL_STORAGE_KEYS } from "../../storage/keys";

const HINT_KEY = LOCAL_STORAGE_KEYS.stepsSwipeHint;

/**
 * Whether the carousel still says it can be swiped: until the reader's
 * first gesture through the steps, on any leg, after which it is gone for
 * good (`ow_steps_swipe_hint_v1`). Storage blocked: no hint, rather than a
 * hint on every leg.
 */
export function useSwipeHint(): [boolean, () => void] {
  const [show, setShow] = useState(() => {
    try {
      return localStorage.getItem(HINT_KEY) !== "done";
    } catch {
      return false;
    }
  });
  // Written once: the table calls this on every scroll event.
  const written = useRef(false);
  const dismiss = useCallback(() => {
    setShow(false);
    if (written.current) return;
    written.current = true;
    try {
      localStorage.setItem(HINT_KEY, "done");
    } catch {
      /* storage blocked: the hint goes for this leg only */
    }
  }, []);
  return [show, dismiss];
}
