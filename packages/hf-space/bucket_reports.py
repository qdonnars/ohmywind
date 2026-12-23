# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Where this deployment keeps sailors' reports: a private Hugging Face bucket.

A storage bucket and not a dataset, for one reason. A dataset is a git
repository: deleting a file leaves it in the history, and rewriting the
history (``super_squash_history``) is a second, separate gesture over
everything. A bucket keeps no version, so a deletion is the end of the file,
which is what we promise to whoever quotes a report number.

One JSON file per report, named after its number. The Space's disk is not an
option: it is emptied at every restart.

Two settings turn it on, and either one missing leaves reports off:

- ``OPENWIND_REPORTS_BUCKET``: ``owner/name`` of the bucket, private.
- ``OPENWIND_REPORTS_TOKEN``: a fine-grained token that may write to that one
  bucket and to nothing else. Not ``HF_TOKEN``, which reads the atlases.
"""

from __future__ import annotations

import logging
import os
import tempfile
from collections.abc import Iterable, Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from openwind_api.reports import ReportStore, is_number

BUCKET_ENV = "OPENWIND_REPORTS_BUCKET"
TOKEN_ENV = "OPENWIND_REPORTS_TOKEN"

_PREFIX = "reports"

_logger = logging.getLogger(__name__)


def _path(number: str) -> str:
    if not is_number(number):
        raise ValueError("not a report number")
    return f"{_PREFIX}/{number}.json"


class BucketReportStore:
    """``ReportStore`` on a bucket. ``api`` is an ``HfApi``, a double in tests."""

    def __init__(self, bucket: str, api: Any) -> None:
        self._bucket = bucket
        self._api = api

    def _info(self, number: str) -> Any | None:
        found = self._api.get_bucket_paths_info(self._bucket, [_path(number)])
        return next(iter(found), None)

    def read(self, number: str) -> bytes | None:
        info = self._info(number)
        if info is None:
            return None
        # The library only downloads to a file. Gone with the directory.
        with tempfile.TemporaryDirectory(prefix="report-") as tmp:
            local = Path(tmp) / "report.json"
            self._api.download_bucket_files(
                self._bucket, [(info, local)], raise_on_missing_files=True
            )
            return local.read_bytes()

    def write(self, number: str, document: bytes) -> None:
        self._api.batch_bucket_files(self._bucket, add=[(document, _path(number))])

    def delete(self, number: str) -> bool:
        if self._info(number) is None:
            return False
        self._api.batch_bucket_files(self._bucket, delete=[_path(number)])
        return True

    def stored(self) -> Iterable[tuple[str, datetime]]:
        for item in self._api.list_bucket_tree(self._bucket, prefix=f"{_PREFIX}/", recursive=True):
            if item.type != "file":
                continue
            number = item.path.removeprefix(f"{_PREFIX}/").removesuffix(".json")
            # A report is written once, so the file's own date is the day it
            # was received: no need to open each one to apply the retention.
            received = item.uploaded_at or item.mtime
            if is_number(number) and received is not None:
                yield number, received


def report_store_from_env(environ: Mapping[str, str] | None = None) -> ReportStore | None:
    """The bucket these settings name, or None when they do not name one."""
    env = os.environ if environ is None else environ
    bucket = env.get(BUCKET_ENV, "").strip()
    token = env.get(TOKEN_ENV, "").strip()
    if not bucket and not token:
        return None
    if not bucket or not token:
        _logger.error("sailors' reports are OFF: %s and %s go together", BUCKET_ENV, TOKEN_ENV)
        return None
    # Imported here: a deployment without a bucket has no use for it.
    from huggingface_hub import HfApi
    from huggingface_hub.utils import disable_progress_bars

    disable_progress_bars()
    return BucketReportStore(bucket, HfApi(token=token))
