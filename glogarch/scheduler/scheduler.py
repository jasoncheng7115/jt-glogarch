# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""APScheduler-based scheduler for periodic export and cleanup."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from glogarch.cleanup.cleaner import Cleaner
from glogarch.core.config import Settings, get_settings
from glogarch.core.database import ArchiveDB
from glogarch.core.models import JobRecord, JobStatus, JobType, ScheduleRecord
from glogarch.export.exporter import Exporter
from glogarch.export.health_guard import BackpressureStop
from glogarch.utils.logging import get_logger

log = get_logger("scheduler")


# POSIX cron dow numbering: 0/7 = Sun, 1 = Mon, ..., 6 = Sat
# APScheduler dow numbering: 0 = Mon, 1 = Tue, ..., 6 = Sun
# All cron expressions in this project (UI presets, customer-written, DB-stored)
# follow POSIX. We convert before handing to APScheduler so the day actually
# matches the user's intent.
_POSIX_TO_APS_DOW = {0: 6, 1: 0, 2: 1, 3: 2, 4: 3, 5: 4, 6: 5, 7: 6}


def _convert_dow_token(tok: str) -> str:
    tok = tok.strip()
    if not tok or tok == "*":
        return tok
    # Step expressions (e.g. */2) — semantics depend on base, but POSIX and
    # APScheduler both step from 0 over a 7-day cycle; emit untouched.
    if "/" in tok:
        return tok
    # Named days (mon, tue, ..., sun) are interpreted identically by APS — keep.
    if any(c.isalpha() for c in tok):
        return tok
    # Numeric range like "1-5"
    if "-" in tok:
        a_s, b_s = tok.split("-", 1)
        a, b = _POSIX_TO_APS_DOW[int(a_s)], _POSIX_TO_APS_DOW[int(b_s)]
        if a == b:
            return str(a)
        if a < b:
            return f"{a}-{b}"
        # Wrapped after conversion (e.g. POSIX 5-1 Fri-Mon → APS 4-0): split at week edge
        high = f"{a}-6" if a < 6 else "6"
        low = "0" if b == 0 else f"0-{b}"
        return f"{high},{low}"
    # Plain number
    return str(_POSIX_TO_APS_DOW[int(tok)])


def posix_cron_to_apscheduler(cron_expr: str) -> str:
    """Translate a 5-field cron expression so that the day-of-week field is
    interpreted with POSIX semantics (0/7=Sun, 6=Sat) when handed to
    APScheduler's `CronTrigger.from_crontab` (which numbers 0=Mon, 6=Sun).

    Returns the original expression if it does not have exactly 5 fields,
    so non-standard inputs are passed through unchanged."""
    parts = cron_expr.strip().split()
    if len(parts) != 5:
        return cron_expr
    minute, hour, dom, month, dow = parts
    new_dow = ",".join(_convert_dow_token(t) for t in dow.split(","))
    return f"{minute} {hour} {dom} {month} {new_dow}"


def next_fire_time(cron_expr: str, now: datetime | None = None) -> datetime | None:
    """When a POSIX cron expression fires next, in the scheduler's local
    timezone (what `apply_schedule` registers). None when it cannot be read.
    One rule for the Schedules page and the AI archive-status tool."""
    try:
        tz = AsyncIOScheduler().timezone
        trigger = CronTrigger.from_crontab(posix_cron_to_apscheduler(cron_expr), timezone=tz)
        return trigger.get_next_fire_time(None, now.astimezone(tz) if now else datetime.now(tz))
    except Exception as e:
        log.debug("Could not compute the next fire time for a cron expression", cron=cron_expr, error=str(e))
        return None


