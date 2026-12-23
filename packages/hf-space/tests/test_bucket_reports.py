# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Sailors' reports in the bucket, against a double of the Hub's client.

No request leaves: the double keeps the files in a dictionary and has the
signatures of ``HfApi``, which the last test compares with the real ones.
"""

from __future__ import annotations

import inspect
import json
import pathlib
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from openwind_api.reports import ReportDesk, purge_expired

import bucket_reports
from bucket_reports import BucketReportStore, report_store_from_env

_HF_DIR = pathlib.Path(__file__).parents[1].resolve()

BUCKET = "someone/reports"


class FakeHub:
    def __init__(self) -> None:
        self.files: dict[str, tuple[bytes, datetime]] = {}
        self.now = datetime.now(UTC)

    def _file(self, path: str) -> SimpleNamespace:
        return SimpleNamespace(type="file", path=path, uploaded_at=self.files[path][1], mtime=None)

    def get_bucket_paths_info(self, bucket_id, paths):
        assert bucket_id == BUCKET
        return iter([self._file(p) for p in paths if p in self.files])

    def download_bucket_files(self, bucket_id, files, *, raise_on_missing_files=False):
        for info, local in files:
            pathlib.Path(local).write_bytes(self.files[info.path][0])

    def batch_bucket_files(self, bucket_id, *, add=None, delete=None):
        assert bucket_id == BUCKET
        for content, path in add or []:
            self.files[path] = (content, self.now)
        for path in delete or []:
            del self.files[path]

    def list_bucket_tree(self, bucket_id, prefix=None, *, recursive=None):
        yield SimpleNamespace(type="directory", path="reports")
        yield from [self._file(p) for p in self.files if p.startswith(prefix)]


async def test_a_report_goes_in_once_and_comes_out_for_good() -> None:
    hub = FakeHub()
    store = BucketReportStore(BUCKET, hub)
    desk = ReportDesk(store)
    try:
        assert await desk.submit("7K2-QF4", {"note": "é"}) == "stored"
        assert await desk.submit("7K2-QF4", {"note": "é"}) == "already_stored"
        assert await desk.submit("7K2-QF4", {"note": "e"}) == "number_taken"
    finally:
        desk.close()
    assert list(hub.files) == ["reports/7K2-QF4.json"]
    assert json.loads(store.read("7K2-QF4"))["report"] == {"note": "é"}
    assert store.delete("7K2-QF4") is True
    assert store.delete("7K2-QF4") is False
    assert hub.files == {}


def test_the_retention_reads_the_dates_of_the_files() -> None:
    hub = FakeHub()
    store = BucketReportStore(BUCKET, hub)
    hub.now = datetime(2025, 1, 1, tzinfo=UTC)
    store.write("AAA-AAA", b"{}")
    hub.now = datetime(2026, 6, 1, tzinfo=UTC)
    store.write("BBB-BBB", b"{}")
    # Something else in the bucket is not ours to erase.
    hub.files["reports/readme.json"] = (b"{}", datetime(2020, 1, 1, tzinfo=UTC))
    assert purge_expired(store, datetime(2026, 12, 23, tzinfo=UTC)) == ["AAA-AAA"]
    assert set(hub.files) == {"reports/BBB-BBB.json", "reports/readme.json"}


def test_a_number_never_becomes_another_path() -> None:
    store = BucketReportStore(BUCKET, FakeHub())
    with pytest.raises(ValueError):
        store.read("../../x")


def test_off_without_both_settings(caplog) -> None:
    assert report_store_from_env({}) is None
    assert not caplog.records
    assert report_store_from_env({bucket_reports.BUCKET_ENV: BUCKET}) is None
    assert "OFF" in caplog.text


def test_the_atlas_token_is_never_used_for_the_reports() -> None:
    env = {bucket_reports.BUCKET_ENV: BUCKET, "HF_TOKEN": "hf_atlas"}
    assert report_store_from_env(env) is None


def test_on_with_both_settings() -> None:
    env = {bucket_reports.BUCKET_ENV: BUCKET, bucket_reports.TOKEN_ENV: "hf_x"}
    store = report_store_from_env(env)
    assert isinstance(store, BucketReportStore)


def test_the_double_has_the_real_client_s_signatures() -> None:
    from huggingface_hub import HfApi

    for name in (
        "get_bucket_paths_info",
        "download_bucket_files",
        "batch_bucket_files",
        "list_bucket_tree",
    ):
        real = inspect.signature(getattr(HfApi, name)).parameters
        for arg, parameter in inspect.signature(getattr(FakeHub, name)).parameters.items():
            assert real[arg].kind is parameter.kind, (name, arg)


def test_the_image_carries_the_store() -> None:
    assert "bucket_reports.py" in (_HF_DIR / "Dockerfile").read_text()
