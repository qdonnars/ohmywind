# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""What the evaluation announces, and that it runs nothing unless told to."""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location("evaluer", Path(__file__).with_name("evaluer.py"))
evaluer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(evaluer)


@pytest.fixture
def ready(tmp_path, monkeypatch):
    """A workstation with everything, where a command run is a failure."""
    (tmp_path / "land_mask.npz").touch()
    for name in ("MARC_ATLAS_DIR", "SHOM_C2D_DIR", "LAND_MASK_DIR"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setattr(evaluer.shutil, "which", lambda command: command)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail(f"lancé : {a}"))


def test_every_question_of_the_set_is_counted() -> None:
    text = (evaluer.EVALS / "questions.py").read_text(encoding="utf-8")
    found = evaluer.questions()
    assert len(found) == len(set(found)) == text.count("\n    Question(")


def test_the_cost_is_said_and_nothing_runs(ready, capsys) -> None:
    one = evaluer.questions()[0]
    assert evaluer.main(["--only", one]) == 0
    assert "4 réponses de l'assistant, jusqu'à 10" in capsys.readouterr().out


def test_nothing_runs_without_the_atlases(ready, monkeypatch, capsys) -> None:
    monkeypatch.delenv("MARC_ATLAS_DIR")
    assert evaluer.main(["--lancer"]) == 1
    assert "MARC_ATLAS_DIR" in capsys.readouterr().out


def test_an_unknown_question_is_refused(ready) -> None:
    with pytest.raises(SystemExit):
        evaluer.main(["--only", "nulle-part"])
