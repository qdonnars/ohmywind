# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""``/how-it-works``: who computes, who advises, who decides.

The landing page's companion, built the same way (see ``routes/landing.py``):
one template, ``static/how-it-works.html``, its words in
``how_it_works_copy``, five languages rendered at import, ``?lang=`` then
``Accept-Language``.

It also offers the OhMyWind skill, a method the reader can give an assistant,
as a file to download. The file is written elsewhere and this package may not
import where (it knows nothing of MCP), so the deployment hands its bytes to
``create_app(skill_zip=...)``. Without them the page leaves the skill out and
``SKILL_PATH`` answers 404.
"""

from __future__ import annotations

import re

from starlette.requests import Request
from starlette.responses import HTMLResponse, PlainTextResponse, Response

from openwind_api.routes import landing
from openwind_api.routes.how_it_works_copy import COPY, SHARED_KEYS

PATH = "/how-it-works"
# Absolute, for hreflang and Open Graph, like the landing's.
PAGE_URL = landing.PUBLIC_URL.rstrip("/") + PATH
SKILL_PATH = "/skill/ohmywind-skipper.zip"

_SKILL_BLOCK = re.compile(r"<!-- skill: .*?<!-- /skill -->\n", re.S)


def render_how_it_works(template: str, lang: str, with_skill: bool) -> str:
    """The page in ``lang``, with or without the skill's download."""
    copy = {**{key: landing.COPY[lang][key] for key in SHARED_KEYS}, **COPY[lang]}
    if not with_skill:
        template = _SKILL_BLOCK.sub("", template)
        copy = {key: value for key, value in copy.items() if not key.startswith("skill_")}
    html = (
        template.replace("{{alternates}}", landing.alternates(PAGE_URL))
        .replace("{{language_switcher}}", landing.language_switcher(lang))
        .replace("{{page_url}}", PAGE_URL)
        .replace("{{skill_path}}", SKILL_PATH)
    )
    return landing.fill_page(html, lang, copy, "how-it-works.html")


landing.check_parity(COPY, "how_it_works_copy")
_TEMPLATE = landing.load_template("how-it-works.html")
# Rendered at import, as the landing is and for the same reason.
PAGES = {
    (lang, with_skill): render_how_it_works(_TEMPLATE, lang, with_skill)
    for lang in landing.LANGUAGES
    for with_skill in (False, True)
}


def how_it_works_route(*, with_skill: bool):
    """Build the page's handler: whether it offers the skill never changes."""

    async def how_it_works(request: Request) -> HTMLResponse:
        lang = landing.pick_language(request)
        return landing.page_response(PAGES[lang, with_skill], lang)

    return how_it_works


def skill_zip_route(skill_zip: bytes | None):
    """Build the download's handler, bound to the deployment's file if any."""

    async def skill_zip_file(request: Request) -> Response:
        if not skill_zip:
            return PlainTextResponse("Not found", status_code=404)
        return Response(
            skill_zip,
            media_type="application/zip",
            headers={
                "Content-Disposition": 'attachment; filename="ohmywind-skipper.zip"',
                # An hour: the file changes with a deployment, under the same
                # name, and the reader should get the new one the same day.
                "Cache-Control": "public, max-age=3600",
            },
        )

    return skill_zip_file
