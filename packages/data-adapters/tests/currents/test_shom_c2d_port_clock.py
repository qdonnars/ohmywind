# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The clock of the SHOM streams: the tide of the port ``build_shom_c2d.py`` writes.

Every SHOM hour is counted from high water at the reference port. The build
kept six constituents of a tide that holds more than thirty: against the
gauges (TICON-4, 2026 hour by hour) the hour of high water was then off by
more than 30 to 80 minutes one hour in twenty, and the streams with it.
"""

from __future__ import annotations

import importlib.util
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType, SimpleNamespace

import numpy as np

from openwind_data.currents.shom_c2d_registry import ShomC2dRegistry, _RefPortMeta

_SCRIPT = Path(__file__).resolve().parents[4] / "scripts" / "build_shom_c2d.py"

# A made-up Channel port: round figures, not an atlas's.
PORT = {
    "M2": (3.0, 180.0),
    "S2": (1.1, 230.0),
    "N2": (0.6, 160.0),
    "K2": (0.3, 228.0),
    "Nu2": (0.12, 155.0),
    "Mu2": (0.15, 200.0),
    "L2": (0.15, 190.0),
    "K1": (0.09, 95.0),
    "O1": (0.08, 350.0),
    "M4": (0.25, 280.0),
    "MS4": (0.17, 335.0),
    "MN4": (0.09, 255.0),
}


def _script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_shom_c2d", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _marc(constants: dict[str, tuple[float, float]]) -> SimpleNamespace:
    return SimpleNamespace(cell_at=lambda lat, lon: SimpleNamespace(h_constants=constants))


def _clock(constants: dict[str, tuple[float, float]], times: list[datetime]) -> np.ndarray:
    port = _RefPortMeta("port", 0.0, 0.0, "PM", constants)
    return ShomC2dRegistry._empty()._event_offsets_h(port, times)


def test_the_port_clock_is_the_tide_of_the_atlas() -> None:
    built = {
        name: (amp, phase)
        for name, (amp, phase) in _script().port_constants(_marc(PORT), 0.0, 0.0).items()
    }
    times = [datetime(2026, 1, 1, tzinfo=UTC) + timedelta(hours=7 * i) for i in range(400)]
    gap = _clock(built, times) - _clock(PORT, times)
    minutes = np.abs((gap + 6.21) % 12.42 - 6.21) * 60
    assert minutes.max() <= 5, f"high water off by up to {minutes.max():.0f} min"
