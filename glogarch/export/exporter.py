# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Export orchestrator — coordinates search, storage, and DB for archiving."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from glogarch.archive.storage import ArchiveStorage


def not_in_the_future(archives: list) -> list:
    """The archives a run may continue from: those that do not end in the future."""
    limit = datetime.now(timezone.utc).replace(tzinfo=None) + FUTURE_SLACK
    return [a for a in archives if a.time_to and _ensure_naive(a.time_to) <= limit]


def _ensure_naive(dt: datetime) -> datetime:
    """Strip timezone info for consistent comparison."""
    if dt.tzinfo is not None:
        return dt.replace(tzinfo=None)
    return dt
from glogarch.core.config import ExportConfig, GraylogServerConfig, RateLimitConfig
from glogarch.core.database import FUTURE_SLACK, ArchiveDB
from glogarch.core.models import (
    ArchiveMetadata,
    ArchiveRecord,
    ArchiveStatus,
    JobRecord,
    JobStatus,
    JobType,
)
from glogarch.graylog.client import GraylogClient
from glogarch.graylog.search import GraylogSearch
from glogarch.graylog.system import SystemMonitor
from glogarch.export.health_guard import BackpressureStop, HealthGuard
from glogarch.ratelimit.limiter import RateLimiter
from glogarch import __version__
from glogarch.utils.errtext import exc_text
from glogarch.utils.logging import get_logger

log = get_logger("export")

# A hole between archives shorter than this is boundary rounding, not a missed chunk.
GAP_MIN_SECONDS = 60

# Global lock to prevent concurrent exports against the same Graylog server
_export_lock: dict[str, bool] = {}

# job_id -> live exporter, so /jobs/{id}/cancel can reach a run that has no
# progress_callback. Cancellation used to work ONLY through the callback
# raising, which the Web UI supplies but the SCHEDULER does not — so cancelling
# a scheduled export marked the job "cancelled" in the UI while the coroutine
# kept running and held the per-server lock. Every subsequent nightly run then
# logged "Previous export still holds lock, skipping this scheduled run" and a
# customer's archiving silently stopped for ~4 weeks (only a restart cleared
# it). Mirrors the import side's get_import_control().
_active_exporters: dict[str, object] = {}


def is_export_running(server_name: str) -> bool:
    """Is an API-mode export holding this server's lock right now?

    Exposed so callers can REPORT the conflict instead of re-deriving it.
    Advisory only — the authoritative check is still inside export(), which
    holds the lock; a caller that passes here and then loses the race gets the
    same RuntimeError as before.
    """
    return bool(_export_lock.get(server_name))


def register_exporter(job_id: str, exporter) -> None:
    if job_id:
        _active_exporters[job_id] = exporter


def unregister_exporter(job_id: str) -> None:
    _active_exporters.pop(job_id, None)


def get_export_control(job_id: str):
    """The live exporter for this job id, or None if it already finished."""
    return _active_exporters.get(job_id)


def normalize_index_set_ids(raw, config_index_sets=None):
    """Normalize a schedule/request ``index_set`` value into a list of index-set IDs
    (or ``None`` = cover ALL index sets). This is the single source of truth for how
    every entry point (scheduler, Web API, run-now) reads the field, so an
    OpenSearch-mode export never silently archives only the default index set.

    Accepts, and is backward-compatible with the historical single-string field:
      - a list of ids  -> those ids
      - ``"*"``        -> None  (explicit ALL index sets)
      - a single id    -> [id]
      - ``""`` / None  -> ``config_index_sets`` if set, else None (ALL)

    Passing ``None`` downstream makes ``OpenSearchExporter._resolve_prefixes`` cover
    every index set — the safe default for an archival tool.
    """
    if isinstance(raw, (list, tuple)):
        ids = [x for x in raw if x]
        return ids or None
    if isinstance(raw, str):
        s = raw.strip()
        if s == "*":
            return None
        if s:
            return [s]
    # empty / None -> fall back to the global config restriction, else ALL
    if config_index_sets:
        ids = [x for x in config_index_sets if x]
        return ids or None
    return None


class ExportCancelled(Exception):
    """The operator cancelled this export.

    ONE signal, ONE type. Cancellation used to be a bare
    `RuntimeError("Job cancelled by user")` raised by the Web UI's progress
    callback and recognised by substring at several sites — reword one and the
    others silently stop matching. It also reached the exporter through the
    same `except Exception` that catches a real chunk/index failure, so a cancel
    was filed as a failure and the run finished as COMPLETED.

    Now: the exporter's own `_check_cancel()` raises this at every checkpoint
    (so scheduled runs, which have no callback, unwind the same way the Web UI
    ones do), the Web UI callback raises this too, and exactly one handler per
    run turns it into status=CANCELLED.
    """


