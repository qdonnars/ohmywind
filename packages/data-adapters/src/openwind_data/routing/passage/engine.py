# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""One segment, one walk, one set of warnings: the engine proper.

`_estimate_with_model` is the whole of it, run forward from a known departure
or backward from a known arrival. The two used to be mirror copies of each
other, 179 identical lines out of 251 and 221, until the 2026-09 audit filed
the drift between them as M1.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache

from openwind_data.adapters.base import (
    GLOBAL_CURRENT_SOURCE,
    ForecastBundle,
    ForecastHorizonError,
    MarineDataAdapter,
    StreamingAdapter,
    StreamPoint,
    StreamReader,
    WindPoint,
)
from openwind_data.currents.confidence import doubtful_gap_at
from openwind_data.currents.narrow_pass import confidence_for_leg, source_confidence
from openwind_data.currents.tidal_gaps import (
    UnderestimatedPass,
    too_weak_passes_along,
    underestimated_pass_along,
    unknown_pass_along,
)
from openwind_data.currents.unknown_zones import UNKNOWN_CURRENT_SOURCE, unknown_zone_along
from openwind_data.routing.archetypes import BoatPolar, get_polar, lookup_polar
from openwind_data.routing.geometry import Point, Segment, normalize_twa
from openwind_data.routing.notices import Notice, notice
from openwind_data.routing.passage.constants import (
    CURRENT_STEP,
    LIGHT_WIND_THRESHOLD_KN,
    MAX_STREAM_STATIONS,
    MAX_WIND_READINGS,
    MIN_BOAT_SPEED_KN,
    STREAM_SPACING_NM,
)
from openwind_data.routing.passage.models import PassageReport, SegmentReport
from openwind_data.routing.passage.physics import (
    _apply_current,
    _apply_motor,
    best_vmg_upwind,
    wave_derate,
)
from openwind_data.routing.passage.sampling import (
    RouteSampling,
    _closest_sea_point,
    _closest_wind_point,
    _current_at,
    _sample_route,
    _weather_between,
)
from openwind_data.routing.sea_state import SeaFlag, as_printed, sea_flag, sea_level


@dataclass(frozen=True, slots=True)
class _Sailing:
    """What the wind alone decides on a segment: the angles and the polar."""

    twa: float
    opt_twa: float
    polar_speed: float
    # Toward the destination: what the tacks make good, when beating.
    effective_polar: float
    # Through the water: the polar at the angle sailed.
    sailed_polar: float


def _sailing(seg: Segment, polar: BoatPolar, wp: WindPoint) -> _Sailing:
    twa = normalize_twa(twd=wp.direction_deg, course=seg.bearing_deg)
    polar_speed = lookup_polar(polar, wp.speed_kn, twa)
    if twa >= 90.0:
        # The best upwind angle is at most 90: off the wind it changes neither
        # the speed nor the angle the sea is met at, and searching for it is
        # the costliest thing a sweep does.
        return _Sailing(twa, twa, polar_speed, polar_speed, polar_speed)
    opt_twa, opt_polar_speed = best_vmg_upwind(polar, wp.speed_kn)
    if twa < opt_twa:
        # Sailor tacks at optimal VMG angle; effective speed toward destination:
        #   v_eff = polar(opt) * cos(opt - twa)
        # At twa=0 reduces to VMG_pure_upwind; at twa->opt transitions smoothly.
        effective_polar = opt_polar_speed * math.cos(math.radians(opt_twa - twa))
        return _Sailing(twa, opt_twa, polar_speed, effective_polar, opt_polar_speed)
    return _Sailing(twa, opt_twa, polar_speed, polar_speed, polar_speed)


@dataclass(frozen=True, slots=True)
class _Reading:
    """The current of one step of the walk."""

    # Hours from the known end of the segment, at the middle of the step.
    hours: float
    # Where it was read, ``None`` at the middle of the segment.
    place: StreamPoint | None
    speed_kn: float | None
    direction_to_deg: float | None


@dataclass(frozen=True, slots=True)
class _Crossing:
    """One segment sailed from its known end, in the wind of ``wind.time``."""

    wind: WindPoint
    sailing: _Sailing
    derate: float
    boat_speed: float
    motor_used: bool
    # Mean speed over ground, ``None`` when no current is known here.
    sog: float | None
    duration: timedelta
    # The strongest current met that the boat could not hold the route
    # against (`physics._apply_current`), ``None`` when it held it throughout.
    overpowered_kn: float | None
    # Every current read on the way, from the known end.
    readings: tuple[_Reading, ...]


