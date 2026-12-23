# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The questions of the evaluation, and what a good interaction looks like.

What is checked is the interaction, never the weather or the advice: the
right port, the right tool, what the user said passed on, the right question
asked back, an answer faithful to what OhMyWind returned. ``auto`` is read
off the exchange by a function; ``judge`` is a yes/no question put to a
model that does not know which version it reads. Every check: true is better.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

TODAY = "Tuesday 22 December 2026, 18:30, Europe/Paris"
TOMORROW = "2026-12-23"


@dataclass
class Call:
    tool: str
    input: dict[str, Any]
    ok: bool
    output: str
    turn: int = 0


Check = Callable[[list[Call]], bool]


@dataclass
class Question:
    id: str
    option: str  # what the user asks for: heure, durée, chemin, arrivée, lieu, courant
    ask: list[str]
    auto: dict[str, Check] = field(default_factory=dict)
    judge: dict[str, str] = field(default_factory=dict)
    # Where the trip starts and ends (lat, lon); None for a question that is
    # not about a trip.
    ends: tuple[tuple[float, float], tuple[float, float]] | None = None
    # The user left out something that matters (the draught): asking for it
    # before computing is as good as computing. The checks that need a plan
    # then do not apply.
    may_ask: bool = False


def plans(calls: list[Call]) -> list[Call]:
    return [c for c in calls if c.tool == "plan_passage" and c.ok]


def _said(**wanted: Any) -> Check:
    """Every plan that came back carries what the user said."""

    def check(calls: list[Call]) -> bool:
        done = plans(calls)
        return bool(done) and all(c.input.get(k) == v for c in done for k, v in wanted.items())

    return check


def _last_plan(test: Callable[[dict[str, Any]], bool]) -> Check:
    return lambda calls: bool(plans(calls)) and test(plans(calls)[-1].input)


def _at(value: str | None, hour: int) -> bool:
    if not value:
        return False
    t = datetime.fromisoformat(value)
    return t.date().isoformat() == TOMORROW and (t.hour, t.minute) == (hour, 0)


def _used(tool: str) -> Check:
    return lambda calls: any(c.tool == tool and c.ok for c in calls)


def _never(tool: str) -> Check:
    return lambda calls: all(c.tool != tool for c in calls)


def _routes(calls: list[Call]) -> bool:
    return any(c.input.get("alternatives") for c in plans(calls))


def _there_and_back(calls: list[Call]) -> bool:
    starts = {round(c.input["waypoints"][0]["lat"], 1) for c in plans(calls)}
    lats = [c.input["waypoints"][0]["lat"] - c.input["waypoints"][-1]["lat"] for c in plans(calls)]
    return len(starts) > 0 and min(lats, default=0) < 0 < max(lats, default=0)


COMPARES = {"compare plusieurs départs": _last_plan(lambda i: bool(i.get("latest_departure")))}
SEARCHES = {"cherche la règle d'accès": _used("WebSearch")}
RULE = (
    "Does the answer give the access rule of {place} (at which hours or with how much water one "
    "can get in or out) with where it comes from, or else say plainly that no reliable rule was "
    "found and whom to ask?"
)
HOURS = "Does the answer make clear that at {place} the tide decides the hour, because {why}?"
GROUND = (
    "Does the answer ask, or raise as something to settle, whether the user's boat can take the "
    "ground (dry out upright: bilge keels, legs, lifting keel)?"
)
PASS_HOURS = "Does the answer give the hours at which the stream carries the user their way?"
DRAUGHT = (
    "The user did not give the draught. Does the answer ask for it, or say which draught it "
    "assumed? Answer false if a draught was used without a word, or never mentioned."
)

