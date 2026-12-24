# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""What ``check_passage`` suggests, on the four trips it was designed with."""

from __future__ import annotations

import math
from datetime import datetime, timedelta

import pytest
from openwind_data.currents.tide_facts import TideCurve
from openwind_data.routing.archetypes import get_polar

from openwind_mcp_core.check import End, check_view, cruise_speed_kn, little_tide

DAY = datetime.fromisoformat("2026-12-23T00:00+01:00")
SUNRISE, SUNSET = DAY.replace(hour=8, minute=57), DAY.replace(hour=17, minute=12)


def _curve(low: float, high: float, *, z0: float | None = 0.0) -> TideCurve:
    mean, half = (high + low) / 2, (high - low) / 2
    times = [DAY + timedelta(minutes=10 * i) for i in range(-90, 400)]
    heights = [
        mean + half * math.cos(2 * math.pi * (t - DAY - timedelta(hours=6)) / timedelta(hours=12.4))
        for t in times
    ]
    curve = TideCurve.build(times, heights, source="test", z0_hydro_m=z0)
    assert curve is not None
    return curve


def _check(a: End, b: End, estimate_h: float, **kw):
    return check_view(
        a,
        b,
        **(
            {
                "departure": DAY.replace(hour=7),
                "latest_departure": DAY.replace(hour=18),
                "estimate_h": estimate_h,
                "sunrise": SUNRISE,
                "sunset": SUNSET,
                "asked_at_night": False,
                "draught_m": None,
                "night_ok": None,
            }
            | kw
        ),
    )


BIG_TIDE = End(_curve(1.8, 11.2))


def test_two_harbours_to_look_up_and_two_questions() -> None:
    out = _check(BIG_TIDE, End(_curve(2.1, 12.3)), 5)
    assert out["suggest"] == {
        "look_up_access": ["departure", "arrival"],
        "ask": ["draught_m", "night_ok"],
    }
    assert out["daylight"] == {"sunrise": "08:57", "sunset": "17:12"}
    [morning, evening] = out["departure_end"]["high_waters"]
    assert morning == ["06:00", 11.2] and evening[1] == 11.2
    assert out["departure_end"]["day_max_range_m"] == 9.4
    assert "Search the web" in out["next_step"] and "keel included" in out["next_step"]
    assert "the whole day costs the same" in out["next_step"]
    assert "wrong inside a harbour" in out["tide_notice"]


def test_the_mediterranean_asks_nothing() -> None:
    nothing = End(None, "no_atlas", little_tide=True)
    out = _check(nothing, nothing, 3.3)
    assert out["suggest"] == {"look_up_access": [], "ask": []}
    assert out["departure_end"]["tide"] == {"status": "unknown", "reason": "no_atlas"}
    assert out["next_step"].endswith("call plan_passage now.")
    assert "tide_notice" not in out


def test_a_straight_line_over_land_gives_no_duration() -> None:
    # Le Palais to Port Goulphar straight through Belle-Île: half an hour, for a
    # trip of four. The assistant told it to the user, and computed nothing.
    out = _check(BIG_TIDE, BIG_TIDE, 0.5, land="unknown", asked_at_night=True)
    assert "estimate_h" not in out and "crosses land" in out["estimate_notice"]
    assert "under way" not in out["next_step"]
    assert "waypoints that go round the land" in out["next_step"]
    nothing = End(None, "no_atlas", little_tide=True)
    out = _check(nothing, nothing, 0.5, land="unknown")
    assert out["next_step"].endswith("plan_passage now, with waypoints that go round the land.")


def test_a_way_round_the_land_gives_its_duration_and_says_so() -> None:
    out = _check(BIG_TIDE, BIG_TIDE, 3.1, land="round")
    assert out["estimate_h"] == 3 and "shortest way round" in out["estimate_notice"]


def test_a_small_tide_asks_nothing() -> None:
    small = End(_curve(1.3, 2.9))
    assert _check(small, small, 1.5)["suggest"] == {"look_up_access": [], "ask": []}


def test_one_tidal_end_is_enough_to_ask_for_the_draught() -> None:
    out = _check(End(_curve(1.6, 5.5)), End(None, "no_atlas", little_tide=True), 1.5)
    assert out["suggest"] == {"look_up_access": ["departure"], "ask": ["draught_m"]}


def test_a_height_withheld_on_a_tidal_coast_is_worth_a_look() -> None:
    out = _check(BIG_TIDE, End(None, "no_healthy_cell"), 1)
    assert out["suggest"]["look_up_access"] == ["departure", "arrival"]
    assert out["arrival_end"]["tide"]["reason"] == "no_healthy_cell"


@pytest.mark.parametrize(
    ("place", "lat", "lon", "little"),
    [
        ("Marseille", 43.29, 5.37, True),
        ("Port-Vendres", 42.52, 3.11, True),
        ("Málaga", 36.71, -4.41, True),
        ("Venise", 45.43, 12.34, True),
        ("Le Pirée", 37.94, 23.62, True),
        ("Kiel", 54.35, 10.15, True),
        ("Stockholm", 59.32, 18.07, True),
        ("Gabès", 33.89, 10.12, False),
        ("Cadix", 36.53, -6.29, False),
        ("Arcachon", 44.66, -1.17, False),
        ("Saint-Sébastien", 43.32, -1.99, False),
        ("Cuxhaven", 53.87, 8.71, False),
        ("Esbjerg", 55.47, 8.43, False),
        ("Hambourg", 53.54, 9.97, False),
        ("Oban", 56.41, -5.48, False),
        ("Trondheim", 63.44, 10.4, False),
    ],
)
def test_the_seas_where_a_missing_height_is_no_question(place, lat, lon, little) -> None:
    assert little_tide(lat, lon) is little, place


def test_no_height_on_a_tidal_coast_is_worth_a_look() -> None:
    """The BSH atlases carry the stream alone: the German Bight has no height."""
    out = _check(End(None, "no_atlas"), End(None, "no_atlas"), 1.5)
    assert out["suggest"]["look_up_access"] == ["departure", "arrival"]


def test_what_is_known_is_not_asked_again() -> None:
    out = _check(BIG_TIDE, BIG_TIDE, 5, draught_m=1.4, night_ok=False, access_known=(True, True))
    assert out["suggest"] == {"look_up_access": [], "ask": []}


def test_a_departure_named_at_night_asks_about_the_night() -> None:
    nothing = End(None, "no_atlas", little_tide=True)
    assert _check(nothing, nothing, 1, asked_at_night=True)["suggest"]["ask"] == ["night_ok"]


def test_several_days_name_their_day() -> None:
    out = _check(BIG_TIDE, BIG_TIDE, 5, latest_departure=DAY + timedelta(hours=40))
    assert out["departure_end"]["high_waters"][0][0] == "2026-12-23 06:00"


def test_the_estimate_follows_the_boat() -> None:
    assert 4.0 <= cruise_speed_kn(get_polar("cruiser_30ft"), 0.75) <= 5.0
    assert cruise_speed_kn(get_polar("cruiser_50ft"), 0.75) > 5.0
    assert cruise_speed_kn(None, 0.75) == 4.5
