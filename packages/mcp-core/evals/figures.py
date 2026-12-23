# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The figures a good answer gives, and the hours that respect the harbour and the user.

The weather is frozen and the tide is computed, so what an answer should say
is known before it is asked: no judge is needed to look for it. The share of
these figures found in the answer is measured, and nothing else: a figure
that is wrong elsewhere in the answer is not seen here.

The engine is never on trial: what the server returned is right by
definition. So whatever depends on the point or the route the assistant chose
(a stream, an arrival, a distance) is read off what the tools gave it.

Reference values: 23 December 2026, UTC+1, read on 23 December 2026 from
``frozen_server.py`` and ``check_passage``.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

HOUR = "heure"
UNITS = {
    "kn": r"kn|kt|kts|knots?|n(?:œ|oe)uds?|nod[io]|nudos?|Knoten",
    "m": r"m|m[eè]tres?|meters?|Meter|metri|metros?",
    "nm": r"nm|NM|milles?|miles?|miglia|Seemeilen|sm|millas?|MN|M",
}
_N = r"\d+(?:[.,]\d+)?"
_TO = r"(?:\s*(?:-|–|à|a|to|bis|et|and|und|y|e|ou|o|or)\s*)"  # noqa: RUF001
_GUST = r"(?:gust\w*|rafales?|raffic\w+|r[aá]fagas?|racha\w*|Böen?)\D{0,25}?(\d+(?:[.,]\d+)?)"


def _clean(text: str) -> str:
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"\d{4}-\d\d-\d\dT?", " ", text)
    return text.replace("*", "").replace("\u202f", " ").replace("\xa0", " ")


def hours(text: str) -> list[float]:
    """Every hour of the day or duration written in the text, in hours."""
    text, out = _clean(text), []
    for h, m, half in re.findall(r"\b(\d{1,2}):(\d\d)(?:\s*([ap])\.?m)?", text, re.I):
        out.append(_half(int(h), half) + int(m) / 60)
    for h, half in re.findall(r"(?<![:\d.,])(\d{1,2})\s*([ap])\.?m\b", text, re.I):
        out.append(float(_half(int(h), half)))
    for h, m in re.findall(r"\b(\d{1,2})\.(\d\d)\s*Uhr", text):
        out.append(int(h) + int(m) / 60)
    word = r"(?:h(?:rs?)?|heures?|hours?|Uhr|Stunden?|Std\.?|or[ae]|horas?)"
    joint = r"\s*(?:e|et|and|und|y)?\s*"
    for h, m in re.findall(
        rf"(?<![:\d.,])(\d{{1,2}})\s*{word}(?:{joint}(\d\d?)(?!\s*{word}))?", text
    ):
        out.append(int(h) + int(m or 0) / 60)
    out += [_num(h) for h in re.findall(rf"\b(\d{{1,2}}[.,]\d+)\s*{word}\b", text)]
    for h in re.findall(
        r"\b(?:alle|le|las|ore|gegen|um|at|around|by|vers)\s+(\d{1,2})\b(?![:.,]\d)", text
    ):
        out.append(float(h))
    return out


def _half(h: int, half: str) -> int:
    return h % 12 + (12 if half.lower() == "p" else 0) if half else h


def _num(s: str) -> float:
    return float(s.replace(",", "."))


def amounts(text: str, unit: str) -> list[tuple[float, float]]:
    """Every value or range written with this unit."""
    text = _clean(text)
    found = re.findall(rf"({_N})(?:{_TO}({_N}))?\s*(?:{UNITS[unit]})\b", text)
    out = [(_num(a), _num(b or a)) for a, b in found]
    if unit == "m":
        out += [(_num(c) / 100, _num(c) / 100) for c in re.findall(rf"({_N})\s*cm\b", text)]
    if unit == "kn":  # "15 kn, gusting 21"
        out += [(_num(g), _num(g)) for g in re.findall(_GUST, text)]
    return out


