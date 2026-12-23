# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The facts of each departure, on four real answers of the server frozen on 2026-12-22.

Each ``facts_cases/<name>.case.json`` is an answer of ``plan_passage`` with
what the user said and a ``context`` the server does not produce (the bar of
Arcachon, the stream at the Raz de Sein): those enter as extra facts, to hold
the wording and not to describe a feature. ``<name>.expected.json`` is what
was read and kept.
"""

from __future__ import annotations

import itertools
import json
import math
import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from openwind_data.currents.tide_facts import TideCurve
from openwind_data.routing.geometry import Point

from openwind_mcp_core import server as server_module
from openwind_mcp_core.access import AccessReading, AccessRule, parse_access, read_access
from openwind_mcp_core.facts import (
    Departure,
    Fact,
    Stream,
    card_view,
    facts_of,
    labels_of,
    trip_facts,
)
from openwind_mcp_core.passage_facts import _chop, _nights_at_sea, _strongest_stream
from openwind_mcp_core.server import _model_passage, _told_from_the_boat

CASES = Path(__file__).parent / "facts_cases"
NAMES = (
    "arcachon-passes",
    "camaret-audierne",
    "saint-malo-granville",
    "saint-malo-granville-horaire",
)


def _at(day: datetime, clock: str) -> datetime:
    h, m = re.search(r"(\d\d):(\d\d)", clock).groups()
    return day.replace(hour=int(h) % 24, minute=int(m))


def _curve(windows: list[dict], end: str) -> TideCurve:
    """A sine between the extremes the case quotes at that end."""
    known: dict[datetime, float] = {}
    for w in windows:
        t = datetime.fromisoformat(w["departure" if end == "departure_tide" else "arrival"])
        for side, sign in (("previous", -1), ("next", 1)):
            e = w[end][side]
            when = _at(t, e["time"])
            if (when - t).total_seconds() * sign < 0:
                when += timedelta(days=sign)
            known[when] = e["height_m"]
    points = sorted(known.items())
    times, heights = [], []
    for (t0, h0), (t1, h1) in itertools.pairwise(points):
        t = t0
        while t < t1:
            share = (t - t0) / (t1 - t0)
            times.append(t)
            heights.append(h0 + (h1 - h0) * (1 - math.cos(math.pi * share)) / 2)
            t += timedelta(minutes=5)
    times.append(points[-1][0])
    heights.append(points[-1][1])
    curve = TideCurve.build(times, heights, source="test", z0_hydro_m=0.0)
    assert curve is not None
    return curve


def _reading(rule: AccessRule | None, w: dict, end: str, case: dict) -> AccessReading | None:
    if rule is None:
        return None
    t = datetime.fromisoformat(w["departure" if end == "departure_tide" else "arrival"])
    reading = read_access(
        rule,
        t,
        curve=_curve(case["windows"], end),
        draught_m=case["context"].get("boat", {}).get("draught_m"),
        hours_from=t,
    )
    # The case quotes the height at the hour itself: the sine only times the
    # reopening.
    height = w[end]["height_m"]
    needed = reading.needed_m
    margin = height - needed
    return AccessReading(
        rule,
        "open" if margin >= 0 else "short",
        height_m=height,
        needed_m=needed,
        margin_m=margin,
        over_sill_m=reading.over_sill_m,
        rising=w[end]["trend"] == "rising",
        opens_at=reading.opens_at,
    )


def _raz(context: dict, label: str) -> Fact | None:
    streams = context.get("raz_de_sein_stream_southbound_kn")
    if not streams:
        return None
    at = context["time_at_raz_by_departure"][label]
    h, m = int(at[:2]), int(at[3:5])
    v = streams[f"{h:02d}:00"] * (1 - m / 60) + streams[f"{h + 1:02d}:00"] * m / 60
    fr = f"{abs(v):.1f}".replace(".", ",")
    if v <= -2:
        return Fact("courant", f"Raz de Sein à {at} avec {fr} kt contre")
    how = "à la renverse" if abs(v) < 1 else f"{fr} kt " + ("favorables" if v > 0 else "contre")
    return Fact("courant", f"Raz de Sein à {at}, {how}")


def _bar(case: dict, w: dict, label: str) -> list[Fact]:
    sea = case["context"].get("sea_at_the_bar", {}).get(label)
    if not sea or sea["hs_m"] < 1.5:
        return []
    out = [Fact("barre", "")]
    departure = datetime.fromisoformat(w["departure"])
    for other in case["windows"]:
        for side in ("previous", "next"):
            e = other["departure_tide"][side]
            if e["type"] != "low":
                continue
            low = _at(departure, e["time"])
            if abs((low - departure).total_seconds()) <= 90 * 60:
                text = f"Passage de la barre à basse mer ({low:%H:%M}), le moins d\u2019eau de la journée"
                return [*out, Fact("barre_basse", text)]
    return out


def _load(name: str) -> tuple[dict, list[Departure], dict]:
    case = json.loads((CASES / f"{name}.case.json").read_text())
    context = case["context"]
    harbours = context.get("harbours", [])
    sill = next(
        (
            AccessRule("test", h["name"], sill_m=h["sill_drying_height_m"])
            for h in harbours
            if "sill_drying_height_m" in h
        ),
        None,
    )
    gate = next(
        (
            AccessRule("test", h["name"], min_tide_m=h["gate_opens_above_m"])
            for h in harbours
            if "gate_opens_above_m" in h
        ),
        None,
    )
    margin = timedelta(minutes=35)
    out = []
    for w in case["windows"]:
        departure = datetime.fromisoformat(w["departure"])
        arrival = datetime.fromisoformat(w["arrival"])
        label = f"{departure:%H:%M}"
        sunrise = _at(departure, context["sun"]["sunrise"])
        sunset = _at(departure, context["sun"]["sunset"])
        raz = _raz(context, label)
        out.append(
            Departure(
                key=w["departure"],
                departure=departure,
                arrival=arrival,
                duration_h=w["duration_h"],
                level=w["complexity"]["level"],
                tws_max_kn=w["conditions_summary"]["tws_max_kn"],
                gust_max_kn=context.get("gust_max_kn_by_departure", {}).get(label),
                chop=None
                if raz
                else next((x for x in w["warnings"] if x.startswith("Vent contre")), None),
                departure_access=_reading(sill, w, "departure_tide", case),
                arrival_access=_reading(gate, w, "arrival_tide", case),
                departs_at_night=departure < sunrise - margin,
                arrives_at_night=arrival > sunset + margin,
                sunrise=sunrise,
                sunset=sunset,
                extra=tuple(_bar(case, w, label)) + ((raz,) if raz else ()),
            )
        )
    return case, out, context


@pytest.mark.parametrize("name", NAMES)
def test_the_four_frozen_cases(name: str) -> None:
    case, departures, context = _load(name)
    heights = [x["hs_m"] for x in context.get("sea_at_the_bar", {"": {"hs_m": 0}}).values()]
    low, high = (f"{x:.1f}".replace(".", ",") for x in (min(heights), max(heights)))
    got = trip_facts(
        departures,
        draught_m=context.get("boat", {}).get("draught_m"),
        night_ok=case.get("user", {}).get("night_ok"),
        tidal=max(w["arrival_tide"]["cycle_range_m"] for w in case["windows"]) >= 2,
        common_texts={
            "barre": f"Barre à passer avec {low} à {high} m de houle toute la journée : "
            "elle peut déferler"
        },
    ).payload(labels_of(departures))
    expected = json.loads((CASES / f"{name}.expected.json").read_text())
    assert {"mode": case["mode"], **got} == expected


# ---- the rules of the card ----

DAY = datetime.fromisoformat("2026-12-23T00:00+01:00")


def _departure(hour: int, **kw) -> Departure:
    t = DAY.replace(hour=hour)
    return Departure(
        **(
            {
                "key": t.isoformat(timespec="minutes"),
                "departure": t,
                "arrival": t + timedelta(hours=3),
                "duration_h": 3.0,
                "level": 2,
            }
            | kw
        )
    )


def _over_sill(margin: float | None, *, over: float | None = None, rising=False) -> AccessReading:
    rule = AccessRule("https://www.port.example/acces", "Port", sill_m=2.0)
    height = 3.4 + margin if margin is not None else 2.0 + (over or 0)
    return AccessReading(
        rule,
        "short" if (margin if margin is not None else over) < 0 else "open",
        height_m=height,
        needed_m=None if margin is None else 3.4,
        margin_m=margin,
        over_sill_m=height - 2.0,
        rising=rising,
    )


def _card(departures, **kw):
    draught = kw.pop("draught_m", 1.4)
    night_ok = kw.pop("night_ok", None)
    facts = trip_facts(departures, draught_m=draught, night_ok=night_ok, tidal=True)
    return facts, card_view(
        departures,
        facts,
        warnings={},
        tides={},
        draught_m=draught,
        tidal=True,
    )


@pytest.mark.parametrize(
    ("margin", "word", "tone", "kind"),
    [
        (-1.0, "manque 1 m", "bad", "seuil"),
        (-0.4, "manque 40 cm", "bad", "seuil"),
        (-0.1, "juste", "warn", "seuil"),
        (0.2, "juste", "warn", "marge"),
        (0.41, "40 cm", "warn", "marge"),
    ],
)
def test_the_word_under_the_duration(margin, word, tone, kind) -> None:
    facts, card = _card([_departure(9, departure_access=_over_sill(margin))])
    [entry] = card["by_departure"].values()
    assert (entry["word"]["text"], entry["word"]["tone"]) == (word, tone)
    [[fact]] = facts.by_departure.values()
    assert fact.kind == kind
    # Within the accuracy of the prediction no figure is given.
    assert ("30 cm près" in fact.text) == (word == "juste")


def test_enough_water_says_nothing() -> None:
    facts, card = _card([_departure(9, departure_access=_over_sill(1.5))])
    [entry] = card["by_departure"].values()
    assert entry["word"] is None and entry["banner"] is None
    assert [*facts.by_departure.values()] == [[]]


def test_the_draught_unknown_gives_the_water_over_the_sill() -> None:
    departures = [
        _departure(11, departure_access=_over_sill(None, over=1.8)),
        _departure(12, departure_access=_over_sill(None, over=0.4)),
        _departure(13, departure_access=_over_sill(None, over=-0.2)),
    ]
    facts, card = _card(departures, draught_m=None)
    a, b, c = (card["by_departure"][d.key] for d in departures)
    assert a["word"]["text"] == "1,8 m" and not a["no_marker"]
    assert b["word"]["text"] == "40 cm" and not b["no_marker"]
    assert c["word"]["tone"] == "bad" and c["no_marker"]
    assert facts.not_given == ["draught_m"]
    assert card["context"] == ["tirant d'eau inconnu"]


def test_no_departure_is_set_aside() -> None:
    """Short of water or by night, each one is there with its facts."""
    departures = [
        _departure(h, arrives_at_night=h > 14, departure_access=_over_sill(12.5 - h))
        for h in range(6, 18)
    ]
    facts, card = _card(departures, night_ok=False)
    keys = [d.key for d in departures]
    assert list(facts.by_departure) == list(card["by_departure"]) == keys
    assert set(facts.payload(labels_of(departures))) == {
        "facts_all_departures",
        "facts_by_departure",
        "not_given",
    }


def test_every_fact_of_a_departure_is_given() -> None:
    rough = _departure(
        9,
        level=5,
        gust_max_kn=38.0,
        tws_max_kn=26.0,
        arrives_at_night=True,
        duration_h=11.0,
        departure_access=_over_sill(-1.0),
    )
    facts, _ = _card([rough])
    assert [f.kind for f in facts.by_departure[rough.key]] == [
        "seuil",
        "difficulte",
        "rafales",
        "nuit",
        "vent",
        "duree",
    ]


@pytest.mark.parametrize(
    ("speed", "sets_to", "said"),
    [
        (3.52, 352.0, "Courant contre vous, jusqu'à 3,5 kn, entre 12:48 et 15:13"),
        (3.52, 170.0, "Courant avec vous, jusqu'à 3,5 kn, entre 12:48 et 15:13"),
        (2.0, 275.0, "Courant en travers de votre route, jusqu'à 2,0 kn, entre 12:48 et 15:13"),
        (1.9, 352.0, None),
    ],
)
def test_a_strong_stream_is_told_from_the_course(speed, sets_to, said) -> None:
    """Rounding the Raz de Sein southwards: the wind may be fair and the stream foul."""
    stream = Stream(
        speed, sets_to, 185.0, DAY.replace(hour=12, minute=48), DAY.replace(hour=15, minute=13)
    )
    departure = _departure(9, stream=stream)
    facts, _ = _card([departure])
    texts = [f.text for f in facts.by_departure[departure.key] if f.kind == "courant"]
    assert texts == ([said] if said else [])


def _leg(**kw) -> SimpleNamespace:
    base = {
        "bearing_deg": 180.0,
        "distance_nm": 5.0,
        "sea_flag": "wind_against_current",
        "current_speed_kn": 3.0,
        "current_direction_to_deg": 180.0,
        "current_max_kn": 3.5,
        "current_max_direction_to_deg": 175.0,
    }
    return SimpleNamespace(**(base | kw))


def test_wind_against_a_fair_stream_is_never_told_as_a_foul_one() -> None:
    """The Four, southbound with the ebb into a southerly: broken sea, fair stream."""
    said = _chop(SimpleNamespace(segments=(_leg(), _leg(sea_flag=None))), "Vent contre courant")
    assert said == (
        "Mer hachée probable sur 5 nm, là où le vent rencontre le courant "
        "(courant avec vous, jusqu'à 3,5 kn)"
    )
    assert "contre vous" not in said


def test_the_broken_sea_names_each_side_the_stream_runs_on() -> None:
    turned = _leg(current_max_kn=None, current_max_direction_to_deg=None, bearing_deg=0.0)
    said = _chop(SimpleNamespace(segments=(_leg(), turned)), "Vent contre courant")
    assert said is not None and "(courant avec vous puis contre vous, jusqu'à 3,5 kn)" in said
    assert _chop(SimpleNamespace(segments=(_leg(),)), None) is None


def test_the_difficulty_loses_the_sentence_written_from_the_wind() -> None:
    told = _told_from_the_boat(
        {
            "level": 4,
            "rationale": "vent max 16 kn (soutenu), vent contre courant",
            "warnings": [
                {"code": "complexity.current", "message": "Vent contre courant : ..."},
                {"code": "complexity.sea.3", "message": "Mer formée"},
            ],
        }
    )
    assert told["rationale"] == "vent max 16 kn (soutenu), mer hachée"
    assert [w["code"] for w in told["warnings"]] == ["complexity.sea.3"]


def test_a_stream_that_turns_along_the_leg_keeps_a_side_for_each_figure(monkeypatch) -> None:
    """Camaret to Audierne at 10:00: 1.3 kn foul in the middle, 2.8 kn fair at the peak."""
    leg = {
        "bearing_deg": 200.0,
        "current_speed_kn": 1.3,
        "current_direction_to_deg": 20.0,
        "current_max_kn": 2.8,
        "current_max_direction_to_deg": 200.0,
    }
    calm = leg | {"current_speed_kn": 0.1, "current_max_kn": None}
    envelope = {"passage": {"segments": [leg, calm]}, "complexity": {"rationale": ""}}
    monkeypatch.setattr(server_module, "passage_envelope", lambda report, score: envelope)
    turned, still = _model_passage(None, None)["passage"]["segments"]
    assert (turned["current_side"], turned["current_max_side"]) == ("contre vous", "avec vous")
    assert "current_side" not in still and "current_max_side" not in still


def test_a_stream_read_too_low_says_so_beside_the_figure() -> None:
    """« Jusqu'à 2 kn » alone would mislead where 6 kt are published."""
    low = "courant sous-estimé (barre d'Étel) : le courant publié y atteint 6 kt"
    morning = _departure(9, stream_too_low=low)
    noon = _departure(12, stream_too_low=low)
    facts, _ = _card([morning, noon])
    assert [f.text for f in facts.common] == [low[0].upper() + low[1:]]
    assert facts.by_departure[morning.key] == []
    # True of one departure only, it stays with that one.
    facts, _ = _card([morning, _departure(12)])
    assert not facts.common
    assert [f.kind for f in facts.by_departure[morning.key]] == ["sous_estime"]