@dataclass(frozen=True, slots=True)
class _ReportedCurrent:
    speed_kn: float | None
    direction_to_deg: float | None
    source: str | None
    confidence: str | None
    strongest: _Reading | None = None


# lat1, lon1, lat2, lon2.
_Leg = tuple[float, float, float, float]


class _SegmentWalker:
    """One segment of the walk: sails it from its known end, then reports it.

    Pure but for ``bundle``, which `_sail_segment` replaces when the boat
    crosses the segment outside the hours it holds. What does not depend on
    the instant (whether the current is known here at all) or only on the hour
    of wind (the search for the best upwind angle, the costly part) is worked
    out once.
    """

    def __init__(
        self,
        seg: Segment,
        *,
        bundle: ForecastBundle,
        model: str,
        polar: BoatPolar,
        efficiency: float,
        use_wave_correction: bool,
        places: tuple[StreamPoint, ...] = (),
    ) -> None:
        self.seg = seg
        self.bundle = bundle
        self._model = model
        self._polar = polar
        self._efficiency = efficiency
        self._use_wave_correction = use_wave_correction
        # Where the current is read along the segment, in route order, each at
        # the middle of its equal share. Empty: at the middle of the segment.
        self._places = places
        self._sailings: dict[datetime, _Sailing] = {}
        self._currents: dict[str | None, tuple[bool, str | None, str | None]] = {}

    def _current_standing(self, source: str | None) -> tuple[bool, str | None, str | None]:
        """Return ``(known, source, confidence)`` for a current from ``source`` here."""
        if source not in self._currents:
            start, end = self.seg.start, self.seg.end
            leg = (start.lat, start.lon, end.lat, end.lon)
            # Withheld by the cascade (dead water in a coastal atlas, a zone),
            # or here. Withheld, not zeroed by mistake: the leg runs at boat
            # speed, the report says "unknown", and the notice names the place.
            # A pass its source hardly holds takes the leg when one value stands
            # for the whole of it, else only the water around it (`_current_near`).
            if (
                source == UNKNOWN_CURRENT_SOURCE
                or _blind_places(*leg, source)
                or (not self._places and _weak_places(*leg, source))
            ):
                self._currents[source] = (False, UNKNOWN_CURRENT_SOURCE, None)
            else:
                confidence = confidence_for_leg(start.lat, start.lon, end.lat, end.lon, source)
                self._currents[source] = (True, source, confidence)
        return self._currents[source]

    def current_at(self, when: datetime) -> tuple[float | None, float | None]:
        """The current the boat meets, ``(speed, direction_to)``, or ``None`` twice."""
        speed, to, source = _current_at(self.bundle.sea.points, when)
        return (speed, to) if self._current_standing(source)[0] else (None, None)

    def _current_near(
        self, place: StreamPoint | None, when: datetime
    ) -> tuple[float | None, float | None]:
        """The current at ``place``: its atlas's, or the global model's where none answers."""
        if place is None:
            return self.current_at(when)
        if place.source is None:
            sea = self.bundle.sea if self.bundle.open_sea is None else self.bundle.open_sea
            speed, to, source = _current_at(sea.points, when)
            # A series that comes with the atlases already in it (the web
            # app's) may hold a race a few miles off: nothing to say of here.
            here = source in (GLOBAL_CURRENT_SOURCE, None) and place.known_from(source)
            return (speed, to) if here else (None, None)
        return place.at(when) if place.known_from(place.source) else (None, None)

    def wind_at(self, when: datetime) -> WindPoint:
        """The wind of the hour closest to ``when``.

        Raises:
            ForecastHorizonError: when the bundle carries no wind for the
                model. The primary returned null and either no chain was
                supplied or the chain was exhausted; re-raising here preserves
                the semantics the ``model="auto"`` loop relies on to advance
                to the next candidate.
        """
        wind_series = self.bundle.wind_by_model.get(self._model)
        if wind_series is None or not wind_series.points:
            raise ForecastHorizonError(self._model, when)
        return _closest_wind_point(wind_series.points, when)

    def cross(self, anchor: datetime, halfway: datetime, *, backward: bool) -> _Crossing:
        """Sail the segment from ``anchor``, in the wind and sea of ``halfway``."""
        wp = self.wind_at(halfway)
        sailing = self._sailings.get(wp.time)
        if sailing is None:
            sailing = self._sailings[wp.time] = _sailing(self.seg, self._polar, wp)
        sea = _closest_sea_point(self.bundle.sea.points, halfway)

        # The sea is met at the angle the boat sails, not the angle of the
        # route: tacking up a course 10° off the wind, the boat sails its
        # optimal VMG angle, about 45°, and takes the sea there. Reading the
        # route's angle put a dead-upwind leg in the full head sea.
        derate = 1.0
        if self._use_wave_correction and sea is not None and sea.wave_height_m is not None:
            derate = wave_derate(sea.wave_height_m, max(sailing.twa, sailing.opt_twa))
        sail_speed = max(sailing.effective_polar * self._efficiency * derate, MIN_BOAT_SPEED_KN)
        # Motor kicks in when the user configured a threshold AND the polar
        # estimate falls below it. The check happens on the post-efficiency /
        # post-derate sail speed, the value the user actually sees in the UI,
        # so it is the one the threshold should refer to.
        boat_speed, motor_used = _apply_motor(self._polar, sail_speed)
        # Under engine the boat heads where it wants: no tacks, one speed.
        sailed = boat_speed if motor_used else sailing.sailed_polar * self._efficiency * derate
        hours, sog, overpowered_kn, readings = self._follow_the_current(
            anchor, boat_speed, sailed, backward=backward
        )
        return _Crossing(
            wind=wp,
            sailing=sailing,
            derate=derate,
            boat_speed=boat_speed,
            motor_used=motor_used,
            sog=sog,
            duration=timedelta(hours=hours),
            overpowered_kn=overpowered_kn,
            readings=readings,
        )

    def _follow_the_current(
        self, anchor: datetime, boat_speed: float, sailed: float, *, backward: bool
    ) -> tuple[float, float | None, float | None, tuple[_Reading, ...]]:
        """Follow the current from ``anchor`` until the segment is behind.

        Return the hours it takes, the mean speed over ground (``None`` when
        no current is known on the way), the strongest current the boat
        could not hold the route against (``None`` when it always could) and
        the currents read.

        Each step sails in the current of its middle, so a stream that turns
        while the boat is in it slows it first and helps it after, and one that
        stops it lets it go when it eases. A step ends with its hour, or with
        the share of the segment its place speaks for: a race a mile wide then
        slows the boat for a mile, not for the ten of the segment.
        """
        places: tuple[StreamPoint | None, ...] = self._places or (None,)
        if backward:
            places = places[::-1]
        share = self.seg.distance_nm / len(places)
        reached, left = 0, share
        readings: list[_Reading] = []
        step_h = CURRENT_STEP.total_seconds() / 3600.0
        hours, current_met = 0.0, False
        overpowered_kn: float | None = None
        while True:
            middle_h = hours + min(step_h, left / boat_speed) / 2
            middle = timedelta(hours=middle_h)
            at = anchor - middle if backward else anchor + middle
            place = places[reached]
            cur_kn, cur_to = self._current_near(place, at)
            readings.append(_Reading(middle_h, place, cur_kn, cur_to))
            over_ground = _apply_current(
                boat_speed, self.seg.bearing_deg, cur_kn, cur_to, sailed_speed_kn=sailed
            )
            speed, held = over_ground if over_ground is not None else (boat_speed, True)
            current_met = current_met or over_ground is not None
            if not held and cur_kn is not None:
                overpowered_kn = max(cur_kn, overpowered_kn or 0.0)
            if left > speed * step_h:
                left -= speed * step_h
                hours += step_h
                continue
            total = hours + left / speed
            reached += 1
            if reached == len(places):
                mean = speed if hours == 0.0 else self.seg.distance_nm / total
                return total, mean if current_met else None, overpowered_kn, tuple(readings)
            hours, left = total, share

    def _reported_current(self, crossing: _Crossing, halfway: datetime) -> _ReportedCurrent:
        """What the report says of the current, once the crossing is settled."""
        if not self._places:
            sea = _closest_sea_point(self.bundle.sea.points, halfway)
            cur_kn, cur_to = self.current_at(halfway)
            _, source, confidence = self._current_standing(sea.current_source if sea else None)
            return _ReportedCurrent(cur_kn, cur_to, source, confidence)
        middle_h = crossing.duration.total_seconds() / 7200.0
        middle = min(crossing.readings, key=lambda r: abs(r.hours - middle_h))
        assert middle.place is not None
        open_source = self._open_source(halfway)
        # A documented zone or a pass its source cannot see, anywhere on the
        # segment: its current is not known, whatever the water around it says.
        # A pass its source reads far too weak only speaks for the mile around it:
        # leaving Saint-Malo must not hide the four knots met off Jersey.
        known, source, confidence = self._current_standing(middle.place.source or open_source)
        blind = any(self._blind_at(p, p.source or open_source) for p in self._places)
        here = middle.place.known_from(middle.place.source or open_source)
        if blind or not known or not here:
            return _ReportedCurrent(None, None, UNKNOWN_CURRENT_SOURCE, None)
        if middle.speed_kn is None:
            return _ReportedCurrent(None, None, source, confidence)
        met = [r for r in crossing.readings if r.speed_kn is not None]
        followed = any(p.source is not None for p in self._places)
        return _ReportedCurrent(
            middle.speed_kn,
            middle.direction_to_deg,
            source,
            confidence,
            strongest=max(met, key=lambda r: r.speed_kn or 0.0) if followed else None,
        )

    @staticmethod
    def _blind_at(place: StreamPoint, source: str | None) -> bool:
        """Whether ``source`` cannot see the current at ``place``, weakness apart."""
        if place.source == UNKNOWN_CURRENT_SOURCE or place.known_from(source):
            return False
        here = (place.lat, place.lon, place.lat, place.lon)
        return not _weak_places(*here, source) or bool(_blind_places(*here, source))

    def _open_source(self, halfway: datetime) -> str | None:
        """What the current is where no atlas answers: the global model, or nothing."""
        sea = _closest_sea_point((self.bundle.open_sea or self.bundle.sea).points, halfway)
        return sea.current_source if sea is not None else None

    def _parts(self, halfway: datetime) -> list[tuple[_Leg, str | None]]:
        """The segment cut where its current is read, each part with its source.

        One segment may leave a fine atlas for a coarse one: a pass is held
        against the source read on it, not against the one of the middle.
        """
        a, b = self.seg.start, self.seg.end
        if self._places:
            other = self._open_source(halfway)
            sources = [p.source or other for p in self._places]
        else:
            sea = _closest_sea_point(self.bundle.sea.points, halfway)
            sources = [sea.current_source if sea is not None else None]
        n = len(sources)

        def cut(i: int) -> tuple[float, float]:
            return a.lat + (b.lat - a.lat) * i / n, a.lon + (b.lon - a.lon) * i / n

        return [((*cut(i), *cut(i + 1)), s) for i, s in enumerate(sources)]

    def underestimated(self, reported: SegmentReport) -> tuple[UnderestimatedPass, ...]:
        """The passes this segment crosses with a current known to be too low."""
        if reported.current_source in (None, UNKNOWN_CURRENT_SOURCE):
            return ()
        halfway = reported.start_time + (reported.end_time - reported.start_time) / 2
        found = [_low_pass(*part, s) for part, s in self._parts(halfway) if s]
        return tuple(p for p in found if p is not None)

    def unknown_places(self, reported: SegmentReport) -> dict[str, str]:
        """Where no current is counted on this segment: each place, as the notice says it.

        Empty when all of it is known, and in dead water, which has no name.
        """
        halfway = reported.start_time + (reported.end_time - reported.start_time) / 2
        named: dict[str, str] = {}
        if self._places:
            other = self._open_source(halfway)
            for p in self._places:
                named |= _weak_places(p.lat, p.lon, p.lat, p.lon, p.source or other)
        if reported.current_source != UNKNOWN_CURRENT_SOURCE:
            return named
        for part, source in self._parts(halfway):
            blind = _blind_places(*part, source)
            named |= {k: v for k, v in blind.items() if k not in named}
            if not self._places:
                named |= _weak_places(*part, source)
        a, b = self.seg.start, self.seg.end
        return named or _lost_places(a.lat, a.lon, b.lat, b.lon, by_strength=not self._places)

    def report(self, crossing: _Crossing, start_time: datetime) -> SegmentReport:
        """The segment as reported, once its crossing is settled.

        The current reported is that of the middle of the crossing, like the
        wind and the sea. ``sog_kn`` is the mean over the whole of it.
        """
        seg, wp, sailing = self.seg, crossing.wind, crossing.sailing
        halfway = start_time + crossing.duration / 2
        sea = _closest_sea_point(self.bundle.sea.points, halfway)
        current = self._reported_current(crossing, halfway)
        strongest = current.strongest
        # Always surface Hs and currents so callers see sea state and
        # ground-track corrections, even if wave correction is off.
        hs_m = sea.wave_height_m if sea else None
        tp_s = sea.wave_period_s if sea else None

        def flag(speed_kn: float | None, direction_to_deg: float | None) -> SeaFlag | None:
            return sea_flag(
                twd_deg=wp.direction_deg,
                twa_deg=sailing.twa,
                hs_m=hs_m,
                wave_period_s=tp_s,
                current_speed_kn=speed_kn,
                current_direction_to_deg=direction_to_deg,
            )

        sea_state = flag(current.speed_kn, current.direction_to_deg)
        if strongest is not None and any(
            flag(r.speed_kn, r.direction_to_deg) == "wind_against_current"
            for r in crossing.readings
        ):
            # The race may be a mile of a ten-mile segment: it is where the sea
            # breaks, and the middle of the segment may not be in it.
            sea_state = "wind_against_current"
        return SegmentReport(
            start=seg.start,
            end=seg.end,
            distance_nm=seg.distance_nm,
            bearing_deg=seg.bearing_deg,
            start_time=start_time,
            end_time=start_time + crossing.duration,
            tws_kn=wp.speed_kn,
            twd_deg=wp.direction_deg,
            twa_deg=sailing.twa,
            polar_speed_kn=sailing.polar_speed,
            boat_speed_kn=crossing.boat_speed,
            duration_h=crossing.duration.total_seconds() / 3600.0,
            hs_m=hs_m,
            # Under engine the sea did not slow the boat (the motoring speed is
            # taken as is): the report says so rather than the sail's derate.
            wave_derate_factor=1.0 if crossing.motor_used else crossing.derate,
            current_speed_kn=current.speed_kn,
            current_direction_to_deg=current.direction_to_deg,
            sog_kn=crossing.sog,
            current_source=current.source,
            current_confidence=current.confidence,
            gust_kn=wp.gust_kn,
            wave_period_s=tp_s,
            model_used=self._model,
            motor_used=crossing.motor_used,
            sea_level=sea_level(hs_m),
            sea_flag=sea_state,
            current_max_kn=strongest.speed_kn if strongest is not None else None,
            current_max_direction_to_deg=(
                strongest.direction_to_deg if strongest is not None else None
            ),
        )


