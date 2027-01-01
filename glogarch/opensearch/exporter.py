# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""OpenSearch direct export — bypasses Graylog API for high-performance archiving."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta
from typing import Callable

from glogarch.archive.storage import ArchiveStorage
from glogarch.core.config import ExportConfig, GraylogServerConfig, OpenSearchConfig, RateLimitConfig
from glogarch.core.database import ArchiveDB
from glogarch.core.models import (
    ArchiveMetadata,
    ArchiveRecord,
    ArchiveStatus,
    JobRecord,
    JobStatus,
    JobType,
)
from glogarch.export.exporter import (ExportResult, _ensure_naive, _is_cancellation,
                                      backpressure_stop_summary,
                                      ExportCancelled, fire_progress_after_record)
from glogarch.graylog.client import GraylogClient
from glogarch.graylog.maintenance import is_graylog_internal_prefix
from glogarch.graylog.system import SystemMonitor
from glogarch.export.health_guard import BackpressureStop, HealthGuard
from glogarch.opensearch.client import IncompleteIndexScan, OpenSearchClient
from glogarch.ratelimit.limiter import RateLimiter
from glogarch import __version__
from glogarch.utils.errtext import exc_text
from glogarch.utils.logging import get_logger
from glogarch.utils.timefmt import parse_fixed_naive, shapes_for

log = get_logger("opensearch.export")


_os_export_lock: dict[str, bool] = {}

# Shared job_id -> exporter registry (see export/exporter.py) so cancelling a
# SCHEDULED OpenSearch export actually reaches this coroutine; without it the
# run kept going, held _os_export_lock, and every nightly run afterwards was
# skipped with "Previous export still holds lock".
from glogarch.export.exporter import not_in_the_future, register_exporter, unregister_exporter  # noqa: E402


class _FatalExportError(RuntimeError):
    """A run-wide fatal condition (disk full) that must abort the WHOLE export,
    not be swallowed by the per-index error handler and retried on every index."""


def is_os_export_running(server_name: str) -> bool:
    """Is an OpenSearch-mode export holding this server's lock right now?

    See is_export_running() in export.exporter — advisory, same key scheme.
    """
    return bool(_os_export_lock.get(server_name + "_os"))


_TS_FORMATS = (
    "%Y-%m-%dT%H:%M:%S.%fZ",
    "%Y-%m-%dT%H:%M:%SZ",
    "%Y-%m-%dT%H:%M:%S.%f+00:00",
    "%Y-%m-%d %H:%M:%S.%f",
    "%Y-%m-%d %H:%M:%S",
)
_TS_SHAPES = shapes_for(_TS_FORMATS)