def test_the_strongest_stream_of_the_trip_is_read() -> None:
    def leg(hour: int, **kw) -> SimpleNamespace:
        base = {
            "bearing_deg": 180.0,
            "start_time": DAY.replace(hour=hour),
            "end_time": DAY.replace(hour=hour + 1),
            "current_speed_kn": None,
            "current_direction_to_deg": None,
            "current_max_kn": None,
            "current_max_direction_to_deg": None,
        }
        return SimpleNamespace(**(base | kw))

    calm = leg(9, current_speed_kn=0.4, current_direction_to_deg=90.0)
    race = leg(
        10,
        current_speed_kn=1.3,
        current_direction_to_deg=42.0,
        current_max_kn=3.5,
        current_max_direction_to_deg=352.0,
    )
    withheld = leg(11)
    stream = _strongest_stream(SimpleNamespace(segments=(calm, race, withheld)), DAY.tzinfo)
    assert stream is not None
    assert (stream.speed_kn, stream.side, stream.start.hour) == (3.5, "contre vous", 10)
    # No figure where the current is withheld or unknown.
    assert _strongest_stream(SimpleNamespace(segments=(withheld,)), DAY.tzinfo) is None


def test_a_stream_faster_than_the_boat_comes_before_the_weather() -> None:
    stuck = _departure(14, level=5, overpowered="courant plus fort que le bateau : 5.0 kt")
    free = _departure(15)
    facts, card = _card([stuck, free])
    kinds = [f.kind for f in facts.by_departure[stuck.key]]
    assert kinds == ["intenable", "difficulte"]
    assert facts.by_departure[stuck.key][0].text.startswith("Courant plus fort que le bateau")
    # Kept in the list with its facts, and no landmark on it.
    assert card["by_departure"][stuck.key]["no_marker"]
    assert not card["by_departure"][free.key]["no_marker"]


