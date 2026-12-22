# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""The BSH archive job against an FTP server that fails, without network."""

from __future__ import annotations

import importlib.util
import json
import sys
from ftplib import error_perm
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location("bsh", ROOT / "scripts/archive_bsh_currents.py")
assert _spec and _spec.loader
bsh = importlib.util.module_from_spec(_spec)
sys.modules["bsh"] = bsh
_spec.loader.exec_module(bsh)

FILES = {
    "Nordsee": {"Current_db_2026121512_01.grb2.bz2": b"north"},
    "Ostsee": {},
    "Elbe": {
        "Current_AusAlt_2026121512_01.grb2.bz2": b"elbe-one",
        "Current_CuxBru_2026121512_01.grb2.bz2": b"elbe-two",
    },
}
OOPS = error_perm("500 OOPS: vsf_sysutil_bind")


class FakeServer:
    """Shared by every connection: ``failures[name]`` transfers still to refuse."""

    def __init__(self, failures: dict[str, int]) -> None:
        self.failures = failures
        self.connections = 0
        self.order: list[str] = []

    def connect(self) -> FakeFTP:
        self.connections += 1
        return FakeFTP(self)


class FakeFTP:
    def __init__(self, server: FakeServer) -> None:
        self.server = server
        self.dir = ""
        self.broken = False

    def voidcmd(self, _cmd: str) -> None: ...

    def close(self) -> None: ...

    def cwd(self, path: str) -> None:
        if self.broken:
            raise EOFError
        self.dir = path.rsplit("/", 1)[-1]

    def nlst(self) -> list[str]:
        return list(FILES[self.dir])

    def size(self, name: str) -> int:
        return len(FILES[self.dir][name])

    def retrbinary(self, cmd: str, write) -> None:
        name = cmd.removeprefix("RETR ")
        self.server.order.append(name)
        if self.server.failures.get(name, 0) > 0:
            self.server.failures[name] -= 1
            self.broken = True
            write(b"no")
            raise OOPS
        write(FILES[self.dir][name])


@pytest.fixture
def run(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    def _run(failures: dict[str, int]) -> tuple[int, FakeServer]:
        server = FakeServer(failures)
        monkeypatch.setattr(bsh, "_connect", server.connect)
        monkeypatch.setattr(bsh.time, "sleep", lambda _s: None)
        monkeypatch.setattr(bsh.Session.__init__, "__defaults__", ((0, 0, 0), lambda _s: None))
        code = bsh.main(["--archive-dir", str(tmp_path), "--areas", "db,AusAlt,CuxBru"])
        return code, server

    return _run


def _archived(tmp_path: Path) -> set[str]:
    lines = (tmp_path / "manifest.jsonl").read_text().splitlines()
    return {json.loads(line)["name"] for line in lines}


ALL = {name for files in FILES.values() for name in files}


def test_a_refused_transfer_is_retried_on_a_new_connection(run, tmp_path):
    code, server = run({"Current_AusAlt_2026121512_01.grb2.bz2": 2})
    assert code == 0
    assert _archived(tmp_path) == ALL
    assert server.connections == 3


def test_a_file_given_up_does_not_cost_the_others_and_leaves_no_partial(run, tmp_path):
    lost = "Current_AusAlt_2026121512_01.grb2.bz2"
    code, _ = run({lost: 99})
    assert code == 1
    assert _archived(tmp_path) == ALL - {lost}
    assert not list(tmp_path.rglob("*.part"))


def test_the_north_sea_goes_first(run):
    _, server = run({})
    assert server.order[0] == "Current_db_2026121512_01.grb2.bz2"


def test_a_dead_server_stops_the_run(run, monkeypatch):
    monkeypatch.setattr(bsh, "MAX_FAILURES_IN_A_ROW", 2)
    code, server = run({name: 99 for name in ALL})
    assert code == 1
    assert len(server.order) == 2 * 4