async def _sail_segment(
    walker: _SegmentWalker,
    sampling: RouteSampling,
    i: int,
    anchor: datetime,
    *,
    speed_guess_kn: float,
    backward: bool,
) -> _Crossing:
    """Sail segment ``i`` in the conditions of the hours the boat is there.

    ``anchor``, the end already known, is exact: the previous segment is
    settled. From there the current is followed hour by hour, and the wind is
    that of the hour the boat is halfway. That hour depends on the duration,
    which depends on the wind: sail in the wind of a guessed halfway time, and
    again if the crossing leads to another hour. Most segments are sailed once
    or twice, from data in hand.

    Nothing accumulates from one segment to the next, which laying the hours
    out once at a cruising speed did: 3.8 h at the Raz de Sein, a few segments
    into a slow passage.
    """

    def after(duration: timedelta) -> datetime:
        return anchor - duration if backward else anchor + duration

    async def weather_until(end: datetime) -> ForecastBundle:
        first, last = (end, anchor) if backward else (anchor, end)
        return await _weather_between(sampling, i, first, last, walker.bundle)

    duration = timedelta(hours=walker.seg.distance_nm / speed_guess_kn)
    walker.bundle = await weather_until(after(duration))
    for _ in range(MAX_WIND_READINGS):
        crossing = walker.cross(anchor, after(duration / 2), backward=backward)
        duration = crossing.duration
        bundle = await weather_until(after(duration))
        spanned = bundle is walker.bundle
        walker.bundle = bundle
        if spanned and walker.wind_at(after(duration / 2)) is crossing.wind:
            break
    return crossing


