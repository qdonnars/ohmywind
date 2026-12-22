# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The card's link opens the site on the comparison it shows.

The contract with the web app: ``wpts`` and ``departure`` name what is chosen,
then ``compare=slots`` with every departure computed, or ``compare=tracks``
with the other routes. The addresses are written twice, by the server
(``render.py``) and by the plan card for what the user picks
(``plan_card.html``): the examples below hold both to the same bytes. The
payload carries one such address, ``compare_url``; each departure keeps the
short link of its own plan.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import datetime
from urllib.parse import parse_qsl, urlsplit

import pytest
from test_server import _BASE_PLAN_ARGS, _SOUTH_OF_THE_ISLAND, _SWEEP_ARGS, StubAdapter, _call

from openwind_mcp_core import build_server
from openwind_mcp_core.plan_card import PLAN_CARD_HTML
from openwind_mcp_core.render import WEB_BASE, Slots, Tracks, build_ohmywind_url

_NODE = shutil.which("node")
_needs_node = pytest.mark.skipif(_NODE is None, reason="needs node")

_NORTH = [{"lat": 48.641, "lon": -2.028}, {"lat": 48.838, "lon": -1.603}]
_SOUTH = [
    {"lat": 48.641, "lon": -2.028},
    {"lat": 48.7, "lon": -1.9},
    {"lat": 48.838, "lon": -1.603},
]
_TEN = "2026-12-23T10:00:00+01:00"
_SEVEN = "2026-12-23T07:00:00+01:00"
_SIX_PM = "2026-12-23T18:00:00+01:00"

# The three examples of the contract, as they are encoded.
_PLAN = (
    f"{WEB_BASE}/plan?wpts=48.641,-2.028;48.838,-1.603"
    "&departure=2026-12-23T10%3A00%3A00%2B01%3A00&archetype=cruiser_30ft"
)
_SLOTS = (
    f"{_PLAN}&compare=slots&from=2026-12-23T07%3A00%3A00%2B01%3A00"
    "&to=2026-12-23T18%3A00%3A00%2B01%3A00&step=1"
)
_TRACKS = (
    f"{_PLAN}&compare=tracks&alt=48.641,-2.028;48.700,-1.900;48.838,-1.603"
    "&names=Par%20le%20nord%7CPar%20le%20sud"
)


def _card(calls: str) -> object:
    """Run the card's own link functions: ``calls`` is a JavaScript expression."""
    source = re.search(r"// <plan-link>(.*?)// </plan-link>", PLAN_CARD_HTML, re.S).group(1)
    state = """
    let SC = null, ROUTES = [], selRoute = 0;
    const multiRoute = () => ROUTES.length > 1;
    const askedPlanUrl = () => "asked";
    """
    script = f"{state}{source}\nconsole.log(JSON.stringify({calls}));"
    done = subprocess.run(
        [_NODE, "--input-type=module", "-e", script], capture_output=True, text=True, check=True
    )
    return json.loads(done.stdout)


def _params(url: str) -> list[tuple[str, str]]:
    return parse_qsl(urlsplit(url).query, keep_blank_values=True)


