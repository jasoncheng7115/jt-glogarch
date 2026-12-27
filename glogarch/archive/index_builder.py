# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Keeps the archive index (`ioc_index.py`) up to date, a little at a time (added 1.53).

OFF by default. While `security.archive_index` is on, an internal job runs every few minutes, forgets the
archives that were deleted and indexes the ones that are missing, the newest first. It gives way to
archiving: it does not start while an export runs and stops when one starts. Each archive is stored in
one transaction, so stopping it at any point leaves nothing half done.
"""
from __future__ import annotations

import json
import shutil
import subprocess  # nosec B404 - runs this package's own module, see build()
import sys
import threading
import time

from glogarch.archive.ioc_index import ArchiveIndex, missing
from glogarch.utils.logging import get_logger

log = get_logger("archive.index")

EVERY_MINUTES = 10
RUN_SECONDS = 420
MIN_FREE_MB = 1024           # the disk with the database: archiving needs the space more
_run_lock = threading.Lock()
state: dict = {"running": False, "waiting": "", "error": ""}


def exporting() -> bool:
    from glogarch.export.exporter import _export_lock
    from glogarch.opensearch.exporter import _os_export_lock
    return bool(_export_lock or _os_export_lock)


def index_of(settings) -> ArchiveIndex:
    return ArchiveIndex.for_db(settings.database_path)


def status(settings, db) -> dict:
    """How much of the archives the index covers."""
    ix = index_of(settings)
    archives = db.list_archives_for_search()
    have = ix.files() if ix.exists() else {}
    todo = {a.id for a in missing(archives, have)}
    ok = [have[a.id] for a in archives if a.id not in todo and not have[a.id]["error"]]
    left = [a for a in archives if a.id in todo]
    speed = [(r["messages"], r["seconds"]) for r in ok if r["seconds"] > 0]
    per_sec = sum(m for m, _ in speed) / sum(s for _, s in speed) if speed else 0
    return {"enabled": settings.security.archive_index, "archives": len(archives), "indexed": len(ok),
            "failed": len(archives) - len(todo) - len(ok), "left": len(left),
            "left_messages": sum(a.message_count for a in left),
            "left_seconds": round(sum(a.message_count for a in left) / per_sec) if per_sec else None,
            "bytes": ix.size_bytes(), **state}


def build(settings, db, seconds: float = RUN_SECONDS, busy=exporting) -> dict:
    """One round. Returns {indexed, failed, left}; does nothing while another round runs."""
    if not _run_lock.acquire(blocking=False):
        return {"indexed": 0, "failed": 0, "left": None}
    done = failed = 0
    try:
        state.update(running=True, waiting="", error="")
        ix = index_of(settings)
        archives = db.list_archives_for_search()
        have = ix.files()
        ix.forget(set(have) - {a.id for a in archives})
        todo = missing(archives, have)
        if not todo:
            return {"indexed": 0, "failed": 0, "left": 0}
        if busy():
            state["waiting"] = "export"
            return {"indexed": 0, "failed": 0, "left": len(todo)}
        if shutil.disk_usage(ix.path.parent).free < MIN_FREE_MB * 1024 * 1024:
            state["waiting"] = "disk"
            log.warning("Archive index not extended: too little free disk space", path=str(ix.path.parent))
            return {"indexed": 0, "failed": 0, "left": len(todo)}
        limit = time.monotonic() + seconds
        proc = subprocess.Popen([sys.executable, "-m", "glogarch.archive.ioc_index", str(ix.path)],  # nosec B603 - fixed command
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        stop = threading.Event()

        def watch() -> None:       # a large archive takes minutes: an export must not wait for it
            while not stop.wait(1.0):
                if busy() or time.monotonic() > limit + 600:
                    state["waiting"] = "export" if busy() else ""
                    proc.kill()
                    return
        threading.Thread(target=watch, daemon=True).start()
        try:
            for a in todo:
                if time.monotonic() > limit or busy():
                    break
                proc.stdin.write(json.dumps({"id": a.id, "path": a.file_path, "checksum": a.checksum_sha256 or "",
                                             "messages": a.message_count}) + "\n")
                proc.stdin.flush()
                line = proc.stdout.readline()
                while line and "id" not in json.loads(line):
                    line = proc.stdout.readline()
                if not line:
                    if not busy():
                        raise RuntimeError("The indexing process ended unexpectedly")
                    break
                r = json.loads(line)
                if r["error"]:
                    failed += 1
                    log.warning("Archive could not be indexed", archive=a.id, error=r["error"])
                else:
                    done += 1
        except BrokenPipeError as e:
            log.debug("The indexing process was stopped", error=str(e))
        finally:
            stop.set()
            try:
                proc.stdin.close()
            except BrokenPipeError as e:
                log.debug("The indexing process was already stopped", error=str(e))
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(10)
            proc.stdout.close()
        return {"indexed": done, "failed": failed, "left": len(todo) - done - failed}
    except Exception as e:
        state["error"] = str(e)[:300] or type(e).__name__
        log.warning("Archive index round failed", error=state["error"])
        return {"indexed": done, "failed": failed, "left": None}
    finally:
        state["running"] = False
        _run_lock.release()