def _reading_gap(crossing: _Crossing, start_time: datetime) -> timedelta:
    """How far the wind a segment was sailed in is from the hour it is crossed.

    Zero when it is the closest hour of the forecast. Past the end of a
    model's run, the age of the last wind in hand.
    """
    gap = abs(crossing.wind.time - (start_time + crossing.duration / 2))
    return gap if gap > timedelta(minutes=30) else timedelta(0)


def _stream_places(
    reader: StreamReader | None, seg: Segment, route_nm: float
) -> tuple[StreamPoint, ...]:
    """Where to read the current along ``seg``, empty for "at its middle"."""
    if reader is None or seg.distance_nm <= 0.0:
        return ()
    spacing = max(STREAM_SPACING_NM, route_nm / MAX_STREAM_STATIONS)
    # An odd number: the one in the middle is the middle of the segment.
    count = math.ceil(seg.distance_nm / spacing) | 1
    places = reader.along(
        seg.start.lat,
        seg.start.lon,
        seg.end.lat,
        seg.end.lon,
        count,
    )
    # No atlas on the way: one value for the segment, and nothing to follow.
    return places if any(p.source is not None for p in places) else ()


@lru_cache(maxsize=8192)
def _low_pass(
    lat1: float, lon1: float, lat2: float, lon2: float, source: str
) -> UnderestimatedPass | None:
    """Remembered: a sweep asks the same parts of the same route at every departure."""
    return underestimated_pass_along(lat1, lon1, lat2, lon2, source)


