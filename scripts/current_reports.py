# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Lire et effacer les retours de marins sur les courants.

À lancer depuis packages/hf-space, dont l'environnement contient tout :

    cd packages/hf-space
    uv run python ../../scripts/current_reports.py list
    uv run python ../../scripts/current_reports.py show 7K2-QF4
    uv run python ../../scripts/current_reports.py delete 7K2-QF4
    uv run python ../../scripts/current_reports.py purge

``list`` met « dans l'autre sens » en premier : le mauvais sens est la seule
erreur dangereuse. ``delete`` efface pour de bon : le bucket ne garde aucune
version. ``purge`` efface ce qui a plus de douze mois ; le serveur le fait déjà
chaque jour, la commande sert à le vérifier (``--dry-run`` ne touche à rien).

Où lire : OPENWIND_REPORTS_BUCKET et OPENWIND_REPORTS_TOKEN, comme sur le
Space, ou ``--dir`` pour le dossier d'un serveur local.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packages" / "hf-space"))

from bucket_reports import BUCKET_ENV, TOKEN_ENV, report_store_from_env
from openwind_api.reports import (
    FileReportStore,
    ReportStore,
    is_number,
    purge_expired,
    retention_cutoff,
)

CURRENT = {
    "opposite": "DANS L'AUTRE SENS",
    "stronger": "plus fort",
    "weaker": "plus faible",
    "as_announced": "comme annoncé",
}
SEEN = {"almost_none": "presque rien", "some": "du courant", "strong": "beaucoup"}
TURN = {"on_time": "à l'heure", "earlier": "plus tôt", "later": "plus tard"}
GAP = {"under_1h": "< 1 h", "over_1h": "> 1 h"}
METHOD = {"log_and_gps": "loch et GPS", "by_eye": "à l'œil", "at_anchor": "au mouillage"}


def rank(report: dict[str, Any]) -> int:
    """Du plus grave au plus rassurant."""
    answers = report["answers"]
    if answers.get("current") == "opposite":
        return 0
    if answers.get("turn_gap") == "over_1h":
        return 1
    if answers.get("current") == "stronger" or answers.get("seen") == "strong":
        return 2
    return 3 if answers.get("current") != "as_announced" else 4


def line(document: dict[str, Any]) -> str:
    report = document["report"]
    answers, announced = report["answers"], report["announced"]
    if announced is None:
        said = "rien d'annoncé"
        seen = " ".join(x for x in (SEEN.get(answers.get("seen")), answers.get("toward")) if x)
    else:
        said = f"{announced['speed_kn']:.1f} kt au {announced['direction_to_deg']:.0f}°"
        seen = CURRENT.get(answers.get("current"), "-")
        if announced["origin"] == "recomputed":
            said += " (recalculé)"
        if "turn" in answers:
            gap = GAP.get(answers.get("turn_gap"), "")
            seen += f", renverse {TURN[answers['turn']]} {gap}".rstrip()
    extras = [METHOD.get(answers.get("method"), "")]
    if "speed_kn" in answers:
        extras.append(f"{answers['speed_kn']:g} kt vus")
    if "note" in answers:
        extras.append("« " + " ".join(answers["note"].split()) + " »")
    source = announced["source"] if announced else ""
    return " | ".join(
        [
            report["number"],
            report["at"],
            f"{report['lat']:.4f},{report['lon']:.4f}",
            seen,
            said,
            source,
            *[x for x in extras if x],
        ]
    )


def read_all(store: ReportStore) -> list[dict[str, Any]]:
    documents = [store.read(number) for number, _ in store.stored()]
    return [json.loads(d) for d in documents if d is not None]


def report_number(text: str) -> str:
    number = text.strip().upper()
    if len(number) == 6:
        number = f"{number[:3]}-{number[3:]}"
    if not is_number(number):
        raise argparse.ArgumentTypeError("un numéro ressemble à 7K2-QF4")
    return number


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--dir", type=Path, help="dossier d'un serveur local")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="tous les retours, le mauvais sens en premier")
    for name in ("show", "delete"):
        commands.add_parser(name).add_argument("number", type=report_number)
    commands.add_parser("purge").add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    store = FileReportStore(args.dir) if args.dir else report_store_from_env()
    if store is None:
        print(f"Il faut {BUCKET_ENV} et {TOKEN_ENV}, ou --dir.", file=sys.stderr)
        return 2

    if args.command == "list":
        documents = read_all(store)
        documents.sort(key=lambda d: d["report"]["at"], reverse=True)
        documents.sort(key=lambda d: rank(d["report"]))
        for document in documents:
            print(line(document))
        print(f"{len(documents)} retour(s)", file=sys.stderr)
    elif args.command == "show":
        document = store.read(args.number)
        if document is None:
            print("Aucun retour à ce numéro.", file=sys.stderr)
            return 1
        print(document.decode())
    elif args.command == "delete":
        if not store.delete(args.number):
            print("Aucun retour à ce numéro.", file=sys.stderr)
            return 1
        if store.read(args.number) is not None:
            print("Toujours là : à reprendre à la main.", file=sys.stderr)
            return 1
        print(f"{args.number} effacé.")
    elif args.command == "purge":
        if args.dry_run:
            cutoff = retention_cutoff()
            gone = [number for number, received in store.stored() if received < cutoff]
        else:
            gone = purge_expired(store)
        verb = "à effacer" if args.dry_run else "effacé(s)"
        print("\n".join([*gone, f"{len(gone)} retour(s) {verb}"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
