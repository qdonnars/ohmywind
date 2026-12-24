// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import "./dotRows.css";

interface DotRow {
  label: string;
  /** Where the filled dot stands, and what is written at the end of the row. */
  value: number;
  text: string;
  /** The hollow dot of what came before. */
  before?: number;
  /** The 95 % interval, a line through the dot. */
  range?: readonly number[];
}

interface DotRowsProps {
  /** Said by a screen reader in place of the drawing. */
  alt: string;
  title: string;
  rows: readonly DotRow[];
  domain: readonly [number, number];
  /** Upright lines through all the rows, named above them. */
  marks?: readonly { at: number; name: string }[];
  /** The names of the hollow and of the filled dot. */
  legend?: { before?: string; value: string };
}

/** A figure of an article: a row for each case, dots on one shared scale. Plain
    boxes rather than a drawing, so that its words keep their size on a phone. */
export function DotRows({ alt, title, rows, domain: [from, to], marks = [], legend }: DotRowsProps) {
  const at = (v: number) => `${(100 * (v - from)) / (to - from)}%`;
  const between = (a: number, b: number) => ({ left: at(Math.min(a, b)), width: `${(100 * Math.abs(b - a)) / (to - from)}%` });
  return (
    <figure className="dots" role="img" aria-label={alt}>
      <figcaption>{title}</figcaption>
      {legend && (
        <p className="dots-legend">
          {legend.before && (
            <span>
              <i className="dots-dot is-before" /> {legend.before}
            </span>
          )}
          <span>
            <i className="dots-dot" /> {legend.value}
          </span>
          {marks.map(({ at: v, name }, i) => (
            <span key={v}>
              <i className={`dots-key is-${i}`} /> {name}
            </span>
          ))}
        </p>
      )}
      {rows.map(({ label, value, text, before, range }) => (
        <div key={label} className="dots-row">
          <span className="dots-label">{label}</span>
          <span className="dots-track">
            {marks.map(({ at: v }, i) => (
              <i key={v} className={`dots-mark is-${i}`} style={{ left: at(v) }} />
            ))}
            {range && <i className="dots-range" style={between(range[0], range[1])} />}
            {before !== undefined && <i className="dots-range is-thin" style={between(before, value)} />}
            {before !== undefined && <i className="dots-dot is-before" style={{ left: at(before) }} />}
            <i className="dots-dot" style={{ left: at(value) }} />
          </span>
          <span className="dots-value">{text}</span>
        </div>
      ))}
    </figure>
  );
}
