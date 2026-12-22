# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""What the plan card promises, read in its page: see ``plan_card.html``."""

from __future__ import annotations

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


def test_no_height_of_water() -> None:
    # The heights the engine gives today are wrong in some harbours.
    assert "height_m" not in _CODE
    assert "tide" not in _CODE
