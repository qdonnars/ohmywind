# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The page of the plan card, the MCP Apps UI resource of ``plan_passage``.

It lives in ``plan_card.html``, next to this module and shipped in the wheel
with it. The page uses the official @modelcontextprotocol/ext-apps SDK from
unpkg for the handshake (same pattern as the qr-server, say-server and
threejs-server examples of the ext-apps repository). The ``__NAME__``
placeholders are filled when the resource is served (``plan_widget_resource``
in ``server.py``).

Why the content is rendered inline rather than in a nested iframe on
ohmywind.fr/plan: Claude.ai (as of 2026-05) does not honour the
``frameDomains`` CSP field. The inner iframe is blocked even when the resource
declares ``_meta.ui.csp.frameDomains: ["https://ohmywind.fr"]``: its
``resourceDomains`` are mapped to ``resource-src``, but no matching
``frame-src`` is added. Until the host does, the page draws the data itself
and links to ohmywind.fr for the full app.
"""

from __future__ import annotations

from pathlib import Path

PLAN_CARD_HTML = Path(__file__).with_name("plan_card.html").read_text(encoding="utf-8")
