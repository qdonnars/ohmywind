# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars

"""A memo bounded by what it weighs rather than by how many entries it holds."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Hashable
from threading import Lock

# Charged to every entry on top of its value, so that a memo of empty answers
# (the tiles that do not exist, over land) is bounded too.
ENTRY_OVERHEAD_BYTES = 1024


class ByteLru[K: Hashable, V]:
    """Least recently used out first, once the values pass ``max_bytes``.

    Two threads missing the same key both load it, like ``lru_cache``: the
    lock covers the bookkeeping, never a read of the disk.
    """

    def __init__(self, max_bytes: int, size: Callable[[V], int]) -> None:
        self.max_bytes = max_bytes
        self._size = size
        self._entries: OrderedDict[K, tuple[V, int]] = OrderedDict()
        self._bytes = 0
        self._lock = Lock()

    def get(self, key: K, load: Callable[[], V]) -> V:
        with self._lock:
            held = self._entries.get(key)
            if held is not None:
                self._entries.move_to_end(key)
                return held[0]
        value = load()
        weight = self._size(value) + ENTRY_OVERHEAD_BYTES
        with self._lock:
            if key not in self._entries:
                self._entries[key] = (value, weight)
                self._bytes += weight
            while self._bytes > self.max_bytes:
                _, (_, dropped) = self._entries.popitem(last=False)
                self._bytes -= dropped
        return value

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "entries": len(self._entries),
                "bytes": self._bytes,
                "max_bytes": self.max_bytes,
            }