class OpenSearchExporter:
    """Export logs directly from OpenSearch indices — no Graylog API pagination limits."""

    def __init__(
        self,
        server_config: GraylogServerConfig,
        opensearch_config: OpenSearchConfig,
        export_config: ExportConfig,
        rate_limit_config: RateLimitConfig,
        db: ArchiveDB,
        integrity=None,
    ):
        self.server_config = server_config
        self.os_config = opensearch_config
        self.export_config = export_config
        self.storage = ArchiveStorage(export_config)
        self.rate_limiter = RateLimiter(rate_limit_config)
        self.db = db
        self.integrity = integrity   # IntegrityConfig or None (optional sealing)
        self._cancelled = False
        self._null_spans_run = None   # per-run cache (see _covered_and_filter)
        self._scan_query_run: dict | None = None
        self._hole_ids_run: dict | None = None   # per-run cache (see _covered_and_filter)

    def cancel(self) -> None:
        self._cancelled = True

    def _check_cancel(self) -> None:
        """Raise `ExportCancelled` at a checkpoint if the operator cancelled.

        Never `break`. A `break` out of the scan loop fell through to 'close
        and record the last writer' and stamped a half-scanned hour as a
        COMPLETED archive covering the whole hour — after which dedup hid the
        unscanned tail on every later run. Silent, permanent loss on the cancel
        path, for years. Raising takes the failure path instead: the partial
        writer is deleted, only whole hours stay recorded, and the run ends as
        CANCELLED.
        """
        if self._cancelled:
            raise ExportCancelled("Job cancelled by user")

    async def export(
        self,
        time_from: datetime,
        time_to: datetime,
        index_prefix: str | None = None,
        index_set_ids: list[str] | None = None,
        progress_callback: Callable[[dict], None] | None = None,
        source: str = "",
        job_id: str | None = None,
        keep_indices: int | None = None,
    ) -> ExportResult:
        """Export by iterating OpenSearch indices directly.

        1. Query Graylog API for index set → index prefix mapping
        2. List indices from OpenSearch
        3. Skip active (write) index
        4. For each index in time range, use search_after to export all docs
        """
        self._cancelled = False
        time_from = _ensure_naive(time_from)
        time_to = _ensure_naive(time_to)

        # Prevent concurrent exports
        server_key = self.server_config.name + "_os"
        if _os_export_lock.get(server_key):
            raise RuntimeError(f"OpenSearch export already running for '{self.server_config.name}'.")
        _os_export_lock[server_key] = True

        try:
            import time as _time
            _start_time = _time.time()
            result = ExportResult()
            job_id = job_id or str(uuid.uuid4())
            result.job_id = job_id
            # Register AFTER job_id is settled — registering the caller's
            # (possibly empty) argument would leave a scheduled run, which
            # passes no job_id, unreachable by cancel.
            register_exporter(job_id, self)

            job = JobRecord(id=job_id, job_type=JobType.EXPORT, status=JobStatus.RUNNING,
                            source=source, started_at=datetime.utcnow())
            self.db.create_job(job)

            has_space, avail_mb = self.storage.check_disk_space()
            if not has_space:
                raise RuntimeError(f"Insufficient disk space: {avail_mb:.0f} MB available")

            # Resolve index prefixes from Graylog API. `skipped` names any index set
            # this run will NOT cover (recorded on the result + logged as a warning).
            prefixes, skipped_index_sets = await self._resolve_prefixes(index_prefix, index_set_ids)
            result.index_sets_skipped = skipped_index_sets
            result.index_sets_internal = list(getattr(self, "_internal_skipped", []))
            log.info("Index sets resolved for export", prefixes=prefixes,
                     covered=len(prefixes), skipped=skipped_index_sets)

            # Backpressure guard — OS-direct export still loads the same OpenSearch
            # cluster (especially on slow HDD storage), which can starve Graylog
            # ingestion. Watch Graylog's journal/buffers and pause if they climb.
            # The Graylog client is opened manually here and closed in `finally`.
            _gl_client = GraylogClient(self.server_config, self.rate_limiter)
            try:
                await _gl_client.__aenter__()
                guard = HealthGuard(SystemMonitor(_gl_client), self.export_config, progress_callback,
                                    cancel_check=lambda: self._cancelled)
            except Exception:
                _gl_client = None
                guard = HealthGuard(None, self.export_config, progress_callback,
                                    cancel_check=lambda: self._cancelled)  # disabled

            async with OpenSearchClient(self.os_config) as os_client:
                try:
                    # === PHASE A (plan): scan / filter / dedup / count EVERY prefix
                    # (index set) UP FRONT so the progress denominator is STABLE for
                    # the whole run. Accumulating per-prefix (the previous approach)
                    # kept done <= total but made the % bar regress each time a new
                    # index set was reached; pre-scanning gives one fixed grand total.
                    grand_total_docs = 0
                    export_plan = []  # flat: (prefix, index_name, idx_from, idx_to, docs_count)
                    for prefix in prefixes:
                        self._check_cancel()

                        # Get active write index to skip it
                        active_index = await os_client.get_active_write_index(prefix)
                        log.info("Active write index", prefix=prefix, active=active_index)

                        # List all indices for this prefix
                        indices = await os_client.list_indices(prefix)
                        log.info("Found indices", prefix=prefix, count=len(indices))

                        # First pass: filter out active/empty indices quickly
                        scan_list = []
                        for idx_info in indices:
                            index_name = idx_info["index"]
                            if index_name == active_index:
                                log.info("Skipping active write index", index=index_name)
                                continue
                            if idx_info["docs_count"] == 0:
                                continue
                            scan_list.append(idx_info)

                        if progress_callback:
                            progress_callback({
                                "phase": "scanning",
                                "pct": 0,
                                "detail": f"Scanning {len(scan_list)} indices...",
                            })

                        # Parallel time range queries (batch of 10 to avoid overwhelming OS)
                        async def _get_range(idx_info):
                            min_ts, max_ts = await os_client.get_index_time_range(idx_info["index"])
                            return idx_info, min_ts, max_ts

                        candidates = []  # [(index_name, idx_from, idx_to, docs_count)]
                        batch_size = 10
                        for i in range(0, len(scan_list), batch_size):
                            self._check_cancel()
                            batch = scan_list[i:i + batch_size]
                            results = await asyncio.gather(
                                *[_get_range(info) for info in batch],
                                return_exceptions=True,
                            )
                            for res in results:
                                if isinstance(res, Exception):
                                    continue
                                idx_info, min_ts, max_ts = res
                                index_name = idx_info["index"]
                                if not min_ts or not max_ts:
                                    log.warning("Cannot determine time range", index=index_name)
                                    continue
                                idx_from = self._parse_ts(min_ts)
                                idx_to = self._parse_ts(max_ts)
                                if not idx_from or not idx_to:
                                    log.warning("Cannot parse timestamps", index=index_name,
                                                min_ts=min_ts, max_ts=max_ts)
                                    continue
                                candidates.append((index_name, idx_from, idx_to, idx_info["docs_count"]))
                            if progress_callback:
                                scanned = min(i + batch_size, len(scan_list))
                                progress_callback({
                                    "phase": "scanning",
                                    "pct": 0,
                                    "detail": f"Scanned {scanned}/{len(scan_list)} indices...",
                                })

                        # Apply keep_indices limit (keep most recent N indices)
                        if keep_indices and keep_indices > 0:
                            candidates.sort(key=lambda x: x[2], reverse=True)
                            selected = candidates[:keep_indices]
                            selected.sort(key=lambda x: x[1])  # ascending for export order
                            log.info("Keep indices filter", keep=keep_indices,
                                     total_candidates=len(candidates), selected=len(selected))
                        else:
                            selected = []
                            for c in candidates:
                                if c[2] < time_from or c[1] > time_to:
                                    log.info("Index outside time range, skipping", index=c[0])
                                    continue
                                selected.append(c)

                        # Dedup check + accurate _count → add survivors to the plan.
                        total_selected = len(selected)
                        for index_name, idx_from, idx_to, docs_count in selected:
                            # Per candidate: on a big prefix this loop is hundreds of
                            # `_count` calls, each up to the 120 s read timeout on an
                            # overloaded cluster — the exact situation in which the
                            # operator has just pressed Cancel.
                            self._check_cancel()
                            log.info("Index time range",
                                     index=index_name, idx_from=str(idx_from), idx_to=str(idx_to),
                                     docs=docs_count)
                            existing = self.db.find_archive(
                                self.server_config.name, index_name, idx_from, idx_to
                            )
                            if existing and existing.status == ArchiveStatus.COMPLETED:
                                result.chunks_skipped += 1
                                log.info("Index already exported, skipping", index=index_name)
                                if progress_callback:
                                    progress_callback({
                                        "phase": "dedup", "pct": 0,
                                        "detail": f"skipped {result.chunks_skipped}/{total_selected} indices (archived)",
                                    })
                                continue
                            # NOTE: there used to be a "coverage >= 95% -> skip this
                            # whole index" heuristic here. It silently lost data twice
                            # over: up to 5% of an index could stay unarchived FOREVER
                            # (a hole inside a mostly-archived index was never
                            # refilled), and the ratio was computed over the TIME RANGE
                            # for the whole server, so sister indices covering the same
                            # hours inflated each other's coverage — with three indices
                            # spanning the same hours, one index's real gap read as
                            # ">=95% covered". Caught by e2e step [5], which punches a
                            # gap and requires it back.
                            #
                            # It is also obsolete: since v1.13.53 `_export_index`
                            # excludes the already-archived ranges in the OpenSearch
                            # query and skips the index outright when the filtered
                            # count is 0. That is exact, costs one `_count`, and can
                            # never skip a gap.
                            # Accurate doc count via _count (not _cat which includes deleted docs)
                            # Count only what is NOT already archived, so the
                            # progress denominator reflects the real work. Counting
                            # the whole index made a mostly-archived corpus sit at
                            # "0% of 1,948,570,498" while it was in fact fine.
                            _, _plan_filter = self._covered_and_filter(
                                index_name, prefix, idx_from, idx_to)
                            try:
                                resp = await os_client.post(
                                    f"/{index_name}/_count",
                                    json={"query": _plan_filter or {"match_all": {}}})
                                real_count = resp.get("count", docs_count)
                            except Exception:
                                real_count = docs_count
                            if real_count <= 0:
                                # Already fully archived — skipped in the PLAN, so it
                                # never reaches the scan and contributes nothing to
                                # the denominator.
                                log.info("Nothing left to export after excluding "
                                         "archived ranges", index=index_name)
                                result.chunks_skipped += 1
                                continue
                            export_plan.append((prefix, index_name, idx_from, idx_to, real_count))
                            grand_total_docs += real_count

                    # Stable denominator, set ONCE before any export writes.
                    total_docs = grand_total_docs
                    total_to_export = len(export_plan)
                    self.db.update_job(job_id, messages_total=grand_total_docs)
                    log.info("Export plan built", indices=total_to_export,
                             grand_total_docs=grand_total_docs, prefixes=len(prefixes))

                    # === PHASE B (export): every planned index against the STABLE total.
                    for idx_num, (prefix, index_name, idx_from, idx_to, docs_count) in enumerate(export_plan):
                        self._check_cancel()

                        # Pause here if Graylog ingestion is backing up.
                        await guard.checkpoint({
                            "phase": "exporting", "index": index_name,
                            "messages_done": result.messages_total,
                            "messages_total": total_docs,
                            "pct": (idx_num / max(total_to_export, 1)) * 100,
                        })

                        if progress_callback:
                            progress_callback({
                                "phase": "exporting",
                                "pct": (idx_num / max(total_to_export, 1)) * 100,
                                "index": index_name,
                                "messages_done": result.messages_total,
                                "messages_total": total_docs,
                                "detail": f"querying {index_name} ({docs_count:,} docs)...",
                            })

                        # Reset before each index so a failure here can never
                        # inherit the previous index's count.
                        result.partial_index_messages = 0
                        files_before = len(result.files_written)
                        try:
                            try:
                                msgs = await self._export_index(
                                    os_client, index_name, prefix,
                                    idx_from, idx_to,
                                    idx_num, total_to_export,
                                    progress_callback, result,
                                    job_id, total_docs, guard=guard,
                                )
                            except IncompleteIndexScan as e:
                                # The hours already recorded may be the ones that
                                # came up short. Left as they are, they count as
                                # archived and no later run fetches the rest.
                                short = await self._find_short_hours(
                                    os_client, index_name, files_before, result)
                                log.warning("Reading the incomplete part of the index again",
                                            index=index_name, reason=str(e),
                                            short_hours=short)
                                result.messages_total += result.partial_index_messages
                                result.partial_index_messages = 0
                                files_before = len(result.files_written)
                                try:
                                    msgs = await self._export_index(
                                        os_client, index_name, prefix,
                                        idx_from, idx_to,
                                        idx_num, total_to_export,
                                        progress_callback, result,
                                        job_id, total_docs, guard=guard,
                                    )
                                except IncompleteIndexScan:
                                    await self._find_short_hours(
                                        os_client, index_name, files_before, result,
                                        keep_in_result=True)
                                    raise
                            result.chunks_exported += 1
                            result.messages_total += msgs
                        except _FatalExportError:
                            raise  # disk full etc. — abort the whole run
                        except Exception as e:
                            # Whatever this index DID write is already on disk and
                            # recorded in the DB as a completed archive, so it counts.
                            # `messages_total` only grows when an index finishes, so
                            # without this the run reported 0 records next to the
                            # bytes it had actually written.
                            salvaged = result.partial_index_messages
                            result.messages_total += salvaged
                            if _is_cancellation(e) or isinstance(e, BackpressureStop):
                                raise   # not an index failure — ends the run
                            err = f"Index {index_name} failed: {exc_text(e)}"
                            log.error(err, records_kept=salvaged)
                            result.errors.append(err)

                        # Periodic disk check
                        if (idx_num + 1) % 5 == 0:
                            has_space, _ = self.storage.check_disk_space()
                            if not has_space:
                                raise RuntimeError("Disk space exhausted during export")
                except Exception as e:
                    if not _is_cancellation(e):
                        raise
                    # THE cancel handler for an OpenSearch run. Every checkpoint
                    # (Phase A scan/dedup, Phase B between and inside indices),
                    # the Web UI callback and a guard pause all unwind to here;
                    # the final write below then records CANCELLED. Partial
                    # writers were deleted on the way up, so every archive that
                    # remains recorded covers a whole hour it really scanned.
                    result.cancelled = True
                    log.info("Export cancelled by user", job_id=job_id,
                             records_kept=result.messages_total)

            # Build completion note with skip + failure info. A failed index is
            # not recorded, so it retries next run — but the operator must still
            # see that this run was partial rather than a misleading green.
            # Same reason as the API exporter: without a leading summary, a
            # clean run leaves the Note column blank and the row says nothing
            # about what was archived.
            def _mb(n):
                for unit in ("B", "KB", "MB", "GB", "TB"):
                    if n < 1024:
                        return f"{n:.1f} {unit}"
                    n /= 1024
                return f"{n:.1f} PB"

            # Lead with what is on disk. `chunks_exported` counts INDICES that
            # finished, so an interrupted single-index run read "0 chunks" beside
            # 40 archive files — the same two-levels-of-counter defect as the
            # record count. Files written is the number that matches the disk.
            note_parts = [
                f"{len(result.files_written)} archive file(s), "
                f"{result.messages_total:,} records, "
                f"{_mb(result.compressed_bytes)} compressed"
            ]
            # Index-set coverage — surface the multi-index-set scope on the job
            # itself (was log-only). A non-empty skip list is a data-integrity
            # warning: those index sets were NOT archived this run.
            if result.cancelled:
                # No coverage claim: "Covered all N index set(s)" described the
                # operator's SELECTION, not what Phase B reached before the
                # cancel — it painted a green "all index sets" chip on a run
                # that had touched two of twenty-seven.
                pass
            elif result.index_sets_skipped:
                note_parts.append(
                    f"⚠ Archived {len(prefixes)} index set(s); NOT covered: "
                    f"{', '.join(result.index_sets_skipped)} — their logs are not archived")
            elif result.index_sets_internal:
                note_parts.append(
                    f"Covered all {len(prefixes)} log index set(s); Graylog internal "
                    f"event index sets not included: {', '.join(result.index_sets_internal)}")
            else:
                note_parts.append(f"Covered all {len(prefixes)} index set(s)")
            if result.chunks_skipped > 0:
                note_parts.append(f"Skipped {result.chunks_skipped} indices (already archived)")
            if result.errors:
                sample = "; ".join(result.errors[:3])
                note_parts.append(
                    f"⚠ {len(result.errors)} index(es) failed — data may be "
                    f"incomplete, will retry next run: {sample}")
            if result.cancelled:
                # Say what a cancel actually means. Whole hours already written
                # are complete, checksummed and recorded — de-duplication skips
                # them next run. The hour that was in progress is DISCARDED (a
                # partial hour recorded as complete would hide its tail forever),
                # so the next run starts from it.
                note_parts.append(
                    "⚠ Cancelled by user — completed archives are kept and will not "
                    "be re-exported; the hour in progress was discarded and the "
                    "next run resumes from it")
            note = ". ".join(note_parts)
            import json as _json
            if result.cancelled:
                # No `index_sets_covered`: the coverage chip must not render.
                result_json = _json.dumps({"cancelled": True,
                                           "index_sets_skipped": result.index_sets_skipped})
            else:
                result_json = _json.dumps({
                    "index_sets_covered": len(prefixes),
                    "index_sets_skipped": result.index_sets_skipped,
                    "index_sets_internal": result.index_sets_internal,
                })
            # A cancelled run is neither COMPLETED nor FAILED, and it did not
            # reach 100%. Leaving progress_pct out keeps the bar where the work
            # actually stopped instead of snapping it to full.
            final_fields = dict(
                messages_done=result.messages_total,
                completed_at=datetime.utcnow(),
                error_message=note,
                result_json=result_json,
            )
            if not result.cancelled:
                final_fields.update(status=JobStatus.COMPLETED, progress_pct=100.0,
                                    messages_total=result.messages_total)
            else:
                # Keep the plan's denominator and the bar where the work stopped:
                # "N of N" beside a 7% bar hides how much was NOT archived.
                final_fields.update(status=JobStatus.CANCELLED)
            self.db.update_job(job_id, **final_fields)
            log.info("OpenSearch export cancelled" if result.cancelled
                     else "OpenSearch export completed", job_id=job_id,
                     exported=result.chunks_exported, skipped=result.chunks_skipped,
                     messages=result.messages_total)

            # The person who pressed Cancel does not need to be told the export
            # "completed"; a success notification there is simply wrong, and an
            # error one would be alarming for a deliberate act.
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
                        mode="opensearch",
                    )
                except Exception as e:
                    log.warning("Export-complete notification failed - the run itself succeeded",
                                error=str(e))

        except Exception as e:
            if _is_cancellation(e):
                self.db.update_job(job_id, status=JobStatus.CANCELLED,
                                   messages_done=result.messages_total,
                                   completed_at=datetime.utcnow(),
                                   error_message="Cancelled by user")
                result.cancelled = True
                log.info("Export cancelled by user", job_id=job_id)
                return result
            stopped = isinstance(e, BackpressureStop)
            err_str = (backpressure_stop_summary(str(e), result.messages_total)
                       if stopped else str(e))
            self.db.update_job(job_id, status=JobStatus.FAILED,
                               error_message=err_str, messages_done=result.messages_total,
                               completed_at=datetime.utcnow())
            result.errors.append(err_str)
            log.error("OpenSearch export failed", error=err_str)
            # A scheduled run's backpressure stop is reported once by the
            # scheduler, which may still try again later.
            if not (stopped and source.startswith("scheduled")):
                try:
                    from glogarch.notify.sender import notify_error
                    await notify_error("Export (OpenSearch)", err_str)
                except Exception as nerr:
                    log.warning("Export-error notification failed - the failure was NOT reported to any channel", error=str(nerr))
            if stopped:
                raise BackpressureStop(err_str) from e
            raise
        finally:
            _os_export_lock.pop(server_key, None)
            unregister_exporter(job_id or "")   # job_id is settled inside try
            _gl = locals().get("_gl_client")
            if _gl is not None:
                try:
                    await _gl.__aexit__(None, None, None)
                except Exception as e:
                    log.debug("Could not close the Graylog client after the export", error=str(e))

        return result

    _MAX_EXCLUDE_RANGES = 100

    def _covered_and_filter(self, index_name: str, prefix: str,
                            idx_from: datetime, idx_to: datetime):
        """Return (merged already-archived ranges, matching OpenSearch filter).

        ONE source of truth. Three places must agree about what is already
        archived: the plan phase (which sets the progress DENOMINATOR), the scan
        query (what is fetched) and the per-chunk skip. When they disagreed, the
        job fetched data it then discarded and reported "0%" while working.
        Returns filter=None when there is nothing to exclude, or when there are
        too many fragments to express as a query.
        """
        # PERFORMANCE at scale (measured, 200K archives / 27 index sets): the
        # NULL-stream (API-mode) spans are identical for every index yet were
        # re-fetched inside all 54 covered_ranges calls of a run — ~45 s of DB
        # scanning per scheduled run, linear in archive count. Fetch them once
        # per run; per-index rows are then a direct index seek.
        if getattr(self, "_null_spans_run", None) is None:
            self._null_spans_run = self.db.covered_null_spans(self.server_config.name)
        covered = self.db.covered_ranges(
            self.server_config.name, index_name,
            exclude_stream_id_prefix=prefix, time_from=idx_from, time_to=idx_to,
            null_spans=self._null_spans_run)
        if len(covered) > self._MAX_EXCLUDE_RANGES:
            return covered, None

        def _os_ts(dt: datetime) -> str:
            return dt.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]

        must_not: list[dict] = [
            {"range": {"timestamp": {"gte": _os_ts(a), "lt": _os_ts(b),
                                     "format": "yyyy-MM-dd HH:mm:ss.SSS"}}}
            for a, b in covered
        ]
        # Overflow holes: the range above lets the overflowed millisecond
        # through, but the API archive already holds the FIRST 10,000 records
        # of it. Exclude those by id so the refill is exactly the unread rest —
        # otherwise the millisecond is archived twice and a GELF restore would
        # duplicate 10,000 messages.
        ids = self._hole_ids_for_window(idx_from, idx_to)
        if ids:
            must_not.append({"terms": {"gl2_message_id": ids}})
        if not must_not:
            return covered, None
        return covered, {"bool": {"must_not": must_not}}

    # Terms queries are bounded by index.max_terms_count (65,536 by default).
    # Past this, fall back to the range-only filter (duplicates, never a
    # failed query) and say so.
    _MAX_HOLE_IDS = 60_000

    def _hole_ids_for_window(self, idx_from: datetime, idx_to: datetime) -> list[str]:
        """gl2_message_ids already archived inside every overflow hole that
        falls within [idx_from, idx_to] — read once per run from the API
        archives that declared the hole."""
        if self._hole_ids_run is None:
            self._hole_ids_run = {}
        holes = self.db.overflow_holes(self.server_config.name, idx_from, idx_to)
        ids: list[str] = []
        for ms, path in holes:
            key = (path, ms)
            if key not in self._hole_ids_run:
                self._hole_ids_run[key] = self._ids_archived_at(path, ms)
            ids.extend(self._hole_ids_run[key])
        if len(ids) > self._MAX_HOLE_IDS:
            log.warning("Too many overflow ids to exclude by id — the overflowed "
                        "milliseconds will be refilled whole (duplicates possible)",
                        ids=len(ids), limit=self._MAX_HOLE_IDS)
            return []
        return ids

    @staticmethod
    def _ids_archived_at(path: str, ms: str) -> list[str]:
        """The gl2_message_ids stored in `path` whose timestamp is exactly `ms`.

        Streams the archive (never loads it whole); an unreadable or missing
        file yields no ids, which degrades to the range-only refill.
        """
        from pathlib import Path
        from glogarch.archive.storage import ArchiveIterator
        out: list[str] = []
        try:
            for batch in ArchiveIterator(Path(path), batch_size=1000):
                for m in batch:
                    if m.get("timestamp") == ms and m.get("gl2_message_id"):
                        out.append(m["gl2_message_id"])
        except Exception as e:
            log.warning("Could not read archived ids for an overflow hole — that "
                        "millisecond will be refilled whole", path=path, ms=ms,
                        error=str(e))
            return []
        log.info("Overflow hole: excluding already-archived ids", ms=ms, ids=len(out))
        return out

    async def _find_short_hours(self, os_client: OpenSearchClient, index_name: str,
                                files_before: int, result: ExportResult,
                                keep_in_result: bool = False) -> list[str]:
        """After an incomplete scan: mark the hours of this index that hold fewer
        records than the index does, so they are read again.

        Only archives written by THIS scan are looked at, and only a count that
        really says "more in the index" marks one; a count that cannot be read
        leaves the archive alone. A marked archive stays listed and restorable
        until the new read of the same hour replaces it. `keep_in_result`: no
        second read follows in this run, so the file still counts as written.
        """
        short: list[str] = []
        for path in list(result.files_written[files_before:]):
            row = self.db.completed_archive_at(path)
            if not row:
                continue
            # One file holds one clock hour, whatever the chunk length says.
            end = row["time_from"] + timedelta(hours=1)
            hour: dict = {"range": {"timestamp": {
                "gte": row["time_from"].strftime("%Y-%m-%d %H:%M:%S.000"),
                "lt": end.strftime("%Y-%m-%d %H:%M:%S.000"),
                "format": "yyyy-MM-dd HH:mm:ss.SSS"}}}
            parts = [hour] + ([self._scan_query_run] if self._scan_query_run else [])
            try:
                resp = await os_client.post(f"/{index_name}/_count",
                                            json={"query": {"bool": {"filter": parts}}})
                held = int(resp.get("count", 0))
            except Exception as e:
                log.warning("Could not compare an archive with its index after an "
                            "incomplete scan", path=path, error=exc_text(e))
                continue
            if held <= row["message_count"]:
                continue
            self.db.mark_archive_short(row["id"])
            if not keep_in_result:
                result.files_written.remove(path)
                result.partial_index_messages -= row["message_count"]
                result.original_bytes -= row["original_size_bytes"] or 0
                result.compressed_bytes -= row["file_size_bytes"] or 0
            short.append(f"{row['time_from']} ({row['message_count']:,} of {held:,})")
        return short

    async def _export_index(
        self,
        os_client: OpenSearchClient,
        index_name: str,
        prefix: str,
        idx_from: datetime,
        idx_to: datetime,
        idx_num: int,
        total_indices: int,
        progress_callback: Callable[[dict], None] | None,
        result: ExportResult,
        job_id: str = "",
        total_docs: int = 0,
        guard=None,
    ) -> int:
        # NOTE: `total_docs` is the JOB-WIDE denominator fixed by the plan phase,
        # and it must stay that way. It is reported next to `result.messages_total`
        # (job-wide progress), so overwriting it with this one index's count makes
        # the pair incomparable — a customer saw "313,167,381 / 11,802,463" pinned
        # at 99% for 40 h. Per-index counts live in `index_remaining`.
        """Export an OpenSearch index using single scan + split write by time.

        Scans the entire index once (fast, one search context), but splits output
        into hourly archive files. Each file is recorded in DB immediately.
        If interrupted, completed files are preserved and skipped on retry via dedup.
        """
        # <=0 would make every message open its own archive file (see the
        # API exporter's clamp for the full rationale).
        chunk_minutes = max(1, self.export_config.chunk_duration_minutes)
        os_batch = max(self.export_config.batch_size, 10000)
        total_msgs_this_index = 0
        index_remaining = 0        # this index's outstanding docs (NOT the denominator)

        # Pre-check disk space
        has_space, avail_mb = self.storage.check_disk_space(required_mb=50)
        if not has_space:
            raise _FatalExportError(f"Insufficient disk space: {avail_mb:.0f} MB available")

        log.info("Single-scan export starting", index=index_name, batch_size=os_batch)

        # --- Skip already-archived time BEFORE scanning (not after fetching) ---
        # Dedup used to be applied only once a document had already been pulled
        # from OpenSearch and parsed. Re-running an export therefore dragged the
        # ENTIRE index across the network just to discover each hour was already
        # archived and throw the documents away. On a 344M-document index that is
        # many hours of work producing zero output — and because progress counts
        # only WRITTEN messages, the job sat at "0%" the whole time (real customer
        # report, reproduced at several sites).
        #
        # The covered time is excluded as a QUERY FILTER rather than by walking
        # hour by hour: an hour that simply had no data has no archive, so a
        # "first uncovered hour" probe stops at the first empty gap and re-scans
        # everything after it. Excluding the merged covered ranges is exact —
        # empty hours are irrelevant because they contain no documents — and it
        # still honours gaps, which is why OpenSearch mode never used a resume
        # point in the first place.
        covered, scan_query = self._covered_and_filter(
            index_name, prefix, idx_from, idx_to)
        self._scan_query_run = scan_query      # for _find_short_hours
        fully_covered = any(a <= idx_from and b >= idx_to for a, b in covered)

        if fully_covered:
            log.info("Index already fully archived — skipping scan entirely",
                     index=index_name, ranges_covered=len(covered), docs=total_docs)
            if progress_callback:
                progress_callback({
                    "phase": "skipping", "chunk_index": idx_num + 1,
                    "total_chunks": total_indices, "index": index_name,
                    "messages_done": result.messages_total, "messages_total": total_docs,
                    "pct": 0,
                    "detail": f"{index_name}: already archived, skipped",
                })
            return 0

        # Fetch ONLY the uncovered tail. The value MUST carry an explicit
        # `format`: Graylog maps `timestamp` as `uuuu-MM-dd HH:mm:ss.SSS` and an
        # ISO-8601 value is rejected with a parse_exception (verified against a
        # live cluster) — which would either error or silently filter nothing.
        if scan_query is not None:
            # Re-count against the filter so progress is a percentage of what we
            # will ACTUALLY export, not of the whole index.
            counted = None
            try:
                cnt = await os_client.post(f"/{index_name}/_count", json={"query": scan_query})
                counted = int(cnt.get("count", 0))
                index_remaining = counted
            except Exception as e:
                log.warning("Could not count the uncovered range",
                            index=index_name, error=str(e))
            # counted == 0 means the archived ranges cover every document that
            # actually exists — even if they don't span the index's full nominal
            # time range (empty hours). Skip the scan entirely; treating 0 as
            # "unknown" here would run a guaranteed-empty scan over the index.
            if counted == 0:
                log.info("Nothing left to export after excluding archived ranges",
                         index=index_name, ranges_excluded=len(covered))
                if progress_callback:
                    progress_callback({
                        "phase": "skipping", "chunk_index": idx_num + 1,
                        "total_chunks": total_indices, "index": index_name,
                        "messages_done": result.messages_total,
                        "messages_total": total_docs, "pct": 0,
                        "detail": f"{index_name}: already archived, skipped",
                    })
                return 0
            log.info("Excluding already-archived ranges from the scan",
                     index=index_name, ranges_excluded=len(covered),
                     docs_to_export=index_remaining)
        elif covered:
            log.warning("Too many archived ranges to exclude — scanning the whole "
                        "index and de-duplicating per chunk (slow)",
                        index=index_name, ranges=len(covered),
                        limit=self._MAX_EXCLUDE_RANGES)

        # Current chunk tracking
        current_chunk_from = None
        current_chunk_to = None
        writer = None
        path = None
        chunk_count = 0
        file_count = 0

        def _ts_to_dt(doc: dict) -> datetime | None:
            """Extract timestamp from document."""
            ts = doc.get("timestamp", "")
            if not ts:
                return None
            return self._parse_ts(str(ts))

        def _chunk_boundary(dt: datetime) -> tuple[datetime, datetime]:
            """Calculate the chunk (hourly) boundary for a given timestamp."""
            truncated = dt.replace(minute=0, second=0, microsecond=0)
            return truncated, truncated + timedelta(minutes=chunk_minutes)

        async def _close_and_record(w, p, c_from, c_to):
            """Close current writer and record in DB."""
            nonlocal file_count
            try:
                # Snapshot field schema BEFORE close (close() resets internal state)
                field_schema_json = w.get_field_schema_json()
                file_path, checksum, file_size, msg_count, original_bytes = w.close()
            except OSError as e:
                self._cleanup_writer(w, p)
                log.error("Failed to finalize archive", path=str(p), error=str(e))
                result.errors.append(f"Failed to finalize archive: {e}")
                return 0

            if file_size == 0 or msg_count == 0:
                self._cleanup_writer(None, p)
                return 0

            try:
                record = ArchiveRecord(
                    server_name=self.server_config.name,
                    stream_id=index_name,
                    stream_name=prefix,
                    time_from=c_from,
                    time_to=c_to,
                    file_path=str(file_path),
                    file_size_bytes=file_size,
                    original_size_bytes=original_bytes,
                    message_count=msg_count,
                    part_number=file_count + 1,
                    total_parts=0,  # unknown total until scan completes
                    checksum_sha256=checksum,
                    status=ArchiveStatus.COMPLETED,
                    field_schema=field_schema_json,
                )
                record.id = self.db.record_archive(record)
                try:
                    from glogarch.integrity import seal_archive
                    seal_archive(self.integrity, self.db, record)
                except Exception as e:
                    log.warning("Archive could not be sealed - tamper-evidence is NOT in place for this archive", error=str(e))
                file_count += 1
                result.original_bytes += original_bytes
                result.compressed_bytes += file_size
            except Exception as e:
                log.error("Failed to record archive in DB", path=str(file_path), error=str(e))
                result.errors.append(f"DB error for {file_path}: {e}")

            result.files_written.append(str(file_path))
            log.info("Chunk exported", index=index_name, time_from=str(c_from), messages=msg_count)
            return msg_count

        scan = os_client.iter_index_docs(
            index_name=index_name,
            batch_size=os_batch,
            delay_between_requests_ms=2,
            query=scan_query,
        )
        try:
            async for batch in scan:
                # Raises, never breaks — a break here fell through to 'close the
                # last writer' and recorded a half-scanned hour as complete.
                self._check_cancel()
                # Backpressure sampling on a fixed ~15s cadence, throughout the
                # (potentially long) single-index scan — not only between indices.
                if guard is not None:
                    await guard.checkpoint({"phase": "exporting", "index": index_name,
                                            "messages_done": result.messages_total,
                                            "messages_total": total_docs})
                if not batch:
                    # An empty batch is NOT end-of-stream — skip it and let the
                    # iterator's own StopIteration end the loop. Treating "empty
                    # batch" as a terminator would silently truncate the index.
                    continue

                # Group docs in this batch by chunk boundary, then write each group
                chunk_groups = {}  # {(c_from, c_to): [docs]}
                for doc in batch:
                    doc_ts = _ts_to_dt(doc)
                    if not doc_ts:
                        continue
                    c_from, c_to = _chunk_boundary(doc_ts)
                    chunk_groups.setdefault((c_from, c_to), []).append(doc)

                for (c_from, c_to), docs in sorted(chunk_groups.items()):
                    # New chunk? Close previous writer, open new one
                    if c_from != current_chunk_from:
                        if writer and writer.message_count > 0:
                            msgs = await _close_and_record(writer, path, current_chunk_from, current_chunk_to)
                            total_msgs_this_index += msgs
                            # Published so the caller can still see it if this
                            # index is interrupted before it returns.
                            result.partial_index_messages = total_msgs_this_index
                        elif writer:
                            self._cleanup_writer(writer, path)
                            writer = None

                        current_chunk_from = c_from
                        current_chunk_to = c_to

                        # Dedup from the SAME merged ranges the query filter used.
                        #
                        # These were two different rules, and the gap was severe.
                        # The loop asked `is_time_range_covered(...,
                        # exclude_stream_id_prefix=prefix)`, i.e. "does ANY archive
                        # whose stream_id doesn't start with this prefix cover the
                        # chunk" — so on a site with 27 index sets a `graylog_147`
                        # archive counted as coverage for `filesrv_33`, which is a
                        # completely different log stream. Two consequences, both
                        # bad: filesrv data was skipped and never archived at all
                        # (silent loss), and because the query filter did NOT share
                        # that rule the scan still pulled the whole index — 13.9M
                        # documents fetched and discarded, the job sitting at "0%"
                        # for eight hours.
                        #
                        # Reusing `covered` makes the two paths agree by
                        # construction: only an archive that holds the FULL data for
                        # its range counts (this very index, or an API export of all
                        # streams). Anything the loop skips was already excluded
                        # from the query, so nothing is fetched just to be thrown
                        # away, and nothing is skipped that was not genuinely
                        # archived.
                        if any(a <= c_from and b >= c_to for a, b in covered):
                            writer = None
                            chunk_count += 1
                            continue

                        # Open new writer
                        metadata = ArchiveMetadata(
                            server=self.server_config.name,
                            stream_id=index_name,
                            stream_name=prefix,
                            time_from=c_from.strftime("%Y-%m-%dT%H:%M:%SZ"),
                            time_to=c_to.strftime("%Y-%m-%dT%H:%M:%SZ"),
                            query="*",
                            exported_at=datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
                            glogarch_version=__version__,
                        )
                        path = self.storage.get_archive_path(
                            self.server_config.name, index_name, c_from, c_to, part=1,
                        )
                        try:
                            path.parent.mkdir(parents=True, exist_ok=True)
                        except PermissionError:
                            raise RuntimeError(f"Permission denied: cannot write to {path.parent}")

                        writer = self.storage.create_streaming_writer(path, metadata)
                        try:
                            writer.open()
                        except (PermissionError, OSError) as e:
                            raise RuntimeError(f"Cannot create archive file {path}: {e}")
                        chunk_count += 1

                    # Write all docs for this chunk at once
                    if writer:
                        try:
                            writer.write_batch(docs)
                        except OSError as e:
                            raise RuntimeError(f"Disk write error: {e}")

                # Progress update after each batch
                current_done = result.messages_total + total_msgs_this_index + (writer.message_count if writer else 0)
                current_pct = (current_done / max(total_docs, 1)) * 100 if total_docs else 0
                if progress_callback:
                    cb_info = {
                        "phase": "exporting",
                        "chunk_index": idx_num + 1,
                        "total_chunks": total_indices,
                        "messages_done": current_done,
                        "messages_total": total_docs,
                        "pct": current_pct,
                        "index": index_name,
                    }
                    # Keep detail visible while first batch is still loading
                    if not current_done:
                        cb_info["detail"] = f"querying {index_name} ({index_remaining:,} docs)..."
                    progress_callback(cb_info)
                self.db.update_job(job_id, progress_pct=min(current_pct, 99), messages_done=current_done)

                # Periodic disk check
                if chunk_count % 20 == 0:
                    has_space, _ = self.storage.check_disk_space()
                    if not has_space:
                        raise _FatalExportError("Disk space exhausted during export")

        except Exception:
            # Clean up current writer on error
            if writer:
                self._cleanup_writer(writer, path)
            raise
        finally:
            # Now, not whenever the garbage collector gets there: it releases
            # the point in time on the server.
            await scan.aclose()

        # Close the last writer
        if writer and writer.message_count > 0:
            msgs = await _close_and_record(writer, path, current_chunk_from, current_chunk_to)
            total_msgs_this_index += msgs
            result.partial_index_messages = total_msgs_this_index
        elif writer:
            self._cleanup_writer(writer, path)

        if progress_callback:
            # Every archive of this index is recorded by now. A cancel raised by
            # THIS callback must not drop the index from the count — it only
            # sets the flag, and the next checkpoint raises it.
            fire_progress_after_record(self, progress_callback, {
                "phase": "done",
                "chunk_index": idx_num + 1,
                "total_chunks": total_indices,
                "messages_done": result.messages_total + total_msgs_this_index,
                "messages_total": total_docs,
                "pct": ((result.messages_total + total_msgs_this_index) / max(total_docs, 1)) * 100 if total_docs else 0,
                "index": index_name,
            })

        return total_msgs_this_index

    @staticmethod
    def _cleanup_writer(writer, path):
        """Safely close writer and remove partial/empty files."""
        if getattr(writer, "finished", False):
            return      # a whole archive, recorded or about to be: the error came after it
        try:
            if writer and writer._file:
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

    async def _resolve_prefixes(
        self, index_prefix: str | None, index_set_ids: list[str] | None
    ) -> tuple[list[str], list[str]]:
        """Resolve which index prefixes to export from Graylog.

        Returns ``(prefixes, skipped)`` where ``skipped`` names any Graylog index
        set NOT covered by this run — always logged as a WARNING so a partial export
        can never be silent.

        When neither an explicit ``index_prefix`` nor ``index_set_ids`` is given,
        **ALL** index sets are covered. (This used to return only the *default*
        index set, which silently skipped every other index set — a data-loss bug in
        multi-index-set deployments, since those logs were never archived and were
        eventually deleted by Graylog retention.)
        """
        if index_prefix:
            return [index_prefix], []

        async with GraylogClient(self.server_config, self.rate_limiter) as client:
            index_sets = await client.get_index_sets()

        valid = [iset for iset in index_sets if iset.get("index_prefix")]
        if index_set_ids:
            want = set(index_set_ids)
            prefixes = [iset["index_prefix"] for iset in valid if iset.get("id") in want]
            found_ids = {iset.get("id") for iset in valid}
            missing = [i for i in want if i not in found_ids]
            if missing:
                log.warning("Requested index set id(s) not found on Graylog", missing=missing)
        else:
            # Safe default for an archival tool: cover every index set.
            prefixes = [iset["index_prefix"] for iset in valid]

        covered = set(prefixes)
        skipped: list[str] = []
        internal: list[str] = []
        for iset in valid:
            if iset["index_prefix"] in covered:
                continue
            name = iset.get("title") or iset.get("id") or iset.get("index_prefix")
            # Graylog's own Events / System Events sets hold no ingested logs —
            # leaving them out is not a coverage gap, so they do not go into the
            # "NOT covered" warning (it fired on every run of a site that selected
            # only its log index set, and read as a fault).
            (internal if is_graylog_internal_prefix(iset["index_prefix"]) else skipped).append(name)
        self._internal_skipped = internal
        if internal:
            log.info("Graylog-internal event index sets not selected (no ingested logs)",
                     internal=internal)
        if skipped:
            log.warning(
                "Index sets NOT covered by this OpenSearch export — their logs will "
                "NOT be archived and will be lost when Graylog retention deletes them",
                skipped=skipped, covered=sorted(covered),
            )

        if not prefixes:
            return ["graylog"], skipped
        return prefixes, skipped

    def get_resume_point(self, stream_id: str | None = None) -> datetime | None:
        """Find latest exported time_to for resume.

        Only considers archives that match the same export mode to prevent
        cross-mode resume points from causing 0-record exports.
        """
        archives = not_in_the_future(self.db.list_archives(
            server=self.server_config.name,
            stream=stream_id,
            status=ArchiveStatus.COMPLETED,
        ))
        if not archives:
            return None
        if stream_id:
            archives = [a for a in archives if a.stream_id == stream_id]
        if not archives:
            return None
        return max(a.time_to for a in archives)

    @staticmethod
    def _parse_ts(ts: str) -> datetime | None:
        # Same naive result as the strptime loop below, ~40x cheaper.
        dt = parse_fixed_naive(ts, _TS_SHAPES)
        if dt is not None:
            return dt
        for fmt in _TS_FORMATS:
            try:
                return datetime.strptime(ts, fmt)
            except ValueError:
                continue
        return None