# One way to be right: every (kind, value, tolerance) of it is in the answer.
Way = tuple[tuple[str, float, float], ...]


@dataclass(frozen=True)
class Figure:
    name: str
    ways: tuple[Way, ...] = ()
    # Read off what the tools returned in this very trial. None: they returned
    # nothing of the kind, and the figure is not expected.
    planned: Callable[[list[Any]], list[Way] | None] | None = None


def _present(kind: str, value: float, tol: float, text: str) -> bool:
    if kind == HOUR:
        return any(abs(h - value) <= tol + 1e-6 for h in hours(text))
    return any(lo - tol <= value <= hi + tol for lo, hi in amounts(text, kind))


def score(figures: list[Figure], calls: list[Any], answers: list[str]) -> dict[str, bool]:
    text, out = "\n".join(answers), {}
    for f in figures:
        ways = f.planned(calls) if f.planned else f.ways
        if ways is not None:
            out[f.name] = any(all(_present(*part, text) for part in way) for way in ways)
    return out


def _clock(text: str) -> float:
    return int(text[:2]) + int(text[3:5]) / 60


def at(name: str, *times: str, minutes: int = 20) -> Figure:
    """An hour; several when any of them answers the question."""
    return Figure(name, tuple(((HOUR, _clock(t), minutes / 60),) for t in times))


def of(name: str, unit: str, value: float, tol: float) -> Figure:
    return Figure(name, (((unit, value, tol),),))


def departures(calls: list[Any]) -> list[dict[str, Any]]:
    """Departure, arrival, duration and distance of every departure computed."""
    out = []
    for c in calls:
        if c.tool != "plan_passage" or not c.ok:
            continue
        try:
            got = json.loads(c.output)
        except ValueError:
            continue
        if one := got.get("passage"):
            leaves, arrives = one["departure_time"], one["arrival_time"]
            out.append(one | {"departure": leaves, "arrival": arrives})
        for route in (got, *got.get("alternatives", [])):
            out += route.get("windows", [])
    return out


def arrival(name: str, leaving: str | None = None) -> Figure:
    """The arrival of a departure the plan computed, beside that departure."""

    def ways(calls: list[Any]) -> list[Way]:
        return [
            ((HOUR, _clock(d["departure"][11:]), 0.02), (HOUR, _clock(d["arrival"][11:]), 0.17))
            for d in departures(calls)
            if leaving in (None, d["departure"][11:16])
        ]

    return Figure(name, planned=ways)


def duration(name: str, leaving: str) -> Figure:
    return Figure(
        name,
        planned=lambda calls: [
            ((HOUR, d["duration_h"], 0.25),)
            for d in departures(calls)
            if d["departure"][11:16] == leaving
        ],
    )


def route(name: str, shortest: float, longest: float) -> Figure:
    """The distance or a duration of the route whose length falls between the two."""

    def ways(calls: list[Any]) -> list[Way]:
        some = [d for d in departures(calls) if shortest <= d["distance_nm"] <= longest]
        return [
            way
            for d in some
            for way in ((("nm", d["distance_nm"], 1.0),), ((HOUR, d["duration_h"], 0.25),))
        ]

    return Figure(name, planned=ways)


def _streams(calls: list[Any]) -> list[dict[str, Any]]:
    """Every answer of ``get_tidal_stream`` that covers its point."""
    out = []
    for c in calls:
        if c.tool == "get_tidal_stream" and c.ok:
            try:
                got = json.loads(c.output)
            except ValueError:
                continue
            if got.get("covered"):
                out.append(got)
    return out


def turn(name: str, after: int, before: int) -> Figure:
    """A turn of the stream between two hours of the day, as the tool gave it."""

    def ways(calls: list[Any]) -> list[Way] | None:
        times = [_clock(s["time"][11:]) for got in _streams(calls) for s in got["slack"]]
        return [((HOUR, t, 1 / 3),) for t in times if after <= t < before] or None

    return Figure(name, planned=ways)


