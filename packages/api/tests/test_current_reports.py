# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Sailors' reports on the currents: what is accepted, kept, and erased."""

from __future__ import annotations

import asyncio
import copy
import gzip
import json
import threading
import time
from datetime import UTC, datetime, timedelta

import pytest
from starlette.testclient import TestClient

from openwind_api import reports
from openwind_api.app import create_app
from openwind_api.errors import RequestError
from openwind_api.reports import FileReportStore, ReportDesk, parse_report, purge_expired
from openwind_api.security import DailyCap
from openwind_api.services import Services
from openwind_api.settings import Settings

URL = "/api/v1/currents/reports"
NOW = datetime.now(UTC).replace(second=0, microsecond=0)
AT = NOW - timedelta(hours=2)


def _iso(when: datetime) -> str:
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def _report(**changes) -> dict:
    report = {
        "v": 1,
        "number": "7K2-QF4",
        "lat": 48.04,
        "lon": -4.73,
        "at": _iso(AT),
        "answers": {
            "current": "opposite",
            "turn": "earlier",
            "turn_gap": "over_1h",
            "method": "log_and_gps",
            "speed_kn": 2.5,
            "note": "Au milieu du raz",
        },
        "announced": {
            "speed_kn": 3.8,
            "direction_to_deg": 350,
            "source": "shom_c2d_560_raz_de_sein",
            "atlas_version": None,
            "loaded_at": _iso(AT),
            "origin": "displayed",
            "turn_at": _iso(AT - timedelta(hours=4)),
        },
        "series": {
            "start": _iso(AT - timedelta(hours=6)),
            "speed_kn": [1.0] * 13,
            "direction_to_deg": [350] * 12 + [None],
        },
        "app_version": "1.16.3",
        "lang": "fr",
    }
    report.update(changes)
    return report


UNKNOWN = {
    "announced": None,
    "series": None,
    "answers": {"seen": "strong", "toward": "NW", "method": "by_eye"},
}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(Settings(reports_dir=tmp_path))) as c:
        yield c


def _codes(resp) -> tuple[int, str | None]:
    return resp.status_code, resp.json().get("code")


# -------------------------------------------------------------------- route


def test_a_report_is_stored_and_a_second_send_changes_nothing(client, tmp_path) -> None:
    first = client.post(URL, json=_report())
    assert first.status_code == 201
    assert first.json() == {"number": "7K2-QF4"}
    kept = (tmp_path / "7K2-QF4.json").read_bytes()

    again = client.post(URL, json=_report())
    assert again.status_code == 200
    assert [p.name for p in tmp_path.iterdir()] == ["7K2-QF4.json"]
    assert (tmp_path / "7K2-QF4.json").read_bytes() == kept


def test_another_report_under_a_taken_number_is_a_conflict(client, tmp_path) -> None:
    client.post(URL, json=_report())
    kept = (tmp_path / "7K2-QF4.json").read_bytes()
    resp = client.post(URL, json=_report(lat=47.0))
    assert _codes(resp) == (409, "report_number_taken")
    assert (tmp_path / "7K2-QF4.json").read_bytes() == kept


def test_what_is_kept_is_the_report_and_nothing_of_the_caller(client, tmp_path) -> None:
    client.post(URL, json=_report(), headers={"X-Forwarded-For": "203.0.113.7"})
    text = (tmp_path / "7K2-QF4.json").read_text()
    assert "203.0.113" not in text
    document = json.loads(text)
    assert set(document) == {"received_at", "report"}
    assert set(document["report"]) == set(_report())


def test_a_place_with_no_announced_value(client) -> None:
    assert client.post(URL, json=_report(**UNKNOWN)).status_code == 201


def test_without_a_store_the_route_says_so() -> None:
    with TestClient(create_app(Settings())) as c:
        assert _codes(c.post(URL, json=_report())) == (503, "reports_unavailable")
        assert c.get("/healthz").json()["current_reports"] is False