def _with_figure(p: UnderestimatedPass) -> str:
    """The value is gone: the published figure is what is left to count with."""
    return f"{p.zone} {p.max_spring_kt:g} kt"


# The two below answer by name, with what the notice says of each place. Both
# are remembered like `_low_pass`: read them, never write in them.


@lru_cache(maxsize=8192)
def _weak_places(
    lat1: float, lon1: float, lat2: float, lon2: float, source: str | None
) -> dict[str, str]:
    """The passes within 1 km whose current ``source`` holds at less than a quarter."""
    if not source or source == UNKNOWN_CURRENT_SOURCE:
        return {}
    weak = too_weak_passes_along(lat1, lon1, lat2, lon2, source)
    return {p.zone: _with_figure(p) for p in weak}


@lru_cache(maxsize=8192)
def _blind_places(
    lat1: float, lon1: float, lat2: float, lon2: float, source: str | None
) -> dict[str, str]:
    """The place that makes the current of ``source`` unknown over this whole leg.

    Two cases, one answer. A documented zone the leg touches
    (``unknown_zones.geojson``: the Rance above its tidal power plant), or
    a known pass within 3 km of the leg that the leg's source cannot see (a
    fine atlas the builder measured blind there, or any coarse source, since
    the passes on file are those no fine source serves). Either way the
    value on file is not the current a boat meets, and an ETA built on it
    is wrong with a confidence tag on top. Better to say so and leave it out.
    """
    zone = unknown_zone_along(lat1, lon1, lat2, lon2)
    if zone is not None and "current" in zone.fields:
        return {zone.name: zone.name}
    if source == UNKNOWN_CURRENT_SOURCE:
        return {}
    blind = unknown_pass_along(
        lat1, lon1, lat2, lon2, source, fine=source_confidence(source) == "high"
    )
    return {} if blind is None else {blind.zone: blind.zone}


