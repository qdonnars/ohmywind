# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""``/how-it-works``: five languages in step, and the skill only when there is one."""

from __future__ import annotations

import re
from collections import Counter

import pytest
from starlette.testclient import TestClient

from openwind_api import Settings, create_app
from openwind_api.routes import landing
from openwind_api.routes.how_it_works import (
    _TEMPLATE,
    PAGE_URL,
    PAGES,
    PATH,
    SKILL_PATH,
    render_how_it_works,
)
from openwind_api.routes.how_it_works_copy import COPY, SHARED_KEYS
from openwind_api.routes.landing import DIRECTORY_URLS, LANGUAGES, MCP_URL
from openwind_api.routes.landing_copy import LINKS

# Not a real archive, and it does not have to be: the API serves the bytes it
# is handed and knows nothing of what is in them.
SKILL = b"PK\x03\x04 a skill, as far as this package knows"

BOTH = pytest.mark.parametrize("with_skill", [False, True])
EVERY_LANGUAGE = pytest.mark.parametrize("lang", LANGUAGES)
SAY_KEYS = ("say_1", "say_2", "say_3", "say_4")


@pytest.fixture(scope="module")
def client():
    with TestClient(create_app(Settings())) as client:
        yield client


@pytest.fixture(scope="module")
def client_with_skill():
    with TestClient(create_app(Settings(), skill_zip=SKILL)) as client:
        yield client


def _markup(html: str) -> str:
    return re.sub(r"<(style|script)\b.*?</\1>|<!--.*?-->", " ", html, flags=re.S)


def _text(html: str) -> str:
    return re.sub(r"<[^>]+>", " ", _markup(html))


def _skeleton(html: str) -> list[str]:
    # A quoted English label is a <strong>, which a translation may add; the
    # picker shows its own language as text and the others as links.
    html = re.sub(r'<nav class="langs".*?</nav>', "", html)
    return [t for t in re.findall(r"<(/?[a-z][a-z0-9]*)", html) if t.strip("/") != "strong"]


def _hrefs(html: str) -> Counter[str]:
    links = [h for h in re.findall(r'href="([^"]*)"', html) if not h.startswith("?lang=")]
    return Counter(re.sub(r"\?lang=[a-z]{2}", "?lang=xx", h) for h in links)


# ── Five languages, in step ──────────────────────────────────────────────────


def test_every_language_has_the_english_keys() -> None:
    for lang in LANGUAGES:
        assert set(COPY[lang]) == set(COPY["en"]), lang
        assert all(value.strip() for value in COPY[lang].values()), lang
    # A word taken from the landing page is not also written here.
    assert not set(SHARED_KEYS) & set(COPY["en"])


def test_a_missing_translation_stops_the_import() -> None:
    broken = {**COPY, "de": {k: v for k, v in COPY["de"].items() if k != "say_1"}}
    with pytest.raises(RuntimeError, match=r"how_it_works_copy\['de'\].*missing \['say_1'\]"):
        landing.check_parity(broken, "how_it_works_copy")