def test_health_says_reports_have_somewhere_to_go(client) -> None:
    assert client.get("/healthz").json()["current_reports"] is True


def test_the_ceiling_holds_after_decompression(client) -> None:
    body = json.dumps(_report() | {"pad": "x" * 200_000}).encode()
    resp = client.post(URL, content=gzip.compress(body), headers={"Content-Encoding": "gzip"})
    assert _codes(resp) == (413, "body_too_large")


def test_the_day_is_capped_per_network(client, tmp_path) -> None:
    client.app.state.report_cap = DailyCap(max_per_day=2)
    numbers = ["AAA-AAA", "AAA-AAB", "AAA-AAC"]
    codes = [client.post(URL, json=_report(number=n)).status_code for n in numbers]
    assert codes == [201, 201, 429]
    resp = client.post(URL, json=_report(number="AAA-AAD"))
    assert resp.json()["retry_after"] > 3600
    # Another network is not held back by the first.
    assert (
        client.post(
            URL, json=_report(number="AAA-AAD"), headers={"X-Forwarded-For": "198.51.100.9"}
        )
    ).status_code == 201


def test_the_cap_holds_no_address() -> None:
    cap = DailyCap()
    cap.check({"type": "http", "headers": [], "client": ("203.0.113.7", 1)})
    assert "203.0.113" not in repr(vars(cap)) + repr(list(cap._counter._hits))


# --------------------------------------------------------------- validation


def _with(path: str, value) -> dict:
    body = copy.deepcopy(_report())
    target = body
    *parents, last = path.split(".")
    for name in parents:
        target = target[name]
    target[last] = value
    return body


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("v", 2),
        ("v", True),
        ("number", "7K2QF4"),
        ("number", "7K0-QF4"),  # 0 reads as O
        ("number", "../-..."),
        ("lat", 91),
        ("lat", "48.04"),
        ("lat", True),
        ("lon", None),
        ("lon", 10**400),
        ("at", "2026-12-23T10:00:00"),  # no offset
        ("at", _iso(NOW + timedelta(hours=1))),
        ("at", _iso(NOW - timedelta(days=40))),
        ("app_version", "1.16"),
        ("lang", "pt"),
        ("answers", {}),
        ("answers", {"method": "by_eye"}),  # nothing on the current itself
        ("answers.current", "faster"),
        ("answers.current", ["weaker"]),
        ("answers.turn", "on_time"),  # with a turn_gap
        ("answers.speed_kn", -1),
        ("answers.speed_kn", 25),
        ("answers.note", "x" * 501),
        ("answers.seen", "strong"),
        ("announced.speed_kn", None),
        ("announced.direction_to_deg", 361),
        ("announced.source", "a b"),
        ("announced.source", "x" * 81),
        ("announced.origin", "guessed"),
        ("announced.loaded_at", _iso(NOW + timedelta(days=1))),
        ("series.speed_kn", [1.0] * 14),
        ("series.speed_kn", [1.0] * 12),
        ("series.direction_to_deg", ["N"] * 13),
        ("series.start", _iso(AT - timedelta(hours=9))),
        # What must never be stored is refused, not dropped in silence.
        ("position", [48.0, -4.0]),
        ("device_id", "abc"),
        ("answers.boat", "x"),
    ],
)
def test_a_report_out_of_the_schema_is_refused(client, tmp_path, path, value) -> None:
    resp = client.post(URL, content=json.dumps(_with(path, value)))
    assert _codes(resp) == (422, "invalid_report")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("body", [b"", b"{", b"\xff", b"[" * 20_000, b'{"lat": NaN}'])
def test_a_body_that_is_not_json_is_refused(client, body) -> None:
    resp = client.post(URL, content=body)
    assert resp.status_code in {413, 422}
    assert resp.json()["code"] in {"invalid_json", "body_too_large"}


def test_a_comparison_needs_something_to_compare_with() -> None:
    with pytest.raises(RequestError):
        parse_report(json.dumps(_report(announced=None, series=None)).encode())