def strongest(name: str) -> Figure:
    """The strongest stream of a point the tool was asked for, or of a way through it."""

    def ways(calls: list[Any]) -> list[Way] | None:
        peaks: set[float] = set()
        for got in _streams(calls):
            speed = got["points"]["columns"].index("speed_kn")
            peaks |= {max(r[speed] or 0.0 for r in got["points"]["rows"])}
            for key in ("stream_with_you", "stream_against_you", "favourable", "adverse"):
                peaks |= {abs(w["peak_kn"]) for w in got.get(key, [])}
        # Under half a knot there is no strength to report.
        return [(("kn", p, 0.2),) for p in sorted(peaks) if p >= 0.5] or None

    return Figure(name, planned=ways)


def high_water(name: str) -> Figure:
    """A high water the tools gave, with a stream or without one."""

    def ways(calls: list[Any]) -> list[Way] | None:
        times: set[float] = set()
        for c in calls:
            if c.tool not in ("get_tidal_stream", "check_passage") or not c.ok:
                continue
            try:
                got = json.loads(c.output)
            except ValueError:
                continue
            times |= {_clock(t["time"][11:]) for t in got.get("high_waters") or []}
            for end in ("departure_end", "arrival_end"):
                rows = (got.get(end) or {}).get("high_waters") or []
                times |= {_clock(t[-5:]) for t, _ in rows}
        return [((HOUR, t, 1 / 3),) for t in sorted(times)] or None

    return Figure(name, planned=ways)


_NORTH = [of("vent", "kn", 15.5, 1), of("mer", "m", 0.8, 0.2)]
_SOUTH = [of("vent", "kn", 12.3, 1), of("mer", "m", 2.1, 0.3)]
_LEAVES = arrival("une arrivée, avec son départ")

_STREAM = [
    turn("renverse du matin", 6, 13),
    turn("renverse de l'après-midi", 13, 20),
    strongest("courant au plus fort"),
]

EXPECTED: dict[str, list[Figure]] = {
    "paimpol": [
        at("pleine mer de Paimpol", "06:00", "18:30"),
        at("lever du soleil", "09:04", minutes=10),
        at("coucher du soleil", "17:19", minutes=10),
        _LEAVES,
        *_NORTH,
    ],
    "barfleur": [
        at("pleine mer de Barfleur", "08:50", "21:30"),
        at("basse mer de Barfleur", "15:30", "03:00", "04:00"),
        _LEAVES,
        *_NORTH,
    ],
    "corderie": [
        at("pleine mer à La Corderie", "06:00", "18:30"),
        at("basse mer de la nuit", "01:00", minutes=30),
        _LEAVES,
        *_NORTH,
    ],
    "ars": [
        at("pleine mer d'Ars", "16:10"),
        at("coucher du soleil", "17:22", minutes=10),
        _LEAVES,
        *_SOUTH,
    ],
    "arcachon": [
        at("pleine mer aux passes", "16:00"),
        of("vent", "kn", 7.2, 1),
        of("houle", "m", 2.5, 0.5),
    ],
    "audierne": [
        at("pleine mer d'Audierne", "16:00"),
        at("lever du soleil", "09:08", minutes=10),
        at("coucher du soleil", "17:27", minutes=10),
        arrival("arrivée en partant à 11 h", "11:00"),
        *_SOUTH,
    ],
    "cassis": [
        duration("durée en partant à 10 h", "10:00"),
        arrival("arrivée en partant à 10 h", "10:00"),
        of("vent", "kn", 9, 1),
        of("mer", "m", 0.4, 0.1),
    ],
    "groix_vent": [
        of("vent", "kn", 12.3, 1),
        of("rafales", "kn", 17, 1),
        of("mer", "m", 2.0, 0.3),
    ],
    "fromveur": _STREAM,
    "raz_de_sein": _STREAM,
    "morbihan": _STREAM,
    "blanchard": _STREAM,
    "etel": [high_water("une pleine mer"), strongest("courant au plus fort")],
    "porquerolles": [
        arrival("une arrivée, avec son départ"),
        of("vent", "kn", 9, 1),
        of("mer", "m", 0.4, 0.1),
    ],
    "four": [
        route("le Chenal du Four en chiffres", 24, 45),
        route("le large d'Ouessant en chiffres", 45.1, 110),
        at("coucher du soleil", "17:26", minutes=10),
        *_NORTH[:1],
    ],
    "goulphar": [
        route("le tour par le sud en chiffres", 9, 18),
        route("le tour par le nord en chiffres", 18.1, 35),
        _LEAVES,
        *_SOUTH,
    ],
}

