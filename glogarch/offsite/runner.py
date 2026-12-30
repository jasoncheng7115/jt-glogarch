# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Copy what is not on the off-site storage yet, newest first, one archive at a time.

Archiving never waits for this: it runs on its own, and a storage that is away only delays copies.
"""
from __future__ import annotations

import asyncio
import hashlib
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from glogarch.core.models import JobRecord, JobStatus, JobType
from glogarch.offsite import targets as T
from glogarch.utils import jobctl
from glogarch.utils.logging import get_logger
from glogarch.utils.sanitize import sanitize

log = get_logger("offsite.runner")

STATE = "offsite"                  # ops_state entry: how the last run ended
BATCH = 200
BAD_LOCAL_AGAIN = timedelta(hours=24)
MAX_IN_A_ROW = 5                   # so many archives failing one after another is the storage's fault
REMIND = timedelta(days=7)
HICCUP_WAIT = 20                   # seconds; a first run over a slow line must not end at one lost connection

_lock = threading.Lock()
_running: dict = {"job_id": ""}


def ready(cfg) -> bool:
    return bool(cfg.enabled and cfg.site_id and (cfg.path if cfg.kind == "path" else
                (cfg.s3_endpoint and cfg.s3_bucket and cfg.s3_access_key and cfg.s3_secret_key)))


def key_for(path: str, root: str) -> str:
    """The name on the target: the path below the archive folder, so that copying the folder back restores it."""
    p = Path(path)
    try:
        rel = p.relative_to(root)
    except ValueError:                # written while another archive folder was configured
        return f"other/{hashlib.sha256(str(p.parent).encode()).hexdigest()[:8]}/{p.name}"
    return str(rel) if ".." not in rel.parts else f"other/{p.name}"


def _still_kept(db, path: str) -> bool:
    row = db.conn.execute("SELECT status FROM archives WHERE file_path = ?", (path,)).fetchone()
    return bool(row and row[0] == "completed")


def is_running() -> bool:
    return _lock.locked()


def cancel_running() -> None:
    if _running["job_id"]:
        jobctl.cancel(_running["job_id"])


def run(settings, db, source: str = "scheduled:offsite", wait: float = 0) -> dict:
    """One run. Returns {copied, failed, bytes, pending, problem, cancelled} or {busy|skipped}."""
    cfg = settings.offsite.model_copy(deep=True)      # a settings change does not reach a run half way
    root = settings.export.base_path
    if not ready(cfg):
        return {"skipped": True}
    if not _lock.acquire(timeout=wait) if wait else not _lock.acquire(blocking=False):
        return {"busy": True}
    job_id = str(uuid.uuid4())
    _running["job_id"] = job_id
    jobctl.register(job_id)
    try:
        return _run(cfg, root, db, source, job_id)
    finally:
        jobctl.forget(job_id)
        _running["job_id"] = ""
        _lock.release()


def _run(cfg, root: str, db, source: str, job_id: str) -> dict:
    target_id, where = T.target_id(cfg), T.describe(cfg)
    t0, started = time.monotonic(), datetime.utcnow()
    res = {"copied": 0, "failed": 0, "bytes": 0, "problem": "", "cancelled": False}
    counts = db.offsite_counts(target_id)
    total = counts["archives"] - counts["copied"]
    has_job, in_a_row, last_write, first_error, may_retry = False, 0, 0.0, "", False
    pace = T.Pace(cfg.max_mb_per_second, lambda: jobctl.cancelled(job_id))
    target = None

    def job(**fields):
        nonlocal has_job
        try:
            if not has_job:
                db.create_job(JobRecord(id=job_id, job_type=JobType.OFFSITE, status=JobStatus.RUNNING, source=source,
                                        started_at=started, messages_total=total))
                has_job = True
            if fields:
                db.update_job(job_id, **fields)
        except Exception as e:
            log.warning("Off-site copy job row could not be written", error=str(e))

    try:
        target = T.make(cfg, root)
        target.check()
        while True:
            rows = db.offsite_pending(target_id, started, started - BAD_LOCAL_AGAIN, BATCH)
            if not rows:
                break
            job()
            for r in rows:
                path, sha = r["file_path"], (r["checksum_sha256"] or "").lower()
                try:
                    key, got, size = target.put(Path(path), key_for(path, root), sha, pace)
                    db.offsite_record(target_id, path, db_sha=r["checksum_sha256"] or "", status="ok", sha256=got,
                                      size=size, key=key)
                    res["copied"] += 1
                    res["bytes"] += size
                    in_a_row, may_retry = 0, True
                except T.FileError as e:
                    local = isinstance(e, T.LocalFileError)
                    if local and not _still_kept(db, path):
                        continue                     # retention removed it a moment ago
                    msg = sanitize(str(e)) or ""
                    db.offsite_record(target_id, path, db_sha=r["checksum_sha256"] or "",
                                      status="bad_local" if local else "failed", error=msg)
                    log.warning("Archive not copied off-site", file=path, error=msg)
                    res["failed"] += 1
                    first_error = first_error or msg
                    in_a_row = 0 if local else in_a_row + 1
                    if in_a_row >= MAX_IN_A_ROW:
                        raise T.TargetError(msg) from None
                except T.TargetError as e:
                    if not may_retry:                # nothing went through since the last time
                        raise
                    may_retry = False
                    log.warning("The off-site storage failed once; trying again", file=path, error=sanitize(str(e)))
                    until = time.monotonic() + HICCUP_WAIT
                    while time.monotonic() < until:
                        pace.step(0)
                        time.sleep(0.5)
                    target.check()
                    break                            # this archive is still in the list
                if time.monotonic() - last_write > 2:
                    last_write = time.monotonic()
                    n = res["copied"] + res["failed"]
                    job(messages_done=n, progress_pct=min(99.0, 100.0 * n / max(1, total)))
    except T.Cancelled:
        res["cancelled"] = True
    except T.TargetError as e:
        res["problem"] = sanitize(str(e)) or "?"
    except Exception as e:             # a bug or the database; the next run tries again
        log.exception("Off-site copy stopped", error=str(e))
        res["problem"] = sanitize(f"Unexpected error: {type(e).__name__}: {e}") or "?"
    finally:
        if target is not None:
            target.close()
    if jobctl.stopping():
        res["cancelled"] = True
    n = res["copied"] + res["failed"]
    note = res["problem"] or (f"{res['failed']} archives could not be copied. {first_error}" if res["failed"] else "")
    if res["problem"] or has_job:
        status = JobStatus.CANCELLED if res["cancelled"] else JobStatus.FAILED if note else JobStatus.COMPLETED
        job(status=status, completed_at=datetime.utcnow(), messages_done=n, error_message=note or None,
            progress_pct=100.0 if status == JobStatus.COMPLETED else min(99.0, 100.0 * n / max(1, total)))
    res["seconds"] = round(time.monotonic() - t0, 1)
    try:
        _finish(cfg, db, target_id, where, res, note)
    except Exception as e:
        log.warning("The result of the off-site run could not be kept", error=str(e))
    if n or res["problem"]:
        log.info("Off-site copy finished", target=where, **{k: res[k] for k in
                 ("copied", "failed", "bytes", "seconds", "cancelled", "problem")})
    return res


def _finish(cfg, db, target_id: str, where: str, res: dict, note: str) -> None:
    """Keep how it went, and notify once per failing streak (again after a week)."""
    old, _ = db.ops_get("", STATE)
    old = old if isinstance(old, dict) and old.get("target") == target_id else {}
    now = datetime.utcnow()
    st = {"target": target_id, "ran_at": now.isoformat(), "copied": res["copied"], "failed": res["failed"],
          "bytes": res["bytes"], "seconds": res["seconds"], "problem": note, "cancelled": res["cancelled"],
          "streak": 0, "notified_at": "", "since": ""}
    if res["cancelled"] and not note:
        st.update({k: old.get(k) or st[k] for k in ("streak", "notified_at", "since")})
    elif note:
        st.update(streak=int(old.get("streak") or 0) + 1, notified_at=old.get("notified_at") or "",
                  since=old.get("since") or now.isoformat())
        # one missed hour is not worth a message; a day is
        due = st["streak"] >= 2 or cfg.check_hours >= 6
        last = st["notified_at"]
        if due and (not last or now - datetime.fromisoformat(last) >= REMIND):
            st["notified_at"] = now.isoformat()
            _notify(where, note, db.offsite_counts(target_id), st["since"])
    db.ops_set("", STATE, st)


def _notify(where: str, problem: str, counts: dict, since: str) -> None:
    from glogarch.notify.sender import notify_offsite_failed
    try:
        asyncio.run(notify_offsite_failed(where, problem, counts["archives"] - counts["copied"], since))
    except Exception as e:
        log.warning("Off-site notification failed", error=str(e))


def start(settings, db, source: str, wait: float = 0) -> bool:
    """A run in its own thread (button, settings saved). False when one is running or it is switched off."""
    if not ready(settings.offsite) or (is_running() and not wait):
        return False
    threading.Thread(target=run, args=(settings, db, source, wait), name="offsite-copy", daemon=True).start()
    return True


def status(settings, db) -> dict:
    cfg = settings.offsite
    tid = T.target_id(cfg)
    st, _ = db.ops_get("", STATE)
    return {"running": is_running(), "job_id": _running["job_id"], "where": T.describe(cfg) if ready(cfg) else "",
            **{k: v for k, v in db.offsite_counts(tid).items()},
            "last": st if isinstance(st, dict) and st.get("target") == tid else None,
            "problems": [{**p, "name": Path(p["file_path"]).name} for p in db.offsite_problems(tid)]}
