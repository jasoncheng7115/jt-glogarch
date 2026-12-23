# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""A limit on failed sign-ins.

Two counters, both per client address: one for the address with one user name, one for the address
with any name (somebody trying many names). Reaching the limit pauses sign-ins for that counter for
one minute, then two, then five at most; afterwards the full number of attempts is available again.

Nobody is locked out for good:
* a pause ends by itself, and an attempt during a pause does not make it longer;
* a successful sign-in clears the counter of that name;
* everything is in memory, so a service restart clears it;
* another address is not affected. Behind a reverse proxy that does not pass the client address on,
  all clients look like one address; they then share a pause, which is why it is short.

`begin` counts the attempt before the password is checked, so many requests sent at once cannot get
past the limit; the caller takes it back when the attempt was not a wrong password.
"""

from __future__ import annotations

import hashlib
import math
import threading
import time

WINDOW_S = 15 * 60             # failures older than this do not count
MAX_PER_NAME = 5
MAX_PER_ADDRESS = 30
PAUSES_S = (60, 120, 300)
QUIET_RESET_S = 3600           # an hour without a pause starts again at the shortest one
_MAX_KEYS = 10_000


class _Entry:
    __slots__ = ("hits", "until", "level", "seen")

    def __init__(self):
        self.hits: list[float] = []
        self.until = 0.0
        self.level = 0
        self.seen = 0.0


class LoginLimiter:
    def __init__(self):
        self._t: dict[str, _Entry] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _keys(ip: str, name: str, scope: str) -> tuple[tuple[str, int], tuple[str, int]]:
        # the typed name may be a password: only a hash of it is kept
        h = hashlib.sha256((name or "").strip().lower().encode()).hexdigest()[:32]
        return (f"{scope}|{ip}|{h}", MAX_PER_NAME), (f"{scope}|{ip}", MAX_PER_ADDRESS)

    def _prune(self, now: float) -> None:
        if len(self._t) <= _MAX_KEYS:
            return
        for k in [k for k, e in self._t.items() if e.until <= now and now - e.seen > WINDOW_S]:
            del self._t[k]
        while len(self._t) > _MAX_KEYS:
            # names go before addresses: made-up names must not push out an address's own counter
            names = [k for k in self._t if k.count("|") == 2]
            k = min(names or self._t, key=lambda k: self._t[k].seen)
            del self._t[k]

    def begin(self, ip: str, name: str, scope: str = "login", now: float | None = None) -> tuple[int, bool]:
        """(seconds to wait, whether this attempt started the pause). (0, False) = go on and check
        the password; the attempt is already counted."""
        now = time.time() if now is None else now
        with self._lock:
            self._prune(now)
            entries = []
            for key, limit in self._keys(ip, name, scope):
                e = self._t.setdefault(key, _Entry())
                if e.level and now > e.until + QUIET_RESET_S:
                    e.level = 0
                e.hits = [t for t in e.hits if now - t < WINDOW_S]
                e.seen = now
                entries.append((e, limit))
            wait = max(e.until - now for e, _ in entries)
            if wait > 0:
                return math.ceil(wait), False
            for e, limit in entries:
                if len(e.hits) >= limit:
                    pause = PAUSES_S[min(e.level, len(PAUSES_S) - 1)]
                    e.level += 1
                    e.until = now + pause
                    e.hits = []
                    return pause, True
            for e, _ in entries:
                e.hits.append(now)
            return 0, False

    def not_a_failure(self, ip: str, name: str, scope: str = "login") -> None:
        """The attempt just counted was not a wrong password (Graylog did not answer, no role)."""
        with self._lock:
            for key, _ in self._keys(ip, name, scope):
                e = self._t.get(key)
                if e and e.hits:
                    e.hits.pop()

    def success(self, ip: str, name: str, scope: str = "login") -> None:
        self.not_a_failure(ip, name, scope)
        with self._lock:
            self._t.pop(self._keys(ip, name, scope)[0][0], None)

    def reset(self) -> None:
        with self._lock:
            self._t.clear()


limiter = LoginLimiter()
