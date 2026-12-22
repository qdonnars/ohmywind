# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""What a human gets for visiting the API's root.

The page itself is ``static/landing.html``, shipped inside this package and
read once at import. It used to be a 230-line string literal in the middle of
the request handlers, where a copy edit and a routing change lived in the same
diff.

It speaks the web app's five languages. The HTML is one template with a
``{{t:<key>}}`` slot per piece of text, the words live in ``landing_copy``,
and every language is rendered at import: a missing key, a stray key or a
leftover slot stops the import instead of reaching a reader. Each request
picks its language from ``?lang=`` first, then ``Accept-Language``, then
English.

It speaks to sailors rather than developers: what the server is for, why
an assistant alone is not enough, who decides. The technical part (server
address, source, self-hosting) is folded at the bottom.

The top of the page plays three example questions over a chart: the question
types itself, the route draws, the answer appears. That is script on top of a
page that works without it: every question is in the markup, the one asked
for is shown and the others are ``hidden``, and the chips are plain links to
``?q=2`` and ``?q=3``. So each language is rendered once per question.

The demo video lives on YouTube; what the page serves itself is the poster
the player hides behind until someone presses play, so that nothing from
YouTube loads on a visit. The poster does not ship here: binary belongs to a
deployment, not to a library, so the deployment points
``Settings.static_dir`` at it. Without it the page still serves, with a
poster that finds nothing and a link to the video that still works, which is
the right degraded state for a redeployment that has not copied it yet.

The site has a second page, ``routes/how_it_works.py``, rendered by the same
functions: what the two share (colours, font, header, footer, the assistants'
buttons, the copy buttons) sits in ``static/shared.*``, ``symbols.html`` and
``assistants.html``, pulled in by ``{{include:<file>}}`` slots.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from importlib import resources
from pathlib import Path

from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse

from openwind_api.routes.landing_copy import COPY, LANGUAGE_NAMES, LINKS

# The address an assistant connects to, filling every ``{{mcp_url}}`` slot:
# Vibe's steps and the developer block, which are the only two places a
# reader needs it.
MCP_URL = "https://mcp.ohmywind.fr/mcp"

# The assistants' official connector directories that list OhMyWind, one
# entry per directory, each filling the ``{{<name>_directory_url}}`` slot of
# the page. The URL lives here and nowhere else in the page: when another
# directory approves the connector, its listing is one line here, one button
# in the page and one ``<name>_cta`` line per language in ``landing_copy``.
DIRECTORY_URLS = {
    "claude": "https://claude.ai/directory/ohmywind",
    "chatgpt": "https://chatgpt.com/plugins/ohmywind",
}

# The languages of the web app, in the order the picker shows them. English
# is the fallback: a Dutch or Portuguese sailor is likelier to read it than
# French, which is the web app's reasoning too.
LANGUAGES = ("en", "fr", "de", "it", "es")
DEFAULT_LANGUAGE = "en"

# Where search engines find each language. Absolute, as hreflang requires,
# and always the public host: the dev Space must not advertise itself as an
# alternate of production. The picker itself uses relative links, so it
# works on every host.
PUBLIC_URL = "https://mcp.ohmywind.fr/"

# The example questions at the top of the page, ``?q=<n>``; the first is the
# default.
QUESTIONS = (1, 2, 3)
DEFAULT_QUESTION = 1

_COPY_SLOT = re.compile(r"\{\{t:([a-z0-9_]+)\}\}")
_INCLUDE_SLOT = re.compile(r"\{\{include:([a-z.]+)\}\}")


def load_template(name: str) -> str:
    """``static/<name>`` with the pieces the pages share pulled in."""
    static = resources.files("openwind_api").joinpath("static")

    def include(match: re.Match[str]) -> str:
        return static.joinpath(match.group(1)).read_text(encoding="utf-8").rstrip("\n")

    return _INCLUDE_SLOT.sub(include, static.joinpath(name).read_text(encoding="utf-8"))


def check_parity(
    copies: Mapping[str, Mapping[str, str]] = COPY, name: str = "landing_copy"
) -> None:
    """Every language carries exactly the English keys, no more, no less."""
    if set(copies) != set(LANGUAGES) or set(LANGUAGE_NAMES) != set(LANGUAGES):
        raise RuntimeError(f"{name} languages differ from LANGUAGES")
    reference = set(copies[DEFAULT_LANGUAGE])
    for lang in LANGUAGES:
        keys = set(copies[lang])
        missing, extra = sorted(reference - keys), sorted(keys - reference)
        if missing or extra:
            raise RuntimeError(
                f"{name}[{lang!r}] is out of step with English: missing {missing}, extra {extra}"
            )


