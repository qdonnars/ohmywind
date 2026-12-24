# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""States what is true of each departure, and leaves the choice to the reader.

A small model handed twelve windows of raw figures picks the shortest one and
misses that the harbour has no water at that hour. This module turns the
figures into sentences: water missing, a gate closed and the wait, gusts, night.

Facts, never a verdict: no score, no ranking, no departure left out. The
assistant picks the hours it computes and the ones it talks about.

The sentences are French like the engine's own warnings (``notices.py``); the
model says them in the user's language. Pure: no I/O, no clock.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Any

from .access import AccessReading, AccessRule

# Gale force 8 starts at 34 kn. A default to refine by boat size later.
GUST_KN = 34.0
# "Vent fort" starts at 20 kn as displayed, so at 19.5.
STRONG_WIND_KN = 19.5
UNDER_KEEL_M = 1.0
# Water over the sill worth saying when the draught is unknown: no cruiser
# needs more than this to pass, most need less.
OVER_SILL_M = 2.0
LONG_PASSAGE_H = 10.0
# Half the speed of a small cruiser: from there the hour at a pass changes the trip.
STREAM_KN = 2.0
# Range of the day from which the tide decides whether a harbour is open.
TIDAL_RANGE_M = 2.0
_UNKNOWN = {
    "no_height": "hauteur d'eau inconnue à cet endroit",
    "no_chart_datum": "hauteur d'eau sans zéro des cartes à cet endroit",
    "deeper_than_rule": "règle donnée pour un tirant d'eau plus faible que celui du bateau",
    "other_day": "horaires donnés pour un autre jour",
}


@dataclass(frozen=True, slots=True)
class Fact:
    kind: str
    text: str
    # The card's one word under the duration: icon, text, tone.
    word: tuple[str | None, str, str] | None = None


def stream_side(sets_to_deg: float, bearing_deg: float) -> str:
    """Seen from the boat's course, never from the wind.

    In words that name the boat: "portant" and "de travers" are also points of
    sail, and an assistant that read them beside "vent contre courant" told the
    sailor of a foul stream where it was fair.
    """
    off = abs((sets_to_deg - bearing_deg + 180) % 360 - 180)
    if off <= 45:
        return "avec vous"
    return "contre vous" if off >= 135 else "en travers de votre route"


@dataclass(frozen=True, slots=True)
class Stream:
    """The strongest current met on the way, and the leg it is met on."""

    speed_kn: float
    sets_to_deg: float  # true
    bearing_deg: float  # of the leg, true
    start: datetime
    end: datetime

    @property
    def side(self) -> str:
        return stream_side(self.sets_to_deg, self.bearing_deg)


@dataclass(frozen=True, slots=True)
class Departure:
    """What is read of one computed departure."""

    key: str  # the window's own ``departure`` string
    departure: datetime  # in the user's offset
    arrival: datetime
    duration_h: float
    level: int
    tws_max_kn: float | None = None
    gust_max_kn: float | None = None
    # The sea a wind against the current raises, told from the boat like ``stream``.
    chop: str | None = None
    stream: Stream | None = None
    # The engine's own sentence, when the stream is faster than the boat.
    overpowered: str | None = None
    # The engine's own sentences, where the stream it read is too low or unknown:
    # ``stream`` then says less than what the boat will meet.
    stream_too_low: str | None = None
    stream_unknown: str | None = None
    departure_access: AccessReading | None = None
    arrival_access: AccessReading | None = None
    departs_at_night: bool = False
    arrives_at_night: bool = False
    sunrise: datetime | None = None  # at the departure
    sunset: datetime | None = None  # at the arrival
    # Nights spent whole at sea: sunset, then sunrise. A trip that leaves and
    # lands by day can hold one.
    nights_at_sea: tuple[tuple[datetime, datetime], ...] = ()
    # Sunset at the departure, for one that leaves in the evening.
    left_after_sunset: datetime | None = None
    # Sunrise at the arrival, for one that lands before it.
    lands_before_sunrise: datetime | None = None
    extra: tuple[Fact, ...] = ()


