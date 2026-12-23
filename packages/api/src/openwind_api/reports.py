# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""What sailors report about a current: what a report may hold, and where it goes.

A report says what someone saw at one place and one hour, next to what the
app announced there. It never changes a value nor a level of confidence: it
tells us where to look.

Three pieces, none of which knows about a host:

- ``parse_report`` turns an untrusted body into the dictionary that is kept.
  Closed lists, bounds, and no unknown field: a client that adds a position or
  an identifier is refused rather than stored.
- ``ReportStore`` is the four operations a place to keep them must offer.
  ``FileReportStore`` is a directory, for development and tests. The deployment
  brings its own (``packages/hf-space/bucket_reports.py``).
- ``ReportDesk`` stands between the event loop and the store: one thread, a
  short queue, a deadline. A store that hangs costs the reports waiting on it
  a 503 and nothing to anyone else.

The number (``7K2-QF4``) is drawn by the client. It is the key of the report,
which is what makes a send safe to repeat, and the only handle its author has
on it: nothing else in a report leads to a person.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import re
from collections.abc import Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, Protocol

from openwind_api.errors import RequestError

_logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1

# A real report weighs about 1.5 KB. The body is measured here, after
# decompression, so a small compressed one cannot expand past it.
MAX_REPORT_BYTES = 16 * 1024
MAX_NOTE_CHARS = 500
MAX_SOURCE_CHARS = 80
MAX_ATLAS_VERSION_CHARS = 64

# Months kept, then erased. Said on the privacy page: change both together.
RETENTION_MONTHS = 12

# The page offers today and yesterday; a report made at sea waits on the phone
# for a network, four weeks at most (``MAX_AGE_MS`` in the web app).
MAX_OBSERVATION_AGE = timedelta(days=31)
# A phone's clock may run a little fast.
CLOCK_SKEW = timedelta(minutes=10)

# No 0, O, 1, I or L: a number is read aloud and copied by hand.
NUMBER_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
_NUMBER = re.compile(rf"[{NUMBER_ALPHABET}]{{3}}-[{NUMBER_ALPHABET}]{{3}}")

COMPARED = frozenset({"as_announced", "weaker", "stronger", "opposite"})
SEEN = frozenset({"almost_none", "some", "strong"})
TOWARD = frozenset({"N", "NE", "E", "SE", "S", "SW", "W", "NW"})
TURN = frozenset({"on_time", "earlier", "later"})
TURN_GAP = frozenset({"under_1h", "over_1h"})
METHOD = frozenset({"log_and_gps", "by_eye", "at_anchor"})
ORIGIN = frozenset({"displayed", "recomputed"})
LANGS = frozenset({"fr", "en", "de", "it", "es"})

MAX_CURRENT_KN = 20.0
# Six hours either side of the observation, on the hour.
MAX_SERIES_STEPS = 13

_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/+-]*")
_APP_VERSION = re.compile(r"\d{1,3}\.\d{1,3}\.\d{1,3}")


# ---------------------------------------------------------------- validation


def _refuse(message: str) -> RequestError:
    return RequestError(message, "invalid_report")


def _reject_constant(name: str) -> float:
    raise ValueError(f"{name} is not JSON")


def _object(value: Any, name: str, allowed: Iterable[str]) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise _refuse(f"{name} must be an object")
    if set(value) - set(allowed):
        # The names are not echoed: they are the caller's text.
        raise _refuse(f"{name} holds an unknown field")
    return value


