// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import rehypeRaw from "rehype-raw";
import rehypeSlug from "rehype-slug";
import "katex/dist/katex.min.css";

import "./methodologie.css";

/** A methodology text, its formulas and its anchors rendered. */
export function MethodologyText({ md }: { md: string }) {
  return (
    <ReactMarkdown
      remarkPlugins={[remarkGfm, remarkMath]}
      rehypePlugins={[
        // Order matters: render math FIRST, otherwise rehype-raw re-parses
        // the tree as plain HTML and strips the `math-display` class — display
        // math then collapses to inline. With rehype-katex first, math is
        // already finished KaTeX HTML by the time rehype-raw runs.
        rehypeKatex,
        rehypeRaw,
        rehypeSlug,
      ]}
    >
      {md}
    </ReactMarkdown>
  );
}