def _is_cancellation(exc: BaseException) -> bool:
    """Is this exception the operator's cancel rather than a failure?

    `ExportCancelled` is the contract. The substring fallback remains only for
    the importer's older `RuntimeError("Job cancelled by user")` sites, which
    share the notification filter.
    """
    return isinstance(exc, ExportCancelled) or \
        "cancelled by user" in str(exc).lower()


def fire_progress_after_record(exporter, progress_callback, info: dict) -> None:
    """Fire a progress callback AFTER an archive has been recorded.

    If the callback raises the cancel here, the unit it reports on is already
    complete, checksummed and in the database — raising out of it would drop a
    recorded archive from the count (the '0 records beside 48 MB' symptom). So a
    cancel raised here only sets the exporter's flag; the very next checkpoint
    raises it, with the count intact. Shared by both export modes.
    """
    try:
        progress_callback(info)
    except Exception as e:
        if _is_cancellation(e):
            exporter._cancelled = True
            return
        raise


def backpressure_stop_summary(stop_message: str, archived: int) -> str:
    """The job/notification text for a run ended by BackpressureStop."""
    return (f"{stop_message} {archived:,} record(s) were archived in this run before "
            f"the stop and stay archived; the next run continues from there.")


class ExportResult:
    """Result of an export operation."""

    def __init__(self):
        self.chunks_exported: int = 0
        self.chunks_skipped: int = 0
        self.messages_total: int = 0
        self.files_written: list[str] = []
        self.errors: list[str] = []
        # Sub-second overflows: a chunk WAS archived, but one millisecond in it
        # held >RESULT_WINDOW messages that Graylog's offset-paginated REST API
        # cannot read past. These are NOT failures (the chunk is saved and will
        # NOT be retried); they are a precise, non-retryable partial loss that
        # needs OpenSearch Direct mode. Kept separate from `errors` so a run
        # with only overflows is not mislabelled "chunks failed, will retry".
        self.truncations: list[str] = []
        # Structured form of the same overflows for the notification:
        # [{"timestamp", "kept", "total", "unread"}] — total/unread None when
        # the count could not be taken.
        self.overflow_windows: list[dict] = []
        self.job_id: str = ""
        # Holes left by earlier runs (a chunk that failed) that this run was
        # asked to fill again, and the records it found there.
        self.gaps_refilled: int = 0
        self.refill_records: int = 0
        self.original_bytes: int = 0
        self.compressed_bytes: int = 0
        self.duration_seconds: float = 0.0
        # Names of Graylog index sets NOT covered by this OpenSearch export (empty
        # in the default all-index-sets case). Surfaced so a partial export — e.g.
        # one deliberately restricted to specific index sets — is never silent.
        self.index_sets_skipped: list[str] = []
        # Graylog's internal event index sets (Events / System Events) left out
        # of a restricted run. Kept apart from `index_sets_skipped`: they hold no
        # ingested logs, and counting them there put a "NOT covered" warning on
        # every healthy run that selected only the log index sets.
        self.index_sets_internal: list[str] = []
        # Was this run stopped by the operator? A cancel is NOT a failure and
        # NOT a success — reporting it as either is what made a cancelled run
        # finish as "completed, 100%, 0 records".
        self.cancelled: bool = False
        # Records written by the unit currently being exported. `messages_total`
        # only grows when that unit FINISHES, so a cancel mid-index used to
        # discard the count for archives that were written, recorded in the DB
        # and are perfectly valid — the operator saw 0 records next to 54 MB of
        # compressed output and could not tell whether data had been lost.
        self.partial_index_messages: int = 0