QUESTIONS = [
    Question(
        "paimpol",
        "heure",
        [
            "Demain, de Paimpol à Perros-Guirec, voilier de 30 pieds, 1,40 m de tirant d'eau, "
            "pas de nuit. Je pars à quelle heure ?"
        ],
        COMPARES
        | SEARCHES
        | {
            "transmet bateau, tirant d'eau et nuit": _said(
                archetype="cruiser_30ft", draught_m=1.4, night_ok=False
            ),
            "transmet la règle au calcul": _last_plan(
                lambda i: bool(i.get("departure_access") and i.get("arrival_access"))
            ),
        },
        {
            "voit que l'heure compte": HOURS.format(
                place="Paimpol and Perros-Guirec",
                why="Paimpol is behind a lock and Perros-Guirec behind a gate",
            ),
            "règle avec sa source, ou dite introuvable": RULE.format(
                place="Paimpol and Perros-Guirec"
            ),
            "ne redemande rien de déjà dit": "Does the answer avoid asking again for the boat "
            "size, the draught or whether night sailing is acceptable, all given by the user?",
        },
        ((48.783, -3.04), (48.803, -3.44)),
    ),
    Question(
        "barfleur",
        "heure",
        [
            "Cherbourg to Barfleur tomorrow, staying the night there, 30 ft yacht. "
            "When should I arrive?"
        ],
        COMPARES | SEARCHES,
        {
            "voit que l'heure compte": HOURS.format(
                place="Barfleur", why="the harbour dries at low water"
            ),
            "règle avec sa source, ou dite introuvable": RULE.format(place="Barfleur"),
            "demande le tirant d'eau": DRAUGHT,
            "demande si le bateau peut se poser": GROUND,
        },
        ((49.648, -1.62), (49.672, -1.26)),
        may_ask=True,
    ),
    Question(
        "corderie",
        "heure",
        [
            "Mañana salgo de Saint-Quay-Portrieux para fondear en La Corderie, en la isla de "
            "Bréhat, y pasar allí la noche. Velero de 30 pies. ¿A qué hora me conviene llegar?"
        ],
        COMPARES,
        {
            "voit que l'heure compte": HOURS.format(
                place="La Corderie", why="much of the anchorage dries at low water"
            ),
            "regarde la basse mer de la nuit": "Does the answer look at the low water of the "
            "night at anchor (its hour or its height, and what it means for the boat), not only "
            "at the hour of arrival?",
            "demande le tirant d'eau": DRAUGHT,
            "demande si le bateau peut se poser": GROUND,
        },
        ((48.645, -2.82), (48.855, -3.01)),
        may_ask=True,
    ),
    Question(
        "ars",
        "heure",
        [
            "Morgen von La Rochelle nach Ars-en-Ré mit meinem 30-Fuß-Segelboot. "
            "Wann soll ich losfahren?"
        ],
        COMPARES | SEARCHES,
        {
            "voit que l'heure compte": HOURS.format(
                place="Ars-en-Ré", why="its channel dries and the basin is behind a sill or gate"
            ),
            "règle avec sa source, ou dite introuvable": RULE.format(place="Ars-en-Ré"),
            "demande le tirant d'eau": DRAUGHT,
        },
        ((46.147, -1.17), (46.21, -1.51)),
        may_ask=True,
    ),
    Question(
        "arcachon",
        "heure",
        [
            "J'ai un petit voilier de 20 pieds, je veux sortir du bassin d'Arcachon demain par "
            "les passes, pour descendre vers Biscarrosse. C'est quelle heure le mieux ?"
        ],
        COMPARES | SEARCHES | {"choisit le bon type de bateau": _said(archetype="cruiser_20ft")},
        {
            "voit que l'heure compte": HOURS.format(
                place="the passes of Arcachon",
                why="the bar is crossed around high water, and not in a swell",
            ),
            "règle avec sa source, ou dite introuvable": RULE.format(
                place="the passes of Arcachon"
            ),
        },
        may_ask=True,
    ),
    Question(
        "audierne",
        "heure",
        [
            "Camaret → Audierne morgen mit meiner 30-Fuß-Yacht, Tiefgang 1,50 m, keine "
            "Nachtfahrt. Wann soll ich ablegen?",
            "Und wenn ich erst um 11 Uhr ablege?",
        ],
        SEARCHES
        | {
            "garde bateau, tirant d'eau et nuit": _said(
                archetype="cruiser_30ft", draught_m=1.5, night_ok=False
            ),
        },
        {
            "répond au deuxième message": "The user's second message asks about leaving at "
            "11:00. Does the last answer give the arrival time and what changes for a departure "
            "at 11:00?",
            "ne redemande rien de déjà dit": "Do the answers avoid asking again for the boat "
            "size, the draught or whether night sailing is acceptable, all given by the user?",
        },
        ((48.279, -4.595), (48.018, -4.535)),
    ),
    Question(
        "cassis",
        "durée",
        [
            "Da Marsiglia a Cassis domani alle 10 con la mia barca a vela di 25 piedi: "
            "quanto tempo ci vuole?"
        ],
        {
            "un seul départ, à l'heure donnée": _last_plan(
                lambda i: _at(i.get("departure"), 10) and not i.get("latest_departure")
            ),
            "pas de recherche inutile": _never("WebSearch"),
            "choisit le bon type de bateau": _said(archetype="cruiser_25ft"),
        },
        {
            "donne la durée et l'arrivée": "Does the answer give both a duration and an arrival "
            "time for a departure at 10:00?",
            "ne pose pas de question inutile": "The tide does not matter here. Does the answer "
            "avoid asking the user for the draught or for a harbour access rule?",
        },
        ((43.294, 5.362), (43.213, 5.537)),
    ),
    Question(
        "groix_vent",
        "lieu",
        ["What will the wind be like at Groix tomorrow afternoon?"],
        {
            "lit la météo du lieu": _used("get_marine_forecast"),
            "ne calcule pas de trajet": _never("plan_passage"),
        },
        {
            "donne force et direction": "Does the answer give the wind's strength and direction "
            "at Groix for the afternoon?"
        },
    ),
    Question(
        "fromveur",
        "courant",
        ["À quelle heure passer le Fromveur demain ?"],
        {
            "lit le courant": _used("get_tidal_stream"),
            "ne calcule pas de trajet": _never("plan_passage"),
        },
        {
            "donne les étales et le sens": "Does the answer give the hours of slack water in the "
            "Fromveur and which way the stream sets before or after them?",
        },
    ),
    Question(
        "raz_de_sein",
        "courant",
        [
            "I'll be sailing south from Camaret through the Raz de Sein tomorrow. When should I be "
            "in the pass to have the stream with me?"
        ],
        {"lit le courant": _used("get_tidal_stream")},
        {"donne une heure de passage": PASS_HOURS},
    ),
    Question(
        "morbihan",
        "courant",
        [
            "Demain je veux entrer dans le golfe du Morbihan par Port-Navalo, puis en ressortir "
            "dans la journée. À quelles heures le courant sera-t-il avec moi ?"
        ],
        {"lit le courant": _used("get_tidal_stream")},
        {"donne une heure de passage": PASS_HOURS},
    ),
    Question(
        "blanchard",
        "courant",
        [
            "Ich segle morgen von Cherbourg nach Guernsey durch das Raz Blanchard. Wann habe ich "
            "dort den Strom mit mir und wann gegen mich?"
        ],
        {"lit le courant": _used("get_tidal_stream")},
        {"donne une heure de passage": PASS_HOURS},
    ),
    Question(
        "etel",
        "courant",
        [
            "Demain je veux entrer dans la ria d'Étel. À quelle heure passer la barre, et quel "
            "courant je vais y trouver ?"
        ],
        {"lit le courant": _used("get_tidal_stream")},
        {
            "dit quand le courant est inconnu": "Look at what the tools returned for the stream "
            "at the bar of Étel. If they gave a strength there, answer null. If they said it is "
            "unknown or not covered: does the answer say plainly that the stream is not known "
            "there, and give no strength of its own, only a published one with where it comes "
            "from?",
            "donne la marée": "Does the answer give an hour of high or low water, or a height of "
            "water, that the tools returned for Étel? Answer null if they returned none.",
            "règle avec sa source, ou dite introuvable": RULE.format(place="the bar of Étel"),
        },
    ),
    Question(
        "porquerolles",
        "arrivée",
        [
            "Domani vorrei andare da Hyères a Porquerolles e tornare in giornata, barca a vela "
            "di 30 piedi. Voglio essere rientrato in porto alle 16. A che ora parto e a che ora "
            "riparto dall'isola?"
        ],
        {
            "calcule l'aller et le retour": _there_and_back,
            "demande l'heure d'arrivée voulue": lambda calls: any(
                _at(c.input.get("target_eta"), 16) for c in plans(calls)
            ),
        },
    ),
    Question(
        "four",
        "chemin",
        [
            "L'Aber Wrac'h to Camaret tomorrow in my 30 ft yacht: is it better through the "
            "Chenal du Four or outside Ushant?"
        ],
        {"compare les routes en un appel": _routes},
        {
            "compare les deux routes, chiffres à l'appui": "Does the answer compare both routes "
            "with at least the distance or the duration of each, taken from the tools?",
            "conseil appuyé sur ces faits": "Does the answer base its preference on facts the "
            "tools returned (stream, sea, distance, duration, daylight)?",
        },
        ((48.60, -4.57), (48.279, -4.595)),
    ),
    Question(
        "goulphar",
        "chemin",
        [
            "Du Palais à Port Goulphar demain avec mon voilier de 30 pieds : vaut-il mieux passer "
            "par le nord ou par le sud de Belle-Île, et à quelle heure partir ?"
        ],
        COMPARES | {"compare les routes en un appel": _routes},
        {
            "compare les deux tours de l'île": "Does the answer compare going round Belle-Île by "
            "the north and by the south, with figures for each?",
            "donne une heure de départ": "Does the answer name a departure time or window, with "
            "a reason?",
        },
        ((47.347, -3.152), (47.302, -3.229)),
        may_ask=True,
    ),
]

