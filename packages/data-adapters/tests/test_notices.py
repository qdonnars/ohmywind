# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The coded warnings: one template per code, rendered once, in French."""

import re

import pytest

from openwind_data.routing.notices import FR_TEMPLATES, GUSTS_SUFFIX, notice
from openwind_data.routing.sea_state import SEA_NAMES, SEA_WARNING_LEVEL

PLACEHOLDER = re.compile(r"\{(\w+)\}")


class TestNotice:
    def test_renders_the_french_sentence_and_keeps_the_values(self) -> None:
        n = notice("passage.light_wind", min_speed_kn="2.6")
        assert n.code == "passage.light_wind"
        assert n.params == {"min_speed_kn": "2.6"}
        assert n.message == "vent faible : vitesse mini 2.6 kn, passage très lent"

    def test_a_code_without_a_template_is_a_bug_not_a_condition(self) -> None:
        with pytest.raises(KeyError):
            notice("passage.something_new", x=1)

    def test_every_template_renders_from_its_own_placeholders(self) -> None:
        # A template whose placeholders and call site disagree would raise
        # only on the sailing that triggers it; render each once here.
        for code, template in FR_TEMPLATES.items():
            names = PLACEHOLDER.findall(template)
            assert names, code
            n = notice(code, **{name: "x" for name in names})
            assert "{" not in n.message, code

    def test_the_wind_and_sea_bands_carry_their_level_in_the_code(self) -> None:
        # The label is a word to translate, so the web keys on the level.
        codes = {c for c in FR_TEMPLATES if not c.endswith(GUSTS_SUFFIX)}
        assert {c for c in codes if c.startswith("complexity.wind.")} == {
            "complexity.wind.3",
            "complexity.wind.4",
            "complexity.wind.5",
        }
        assert {c for c in codes if c.startswith("complexity.sea.")} == {
            "complexity.sea.3",
            "complexity.sea.4",
            "complexity.sea.5",
        }

    def test_gusts_change_the_sentence_and_not_the_code(self) -> None:
        # The code is what a build already in service knows: it must not move.
        calm = notice("complexity.wind.4", tws_range="20", nm="9")
        gusty = notice("complexity.wind.4", tws_range="20", gust_range="27", nm="9")
        assert calm.message == "Vent fort : TWS 20 kn sur 9 nm"
        assert gusty.message == "Vent fort : TWS 20 kn, rafales 27 kn sur 9 nm"
        assert calm.code == gusty.code == "complexity.wind.4"

    def test_every_gusts_template_has_its_plain_twin(self) -> None:
        gusty = [c for c in FR_TEMPLATES if c.endswith(GUSTS_SUFFIX)]
        assert len(gusty) == 3
        for code in gusty:
            plain = FR_TEMPLATES[code.removesuffix(GUSTS_SUFFIX)]
            assert FR_TEMPLATES[code].replace(", rafales {gust_range} kn", "") == plain

    def test_a_sea_warning_opens_with_the_name_the_sea_state_module_gives(self) -> None:
        # One vocabulary: the warning, the leg flag and the rationale name a
        # sea with the words of ``sea_state``, never with their own.
        assert set(SEA_NAMES) == {SEA_WARNING_LEVEL, 4, 5}
        for level, name in SEA_NAMES.items():
            assert FR_TEMPLATES[f"complexity.sea.{level}"].startswith(f"{name} : "), level