def _number(value: Any, name: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise _refuse(f"{name} must be a number")
    # The range first: an integer too large for a float would make isfinite raise.
    if not low <= value <= high or not math.isfinite(value):
        raise _refuse(f"{name} must be between {low:g} and {high:g}")
    return float(value)


def _choice(value: Any, name: str, allowed: frozenset[str]) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise _refuse(f"{name} must be one of {', '.join(sorted(allowed))}")
    return value


def _label(value: Any, name: str, max_chars: int) -> str:
    if not isinstance(value, str) or len(value) > max_chars or not _LABEL.fullmatch(value):
        raise _refuse(f"{name} is not a valid label")
    return value


def _instant(value: Any, name: str) -> datetime:
    if not isinstance(value, str) or len(value) > 40:
        raise _refuse(f"{name} must be an ISO 8601 date with an offset")
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            raise ValueError("naive")
        return parsed.astimezone(UTC)
    except (ValueError, OverflowError) as exc:
        raise _refuse(f"{name} must be an ISO 8601 date with an offset") from exc


def _utc(when: datetime) -> str:
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def _note(value: Any) -> str:
    if not isinstance(value, str) or len(value) > MAX_NOTE_CHARS:
        raise _refuse(f"answers.note must be a text of {MAX_NOTE_CHARS} characters at most")
    # Control characters have no place in a note and would reach a terminal
    # when the reports are listed. ``isprintable`` also drops the separators
    # and the direction overrides that make a line read as another, and the
    # lone surrogates that could not be written.
    return "".join(c if c.isprintable() or c == "\n" else " " for c in value).strip()


_ANSWERS = ("current", "seen", "toward", "turn", "turn_gap", "method", "speed_kn", "note")


def _answers(value: Any, *, announced: bool) -> dict[str, Any]:
    raw = _object(value, "answers", _ANSWERS)
    out: dict[str, Any] = {}
    for name, allowed in (
        ("current", COMPARED),
        ("seen", SEEN),
        ("toward", TOWARD),
        ("turn", TURN),
        ("turn_gap", TURN_GAP),
        ("method", METHOD),
    ):
        if name in raw:
            out[name] = _choice(raw[name], f"answers.{name}", allowed)
    if "speed_kn" in raw:
        out["speed_kn"] = _number(raw["speed_kn"], "answers.speed_kn", 0, MAX_CURRENT_KN)
    if "note" in raw:
        note = _note(raw["note"])
        if note:
            out["note"] = note
    if not {"current", "seen", "turn"} & set(out):
        raise _refuse("answers must say something of the current or of its turn")
    if not announced and {"current", "turn", "turn_gap"} & set(out):
        raise _refuse("answers compare with an announced value that is missing")
    if announced and {"seen", "toward"} & set(out):
        raise _refuse("answers.seen is for a place with no announced value")
    if "turn_gap" in out and out.get("turn") not in {"earlier", "later"}:
        raise _refuse("answers.turn_gap goes with an earlier or a later turn")
    return out


_ANNOUNCED = (
    "speed_kn",
    "direction_to_deg",
    "source",
    "atlas_version",
    "loaded_at",
    "origin",
    "turn_at",
)


def _announced(value: Any, now: datetime) -> dict[str, Any]:
    raw = _object(value, "announced", _ANNOUNCED)
    loaded_at = _instant(raw.get("loaded_at"), "announced.loaded_at")
    if loaded_at > now + CLOCK_SKEW:
        raise _refuse("announced.loaded_at is in the future")
    out: dict[str, Any] = {
        "speed_kn": _number(raw.get("speed_kn"), "announced.speed_kn", 0, MAX_CURRENT_KN),
        "direction_to_deg": _number(
            raw.get("direction_to_deg"), "announced.direction_to_deg", 0, 360
        ),
        "source": _label(raw.get("source"), "announced.source", MAX_SOURCE_CHARS),
        "loaded_at": _utc(loaded_at),
        "origin": _choice(raw.get("origin"), "announced.origin", ORIGIN),
    }
    if raw.get("atlas_version") is not None:
        out["atlas_version"] = _label(
            raw["atlas_version"], "announced.atlas_version", MAX_ATLAS_VERSION_CHARS
        )
    if raw.get("turn_at") is not None:
        out["turn_at"] = _utc(_instant(raw["turn_at"], "announced.turn_at"))
    return out


def _column(value: Any, name: str, steps: int, high: float) -> list[float | None]:
    if not isinstance(value, list) or len(value) != steps:
        raise _refuse(f"{name} must hold one value per hour of the series")
    return [None if v is None else _number(v, name, 0, high) for v in value]


def _series(value: Any, observed_at: datetime) -> dict[str, Any]:
    raw = _object(value, "series", ("start", "speed_kn", "direction_to_deg"))
    start = _instant(raw.get("start"), "series.start")
    speeds = raw.get("speed_kn")
    if not isinstance(speeds, list) or not 1 <= len(speeds) <= MAX_SERIES_STEPS:
        raise _refuse(f"series.speed_kn must hold 1 to {MAX_SERIES_STEPS} values")
    steps = len(speeds)
    span = timedelta(hours=6)
    if start < observed_at - span or start + timedelta(hours=steps - 1) > observed_at + span:
        raise _refuse("series must stay within six hours of the observation")
    return {
        "start": _utc(start),
        "step_minutes": 60,
        "speed_kn": _column(speeds, "series.speed_kn", steps, MAX_CURRENT_KN),
        "direction_to_deg": _column(
            raw.get("direction_to_deg"), "series.direction_to_deg", steps, 360
        ),
    }


_REPORT = (
    "v",
    "number",
    "lat",
    "lon",
    "at",
    "answers",
    "announced",
    "series",
    "app_version",
    "lang",
)


def parse_report(body: bytes, *, now: datetime | None = None) -> tuple[str, dict[str, Any]]:
    """The number and the content of a report, or a ``RequestError``.

    What comes back is rebuilt field by field, never the caller's own object:
    the store holds what this function names, and nothing else.
    """
    now = datetime.now(UTC) if now is None else now
    if len(body) > MAX_REPORT_BYTES:
        raise RequestError(
            f"report too large (max {MAX_REPORT_BYTES // 1024} KB)", "body_too_large", status=413
        )
    try:
        payload = json.loads(body, parse_constant=_reject_constant)
    except (ValueError, RecursionError) as exc:
        raise RequestError("invalid JSON body", "invalid_json") from exc

    raw = _object(payload, "report", _REPORT)
    if raw.get("v") != SCHEMA_VERSION or isinstance(raw.get("v"), bool):
        raise _refuse(f"v must be {SCHEMA_VERSION}")
    number = raw.get("number")
    if not isinstance(number, str) or not is_number(number):
        raise _refuse("number must look like 7K2-QF4")
    at = _instant(raw.get("at"), "at")
    if at > now + CLOCK_SKEW:
        raise _refuse("at is in the future")
    if at < now - MAX_OBSERVATION_AGE:
        raise _refuse("at is too old")
    app_version = raw.get("app_version")
    if not isinstance(app_version, str) or not _APP_VERSION.fullmatch(app_version):
        raise _refuse("app_version must look like 1.2.3")

    announced = None if raw.get("announced") is None else _announced(raw["announced"], now)
    report: dict[str, Any] = {
        "v": SCHEMA_VERSION,
        "number": number,
        "lat": round(_number(raw.get("lat"), "lat", -90, 90), 5),
        "lon": round(_number(raw.get("lon"), "lon", -180, 180), 5),
        "at": _utc(at),
        "answers": _answers(raw.get("answers"), announced=announced is not None),
        "announced": announced,
        "app_version": app_version,
        "lang": _choice(raw.get("lang"), "lang", LANGS),
    }
    if raw.get("series") is not None:
        if announced is None:
            raise _refuse("series goes with an announced value")
        report["series"] = _series(raw["series"], at)
    return number, report


# ------------------------------------------------------------------- storage


class ReportStore(Protocol):
    """Somewhere to keep reports, one document per number.

    Blocking calls: ``ReportDesk`` runs them on its own thread. ``delete`` must
    erase for good, with no history left behind: a sailor who quotes a number
    is promised that the report is gone.
    """

    def read(self, number: str) -> bytes | None: ...

    def write(self, number: str, document: bytes) -> None: ...

    def delete(self, number: str) -> bool: ...

    def stored(self) -> Iterable[tuple[str, datetime]]:
        """Every number kept, with when it was received."""
        ...


def is_number(text: str) -> bool:
    """Whether ``text`` is a report number, and so safe to name a file with."""
    return _NUMBER.fullmatch(text) is not None


class FileReportStore:
    """A directory, one JSON file per report. For development and tests."""

    def __init__(self, directory: Path) -> None:
        self._dir = directory

    def _path(self, number: str) -> Path:
        if not is_number(number):
            raise ValueError("not a report number")
        return self._dir / f"{number}.json"

    def read(self, number: str) -> bytes | None:
        try:
            return self._path(number).read_bytes()
        except FileNotFoundError:
            return None

    def write(self, number: str, document: bytes) -> None:
        path = self._path(number)
        self._dir.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".partial")
        partial.write_bytes(document)
        os.replace(partial, path)

    def delete(self, number: str) -> bool:
        path = self._path(number)
        existed = path.exists()
        path.unlink(missing_ok=True)
        return existed

    def stored(self) -> Iterable[tuple[str, datetime]]:
        for path in sorted(self._dir.glob("*.json")):
            if is_number(path.stem):
                received = json.loads(path.read_bytes())["received_at"]
                yield path.stem, datetime.fromisoformat(received)