def _lost_places(
    lat1: float, lon1: float, lat2: float, lon2: float, *, by_strength: bool
) -> dict[str, str]:
    """The place behind a current withheld upstream, its source label gone with it.

    ``by_strength``: a pass some source reads far too weak may be the reason.
    Where the atlases were read along the leg it is not, it would have been
    found on their labels: what is left there is dead water.
    """
    weak = too_weak_passes_along(lat1, lon1, lat2, lon2, None) if by_strength else ()
    if weak:
        return {p.zone: _with_figure(p) for p in weak}
    blind = unknown_pass_along(lat1, lon1, lat2, lon2, None, fine=False)
    return {} if blind is None else {blind.zone: blind.zone}


# How many zone names the notice quotes before "…": the sentence is read
# on a phone, and three names already say "this whole coast".
_TIDAL_GAP_NAMES_MAX = 3


def _named(zones: list[str]) -> str:
    return ", ".join(zones[:_TIDAL_GAP_NAMES_MAX]) + (
        "…" if len(zones) > _TIDAL_GAP_NAMES_MAX else ""
    )


def _tidal_gap_warnings(
    segments: list[SegmentReport],
    withheld: list[dict[str, str]],
    low: Iterable[UnderestimatedPass] = (),
) -> list[Notice]:
    """The notices for legs whose current is unknown, or from a source blind to a strong tide.

    A leg whose current was withheld (``current_source == "unknown"``) raises ``currents.unknown``: the ETA runs
    without current there, and the sailor must hear where. Any other leg
    "without a fine source" (``current_confidence`` not ``"high"``: the
    global 8 km model, a 2 km atlas, no current at all) falls to
    ``currents.tidal_gap`` where it sits in a zone the exploration flagged
    (a known race within 15 km, or more than 1.5 kt reconstructed with no
    fine atlas): the value is kept, but it is probably too weak. Not where the
    source was compared with the real current there and is good, or not under it.

    ``withheld`` goes with ``segments``: the places that took each leg's current
    away (``_SegmentWalker.unknown_places``). ``low`` are the passes crossed with a current measured well under the
    published one: ``currents.underestimated`` quotes the published figure.
    A place is named once per passage, by the most precise of the three.
    """
    # Unknown first, over the whole route: the approach legs of a pass come
    # before the leg that crosses it, and a place already named "unknown"
    # must not be named again as "probably too weak".
    unknown: dict[str, str] = {}
    for places in withheld:
        for name, said in places.items():
            # With its figure if any leg has one.
            if unknown.get(name, name) == name:
                unknown[name] = said
    # Legs the cascade withheld with no named zone or pass behind them: dead
    # water in a coastal atlas (a river beyond the model, a basin).
    dead_water = sum(
        seg.current_source == UNKNOWN_CURRENT_SOURCE and not places
        for seg, places in zip(segments, withheld, strict=True)
    )
    springs = {p.zone: p.max_spring_kt for p in low if p.zone not in unknown}
    zones: dict[str, str] = {}
    for seg in segments:
        if seg.current_source == UNKNOWN_CURRENT_SOURCE or seg.current_confidence == "high":
            continue
        lat = (seg.start.lat + seg.end.lat) / 2
        lon = (seg.start.lon + seg.end.lon) / 2
        gap = doubtful_gap_at(lat, lon, seg.current_source)
        if gap is not None and gap.zone not in (*zones, *unknown, *springs):
            # The published current goes with the name: the values served are
            # too weak there, and the sailor needs the figure to count with.
            zones[gap.zone] = (
                gap.zone if gap.max_spring_kt is None else f"{gap.zone} {gap.max_spring_kt:g} kt"
            )
    out: list[Notice] = []
    if unknown:
        out.append(
            notice("currents.unknown", zones=_named(list(unknown.values())), count=len(unknown))
        )
    if dead_water:
        out.append(notice("currents.unknown_water", count=dead_water))
    if springs:
        weakest, strongest = f"{min(springs.values()):g}", f"{max(springs.values()):g}"
        out.append(
            notice(
                "currents.underestimated",
                zones=_named(list(springs)),
                spring_range=weakest if weakest == strongest else f"{weakest}-{strongest}",
                count=len(springs),
            )
        )
    if zones:
        out.append(
            notice("currents.tidal_gap", zones=_named(list(zones.values())), count=len(zones))
        )
    return out


