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


def regional_model(hours: int = HOURS, empty_from: int | None = None) -> xr.Dataset:
    """The whole current of a finer model, 1 kt east (the tide) and 1 kt south."""
    start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
    time = [
        np.datetime64(start - timedelta(days=2) + timedelta(hours=h), "ns")
        for h in range(hours + 24)
    ]
    lat, lon = np.arange(41, 47, 0.02), np.arange(-16, -11, 0.02)
    data = {}
    for name, kt in (("uo", 1.0), ("vo", -1.0)):
        a = np.full((len(time), lat.size, lon.size), kt * KT, dtype=np.float32)
        a[:, :, lon > -12] = np.nan
        if empty_from is not None:
            a[empty_from + 24 :] = np.nan
        data[name] = (("time", "latitude", "longitude"), a)
    return xr.Dataset(data, {"time": time, "latitude": lat, "longitude": lon})


REGION = fgp.Regional("cmems_med", "regional", 42.0, 46.0, -11.5, (-15.0, -14.0))


@pytest.fixture
def served(monkeypatch):
    monkeypatch.setattr(fgp, "REGIONAL", ())

    def serve(ds: xr.Dataset, regional: xr.Dataset | Exception | None = None) -> None:
        def open_dataset(dataset_id: str, **_: object) -> xr.Dataset:
            if dataset_id != "regional":
                return ds
            if isinstance(regional, Exception):
                raise regional
            assert regional is not None
            return regional

        monkeypatch.setattr(copernicusmarine, "open_dataset", open_dataset)
        monkeypatch.setattr(fgp, "REGIONAL", (REGION,) if regional is not None else ())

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


def at(run, name: str, lat: float, lon: float) -> np.ndarray:
    rows = np.load(run / "rows.npy")
    row = rows[np.abs(LAT - lat).argmin(), np.abs(LON - lon).argmin()]
    return np.load(run / f"{name}.npy")[row]


def test_a_regional_model_gives_the_general_current_of_its_sea(tmp_path, served) -> None:
    served(model(), regional_model(hours=HOURS + 48))
    run = fgp.fetch(tmp_path)
    # Its current less the tide; the tide and the waves stay the global model's.
    assert (at(run, "slow", 44, -13) == [0, -1000, 500, 0]).all()
    assert (at(run, "tide", 44, -13) == [1000, 0]).all()
    # Outside, over its land, and west of the fade: the global model's.
    for lat, lon in ((48, -13), (44, -11.7), (44, -16)):
        assert (at(run, "slow", lat, lon) == [0, 2000, 500, 0]).all()
        assert at(run, "source", lat, lon) == 0
    halfway = at(run, "slow", 44, -14.5)[:, 1]
    assert (np.abs(halfway - 500) < 100).all()
    assert json.loads((run / "meta.json").read_text())["regional"] == ["cmems_med"]
    assert at(run, "source", 44, -13) == 1


def test_the_regional_model_hands_over_before_it_ends(tmp_path, served) -> None:
    served(model(), regional_model(empty_from=60))
    run = fgp.fetch(tmp_path)
    north = at(run, "slow", 44, -13)[:, 1]
    assert (north[: (60 - 24) // 3 - 1] == -1000).all()
    assert (np.diff(north) >= 0).all() and np.diff(north).max() < 500
    assert (north[60 // 3 :] == 2000).all()


def test_without_the_regional_model_the_first_run_goes_on_and_the_next_waits(
    tmp_path, served
) -> None:
    served(model(), RuntimeError("away"))
    run = fgp.fetch(tmp_path)
    assert (at(run, "slow", 44, -13) == [0, 2000, 500, 0]).all()
    assert json.loads((run / "meta.json").read_text())["regional"] == []
    with pytest.raises(RuntimeError, match="away"):
        fgp.fetch(tmp_path)
    assert (tmp_path / fgp.CURRENT_LINK).resolve() == run


def test_ice_over_a_few_cells_does_not_cost_the_forecast(tmp_path, served) -> None:
    ds = model()
    for name in ("vsdx", "vsdy"):
        ds[name][30:, 300, 100:110] = np.nan
    served(ds)
    run = fgp.fetch(tmp_path)
    assert json.loads((run / "meta.json").read_text())["last_h"] == 72
    rows, slow = (np.load(run / f"{n}.npy") for n in ("rows", "slow"))
    assert slow[rows[300, 105], 5].tolist() == [0, 2000, 500, 0]
    assert slow[rows[300, 105], 15].tolist() == [0, 2000, 0, 0]


def test_a_past_window_can_be_asked_for(tmp_path, served) -> None:
    served(model())
    since = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    meta = json.loads((fgp.fetch(tmp_path, since, 2) / "meta.json").read_text())
    assert (meta["start_unix"], meta["last_h"]) == (int(since.timestamp()), 48)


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


def test_a_delivery_cut_short_does_not_replace_a_longer_one(tmp_path, served) -> None:
    served(model())
    run = fgp.fetch(tmp_path)
    served(model(empty_from=60))
    with pytest.raises(RuntimeError, match="less than the run in place"):
        fgp.fetch(tmp_path)
    assert (tmp_path / fgp.CURRENT_LINK).resolve() == run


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