@pytest.mark.parametrize(("night_ok", "aside"), [(False, True), (True, False), (None, False)])
def test_a_night_refused_takes_no_landmark(night_ok, aside) -> None:
    late, day = _departure(15, arrives_at_night=True), _departure(10)
    _, card = _card([day, late], night_ok=night_ok)
    assert card["by_departure"][late.key]["no_marker"] is aside
    assert not card["by_departure"][day.key]["no_marker"]


def test_a_whole_night_at_sea_is_told() -> None:
    """Leaving at 14:00 and landing at 10:48 the next day: both ends in daylight."""
    start, end = Point(49.65, -1.62), Point(50.68, -1.95)

    def nights(leaves: str, lands: str):
        return _nights_at_sea(
            start, end, datetime.fromisoformat(leaves), datetime.fromisoformat(lands)
        )

    [(dusk, dawn)] = nights("2026-12-23T14:00+01:00", "2026-12-24T10:48+01:00")
    assert (dusk.hour, dawn.hour) == (17, 9)
    assert nights("2026-12-23T09:30+01:00", "2026-12-23T16:30+01:00") == ()
    # Landing in the dark is an arrival at night, not a whole night.
    assert nights("2026-12-23T14:00+01:00", "2026-12-23T23:00+01:00") == ()
    assert len(nights("2026-12-23T14:00+01:00", "2026-12-25T10:48+01:00")) == 2

    crossing = _departure(14, nights_at_sea=((dusk, dawn),))
    facts, card = _card([crossing], night_ok=False)
    assert [f.text for f in facts.by_departure[crossing.key]] == [
        f"Nuit entière en mer, de {dusk:%H:%M} à {dawn:%H:%M}"
    ]
    assert card["by_departure"][crossing.key]["no_marker"]
    assert _card([crossing])[0].not_given == ["night_ok"]


