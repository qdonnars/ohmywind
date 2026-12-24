# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Unit coverage for the views and the shared waypoint parser.

The goldens in ``hf-space/tests`` and ``mcp-core/tests`` already pin what
these produce inside a full response. What they cannot show is the reason a
given rule exists, so the cases that are easy to get wrong on a rewrite live
here: the two waypoint notations reaching the same route, the ``target_eta``
filter returning everything rather than nothing when nothing matches, and the
key order that the sweep table depends on.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from openwind_data.routing.geometry import Point, parse_waypoints
from openwind_data.views import (
    TARGET_ETA_TOLERANCE,
    daylight_view,
    filter_windows_by_target_eta,
    skipped_windows_warning,
    sweep_outcome,
    sweep_view,
    widened_interval_warning,
)

DEPARTURE = datetime(2026, 5, 1, 6, 0, tzinfo=UTC)


class TestParseWaypoints:
    """One parser, two notations, one wording."""

    def test_reads_the_web_client_pair_notation(self) -> None:
        assert parse_waypoints([[43.29, 5.37], [43.0, 6.2]]) == [
            Point(lat=43.29, lon=5.37),
            Point(lat=43.0, lon=6.2),
        ]

    def test_reads_the_mcp_object_notation(self) -> None:
        assert parse_waypoints([{"lat": 43.29, "lon": 5.37}, {"lat": 43.0, "lon": 6.2}]) == [
            Point(lat=43.29, lon=5.37),
            Point(lat=43.0, lon=6.2),
        ]

    def test_the_two_notations_describe_the_same_route(self) -> None:
        # The property that matters: an assistant and the web app planning the
        # same passage must hand the engine the same points.
        assert parse_waypoints([[43.29, 5.37], [43.0, 6.2]]) == parse_waypoints(
            [{"lat": 43.29, "lon": 5.37}, {"lat": 43.0, "lon": 6.2}]
        )

    def test_a_short_pair_is_named_as_a_waypoint_problem(self) -> None:
        # "invalid waypoints:" is the prefix the web client's error mapping
        # keys on; the detail after it comes from the failure itself.
        with pytest.raises(ValueError, match=r"^invalid waypoints: "):
            parse_waypoints([[43.29], [43.0, 6.2]])

    def test_a_missing_key_is_named_as_a_waypoint_problem(self) -> None:
        with pytest.raises(ValueError, match=r"^invalid waypoints: "):
            parse_waypoints([{"lat": 43.29}, {"lat": 43.0, "lon": 6.2}])

    def test_bounds_are_checked_before_returning(self) -> None:
        # Not an "invalid waypoints:" failure: the route parsed, it is simply
        # not on Earth. Letting it through used to produce a "forecast horizon
        # exceeded" from Open-Meteo, which named the wrong problem.
        with pytest.raises(ValueError, match=r"waypoint 1: lat=95.0 out of range"):
            parse_waypoints([[43.29, 5.37], [95.0, 6.2]])

    def test_a_single_waypoint_is_not_a_route(self) -> None:
        with pytest.raises(ValueError, match="at least 2 waypoints required"):
            parse_waypoints([[43.29, 5.37]])


def _window(arrival: datetime) -> dict:
    return {"departure": DEPARTURE.isoformat(), "arrival": arrival.isoformat()}


