# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The parts of the global current, from a stand-in of Copernicus to our files."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta

import copernicusmarine
import numpy as np
import pytest
import xarray as xr
from openwind_data.currents.surface import GlobalParts

import fetch_global_parts as fgp

HOURS = 73
LAT = np.linspace(40.0, 50.0, 400)
LON = np.linspace(-20.0, -10.0, 300)
KT = 0.514444


def model(hours: int = HOURS, empty_from: int | None = None) -> xr.Dataset:
    """Tide 1 kt east, general 2 kt north, waves 0.5 kt east; land in one corner,
    a strait the wave model does not cover next to it."""
    start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
    time = [
        np.datetime64(start - timedelta(days=1) + timedelta(hours=h), "ns") for h in range(hours)
    ]
    value = {"utide": 1.0, "vtide": 0.0, "uo": 0.0, "vo": 2.0, "vsdx": 0.5, "vsdy": 0.0}
    data = {}
    for name, kt in value.items():
        a = np.full((hours, LAT.size, LON.size), kt * KT, dtype=np.float32)
        a[:, :20, :20] = np.nan
        if name.startswith("vsd"):
            a[:, :20, 20:40] = np.nan
        if empty_from is not None:
            a[empty_from:] = np.nan
        data[name] = (("time", "latitude", "longitude"), a)
    return xr.Dataset(data, {"time": time, "latitude": LAT, "longitude": LON})


@pytest.fixture
def served(monkeypatch):
    def serve(ds: xr.Dataset) -> None:
        monkeypatch.setattr(copernicusmarine, "open_dataset", lambda **_: ds)

    return serve


def test_each_part_is_written_as_the_model_gives_it(tmp_path, served) -> None:
    served(model())
    run = fgp.fetch(tmp_path)
    assert (tmp_path / fgp.CURRENT_LINK).resolve() == run
    rows, tide, slow = (np.load(run / f"{n}.npy") for n in ("rows", "tide", "slow"))
    assert tide.shape == (LAT.size * LON.size - 400, HOURS, 2)
    assert (rows[:20, :20] == -1).all()
    assert (tide == [1000, 0]).all()
    assert (slow[rows[200, 200]] == [0, 2000, 500, 0]).all()
    # No wave model in the strait: its current stays, without the drift.
    assert (slow[rows[5, 30]] == [0, 2000, 0, 0]).all()
    assert GlobalParts(tmp_path / fgp.CURRENT_LINK).status["loaded"]


def test_an_empty_end_of_forecast_is_not_still_water(tmp_path, served) -> None:
    served(model(empty_from=60))
    run = fgp.fetch(tmp_path)
    assert json.loads((run / "meta.json").read_text())["last_h"] == 57


def test_a_failure_keeps_the_run_in_place(tmp_path, served) -> None:
    served(model())
    run = fgp.fetch(tmp_path)
    served(model(empty_from=12))
    with pytest.raises(RuntimeError, match="complete hours"):
        fgp.fetch(tmp_path)
    assert (tmp_path / fgp.CURRENT_LINK).resolve() == run
    assert not list(tmp_path.glob(".run-*"))


def test_what_a_stopped_run_left_is_cleared(tmp_path, served) -> None:
    (tmp_path / ".run-20260101T000000").mkdir()
    served(model())
    fgp.fetch(tmp_path)
    assert not list(tmp_path.glob(".run-*"))


def test_without_an_account_nothing_is_fetched(tmp_path, monkeypatch, caplog) -> None:
    monkeypatch.delenv(fgp.USERNAME_ENV, raising=False)
    monkeypatch.delenv(fgp.PASSWORD_ENV, raising=False)
    assert fgp.GlobalPartsRefresher.from_env(tmp_path) is None
    assert "no Copernicus Marine account" in caplog.text


def test_an_account_pasted_with_its_quotes_still_works(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv(fgp.USERNAME_ENV, " sailor ")
    monkeypatch.setenv(fgp.PASSWORD_ENV, '"a\'b"')
    assert fgp.GlobalPartsRefresher.from_env(tmp_path) is not None
    assert os.environ[fgp.USERNAME_ENV] == "sailor"
    assert os.environ[fgp.PASSWORD_ENV] == "a'b"
