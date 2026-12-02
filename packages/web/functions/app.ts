// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Quentin Donnars

/**
 * Cloudflare Pages Function for GET /app: the store of the visitor's phone,
 * or the site. A 302 and not a 301, so that no browser keeps it if the store
 * links change. The choice is in src/install/appLink.ts.
 */

import { appLinkTarget } from "../src/install/appLink";

export const onRequestGet = ({ request }: { request: Request }): Response =>
  new Response(null, {
    status: 302,
    headers: {
      Location: appLinkTarget(request.headers.get("user-agent") ?? "", request.url),
      "Cache-Control": "no-store",
      Vary: "User-Agent",
    },
  });