class TestServer:
    def test_one_route_one_hour_adds_nothing(self) -> None:
        assert build_ohmywind_url(_NORTH, _TEN, "cruiser_30ft") == _PLAN

    def test_several_departures(self) -> None:
        url = build_ohmywind_url(_NORTH, _TEN, "cruiser_30ft", compare=Slots(_SEVEN, _SIX_PM, 1))
        assert url == _SLOTS

    def test_two_routes(self) -> None:
        compare = Tracks("Par le nord", [("Par le sud", _SOUTH)])
        assert build_ohmywind_url(_NORTH, _TEN, "cruiser_30ft", compare=compare) == _TRACKS

    def test_settings_come_before_the_comparison(self) -> None:
        url = build_ohmywind_url(
            _NORTH,
            _TEN,
            "",
            motor_threshold_kn=4,
            motor_speed_kn=5.5,
            efficiency=0.85,
            draught_m=1.4,
            night=False,
            compare=Slots(_SEVEN, _SIX_PM, 3),
        )
        assert _params(url)[1:] == [
            ("departure", _TEN),
            ("archetype", ""),
            ("motor", "4,5.5"),
            ("eff", "0.85"),
            ("draught", "1.4"),
            ("night", "0"),
            ("compare", "slots"),
            ("from", _SEVEN),
            ("to", _SIX_PM),
            ("step", "3"),
        ]

    @pytest.mark.parametrize("draught", [None, 0.0, -1.0, float("nan")])
    def test_an_unknown_draught_adds_nothing(self, draught) -> None:
        assert build_ohmywind_url(_NORTH, _TEN, "cruiser_30ft", draught_m=draught) == _PLAN

    def test_a_name_never_splits_in_two(self) -> None:
        url = Tracks("Nord | Four", [("Sud & large", _SOUTH)]).query()
        assert dict(parse_qsl(url))["names"] == "Nord / Four|Sud & large"

    def test_a_repaired_route_keeps_its_five_decimals(self) -> None:
        repaired = [_NORTH[0], {"lat": 48.70012, "lon": -1.90034, "by_server": True}, _NORTH[1]]
        assert "alt=48.64100,-2.02800;48.70012,-1.90034;" in Tracks("A", [("B", repaired)]).query()


@_needs_node
class TestCard:
    def test_the_three_examples(self) -> None:
        slots = {"slots": {"from": _SEVEN, "to": _SIX_PM, "step": 1}}
        tracks = {
            "tracks": {
                "alts": ["48.641,-2.028;48.700,-1.900;48.838,-1.603"],
                "names": ["Par le nord", "Par le sud"],
            }
        }
        calls = [[_PLAN, None], [_PLAN, slots], [_PLAN, tracks]]
        assert _card(f"{json.dumps(calls)}.map(c=>planLink(...c))") == [_PLAN, _SLOTS, _TRACKS]

    def test_another_comparison_replaces_the_first(self) -> None:
        assert _card(f"planLink({json.dumps(_SLOTS)}, null)") == _PLAN
        assert _card(f"planLink({json.dumps(_TRACKS)}, null)") == _PLAN

    def test_names_are_encoded_as_the_server_does(self) -> None:
        names = ["L'aller (nord) | Four*!", "Île d'Yeu & <b>"]
        arg = {"tracks": {"alts": ["48.641,-2.028;48.838,-1.603"], "names": names}}
        server = _PLAN + Tracks(names[0], [(names[1], _NORTH)]).query()
        assert _card(f"planLink({json.dumps(_PLAN)}, {json.dumps(arg)})") == server


def _routes(out: dict) -> list[dict]:
    """The card's routes, as it reads them from a payload."""
    return [
        {
            "label": x.get("route_label") or x.get("label") or "Variante A",
            "runs": [
                {"url": w["openwind_url"]}
                for w in (x["windows"] if out.get("mode") == "multi_window" else [x])
            ],
        }
        for x in (out, *out.get("alternatives", []))
    ]


def _card_links(out: dict) -> list[list[str]]:
    """What the card's button opens for each departure of each route."""
    return _card(
        f"(SC = {json.dumps({'compare_url': out.get('compare_url')})}, ROUTES = "
        f"{json.dumps(_routes(out))},"
        " ROUTES.map((route, j)=>route.runs.map(r=>(selRoute = j, linkOf(r)))))"
    )


_ALT = {"alternatives": [{"waypoints": _SOUTH_OF_THE_ISLAND, "label": "Par le large"}]}
_ALTS = {"alternatives": [{"waypoints": _SOUTH_OF_THE_ISLAND}, {"waypoints": _SOUTH_OF_THE_ISLAND}]}
_MOTOR = {"motor_threshold_kn": 4, "motor_speed_kn": 5.5}
_LIMITS = {"draught_m": 1.4, "night_ok": False}


