# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""What the plan card promises, read in its page: see ``plan_card.html``."""

from __future__ import annotations

import json
import re
import shutil
import subprocess

import pytest

from openwind_mcp_core.plan_card import PLAN_CARD_HTML

_NODE = shutil.which("node")
_SCRIPT = re.search(r'<script type="module">(.*?)</script>', PLAN_CARD_HTML, re.S).group(1)
_CODE = re.sub(r"^\s*//.*$", "", _SCRIPT, flags=re.M)


@pytest.mark.skipif(_NODE is None, reason="needs node")
def test_the_script_parses(tmp_path) -> None:
    # A syntax error leaves "Calcul du plan en cours…" on screen for ever.
    page = tmp_path / "card.mjs"
    page.write_text(_SCRIPT, encoding="utf-8")
    subprocess.run([_NODE, "--check", str(page)], check=True, capture_output=True)


def test_the_card_stays_in_the_conversation() -> None:
    assert 'availableDisplayModes: ["inline"]' in _CODE
    assert "requestDisplayMode" not in _CODE


def test_the_way_out_and_the_way_back() -> None:
    assert "Détail et route dans OhMyWind" in _CODE
    assert 'aria-label="Voir la carte dans OhMyWind"' in _CODE
    # A dismissed confirmation comes back as isError: the address stays at hand.
    assert "app.openLink({ url })" in _CODE
    assert "answer.isError" in _CODE
    assert "app.sendMessage(" in _CODE


def test_the_card_states_facts() -> None:
    page = _CODE + PLAN_CARD_HTML.split("<body>")[1].split("<script")[0]
    assert "—" not in page
    for word in ("impossible", "conseillé", "recommandé", "meilleur"):
        assert word not in page.lower(), word


_ROUTES = [
    {"runs": [{"departure": f"2026-12-23T{h:02d}:00+01:00"} for h in range(7, 19)]},
    {"runs": [{"departure": f"2026-12-23T{h:02d}:00+01:00"} for h in range(7, 19)]},
]
_NOON = {"word": {"icon": None, "text": "manque 1 m", "tone": "bad"}, "no_marker": True}
_FACTS = {
    "context": ["tirant d'eau 1,40 m"],
    "sources": None,
    # The same noon, written in UTC: departures are matched as instants.
    "by_departure": {"2026-12-23T11:00:00+00:00": _NOON},
}


def _with_facts(meta: dict | None) -> list[dict]:
    source = re.search(r"// <plan-facts>(.*?)// </plan-facts>", _SCRIPT, re.S).group(1)
    call = f"withFacts({json.dumps(_ROUTES)}, {json.dumps(meta)})"
    done = subprocess.run(
        [_NODE, "--input-type=module", "-e", f"{source}\nconsole.log(JSON.stringify({call}));"],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


@pytest.mark.skipif(_NODE is None, reason="needs node")
class TestFacts:
    def test_every_departure_shows_and_carries_its_facts(self) -> None:
        main, other = _with_facts({"ohmywind.fr/facts": {"routes": [_FACTS]}})
        assert main["context"] == ["tirant d'eau 1,40 m"]
        noon = 12 - 7
        assert [r["facts"] for r in main["runs"]] == [{}] * noon + [_NOON] + [{}] * 6
        assert len(main["runs"]) == len(other["runs"]) == 12

    @pytest.mark.parametrize(
        "meta",
        [
            None,
            {},
            {"ohmywind.fr/facts": {}},
            {"ohmywind.fr/facts": {"routes": [{"by_departure": {"?": {}}}]}},
        ],
    )
    def test_without_facts_every_departure_shows(self, meta) -> None:
        for route in _with_facts(meta):
            assert len(route["runs"]) == 12
            assert all(r["facts"] == {} for r in route["runs"])


def test_the_height_of_water_is_named_as_such() -> None:
    # The tide is the movement; what is measured is a height of water.
    assert "hauteur d'eau" in _CODE
    # The one exception is the name of the book to check it against.
    assert "marée" not in _CODE.replace("l'annuaire des marées", "")
