# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The engine's warnings as codes, so a client can say them in its language.

Every warning the passage engine, the complexity scorer or a sweep raises is
a French sentence built here from a template, and travels with the code and
the values that filled it. The sentence is what an MCP client reads and what
an older web build shows; the code is what the web app looks up in its own
dictionary, in the reader's language, with the same values (issue #411).

The values are display strings, formatted once here (``"2.6"``, ``"26-30"``),
or plain counts. A client interpolates them as they are and never formats a
number again, so a French decimal point and an English one look the same on
both sides, which is what the goldens pin.

The codes are the contract with the web app's ``plan.notice.*`` keys: adding
a warning means adding a template here and its five translations there.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# One French template per code. The wind and sea bands carry their level in
# the code rather than in a parameter: the label ("soutenu", "formée") is a
# word to translate, not a value to interpolate. The sea's names are those of
# ``routing.sea_state.SEA_NAMES``, the one place that names a sea; they are
# written out here because the web app's parity test reads this dict as text,
# and ``test_notices.py`` holds the two together.
FR_TEMPLATES: dict[str, str] = {
    "passage.long_route": (
        "trajet long ({route_nm} nm) : {points} points météo échantillonnés "
        "(~{spacing_nm} nm entre points) au lieu de {requested_nm} nm pour "
        "limiter les requêtes API."
    ),
    "passage.light_wind": "vent faible : vitesse mini {min_speed_kn} kn, passage très lent",
    "passage.outdated_forecast": (
        "le service météo ne répond pas : ce calcul utilise la dernière prévision reçue, à "
        "{time} UTC. Refaites-le un peu plus tard pour en avoir une plus récente."
    ),
    "passage.stale_wind": (
        "la prévision de vent utilisée s'arrête avant la fin de cette route : sur {nm} nm, le "
        "calcul garde ses dernières heures, vieilles de {gap_h} h au plus. La durée et la "
        "difficulté y sont approximatives. Refaites le calcul plus près du départ."
    ),
    "passage.model_fallback": (
        "modèle {model} sans données sur {fallback_count}/{total} points "
        "(probable hors zone de couverture) ; fallback automatique sur {others}"
    ),
    "currents.underestimated": (
        "courant plus fort qu'annoncé ({zones}) : il y atteint {spring_range} kn en "
        "vives-eaux, et nos sources en voient bien moins. L'heure d'arrivée est calculée avec "
        "leur valeur, trop faible. Consultez les instructions nautiques ou les tables locales."
    ),
    "currents.unknown": (
        "courant inconnu ({zones}) : aucune de nos sources n'y décrit le courant réel, "
        "l'heure d'arrivée y est calculée sans courant. Consultez les instructions "
        "nautiques ou les tables locales."
    ),
    "currents.unknown_water": (
        "courant inconnu sur {count} tronçon(s) : le modèle de marée ne décrit pas cette eau "
        "(rivière en amont de son domaine, bassin, écluse), l'heure d'arrivée y est calculée "
        "sans courant. Consultez les instructions nautiques ou les tables locales."
    ),
    "currents.tide_only": (
        "courant général et dérive des vagues indisponibles sur {nm} nm : seule la marée y est "
        "comptée, l'heure d'arrivée est un peu moins sûre. Refaites le calcul plus tard."
    ),
    "currents.overpowered": (
        "courant plus fort que le bateau : {current_range} kn sur {nm} nm, pour {speed_range} kn "
        "dans l'eau. La route tracée ne peut pas être tenue tant que ce courant dure, la durée "
        "y est approximative."
    ),
    "complexity.wind.3": "Vent soutenu : TWS {tws_range} kn sur {nm} nm",
    "complexity.wind.4": "Vent fort : TWS {tws_range} kn sur {nm} nm",
    "complexity.wind.5": "Vent très fort : TWS {tws_range} kn sur {nm} nm",
    # The same three, when the forecast has gusts above the mean wind: see
    # ``GUSTS_SUFFIX``. Not codes of their own.
    "complexity.wind.3.gusts": (
        "Vent soutenu : TWS {tws_range} kn, rafales {gust_range} kn sur {nm} nm"
    ),
    "complexity.wind.4.gusts": (
        "Vent fort : TWS {tws_range} kn, rafales {gust_range} kn sur {nm} nm"
    ),
    "complexity.wind.5.gusts": (
        "Vent très fort : TWS {tws_range} kn, rafales {gust_range} kn sur {nm} nm"
    ),
    "strong_gust": "Fortes rafales : {gust_range} kn sur {nm} nm",
    "complexity.sea.3": "Mer formée : Hs {hs_range} m sur {nm} nm",
    "complexity.sea.4": "Mer forte : Hs {hs_range} m sur {nm} nm",
    "complexity.sea.5": "Mer très forte : Hs {hs_range} m sur {nm} nm",
    "complexity.current": (
        "Vent contre courant : sur des tronçons de {nm} nm au total, courant opposé au vent, "
        "{current_range} kn au plus fort, mer hachée probable"
    ),
    "complexity.chop_short": (
        "Clapot court : Hs {hs_range} m à Tp {tp_range} s sur {nm} nm, mer désagréable"
    ),
    "complexity.chop_following": "Clapot suiveur : Hs {hs_range} m à Tp {tp_range} s sur {nm} nm",
    "sweep.widened_interval": (
        "pas d'échantillonnage élargi à {effective_h} h (au lieu de {requested_h} h) : "
        "la route compte {segments} tronçons, trop pour simuler autant de créneaux."
    ),
    "sweep.skipped_windows": (
        "{skipped} fenêtre(s) ignorée(s) faute de couverture météo (horizon dépassé) : "
        "affichage des {kept} restantes."
    ),
    "sweep.no_window_near_eta": (
        "aucune fenêtre n'arrive dans ±2h de target_eta={target_eta} ; "
        "toutes les {count} fenêtres retournées"
    ),
    # What the route repair changed (``routing.auto_route.repair``), sent by
    # the REST API with the route it planned.
    "route.departure_moved": (
        "Le départ était à terre : il a été déplacé de {distance_m} m vers l'eau la plus proche."
    ),
    "route.arrival_moved": (
        "L'arrivée était à terre : elle a été déplacée de {distance_m} m vers l'eau la plus proche."
    ),
    "route.leg_retraced": (
        "Le tronçon {leg} coupait la terre : il a été retracé en mer, {retraced_nm} nm "
        "au lieu de {straight_nm} nm en ligne droite."
    ),
}

# A wind warning keeps its code whether or not the gusts are known, and only
# its sentence changes: with a ``gust_range`` among the values, the template is
# the one under ``<code>.gusts``, on the web side too. A code of its own would
# have reached every build already in service as an unknown one, shown in
# French whatever the reader's language; this way an older build says the wind
# as it always did and ignores the value it does not know.
GUSTS_SUFFIX = ".gusts"


@dataclass(frozen=True, slots=True)
class Notice:
    """One warning: its code, the values that fill it, and the French sentence."""

    code: str
    params: dict[str, Any]
    message: str


def notice(code: str, **params: str | int) -> Notice:
    """Build the notice for ``code``, its sentence rendered from the template.

    Raises ``KeyError`` on a code without a template: a warning the web app
    could not translate is a bug here, not a runtime condition.
    """
    template = FR_TEMPLATES[code]
    if "gust_range" in params:
        template = FR_TEMPLATES.get(code + GUSTS_SUFFIX, template)
    return Notice(code=code, params=dict(params), message=template.format(**params))