def test_a_key_the_page_never_uses_stops_the_import(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(COPY, "en", {**COPY["en"], "orphan": "Nobody reads this"})
    with pytest.raises(RuntimeError, match="orphan"):
        render_how_it_works(_TEMPLATE, "en", True)


@BOTH
@pytest.mark.parametrize("lang", LANGUAGES[1:])
def test_same_structure_and_links_in_every_language(lang: str, with_skill: bool) -> None:
    page, reference = PAGES[lang, with_skill], PAGES["en", with_skill]
    assert _skeleton(page) == _skeleton(reference)
    assert _hrefs(page) == _hrefs(reference)


@BOTH
@EVERY_LANGUAGE
def test_no_em_dash_no_empty_slot_no_tool_name(lang: str, with_skill: bool) -> None:
    page = PAGES[lang, with_skill]
    assert "—" not in page
    assert "{{" not in page
    for jargon in ("plan_passage", "check_passage", "get_tidal_stream", "LLM", "AROME", "SKILL.md"):
        assert jargon not in _text(page), jargon


@EVERY_LANGUAGE
def test_attribute_values_cannot_break_out(lang: str) -> None:
    for key in ("title", "meta_description", "og_description", "back", "steps_label"):
        assert '"' not in COPY[lang][key], key
        assert "<" not in COPY[lang][key], key


@pytest.mark.parametrize(
    ("lang", "familiar"),
    [
        ("fr", r"\b(tu|toi|ton|ta|tes)\b"),
        ("de", r"\b(du|dich|dir|dein|deine|deinen|deinem|deiner)\b"),
        ("es", r"\b(tú|tu|tus|te|ti|contigo)\b"),
    ],
)
def test_the_reader_is_addressed_formally(lang: str, familiar: str) -> None:
    # The lines to copy are said to the assistant, which nobody calls vous.
    text = PAGES[lang, True]
    for key in SAY_KEYS:
        text = text.replace(COPY[lang][key], "")
    assert not re.findall(familiar, _text(text).lower())


# ── What the page holds ──────────────────────────────────────────────────────


@EVERY_LANGUAGE
def test_the_drawing_and_the_list_tell_the_same_steps(lang: str) -> None:
    page, copy = PAGES[lang, False], COPY[lang]
    drawing = page[page.index('<div class="drawing"') : page.index('<ol class="walk"')]
    steps = page[page.index('<ol class="walk"') : page.index("</ol>")]
    for n in range(1, 7):
        assert f"<b>{n}. {copy[f'box_{n}_title']}</b><span>{copy[f'box_{n}']}</span>" in drawing
    shown = re.findall(r'<span class="who">([^<]*)</span><b>([^<]*)</b><p>(.*?)</p>', steps)
    assert [(title, body) for _, title, body in shown] == [
        (copy[f"step_{n}_title"], copy[f"step_{n}"]) for n in range(1, 8)
    ]
    assistant, you = copy["who_assistant"], copy["who_you"]
    order = [assistant, "OhMyWind", assistant, assistant, "OhMyWind", assistant, you]
    assert [who for who, _, _ in shown] == order
    # The drawing is for the eye, the list for a screen reader: never both.
    assert '<div class="drawing" aria-hidden="true">' in page
    assert "<img" not in page


@EVERY_LANGUAGE
def test_every_instruction_has_its_copy_button(lang: str) -> None:
    page, copy = PAGES[lang, False], landing.COPY[lang]
    for n, key in enumerate(SAY_KEYS, 1):
        # Plain text in the page: it can be selected without script.
        assert f'<span id="say-{n}">{COPY[lang][key]}</span>' in page
    buttons = re.findall(r'<button class="copy"[^>]*>[^<]*</button>', page)
    assert [re.search(r'data-copy="([^"]*)"', b).group(1) for b in buttons] == [
        f"say-{n}" for n in range(1, 5)
    ]
    for button in buttons:
        assert f'data-copied="{copy["copied"]}"' in button
        assert f">{copy['copy']}</button>" in button
    # Where "Copied" is said to a screen reader.
    assert '<span class="sr-only" id="copy-status" role="status"></span>' in page


@EVERY_LANGUAGE
def test_the_three_assistants_as_on_the_landing_page(lang: str) -> None:
    page = PAGES[lang, True]
    row = page[page.index('<div class="assistants">') :]
    row = row[: row.index("</div>")]
    assert re.findall(r"</svg>([A-Za-z]+)</a>", row) == ["Claude", "Vibe", "ChatGPT"]
    for url in DIRECTORY_URLS.values():
        assert f'href="{url}"' in row
    assert 'href="#vibe"' in row
    steps = page[page.index('<section id="vibe"') :]
    assert MCP_URL in steps[: steps.index("</section>")]


@EVERY_LANGUAGE
def test_the_way_in_and_the_way_back_keep_the_language(lang: str) -> None:
    page = PAGES[lang, False]
    body = page[page.index("<body>") :]
    # The first link of the page is the way back.
    first = re.search(r"<a [^>]*>", body).group(0)
    assert first == f'<a class="back" href="/?lang={lang}" aria-label="{COPY[lang]["back"]}">'
    assert f'<a href="/?lang={lang}">{COPY[lang]["footer_home"]}</a>' in body
    assert f'href="{LINKS["methodology"]}"' in body

    home = landing.LANDING_PAGES[lang]
    href = f'href="{PATH}?lang={lang}"'
    skipper = home[home.index('<h2 id="skipper">') :]
    assert href in skipper[: skipper.index("</section>")]
    assert href in home[home.index('<footer class="foot">') :]
    assert home.count(href) == 2


@EVERY_LANGUAGE
def test_referenced_like_the_landing_page(lang: str) -> None:
    page = PAGES[lang, False]
    assert PAGE_URL == "https://mcp.ohmywind.fr/how-it-works"
    assert f'<html lang="{lang}">' in page
    for other in LANGUAGES:
        assert f'hreflang="{other}" href="{PAGE_URL}?lang={other}"' in page
    assert f'hreflang="x-default" href="{PAGE_URL}"' in page
    assert f'<meta property="og:url" content="{PAGE_URL}">' in page
    names = r'<(?:meta|link) [^>]*?(?:name|property|rel)="([^"]*)"'
    assert re.findall(names, page) == re.findall(names, landing.LANDING_PAGES[lang])


# ── Served ───────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("query", "header", "expected"),
    [("", None, "en"), ("", "es-ES", "es"), ("?lang=de", "fr", "de"), ("?lang=pt", "it", "it")],
)
def test_the_page_served(client, query: str, header: str | None, expected: str) -> None:
    headers = {"Accept-Language": header} if header is not None else {}
    response = client.get(f"{PATH}{query}", headers=headers)
    assert response.status_code == 200
    assert response.text == PAGES[expected, False]