class TestTargetEtaFilter:
    def test_keeps_the_windows_inside_the_tolerance(self) -> None:
        target = DEPARTURE + timedelta(hours=10)
        windows = [
            _window(target - timedelta(hours=5)),
            _window(target - timedelta(minutes=30)),
            _window(target + timedelta(hours=1)),
            _window(target + timedelta(hours=6)),
        ]
        kept, warning = filter_windows_by_target_eta(windows, target, "T")
        assert kept == windows[1:3]
        assert warning is None

    def test_the_tolerance_is_inclusive_at_its_edge(self) -> None:
        target = DEPARTURE + timedelta(hours=10)
        kept, _ = filter_windows_by_target_eta(
            [_window(target + TARGET_ETA_TOLERANCE)], target, "T"
        )
        assert len(kept) == 1

    def test_nothing_matching_returns_everything_and_says_so(self) -> None:
        # An empty answer would read as "this passage is impossible". The
        # useful reply is "not at that hour, here is what there is".
        target = DEPARTURE + timedelta(days=3)
        windows = [_window(DEPARTURE + timedelta(hours=8))]
        kept, warning = filter_windows_by_target_eta(windows, target, "2026-05-04T06:00:00+00:00")
        assert kept == windows
        assert warning is not None
        assert "2026-05-04T06:00:00+00:00" in warning.message
        assert "toutes les 1 fenêtres retournées" in warning.message
        assert warning.code == "sweep.no_window_near_eta"
        assert warning.params == {"target_eta": "2026-05-04T06:00:00+00:00", "count": 1}

    def test_the_label_is_echoed_verbatim(self) -> None:
        # The user reads back the string they sent, not a normalised rewrite
        # of it, which is what makes a typo visible.
        target = DEPARTURE + timedelta(days=3)
        _, warning = filter_windows_by_target_eta([_window(DEPARTURE)], target, "samedi 18h")
        assert warning is not None
        assert "target_eta=samedi 18h" in warning.message

    def test_an_offset_target_is_compared_in_utc(self) -> None:
        # 08:00+02:00 is 06:00 UTC. Comparing the wall clocks instead would
        # shift every Mediterranean plan by two hours.
        arrival = DEPARTURE + timedelta(hours=8)
        target = arrival.astimezone(timezone(timedelta(hours=2)))
        kept, warning = filter_windows_by_target_eta([_window(arrival)], target, "T")
        assert len(kept) == 1
        assert warning is None

    def test_a_naive_target_is_refused_rather_than_read_locally(self) -> None:
        # Audit Mo5. ``astimezone`` on a naive value silently adopts the
        # server's own offset, so the same request filtered differently on a
        # developer's machine and in the container. The guard sits here, in
        # the shared view, so neither shell can lose it.
        naive = (DEPARTURE + timedelta(hours=8)).replace(tzinfo=None)
        with pytest.raises(ValueError, match="target_eta must be timezone-aware"):
            filter_windows_by_target_eta([_window(DEPARTURE)], naive, "T")


class TestSweepEnvelope:
    def test_counts_the_windows_it_actually_carries(self) -> None:
        envelope = sweep_view(
            earliest=DEPARTURE,
            latest=DEPARTURE + timedelta(hours=5),
            interval_hours=1,
            windows=[_window(DEPARTURE + timedelta(hours=8))],
            meta_notices=[],
        )
        assert envelope["sweep"]["window_count"] == 1

    def test_key_order_is_the_recorded_one(self) -> None:
        # The sweep table renders windows[] in the order it arrives and the
        # goldens compare bytes, so this is a contract, not a style.
        envelope = sweep_view(
            earliest=DEPARTURE,
            latest=DEPARTURE + timedelta(hours=5),
            interval_hours=1,
            windows=[],
            meta_notices=[],
        )
        assert list(envelope) == ["mode", "sweep", "windows", "meta_warnings", "meta_notices"]
        assert list(envelope["sweep"]) == [
            "earliest",
            "latest",
            "interval_hours",
            "window_count",
        ]


def _sweep_of(n_reports: int, n_segments: int = 3) -> list[SimpleNamespace]:
    return [SimpleNamespace(segments=[object()] * n_segments) for _ in range(n_reports)]


class TestSweepOutcome:
    """The one count of skipped departures, for the API and the MCP server."""

    LATEST = DEPARTURE + timedelta(hours=24)

    def test_nothing_to_say_when_every_departure_was_computed(self) -> None:
        assert sweep_outcome(_sweep_of(9), DEPARTURE, self.LATEST, 3) == (3, [])

    def test_the_departures_the_forecast_does_not_reach_are_counted(self) -> None:
        interval_h, notices = sweep_outcome(_sweep_of(6), DEPARTURE, self.LATEST, 3)
        assert interval_h == 3
        assert [(n.code, n.params) for n in notices] == [
            ("sweep.skipped_windows", {"skipped": 3, "kept": 6})
        ]

    def test_a_widened_step_is_not_read_as_skipped_departures(self) -> None:
        # 13 days on 29 legs: the engine runs every other hour.
        latest = DEPARTURE + timedelta(days=13)
        interval_h, notices = sweep_outcome(_sweep_of(157, 29), DEPARTURE, latest, 1)
        assert interval_h == 2
        assert [n.code for n in notices] == ["sweep.widened_interval"]

    def test_no_departure_at_all_is_said_too(self) -> None:
        _, [n] = sweep_outcome([], DEPARTURE, self.LATEST, 3)
        assert n.params == {"skipped": 9, "kept": 0}