def test_a_note_loses_its_control_characters() -> None:
    body = json.dumps(_with("answers.note", " vu\x1b[31m \u202eau bord\nen dérive "))
    _, report = parse_report(body.encode())
    assert report["answers"]["note"] == "vu [31m  au bord\nen dérive"


# ---------------------------------------------------------------- retention


def test_reports_are_erased_after_twelve_months(tmp_path) -> None:
    store = FileReportStore(tmp_path)
    for number, received in (
        ("AAA-AAA", "2025-12-22T23:00:00Z"),
        ("BBB-BBB", "2025-12-24T00:00:00Z"),
    ):
        store.write(number, json.dumps({"received_at": received, "report": {}}).encode())
    assert purge_expired(store, datetime(2026, 12, 23, tzinfo=UTC)) == ["AAA-AAA"]
    assert [n for n, _ in store.stored()] == ["BBB-BBB"]
    assert reports.retention_cutoff(datetime(2028, 2, 29, tzinfo=UTC)).day == 28


def test_the_server_applies_the_retention_on_its_own(tmp_path) -> None:
    old = {"received_at": "2020-01-01T00:00:00Z", "report": {}}
    FileReportStore(tmp_path).write("AAA-AAA", json.dumps(old).encode())
    with TestClient(create_app(Settings(reports_dir=tmp_path))):
        deadline = time.monotonic() + 5
        while list(tmp_path.iterdir()) and time.monotonic() < deadline:
            time.sleep(0.02)
    assert list(tmp_path.iterdir()) == []


def test_erasing_by_number(tmp_path) -> None:
    store = FileReportStore(tmp_path)
    store.write("AAA-AAA", b"{}")
    assert store.delete("AAA-AAA") is True
    assert store.delete("AAA-AAA") is False
    with pytest.raises(ValueError):
        store.delete("../../etc")


# ------------------------------------------------------- a store in trouble


class _Stuck:
    """A store whose host stopped answering."""

    def __init__(self) -> None:
        self.release = threading.Event()

    def read(self, number: str) -> bytes | None:
        self.release.wait(10)
        return None

    def write(self, number: str, document: bytes) -> None: ...

    def delete(self, number: str) -> bool:
        return False

    def stored(self):
        return []


async def test_a_store_that_hangs_costs_its_callers_a_refusal_and_no_one_else() -> None:
    store = _Stuck()
    desk = ReportDesk(store, deadline_s=0.1, max_waiting=2)
    ticks = 0

    async def others() -> None:
        nonlocal ticks
        while True:
            ticks += 1
            await asyncio.sleep(0.005)

    loop_user = asyncio.create_task(others())
    try:
        started = time.monotonic()
        outcomes = await asyncio.gather(*(desk.submit(f"AAA-AA{c}", {}) for c in "ABCD"))
        assert outcomes == ["failed"] * 4
        assert time.monotonic() - started < 1
        assert ticks > 5
    finally:
        loop_user.cancel()
        store.release.set()
        desk.close()


def test_a_store_that_fails_answers_503(tmp_path) -> None:
    class Broken(_Stuck):
        def read(self, number: str) -> bytes | None:
            raise OSError("disk full")

    services = Services.from_settings(Settings(), reports=Broken())
    with TestClient(create_app(Settings(), services=services)) as c:
        resp = c.post(URL, json=_report())
        assert _codes(resp) == (503, "report_not_stored")
        assert "disk" not in resp.text
        assert c.get("/api/v1/archetypes").status_code == 200


def test_two_simultaneous_sends_keep_one_report(tmp_path) -> None:
    async def both() -> list[str]:
        desk = ReportDesk(FileReportStore(tmp_path))
        try:
            return await asyncio.gather(
                *(desk.submit("AAA-AAA", {"n": 1}) for _ in range(3)),
                desk.submit("AAA-AAA", {"n": 2}),
            )
        finally:
            desk.close()

    assert asyncio.run(both()) == ["stored", "already_stored", "already_stored", "number_taken"]
