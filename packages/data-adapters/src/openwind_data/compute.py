# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""Heavy computing, off the event loop and a little at a time.

A comparison of departures is seconds of Python. On the event loop of a
server with one process it holds everyone else up, the health check included;
several at once make each other wait to the last. Here each runs in a thread,
and the threads take turns:

- a **slot** is the right to compute. There is one for the comparisons and one
  for everything short (a passage, a point), so that somebody asking for one
  departure does not wait behind five comparisons. More would gain nothing:
  the interpreter runs one thread at a time;
- a job gives its slot back while it waits for the network, and is first in
  line when it returns;
- a job that finds too many before it, or no slot in ``MAX_WAIT_S``, is
  refused with :class:`ServerBusyError`;
- a caller who gives up (a deadline, a closed connection) stops its job at the
  next point where it yields: one departure of a comparison at most.

The job runs in an event loop of its own, for the engine is written with
``await``. What belongs to the server's loop (its connections, its locks) goes
back there through :func:`at_home`.

One gate per process, handed to every shell that computes. Its bookkeeping
belongs to the loop that calls :meth:`ComputeGate.run`.
"""

from __future__ import annotations

import asyncio
import contextvars
import inspect
from collections import deque
from collections.abc import Awaitable, Callable, Coroutine
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, cast

# Jobs of each kind the server holds at once, waiting ones included. Eight
# comparisons are about half a minute of work on the Space.
MAX_SWEEPS = 8
MAX_SHORT = 64
MAX_WAIT_S = 30.0
# What a refused caller is told to wait: the time for the line to move.
RETRY_AFTER_S = 20


class ServerBusyError(RuntimeError):
    """Too many calculations are waiting already. Nothing was computed."""

    def __init__(self, retry_after_s: int = RETRY_AFTER_S) -> None:
        self.retry_after_s = retry_after_s
        super().__init__(
            "OhMyWind is busy with other calculations and did not start this one. "
            f"Try the same request again in {retry_after_s} s"
        )


class _Slots:
    """A semaphore whose returning holders pass before the newcomers."""

    def __init__(self, count: int) -> None:
        self.free = count
        self.waiting: deque[asyncio.Future[None]] = deque()

    async def take(self, *, first: bool = False) -> None:
        if self.free:
            self.free -= 1
            return
        turn = asyncio.get_running_loop().create_future()
        (self.waiting.appendleft if first else self.waiting.append)(turn)
        try:
            await turn
        except asyncio.CancelledError:
            if turn.cancelled():
                self.waiting.remove(turn)
            else:
                self.give()  # its turn came as it left
            raise

    def give(self) -> None:
        while self.waiting:
            turn = self.waiting.popleft()
            if not turn.done():
                turn.set_result(None)
                return
        self.free += 1


@dataclass(slots=True, eq=False)
class _Lane:
    slots: _Slots
    limit: int
    jobs: int = 0
    refused: int = 0


class _Job:
    """One calculation: the thread it runs in, and the slot it holds or not."""

    def __init__(self, work: Callable[[], Any], slots: _Slots) -> None:
        self.home = asyncio.get_running_loop()
        self._work = work
        self._slots = slots
        self._holds = False
        self._away = 0  # requests it waits for on the server's loop
        self._over = False
        self._task: asyncio.Task[Any] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._given_up = False

    # In the thread.

    def main(self) -> Any:
        _current.set(self)
        found = self._work()
        return asyncio.run(self._follow(found)) if inspect.iscoroutine(found) else found

    async def _follow(self, found: Coroutine[Any, Any, Any]) -> Any:
        self._task = asyncio.current_task()
        self._loop = asyncio.get_running_loop()
        if self._given_up:
            found.close()
            raise asyncio.CancelledError
        return await found

    # On the server's loop.

    async def take_slot(self, *, first: bool = False) -> None:
        await self._slots.take(first=first)
        if self._holds or self._away or self._over:
            self._slots.give()  # no longer wanted
        else:
            self._holds = True

    def give_slot(self) -> None:
        if self._holds:
            self._holds = False
            self._slots.give()

    def finish(self) -> None:
        self._over = True
        self.give_slot()

    def give_up(self) -> None:
        self._given_up = True
        if self._loop is not None and self._task is not None:
            try:
                self._loop.call_soon_threadsafe(self._task.cancel)
            except RuntimeError:
                pass  # its loop has just closed: it is done

    async def outside[T](self, work: Callable[[], Coroutine[Any, Any, T]]) -> T:
        """``work`` on the server's loop, the slot left to others meanwhile."""
        self._away += 1
        self.give_slot()
        try:
            return await work()
        finally:
            self._away -= 1
            if not self._away and not self._given_up:
                await self.take_slot(first=True)


_current: contextvars.ContextVar[_Job | None] = contextvars.ContextVar("compute_job", default=None)


async def at_home[T](work: Callable[[], Coroutine[Any, Any, T]]) -> T:
    """Run ``work`` on the server's loop from a job, and right here from anywhere else."""
    job = _current.get()
    if job is None or job.home is asyncio.get_running_loop():
        return await work()
    return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(job.outside(work), job.home))


class ComputeGate:
    """See the module's own words."""

    def __init__(
        self,
        *,
        max_sweeps: int = MAX_SWEEPS,
        max_short: int = MAX_SHORT,
        max_wait_s: float = MAX_WAIT_S,
    ) -> None:
        self._sweeps = _Lane(_Slots(1), max_sweeps)
        self._short = _Lane(_Slots(1), max_short)
        self._max_wait_s = max_wait_s
        self._threads = ThreadPoolExecutor(max_sweeps + max_short, thread_name_prefix="compute")

    async def run[T](self, work: Callable[[], Awaitable[T] | T], *, sweep: bool = False) -> T:
        """``work()`` in a thread, awaited there when it is a coroutine.

        Raises :class:`ServerBusyError` when it could not start.
        """
        lane = self._sweeps if sweep else self._short
        if lane.jobs >= lane.limit:
            lane.refused += 1
            raise ServerBusyError
        job = _Job(work, lane.slots)
        lane.jobs += 1

        def over(done: asyncio.Future[Any] | None = None) -> None:
            lane.jobs -= 1
            job.finish()
            if done is not None and not done.cancelled():
                done.exception()  # read here: a caller that left never will

        try:
            await asyncio.wait_for(job.take_slot(), self._max_wait_s)
            context = contextvars.copy_context()
            running = job.home.run_in_executor(self._threads, context.run, job.main)
        except BaseException as exc:
            over()
            if isinstance(exc, TimeoutError):
                lane.refused += 1
                raise ServerBusyError from None
            raise
        # The thread keeps the slot until it is really done, whoever left.
        running.add_done_callback(over)
        try:
            return cast(T, await asyncio.shield(running))
        except asyncio.CancelledError:
            job.give_up()
            raise

    def stats(self) -> dict[str, dict[str, int]]:
        """For the health route: jobs held (waiting ones included), and refused since the start."""
        return {
            name: {"jobs": lane.jobs, "max_jobs": lane.limit, "refused": lane.refused}
            for name, lane in (("sweeps", self._sweeps), ("short", self._short))
        }

    def close(self) -> None:
        self._threads.shutdown(wait=False, cancel_futures=True)