def test_a_night_accepted_is_not_compared() -> None:
    night = _departure(20, arrives_at_night=True)
    facts, card = _card([_departure(9), night], night_ok=True)
    assert facts.not_given == []
    assert card["by_departure"][night.key]["word"] is None
    unsaid, card = _card([_departure(9), night])
    assert unsaid.not_given == ["night_ok"]
    assert card["by_departure"][night.key]["word"]["text"] == "nuit"


def test_an_evening_departure_is_told_by_the_sunset() -> None:
    evening = _departure(
        18,
        departs_at_night=True,
        sunrise=DAY.replace(hour=9),
        left_after_sunset=DAY.replace(hour=17, minute=13),
    )
    facts, _ = _card([evening])
    [[fact]] = facts.by_departure.values()
    assert fact.text == "Départ de nuit, soleil couché à 17:13"


def test_an_early_arrival_is_told_by_the_sunrise() -> None:
    d = _departure(
        2,
        arrives_at_night=True,
        sunset=DAY.replace(hour=17, minute=6),
        lands_before_sunrise=DAY.replace(hour=9, minute=8),
    )
    [night] = [f.text for f in _card([d])[0].by_departure[d.key]]
    assert night == "Arrivée de nuit à 05:00, soleil levé à 09:08"


def test_what_is_true_everywhere_is_said_once() -> None:
    facts, _ = _card([_departure(h, level=5, gust_max_kn=38.0) for h in (6, 10, 14)])
    assert not any(facts.by_departure.values())
    assert {f.kind for f in facts.common} == {"difficulte", "rafales"}


