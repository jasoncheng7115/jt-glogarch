# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Stop signals for work that runs in a thread (off-site copy, restore drill).

The scheduler's worker threads are joined when the process ends, so a copy that did not hear
about the shutdown would hold the service until systemd kills it.
"""
from __future__ import annotations

import threading
import time

_events: dict[str, threading.Event] = {}
_stopping = threading.Event()


def register(job_id: str) -> threading.Event:
    return _events.setdefault(job_id, threading.Event())


def forget(job_id: str) -> None:
    _events.pop(job_id, None)


def cancel(job_id: str) -> bool:
    ev = _events.get(job_id)
    if ev is None:
        return False
    ev.set()
    return True


def cancelled(job_id: str) -> bool:
    ev = _events.get(job_id)
    return _stopping.is_set() or bool(ev and ev.is_set())


def start() -> None:
    _stopping.clear()


def stop_all(wait: float = 0) -> None:
    """Tell everything to stop, and give it a moment to write down how far it got."""
    _stopping.set()
    end = time.monotonic() + wait
    while _events and time.monotonic() < end:
        time.sleep(0.05)


def stopping() -> bool:
    return _stopping.is_set()