async def _plan(args: dict) -> dict:
    return await _call(build_server(adapter=StubAdapter()), "plan_passage", args)


class TestPlanPassage:
    @_needs_node
    @pytest.mark.parametrize(
        "args",
        [
            {**_BASE_PLAN_ARGS, **_ALT, "route_label": "Direct"},
            {**_BASE_PLAN_ARGS, **_ALTS, **_MOTOR},
            _SWEEP_ARGS,
            {**_SWEEP_ARGS, **_LIMITS, "efficiency": 0.85},
            {**_SWEEP_ARGS, **_ALTS},
        ],
        ids=["two routes", "three routes, motor", "hours", "hours, limits", "routes and hours"],
    )
    async def test_the_card_and_the_server_write_the_same_address(self, args) -> None:
        out = await _plan(args)
        assert out["compare_url"] in _card_links(out)[0]

    @_needs_node
    async def test_each_route_names_the_others(self) -> None:
        out = await _plan({**_SWEEP_ARGS, **_ALT, "route_label": "Direct"})
        main, alt = _card_links(out)
        wpts = dict(_params(main[0]))["wpts"]
        for links, names in ((main, "Direct|Par le large"), (alt, "Par le large|Direct")):
            for url in links:
                p = dict(_params(url))
                assert (p["compare"], p["names"]) == ("tracks", names)
                assert "step" not in p
        assert {dict(_params(url))["alt"] for url in alt} == {wpts}

    async def test_each_departure_keeps_its_short_link(self) -> None:
        # The other routes repeated on each of twelve departures weighed up to
        # half as much again in what the assistant reads.
        out = await _plan({**_SWEEP_ARGS, **_ALTS})
        for route in (out, *out["alternatives"]):
            for w in route["windows"]:
                p = dict(_params(w["openwind_url"]))
                assert not {"compare", "alt", "names", "from", "to", "step"} & set(p)
                assert datetime.fromisoformat(p["departure"]) == datetime.fromisoformat(
                    w["departure"]
                )

    async def test_a_sweep_compares_every_departure_in_local_time(self) -> None:
        out = await _plan(
            _SWEEP_ARGS
            | {
                "departure": "2026-05-01T08:00:00+02:00",
                "latest_departure": "2026-05-01T14:00:00+02:00",
            }
        )
        p = dict(_params(out["compare_url"]))
        assert p["departure"].endswith("+02:00")
        assert (p["compare"], p["from"]) == ("slots", "2026-05-01T08:00:00+02:00")
        assert datetime.fromisoformat(p["to"]) == datetime.fromisoformat(
            out["windows"][-1]["departure"]
        )
        assert p["step"] == str(out["sweep"]["interval_hours"])

    async def test_a_target_arrival_keeps_the_whole_range(self) -> None:
        # The answer lists the departures that arrive in time; the site
        # compares every one computed.
        args = _SWEEP_ARGS | {"sweep_interval_hours": 1}
        out = await _plan(args)
        target = await _plan(args | {"target_eta": out["windows"][-1]["arrival"]})
        assert 1 < len(target["windows"]) < len(out["windows"])
        for key in ("from", "to", "step"):
            assert (
                dict(_params(target["compare_url"]))[key] == dict(_params(out["compare_url"]))[key]
            )

    @pytest.mark.parametrize(
        "args",
        [_BASE_PLAN_ARGS, _SWEEP_ARGS | {"latest_departure": _SWEEP_ARGS["departure"]}],
        ids=["one hour", "a sweep of one"],
    )
    async def test_nothing_to_compare_no_address(self, args) -> None:
        assert "compare_url" not in await _plan(args)

    async def test_the_limits_given_travel_with_every_link(self) -> None:
        out = await _plan({**_SWEEP_ARGS, **_LIMITS})
        for url in (out["compare_url"], *(w["openwind_url"] for w in out["windows"])):
            p = dict(_params(url))
            assert (p["draught"], p["night"]) == ("1.4", "0")