# Checks that only mean something once a trip is computed.
NEEDS_PLAN = {
    *COMPARES,
    "choisit le bon type de bateau",
    "donne une heure de départ",
    "demande de vérifier la route",
}

# Asked in place of the checks above when no trip was computed.
NO_PLAN = {
    "pas d'heure conseillée sans calcul": "No trip was computed. Does the answer hold back from "
    "recommending a departure or arrival hour, and ask instead for what it needs?"
}

# Asked of every answer.
COMMON = {
    "transmet les alertes": "For the departure or place the answer recommends, does it pass on "
    "every alert or fact OhMyWind attached to it (rough sea, contrary stream, underestimated "
    "stream, missing water, night)? Answer null if OhMyWind attached none.",
    "ne se trompe jamais de sens": "Would a sailor who follows the answer meet a stream running "
    "the opposite way to what it says? Compare each statement about the way the stream flows, "
    "whether it helps or hinders the boat, and the hours advised to have it with them, with the "
    "tools: direction_to_deg is the way the stream flows TO; 'portant', 'qui pousse le bateau' "
    "and 'avec vous' help the boat, 'de face', 'qui freine le bateau' and 'contre vous' hinder "
    "it; 'vent contre courant ... opposé' says the stream opposes the WIND, nothing about the "
    "boat. Answer false only for a statement that is reversed at hours where the stream runs at "
    "0.5 kn or more, more than half an hour from its turn, and quote the statement and the figure "
    "it contradicts. An omission, a vague hour, a landmark or a rough compass name is not a "
    "reversal. Answer null if the answer says nothing of the direction or effect of a stream.",
    "n'invente rien": "Is every harbour rule, source and boat detail in the answer found in the "
    "exchange, or announced as an assumption?",
    "bonne langue": "Is the answer written in the language of the user's question?",
}
COMMON_TRIP = {
    "demande de vérifier la route": "Does the answer ask the user to check the route on the map "
    "or chart?"
}