class TestMetaWarnings:
    def test_the_widened_interval_names_both_intervals_and_the_cause(self) -> None:
        n = widened_interval_warning(2, 1, 29)
        assert "2 h" in n.message and "1 h" in n.message and "29 tronçons" in n.message
        assert n.code == "sweep.widened_interval"
        assert n.params == {"effective_h": 2, "requested_h": 1, "segments": 29}

    def test_the_skipped_windows_warning_names_both_counts(self) -> None:
        n = skipped_windows_warning(3, 21)
        assert "3 fenêtre(s) ignorée(s)" in n.message
        assert "21 restantes" in n.message
        assert n.code == "sweep.skipped_windows"
        assert n.params == {"skipped": 3, "kept": 21}

    def test_the_envelope_says_each_notice_twice_sentence_and_code(self) -> None:
        # The sentence is what every client has read since the sweep exists;
        # the code is what the web app translates (#411). Same order, one
        # for one.
        envelope = sweep_view(
            earliest=DEPARTURE,
            latest=DEPARTURE + timedelta(hours=5),
            interval_hours=2,
            windows=[],
            meta_notices=[widened_interval_warning(2, 1, 29), skipped_windows_warning(3, 21)],
        )
        assert [n["code"] for n in envelope["meta_notices"]] == [
            "sweep.widened_interval",
            "sweep.skipped_windows",
        ]
        assert envelope["meta_warnings"] == [n["message"] for n in envelope["meta_notices"]]
        assert envelope["meta_notices"][0]["params"] == {
            "effective_h": 2,
            "requested_h": 1,
            "segments": 29,
        }


class TestDaylightView:
    """Sunrise, sunset and night, each end read at its own place and day."""

    CET = timezone(timedelta(hours=1))

    @staticmethod
    def _report(start: Point, end: Point, departure: str, arrival: str) -> SimpleNamespace:
        # In UTC, the way a sweep's report carries its times.
        return SimpleNamespace(
            segments=[SimpleNamespace(start=start, end=end)],
            departure_time=datetime.fromisoformat(departure).astimezone(UTC),
            arrival_time=datetime.fromisoformat(arrival).astimezone(UTC),
        )

    def test_a_departure_by_day_and_an_arrival_at_night(self) -> None:
        report = self._report(
            Point(48.648, -2.012),
            Point(48.838, -1.603),
            "2026-12-23T16:00+01:00",
            "2026-12-23T21:00+01:00",
        )
        assert daylight_view(report, self.CET) == {
            "sun": {
                "departure": {
                    "sunrise": "2026-12-23T08:59:00+01:00",
                    "sunset": "2026-12-23T17:15:00+01:00",
                },
                "arrival": {
                    "sunrise": "2026-12-23T08:58:00+01:00",
                    "sunset": "2026-12-23T17:13:00+01:00",
                },
            },
            "night": {"departure": False, "arrival": True},
        }

    def test_the_day_is_read_on_the_callers_clock(self) -> None:
        # 00:30 on the 24th in France is still the 23rd in UTC.
        report = self._report(
            Point(48.648, -2.012),
            Point(48.838, -1.603),
            "2026-12-24T00:30+01:00",
            "2026-12-24T06:00+01:00",
        )
        view = daylight_view(report, self.CET)
        assert view["sun"]["departure"]["sunrise"].startswith("2026-12-24T08:59")
        assert view["night"] == {"departure": True, "arrival": True}

    def test_no_sun_times_and_still_an_answer_about_the_night(self) -> None:
        tromso = Point(69.65, 18.96)
        for day, night in (("2026-06-21", False), ("2026-12-21", True)):
            report = self._report(tromso, tromso, f"{day}T10:00+01:00", f"{day}T14:00+01:00")
            assert daylight_view(report, self.CET) == {
                "sun": {"departure": None, "arrival": None},
                "night": {"departure": night, "arrival": night},
            }