@dataclass(frozen=True, slots=True)
class TripFacts:
    common: list[Fact]
    by_departure: dict[str, list[Fact]]
    not_given: list[str]
    not_checked: list[str]
    # Departures that go against what the user said or the boat can do: no water
    # to leave, a night refused, a stream faster than the boat. They keep their
    # place and their facts; the card puts no landmark there and opens elsewhere.
    set_against: set[str] = field(default_factory=set)

    def payload(self, labels: Mapping[str, str]) -> dict[str, Any]:
        """The keys the model reads, departures named by ``labels``."""

        def view(facts: list[Fact]) -> list[str]:
            return [f.text for f in facts]

        return {
            "facts_all_departures": view(self.common),
            "facts_by_departure": {labels[k]: view(v) for k, v in self.by_departure.items()},
            "not_given": self.not_given,
            **({"not_checked": self.not_checked} if self.not_checked else {}),
        }


def labels_of(departures: Sequence[Departure]) -> dict[str, str]:
    """``09:00`` within one day, ``2026-12-24 09:00`` once the sweep spans several."""
    one_day = len({d.departure.date() for d in departures}) <= 1
    fmt = "%H:%M" if one_day else "%Y-%m-%d %H:%M"
    return {d.key: d.departure.strftime(fmt) for d in departures}


# ---- wording ----