def test_a_sweep_over_two_days_names_the_day() -> None:
    departures = [_departure(9), _departure(9, key="b", departure=DAY + timedelta(hours=33))]
    assert list(labels_of(departures).values()) == ["2026-12-23 09:00", "2026-12-24 09:00"]


def test_no_verdict_and_no_long_dash() -> None:
    """Facts only, in the words of the glossary."""
    texts = [
        f.text
        for m in (-1.0, -0.1, 0.2, 0.4)
        for f in _card([_departure(9, departure_access=_over_sill(m))])[0].by_departure.popitem()[1]
    ]
    for text in texts:
        for banned in ("impossible", "conseill", "meilleur", "marge", "pied de pilote", "—"):
            assert banned not in text


# ---- reading a rule ----


def _tide() -> TideCurve:
    """High water 11 m at 06:00 and 18:24, low water 1 m at 12:12."""
    times = [DAY + timedelta(minutes=10 * i) for i in range(-60, 280)]
    heights = [
        6 + 5 * math.cos(2 * math.pi * (t - DAY - timedelta(hours=6)) / timedelta(hours=12.4))
        for t in times
    ]
    curve = TideCurve.build(times, heights, source="test", z0_hydro_m=0.0)
    assert curve is not None
    return curve


def _read(raw: dict, hour: float, draught: float | None = 1.4, curve: TideCurve | None = None):
    rule = parse_access({"source": "user"} | raw, "arrival_access")
    assert rule is not None
    return read_access(
        rule,
        DAY + timedelta(hours=hour),
        curve=curve or _tide(),
        draught_m=draught,
        hours_from=DAY + timedelta(hours=6),
    )


