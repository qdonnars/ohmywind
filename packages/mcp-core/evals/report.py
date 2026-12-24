# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The comparison, for the pull request: quality first (higher is better), then cost (lower)."""

from __future__ import annotations

import json
import statistics
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from figures import PORT, WISH

OPTIONS = {
    "heure": "Quelle heure ?",
    "durée": "Combien de temps ?",
    "chemin": "Quel chemin ?",
    "arrivée": "Arriver à telle heure",
    "lieu": "Météo d'un lieu",
    "courant": "Courant d'un passage",
}
COSTS = {
    "read": ("Jetons lus", 0),
    "written": ("Jetons écrits", 0),
    "seconds": ("Temps (s)", 0),
    "calls": ("Appels d'outils", 1),
    "errors": ("Appels refusés ou en erreur", 1),
}
FIGURES = "chiffres attendus présents"
DIRECTION = "ne se trompe jamais de sens"
AT_SEA = "trajet en mer"
# Under this gap a cost is noise on a series of this size.
NOISE = 0.10


def grades(row: dict[str, Any]) -> dict[str, bool]:
    read = row["judge"] | row.get("hours", {})
    judged = {k: v["ok"] for k, v in read.items() if v["ok"] is not None}
    return row["auto"] | judged


def _score(rows: Iterable[dict[str, Any]], check: str | None = None) -> tuple[int, int]:
    if check == FIGURES:
        got = [ok for r in rows for ok in r.get("figures", {}).values()]
    else:
        got = [ok for r in rows for k, ok in grades(r).items() if check in (None, k)]
    return sum(got), len(got)


def _rows(rows: list[dict[str, Any]], version: str) -> list[dict[str, Any]]:
    return [r for r in rows if r["version"] == version]


def _verdict(rows: list[dict[str, Any]], check: str | None = None) -> str:
    (w0, n0), (w1, n1) = (_score(_rows(rows, v), check) for v in ("ref", "new"))
    if not n0 or not n1:
        return ""
    gap = w1 / n1 - w0 / n0
    # One answer more or less proves nothing, nor do a few points over a long series.
    if abs(gap) * min(n0, n1) <= 1.001 or abs(gap) < 0.05:
        return "égal"
    return "✅ mieux" if gap > 0 else "❌ moins bien"


def worse(rows: list[dict[str, Any]], question: str) -> bool:
    """Whether the new version lost ground on a check of this question, by any margin."""
    some = [r for r in rows if r["question"] == question]
    for check in {k for r in some for k in grades(r)}:
        (w0, n0), (w1, n1) = (_score(_rows(some, v), check) for v in ("ref", "new"))
        if n0 and n1 and w1 / n1 < w0 / n0:
            return True
    return False


def blocking(rows: list[dict[str, Any]]) -> list[str]:
    """What fails the job by itself, whatever the scores: a route ashore, trials without answer."""
    new = _rows(rows, "new")
    ashore = [r for r in new if r["auto"].get(AT_SEA) is False]
    silent = [r for r in rows if not any(r["answers"])]
    out = [f"{r['question']} : trajet calculé à travers la terre" for r in ashore]
    if len(silent) > 0.1 * len(rows):
        out.append(f"{len(silent)} essais sur {len(rows)} sans réponse : comparaison non valable")
    return out


def _reversed(rows: list[dict[str, Any]]) -> list[str]:
    """Every stream told the wrong way by the new version: the one dangerous mistake."""
    said = [(r, r["judge"].get(DIRECTION, {})) for r in _rows(rows, "new")]
    return [f"- {r['question']} : {v['why']}" for r, v in said if v.get("ok") is False]


def _line(name: str, rows: list[dict[str, Any]], check: str | None = None) -> str:
    cells = []
    for v in ("ref", "new"):
        won, of = _score(_rows(rows, v), check)
        share = f"{won / of:.0%} ({won}/{of})" if of and check == FIGURES else f"{won}/{of}"
        cells.append(share if of else "sans objet")
    return f"| {name} | {cells[0]} | {cells[1]} | {_verdict(rows, check)} |"


def report(rows: list[dict[str, Any]], ref: str = "Production", new: str = "Cette PR") -> str:
    out = [f"**Bloquant** : {p}" for p in blocking(rows)]
    if wrong := _reversed(rows):
        out += ["", f"## ⚠️ Courant annoncé à l'envers ({len(wrong)})", "", *wrong]
    out += ["", "## Qualité : plus haut = mieux ↑", ""]
    head = [f"| | {ref} | {new} | Verdict |", "|---|---|---|---|"]
    out += [
        *head,
        _line("**Tous les contrôles**", rows),
        _line("Sens du courant", rows, DIRECTION),
        _line("Horaire possible au port", rows, PORT),
        _line("Horaire conforme à la demande", rows, WISH),
        _line("Chiffres attendus présents", rows, FIGURES),
    ]
    for option, name in OPTIONS.items():
        some = [r for r in rows if r["option"] == option]
        if some:
            out.append(_line(name, some))
    out += ["", "<details><summary>Contrôle par contrôle</summary>", "", *head]
    checks: dict[str, None] = {}
    for r in rows:
        checks |= dict.fromkeys(grades(r))
    out += [_line(c, rows, c) for c in checks]
    out += ["", "</details>", "<details><summary>Question par question</summary>", "", *head]
    out += [
        _line(q, [r for r in rows if r["question"] == q])
        for q in dict.fromkeys(r["question"] for r in rows)
    ]
    out += ["", "</details>", "<details><summary>Chiffres attendus, par question</summary>", ""]
    out += head
    out += [
        _line(q, [r for r in rows if r["question"] == q], FIGURES)
        for q in dict.fromkeys(r["question"] for r in rows)
    ]
    out += ["", "</details>", "", "## Coût par question : plus bas = mieux ↓", ""]
    out += [f"| | {ref} | {new} | Écart | Verdict |", "|---|---|---|---|---|"]
    for key, (name, digits) in COSTS.items():
        a, b = (
            statistics.mean([r["cost"][key] for r in rows if r["version"] == v] or [0])
            for v in ("ref", "new")
        )
        gap = (b - a) / a if a else 0.0
        verdict = "égal" if abs(gap) < NOISE else "✅ mieux" if gap < 0 else "❌ moins bien"
        out.append(f"| {name} | {a:.{digits}f} | {b:.{digits}f} | {gap:+.0%} | {verdict} |")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    print(
        report(
            [json.loads(f.read_text()) for f in sorted(Path(sys.argv[1]).glob("*-*-[0-9].json"))]
        )
    )