def retention_cutoff(now: datetime | None = None) -> datetime:
    """Reports received before this are past their twelve months."""
    now = datetime.now(UTC) if now is None else now
    # 29 February has no twin the year before.
    day = 28 if (now.month, now.day) == (2, 29) else now.day
    return now.replace(year=now.year - RETENTION_MONTHS // 12, day=day)


def purge_expired(store: ReportStore, now: datetime | None = None) -> list[str]:
    """Erase what is past the retention, and say which numbers went."""
    cutoff = retention_cutoff(now)
    expired = [number for number, received in store.stored() if received < cutoff]
    for number in expired:
        store.delete(number)
    return expired


# ---------------------------------------------------------------------- desk

Outcome = Literal["stored", "already_stored", "number_taken", "failed"]

WRITE_DEADLINE_S = 15.0
MAX_WAITING = 8
PURGE_EVERY_S = 24 * 3600.0


class ReportDesk:
    """Takes reports from the event loop to a blocking store, at arm's length.

    One thread: two sends of the same number are compared one after the other,
    so the second always sees the first, and a store that stops answering ties
    up that thread and no other. ``MAX_WAITING`` bounds what queues behind it,
    ``WRITE_DEADLINE_S`` what a caller waits.

    A write abandoned at the deadline may still land. The client sends the
    same number again and is told it is already there.
    """

    def __init__(
        self,
        store: ReportStore,
        *,
        deadline_s: float = WRITE_DEADLINE_S,
        max_waiting: int = MAX_WAITING,
    ) -> None:
        self._store = store
        self._deadline_s = deadline_s
        self._max_waiting = max_waiting
        self._pending: set[Future[Outcome]] = set()
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="reports")

    def _file(self, number: str, report: dict[str, Any]) -> Outcome:
        existing = self._store.read(number)
        if existing is not None:
            same = json.loads(existing).get("report") == report
            return "already_stored" if same else "number_taken"
        document = {"received_at": _utc(datetime.now(UTC)), "report": report}
        self._store.write(number, json.dumps(document, ensure_ascii=False, indent=1).encode())
        return "stored"

    async def submit(self, number: str, report: dict[str, Any]) -> Outcome:
        """File a report. Never raises for a store's sake: ``failed`` says it."""
        # Counted until the thread is really free of them, not until the
        # caller gave up waiting.
        self._pending = {work for work in self._pending if not work.done()}
        if len(self._pending) >= self._max_waiting:
            _logger.warning("report refused: the store is not keeping up")
            return "failed"
        work = self._thread.submit(self._file, number, report)
        self._pending.add(work)
        try:
            return await asyncio.wait_for(asyncio.wrap_future(work), self._deadline_s)
        except TimeoutError:
            _logger.warning("report not stored: no answer in time")
        except Exception as exc:
            # The type alone: a store's message may quote what it was given.
            _logger.warning("report not stored: %s", type(exc).__name__)
        return "failed"

    async def keep_retention(self) -> None:
        """Erase the expired reports now, then once a day. Runs until cancelled."""
        while True:
            try:
                gone = await asyncio.wrap_future(self._thread.submit(purge_expired, self._store))
                if gone:
                    _logger.info("%d report(s) past their retention erased", len(gone))
            except Exception as exc:
                _logger.warning("report retention not applied: %s", type(exc).__name__)
            await asyncio.sleep(PURGE_EVERY_S)

    def close(self) -> None:
        self._thread.shutdown(wait=False, cancel_futures=True)