def metres(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")


def short_metres(x: float) -> str:
    """``1 m``, ``1,5 m``, and under a metre ``40 cm``, the way it is said aloud."""
    if x < 0.95:
        return f"{max(10, round(x * 10) * 10)} cm"
    return f"{metres(x).removesuffix(',0')} m"


def clock(t: datetime) -> str:
    return t.strftime("%H:%M")


def _to_five(t: datetime) -> datetime:
    seconds = round((t - t.replace(hour=0, minute=0, second=0, microsecond=0)).total_seconds())
    return t.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(
        minutes=5 * round(seconds / 300)
    )


def _wait(minutes: float, *, short: bool = False) -> str:
    m = max(5, int(round(minutes / 5) * 5))
    if m < 60:
        return f"{m} min"
    if short and m % 60 == 0:
        return f"{m // 60} h"
    return f"{m // 60} h {m % 60:02d}"


# ---- facts of one departure ----


def _place(rule: AccessRule, end: str) -> str:
    return rule.name or ("Port de départ" if end == "departure" else "Port d'arrivée")


def _tide_word(rising: bool | None) -> tuple[str, str]:
    return ("water_up", "la mer monte") if rising else ("water_down", "la mer descend")


CLOSE_CALL = "à 30 cm près de la limite, à vérifier auprès du port"


def _departure_access(a: AccessReading, leaves: datetime) -> Fact | None:
    name = _place(a.rule, "departure")
    icon, sea = _tide_word(a.rising)
    if a.status == "unknown":
        return None
    if a.status == "closed":
        # The tide curve is in UTC: the user reads their own clock.
        opens = a.opens_at and a.opens_at.astimezone(leaves.tzinfo)
        opening = f", ouverture vers {clock(_to_five(opens))}" if opens else ""
        return Fact("seuil", f"{name} : accès fermé au départ{opening}", (None, "fermé", "bad"))
    if a.margin_m is None:
        if a.over_sill_m is None:
            return None  # open by its hours
        if a.over_sill_m < 0:
            return Fact(
                "seuil",
                f"{name} : le seuil découvre (hauteur d'eau {metres(a.height_m or 0)} m, "
                f"seuil à {metres(a.rule.sill_m or 0)} m)",
                (None, "découvert", "bad"),
            )
        if a.over_sill_m >= OVER_SILL_M:
            return None
        water = short_metres(a.over_sill_m)
        return Fact(
            "marge",
            f"{name} : {water} d'eau sur le seuil, {sea}, à comparer au tirant d'eau",
            (icon, water, "warn"),
        )
    assert a.needed_m is not None and a.height_m is not None
    where = " au seuil" if a.rule.sill_m is not None else ""
    if a.margin_m < 0:
        if a.is_close_call:
            return Fact("seuil", f"{name} : {CLOSE_CALL}, {sea}", (icon, "juste", "warn"))
        missing = -a.margin_m
        return Fact(
            "seuil",
            f"{name} : il manque {metres(missing)} m d'eau{where} (hauteur d'eau "
            f"{metres(a.height_m)} m, il en faut {metres(a.needed_m)})",
            (None, f"manque {short_metres(missing)}", "bad"),
        )
    if a.margin_m >= UNDER_KEEL_M:
        return None
    if a.is_close_call:
        return Fact("marge", f"{name} : {CLOSE_CALL}, {sea}", (icon, "juste", "warn"))
    left = f"{round(a.margin_m * 10) * 10} cm"
    under = (
        "sous la quille au seuil"
        if a.rule.sill_m is not None
        else "au-dessus de la hauteur d'eau demandée"
    )
    return Fact("marge", f"{name} : {left} {under}, {sea}", (icon, left, "warn"))


def _arrival_access(a: AccessReading, arrival: datetime) -> Fact | None:
    name = _place(a.rule, "arrival")
    if a.status == "unknown":
        return None
    if a.status == "open":
        # Close to the limit with the water going down, the entrance can shut
        # before the boat is there. Going up, it is minutes at worst.
        if a.is_close_call and not a.rising:
            return Fact(
                "porte",
                f"{name} : {CLOSE_CALL}, la mer descend",
                ("water_down", "juste", "warn"),
            )
        if a.margin_m is None and a.over_sill_m is not None and a.over_sill_m < OVER_SILL_M:
            icon, sea = _tide_word(a.rising)
            water = short_metres(a.over_sill_m)
            return Fact(
                "porte",
                f"{name} : {water} d'eau sur le seuil à l'arrivée, {sea}, "
                "à comparer au tirant d'eau",
                (icon, water, "warn"),
            )
        if a.margin_m is not None and a.rule.sill_m is not None and a.margin_m < UNDER_KEEL_M:
            if a.is_close_call:
                return None
            icon, sea = _tide_word(a.rising)
            left = f"{round(a.margin_m * 10) * 10} cm"
            return Fact(
                "porte",
                f"{name} : {left} sous la quille au seuil à l'arrivée, {sea}",
                (icon, left, "warn"),
            )
        return None
    at = clock(arrival)
    if a.rule.sill_m is not None:
        shut = f"pas assez d'eau au seuil à {at}"
        again = "assez d'eau"
    else:
        shut = f"porte fermée à {at}"
        again = "réouverture"
    near = " (à 30 cm près de la limite)" if a.is_close_call and not a.rising else ""
    if a.opens_at is None:
        return Fact(
            "porte",
            f"{name} : {shut}{near}, {again} à la marée suivante",
            ("hourglass", "attente", "warn"),
        )
    opens = a.opens_at.astimezone(arrival.tzinfo)
    minutes = (opens - arrival).total_seconds() / 60
    return Fact(
        "porte",
        f"{name} : {shut}{near}, {again} vers {clock(_to_five(opens))}, {_wait(minutes)} d'attente",
        ("hourglass", _wait(minutes, short=True), "warn"),
    )


def facts_of(d: Departure, *, night_ok: bool | None) -> list[Fact]:
    """Everything worth a line about one departure: its harbours, then the sea."""
    out: list[Fact] = []
    if d.departure_access is not None and (f := _departure_access(d.departure_access, d.departure)):
        out.append(f)
    if d.arrival_access is not None and (f := _arrival_access(d.arrival_access, d.arrival)):
        out.append(f)
    if d.overpowered:
        text = d.overpowered[0].upper() + d.overpowered[1:]
        out.append(Fact("intenable", text, (None, "courant", "warn")))
    if d.level >= 5:
        out.append(Fact("difficulte", "Difficulté 5 sur 5"))
    gust = d.gust_max_kn
    kn = None if gust is None else math.floor(gust + 0.5)
    if kn is not None and kn >= GUST_KN:
        out.append(Fact("rafales", f"Rafales à {kn} kn", ("wind", f"{kn} kn", "warn")))
    out.extend(d.extra)
    night = []
    if d.departs_at_night:
        if d.left_after_sunset:
            light = f", soleil couché à {clock(d.left_after_sunset)}"
        else:
            light = f", soleil levé à {clock(d.sunrise)}" if d.sunrise else ""
        night.append("départ de nuit" + light)
    if len(d.nights_at_sea) == 1:
        [(dusk, dawn)] = d.nights_at_sea
        night.append(f"nuit entière en mer, de {clock(dusk)} à {clock(dawn)}")
    elif d.nights_at_sea:
        night.append(f"{len(d.nights_at_sea)} nuits entières en mer")
    if d.arrives_at_night:
        if d.lands_before_sunrise:
            light = f", soleil levé à {clock(d.lands_before_sunrise)}"
        else:
            light = f", soleil couché à {clock(d.sunset)}" if d.sunset else ""
        night.append(f"arrivée de nuit à {clock(d.arrival)}" + light)
    if night:
        text = " ; ".join(night)
        # Someone who sails at night has nothing to weigh here.
        settled = night_ok is True
        out.append(
            Fact(
                "nuit",
                text[0].upper() + text[1:],
                None if settled else ("moon", "nuit", "plain"),
            )
        )
    if d.tws_max_kn is not None and d.tws_max_kn >= STRONG_WIND_KN:
        # Some models give a gust no stronger than the mean: nothing to add.
        gusts = f", rafales {kn}" if kn is not None and kn > round(d.tws_max_kn) else ""
        out.append(Fact("vent", f"Vent fort, {d.tws_max_kn:.0f} kn{gusts}"))
    if d.stream is not None and d.stream.speed_kn >= STREAM_KN:
        s = d.stream
        out.append(
            Fact(
                "courant",
                f"Courant {s.side}, jusqu'à {metres(s.speed_kn)} kn, "
                f"entre {clock(s.start)} et {clock(s.end)}",
            )
        )
    for kind, text in (("sous_estime", d.stream_too_low), ("inconnu", d.stream_unknown)):
        if text:
            out.append(Fact(kind, text[0].upper() + text[1:]))
    if d.chop:
        out.append(Fact("clapot", d.chop))
    if d.duration_h >= LONG_PASSAGE_H:
        out.append(Fact("duree", f"{d.duration_h:.0f} h de route"))
    return out


# ---- all departures ----


def trip_facts(
    departures: Sequence[Departure],
    *,
    draught_m: float | None = None,
    night_ok: bool | None = None,
    tidal: bool = False,
    common_texts: Mapping[str, str] | None = None,
) -> TripFacts:
    """The facts of ``departures``, given in chronological order.

    ``tidal``: the range of the day is 2 m or more at an end of the route, so
    an unknown draught is worth naming. ``common_texts``: the sentence for a
    kind of ``Departure.extra`` fact true of every departure.
    """
    raw = {d.key: facts_of(d, night_ok=night_ok) for d in departures}

    # What is true of every departure separates none of them: said once. The
    # night stays on each one too, its hours differ.
    common: list[Fact] = []
    if len(departures) > 1:
        hours = [d.duration_h for d in departures]
        gusts = [d.gust_max_kn or 0 for d in departures]
        said_once = {
            "duree": f"{min(hours):.0f} à {max(hours):.0f} h de route",
            "nuit": "Une partie de la route de nuit, quel que soit le départ",
            "difficulte": "Difficulté 5 sur 5 à tous les départs",
            "rafales": f"Rafales à {min(gusts):.0f} kn ou plus à tous les départs, "
            f"jusqu'à {max(gusts):.0f}",
            # Every departure crosses the same water: one sentence, unless they differ.
            **{
                kind: next(iter(texts))
                for kind in ("sous_estime", "inconnu")
                if len(texts := {f.text for own in raw.values() for f in own if f.kind == kind})
                == 1
            },
            **(common_texts or {}),
        }
        for kind in dict.fromkeys(f.kind for facts in raw.values() for f in facts):
            same = [next((f for f in facts if f.kind == kind), None) for facts in raw.values()]
            if kind in said_once and all(same):
                first = same[0]
                assert first is not None
                common.append(replace(first, text=said_once[kind], word=None))
                if kind != "nuit":
                    raw = {k: [f for f in facts if f.kind != kind] for k, facts in raw.items()}

    not_given = []
    if draught_m is None and tidal:
        not_given.append("draught_m")
    if night_ok is None and any(f.kind == "nuit" for facts in raw.values() for f in facts):
        not_given.append("night_ok")

    return TripFacts(
        common=common,
        by_departure=raw,
        not_given=not_given,
        not_checked=_not_checked(departures),
        set_against={
            k
            for k, facts in raw.items()
            if any(
                (f.kind == "seuil" and f.word and f.word[2] == "bad")
                or (f.kind == "nuit" and night_ok is False)
                or f.kind == "intenable"
                for f in facts
            )
        },
    )


def _not_checked(departures: Sequence[Departure]) -> list[str]:
    """The rules given that could not be compared, once each, with the reason."""
    out: dict[str, None] = {}
    for end in ("departure", "arrival"):
        for d in departures:
            a = d.departure_access if end == "departure" else d.arrival_access
            if a is not None and a.status == "unknown":
                why = _UNKNOWN.get(a.reason or "", "comparaison impossible")
                out[f"{_place(a.rule, end)} : règle d'accès non comparée, {why}"] = None
    return list(out)


# ---- the card ----


def card_view(
    departures: Sequence[Departure],
    facts: TripFacts,
    *,
    warnings: Mapping[str, Sequence[str]],
    tides: Mapping[str, tuple[Mapping[str, Any] | None, Mapping[str, Any] | None]],
    draught_m: float | None,
    tidal: bool,
) -> dict[str, Any]:
    """What the card draws of one route, composed here so the card decides nothing.

    ``warnings``: the engine's lines no fact already says, per departure.
    ``tides``: the tide readings at both ends, per departure.
    """
    context = []
    if draught_m is not None:
        context.append(f"tirant d'eau {draught_m:.2f} m".replace(".", ","))
    elif tidal:
        context.append("tirant d'eau inconnu")
    rules = {
        a.rule.source_label: None
        for d in departures
        for a in (d.departure_access, d.arrival_access)
        if a is not None
    }
    sources = None
    if rules:
        many = "Règles des ports" if len(rules) > 1 else "Règle du port"
        named = " et ".join("vous" if s.lower() == "user" else s for s in rules)
        sources = f"{many} : {named}, à confirmer auprès du port"
    return {
        "context": context,
        "sources": sources,
        "by_departure": {
            d.key: _card_departure(
                d, facts, warnings.get(d.key, ()), tides.get(d.key, (None, None))
            )
            for d in departures
        },
    }


def _card_departure(
    d: Departure,
    facts: TripFacts,
    warnings: Sequence[str],
    tides: tuple[Mapping[str, Any] | None, Mapping[str, Any] | None],
) -> dict[str, Any]:
    own = facts.by_departure[d.key]
    word = next((f.word for f in own if f.word), None)
    banner = _banner(d.departure_access)
    spoken = [f.text for f in own if not (banner and f.kind == "seuil")]
    a, b = d.departure_access, d.arrival_access
    return {
        "word": None if word is None else {"icon": word[0], "text": word[1], "tone": word[2]},
        "banner": banner,
        "alerts": list(
            dict.fromkeys([*spoken, *(f.text for f in facts.common), *warnings, *facts.not_checked])
        ),
        "no_marker": d.key in facts.set_against,
        "departure_water": _water(tides[0], _water_tone(a, own, ("seuil", "marge"))),
        "arrival_water": _water(tides[1], _water_tone(b, own, ("porte",))),
        "night_departure": d.departs_at_night,
        "night_arrival": d.arrives_at_night,
    }


def _water_tone(a: AccessReading | None, own: Sequence[Fact], kinds: tuple[str, ...]) -> str:
    if a is None or not any(f.kind in kinds for f in own):
        return "plain"
    return "bad" if a.status == "short" and "seuil" in kinds and not a.is_close_call else "warn"


def _water(tide: Mapping[str, Any] | None, tone: str) -> dict[str, Any] | None:
    # Around mean sea level the figure is not the "hauteur d'eau" a chart or a
    # tide table gives: nothing rather than a number read as one.
    if not tide or tide.get("datum") != "ZH":
        return None
    return {"height_m": round(float(tide["height_m"]), 1), "trend": tide["trend"], "tone": tone}


def _banner(a: AccessReading | None) -> dict[str, str] | None:
    if a is None or a.status != "short" or a.margin_m is None or a.is_close_call:
        return None
    assert a.height_m is not None and a.needed_m is not None
    sill = a.rule.sill_m
    how = ""
    if sill is not None:
        draught = f"{a.needed_m - sill:.2f}".replace(".", ",")
        how = f" : {metres(sill).removesuffix(',0')} m de seuil et {draught} m de tirant d'eau"
    return {
        "title": f"Il manque {short_metres(-a.margin_m)} d'eau"
        + (" au seuil." if sill is not None else "."),
        "text": f"{_place(a.rule, 'departure')} : la hauteur d'eau est de {metres(a.height_m)} m, "
        f"il en faut {metres(a.needed_m)}{how}.",
    }