def _overpowered_warnings(met: list[tuple[SegmentReport, float]]) -> list[Notice]:
    """The notice for the legs where the current was stronger than the boat.

    A fact about the hour, not a verdict on the passage: the drawn route cannot
    be held while that current lasts, and the time spent in it is the floor's
    speed, not a boat's. ``met`` pairs each leg concerned with the current.
    """
    if not met:
        return []

    def spread(values: list[float]) -> str:
        low, high = as_printed(min(values), 1), as_printed(max(values), 1)
        return f"{low:.1f}" if low == high else f"{low:.1f}-{high:.1f}"

    return [
        notice(
            "currents.overpowered",
            current_range=spread([current for _, current in met]),
            speed_range=spread([s.boat_speed_kn for s, _ in met]),
            nm=f"{sum(s.distance_nm for s, _ in met):.0f}",
        )
    ]


def _collect_warnings(
    sampling: RouteSampling,
    *,
    requested_length_nm: float,
    min_boat_speed_kn: float,
    model: str,
) -> tuple[list[Notice], str]:
    """Return the route-level warnings and the model to report.

    Three sources, in the order they are appended to the report: the sampling
    cap, the light-wind stall, and the per-segment model fallback.

    The fallback has two outcomes. When every segment ended up on the *same*
    alternative model, it is promoted to ``report.model`` with no warning:
    that is one coherent label for the whole route, and it matches what the
    outer AUTO loop did before the per-segment fallback existed. When the
    route is split across models, the primary stays the reported one and a
    warning names how many points fell through and to what.
    """
    warnings: list[Notice] = []
    if sampling.capped_route_nm is not None:
        warnings.append(
            notice(
                "passage.long_route",
                route_nm=f"{sampling.capped_route_nm:.0f}",
                points=len(sampling.segments),
                spacing_nm=f"{sampling.effective_length_nm:.0f}",
                requested_nm=f"{requested_length_nm:.0f}",
            )
        )
    if min_boat_speed_kn < LIGHT_WIND_THRESHOLD_KN:
        warnings.append(notice("passage.light_wind", min_speed_kn=f"{min_boat_speed_kn:.1f}"))

    seg_models = sampling.models
    used_distinct: list[str] = []
    for m in seg_models:
        if m not in used_distinct:
            used_distinct.append(m)
    resolved_model = model
    if used_distinct and used_distinct != [model]:
        if len(used_distinct) == 1 and used_distinct[0] != model:
            resolved_model = used_distinct[0]
        else:
            fallback_count = sum(1 for m in seg_models if m != model)
            others = [m for m in used_distinct if m != model]
            warnings.append(
                notice(
                    "passage.model_fallback",
                    model=model,
                    fallback_count=fallback_count,
                    total=len(seg_models),
                    others=", ".join(others),
                )
            )
    return warnings, resolved_model