def test_a_sill_adds_the_draught() -> None:
    r = _read({"sill_m": 2.0}, 12.2)
    assert r.status == "short" and r.needed_m == pytest.approx(3.4)
    assert r.margin_m == pytest.approx(-2.4, abs=0.05)
    assert r.opens_at is not None and _tide().height_at(r.opens_at) == pytest.approx(3.4, abs=0.02)


def test_a_published_height_rises_for_a_deeper_boat_and_never_falls() -> None:
    rule = {"min_tide_m": 6.65, "for_draught_m": 1.4}
    assert _read(rule, 9, 1.8).needed_m == pytest.approx(7.05)
    assert _read(rule, 9, 1.0).needed_m == pytest.approx(6.65)
    assert _read(rule, 9, None).needed_m == pytest.approx(6.65)


def test_hours_around_high_water() -> None:
    rule = {"high_water": {"before_min": 150, "after_min": 140}}
    assert _read(rule, 7).status == "open"
    shut = _read(rule, 10)
    assert shut.status == "closed"
    assert abs(shut.opens_at - (DAY + timedelta(hours=15, minutes=54))) <= timedelta(minutes=10)
    # Dahouët's rule is given for 1.50 m: it says nothing of a 1.90 m boat.
    deeper = _read(rule | {"for_draught_m": 1.5}, 7, 1.9)
    assert (deeper.status, deeper.reason) == ("unknown", "deeper_than_rule")