class ArchiveScheduler:
    """Manages periodic export and cleanup jobs."""

    def __init__(self, settings: Settings | None = None, db: ArchiveDB | None = None):
        self.settings = settings or get_settings()
        self.scheduler = AsyncIOScheduler()
        # Share the caller's DB instance when provided — avoids creating a
        # second sqlite3 connection on the same file, which causes SQLite
        # "database is locked" errors under concurrent writes (separate
        # connections contend at the file lock level, our threading.Lock
        # only serializes within one connection).
        if db is not None:
            self.db = db
        else:
            self.db = ArchiveDB(self.settings.database_path)
            self.db.connect()
        self._running_jobs: dict[str, bool] = {}
        # Consecutive "previous run still holds the lock" skips per schedule.
        # One or two is normal (a long export); a sustained streak means the
        # lock is stale and archiving has silently stopped.
        self._skip_streak: dict[str, int] = {}
        # messages_done of the export that holds the lock, as of the previous
        # skip. A long export that is ADVANCING is healthy, however many runs it
        # displaces; only a lock with nothing behind it — or a job that has not
        # moved — means archiving has actually stopped.
        self._skip_last_progress: dict[str, int] = {}
        self._stalled_streak: dict[str, int] = {}
        from glogarch.core.archive_status import GapWatch
        self._gap_watch = GapWatch()

    def _run_export_in_thread(self, schedule_name: str = "auto-export") -> None:
        """Sync wrapper that runs the async export in its own asyncio loop in a
        worker thread, so the main FastAPI event loop is not blocked by CPU-bound
        work (gzip, JSON parsing, GELF formatting)."""
        import threading
        threading.Thread(
            target=lambda: asyncio.run(self._run_export(schedule_name)),
            daemon=True,
            name=f"scheduled-export-{schedule_name}",
        ).start()

    _EXPORT_MAX_RETRIES = 3
    _EXPORT_RETRY_DELAY = 60  # seconds
    _SKIP_STREAK_ALERT = 3    # consecutive NON-ADVANCING skips before escalating
    _STALE_LOCK_ALERT = 2     # skips with no running export at all before alerting

    async def _run_export(self, schedule_name: str = "auto-export") -> None:
        """Scheduled export job — reads config from DB (supports Web UI edits).

        Retries up to 3 times on transient errors (e.g. database locked).
        If the previous export is still running (lock held), skips silently
        without retry/alert — this is expected when an export takes longer
        than the cron interval.
        Records a failed job on final failure so it appears in Job History.
        """
        # Key the overlap guard by SCHEDULE, not by job type. Keyed by type, a
        # site with one export schedule per Graylog server (auto-export at 03:00
        # for server A, auto-export-th at 03:40 for server B) had B skipped
        # entirely whenever A was still running — one server's export starved
        # the other's, and the only trace was an info-level "skipping this run".
        # Concurrent exports against the SAME server are still prevented by the
        # per-server lock in exporter.py, which guards the real resource.
        _key = f"export:{schedule_name}"
        if self._running_jobs.get(_key):
            log.info("This export schedule is still running, skipping this run",
                     schedule=schedule_name)
            return

        self._running_jobs[_key] = True
        last_error = None
        skipped_due_to_running = False
        stop_retried = False
        try:
            attempt = 0
            while attempt < self._EXPORT_MAX_RETRIES:
                attempt += 1
                try:
                    await self._run_export_once(schedule_name)
                    last_error = None
                    break
                except BackpressureStop as e:
                    # The source stayed under load for health_max_pause_min. A
                    # retry a minute later meets the same load (one night: three
                    # attempts of 1.5-2.5 h, four notifications), so try ONCE
                    # more after health_stop_retry_min, then leave the rest to
                    # the next scheduled run.
                    last_error = e
                    wait_min = getattr(self.settings.export, "health_stop_retry_min", 60) or 0
                    if wait_min > 0 and not stop_retried:
                        stop_retried = True
                        log.warning("Scheduled export stopped because the source stayed "
                                    "under load; trying once more later",
                                    schedule=schedule_name, retry_in_min=wait_min)
                        await asyncio.sleep(wait_min * 60)
                        attempt -= 1   # the delayed retry is not one of the quick ones
                        continue
                    break
                except Exception as e:
                    err_str = str(e)
                    # "Export already running" means another export holds the
                    # module-level lock. Don't treat as retryable — skip the run.
                    if "already running" in err_str.lower():
                        # Skipping ONE run because the previous is still going is
                        # normal. Skipping EVERY run for days is how a customer's
                        # archiving silently stopped for ~4 weeks: an info line
                        # nobody reads, while the Schedules page still showed a
                        # healthy cron-computed "next run". Escalate once the
                        # skipping is no longer plausibly a long-running export.
                        await self._handle_lock_skip(schedule_name, err_str)
                        skipped_due_to_running = True
                        last_error = None
                        break
                    last_error = e
                    if attempt < self._EXPORT_MAX_RETRIES:
                        log.warning("Scheduled export failed, retrying",
                                    attempt=attempt, max=self._EXPORT_MAX_RETRIES,
                                    error=err_str, retry_in=self._EXPORT_RETRY_DELAY)
                        await asyncio.sleep(self._EXPORT_RETRY_DELAY)
                    else:
                        log.error("Scheduled export failed after all retries",
                                  attempts=self._EXPORT_MAX_RETRIES, error=err_str)

            if isinstance(last_error, BackpressureStop):
                # The exporter already recorded each stopped run in Job History;
                # one notification for the schedule, not one per attempt.
                note = (f" A second attempt {getattr(self.settings.export, 'health_stop_retry_min', 60)} "
                        f"minutes later stopped too." if stop_retried else "")
                log.error("Scheduled export stopped by backpressure; the next "
                          "scheduled run continues", schedule=schedule_name,
                          retried=stop_retried)
                try:
                    from glogarch.notify.sender import notify_error
                    await notify_error("Export", f"{last_error}{note}")
                except Exception as nerr:
                    log.warning("Backpressure-stop notification failed - the stop was "
                                "NOT reported to any channel", error=str(nerr))
            elif last_error is not None:
                # Record failed job so it appears in Job History
                from glogarch.utils.sanitize import sanitize
                job_id = self._create_run_job(JobType.EXPORT, "scheduled")
                self._finish_run_job(job_id, JobStatus.FAILED,
                                     error_message=sanitize(str(last_error)))
        finally:
            self._running_jobs[_key] = False
            if not skipped_due_to_running:
                self._skip_streak.pop(schedule_name, None)   # a real run happened
                self._update_schedule_last_run(schedule_name)
                self._look_for_gaps()

    def _look_for_gaps(self) -> None:
        """Log holes in the archive that appeared since the last look. Never affects the export."""
        try:
            self._gap_watch.look(self.db)
        except Exception as e:
            log.warning("Could not look for new archive gaps", error=str(e))


    async def _handle_lock_skip(self, schedule_name: str, err_str: str) -> None:
        """Decide whether a skipped run is normal or means archiving has stopped.

        Skipping runs is NOT itself a fault. A first full backlog can be
        billions of records and legitimately run for weeks, displacing every
        daily run while archiving perfectly well. Alerting on the streak alone
        would tell that operator their archiving had stopped and invite them to
        cancel the job or restart the service — destroying days of real work.

        So look at what the lock is actually protecting:
          - no running export at all  -> the lock is stale, archiving really HAS
                                         stopped (this is the case that once ran
                                         silent for ~4 weeks)
          - running and advancing     -> healthy; log the progress, never alert
          - running but not advancing -> alert, but say THAT, not "stale lock"
        """
        streak = self._skip_streak.get(schedule_name, 0) + 1
        self._skip_streak[schedule_name] = streak

        job = None
        try:
            for j in self.db.list_running_jobs():
                if getattr(j.job_type, "value", j.job_type) == "export":
                    job = j
                    break
        except Exception as e:
            # Never let a diagnostic read break the scheduler; treat as unknown.
            log.warning("Could not read running jobs while handling a lock skip",
                        schedule=schedule_name, error=str(e))
            return

        if job is None:
            # Nothing is running, yet the lock is held: this is the real fault.
            log.error(
                "Scheduled export skipped %d run(s) in a row and NO export is "
                "running — the per-server lock is stale and this schedule has "
                "stopped archiving. Restart jt-glogarch to clear it.",
                streak, schedule=schedule_name, error=err_str)
            if streak >= self._STALE_LOCK_ALERT:
                await self._notify_stuck_schedule(schedule_name, streak, job=None)
            return

        done = int(getattr(job, "messages_done", 0) or 0)
        previous = self._skip_last_progress.get(schedule_name)
        self._skip_last_progress[schedule_name] = done

        if previous is None or done > previous:
            # Displacing runs while genuinely working. Not a fault — say so
            # plainly in the log so nobody reads the skip as a stall.
            log.info("Previous export still running and advancing, skipping this "
                     "scheduled run", schedule=schedule_name,
                     skipped_in_a_row=streak, records_done=done,
                     records_total=getattr(job, "messages_total", None),
                     job=getattr(job, "id", None))
            self._stalled_streak[schedule_name] = 0
            return

        stalled = self._stalled_streak.get(schedule_name, 0) + 1
        self._stalled_streak[schedule_name] = stalled
        log.error(
            "Scheduled export skipped %d run(s) and the running export has not "
            "advanced across %d of them (still %s records) — it may be wedged.",
            streak, stalled, f"{done:,}", schedule=schedule_name,
            job=getattr(job, "id", None))
        if stalled >= self._SKIP_STREAK_ALERT:
            await self._notify_stuck_schedule(schedule_name, streak, job=job)

    async def _notify_stuck_schedule(self, schedule_name: str, streak: int,
                                     job=None) -> None:
        """Tell the operator archiving has stopped. Best-effort: a notification
        failure must never break the scheduler loop.

        Two genuinely different faults, so two different messages. Never tell an
        operator whose export is working that "no data is being archived" — the
        obvious response is to cancel it, and on a multi-week backlog that
        throws away days of real work.
        """
        try:
            from glogarch.notify.sender import notify_error
            if job is None:
                body = (f"Schedule '{schedule_name}' has been skipped {streak} run(s) "
                        f"in a row and NO export is running. The per-server lock is "
                        f"stale, so this schedule is archiving nothing. Restart "
                        f"jt-glogarch to clear the lock.")
            else:
                done = int(getattr(job, "messages_done", 0) or 0)
                total = getattr(job, "messages_total", None)
                scope = f"{done:,}" + (f" of {int(total):,}" if total else "")
                body = (f"Schedule '{schedule_name}' has been skipped {streak} run(s) "
                        f"because an export is still holding the lock — and that "
                        f"export has NOT advanced across the last few of them "
                        f"(still {scope} records). It may be wedged. Check the "
                        f"source cluster's health before cancelling it: a throttled "
                        f"export is paused on purpose and will resume by itself.")
            await notify_error("Scheduled export not progressing", body)
        except Exception as e:
            log.warning("Could not send stuck-schedule notification",
                        schedule=schedule_name, error=str(e))

    @staticmethod
    def _export_progress_sink():
        """A job id + a callback that publishes a SCHEDULED export's live progress
        where the Web UI reads it.

        The scheduler used to pass no callback, so a scheduled export that paused
        on source load never said so — no "paused, source under load" label, no
        current index, only a counter that stopped: in Job History and the
        sidebar that is indistinguishable from a hang, while a manual run of the
        same export showed it. The callback never raises (cancel reaches the
        exporter through its own registry), so it cannot change how a run behaves.
        """
        import uuid
        job_id = str(uuid.uuid4())
        try:
            from glogarch.web.routes import api as _api
            store = _api._job_progress
        except Exception as e:
            log.debug("Web progress store unavailable — scheduled export runs without "
                      "live progress", error=str(e))
            return job_id, None
        store[job_id] = []
        if len(store) > 50:
            for k in list(store)[:-50]:          # oldest first; never drop a live run
                ev = store.get(k) or []
                if ev and ev[-1].get("phase") in ("done", "error", "cancelled"):
                    store.pop(k, None)

        def _cb(info):
            try:
                events = store.setdefault(job_id, [])
                ev = dict(info)
                ev["job_id"] = job_id
                events.append(ev)
                if len(events) > 100:
                    del events[:-50]
            except Exception as e:
                log.debug("Could not publish scheduled export progress", error=str(e))
        return job_id, _cb

    @staticmethod
    def _publish_export_end(job_id, result) -> None:
        try:
            from glogarch.web.routes import api as _api
            _api._publish_export_end(job_id, result)
        except Exception as e:
            log.debug("Could not publish the scheduled export's final state", error=str(e))

    async def _run_export_once(self, schedule_name: str = "auto-export") -> None:
        """Single export attempt."""
        import json as _json

        # Read config from DB (may have been edited via Web UI)
        sched_list = self.db.list_schedules()
        sched_rec = next((s for s in sched_list if s.name == schedule_name), None)
        cfg = {}
        if sched_rec and sched_rec.config_json:
            try:
                cfg = _json.loads(sched_rec.config_json)
            except Exception as e:
                log.warning("Corrupt schedule config_json — scheduled export will run with DEFAULTS", error=str(e))

        export_mode = cfg.get("mode", self.settings.export_mode)
        export_days = cfg.get("days", self.settings.schedule.export_days)
        # Normalize the schedule's index_set into a list of IDs (or None = ALL index
        # sets). Falls back to the global `export.index_sets` config, then to ALL —
        # so a scheduled OpenSearch export never silently archives only the default
        # index set. Backward-compatible with the historical single-string field.
        from glogarch.export.exporter import normalize_index_set_ids
        index_set_ids = normalize_index_set_ids(cfg.get("index_set"), self.settings.export.index_sets)
        stream_ids = cfg.get("streams") or None
        keep_indices = cfg.get("keep_indices") or None

        server_config = self.settings.get_server(cfg.get("server"))
        if cfg.get("server") and not self.settings.has_server(cfg.get("server")):
            log.error("Schedule's Graylog server is not configured — running against the "
                      "default server instead", schedule=schedule_name,
                      server=cfg.get("server"), default=server_config.name)
        time_to = datetime.utcnow()
        time_from = time_to - timedelta(days=export_days)

        log.info("Scheduled export config",
                 mode=export_mode, days=export_days,
                 streams=stream_ids, index_set=index_set_ids,
                 server=server_config.name,
                 initial_from=str(time_from), to=str(time_to))

        os_config = self.settings.get_opensearch(cfg.get("server"))
        if export_mode == "opensearch" and os_config.hosts and os_config.datanode:
            # Graylog Data Node certificate (beta): renew it when due and prove
            # it works. If it still cannot be used, archive THIS run through the
            # Graylog API instead of not archiving at all (upgrade principle 3);
            # dedup counts API archives as coverage, so the next OpenSearch run
            # does not fetch the same hours again.
            from glogarch.graylog.datanode import UNREACHABLE_RETRY_SEC, ensure_working
            dn_stats: dict = {}
            os_config, dn_problem = await ensure_working(
                self.settings, server_config.name, retry_delays=UNREACHABLE_RETRY_SEC,
                stats=dn_stats)
            if dn_stats.get("waited_sec"):
                # minutes went by waiting for the Data Node: end the window now
                time_to = datetime.utcnow()
                time_from = time_to - timedelta(days=export_days)
            if os_config is None:
                # disconnected while this run started: archive it through the Graylog API
                # (it crashed on os_config.hosts before, found by a review)
                log.warning("Data Node block gone (disconnected?) — this scheduled run uses the "
                            "Graylog API", schedule=schedule_name, server=server_config.name)
                os_config = self.settings.get_opensearch(cfg.get("server"))
                export_mode = "api"
            if dn_problem:
                from glogarch.utils.sanitize import sanitize as _san
                log.error("Data Node OpenSearch unusable — this scheduled run uses the "
                          "Graylog API instead", schedule=schedule_name,
                          server=server_config.name, problem=_san(dn_problem),
                          attempts=dn_stats.get("attempts", 1),
                          waited_sec=dn_stats.get("waited_sec", 0))
                try:
                    from glogarch.notify.sender import notify_datanode_fallback
                    await notify_datanode_fallback(schedule_name, server_config.name,
                                                   _san(dn_problem),
                                                   attempts=dn_stats.get("attempts", 1),
                                                   waited_sec=dn_stats.get("waited_sec", 0))
                except Exception as e:
                    log.warning("Could not send the Data Node fallback notification",
                                error=str(e))
                export_mode = "api"
        if export_mode == "opensearch" and os_config.hosts:
            from glogarch.opensearch.exporter import OpenSearchExporter
            exporter = OpenSearchExporter(
                server_config, os_config, self.settings.export,
                self.settings.rate_limit, self.db, integrity=self.settings.integrity,
            )
            # OpenSearch: no resume point — rely on per-chunk dedup to avoid gaps
            log.info("OpenSearch mode: using full range with per-chunk dedup")
            log.info("Scheduled export starting (OpenSearch)", time_from=str(time_from), time_to=str(time_to), keep_indices=keep_indices)
            job_id, progress_cb = self._export_progress_sink()
            try:
                result = await exporter.export(time_from=time_from, time_to=time_to, index_set_ids=index_set_ids, source=f"scheduled:opensearch:{schedule_name}", keep_indices=int(keep_indices) if keep_indices else None,
                                               progress_callback=progress_cb, job_id=job_id)
            except Exception as e:
                if progress_cb:
                    progress_cb({"phase": "error", "error": str(e), "pct": 100})
                raise
            self._publish_export_end(job_id, result)
        else:
            exporter = Exporter(
                server_config, self.settings.export,
                self.settings.rate_limit, self.db, integrity=self.settings.integrity,
            )

            first_stream = stream_ids[0] if stream_ids else None
            time_from, refill, resume_point = exporter.plan_scheduled_run(time_from, time_to, stream_ids)
            if resume_point:
                log.info("Resume point (API)", resume=str(resume_point), stream=first_stream)
                if refill:
                    log.info("Refilling gaps left by earlier runs", gaps=len(refill),
                             windows=[f"{a}..{b}" for a, b in refill[:10]])
                # Safety: if resume_point >= time_to, nothing new to export
                if time_from >= time_to and not refill:
                    log.info("Resume point is at or beyond time_to, nothing to export",
                             time_from=str(time_from), time_to=str(time_to))
                    return
            else:
                log.info("No resume point found (API), using full range", stream=first_stream)
            log.info("Scheduled export starting (API)", time_from=str(time_from), time_to=str(time_to), streams=stream_ids)
            job_id, progress_cb = self._export_progress_sink()
            try:
                result = await exporter.export(time_from=time_from, time_to=time_to, streams=stream_ids, source=f"scheduled:api:{schedule_name}",
                                               progress_callback=progress_cb, job_id=job_id,
                                               refill_windows=refill or None)
            except Exception as e:
                if progress_cb:
                    progress_cb({"phase": "error", "error": str(e), "pct": 100})
                raise
            self._publish_export_end(job_id, result)
        log.info("Scheduled export cancelled" if getattr(result, "cancelled", False)
                 else "Scheduled export completed",
                 chunks=result.chunks_exported,
                 skipped=result.chunks_skipped,
                 messages=result.messages_total,
                 index_sets_skipped=getattr(result, "index_sets_skipped", []))

    def _run_cleanup(self, schedule_name: str = "auto-cleanup", source: str | None = None) -> None:
        """Scheduled cleanup job. Also the Web UI's "Run now" (`source` says so), so
        both honour the schedule's own retention and share one running guard."""
        if self._running_jobs.get("cleanup"):
            log.warning("Cleanup already running, skipping scheduled run")
            return

        self._running_jobs["cleanup"] = True
        job_id = self._create_run_job(JobType.CLEANUP, source or f"scheduled:cleanup:{schedule_name}")
        try:
            # Honour the retention the SCHEDULE was saved with. `POST /api/schedules`
            # stores `{"retention_days": N}` in config_json and the Schedules page
            # displays it, but this handler used to ignore it and always apply
            # `settings.retention.retention_days` — so a schedule shown as "200
            # Days" actually ran with whatever config.yaml said (default 1095).
            # Either direction is bad: too large silently fills the disk, too
            # small silently deletes archives the operator meant to keep.
            import json as _json
            retention_days = None
            try:
                sched = next((s for s in self.db.list_schedules()
                              if s.name == schedule_name), None)
                if sched and sched.config_json:
                    val = (_json.loads(sched.config_json) or {}).get("retention_days")
                    if val:
                        retention_days = int(val)
            except Exception as e:
                log.warning("Could not read the schedule's retention setting; "
                            "falling back to config.yaml",
                            schedule=schedule_name, error=str(e))

            cleaner = Cleaner(self.settings.retention, self.settings.export, self.db, self.settings.op_audit)
            result = cleaner.cleanup(retention_days=retention_days)
            log.info("Scheduled cleanup completed",
                     retention_days=retention_days or self.settings.retention.retention_days,
                     retention_source="schedule" if retention_days else "config.yaml",
                     files_deleted=result.files_deleted,
                     bytes_freed=result.bytes_freed)
            mb = result.bytes_freed / (1024 * 1024)
            self._finish_run_job(
                job_id, JobStatus.COMPLETED,
                messages_done=result.files_deleted,
                messages_total=result.files_deleted,
                progress_pct=100.0,
                error_message=f"Deleted {result.files_deleted} files ({mb:.1f} MB)",
            )
        except Exception as e:
            from glogarch.utils.sanitize import sanitize
            log.error("Scheduled cleanup failed", error=str(e))
            self._finish_run_job(job_id, JobStatus.FAILED,
                                 error_message=sanitize(str(e)))
        finally:
            self._running_jobs["cleanup"] = False
            self._update_schedule_last_run(schedule_name)

    def _run_verify(self, schedule_name: str = "auto-verify", source: str | None = None) -> None:
        """Scheduled archive verification — checks SHA256 hash of all completed archives."""
        if self._running_jobs.get("verify"):
            log.warning("Verify already running, skipping scheduled run")
            return

        self._running_jobs["verify"] = True
        job_id = self._create_run_job(JobType.VERIFY, source or f"scheduled:verify:{schedule_name}")
        try:
            from glogarch.verify.verifier import Verifier
            verifier = Verifier(self.settings.export, self.db, integrity=self.settings.integrity)
            result = verifier.verify_all()
            log.info("Scheduled verify completed",
                     total=result.total_checked,
                     valid=result.valid,
                     corrupted=len(result.corrupted),
                     missing=len(result.missing_files))
            note = (f"{result.valid} valid, {len(result.corrupted)} corrupted, "
                    f"{len(result.missing_files)} missing of {result.total_checked} total")
            status = (JobStatus.FAILED
                      if result.corrupted or result.missing_files
                      else JobStatus.COMPLETED)
            self._finish_run_job(
                job_id, status,
                messages_done=result.total_checked,
                messages_total=result.total_checked,
                progress_pct=100.0,
                error_message=note,
            )
            if result.corrupted or result.missing_files:
                try:
                    from glogarch.notify.sender import notify_error
                    import asyncio
                    msg = f"Verify: {len(result.corrupted)} corrupted, {len(result.missing_files)} missing"
                    loop = asyncio.get_event_loop()
                    loop.create_task(notify_error("Verify", msg))
                except Exception as e:
                    log.warning("Verify-failure notification failed - corrupted archives were NOT reported to any channel", error=str(e))
        except Exception as e:
            from glogarch.utils.sanitize import sanitize
            log.error("Scheduled verify failed", error=str(e))
            self._finish_run_job(job_id, JobStatus.FAILED,
                                 error_message=sanitize(str(e)))
        finally:
            self._running_jobs["verify"] = False
            self._update_schedule_last_run(schedule_name)

    def _run_report_cleanup(self, schedule_name: str = "auto-report-cleanup") -> None:
        """Scheduled cleanup of generated report PDFs older than N days."""
        if self._running_jobs.get("report_cleanup"):
            return
        self._running_jobs["report_cleanup"] = True
        job_id = self._create_run_job(JobType.CLEANUP, f"scheduled:report-cleanup:{schedule_name}")
        try:
            import json as _json
            import os as _os
            days = 720
            for s in self.db.list_schedules():
                if s.name == schedule_name and s.config_json:
                    try:
                        days = int(_json.loads(s.config_json).get("days", 720))
                    except Exception as e:
                        log.warning("Could not parse report retention — falling back to 720 days", error=str(e))
                    break
            paths = self.db.prune_report_history(days=days)
            deleted = 0
            for p in paths:
                for f in (p, (p + ".sha256") if p else None):
                    try:
                        if f and _os.path.exists(f):
                            _os.remove(f)
                    except Exception as e:
                        log.warning("Report file delete failed during prune", error=str(e))
                deleted += 1
            log.info("Scheduled report cleanup completed", deleted=deleted, days=days)
            self._finish_run_job(job_id, JobStatus.COMPLETED, messages_done=deleted,
                                 messages_total=deleted, progress_pct=100.0,
                                 error_message=f"Deleted {deleted} reports older than {days} days")
        except Exception as e:
            from glogarch.utils.sanitize import sanitize
            log.error("Scheduled report cleanup failed", error=str(e))
            self._finish_run_job(job_id, JobStatus.FAILED, error_message=sanitize(str(e)))
        finally:
            self._running_jobs["report_cleanup"] = False
            self._update_schedule_last_run(schedule_name)

    def _update_schedule_last_run(self, name: str) -> None:
        try:
            schedules = self.db.list_schedules()
            for s in schedules:
                if s.name == name:
                    s.last_run_at = datetime.utcnow()
                    self.db.save_schedule(s)
                    break
        except Exception as e:
            log.warning("Schedule last_run DB write failed — schedule state now wrong in UI", error=str(e))

    def _create_run_job(self, job_type: JobType, source: str) -> str:
        """Create a Job History row for a scheduled run; returns job_id (uuid)
        on success, "" on failure. Best-effort — never blocks the actual job."""
        import uuid
        job_id = str(uuid.uuid4())
        try:
            self.db.create_job(JobRecord(
                id=job_id,
                job_type=job_type,
                status=JobStatus.RUNNING,
                source=source,
                started_at=datetime.utcnow(),
            ))
            return job_id
        except Exception:
            return ""

    def _finish_run_job(self, job_id: str, status: JobStatus, **fields) -> None:
        """Mark a run job complete/failed. No-op when job_id is empty."""
        if not job_id:
            return
        try:
            self.db.update_job(
                job_id,
                status=status,
                completed_at=datetime.utcnow(),
                **fields,
            )
        except Exception as e:
            log.warning("Job status write failed — job may show 'running' forever", error=str(e))

    _JOB_NAMES = {
        "export": "Automatic Export",
        "cleanup": "Automatic Cleanup",
        "verify": "Automatic Verify",
        "report_cleanup": "Automatic Report Cleanup",
    }

    def _job_callable(self, job_type: str):
        if job_type == "export":
            return self._run_export_in_thread
        if job_type == "cleanup":
            return self._run_cleanup
        if job_type == "verify":
            return self._run_verify
        if job_type == "report_cleanup":
            return self._run_report_cleanup
        return None

    def apply_schedule(self, sched: ScheduleRecord) -> None:
        """Add/update or remove a job in the running APScheduler based on the DB record.

        Called by Web UI handlers (save / toggle) so that DB changes take effect
        immediately without a service restart.
        """
        from apscheduler.jobstores.base import JobLookupError

        job_id = sched.name
        if not sched.enabled:
            try:
                self.scheduler.remove_job(job_id)
                log.info("Schedule unregistered (disabled)", name=job_id)
            except JobLookupError:
                pass
            return

        func = self._job_callable(sched.job_type)
        if func is None:
            log.warning("Unknown job_type, not registering",
                        name=job_id, type=sched.job_type)
            return

        cron_for_aps = posix_cron_to_apscheduler(sched.cron_expr)
        self.scheduler.add_job(
            func,
            trigger=CronTrigger.from_crontab(cron_for_aps),
            id=job_id,
            name=self._JOB_NAMES.get(sched.job_type, job_id),
            args=[sched.name],
            replace_existing=True,
        )
        log.info("Schedule registered", name=job_id, type=sched.job_type,
                 cron=sched.cron_expr,
                 cron_aps=(cron_for_aps if cron_for_aps != sched.cron_expr else None))

    def remove_schedule(self, name: str) -> None:
        """Remove a job from the running APScheduler if it exists."""
        from apscheduler.jobstores.base import JobLookupError
        try:
            self.scheduler.remove_job(name)
            log.info("Schedule removed from runtime", name=name)
        except JobLookupError:
            pass

    def _reconcile_cleanup_retention(self, existing: dict) -> None:
        """One-time safety net for the upgrade that made cleanup schedules honour
        their OWN retention_days.

        Until 1.13.56 a cleanup schedule stored `retention_days` and the UI showed
        it, but the scheduler always used `settings.retention.retention_days`.
        Simply starting to honour the stored value would make the FIRST cleanup
        after the upgrade delete everything between the two — e.g. a site showing
        "200 Days" whose config said 1095 would lose 200-1095-day-old archives at
        the next 04:00 run. An upgrade must never delete data that the previous
        version was keeping.

        So on startup, any stored value SHORTER than the retention actually in
        force is rewritten to the in-force value: behaviour is byte-for-byte what
        it was, and the number on screen finally matches reality. The operator can
        then set it deliberately in the UI, and from that point it is honoured.
        A LONGER stored value is applied as-is — that only keeps more data.

        It used to run on EVERY startup, so an operator who shortened the
        retention in the UI had it put back to config.yaml's value by the next
        restart (.36, 2026-11-03: set to 150 days, run, reset to 1095 by a
        deploy a minute later). A schedule saved from the UI since then carries
        `retention_set_in_ui` and is left alone. One saved by an older version
        cannot be told apart from a pre-1.13.56 value, so it is still
        reconciled: the safe direction.
        """
        import json as _json
        in_force = int(getattr(self.settings.retention, "retention_days", 0) or 0)
        if in_force <= 0:
            return
        for name, sched in existing.items():
            if sched.job_type != "cleanup" or not sched.config_json:
                continue
            try:
                cfg = _json.loads(sched.config_json) or {}
            except Exception as e:
                log.warning("Cleanup schedule config_json could not be parsed - its retention was NOT reconciled", error=str(e))
                continue
            stored = cfg.get("retention_days")
            try:
                stored = int(stored) if stored else None
            except (TypeError, ValueError):
                stored = None
            if stored is None or stored >= in_force or cfg.get("retention_set_in_ui"):
                continue
            cfg["retention_days"] = in_force
            sched.config_json = _json.dumps(cfg)
            try:
                self.db.save_schedule(sched)
                log.warning(
                    "Cleanup schedule retention set back to retention.retention_days — "
                    "it is shorter and was not saved by this version, so it may date "
                    "from before cleanup schedules honoured their own value, and "
                    "honouring it now could delete archives that version was keeping. "
                    "Set it again in the Schedules page if the shorter retention "
                    "is what you want; from then on it is kept.",
                    schedule=name, was_shown=stored, now_in_force=in_force)
            except Exception as e:
                log.error("Could not reconcile cleanup schedule retention",
                          schedule=name, error=str(e))

    def setup(self) -> None:
        """Configure scheduled jobs from settings.

        Bootstraps DB records from config.yaml on first run; afterwards, all
        scheduling is driven by DB records (which the Web UI can edit).
        """
        import json
        sched_config = self.settings.schedule
        existing = {s.name: s for s in self.db.list_schedules()}
        self._reconcile_cleanup_retention(existing)

        # Bootstrap auto-export from config.yaml on first run
        if sched_config.export_cron and "auto-export" not in existing:
            export_config = json.dumps({
                "mode": self.settings.export_mode,
                "days": sched_config.export_days,
                "server": self.settings.default_server or (self.settings.servers[0].name if self.settings.servers else ""),
                "index_set": "",
                "batch_size": self.settings.export.batch_size,
                "auto_resume": True,
            })
            rec = ScheduleRecord(
                name="auto-export",
                job_type="export",
                cron_expr=sched_config.export_cron,
                config_json=export_config,
                enabled=True,
            )
            self.db.save_schedule(rec)
            existing["auto-export"] = rec
            log.info("Bootstrapped auto-export from config.yaml",
                     cron=sched_config.export_cron)

        # Bootstrap auto-cleanup from config.yaml on first run
        if (sched_config.cleanup_cron and self.settings.retention.enabled
                and "auto-cleanup" not in existing):
            cleanup_config = json.dumps({
                "retention_days": self.settings.retention.retention_days,
            })
            rec = ScheduleRecord(
                name="auto-cleanup",
                job_type="cleanup",
                cron_expr=sched_config.cleanup_cron,
                config_json=cleanup_config,
                enabled=True,
            )
            self.db.save_schedule(rec)
            existing["auto-cleanup"] = rec
            log.info("Bootstrapped auto-cleanup from config.yaml",
                     cron=sched_config.cleanup_cron)

        # Auto-add the report-cleanup schedule (720-day retention) if missing.
        # Runs on every startup, so both fresh installs and upgrades from older
        # versions gain it automatically without touching config.yaml.
        if "auto-report-cleanup" not in existing:
            rec = ScheduleRecord(
                name="auto-report-cleanup",
                job_type="report_cleanup",
                cron_expr="0 4 * * *",
                config_json=json.dumps({"days": 720}),
                enabled=True,
            )
            self.db.save_schedule(rec)
            existing["auto-report-cleanup"] = rec
            log.info("Bootstrapped auto-report-cleanup (720-day retention)")

        # Register every DB schedule with APScheduler
        for sched in existing.values():
            self.apply_schedule(sched)

        # Register report schedules (beta)
        try:
            for rep in self.db.list_reports():
                self.apply_report(rep["name"])
        except Exception as e:
            log.warning("Report schedule registration failed", error=str(e))
        # Scheduled AI questions (1.39)
        try:
            for q in self.db.ai_schedules():
                self.apply_ai_question(q["id"])
        except Exception as e:
            log.warning("Scheduled AI question registration failed", error=str(e))

    # --- Reports (beta) ---

    def apply_report(self, name: str) -> None:
        """(Re)register a report's cron schedule with APScheduler."""
        import json
        job_id = f"report:{name}"
        try:
            self.scheduler.remove_job(job_id)
        except Exception as e:
            log.debug("No existing report job to remove before rescheduling", error=str(e))
        rep = self.db.get_report(name)
        if not rep or not rep.get("enabled"):
            return
        try:
            cfg = json.loads(rep.get("config_json") or "{}")
        except Exception:
            return
        cron = (cfg.get("schedule_cron") or "").strip()
        if not cron:
            return
        self.scheduler.add_job(
            self._run_report, trigger=CronTrigger.from_crontab(posix_cron_to_apscheduler(cron)),
            args=[name], id=job_id, replace_existing=True, misfire_grace_time=3600)
        log.info("Report scheduled", report=name, cron=cron)

    def remove_report(self, name: str) -> None:
        from apscheduler.jobstores.base import JobLookupError
        try:
            self.scheduler.remove_job(f"report:{name}")
        except JobLookupError:
            # Not registered — a disabled or never-scheduled report. Nothing to
            # remove, and "may keep firing" would be a false alarm here.
            log.debug("No scheduled job to remove for report", report=name)
        except Exception as e:
            log.warning("Report job could not be removed - it may keep firing until restart",
                        report=name, error=str(e))

    # --- Scheduled AI questions (1.39) ---

    def apply_ai_question(self, sid: int) -> bool:
        """(Re)register one scheduled AI question; True when it is registered. Off while AI chat is off,
        disabled, or its cron no longer passes the same check the save makes."""
        from glogarch.ai.scheduled import cron_problem
        job_id = f"ai-question:{int(sid)}"
        self.remove_ai_question(sid)
        q = self.db.ai_schedule(sid)
        if not q or not q.get("enabled") or not getattr(self.settings.ai, "enabled", False):
            return False
        why = cron_problem(q.get("cron") or "")
        if why:
            log.warning("Scheduled AI question not registered", schedule=q.get("name"), reason=why)
            return False
        self.scheduler.add_job(
            self._run_ai_question, trigger=CronTrigger.from_crontab(posix_cron_to_apscheduler(q["cron"])),
            args=[int(sid)], id=job_id, replace_existing=True, misfire_grace_time=1800, coalesce=True,
            max_instances=1)
        log.info("Scheduled AI question registered", schedule=q.get("name"), cron=q["cron"])
        return True

    def remove_ai_question(self, sid: int) -> None:
        from apscheduler.jobstores.base import JobLookupError
        try:
            self.scheduler.remove_job(f"ai-question:{int(sid)}")
        except JobLookupError:
            log.debug("No scheduled AI question job to remove", schedule=sid)

    def _run_ai_question(self, sid: int, source: str = "scheduled") -> None:
        """Run in a worker thread with its own loop: a question holds the model for minutes."""
        import threading

        def _work():
            import asyncio
            from glogarch.ai import scheduled
            res = asyncio.run(scheduled.run(self.settings, self.db, int(sid), source=source))
            if res.get("status") == "failed":
                log.warning("Scheduled AI question run failed", schedule=sid, error=res.get("error"))

        threading.Thread(target=_work, name=f"ai-question-{sid}", daemon=True).start()

    def _run_report(self, name: str) -> None:
        """Generate a scheduled report in a worker thread (Chromium is heavy)."""
        import threading

        def _work():
            import asyncio
            import json
            import uuid as _uuid
            from datetime import datetime as _dt
            from glogarch.report import generator
            from glogarch.utils.sanitize import sanitize
            rep = self.db.get_report(name)
            if not rep:
                return
            job_id = str(_uuid.uuid4())
            try:
                self.db.create_job(JobRecord(id=job_id, job_type=JobType.REPORT,
                                             status=JobStatus.RUNNING, source="scheduled:report",
                                             started_at=_dt.utcnow()))
            except Exception:
                job_id = None
            try:
                cfg = json.loads(rep.get("config_json") or "{}")
                cfg["name"] = name
                _res = asyncio.run(generator.generate_report(self.db, self.settings, cfg,
                                                             triggered_by="scheduled",
                                                             job_id=job_id))
                _units = int((_res or {}).get("units", 0) or 0)
                if job_id:
                    self.db.update_job(job_id, status=JobStatus.COMPLETED, completed_at=_dt.utcnow(),
                                       progress_pct=100.0, messages_done=_units, messages_total=_units,
                                       error_message=f"report={name}")
            except Exception as e:
                log.error("Scheduled report failed", report=name, error=str(e))
                if job_id:
                    try:
                        self.db.update_job(job_id, status=JobStatus.FAILED, completed_at=_dt.utcnow(),
                                           error_message=sanitize(str(e)))
                    except Exception as e:
                        log.warning("Report job FAILED-status write failed — job stuck 'running' in history", error=str(e))
                try:
                    self.db.record_report_history(name, "", "", 0, "failed", sanitize(str(e)),
                                                  triggered_by="scheduled")
                except Exception as e:
                    log.warning("Report failure history record failed — failure leaves no trace", error=str(e))

        threading.Thread(target=_work, daemon=True).start()

    def _run_disk_retention_check(self) -> None:
        """Daily internal check: estimate remaining archive-disk retention and
        notify when it drops below retention.disk_alert_months. Not a user
        schedule — a fixed internal heartbeat registered in start()."""
        # Piggy-back the daily heartbeat: prune old TERMINAL job-history rows
        # (they grow forever otherwise; the UI polls the jobs table every ~2 s,
        # so its size is a permanent CPU tax on the co-located VM).
        try:
            self.db.prune_jobs(int(getattr(self.settings.retention,
                                           "job_history_days", 365) or 0))
        except Exception as e:
            log.warning("Job-history prune failed", error=str(e))
        try:
            threshold = float(getattr(self.settings.retention, "disk_alert_months", 0) or 0)
            if threshold <= 0:
                return
            from glogarch.archive.storage import ArchiveStorage
            from glogarch.core.retention_estimate import estimate_archive_retention
            stats = self.db.get_archive_stats()
            sstats = ArchiveStorage(self.settings.export).get_storage_stats()
            try:
                self.db.record_disk_sample(sstats.get("available_mb") or 0)   # the dashboard's disk trend
            except Exception as e:
                log.warning("Disk sample not stored", error=str(e))
            avail = int((sstats.get("available_mb") or 0) * 1024 * 1024)
            est = estimate_archive_retention(
                stats.get("total_bytes") or 0, stats.get("earliest"),
                stats.get("latest"), avail)
            if not est.get("available"):
                return
            months = est["remaining_months"]
            if months >= threshold:
                return
            from glogarch.notify.sender import notify_disk_low
            asyncio.run(notify_disk_low(months, avail, est["bytes_per_month"]))
            log.warning("Archive disk retention low",
                        remaining_months=months, threshold=threshold)
        except Exception as e:
            log.warning("Disk retention check failed", error=str(e))

    def _run_datanode_cert_renewal(self) -> None:
        """Daily internal job: renew Graylog Data Node client certificates
        (beta) that are within a third of their lifetime of expiring. A failed
        renewal leaves the current certificate in place and notifies once it is
        close to expiring; the scheduled export itself also renews, and falls
        back to the Graylog API if the certificate cannot be used."""
        servers = [s for s in self.settings.servers
                   if s.opensearch is not None and s.opensearch.datanode]
        if not servers:
            return
        from glogarch.graylog.datanode import ensure_fresh, status as dn_status

        async def _all():
            for srv in servers:
                cfg, renewed, err = await ensure_fresh(self.settings, srv.name)
                if err:
                    st = dn_status(cfg)
                    days = st.get("days_left")
                    if days is None or days <= 14:
                        from glogarch.notify.sender import notify_datanode_renew_failed
                        await notify_datanode_renew_failed(
                            srv.name, st.get("not_after") or "?",
                            days if days is not None else "?", err)
        try:
            asyncio.run(_all())
        except Exception as e:
            log.warning("Data Node certificate renewal check failed", error=str(e))

    SECURITY_JOB_ID = "internal-security-analysis"

    def _run_security_analysis(self) -> None:
        """Internal job (only while security.enabled): one detector run."""
        from glogarch.security.runner import RUN_LOCK, _auto_ai_analysis, run_security_analysis, take_run_lock
        if not take_run_lock():
            log.info("Security analysis skipped: a run (Run now) is still going")
            return
        res: dict = {}
        try:
            res = asyncio.run(run_security_analysis(get_settings(), self.db, source="scheduled", ai_inline=False)) or {}
        except Exception as e:
            log.warning("Security analysis run failed", error=str(e))
        finally:
            RUN_LOCK.release()
        if res.get("_changes"):
            # minutes per incident: not under the lock, or no quick check could run meanwhile
            try:
                asyncio.run(_auto_ai_analysis(get_settings(), self.db, res["_changes"]))
            except Exception as e:
                log.warning("Automatic AI analysis failed", error=str(e))

    FAST_JOB_ID = "internal-security-quick-check"

    def _run_security_fast(self) -> None:
        """Internal job (only while security.enabled and fast_enabled): a few detections over a short window."""
        from glogarch.security.fastlane import run_quick_check
        try:
            run_quick_check(get_settings(), self.db)
        except Exception as e:
            log.warning("Quick check failed", error=str(e))

    def _apply_fast_schedule(self, cfg) -> None:
        try:
            self.scheduler.remove_job(self.FAST_JOB_ID)
        except Exception as e:  # JobLookupError: nothing registered yet
            log.debug("No quick check job to remove", error=str(e))
        from glogarch.security.fastlane import minutes_of
        minutes = minutes_of(cfg)
        if not minutes:
            return
        self.scheduler.add_job(self._run_security_fast, trigger=IntervalTrigger(minutes=minutes), id=self.FAST_JOB_ID,
                               replace_existing=True, max_instances=1, coalesce=True, misfire_grace_time=60)

    def apply_security_schedule(self) -> bool:
        """(Re)register or remove the security job from the CURRENT settings.
        Called at start and after the settings are saved; a settings write alone
        registers nothing with APScheduler. Returns whether a job is registered."""
        cfg = get_settings().security
        try:
            self.scheduler.remove_job(self.SECURITY_JOB_ID)
        except Exception as e:  # JobLookupError: nothing registered yet
            log.debug("No security job to remove", error=str(e))
        # each on its own: one that fails (a hand-edited value) must not stop the analysis job
        for step in (self._apply_ti_schedule, self._apply_sigma_library_schedule, self._apply_digest_schedule,
                     self._apply_briefing_schedule, self._apply_hunt_schedule, self._apply_archive_index_schedule,
                     self._apply_fast_schedule):
            try:
                step(cfg)
            except Exception as e:
                log.warning("A security sub-schedule could not be registered", step=step.__name__, error=str(e))
        if not cfg.enabled:
            return False
        minutes = max(5, min(int(cfg.interval_minutes or 15), 1440))
        # counted from the last run: a restart or a settings save must not put the analysis off by a whole
        # interval again (what arrives in between could fall outside the next run's window)
        first = {}
        try:
            last = self.db.list_security_runs(limit=1)
            first = {"next_run_time": self._next_run_after([last[0]["started_at"] if last else None], minutes / 60)}
        except Exception as e:      # still registered, a full interval from now
            log.warning("The time of the last security analysis could not be read", error=str(e))
        self.scheduler.add_job(
            self._run_security_analysis, trigger=IntervalTrigger(minutes=minutes),
            id=self.SECURITY_JOB_ID, replace_existing=True, max_instances=1,
            coalesce=True, misfire_grace_time=600, **first)
        return True

    DIGEST_JOB_ID = "internal-security-digest"

    def _run_security_digest(self) -> None:
        """Internal job (only while security.digest_enabled): the weekly summary."""
        try:
            from glogarch.security.digest import send_digest
            asyncio.run(send_digest(get_settings(), self.db))
        except Exception as e:
            log.warning("Weekly security summary failed", error=str(e))

    def _apply_digest_schedule(self, cfg) -> None:
        try:
            self.scheduler.remove_job(self.DIGEST_JOB_ID)
        except Exception as e:  # JobLookupError: nothing registered yet
            log.debug("No security digest job to remove", error=str(e))
        if not getattr(cfg, "digest_enabled", False):
            return
        from glogarch.security.digest import digest_cron_problem
        cron = (cfg.digest_cron or "0 8 * * 1").strip()
        why = digest_cron_problem(cron)
        if why:   # never saved through the API (any more); the default keeps it working
            log.warning("Invalid security digest cron, using Monday 08:00", cron=cron, error=why)
            cron = "0 8 * * 1"
        trigger = CronTrigger.from_crontab(posix_cron_to_apscheduler(cron))
        self.scheduler.add_job(self._run_security_digest, trigger=trigger, id=self.DIGEST_JOB_ID,
                               replace_existing=True, max_instances=1, coalesce=True, misfire_grace_time=3600)

    INDEX_JOB_ID = "internal-archive-index"

    def _run_archive_index(self) -> None:
        """Internal job (only while security.archive_index): index the archives that are missing."""
        from glogarch.archive.index_builder import build
        r = build(get_settings(), self.db)
        if r["indexed"] or r["failed"]:
            log.info("Archive index extended", **r)

    def _apply_archive_index_schedule(self, cfg) -> None:
        try:
            self.scheduler.remove_job(self.INDEX_JOB_ID)
        except Exception as e:  # JobLookupError: nothing registered yet
            log.debug("No archive index job to remove", error=str(e))
        if not getattr(cfg, "archive_index", False):
            return
        from glogarch.archive.index_builder import EVERY_MINUTES
        self.scheduler.add_job(
            self._run_archive_index, trigger=IntervalTrigger(minutes=EVERY_MINUTES), id=self.INDEX_JOB_ID,
            replace_existing=True, max_instances=1, coalesce=True, misfire_grace_time=600,
            next_run_time=datetime.now(self.scheduler.timezone) + timedelta(seconds=20))

    BRIEFING_JOB_ID = "internal-security-briefing"

    def _run_security_briefing(self) -> None:
        """Internal job (only while security.briefing_enabled): the daily briefing."""
        try:
            from glogarch.security.briefing import send_briefing
            asyncio.run(send_briefing(get_settings(), self.db))
        except Exception as e:
            log.warning("Daily security briefing failed", error=str(e))

    def _apply_briefing_schedule(self, cfg) -> None:
        try:
            self.scheduler.remove_job(self.BRIEFING_JOB_ID)
        except Exception as e:  # JobLookupError: nothing registered yet
            log.debug("No security briefing job to remove", error=str(e))
        if not getattr(cfg, "briefing_enabled", False):
            return
        from glogarch.security.digest import digest_cron_problem
        cron = (cfg.briefing_cron or "0 8 * * *").strip()
        why = digest_cron_problem(cron)
        if why:
            log.warning("Invalid security briefing cron, using 08:00 every day", cron=cron, error=why)
            cron = "0 8 * * *"
        self.scheduler.add_job(
            self._run_security_briefing, trigger=CronTrigger.from_crontab(posix_cron_to_apscheduler(cron)),
            id=self.BRIEFING_JOB_ID, replace_existing=True, max_instances=1, coalesce=True, misfire_grace_time=3600)

    HUNT_JOB_ID = "internal-security-hunt"

    def _run_security_hunt(self) -> None:
        """Internal job (only while security.hunt_enabled): the AI threat hunt."""
        from glogarch.security import hunt
        settings = get_settings()
        try:
            hunt.begin()
            hid = asyncio.run(hunt.hunt(settings, self.db, lang=settings.notify.language, trigger="scheduled",
                                        username="scheduler"))
            h = self.db.get_hunt(hid) or {}
            self.db.audit("security_hunt", f"hunt={hid} trigger=scheduled status={h.get('status')} "
                                           f"leads={h.get('leads')} findings={h.get('findings')}", "scheduler", "")
        except Exception as e:
            log.warning("Scheduled threat hunt failed", error=str(e))

    def _apply_hunt_schedule(self, cfg) -> None:
        try:
            self.scheduler.remove_job(self.HUNT_JOB_ID)
        except Exception as e:  # JobLookupError: nothing registered yet
            log.debug("No threat hunt job to remove", error=str(e))
        if not getattr(cfg, "hunt_enabled", False):
            return
        from glogarch.security.digest import digest_cron_problem
        cron = (cfg.hunt_cron or "30 6 * * *").strip()
        why = digest_cron_problem(cron)
        if why:
            log.warning("Invalid threat hunt cron, using 06:30 every day", cron=cron, error=why)
            cron = "30 6 * * *"
        self.scheduler.add_job(
            self._run_security_hunt, trigger=CronTrigger.from_crontab(posix_cron_to_apscheduler(cron)),
            id=self.HUNT_JOB_ID, replace_existing=True, max_instances=1, coalesce=True, misfire_grace_time=3600)

    SIGMA_LIB_JOB_ID = "internal-sigma-library-refresh"

    def _run_sigma_library_refresh(self) -> None:
        """Internal job (only while security.sigma_library_enabled): check SigmaHQ's latest release."""
        from glogarch.security.sigma_library import refresh
        try:
            res = asyncio.run(refresh(get_settings(), self.db))
            log.info("Sigma library checked", result={k: v for k, v in res.items() if k != "updated_rules"},
                     updated_rules=len(res.get("updated_rules") or []))
        except Exception as e:
            log.warning("Sigma library refresh failed", error=str(e))

    def _run_sigma_reconvert(self) -> None:
        """Once after an upgrade that changed the Sigma converter: stored rules follow it."""
        from glogarch.security.sigma_library import reconvert_after_upgrade
        try:
            reconvert_after_upgrade(self.db, get_settings().security.sigma_field_map)
        except Exception as e:
            log.warning("Sigma rules could not be converted again after the upgrade", error=str(e))

    @staticmethod
    def _next_run_after(last_times: list, hours: float):
        """When an interval job should first run, from when it last ran: in a minute when
        it never ran or is overdue, else when its interval ends. An IntervalTrigger counts
        from registration, and every start and settings save re-registers: a site that
        restarted more often than the interval never refreshed (found by a review)."""
        from datetime import timedelta as _td, timezone as _tz
        from glogarch.security.runner import parse_db_ts
        soon = datetime.now().astimezone() + _td(minutes=1)
        times = [parse_db_ts(t) if isinstance(t, str) else t for t in last_times]
        if not times or any(t is None for t in times):
            return soon
        due = min(times).replace(tzinfo=_tz.utc) + _td(hours=hours)   # DB times are naive UTC
        return max(soon, due.astimezone())

    def _apply_sigma_library_schedule(self, cfg) -> None:
        try:
            self.scheduler.remove_job(self.SIGMA_LIB_JOB_ID)
        except Exception as e:  # JobLookupError: nothing registered yet
            log.debug("No Sigma library job to remove", error=str(e))
        if not getattr(cfg, "sigma_library_enabled", False):
            return
        meta = self.db.sigma_library_meta()
        last = [meta.get("checked_at")] if meta.get("count") else []   # never downloaded: soon
        self.scheduler.add_job(
            self._run_sigma_library_refresh, trigger=IntervalTrigger(hours=24), id=self.SIGMA_LIB_JOB_ID,
            replace_existing=True, max_instances=1, coalesce=True, misfire_grace_time=3600,
            next_run_time=self._next_run_after(last, 24))

    TI_JOB_ID = "internal-threat-intel-refresh"

    def _run_ti_refresh(self) -> None:
        """Internal job (only while security.ti_enabled): download the feeds."""
        from glogarch.security.threat_intel import refresh
        cfg = get_settings().security
        try:
            res = asyncio.run(refresh(self.db, cfg.ti_feeds))
            log.info("Threat-intel feeds refreshed", result=res)
        except Exception as e:
            log.warning("Threat-intel refresh failed", error=str(e))
            return
        self._look_back_after_lists()

    LOOK_BACK_TRIES = 20
    LOOK_BACK_WAIT_SEC = 60

    def _look_back_after_lists(self) -> None:
        """The automatic look back in the archives, once a list was read (while it is turned on).
        Another one may be running, asked for on the page or after the other list: wait for it."""
        import time
        from glogarch.security.retro_run import Busy, start_feeds
        cfg = get_settings().security
        if not (cfg.retro_auto and cfg.archive_index):
            return
        for n in range(self.LOOK_BACK_TRIES):
            try:
                start_feeds(get_settings(), self.db, by="", wait=True)
                return
            except Busy as e:
                if n == self.LOOK_BACK_TRIES - 1:
                    log.warning("The look back after the list refresh was skipped", error=str(e))
                    return
                time.sleep(self.LOOK_BACK_WAIT_SEC)
            except Exception as e:
                log.warning("The look back after the list refresh failed", error=str(e))
                return

    def _apply_ti_schedule(self, cfg) -> None:
        try:
            self.scheduler.remove_job(self.TI_JOB_ID)
        except Exception as e:  # JobLookupError: nothing registered yet
            log.debug("No threat-intel job to remove", error=str(e))
        if not getattr(cfg, "ti_enabled", False):
            return
        hours = max(1, min(int(cfg.ti_refresh_hours or 24), 168))
        status = self.db.ti_status()
        # the attempt time of each enabled feed (a failed one counts too: it retries on schedule)
        last = [max(filter(None, ((status.get(f) or {}).get("tried_at"),
                                  (status.get(f) or {}).get("refreshed_at"))), default=None)
                for f in cfg.ti_feeds]
        self.scheduler.add_job(
            self._run_ti_refresh, trigger=IntervalTrigger(hours=hours), id=self.TI_JOB_ID,
            replace_existing=True, max_instances=1, coalesce=True, misfire_grace_time=3600,
            next_run_time=self._next_run_after(last, hours))

    IDENTITY_JOB_ID = "internal-identity-refresh"

    def _run_identity_refresh(self) -> None:
        """Internal job (only while AI chat is on): rebuild each server's identity directory."""
        from glogarch.identity.directory import refresh
        settings = get_settings()
        for server in settings.servers:
            try:
                res = asyncio.run(refresh(settings, self.db, server))
                log.info("Identity directory refreshed", server=server.name, result=res)
            except Exception as e:
                log.warning("Identity directory refresh failed", server=server.name, error=str(e))

    def apply_identity_schedule(self) -> bool:
        """(Re)register the daily identity directory rebuild from the CURRENT settings (at start and
        after the AI settings are saved): only while AI chat is on and identity expansion is wanted."""
        try:
            self.scheduler.remove_job(self.IDENTITY_JOB_ID)
        except Exception as e:  # JobLookupError: nothing registered yet
            log.debug("No identity job to remove", error=str(e))
        ai = get_settings().ai
        if not (ai.enabled and getattr(ai, "identity_expand", True)):
            return False
        last = []
        for server in get_settings().servers:
            _, at = self.db.identity_get(server.name, "directory")
            last.append(at)
        self.scheduler.add_job(
            self._run_identity_refresh, trigger=IntervalTrigger(hours=24), id=self.IDENTITY_JOB_ID,
            replace_existing=True, max_instances=1, coalesce=True, misfire_grace_time=3600,
            next_run_time=self._next_run_after(last, 24))
        return True

    OPS_JOB_ID = "internal-cluster-ops"

    def _run_cluster_ops(self) -> None:
        """Internal job (only while Cluster Ops is on): new write failures, their senders, field
        checks; once a day after `digest_hour`, a summary of yesterday's failures."""
        from glogarch.clusterops.collector import digest_rows, run_check
        settings = get_settings()
        cfg = settings.ops
        for server in settings.servers:
            try:
                res = asyncio.run(run_check(settings, self.db, server))
                if res.get("errors"):
                    log.warning("Cluster Ops check had errors", server=server.name, errors=res["errors"][:3])
            except Exception as e:
                log.warning("Cluster Ops check failed", server=server.name, error=str(e))
                continue
            try:
                now = datetime.now().astimezone()
                sent, _ = self.db.ops_get(server.name, "digest_day")
                today = now.strftime("%Y-%m-%d")
                if cfg.digest and now.hour >= int(cfg.digest_hour or 0) and sent != today:
                    day = (now - timedelta(days=1)).strftime("%Y-%m-%d")
                    rows = digest_rows(self.db, server.name, day)
                    if rows and cfg.notify:
                        from glogarch.notify.sender import notify_ops_digest
                        asyncio.run(notify_ops_digest(server.name, day, rows))
                    self.db.ops_set(server.name, "digest_day", today)
            except Exception as e:
                log.warning("Cluster Ops daily summary failed", server=server.name, error=str(e))
        try:
            self.db.ops_prune(90)
            from glogarch.clusterops.capture import KEEP_ROWS
            for server in settings.servers:
                self.db.ops_caught_prune(server.name, cfg.capture_days, KEEP_ROWS)
        except Exception as e:
            log.warning("Cluster Ops prune failed", error=str(e))

    def apply_ops_schedule(self) -> bool:
        """(Re)register the Cluster Ops check from the CURRENT settings (at start and after the
        page's settings are saved). Returns whether a job is registered."""
        try:
            self.scheduler.remove_job(self.OPS_JOB_ID)
        except Exception as e:  # JobLookupError: nothing registered yet
            log.debug("No Cluster Ops job to remove", error=str(e))
        cfg = get_settings().ops
        if not cfg.enabled:
            return False
        minutes = max(1, min(int(cfg.interval_minutes or 60), 1440))
        self.scheduler.add_job(
            self._run_cluster_ops, trigger=IntervalTrigger(minutes=minutes), id=self.OPS_JOB_ID,
            replace_existing=True, max_instances=1, coalesce=True, misfire_grace_time=600,
            next_run_time=datetime.now() + timedelta(seconds=60))
        return True

    PERF_JOB_ID = "internal-ops-perf"

    def _run_perf(self) -> None:
        """Internal job: one performance sample of every Graylog server, judged and followed."""
        from glogarch.clusterops.perf import run_sample
        settings = get_settings()

        async def every():
            await asyncio.gather(*(run_sample(settings, self.db, s) for s in settings.servers))
        try:
            asyncio.run(every())        # run_sample logs and keeps its own errors
        except Exception as e:
            log.warning("Performance samples failed", error=str(e))
        try:
            for s in settings.servers:
                self.db.perf_prune(s.name, settings.ops.perf_days)
        except Exception as e:
            log.warning("Performance samples not pruned", error=str(e))

    def apply_perf_schedule(self) -> bool:
        """(Re)register the performance samples from the CURRENT settings. Returns whether a job is registered."""
        try:
            self.scheduler.remove_job(self.PERF_JOB_ID)
        except Exception as e:  # JobLookupError: nothing registered yet
            log.debug("No performance job to remove", error=str(e))
        cfg = get_settings().ops
        if not cfg.perf_enabled:
            return False
        sec = max(15, min(int(cfg.perf_interval_seconds or 60), 3600))
        self.scheduler.add_job(
            self._run_perf, trigger=IntervalTrigger(seconds=sec), id=self.PERF_JOB_ID,
            replace_existing=True, max_instances=1, coalesce=True, misfire_grace_time=sec,
            next_run_time=datetime.now() + timedelta(seconds=30))
        return True

    IPAM_JOB_ID = "internal-ipam-refresh"

    def _run_ipam_refresh(self) -> None:
        """Internal job (only while a use that needs a list is on): jt-ipam's subnets, devices, agents."""
        from glogarch.integrations.ipam import refresh_subnets
        from glogarch.integrations.ipam_assets import refresh_assets
        try:
            res = asyncio.run(refresh_subnets(get_settings(), self.db))
            log.info("jt-ipam subnets refreshed", result={k: res.get(k) for k in ("count", "error", "skipped")})
        except Exception as e:
            log.warning("jt-ipam subnet refresh failed", error=str(e))
        try:
            res = asyncio.run(refresh_assets(get_settings(), self.db))
            if not res.get("skipped"):
                log.info("jt-ipam devices and agents refreshed",
                         result={k: (res.get(k) or {}).get("count") for k in ("devices", "agents")})
        except Exception as e:
            log.warning("jt-ipam device refresh failed", error=str(e))

    def apply_ipam_schedule(self) -> bool:
        """(Re)register the daily jt-ipam sync from the CURRENT settings (at start and
        after the jt-ipam settings are saved). Returns whether a job is registered."""
        from glogarch.integrations.ipam import ready
        try:
            self.scheduler.remove_job(self.IPAM_JOB_ID)
        except Exception as e:  # JobLookupError: nothing registered yet
            log.debug("No jt-ipam job to remove", error=str(e))
        cfg = get_settings().ipam
        # the use whose last attempt is oldest decides: one just switched on is read now
        keys = [k for k, on in (("status", cfg.use_internal), ("assets_status", cfg.use_assets)) if on]
        if not (ready(cfg) and keys):
            return False
        tried = [(self.db.ipam_get(k)[0] or {}).get("tried_at") for k in keys]
        last = [min(tried)] if all(tried) else []
        self.scheduler.add_job(
            self._run_ipam_refresh, trigger=IntervalTrigger(hours=24), id=self.IPAM_JOB_ID,
            replace_existing=True, max_instances=1, coalesce=True, misfire_grace_time=3600,
            next_run_time=self._next_run_after(last, 24))
        return True

    MISP_JOB_ID = "internal-misp-sync"

    def _run_misp_sync(self) -> None:
        """Internal job (only while a MISP is connected): read its indicators."""
        import time
        from glogarch.integrations.misp import sync
        for _ in range(self.LOOK_BACK_TRIES):
            res = asyncio.run(sync(get_settings(), self.db))
            if not res.get("busy"):
                break
            time.sleep(15)              # one started on the page, or with the settings before a change
        if res.get("skipped") or res.get("error"):
            return                      # the error is logged and kept for the page
        log.info("MISP indicators read", result={k: res.get(k) for k in ("count", "rows", "events", "seconds")})
        self._look_back_after_lists()

    def apply_misp_schedule(self, soon: bool = False) -> bool:
        """(Re)register the MISP sync from the CURRENT settings (at start and after they are saved).
        `soon`: read now, whatever was read before (other settings, or the first time)."""
        from glogarch.integrations.misp import FEED, ready
        try:
            self.scheduler.remove_job(self.MISP_JOB_ID)
        except Exception as e:  # JobLookupError: nothing registered yet
            log.debug("No MISP job to remove", error=str(e))
        cfg = get_settings().misp
        if not ready(cfg):
            return False
        hours = max(1, min(int(cfg.refresh_hours or 24), 168))
        st = self.db.ti_status().get(FEED) or {}
        last = [max(filter(None, (st.get("tried_at"), st.get("refreshed_at"))), default=None)]
        self.scheduler.add_job(
            self._run_misp_sync, trigger=IntervalTrigger(hours=hours), id=self.MISP_JOB_ID,
            replace_existing=True, max_instances=1, coalesce=True, misfire_grace_time=3600,
            next_run_time=datetime.now().astimezone() + timedelta(seconds=1) if soon else self._next_run_after(last, hours))
        return True

    OFFSITE_JOB_ID = "internal-offsite-copy"
    DRILL_JOB_ID = "internal-restore-drill"

    def _run_offsite(self) -> None:
        """Internal job (only while off-site copies are on). In a thread of its own: a network drive that
        hangs would hold one of the scheduler's threads, and with it the end of the service."""
        from glogarch.offsite import runner
        runner.start(get_settings(), self.db, "scheduled:offsite")

    def apply_offsite_schedule(self) -> bool:
        """(Re)register the off-site copy from the CURRENT settings (at start and after they are saved)."""
        from glogarch.offsite import runner
        try:
            self.scheduler.remove_job(self.OFFSITE_JOB_ID)
        except Exception as e:  # JobLookupError: nothing registered yet
            log.debug("No off-site job to remove", error=str(e))
        cfg = get_settings().offsite
        if not runner.ready(cfg):
            return False
        hours = max(1, min(int(cfg.check_hours or 1), 24))
        st, _ = self.db.ops_get("", runner.STATE)
        self.scheduler.add_job(
            self._run_offsite, trigger=IntervalTrigger(hours=hours), id=self.OFFSITE_JOB_ID,
            replace_existing=True, max_instances=1, coalesce=True, misfire_grace_time=3600,
            next_run_time=self._next_run_after([(st or {}).get("ran_at")], hours))
        return True

    def _run_restore_drill(self) -> None:
        """Internal job, once a day while drills are on: is one due?"""
        from glogarch.offsite import drill
        settings = get_settings()
        if drill.due(settings.restore_drill, self.db.drill_list(100), datetime.utcnow()):
            drill.start(settings, self.db, "scheduled", source="scheduled:drill")

    def apply_drill_schedule(self) -> bool:
        try:
            self.scheduler.remove_job(self.DRILL_JOB_ID)
        except Exception as e:  # JobLookupError: nothing registered yet
            log.debug("No restore drill job to remove", error=str(e))
        cfg = get_settings().restore_drill
        if not cfg.enabled:
            return False
        self.scheduler.add_job(
            self._run_restore_drill, trigger=CronTrigger(hour=max(0, min(int(cfg.hour), 23)), minute=30),
            id=self.DRILL_JOB_ID, replace_existing=True, max_instances=1, coalesce=True, misfire_grace_time=3600)
        return True

    def start(self) -> None:
        """Start the scheduler."""
        from glogarch.utils import jobctl
        jobctl.start()
        self.setup()
        try:
            self.apply_security_schedule()
        except Exception as e:
            log.warning("Failed to register security analysis", error=str(e))
        self.scheduler.add_job(self._run_sigma_reconvert, id="internal-sigma-reconvert", replace_existing=True,
                               misfire_grace_time=None)    # no trigger: once, now
        try:
            self.apply_ipam_schedule()
        except Exception as e:
            log.warning("Failed to register the jt-ipam subnet sync", error=str(e))
        try:
            self.apply_misp_schedule()
        except Exception as e:
            log.warning("Failed to register the MISP sync", error=str(e))
        try:
            self.apply_offsite_schedule()
        except Exception as e:
            log.warning("Failed to register the off-site copy", error=str(e))
        try:
            self.apply_drill_schedule()
        except Exception as e:
            log.warning("Failed to register the restore drill", error=str(e))
        try:
            self.apply_identity_schedule()
        except Exception as e:
            log.warning("Failed to register the identity directory rebuild", error=str(e))
        try:
            self.apply_ops_schedule()
        except Exception as e:
            log.warning("Failed to register the Cluster Ops check", error=str(e))
        try:
            self.apply_perf_schedule()
        except Exception as e:
            log.warning("Failed to register the performance samples", error=str(e))
        try:
            self.scheduler.add_job(
                self._run_datanode_cert_renewal,
                trigger=CronTrigger.from_crontab("45 4 * * *"),
                id="internal-datanode-cert-renewal", replace_existing=True,
                misfire_grace_time=3600)
        except Exception as e:
            log.warning("Failed to register Data Node certificate renewal", error=str(e))
        # Internal daily heartbeat (not a user schedule): warn when the projected
        # archive-disk retention drops below retention.disk_alert_months.
        try:
            self.scheduler.add_job(
                self._run_disk_retention_check,
                trigger=CronTrigger.from_crontab("30 4 * * *"),
                id="internal-disk-retention-check", replace_existing=True,
                misfire_grace_time=3600)
        except Exception as e:
            log.warning("Failed to register disk retention check", error=str(e))
        self.scheduler.start()
        log.info("Scheduler started")
        self._look_for_gaps()      # what is there now, so that later runs can tell what is new

    def stop(self) -> None:
        """Stop the scheduler."""
        from glogarch.utils import jobctl
        jobctl.stop_all(wait=5)
        self.scheduler.shutdown(wait=False)
        self.db.close()
        log.info("Scheduler stopped")