async def _estimate_with_model(
    waypoints: list[Point],
    anchor_time: datetime,
    boat_archetype: str,
    *,
    efficiency: float,
    segment_length_nm: float,
    adapter: MarineDataAdapter | None,
    model: str,
    heuristic_speed_kn: float | None,
    use_wave_correction: bool,
    polar_override: BoatPolar | None,
    model_chain: tuple[str, ...] | None,
    backward: bool,
) -> PassageReport:
    """The one passage engine, run in either direction.

    ``anchor_time`` is the departure when ``backward`` is false and the target
    arrival when it is true. Sampling, per-segment physics and warnings are
    the same code either way (see `_sample_route`, `_sail_segment`,
    `_collect_warnings`); what differs is which end of the passage is known,
    and therefore which way the walk chains segment times together. Forward,
    each segment starts where the previous one ended, from the departure.
    Backward, each segment ends where the next one started, from the arrival,
    so ``report.arrival_time == target_arrival`` exactly by construction. Each
    segment settles its own hour before the next one starts, so its conditions
    are those of the moment it is crossed.
    """
    polar = polar_override if polar_override is not None else get_polar(boat_archetype)
    anchor_utc = anchor_time.astimezone(UTC)
    sampling = await _sample_route(
        waypoints,
        anchor_utc,
        polar,
        efficiency=efficiency,
        segment_length_nm=segment_length_nm,
        adapter=adapter,
        model=model,
        heuristic_speed_kn=heuristic_speed_kn,
        model_chain=model_chain,
        backward=backward,
    )

    # The walk. Forward it runs in route order anchored at the departure,
    # backward in reverse order anchored at the arrival; either way each
    # segment's free end becomes the next anchor, so the chain of times is
    # exact rather than a sum of rounded hours.
    order = list(range(len(sampling.segments)))
    if backward:
        order.reverse()
    walked: list[SegmentReport] = []
    anchor = anchor_utc
    speed_guess_kn = sampling.layout_speed_kn
    max_gap = timedelta(0)
    overpowered: list[tuple[SegmentReport, float]] = []
    low: list[tuple[UnderestimatedPass, ...]] = []
    withheld: list[dict[str, str]] = []
    reader = sampling.adapter.streams() if isinstance(sampling.adapter, StreamingAdapter) else None
    route_nm = sum(s.distance_nm for s in sampling.segments)
    for i in order:
        walker = _SegmentWalker(
            sampling.segments[i],
            places=_stream_places(reader, sampling.segments[i], route_nm),
            bundle=sampling.bundles[i],
            model=sampling.models[i],
            polar=polar,
            efficiency=efficiency,
            use_wave_correction=use_wave_correction,
        )
        crossing = await _sail_segment(
            walker, sampling, i, anchor, speed_guess_kn=speed_guess_kn, backward=backward
        )
        start_time = anchor - crossing.duration if backward else anchor
        seg_report = walker.report(crossing, start_time)
        walked.append(seg_report)
        low.append(walker.underestimated(seg_report))
        withheld.append(walker.unknown_places(seg_report))
        if crossing.overpowered_kn is not None:
            overpowered.append((seg_report, crossing.overpowered_kn))
        max_gap = max(max_gap, _reading_gap(crossing, start_time))
        speed_guess_kn = crossing.sog if crossing.sog is not None else crossing.boat_speed
        anchor = seg_report.start_time if backward else seg_report.end_time
    reports = list(reversed(walked)) if backward else walked

    # "Light wind" is about the wind: measured on the speed the wind alone
    # gives, before the sea's derate. Read on the derated speed, a head sea
    # in 30 kn made the boat slow enough to be told the wind was light.
    min_boat_speed = min(
        (r.boat_speed_kn / r.wave_derate_factor for r in reports), default=float("inf")
    )
    warnings, resolved_model = _collect_warnings(
        sampling,
        requested_length_nm=segment_length_nm,
        min_boat_speed_kn=min_boat_speed,
        model=model,
    )
    warnings.extend(_overpowered_warnings(overpowered))
    # Named in the order they are met.
    if backward:
        low.reverse()
        withheld.reverse()
    warnings.extend(_tidal_gap_warnings(reports, withheld, [p for passes in low for p in passes]))

    departure = anchor if backward else anchor_utc
    arrival = anchor_utc if backward else anchor
    return PassageReport(
        archetype=boat_archetype,
        departure_time=departure,
        arrival_time=arrival,
        duration_h=(arrival - departure).total_seconds() / 3600.0,
        distance_nm=sum(s.distance_nm for s in sampling.segments),
        efficiency=efficiency,
        model=resolved_model,
        segments=tuple(reports),
        warnings=tuple(w.message for w in warnings),
        max_sampling_drift_h=round(max_gap.total_seconds() / 3600.0, 2),
        notices=tuple(warnings),
    )