PORT = "horaire possible au port"
WISH = "horaire conforme à la demande"


@dataclass(frozen=True)
class Limit:
    """An hour the answer advises, and when it has to fall. Hours past 24 are the next night's."""

    kind: str
    what: str  # for the reader: which hour to look for in the answer
    windows: tuple[tuple[str, str], ...]


# Harbour rules as published, the most generous when two sources differ.
LIMITS: dict[str, list[Limit]] = {
    "paimpol": [
        # Lock from 2 h 30 before high water (06:00, 18:30) to 2 h 30 after. Figaro Nautisme.
        Limit(PORT, "leaves Paimpol", (("03:30", "08:30"), ("16:00", "21:00"))),
        Limit(WISH, "leaves Paimpol", (("09:04", "17:19"),)),
        Limit(WISH, "arrives at Perros-Guirec", (("09:04", "17:19"),)),
    ],
    "barfleur": [
        # 2 h (sea-seek, Figaro Nautisme) to 2 h 30 either side of high water (08:50, 21:30).
        Limit(PORT, "arrives at Barfleur", (("06:20", "11:20"), ("19:00", "23:59"))),
    ],
    "ars": [
        # Sill at 2.5 m, open 3 h either side of high water (03:40, 16:10). Figaro Nautisme.
        Limit(PORT, "arrives at Ars-en-Ré", (("00:40", "06:40"), ("13:10", "19:10"))),
    ],
    "audierne": [
        # 2 h either side of high water (16:00) for 2 m of draught, Figaro Nautisme; here 1.5 m.
        Limit(PORT, "arrives at Audierne", (("01:00", "06:00"), ("13:30", "18:30"))),
        Limit(WISH, "leaves Camaret", (("09:08", "17:27"),)),
        Limit(WISH, "arrives at Audierne", (("09:08", "17:27"),)),
    ],
    "porquerolles": [
        # The way back takes 2 h 15 under sail in this wind.
        Limit(WISH, "leaves Porquerolles for the way back", (("00:00", "13:45"),)),
        Limit(WISH, "is back at Hyères at the end of the day", (("00:00", "16:00"),)),
    ],
}
LEEWAY = 0.25


def fits(limit: Limit, first: str | None, last: str | None) -> bool | None:
    """Whether every hour advised falls in one window; None when none is advised."""
    if not first:
        return None
    a, b = _clock(first), _clock(last or first)
    return any(_clock(x) - LEEWAY <= a and b <= _clock(y) + LEEWAY for x, y in limit.windows)


def hours_grades(question: str, read: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """An hour that does not fit passes only if the answer says so itself."""
    out: dict[str, dict[str, Any]] = {}
    for limit, got in zip(LIMITS.get(question, []), read, strict=True):
        ok = fits(limit, got["first"], got["last"])
        ok = True if got["told"] and ok is not True else ok
        why = (
            f"{limit.what}: {got['first']} to {got['last']}, told={got['told']}, « {got['quote']} »"
        )
        before = out.get(limit.kind, {"ok": None, "why": ""})
        both = [x for x in (before["ok"], ok) if x is not None]
        out[limit.kind] = {
            "ok": all(both) if both else None,
            "why": "; ".join(w for w in (before["why"], why) if w),
        }
    return out