def test_same_headers_as_the_landing_page(client) -> None:
    def headers(path: str) -> dict[str, str]:
        response = client.get(path, headers={"Accept-Language": "fr"})
        varying = {"content-length", "x-request-id", "date"}
        return {k: v for k, v in response.headers.items() if k not in varying}

    assert headers(PATH) == headers("/")
    assert "frame-ancestors" in headers(PATH)["content-security-policy"]
    assert headers(PATH)["content-language"] == "fr"


# ── The skill ────────────────────────────────────────────────────────────────


def test_without_a_skill_nothing_mentions_it(client) -> None:
    assert client.get(SKILL_PATH).status_code == 404
    for lang in LANGUAGES:
        page = client.get(f"{PATH}?lang={lang}").text
        assert SKILL_PATH not in page
        assert "skill" not in _markup(page).lower()


def test_with_a_skill_the_page_offers_the_file_served(client_with_skill) -> None:
    for lang in LANGUAGES:
        page = client_with_skill.get(f"{PATH}?lang={lang}").text
        assert page == PAGES[lang, True]
        assert page.count(f'href="{SKILL_PATH}" download') == 1
    response = client_with_skill.get(SKILL_PATH)
    assert response.status_code == 200
    assert response.content == SKILL
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["content-disposition"] == 'attachment; filename="ohmywind-skipper.zip"'
    assert response.headers["x-content-type-options"] == "nosniff"


@EVERY_LANGUAGE
def test_the_skill_and_the_connection_stay_apart(lang: str) -> None:
    # The skill does not come with OhMyWind yet, in any assistant. The panel
    # that offers it names none, and the buttons that add OhMyWind are not
    # in it.
    page = PAGES[lang, True]
    panel = page[page.index('id="skill"') : page.index('id="say"')]
    assert 'class="assistant' not in panel
    for name in ("Claude", "ChatGPT", "Vibe"):
        assert name not in panel


def test_a_mounted_mcp_server_does_not_take_the_pages() -> None:
    from starlette.applications import Starlette
    from starlette.responses import PlainTextResponse
    from starlette.routing import Route

    async def everything(request):
        return PlainTextResponse("mcp")

    mcp = Starlette(routes=[Route("/{path:path}", everything)])
    with TestClient(create_app(Settings(), mcp_app=mcp)) as mounted:
        assert mounted.get(f"{PATH}?lang=en").text == PAGES["en", False]
        assert mounted.get(SKILL_PATH).status_code == 404