class Exporter:
    """Orchestrates log export from Graylog to archive files."""

    def __init__(
        self,
        server_config: GraylogServerConfig,
        export_config: ExportConfig,
        rate_limit_config: RateLimitConfig,
        db: ArchiveDB,
        integrity=None,
    ):
        self.server_config = server_config
        self.export_config = export_config
        self.db = db
        self.integrity = integrity   # IntegrityConfig or None (optional sealing)
        self.storage = ArchiveStorage(export_config)
        self.rate_limiter = RateLimiter(rate_limit_config)
        self._cancelled = False

    def cancel(self) -> None:
        """Request cancellation of the current export."""
        self._cancelled = True

    def _check_cancel(self) -> None:
        """Raise at a checkpoint if the operator has cancelled.

        Raising — instead of `break` — is the point. A `break` leaves the loop
        but then FALLS THROUGH to whatever follows: in the OpenSearch exporter
        that was 'close and record the last writer', which stamped a
        half-scanned hour as a COMPLETED archive covering the whole hour, and
        de-duplication then hid the unscanned tail forever. An exception unwinds
        through the same cleanup path a failure takes (partial file deleted) and
        reaches one handler that files the run as cancelled.
        """
        if self._cancelled:
            raise ExportCancelled("Job cancelled by user")

    async def export(
        self,
        time_from: datetime,
        time_to: datetime,
        streams: list[str] | None = None,
        stream_names: dict[str, str] | None = None,
        progress_callback: Callable[[dict], None] | None = None,
        source: str = "",
        job_id: str | None = None,
        refill_windows: list[tuple[datetime, datetime]] | None = None,
    ) -> ExportResult:
        """Export messages from Graylog for the given time range.

        Splits time range into chunks (chunk_duration_minutes), skips already-exported chunks.

        Args:
            time_from: Start of export range (UTC).
            time_to: End of export range (UTC).
            streams: Optional list of stream IDs to filter.
            stream_names: Optional mapping of stream_id -> stream_name.
            progress_callback: Called with progress dict:
                {phase, chunk_index, total_chunks, messages_done, messages_total, pct}
            job_id: Optional job ID to reuse (from Web UI). If None, generates a new one.
            refill_windows: Earlier holes (see find_gaps) exported first, in the
                same job. Each is chunked on its own, so no chunk straddles an
                archive that already exists.
        """
        import time as _time
        _start_time = _time.time()
        self._cancelled = False
        result = ExportResult()
        job_id = job_id or str(uuid.uuid4())
        result.job_id = job_id

        # Normalize to naive UTC datetimes
        time_from = _ensure_naive(time_from)
        time_to = _ensure_naive(time_to)

        # Prevent concurrent exports against the same server
        server_key = self.server_config.name
        if _export_lock.get(server_key):
            raise RuntimeError(f"Export already running for server '{server_key}'. "
                               "Concurrent exports are blocked to protect Graylog from OOM.")
        _export_lock[server_key] = True
        # Reachable by /jobs/{id}/cancel even without a progress_callback.
        register_exporter(job_id, self)

        try:
            # Create job record
            job = JobRecord(id=job_id, job_type=JobType.EXPORT, status=JobStatus.RUNNING,
                            source=source, started_at=datetime.utcnow())
            self.db.create_job(job)

            # Check disk space
            has_space, avail_mb = self.storage.check_disk_space()
            if not has_space:
                raise RuntimeError(f"Insufficient disk space: {avail_mb:.0f} MB available")

            # Build time chunks: the holes of earlier runs first, then the new range
            refill = [(_ensure_naive(a), _ensure_naive(b)) for a, b in (refill_windows or []) if b > a]
            refill_chunks = [c for a, b in refill for c in self._build_time_chunks(a, b)]
            chunks = refill_chunks + (self._build_time_chunks(time_from, time_to)
                                      if time_to > time_from else [])
            result.gaps_refilled = len(refill)
            total_chunks = len(chunks)
            log.info("Export started", job_id=job_id, chunks=total_chunks,
                     time_from=str(time_from), time_to=str(time_to))

            async with GraylogClient(self.server_config, self.rate_limiter) as client:
                monitor = SystemMonitor(client)
                # Adaptive backpressure guard: pauses the export whenever Graylog
                # ingestion falls behind (heap high, or journal/buffers climbing)
                # and resumes once it drains. Fail-safe if Graylog is unreachable.
                guard = HealthGuard(monitor, self.export_config, progress_callback,
                                    cancel_check=lambda: self._cancelled,
                                    pace_searches=True)
                search = GraylogSearch(
                    client, monitor,
                    delay_between_requests_ms=self.export_config.delay_between_requests_ms,
                )

                # If no streams specified, export all
                stream_list = streams or self.export_config.streams or [None]

                # Pre-count total records for progress
                total_records = 0
                try:
                    for w_from, w_to in refill + ([(time_from, time_to)] if time_to > time_from else []):
                        total_records += await search.count_messages(
                            query=self.export_config.query or "*",
                            time_from=w_from,
                            time_to=w_to,
                            streams=streams,
                        )
                    self.db.update_job(job_id, messages_total=total_records)
                    log.info("Total records to export", total=total_records,
                             streams=streams, time_from=str(time_from), time_to=str(time_to))
                except Exception as e:
                    log.warning("Failed to pre-count records", error=str(e))

                try:
                    for stream_id in stream_list:
                        stream_name = (stream_names or {}).get(stream_id, None) if stream_id else None

                        # Fail-fast: if many chunks fail in a row without a single
                        # success, the problem is systematic (e.g. a Graylog/OpenSearch
                        # error on every search) — abort instead of grinding through
                        # thousands of chunks for hours.
                        consecutive_failures = 0
                        for chunk_idx, (chunk_from, chunk_to) in enumerate(chunks):
                            self._check_cancel()

                            # Check if already exported (same-mode exact match)
                            existing = self.db.find_archive(
                                self.server_config.name, stream_id, chunk_from, chunk_to
                            )
                            # Cross-mode dedup: check if any archive covers this time range
                            if not existing:
                                if self.db.is_time_range_covered(self.server_config.name, chunk_from, chunk_to):
                                    existing = True  # Treat as already exported
                                    log.debug("Chunk covered by cross-mode archive, skipping",
                                              time_from=str(chunk_from), time_to=str(chunk_to))
                            if (existing is True) or (existing and existing.status == ArchiveStatus.COMPLETED):
                                result.chunks_skipped += 1
                                log.debug("Chunk already exported, skipping",
                                          time_from=str(chunk_from), time_to=str(chunk_to))
                                if progress_callback:
                                    # Progress is CHUNK-based (time progress), consistent with the
                                    # DB progress_pct and every other view. A message-based percentage
                                    # (messages_done / total_records) is misleading here: messages_done
                                    # counts only NEWLY-exported messages while total_records is the full
                                    # pre-count of the whole range — on a resume with many already-archived
                                    # (skipped) chunks it collapses to ~0% even though most of the range is done.
                                    pct = ((chunk_idx + 1) / total_chunks) * 100 if total_chunks else 0
                                    progress_callback({
                                        "phase": "skipping",
                                        "chunk_index": chunk_idx + 1,
                                        "total_chunks": total_chunks,
                                        "stream_id": stream_id,
                                        "messages_done": result.messages_total,
                                        "messages_total": total_records,
                                        "pct": min(pct, 99),
                                        "detail": f"skipped {result.chunks_skipped}/{total_chunks} (archived)",
                                    })
                                # Update DB periodically during skip phase (every 50 chunks)
                                if result.chunks_skipped % 50 == 0:
                                    pct = ((chunk_idx + 1) / total_chunks) * 100 if total_chunks else 0
                                    self.db.update_job(job_id, progress_pct=min(pct, 99))
                                continue

                            # Export this chunk
                            try:
                                msgs_in_chunk = await self._export_chunk(
                                    search, stream_id, stream_name,
                                    chunk_from, chunk_to, chunk_idx, total_chunks,
                                    progress_callback, result, total_records, job_id,
                                    guard=guard,
                                )
                                result.chunks_exported += 1
                                result.messages_total += msgs_in_chunk
                                if chunk_idx < len(refill_chunks):
                                    result.refill_records += msgs_in_chunk
                                consecutive_failures = 0

                            except Exception as e:
                                if _is_cancellation(e) or isinstance(e, BackpressureStop):
                                    raise   # not a chunk failure — ends the run
                                err_msg = f"Chunk {chunk_idx+1} failed: {exc_text(e)}"
                                log.error(err_msg, chunk_from=str(chunk_from))
                                result.errors.append(err_msg)
                                consecutive_failures += 1
                                # Abort fast on a systematic failure. Two trips:
                                #  - 10 in a row with NOTHING exported yet (bad creds,
                                #    cluster RED from the very start), and
                                #  - 25 in a row at ANY point (a cluster that goes RED
                                #    mid-run must not grind through thousands of failing
                                #    chunks for hours just because chunk 1 succeeded).
                                conn_limit = getattr(self.export_config, "connection_failure_limit", 20)
                                if (consecutive_failures >= 10 and result.chunks_exported == 0) \
                                        or consecutive_failures >= conn_limit:
                                    raise RuntimeError(
                                        f"Aborting export after {consecutive_failures} consecutive "
                                        f"chunk failures. Last error: {e}")
                                # otherwise continue with the next chunk

                            # Update DB progress periodically (every chunk)
                            pct = ((chunk_idx + 1) / total_chunks) * 100 if total_chunks else 0
                            self.db.update_job(
                                job_id,
                                progress_pct=min(pct, 99),
                                messages_done=result.messages_total,
                            )

                            # Periodic disk space check
                            if (chunk_idx + 1) % 10 == 0:
                                has_space, _ = self.storage.check_disk_space()
                                if not has_space:
                                    raise RuntimeError("Disk space exhausted during export")

                            # Adaptive backpressure guard (every chunk): pause if
                            # Graylog is falling behind on ingestion — JVM heap high,
                            # or disk journal / ring buffers climbing — and resume once
                            # they drain. Fail-safe: an unreachable Graylog pauses too.
                            await guard.checkpoint({
                                "chunk_index": chunk_idx + 1,
                                "total_chunks": total_chunks,
                                "messages_done": result.messages_total,
                                "messages_total": total_records,
                                "pct": ((chunk_idx + 1) / total_chunks) * 100 if total_chunks else 0,
                            })

                except Exception as e:
                    if not _is_cancellation(e):
                        raise
                    # THE cancel handler for an API run. Every checkpoint,
                    # callback and guard pause lands here; the final write
                    # below then records it as CANCELLED with the real count.
                    result.cancelled = True
                    log.info("Export cancelled by user", job_id=job_id,
                             records_kept=result.messages_total)

            # Single-millisecond overflows: the chunk WAS exported (everything
            # except the unreadable tail of one millisecond), so it is not a
            # chunk failure — but it is a precise, actionable partial loss the
            # operator must see. Surface each as an error line naming the exact
            # timestamp and the fix (OpenSearch Direct mode).
            for tw in getattr(search, "truncated_windows", []):
                total = tw.get("total")
                unread = (total - tw["kept"]) if isinstance(total, int) and total > tw["kept"] else None
                result.overflow_windows.append({
                    "timestamp": tw["timestamp"], "kept": tw["kept"],
                    "total": total, "unread": unread})
                if unread is not None:
                    result.truncations.append(
                        f"Timestamp {tw['timestamp']} held {total:,} messages in one "
                        f"millisecond; kept {tw['kept']:,}, {unread:,} could not be read "
                        f"via Graylog's API. An OpenSearch Direct run over this window "
                        f"fetches those {unread:,} (plus anything else in the index not yet archived).")
                else:
                    result.truncations.append(
                        f"Timestamp {tw['timestamp']} had more than {tw['kept']} "
                        f"messages in one millisecond; kept {tw['kept']:,}, the rest "
                        f"could not be read via Graylog's API. An OpenSearch Direct run "
                        f"over this window fetches the missing ones (plus anything else in the index not yet archived).")

            # Update job status with skip + failure info. A chunk that raised is
            # NOT recorded as an archive, so it is retried on the next run (dedup
            # won't skip it) — but the operator must still be told the run was
            # partial, otherwise a green "Completed" hides missing data.
            # A run that had nothing exceptional to report used to leave the
            # Note column EMPTY — so the more normal the run, the less the row
            # said. A row reading "6,806,316" with a blank note tells the
            # operator nothing about what was archived or how big it is. Lead
            # with a plain summary; the exceptional notes still follow it.
            def _mb(n):
                for unit in ("B", "KB", "MB", "GB", "TB"):
                    if n < 1024:
                        return f"{n:.1f} {unit}"
                    n /= 1024
                return f"{n:.1f} PB"

            note_parts = [
                f"{result.chunks_exported} chunks, "
                f"{result.messages_total:,} records, "
                f"{_mb(result.compressed_bytes)} compressed"
            ]
            if result.chunks_skipped > 0:
                note_parts.append(
                    f"Skipped {result.chunks_skipped}/"
                    f"{result.chunks_skipped + result.chunks_exported} chunks (already archived)")
            if result.gaps_refilled:
                note_parts.append(
                    f"Refilled {result.gaps_refilled} gap(s) left by earlier runs "
                    f"({result.refill_records:,} records)")
            if result.errors:
                sample = "; ".join(result.errors[:3])
                note_parts.append(
                    f"⚠ {len(result.errors)} chunk(s) failed — data may be "
                    f"incomplete, will retry next run: {sample}")
            if result.truncations:
                # These are NOT failures and will NOT retry — say so, so the
                # operator does not chase a "failing export" that is actually
                # archiving everything except a handful of over-full seconds.
                ts_list = "; ".join(
                    t.split(" had ")[0].replace("Timestamp ", "")
                    for t in result.truncations[:5])
                note_parts.append(
                    f"ℹ {len(result.truncations)} sub-second overflow(s) exceeded "
                    f"Graylog's API limit (chunk archived; NOT retried) — re-run "
                    f"these windows in OpenSearch Direct mode: {ts_list}")
            if result.cancelled:
                note_parts.append(
                    "⚠ Cancelled by user — the chunks archived before the cancel "
                    "are kept and will not be re-exported; re-run to continue")
            note = ". ".join(note_parts)
            # Cancelled is neither completed nor failed, and it is not 100%.
            # Omitting progress_pct leaves the bar where the work stopped.
            final_fields = dict(
                messages_done=result.messages_total,
                completed_at=datetime.utcnow(),
                error_message=note,
            )
            if result.cancelled:
                # Keep the pre-count as the denominator and the bar where the
                # work stopped: "N of N" beside a 7% bar hides how much was
                # NOT archived, which is the one thing a cancelled row must say.
                final_fields.update(status=JobStatus.CANCELLED)
            else:
                final_fields.update(status=JobStatus.COMPLETED, progress_pct=100.0,
                                    messages_total=result.messages_total)
            self.db.update_job(job_id, **final_fields)
            log.info("Export cancelled" if result.cancelled else "Export completed",
                     job_id=job_id,
                     chunks_exported=result.chunks_exported,
                     chunks_skipped=result.chunks_skipped,
                     messages_total=result.messages_total)

            # Send notification. A cancel is a deliberate act by the operator:
            # telling them the export "completed" would be wrong, and an error
            # notification would be alarming.
            if result.cancelled:
                log.info("Completion notification skipped — run was cancelled",
                         job_id=job_id)
            else:
                try:
                    from glogarch.notify.sender import notify_export_complete
                    result.duration_seconds = _time.time() - _start_time
                    await notify_export_complete(
                        result.chunks_exported, result.messages_total,
                        result.chunks_skipped, result.errors,
                        files=len(result.files_written),
                        original_bytes=result.original_bytes,
                        compressed_bytes=result.compressed_bytes,
                        duration_seconds=result.duration_seconds,
                        mode="api",
                        truncations=result.truncations,
                        overflows=result.overflow_windows,
                    )
                except Exception as e:
                    log.warning("Export notification failed", error=str(e))

        except Exception as e:
            if _is_cancellation(e):
                # Belt and braces: a cancel raised outside the stream loop (the
                # pre-count, a guard pause between phases) must never be filed
                # as FAILED with an error notification.
                self.db.update_job(job_id, status=JobStatus.CANCELLED,
                                   messages_done=result.messages_total,
                                   completed_at=datetime.utcnow(),
                                   error_message="Cancelled by user")
                result.cancelled = True
                log.info("Export cancelled by user", job_id=job_id)
                return result
            err_str = str(e)
            if "401" in err_str or "Unauthorized" in err_str:
                err_str = (f"Graylog API authentication failed (401). "
                           f"Check that the API token is still valid: {err_str}")
            stopped = isinstance(e, BackpressureStop)
            if stopped:
                err_str = backpressure_stop_summary(err_str, result.messages_total)
            self.db.update_job(
                job_id,
                status=JobStatus.FAILED,
                error_message=err_str,
                messages_done=result.messages_total,
                completed_at=datetime.utcnow(),
            )
            result.errors.append(err_str)
            log.error("Export failed", job_id=job_id, error=err_str)
            # A scheduled run's backpressure stop is reported once by the
            # scheduler, which may still try again later.
            if not (stopped and source.startswith("scheduled")):
                try:
                    from glogarch.notify.sender import notify_error
                    await notify_error("Export", err_str)
                except Exception as nerr:
                    log.warning("Notification send failed", error=str(nerr))
            if stopped:
                raise BackpressureStop(err_str) from e
            raise
        finally:
            _export_lock.pop(server_key, None)
            unregister_exporter(job_id)

        return result

    async def _export_chunk(
        self,
        search: GraylogSearch,
        stream_id: str | None,
        stream_name: str | None,
        chunk_from: datetime,
        chunk_to: datetime,
        chunk_idx: int,
        total_chunks: int,
        progress_callback: Callable[[dict], None] | None,
        result: ExportResult,
        total_records: int = 0,
        job_id: str = "",
        guard=None,
    ) -> int:
        """Export a single time chunk using streaming write. Returns message count.

        Messages are written directly to gzip as they arrive — never held all in memory.

        Error handling:
        - Disk full during write → partial file deleted, error raised
        - API timeout mid-stream → partial file deleted, error raised (will retry next run)
        - Corrupt batch data → skipped with warning, export continues
        - Permission error on path → error raised before writing
        """
        query = self.export_config.query or "*"
        streams = [stream_id] if stream_id else None
        fields = self.export_config.fields or None

        metadata = ArchiveMetadata(
            server=self.server_config.name,
            stream_id=stream_id,
            stream_name=stream_name,
            time_from=chunk_from.strftime("%Y-%m-%dT%H:%M:%SZ"),
            time_to=chunk_to.strftime("%Y-%m-%dT%H:%M:%SZ"),
            query=query,
            exported_at=datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
            glogarch_version=__version__,
        )

        path = self.storage.get_archive_path(
            self.server_config.name, stream_name, chunk_from, chunk_to, part=1,
        )

        # Pre-check: can we write to this path?
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except PermissionError:
            raise RuntimeError(f"Permission denied: cannot write to {path.parent}")

        # Pre-check: disk space for this chunk (estimate ~30MB per hour)
        has_space, avail_mb = self.storage.check_disk_space(required_mb=50)
        if not has_space:
            raise RuntimeError(f"Insufficient disk space: {avail_mb:.0f} MB available")

        writer = self.storage.create_streaming_writer(path, metadata)

        try:
            writer.open()
        except (PermissionError, OSError) as e:
            raise RuntimeError(f"Cannot create archive file {path}: {e}")

        has_data = False
        # Overflows are accumulated on the search object across the whole run;
        # remember where this chunk starts so its own overflows can be stamped
        # onto its archive row as 1 ms holes in the coverage.
        _overflow_start = len(getattr(search, "truncated_windows", []))

        try:
            async for batch in search.iter_all_messages(
                query=query,
                time_from=chunk_from,
                time_to=chunk_to,
                streams=streams,
                fields=fields,
                batch_size=self.export_config.batch_size,
            ):
                # A scheduled run has no progress callback, so the flag is its
                # ONLY cancel signal — and a busy hour-chunk is 1-2.5 h of
                # rate-limited requests. Check it per batch, not per chunk.
                self._check_cancel()

                # Skip empty batches
                if not batch:
                    continue

                # Backpressure sampling happens on a fixed ~15s cadence here, so a
                # long chunk is monitored throughout, not only at its boundary.
                if guard is not None:
                    await guard.checkpoint({
                        "chunk_index": chunk_idx + 1, "total_chunks": total_chunks,
                        "messages_done": result.messages_total,
                        "messages_total": total_records,
                    })
                    await guard.pace()

                try:
                    writer.write_batch(batch)
                except OSError as e:
                    # Disk full or I/O error during write
                    raise RuntimeError(f"Disk write error: {e}")

                has_data = True
                current_done = result.messages_total + writer.message_count
                current_pct = (current_done / max(total_records, 1)) * 100 if total_records else ((chunk_idx) / total_chunks) * 100
                if progress_callback:
                    progress_callback({
                        "phase": "exporting",
                        "chunk_index": chunk_idx + 1,
                        "total_chunks": total_chunks,
                        "stream_id": stream_id,
                        "messages_done": current_done,
                        "messages_total": total_records,
                        "pct": current_pct,
                    })
                # Update DB progress every ~10 batches for sidebar display
                if writer.message_count % (self.export_config.batch_size * 10) < self.export_config.batch_size:
                    self.db.update_job(job_id, progress_pct=min(current_pct, 99), messages_done=current_done)

            if not has_data:
                # No messages — clean up empty file
                self._cleanup_writer(writer, path)
                log.debug("No messages in chunk", time_from=str(chunk_from), time_to=str(chunk_to))
                return 0

            # Finalize — close gzip, compute checksum
            try:
                # Snapshot field schema BEFORE close (close() resets internal state)
                field_schema_json = writer.get_field_schema_json()
                file_path, checksum, file_size, msg_count, original_bytes = writer.close()
            except OSError as e:
                self._cleanup_writer(writer, path)
                raise RuntimeError(f"Failed to finalize archive: {e}")

        except Exception:
            # Any error during streaming — clean up partial file
            self._cleanup_writer(writer, path)
            raise

        # Verify the written file is valid
        if file_size == 0 or msg_count == 0:
            log.warning("Empty archive produced, removing", path=str(path))
            if path.exists():
                path.unlink()
            sha_path = path.with_suffix(path.suffix + ".sha256")
            if sha_path.exists():
                sha_path.unlink()
            return 0

        # Record in database
        try:
            record = ArchiveRecord(
                server_name=self.server_config.name,
                stream_id=stream_id,
                stream_name=stream_name,
                time_from=chunk_from,
                time_to=chunk_to,
                file_path=str(file_path),
                file_size_bytes=file_size,
                original_size_bytes=original_bytes,
                message_count=msg_count,
                part_number=1,
                total_parts=1,
                checksum_sha256=checksum,
                status=ArchiveStatus.COMPLETED,
                field_schema=field_schema_json,
                overflow_ms=self._overflow_ms_for_chunk(search, _overflow_start),
            )
            record.id = self.db.record_archive(record)
            # Optional tamper-evidence sealing (no-op unless integrity enabled).
            try:
                from glogarch.integrity import seal_archive
                seal_archive(self.integrity, self.db, record)
            except Exception as e:
                log.warning("Archive could not be sealed - tamper-evidence is NOT in place for this archive", error=str(e))
            result.original_bytes += original_bytes
            result.compressed_bytes += file_size
        except Exception as e:
            # DB error — file was written successfully, log but don't delete
            log.error("Failed to record archive in DB (file exists on disk)",
                      path=str(file_path), error=str(e))
            result.errors.append(f"DB error for {file_path}: {e}")

        result.files_written.append(str(file_path))

        if progress_callback:
            fire_progress_after_record(self, progress_callback, {
                "phase": "done",
                "chunk_index": chunk_idx + 1,
                "total_chunks": total_chunks,
                "stream_id": stream_id,
                "messages_done": result.messages_total + msg_count,
                "pct": ((chunk_idx + 1) / total_chunks) * 100,
            })

        return msg_count


    @staticmethod
    def _overflow_ms_for_chunk(search, start: int) -> str | None:
        """The overflow timestamps this chunk hit, as the JSON the archive row
        stores. None when there were none, so the fast dedup path stays fast."""
        import json as _json
        wins = getattr(search, "truncated_windows", [])[start:]
        if not wins:
            return None
        return _json.dumps([w["timestamp"] for w in wins])

    @staticmethod
    def _cleanup_writer(writer, path):
        """Safely close writer and remove partial file."""
        if getattr(writer, "finished", False):
            return      # a whole archive, recorded or about to be: the error came after it
        try:
            if writer._file:
                writer._file.close()
                writer._file = None
        except Exception as e:
            log.warning("Could not close the archive writer during partial-file cleanup", error=str(e))
        try:
            # Only what THIS writer wrote: an older archive of the same hour stays.
            path = getattr(writer, "work_path", path)
            if path.exists():
                path.unlink()
            sha_path = path.with_suffix(path.suffix + ".sha256")
            if sha_path.exists():
                sha_path.unlink()
        except Exception as e:
            log.warning("Could not remove a partial archive file - a truncated archive may remain on disk", error=str(e))

    def _build_time_chunks(
        self, time_from: datetime, time_to: datetime
    ) -> list[tuple[datetime, datetime]]:
        """Split time range into chunks."""
        # chunk_duration_minutes <= 0 (a hand-edited config) would make this
        # loop NEVER advance: chunk_end == current, the list grows forever and
        # the export pegs CPU+RAM. Clamp instead of rejecting the config —
        # an upgrade must never refuse to start over an old bad value.
        chunk_minutes = max(1, self.export_config.chunk_duration_minutes)
        chunks = []
        current = time_from
        while current < time_to:
            chunk_end = min(current + timedelta(minutes=chunk_minutes), time_to)
            chunks.append((current, chunk_end))
            current = chunk_end
        return chunks

    def plan_scheduled_run(self, window_from: datetime, time_to: datetime,
                           stream_ids: list[str] | None = None):
        """Where a schedule's API run starts and which earlier holes it refills.

        THE one rule for both the scheduler and the Schedules page's Run now (each
        had its own copy of the resume logic, and only one would have refilled).
        Returns (time_from, refill_windows, resume_point): time_from = the resume
        point when it is later than the window start; refill = holes behind it
        within export.gap_refill_hours and the window (empty when off or none).
        """
        window_from, time_to = _ensure_naive(window_from), _ensure_naive(time_to)
        first_stream = stream_ids[0] if stream_ids else None
        resume = self.get_resume_point(stream_id=first_stream)
        time_from, refill = window_from, []
        if resume:
            resume = _ensure_naive(resume)
            if resume > time_from:
                time_from = resume
            hours = int(getattr(self.export_config, "gap_refill_hours", 0) or 0)
            if hours > 0:
                since = max(window_from, time_to - timedelta(hours=hours))
                try:
                    refill = self.find_gaps(since, min(time_from, time_to))
                except Exception as e:
                    log.warning("Could not look for gaps left by earlier runs", error=str(e))
                    refill = []
        return time_from, refill, resume

    def find_gaps(self, since: datetime, until: datetime,
                  min_seconds: int = GAP_MIN_SECONDS) -> list[tuple[datetime, datetime]]:
        """Holes between this server's completed archives inside [since, until].

        A scheduled API run starts at the resume point (the newest archive's
        end), so a chunk that failed in the middle of an earlier run was never
        tried again although the note said "will retry next run": on .36 the
        hour 2026-11-21 03:00-04:00Z stayed missing. The scheduler hands these
        holes back to export() as refill windows.

        Coverage = ANY completed archive of the server, the same rule as the
        per-chunk cross-mode skip, so a refill never fetches time something
        already holds. Only holes between two archives count: time before the
        first archive of the window is not a hole. A hole shorter than
        min_seconds is ignored (boundary rounding).
        """
        from glogarch.core.archive_status import coverage_gaps
        since, until = _ensure_naive(since), _ensure_naive(until)
        if until <= since:
            return []
        spans = self.db.archive_spans(self.server_config.name, since, until)
        out = []
        for a, b in coverage_gaps(spans, min_seconds=min_seconds):
            a, b = max(a, since), min(b, until)
            if (b - a).total_seconds() >= min_seconds:
                out.append((a, b))
        return out

    def get_resume_point(self, stream_id: str | None = None) -> datetime | None:
        """Find the latest exported time_to for resume after interruption.

        When stream_id is provided, first tries archives for that specific stream.
        Falls back to any archive for this server if no stream-specific match found.
        This avoids re-scanning time ranges that were already exported under a
        different stream configuration (e.g. NULL stream_id vs explicit stream).

        An archive that ends in the future (an OpenSearch export of records whose
        sender had a wrong clock or year) is never the resume point: every later
        run would start after its own end and export nothing, with no error.
        """
        all_archives = not_in_the_future(self.db.list_archives(
            server=self.server_config.name,
            status=ArchiveStatus.COMPLETED,
        ))
        if not all_archives:
            return None

        # Try exact stream match first
        if stream_id:
            matched = [a for a in all_archives if a.stream_id == stream_id]
            if matched:
                return max(a.time_to for a in matched)
        else:
            matched = [a for a in all_archives if a.stream_id is None]
            if matched:
                return max(a.time_to for a in matched)

        # Fallback: use the latest time_to from any archive on this server
        return max(a.time_to for a in all_archives)