def alternates(url: str = PUBLIC_URL) -> str:
    links = [
        f'  <link rel="alternate" hreflang="{lang}" href="{url}?lang={lang}">' for lang in LANGUAGES
    ]
    links.append(f'  <link rel="alternate" hreflang="x-default" href="{url}">')
    return "\n".join(links)


def language_switcher(current: str, question: int = DEFAULT_QUESTION) -> str:
    """Plain links, so the picker works without script and a shared link
    keeps its language; the current language is not a link. A question other
    than the first carries over to the other language.

    Each entry carries the full name and the two-letter code: the page shows
    the names on a wide screen and the codes on a phone, while a screen
    reader always reads the name.
    """
    items = []
    keep = "" if question == DEFAULT_QUESTION else f"&amp;q={question}"
    for lang in LANGUAGES:
        label = (
            f'<span class="full">{LANGUAGE_NAMES[lang]}</span>'
            f'<span class="code" aria-hidden="true">{lang.upper()}</span>'
        )
        if lang == current:
            items.append(f'<span lang="{lang}" aria-current="true">{label}</span>')
        else:
            items.append(
                f'<a href="?lang={lang}{keep}" hreflang="{lang}" lang="{lang}">{label}</a>'
            )
    return '    <nav class="langs" aria-label="{{t:language_nav}}">' + "".join(items) + "</nav>"


