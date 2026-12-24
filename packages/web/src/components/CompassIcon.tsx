// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * The planner's glyph: the pair of dividers of public/compass.png redrawn as
 * strokes, the image having wide margins of its own and vanishing once shrunk
 * into a badge. The view box is cropped to the drawing so it fills whatever
 * box it is given.
 */
export function CompassIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="3 1.6 18 19.4" fill="none" stroke="currentColor" strokeWidth="2.3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="4.6" r="1.9" />
      <path d="M11 6.4 6.3 19.6M13 6.4l4.7 13.2M5 16.5h3.4M15.6 16.5H19" />
    </svg>
  );
}