def test_the_opening_at_the_departure_is_on_the_user_s_clock() -> None:
    # The atlases predict in UTC; the opening was once told as "13:50" for 14:50.
    leaves = datetime(2026, 12, 23, 10, tzinfo=timezone(timedelta(hours=1)))
    opens = datetime(2026, 12, 23, 13, 50, tzinfo=UTC)
    shut = AccessReading(AccessRule(source="user", name="Passe sud"), "closed", opens_at=opens)
    d = replace(_departure(10), departure=leaves, departure_access=shut)
    [fact] = [f for f in facts_of(d, night_ok=None) if f.kind == "seuil"]
    assert fact.text == "Passe sud : accès fermé au départ, ouverture vers 14:50"


def test_published_hours_hold_for_their_day_only() -> None:
    rule = {"open": [["03:50", "10:20"], ["16:10", "22:40"]]}
    assert _read(rule, 9).status == "open"
    assert _read(rule, 12).opens_at == DAY + timedelta(hours=16, minutes=10)
    assert _read(rule, 30).reason == "other_day"


def test_a_height_unknown_or_without_chart_datum_is_never_short_of_water() -> None:
    rule = parse_access({"source": "user", "sill_m": 2.0}, "departure_access")
    msl = TideCurve.build(_tide().times, _tide().heights_m, source="x", z0_hydro_m=None)
    for curve, reason in ((None, "no_height"), (msl, "no_chart_datum")):
        r = read_access(rule, DAY, curve=curve, draught_m=1.4, hours_from=DAY)
        assert (r.status, r.reason) == ("unknown", reason)
    facts, card = _card([_departure(9, departure_access=r)])
    assert facts.set_against == set() and facts.not_checked
    assert facts.not_checked[0] in next(iter(card["by_departure"].values()))["alerts"]


@pytest.mark.parametrize(
    "raw",
    [
        {"sill_m": 2.0},
        {"source": " ", "sill_m": 2.0},
        {"source": "user"},
        {"source": "user", "sill_m": 2.0, "min_tide_m": 6.0},
        {"source": "user", "sill_m": float("nan")},
        {"source": "user", "sill_m": 200},
        {"source": "user", "high_water": {"before_min": 150}},
        {"source": "user", "open": [["3h50", "10:20"]]},
        {"source": "user", "open": []},
        "sill 2 m",
    ],
)
def test_an_unclear_rule_is_refused(raw) -> None:
    with pytest.raises(ValueError, match="arrival_access"):
        parse_access(raw, "arrival_access")


def test_the_source_shows_its_site() -> None:
    rule = parse_access(
        {"source": "https://www.manche.fr/wp-content/RE-Herel.pdf", "sill_m": 1}, "x"
    )
    assert rule.source_label == "manche.fr"
    assert parse_access({"source": "règlement 2026", "sill_m": 1}, "x").source_label == (
        "règlement 2026"
    )