def fill_page(template: str, lang: str, copy: Mapping[str, str], name: str) -> str:
    """``template`` with its language, words and links in, every slot filled.

    Fails at import rather than serving a page with a ``{{...}}`` in it: a
    slot without its entry is a typo, not a degraded state. So does a copy
    key the template never uses, which is a translation for nothing.
    ``name`` is the template's, for the error message.
    """
    used: set[str] = set()

    def fill(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in copy:
            raise RuntimeError(f"{name} has a {{{{t:{key}}}}} slot with no entry in COPY")
        used.add(key)
        return copy[key]

    html = _COPY_SLOT.sub(fill, template.replace("{{lang}}", lang))
    # Only on a full page: a fragment (a test, a new block being tried out)
    # is not expected to use every key.
    if "<html" in template:
        unused = sorted(set(copy) - used)
        if unused:
            raise RuntimeError(f"{name} never uses these copy keys: {unused}")
    for directory, url in DIRECTORY_URLS.items():
        html = html.replace("{{" + directory + "_directory_url}}", url)
    for link, url in LINKS.items():
        html = html.replace("{{url:" + link + "}}", url)
    html = html.replace("{{mcp_url}}", MCP_URL)
    if "{{" in html:
        raise RuntimeError(
            f"{name} has a {{{{...}}}} slot with no entry in DIRECTORY_URLS or LINKS"
        )
    return html


def render_landing(
    template: str, lang: str = DEFAULT_LANGUAGE, question: int = DEFAULT_QUESTION
) -> str:
    """The landing page in ``lang`` showing example ``question``."""
    html = (
        template.replace("{{alternates}}", alternates())
        .replace("{{language_switcher}}", language_switcher(lang, question))
        .replace("{{q}}", str(question))
    )
    # The question shown is the one asked for; the others wait, hidden, for
    # the script (or a click on their chip, which reloads with ``?q=``).
    for n in QUESTIONS:
        html = html.replace(f"{{{{q_hidden:{n}}}}}", "" if n == question else " hidden")
        html = html.replace(
            f"{{{{q_current:{n}}}}}", ' aria-current="true"' if n == question else ""
        )
    return fill_page(html, lang, COPY[lang], "landing.html")


check_parity()
_TEMPLATE = load_template("landing.html")
# Rendered once per language and question at import, so a broken translation
# stops the deployment rather than one reader's page.
PAGES = {
    (lang, question): render_landing(_TEMPLATE, lang, question)
    for lang in LANGUAGES
    for question in QUESTIONS
}
LANDING_PAGES = {lang: PAGES[lang, DEFAULT_QUESTION] for lang in LANGUAGES}
LANDING_HTML = LANDING_PAGES[DEFAULT_LANGUAGE]


def negotiate_language(accept_language: str | None) -> str:
    """The language to serve for an ``Accept-Language`` header.

    Highest quality first, the header's own order breaking ties; a regional
    tag counts for its language (``fr-CA`` is ``fr``), ``q=0`` means "not
    this one", and a malformed entry is skipped rather than failing the page.
    """
    ranked: list[tuple[float, int, str]] = []
    for position, entry in enumerate((accept_language or "").split(",")):
        tag, *params = (part.strip() for part in entry.split(";"))
        quality = 1.0
        for param in params:
            name, _, value = param.partition("=")
            if name.strip().lower() == "q":
                try:
                    quality = float(value)
                except ValueError:
                    quality = 0.0
        base = tag.lower().split("-")[0]
        if 0 < quality <= 1 and base in LANGUAGES:
            ranked.append((-quality, position, base))
    return min(ranked)[2] if ranked else DEFAULT_LANGUAGE


def pick_language(request: Request) -> str:
    """``?lang=xx`` when it names a language we serve, else the header."""
    asked = request.query_params.get("lang", "").lower().split("-")[0]
    if asked in LANGUAGES:
        return asked
    return negotiate_language(request.headers.get("accept-language"))


def pick_question(request: Request) -> int:
    """``?q=2`` or ``?q=3`` when asked for, else the first question."""
    asked = request.query_params.get("q", "")
    return int(asked) if asked in {str(n) for n in QUESTIONS} else DEFAULT_QUESTION


# Connector pickers in chat hosts (Claude, etc.) often scrape the server
# URL's favicon / og:image to badge the connector. Our app responded 404
# on /favicon.ico and the host fell back to HuggingFace branding. Redirect
# every common icon probe to the OhMyWind PNG/SVG hosted on ohmywind.fr.
ICON_REDIRECTS = {
    "/favicon.ico": "https://ohmywind.fr/favicon.svg",
    "/favicon.svg": "https://ohmywind.fr/favicon.svg",
    "/icon-192.png": "https://ohmywind.fr/icon-192.png",
    "/icon-512.png": "https://ohmywind.fr/icon-512.png",
    "/apple-touch-icon.png": "https://ohmywind.fr/icon-maskable-512.png",
    "/apple-touch-icon-precomposed.png": "https://ohmywind.fr/icon-maskable-512.png",
}

# The video poster ships with the deployment rather than coming from
# i.ytimg.com: fetching YouTube's thumbnail would tell Google about every
# visit, which the click-to-load player exists to avoid. The web app's font
# (Inter, latin subset, OFL) ships the same way, since the app's own copy has
# a content hash in its name. A handful of files means an explicit allowlist
# rather than a StaticFiles mount, which keeps the routing table readable and
# makes path traversal impossible by construction. A new poster ships under a
# new name: the old one sits in caches for a week.
STATIC_ASSETS = {
    "video-poster.jpg": "image/jpeg",
    "inter-latin.woff2": "font/woff2",
}


def page_response(html: str, lang: str) -> HTMLResponse:
    """One of the site's pages, in ``lang``, with the headers they share."""
    # ``Vary`` because the same URL answers in five languages: a browser or
    # a cache that honours it keys on the header too. Cloudflare's edge cache
    # does not, which is why the Worker in packages/edge-proxy must never put
    # either page among its CACHEABLE_PATHS.
    return HTMLResponse(
        html,
        headers={"Vary": "Accept-Language", "Content-Language": lang},
    )


async def index(request: Request) -> HTMLResponse:
    lang = pick_language(request)
    return page_response(PAGES[lang, pick_question(request)], lang)


async def icon_redirect(request: Request) -> RedirectResponse:
    target = ICON_REDIRECTS[request.url.path]
    return RedirectResponse(
        target, status_code=302, headers={"Cache-Control": "public, max-age=86400"}
    )


def static_asset_route(static_dir: Path | None):
    """Build the ``/static/{asset}`` handler bound to a deployment directory."""

    async def static_asset(request: Request) -> FileResponse | PlainTextResponse:
        name = request.path_params["asset"]
        media_type = STATIC_ASSETS.get(name)
        if media_type is None or static_dir is None:
            return PlainTextResponse("Not found", status_code=404)
        path = static_dir / name
        if not path.is_file():
            return PlainTextResponse("Not found", status_code=404)
        # A new cut ships under the same name on redeploy and the deployment
        # restarts with it, so a week of edge caching costs nothing but a
        # stale week for anyone who visited mid-deploy.
        return FileResponse(
            path,
            media_type=media_type,
            headers={"Cache-Control": "public, max-age=604800"},
        )

    return static_asset
