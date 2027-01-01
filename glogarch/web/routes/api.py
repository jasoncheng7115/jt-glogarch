# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""REST API routes for glogarch web interface."""

from __future__ import annotations

import asyncio
import time as _t
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Query, Request
from fastapi.responses import JSONResponse
from sse_starlette.sse import EventSourceResponse

from glogarch.utils.tlsverify import verify_for_url
from glogarch.web.authz import ACCESS_AI, session_access
from glogarch.archive.storage import ArchiveStorage
from glogarch.cleanup.cleaner import Cleaner
from glogarch.core.archive_status import job_eta_seconds as _job_eta_seconds
from glogarch.core.config import Settings
from glogarch.core.database import ArchiveDB
from glogarch.core.models import ArchiveStatus, JobStatus
from glogarch.export.exporter import Exporter, normalize_index_set_ids
from glogarch.gelf.sender import GelfSender
from glogarch.import_.importer import Importer
from glogarch.verify.verifier import Verifier
from glogarch.utils.logging import get_logger

log = get_logger("web.api")
router = APIRouter()

# Cancellation registry — shared between API and background tasks
_cancel_flags: dict[str, bool] = {}


def _publish_export_end(job_id: str, result) -> None:
    """The live export page's final event.

    A cancelled run must not be published as "done at 100%" — that is how the
    export screen came to say "Completed!" over a job the operator had just
    cancelled, while only the Job History badge said otherwise.
    """
    if getattr(result, "cancelled", False):
        ev = {"phase": "cancelled", "messages_done": result.messages_total}
    else:
        ev = {"phase": "done", "pct": 100, "messages_done": result.messages_total,
              "messages_total": result.messages_total}
    _job_progress.setdefault(job_id, []).append(ev)


def _audit(request: Request, action: str, detail: str = ""):
    try:
        db = request.app.state.db
        username = request.session.get("username", "")
        ip = request.client.host if request.client else ""
        db.audit(action, detail, username, ip)
    except Exception as e:
        log.warning("Audit record could not be written - this operation is NOT in the audit log", error=str(e))


def _apply_to_runtime(request: Request, sched) -> None:
    """Push a saved/toggled schedule into the running APScheduler so it takes
    effect without a service restart."""
    arch_sched = getattr(request.app.state, "scheduler", None)
    if arch_sched is None:
        return
    try:
        arch_sched.apply_schedule(sched)
    except Exception as e:
        log.warning("Failed to apply schedule to runtime",
                    name=sched.name, error=str(e))

# In-memory progress store for SSE
_job_progress: dict[str, list[dict]] = {}


def _db(request: Request) -> ArchiveDB:
    return request.app.state.db


def _settings(request: Request) -> Settings:
    return request.app.state.settings


def _config_path(request: Request) -> Path:
    """Get path to config.yaml from settings, with fallback."""
    settings = _settings(request)
    if settings.config_path:
        return Path(settings.config_path)
    return Path("/opt/jt-glogarch/config.yaml")


# --- Archives ---

@router.get("/archives")
def list_archives(
    request: Request,
    server: str | None = None,
    stream: str | None = None,
    time_from: str | None = None,
    time_to: str | None = None,
    status: str | None = None,
    sort: str = "time_from",
    order: str = "desc",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
):
    db = _db(request)
    dt_from = _parse_dt(time_from) if time_from else None
    dt_to = _parse_dt(time_to) if time_to else None
    try:
        arch_status = ArchiveStatus(status) if status else None
    except ValueError:
        return JSONResponse({"error": f"Invalid status: {status}"}, status_code=400)

    # Page in SQL — never materialize the whole archive table to show one page.
    total = db.count_archives(
        server=server, stream=stream,
        time_from=dt_from, time_to=dt_to, status=arch_status,
    )
    page_items = db.list_archives(
        server=server, stream=stream,
        time_from=dt_from, time_to=dt_to, status=arch_status,
        sort=sort, order=order,
        limit=page_size, offset=(page - 1) * page_size,
    )

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_archive_to_dict(a) for a in page_items],
    }


@router.get("/archives/ids")
def list_archive_ids(
    request: Request,
    server: str | None = None,
    stream: str | None = None,
    time_from: str | None = None,
    time_to: str | None = None,
    status: str | None = None,
):
    """Return just the IDs of every archive matching the filter — for the
    cross-page "select all matching" action, so the UI can select thousands of
    archives across pages in ONE request instead of walking every page. Uses the
    exact same filter as GET /archives (server / stream / time range)."""
    db = _db(request)
    dt_from = _parse_dt(time_from) if time_from else None
    dt_to = _parse_dt(time_to) if time_to else None
    try:
        arch_status = ArchiveStatus(status) if status else None
    except ValueError:
        return JSONResponse({"error": f"Invalid status: {status}"}, status_code=400)
    archives = db.list_archives(
        server=server, stream=stream,
        time_from=dt_from, time_to=dt_to, status=arch_status,
    )
    ids = [a.id for a in archives if a.id is not None]
    return {"ids": ids, "total": len(ids)}


@router.get("/archives/timeline")
def get_archive_timeline(request: Request):
    """Archives per day for the timeline. Days ahead of the clock (records whose sender had a wrong
    clock or year) are left out: one of them would squeeze the real days into a corner. /api/status
    `archive_days.future_days` counts them and the dashboard says so."""
    db = _db(request)
    rows = db.conn.execute(
        """SELECT date(time_from) as day,
                  COUNT(*) as count,
                  COALESCE(SUM(message_count), 0) as messages,
                  COALESCE(SUM(file_size_bytes), 0) as bytes
           FROM archives
           WHERE status = 'completed' AND date(time_from) <= date('now')
           GROUP BY date(time_from)
           ORDER BY day"""
    ).fetchall()
    return {
        "items": [
            {"day": r[0], "count": r[1], "messages": r[2], "bytes": r[3]}
            for r in rows
        ]
    }


@router.get("/archives/{archive_id}")
def get_archive(request: Request, archive_id: int):
    db = _db(request)
    archive = db.get_archive(archive_id)
    if not archive:
        return JSONResponse({"error": "Archive not found"}, status_code=404)
    return _archive_to_dict(archive)


@router.delete("/archives/{archive_id}")
def delete_archive(request: Request, archive_id: int):
    """Delete an archive — removes file from disk and marks as deleted in DB."""
    db = _db(request)
    settings = _settings(request)
    archive = db.get_archive(archive_id)
    if not archive:
        return JSONResponse({"error": "Archive not found"}, status_code=404)
    # Another admin's restore may be reading this file right now; unlinking it
    # mid-read fails that import and drops the archive from coverage.
    try:
        from glogarch.import_.importer import _active_archive_imports
        owner = _active_archive_imports.get(archive_id)
    except Exception as e:
        log.debug("Import registry unavailable while deleting an archive", error=str(e))
        owner = None
    if owner:
        return JSONResponse(
            {"error": f"This archive is being imported right now (job {owner[:8]}). "
                      f"Wait for that import to finish, or cancel it first.",
             "code": "archive_in_use"}, status_code=409)

    storage = ArchiveStorage(settings.export)
    try:
        storage.delete_archive_file(archive.file_path)
    except PermissionError:
        return JSONResponse({"error": f"Permission denied: cannot delete {archive.file_path}"}, status_code=403)
    except Exception as e:
        return JSONResponse({"error": f"Delete failed: {e}"}, status_code=500)
    db.update_archive_status(archive_id, ArchiveStatus.DELETED)
    _audit(request, "archive_deleted", f"ID={archive_id} path={archive.file_path}")
    return {"status": "deleted", "id": archive_id}


# --- Export ---

def _record_unstarted_job(db, job_id: str, source: str, err: Exception) -> None:
    """Leave a Job History row for a run that died before the exporter made one.

    The job row is created INSIDE the exporter, after the concurrency lock and
    the disk-space check. Anything raising before that point (lock held, disk
    full, unreachable server) otherwise vanishes completely: no row, and only
    an in-memory progress event that the Job History page does not read.
    """
    from glogarch.core.models import JobRecord, JobType
    from glogarch.utils.sanitize import sanitize
    try:
        if db.get_job(job_id):
            return                      # the exporter got far enough; leave it
        db.create_job(JobRecord(
            id=job_id, job_type=JobType.EXPORT, status=JobStatus.FAILED,
            source=source, started_at=datetime.utcnow(),
            completed_at=datetime.utcnow(),
            error_message=sanitize(str(err))[:500],
        ))
    except Exception as e:                      # never mask the original failure
        log.warning("Could not record an unstarted export job",
                    job=job_id, error=str(e))



@router.post("/export")
async def trigger_export(request: Request, background_tasks: BackgroundTasks):
    body = await request.json()
    settings = _settings(request)
    db = _db(request)

    mode = body.get("mode") or settings.export_mode
    server_name = body.get("server")
    # get_server() falls back to the first server for an unknown name: a page left open
    # after a server was removed would export the WRONG server without a word
    if server_name and not settings.has_server(server_name):
        return JSONResponse({"error": f"Unknown Graylog server '{server_name}'"}, status_code=400)
    server_config = settings.get_server(server_name)
    days = body.get("days")
    resume = body.get("resume", True)
    streams = body.get("streams") or None
    index_set = body.get("index_set") or None
    keep_indices = body.get("keep_indices") or None

    # Validate provided timestamps (OWASP A10): a malformed date must yield a
    # clean 400, not silently become None and start a broken job.
    time_to = datetime.utcnow()
    if body.get("time_to"):
        time_to = _parse_dt(body["time_to"])
        if time_to is None:
            return JSONResponse({"error": "Invalid time_to format"}, status_code=400)
    if days:
        from datetime import timedelta
        try:
            time_from = time_to - timedelta(days=int(days))
        except (TypeError, ValueError):
            return JSONResponse({"error": "Invalid days value"}, status_code=400)
    elif body.get("time_from"):
        time_from = _parse_dt(body["time_from"])
        if time_from is None:
            return JSONResponse({"error": "Invalid time_from format"}, status_code=400)
    else:
        return JSONResponse({"error": "Must specify time_from or days"}, status_code=400)

    # Clean up old progress entries + cancel flags (keep last 50)
    if len(_job_progress) > 50:
        oldest_keys = sorted(_job_progress.keys())[:len(_job_progress) - 50]
        for k in oldest_keys:
            _job_progress.pop(k, None)
            _cancel_flags.pop(k, None)

    # An export refused by the per-server lock used to answer 200 "started",
    # create no job row (the row is written INSIDE the exporter, AFTER the
    # lock), and record the failure only in an in-memory progress list that the
    # Job History page never reads. A customer cancelled a stuck scheduled run,
    # pressed Run now, was told it started, and then found nothing anywhere.
    # Refuse here, and say why.
    from glogarch.export.exporter import is_export_running
    from glogarch.opensearch.exporter import is_os_export_running
    _busy = (is_os_export_running(server_config.name) if mode == "opensearch"
             else is_export_running(server_config.name))
    if _busy:
        return JSONResponse(
            {"error": f"An export is already running for '{server_config.name}'. "
                      f"Wait for it to finish, or cancel it from Job History first.",
             "code": "export_already_running"},
            status_code=409)

    job_id = str(uuid.uuid4())
    _job_progress[job_id] = []

    def _cb(info):
        # Check if cancelled
        if _cancel_flags.get(job_id):
            from glogarch.export.exporter import ExportCancelled
            raise ExportCancelled("Job cancelled by user")
        info["job_id"] = job_id
        events = _job_progress.setdefault(job_id, [])
        # Keep only last 100 progress events per job to limit memory
        if len(events) > 100:
            _job_progress[job_id] = events[-50:]
        events.append(info)

    if mode == "opensearch":
        from glogarch.opensearch.exporter import OpenSearchExporter
        from glogarch.export.exporter import _ensure_naive

        os_config = settings.get_opensearch(server_name)
        if not os_config.hosts:
            return JSONResponse({"error": "OpenSearch not configured"}, status_code=400)
        if os_config.datanode:
            from glogarch.graylog.datanode import ensure_working
            os_config, _dn_problem = await ensure_working(settings, server_config.name)
            if _dn_problem:
                from glogarch.utils.sanitize import sanitize as _san
                return JSONResponse(
                    {"error": f"Data Node OpenSearch is not usable: {_san(_dn_problem)}",
                     "code": "datanode_unusable"}, status_code=400)

        os_exporter = OpenSearchExporter(
            server_config, os_config, settings.export,
            settings.rate_limit, db, integrity=settings.integrity,
        )
        # OpenSearch: no resume point — rely on per-chunk dedup to avoid gaps

        def _run_in_thread():
            try:
                result = asyncio.run(os_exporter.export(
                    time_from=time_from, time_to=time_to,
                    index_set_ids=normalize_index_set_ids(index_set, settings.export.index_sets),
                    progress_callback=_cb, source="manual:opensearch",
                    job_id=job_id, keep_indices=int(keep_indices) if keep_indices else None,
                ))
                _publish_export_end(job_id, result)
            except Exception as e:
                _job_progress.setdefault(job_id, []).append(
                    {"phase": "error", "error": str(e), "pct": 100}
                )
                _record_unstarted_job(db, job_id, "manual:opensearch", e)
    else:
        from glogarch.export.exporter import _ensure_naive
        exporter = Exporter(server_config, settings.export, settings.rate_limit, db, integrity=settings.integrity)

        if resume:
            rp = exporter.get_resume_point(streams[0] if streams else None)
            if rp:
                rp = _ensure_naive(rp)
                time_from_naive = _ensure_naive(time_from)
                if rp > time_from_naive:
                    time_from = rp

        def _run_in_thread():
            try:
                result = asyncio.run(exporter.export(
                    time_from=time_from, time_to=time_to,
                    streams=streams, progress_callback=_cb, source="manual:api",
                    job_id=job_id,
                ))
                _publish_export_end(job_id, result)
            except Exception as e:
                _job_progress.setdefault(job_id, []).append(
                    {"phase": "error", "error": str(e), "pct": 100}
                )
                _record_unstarted_job(db, job_id, "manual:api", e)

    asyncio.get_event_loop().run_in_executor(None, _run_in_thread)
    _audit(request, "export_started", f"mode={mode} job={job_id}")
    return {"job_id": job_id, "status": "started", "mode": mode}


# --- Import ---

@router.post("/import")
async def trigger_import(request: Request, background_tasks: BackgroundTasks):
    body = await request.json()
    settings = _settings(request)
    db = _db(request)

    # --- Compliance: Graylog API credentials are MANDATORY ---
    # Pre-flight check + post-import reconciliation both need API access.
    # No more "monitor_mode = none" / SSH path — those can't fix mapping conflicts.
    target_api_url = (body.get("target_api_url") or "").strip() or (settings.import_config.target_api_url or "").strip()
    target_api_token, target_api_username, target_api_password = target_credentials(
        body, settings.import_config, target_api_url)

    # Fall back to the pre-configured restore-target defaults when a field is
    # empty or still holds the masked placeholder ("***") that the settings
    # auto-fill puts in the secret inputs. This lets the operator save the
    # target once (in 系統設定) and not retype the URL/token every import.
    _ic = settings.import_config
    if not target_api_url:
        target_api_url = (_ic.target_api_url or "").strip()

    if not target_api_url:
        return JSONResponse(
            {"error": "target_api_url is required (compliance: zero indexer failures)"},
            status_code=400,
        )
    if not target_api_token and not (target_api_username and target_api_password):
        return JSONResponse(
            {"error": "Provide either target_api_token or target_api_username + target_api_password"},
            status_code=400,
        )

    # Override GELF settings from request
    import_cfg = settings.import_config.model_copy()
    if body.get("gelf_host"):
        import_cfg.gelf_host = body["gelf_host"]
    if body.get("gelf_port"):
        import_cfg.gelf_port = int(body["gelf_port"])
    if body.get("gelf_protocol"):
        import_cfg.gelf_protocol = body["gelf_protocol"]

    from glogarch.import_.journal_monitor import JournalMonitor
    from glogarch.import_.importer import ImportFlowControl
    from glogarch.import_.preflight import PreflightChecker
    from glogarch.import_.bulk import BulkImporter

    # Mode selection: "gelf" (default) or "bulk"
    import_mode = (body.get("mode") or "gelf").lower()
    if import_mode not in ("gelf", "bulk"):
        return JSONResponse(
            {"error": f"Invalid mode '{import_mode}'. Must be 'gelf' or 'bulk'."},
            status_code=400,
        )

    # Bulk-mode-specific validation + setup
    bulk_importer = None
    # The target is a configured server with a Graylog Data Node certificate
    # (beta): Bulk import and preflight's direct OpenSearch reads use it.
    from glogarch.graylog.datanode import os_config_for_url, ensure_fresh_for
    target_os_cfg = os_config_for_url(settings, target_api_url)
    if target_os_cfg is not None:
        target_os_cfg = await ensure_fresh_for(settings, target_api_url) or target_os_cfg
    if import_mode == "bulk":
        # Resolve OpenSearch URL: explicit > Data Node certificate > auto-detect
        os_url = (body.get("target_os_url") or "").strip()
        os_username = (body.get("target_os_username") or "").strip()
        os_password = body.get("target_os_password") or ""
        target_index_pattern = (body.get("target_index_pattern") or "jt_restored").strip()
        dedup_strategy = (body.get("dedup_strategy") or "id").lower()

        if dedup_strategy not in ("id", "none", "fail"):
            return JSONResponse(
                {"error": "dedup_strategy must be 'id', 'none', or 'fail'"},
                status_code=400,
            )

        bulk_os_cfg = None
        if not os_url and target_os_cfg is not None:
            os_url = target_os_cfg.hosts[0].rstrip("/")
            bulk_os_cfg = target_os_cfg
        # Auto-detect OpenSearch URL if not provided
        if not os_url:
            preflight_tmp = PreflightChecker(
                api_url=target_api_url,
                api_token=target_api_token,
                api_username=target_api_username,
                api_password=target_api_password,
            )
            os_url = await preflight_tmp.auto_detect_opensearch_url()
            if not os_url:
                return JSONResponse(
                    {"error": "Could not auto-detect OpenSearch URL. Provide target_os_url explicitly."},
                    status_code=400,
                )
            # Inherit Graylog credentials for OpenSearch if none provided
            if not os_username and not os_password:
                os_username = target_api_username
                os_password = target_api_password

        bulk_importer = BulkImporter(
            opensearch_url=os_url,
            os_username=os_username,
            os_password=os_password,
            target_index_pattern=target_index_pattern,
            dedup_strategy=dedup_strategy,
            batch_docs=int(body.get("batch_docs", 10000)),
            os_config=bulk_os_cfg,
        )
        # Verify reachability before starting
        ok, err = await bulk_importer.verify_opensearch()
        if not ok:
            return JSONResponse(
                {"error": f"OpenSearch verification failed: {err}"},
                status_code=400,
            )

    # Journal monitoring uses the same Graylog API credentials.
    # An import target that IS one of the configured servers inherits that
    # server's verify_ssl; anything else keeps the previous behaviour (off).
    _target_verify = verify_for_url(settings, target_api_url)
    journal_monitor = JournalMonitor(
        mode="api",
        api_url=target_api_url,
        api_token=target_api_token,
        api_username=target_api_username,
        api_password=target_api_password,
        verify_ssl=_target_verify,
    )

    # Pre-flight checker (mapping conflict resolver + post-import reconciliation)
    preflight = PreflightChecker(
        api_url=target_api_url,
        api_token=target_api_token,
        api_username=target_api_username,
        api_password=target_api_password,
        gelf_port=import_cfg.gelf_port,
        verify_ssl=_target_verify,
    )
    if target_os_cfg is not None and not (body.get("target_os_url") or "").strip():
        preflight.os_config = target_os_cfg

    importer = Importer(
        import_cfg, settings.export, db,
        journal_monitor=journal_monitor,
        preflight=preflight,
        mode=import_mode,
        bulk_importer=bulk_importer,
    )

    archive_ids = body.get("archive_ids")
    target = body.get("target_server")

    # Retry params persisted on the job (NEVER secrets) so a failed import can be
    # re-run with one click. Secrets are re-read from the stored import defaults.
    retry_config = {
        "archive_ids": archive_ids,
        "mode": import_mode,
        "target_api_url": target_api_url,
        "gelf_host": body.get("gelf_host") or "",
        "gelf_port": body.get("gelf_port") or "",
        "gelf_protocol": body.get("gelf_protocol") or "",
        "target_server": target,
    }

    job_id = str(uuid.uuid4())
    _job_progress[job_id] = []

    # Clean up old progress entries + cancel flags (keep last 50)
    if len(_job_progress) > 50:
        oldest_keys = sorted(_job_progress.keys())[:len(_job_progress) - 50]
        for k in oldest_keys:
            _job_progress.pop(k, None)
            _cancel_flags.pop(k, None)

    # Create flow control with user-specified rate
    fc = ImportFlowControl()
    fc.rate_ms = int(body.get("rate_ms", import_cfg.delay_between_batches_ms))
    fc.batch_size = int(body.get("batch_size", import_cfg.batch_size))
    fc._base_rate_ms = fc.rate_ms

    def _run_in_thread():
        """Run import in a worker thread with its own asyncio loop so the main
        FastAPI event loop is not blocked by CPU-bound work (gzip decode, JSON
        parse, GELF formatting)."""
        def _cb(info):
            if fc.cancelled:
                raise RuntimeError("Job cancelled by user")
            info["job_id"] = job_id
            # Keep only the last ~100 progress events (like the export path) — a
            # multi-million-record import fires per batch and this list would grow
            # unbounded in memory otherwise.
            events = _job_progress.setdefault(job_id, [])
            if len(events) > 100:
                events = _job_progress[job_id] = events[-50:]
            events.append(info)

        try:
            asyncio.run(importer.import_archives(
                archive_ids=archive_ids,
                target_server=target,
                progress_callback=_cb,
                job_id=job_id,
                flow_control=fc,
                job_config=retry_config,
                ignore_capacity=bool(body.get("ignore_capacity")),
                estimated_indices=int(body.get("estimated_indices") or 0),
            ))
            _job_progress.setdefault(job_id, []).append(
                {"phase": "done", "pct": 100}
            )
        except Exception as e:
            _job_progress.setdefault(job_id, []).append(
                {"phase": "error", "error": str(e), "pct": 100}
            )

    asyncio.get_event_loop().run_in_executor(None, _run_in_thread)
    _audit(request, "import_started", f"job={job_id} mode={import_mode} api={target_api_url}")
    return {"job_id": job_id, "status": "started", "mode": import_mode}


@router.post("/import/capacity-estimate")
async def import_capacity_estimate(request: Request):
    """Estimate — BEFORE the import starts — whether the target index set's
    rotation + retention can hold this batch, so the operator can raise
    max_number_of_indices first instead of discovering mid-import that retention
    will delete the freshly-imported data."""
    from glogarch.import_.preflight import PreflightChecker
    from glogarch.utils.netguard import ssrf_block_reason
    from glogarch.utils.sanitize import sanitize

    body = await request.json()
    settings = _settings(request)
    db = _db(request)
    ids = body.get("archive_ids") or []
    if not ids:
        return JSONResponse({"error": "archive_ids required"}, status_code=400)

    total_messages = 0
    total_bytes = 0
    for aid in ids:
        rec = db.get_archive(aid)
        if rec:
            total_messages += rec.message_count or 0
            # index size tracks the ORIGINAL (uncompressed) volume, not the gz file
            total_bytes += (rec.original_size_bytes or rec.file_size_bytes or 0)

    ic = settings.import_config
    url = (body.get("target_api_url") or "").strip() or (ic.target_api_url or "")
    if not url:
        return JSONResponse({"error": "target_api_url required"}, status_code=400)
    reason = ssrf_block_reason(url)
    if reason:
        return JSONResponse({"error": reason}, status_code=400)
    token, user, pw = target_credentials(body, ic, url)
    if not token and not (user and pw):
        # not an error while the dialog is still being filled in: the page waits (a 400 here showed as a
        # console error every time the import dialog opened on a site with no stored target login)
        return {"pending": "credentials"}

    pf = PreflightChecker(api_url=url, api_token=token, api_username=user,
                          api_password=pw, verify_ssl=False)
    # The two import modes LAND in different index sets, so the capacity math
    # must target the right one: GELF goes through Graylog's pipeline into the
    # DEFAULT set (restored data MIXES with live data there — over-capacity
    # rotation deletes the oldest LIVE indices); Bulk writes into its target
    # pattern's own set (isolated; may not exist yet on a first import).
    mode = (body.get("mode") or "gelf").strip().lower()
    pattern = (body.get("target_index_pattern") or "jt_restored").strip() or "jt_restored"
    bulk_new_set = False
    try:
        if mode == "bulk":
            async with pf._client() as c:
                r = await c.get(f"{pf.api_url}/api/system/indices/index_sets?limit=200")
                sets = (r.json() or {}).get("index_sets", []) or []
            match = next((x for x in sets if x.get("index_prefix") == pattern), None)
            if match is None:
                # Fresh isolated set: nothing to overflow yet. Estimate against
                # the parameters it WILL be created with (MessageCountRotation,
                # 20M docs/index, deletion cap 30) — returning estimated=0 and
                # omitting `sufficient` made the UI show "~0 indices" plus a
                # spurious red MAY-NOT-FIT verdict (undefined is falsy).
                # Match the parameters the set is ACTUALLY created with:
                # SizeBased rotation, 32 GiB/index, and a deletion cap that
                # preflight now auto-sizes to the batch (>= 30, ~est+20%).
                _est = max(1, -(-total_bytes // (32 * 1024**3)))
                _cap = max(30, int(_est * 1.2) + 1)
                return {"total_messages": total_messages, "total_bytes": total_bytes,
                        "mode": mode, "bulk_new_set": True, "index_pattern": pattern,
                        "estimated_indices": _est, "warnings": [], "max_indices": _cap,
                        "sufficient": True,
                        "os_disk_reachable": False, "index_set_title": pattern}
            idx_id, idx_title = match.get("id"), match.get("title")
            iset = match
        else:
            idx_id, idx_title = await pf.find_target_index_set()
            async with pf._client() as c:
                r = await c.get(f"{pf.api_url}/api/system/indices/index_sets/{idx_id}")
                iset = r.json() if r.status_code == 200 else {}
        estimated, warnings = await pf.check_capacity(idx_id, total_messages, total_bytes)
    except Exception as e:
        return JSONResponse({"error": sanitize(str(e))}, status_code=500)

    def _short(c: str) -> str:
        return c.rsplit(".", 1)[-1].replace("Strategy", "").replace("Config", "") if c else "?"

    ret = iset.get("retention_strategy", {}) or {}
    rot = iset.get("rotation_strategy", {}) or {}
    ret_class = iset.get("retention_strategy_class", "") or ""
    rot_class = iset.get("rotation_strategy_class", "") or ""
    max_indices = int(ret.get("max_number_of_indices", 0)) if "Deletion" in ret_class else 0
    insufficient = any("Retention will delete" in w for w in warnings)

    # --- Read the ACTUAL OpenSearch data-path disk and compute the max index
    # retention that fits within 80% of it. The disk may be plenty while
    # max_number_of_indices is set too low — so recommend the safe number. ---
    per_index_bytes = int(rot.get("max_size", 0)) if "SizeBased" in rot_class else 0
    if per_index_bytes == 0 and estimated > 0:
        per_index_bytes = total_bytes // estimated  # MessageCount/time: derive avg
    replicas = int(iset.get("replicas", 0) or 0)
    # Resolve the OpenSearch to measure. CRITICAL: prefer the IMPORT TARGET's own
    # OpenSearch (the disk the imported data will actually land on) — NOT
    # jt-glogarch's globally-configured OS, which is often a DIFFERENT cluster
    # (e.g. production). Order: explicit target_os_url → auto-detect from the
    # target Graylog host → the app's global OS (last resort).
    os_cfg = settings.get_opensearch()
    body_os = (body.get("target_os_url") or "").strip()
    # A configured server with a Graylog Data Node certificate (beta): measure
    # its OpenSearch with that certificate, as the import itself will.
    from glogarch.graylog.datanode import os_config_for_url
    dn_cfg = None if body_os else os_config_for_url(settings, url)
    if body_os:
        os_hosts = [body_os]
    elif dn_cfg is not None:
        os_hosts = list(dn_cfg.hosts)
    else:
        auto = await pf.auto_detect_opensearch_url()
        os_hosts = [auto] if auto else list(os_cfg.hosts or [])
    # Try the app's OS creds first, then the target Graylog creds (co-located
    # setups often share admin creds; OS may also be open).
    if dn_cfg is not None:
        disk = await _query_os_data_disk(os_hosts, None, None, False, os_cfg=dn_cfg)
    else:
        disk = await _query_os_data_disk(os_hosts, os_cfg.username, os_cfg.password, os_cfg.verify_ssl)
    if not disk and dn_cfg is None:
        disk = await _query_os_data_disk(os_hosts, user, pw, False)
    disk_total = disk[0] if disk else 0
    disk_avail = disk[1] if disk else 0
    disk_host = (disk[2] if disk else "")
    disk_paths = (disk[3] if disk else [])

    # Measure REAL indexed size/doc from the target's existing indices so the
    # estimate reflects OpenSearch on-disk size, not raw JSON size (they differ:
    # _source is compressed but the inverted index + doc_values add overhead;
    # the ratio is data-dependent, so measure it from the customer's own data).
    prefix = iset.get("index_prefix", "") or ""
    bytes_per_doc = 0.0
    measure_scope = ""
    if os_hosts:
        bpd = await _measure_bytes_per_doc(os_hosts, os_cfg.username, os_cfg.password,
                                           os_cfg.verify_ssl, prefix, os_cfg=dn_cfg)
        if bpd:
            bytes_per_doc, measure_scope = bpd
    indexed_bytes_est = int(total_messages * bytes_per_doc) if bytes_per_doc else 0
    json_to_index_ratio = (indexed_bytes_est / total_bytes) if (indexed_bytes_est and total_bytes) else None
    # For SizeBased rotation, recompute the index count from the ACTUAL indexed
    # size (max_size is an on-disk primary threshold, so raw JSON ÷ max_size was
    # comparing different units).
    if indexed_bytes_est and "SizeBased" in rot_class and per_index_bytes:
        estimated = max(1, -(-indexed_bytes_est // per_index_bytes))  # ceil

    per_index_on_disk = per_index_bytes * (1 + replicas)
    rec_max_indices = 0
    if disk_total > 0 and per_index_on_disk > 0:
        rec_max_indices = int((disk_total * 0.8) // per_index_on_disk)

    return {
        "total_messages": total_messages,
        "mode": mode, "bulk_new_set": bulk_new_set,
        "index_pattern": pattern,
        "total_bytes": total_bytes,
        "index_set_id": idx_id,
        "index_set_title": idx_title,
        "rotation": _short(rot_class),
        "retention": _short(ret_class),
        "max_indices": max_indices,
        "estimated_indices": estimated,
        "sufficient": not insufficient,
        "warnings": warnings,
        # disk-aware sizing
        "os_disk_reachable": bool(disk),
        "os_disk_total_bytes": disk_total,
        "os_disk_avail_bytes": disk_avail,
        "os_disk_host": disk_host,
        "os_disk_paths": disk_paths,
        "per_index_bytes": per_index_bytes,
        "replicas": replicas,
        "recommended_max_indices": rec_max_indices,
        # what to set: enough for this import, but no more than 80%-disk allows
        "suggested_setting": (min(estimated, rec_max_indices) if rec_max_indices else estimated),
        "disk_fits": (rec_max_indices >= estimated) if rec_max_indices else None,
        # measured JSON→index sizing
        "bytes_per_doc": round(bytes_per_doc, 1),
        "measure_scope": measure_scope,
        "indexed_bytes_est": indexed_bytes_est,
        "json_to_index_ratio": round(json_to_index_ratio, 3) if json_to_index_ratio else None,
    }


def _os_probe_client(verify, timeout, os_cfg=None):
    """httpx client for a capacity probe; a certificate block (Data Node) wins."""
    import httpx as _httpx
    if os_cfg is not None:
        from glogarch.opensearch.tls import httpx_options
        return _httpx.AsyncClient(**httpx_options(os_cfg), timeout=timeout)
    return _httpx.AsyncClient(verify=verify, timeout=timeout)


async def _measure_bytes_per_doc(hosts, user, pw, verify, prefix, os_cfg=None):
    """Measure REAL indexed bytes-per-document (primary store size ÷ doc count) —
    the accurate proxy for OpenSearch on-disk size vs the raw archive JSON.

    Prefers the TARGET index set's own indices (most representative). If that set
    is empty (a fresh restore target — "currently has 0 indices"), falls back to
    the WHOLE cluster's existing data so the estimate is still measured, not a raw
    JSON guess. Returns (bytes_per_doc, scope) or None."""
    import httpx as _httpx
    auth = _httpx.BasicAuth(user, pw) if (user and os_cfg is None) else None
    # 1) the target index set's own indices (most representative)
    if prefix:
        for h in (hosts or []):
            try:
                async with _os_probe_client(verify, 10.0, os_cfg) as c:
                    r = await c.get(f"{h.rstrip('/')}/{prefix}*/_stats/store,docs",
                                    auth=auth, headers={"Accept": "application/json"})
                    if r.status_code == 200:
                        pri = ((r.json().get("_all") or {}).get("primaries") or {})
                        store = int((pri.get("store") or {}).get("size_in_bytes") or 0)
                        docs = int((pri.get("docs") or {}).get("count") or 0)
                        if store > 0 and docs > 0:
                            return store / docs, "index-set"
            except Exception as e:
                log.debug("Could not read index-set stats for the average document size", error=str(e))
    # 2) fallback: the DOMINANT log data across the cluster. Use _cat/indices and
    # EXCLUDE system/plugin indices (dot-prefixed, or top_queries/gl-events/…) —
    # those have few docs but large ones and badly skew a cluster-wide _all ratio.
    _SYS = ("top_queries", "gl-events", "gl-system-events", "gl_system_events")
    for h in (hosts or []):
        try:
            async with _os_probe_client(verify, 10.0, os_cfg) as c:
                r = await c.get(f"{h.rstrip('/')}/_cat/indices",
                                params={"h": "index,docs.count,pri.store.size", "bytes": "b",
                                        "format": "json"},
                                auth=auth, headers={"Accept": "application/json"})
                if r.status_code != 200:
                    continue
                store = docs = 0
                for row in r.json():
                    name = row.get("index", "")
                    if name.startswith(".") or any(name.startswith(s) for s in _SYS):
                        continue
                    dc = int(row.get("docs.count") or 0)
                    sz = int(row.get("pri.store.size") or 0)
                    if dc > 0:
                        docs += dc
                        store += sz
                if store > 0 and docs > 0:
                    return store / docs, "log-data"
        except Exception as e:
            log.debug("Could not read log-data stats for the average document size", error=str(e))
            continue
    return None


async def _query_os_data_disk(hosts, user, pw, verify, os_cfg=None):
    """Return (total_bytes, available_bytes, host, data_paths) of the OpenSearch
    DATA path across data nodes via _nodes/stats/fs, or None if unreachable. The
    host + data paths are returned so the UI can show WHICH disk was measured
    (avoids silently reading the wrong cluster)."""
    import httpx as _httpx
    auth = _httpx.BasicAuth(user, pw) if (user and os_cfg is None) else None
    for h in (hosts or []):
        try:
            async with _os_probe_client(verify, 8.0, os_cfg) as c:
                r = await c.get(f"{h.rstrip('/')}/_nodes/stats/fs", auth=auth,
                                headers={"Accept": "application/json"})
                if r.status_code != 200:
                    continue
                data = r.json()
                total = avail = 0
                paths = set()
                for _nid, n in (data.get("nodes") or {}).items():
                    fs = n.get("fs") or {}
                    fs_total = fs.get("total") or {}
                    total += int(fs_total.get("total_in_bytes") or 0)
                    avail += int(fs_total.get("available_in_bytes") or 0)
                    for d in (fs.get("data") or []):
                        p = d.get("path") or d.get("mount")
                        if p:
                            paths.add(p)
                if total > 0:
                    return total, avail, h, sorted(paths)
        except Exception as e:
            log.debug("Could not read disk usage for a Graylog node", error=str(e))
            continue
    return None


@router.post("/import/set-retention")
async def import_set_retention(request: Request):
    """One-click SOP action: raise the target index set's
    max_number_of_indices (Deletion retention) to the given value, so retention
    won't delete freshly-imported data. NEVER lowers below the current value."""
    from glogarch.import_.preflight import PreflightChecker
    from glogarch.utils.netguard import ssrf_block_reason
    from glogarch.utils.sanitize import sanitize
    import httpx as _httpx
    import json

    body = await request.json()
    settings = _settings(request)
    ic = settings.import_config
    idx_id = (body.get("index_set_id") or "").strip()
    new_max = int(body.get("max_number_of_indices") or 0)
    if not idx_id or new_max <= 0:
        return JSONResponse({"error": "index_set_id and max_number_of_indices required"}, status_code=400)
    url = (body.get("target_api_url") or "").strip() or (ic.target_api_url or "")
    reason = ssrf_block_reason(url) if url else "target_api_url required"
    if reason:
        return JSONResponse({"error": reason}, status_code=400)
    token, user, pw = target_credentials(body, ic, url)
    auth = _httpx.BasicAuth(token, "token") if token else _httpx.BasicAuth(user, pw)
    try:
        async with _httpx.AsyncClient(verify=verify_for_url(settings, url), timeout=20,
                headers={"X-Requested-By": "jt-glogarch", "Content-Type": "application/json"}) as c:
            r = await c.get(f"{url.rstrip('/')}/api/system/indices/index_sets/{idx_id}", auth=auth)
            if r.status_code != 200:
                return JSONResponse({"error": f"Cannot read index set: HTTP {r.status_code}"}, status_code=400)
            iset = r.json()
            ret = iset.get("retention_strategy", {}) or {}
            cur = int(ret.get("max_number_of_indices", 0))
            if new_max <= cur:
                return {"ok": True, "unchanged": True, "current": cur,
                        "message": f"max_number_of_indices already {cur} (>= {new_max})"}
            ret["max_number_of_indices"] = new_max
            iset["retention_strategy"] = ret
            r2 = await c.put(f"{url.rstrip('/')}/api/system/indices/index_sets/{idx_id}",
                             content=json.dumps(iset))
            if r2.status_code not in (200, 201):
                return JSONResponse({"error": f"Update failed: HTTP {r2.status_code}: {r2.text[:200]}"},
                                    status_code=400)
    except Exception as e:
        return JSONResponse({"error": sanitize(str(e))}, status_code=500)
    _audit(request, "index_set_retention_changed", f"idx={idx_id} max_indices {cur}->{new_max}")
    return {"ok": True, "previous": cur, "new": new_max}


@router.post("/import/{job_id}/pause")
async def pause_import(request: Request, job_id: str):
    """Pause a running import job."""
    from glogarch.import_.importer import get_import_control
    fc = get_import_control(job_id)
    if not fc:
        return JSONResponse({"error": "Import job not found or not running"}, status_code=404)
    fc.pause()
    _audit(request, "import_paused", f"job={job_id}")
    return {"status": "paused", "job_id": job_id}


@router.post("/import/{job_id}/resume")
async def resume_import(request: Request, job_id: str):
    """Resume a paused import job."""
    from glogarch.import_.importer import get_import_control
    fc = get_import_control(job_id)
    if not fc:
        return JSONResponse({"error": "Import job not found or not running"}, status_code=404)
    fc.resume()
    _audit(request, "import_resumed", f"job={job_id}")
    return {"status": "resumed", "job_id": job_id}


@router.post("/import/{job_id}/rate")
async def set_import_rate(request: Request, job_id: str):
    """Adjust import speed in real-time."""
    body = await request.json()
    from glogarch.import_.importer import get_import_control
    fc = get_import_control(job_id)
    if not fc:
        return JSONResponse({"error": "Import job not found or not running"}, status_code=404)
    rate_ms = int(body.get("rate_ms", fc.rate_ms))
    batch_size = int(body.get("batch_size", fc.batch_size)) if body.get("batch_size") else None
    fc.set_rate(rate_ms, batch_size)
    _audit(request, "import_rate_changed", f"job={job_id} rate_ms={rate_ms} batch={batch_size}")
    return {"status": "ok", "rate_ms": fc.rate_ms, "batch_size": fc.batch_size}


@router.get("/import/{job_id}/status")
async def get_import_status(request: Request, job_id: str):
    """Get detailed import status including flow control and journal info."""
    from glogarch.import_.importer import get_import_control
    fc = get_import_control(job_id)
    if not fc:
        return JSONResponse({"error": "Import job not found or not running"}, status_code=404)
    js = fc.journal_status
    return {
        "paused": fc.paused,
        "cancelled": fc.cancelled,
        "rate_ms": fc.rate_ms,
        "effective_delay_ms": fc.get_effective_delay(),
        "batch_size": fc.batch_size,
        "auto_rate": fc.auto_rate,
        "journal_action": fc.journal_action,
        "heap_percent": js.heap_percent if js else None,
        "buffer_output_pct": js.buffer_output_pct if js else None,
        "buffer_process_pct": js.buffer_process_pct if js else None,
        "mem_available_mb": round(fc.mem_available_mb) if fc.mem_available_mb is not None else None,
        # Bulk (OpenSearch-direct) mode: the target-side signal is OpenSearch's
        # JVM heap, not Graylog's journal/buffers.
        "os_heap_percent": (round(fc.os_heap_percent, 1)
                            if getattr(fc, "os_heap_percent", None) is not None else None),
        "batch_adapted": bool(getattr(fc, "batch_adapted", False)),
        "elapsed_sec": round(max(0.0, _t.time() - getattr(fc, "started_at", _t.time()))),
        "journal": {
            "uncommitted": js.uncommitted if js else None,
            "size_bytes": js.size_bytes if js else None,
            "disk_free_bytes": js.disk_free_bytes if js else None,
            "available": js.available if js else False,
            "error": js.error if js else "",
            "heap_percent": js.heap_percent if js else None,
        } if js else None,
    }


# --- Cleanup ---

@router.post("/cleanup")
def trigger_cleanup(request: Request, days: int | None = None, dry_run: bool = False):
    settings = _settings(request)
    db = _db(request)
    cleaner = Cleaner(settings.retention, settings.export, db, settings.op_audit)
    result = cleaner.cleanup(retention_days=days, dry_run=dry_run)
    # Deleting ONE archive is audited; deleting hundreds by retention was not.
    # A destructive bulk operation with no record of who ran it is the gap an
    # audit trail exists to close.
    _audit(request, "cleanup_run",
           f"dry_run={dry_run} days={days if days is not None else 'default'} "
           f"deleted={result.files_deleted} freed_bytes={result.bytes_freed}")
    return {
        "files_deleted": result.files_deleted,
        "bytes_freed": result.bytes_freed,
        "errors": result.errors,
    }


# --- Verify ---

@router.post("/verify")
def trigger_verify(request: Request, server: str | None = None):
    settings = _settings(request)
    db = _db(request)
    verifier = Verifier(settings.export, db, integrity=settings.integrity)
    result = verifier.verify_all(server=server)
    _audit(request, "verify_run", result.audit_text(server))
    return {
        "total_checked": result.total_checked,
        "valid": result.valid,
        "corrupted": result.corrupted,
        "tampered": result.tampered,
        "missing_files": result.missing_files,
        "orphan_files": result.orphan_files,
    }


# --- Jobs ---

@router.get("/jobs")
def list_jobs(request: Request, limit: int = 50):
    db = _db(request)
    jobs = db.list_jobs(limit=limit)
    return {"items": [_job_to_dict(j) for j in jobs]}


@router.get("/jobs/{job_id}")
def get_job(request: Request, job_id: str):
    db = _db(request)

    # In-memory progress is the right answer ONLY while the job is still
    # actively producing events. Once it has finished (phase=done/error or
    # pct>=100), we MUST read from the DB so the caller sees the real
    # error_message column (which carries informational notices like the
    # bulk-mode "where to find your data" hint, not just errors). The old
    # behaviour returned `last.get("error")` — null on success — which
    # silently swallowed the where_msg notice.
    if job_id in _job_progress:
        events = _job_progress[job_id]
        if events:
            last = events[-1]
            # "cancelled" is terminal and carries no pct. Without it here the
            # job endpoint kept serving the in-memory "running" view for a run
            # the exporter had already written as CANCELLED to the DB.
            is_done = last.get("phase") in ("error", "done", "cancelled") or last.get("pct", 0) >= 100
            if is_done:
                db_job = db.get_job(job_id)
                if db_job:
                    return _job_to_dict(db_job)
                # DB row not yet flushed → fall through to in-memory
            # Look up real job_type from DB if possible — in-memory progress
            # events don't carry it, so the old code hardcoded "export"
            # which mislabelled imports in the UI.
            db_job = db.get_job(job_id)
            jt = db_job.job_type.value if db_job else "export"
            return {
                "id": job_id,
                "job_type": jt,
                "status": "completed" if (is_done and last.get("phase") != "error") else ("failed" if last.get("phase") == "error" else "running"),
                "progress_pct": last.get("pct", 0),
                "messages_done": last.get("messages_done", 0),
                "messages_total": last.get("messages_total"),
                "error_message": last.get("error"),
                "started_at": (db_job.started_at.isoformat() if db_job and db_job.started_at else None),
                "completed_at": None,
            }
        # Job started but no progress yet — still running
        return {"id": job_id, "job_type": "export", "status": "running", "progress_pct": 0, "messages_done": 0, "messages_total": None, "error_message": None, "started_at": None, "completed_at": None}

    # Fallback to DB
    job = db.get_job(job_id)
    if not job:
        return JSONResponse({"error": "Job not found"}, status_code=404)
    return _job_to_dict(job)


@router.post("/jobs/{job_id}/cancel")
def cancel_job(request: Request, job_id: str):
    """Cancel a running job."""
    # Refuse BEFORE touching any flag when the job has already ended. Every
    # administrator's Task Log used to be a snapshot of the moment they opened it,
    # so a job that had finished (or been cancelled by someone else) could still
    # show a Cancel button on another admin's screen — and that click set the
    # cancel flags and was audited as a cancellation regardless. 409 carries the
    # real status so the page can say so instead of pretending it cancelled.
    db = _db(request)
    job = db.get_job(job_id)
    if job and job.status.value not in ("running", "pending"):
        return JSONResponse({"error": "Job is not running", "status": job.status.value},
                            status_code=409)
    if job is None:
        # A run that never got a DB row (e.g. one refused by the export lock)
        # lives only in memory; if its last event ended it, it is just as
        # finished as a DB row saying so.
        events = _job_progress.get(job_id) or []
        last_phase = events[-1].get("phase") if events else None
        ended = {"error": "failed", "done": "completed", "cancelled": "cancelled"}.get(last_phase)
        if ended:
            return JSONResponse({"error": "Job is not running", "status": ended}, status_code=409)
        if job_id not in _job_progress:
            try:
                from glogarch.import_.importer import get_import_control
                from glogarch.export.exporter import get_export_control
                known = bool(get_import_control(job_id) or get_export_control(job_id))
            except Exception as e:
                log.debug("Live job registries unavailable while resolving a cancel", error=str(e))
                known = False
            if not known:
                return JSONResponse({"error": "Job not found"}, status_code=404)

    # Set cancellation flag for background task (works for both in-memory and DB jobs)
    _cancel_flags[job_id] = True

    # Active import jobs use ImportFlowControl.cancelled (NOT _cancel_flags)
    # for their cancel checkpoint — the bulk loop reads fc.cancelled between
    # batches. Trigger it here so cancel actually stops bulk imports mid-flight.
    try:
        from glogarch.import_.importer import get_import_control
        ifc = get_import_control(job_id)
        if ifc:
            ifc.cancel()
    except Exception as e:
        log.warning("Bulk cancel trigger failed — API claims cancelled but import may keep running", error=str(e))

    # Exports: cancellation used to work ONLY via the progress_callback raising,
    # which the Web UI supplies but the SCHEDULER does not. Cancelling a
    # SCHEDULED export therefore marked the job "cancelled" while the coroutine
    # kept running and held the per-server lock — every nightly run afterwards
    # logged "Previous export still holds lock, skipping this scheduled run" and
    # a customer's archiving silently stopped for ~4 weeks until a restart.
    # Signal the exporter directly; its own _cancelled checkpoints then unwind
    # it and the `finally` releases the lock.
    try:
        from glogarch.export.exporter import get_export_control
        exp = get_export_control(job_id)
        if exp:
            exp.cancel()
            log.info("Export cancel signalled to the running exporter", job=job_id)
    except Exception as e:
        log.warning("Export cancel trigger failed — the run may keep holding "
                    "the per-server lock", job=job_id, error=str(e))

    from glogarch.utils import jobctl         # off-site copies and restore drills
    jobctl.cancel(job_id)

    # Check in-memory jobs first (Web UI triggered)
    if job_id in _job_progress:
        # An informational event, NOT a synthetic error at 100%: the exporter
        # is still unwinding and will publish the real final state itself.
        _job_progress.setdefault(job_id, []).append(
            {"phase": "cancelling", "detail": "Cancelling — finishing the current batch"}
        )
        _audit(request, "job_cancelled", f"job={job_id}")
        return {"status": "cancelled", "id": job_id}

    # Fallback to DB jobs (an ended or unknown job was already refused above)
    if not job:
        # known only to a live registry — the signals above did the cancelling
        _audit(request, "job_cancelled", f"job={job_id}")
        return {"status": "cancelled", "id": job_id}
    db.update_job(job_id, status=JobStatus.CANCELLED, completed_at=datetime.utcnow())
    _audit(request, "job_cancelled", f"job={job_id}")
    return {"status": "cancelled", "id": job_id}


@router.get("/jobs/{job_id}/stream")
async def job_stream(request: Request, job_id: str):
    """SSE endpoint for real-time job progress.

    A backpressure pause (target Graylog output buffer full / journal climbing)
    can legitimately stall message progress for many minutes while the importer
    waits for the buffer to drain — during that window NO new progress event is
    appended. The old code declared a fake ``SSE timeout`` after 10 min of that,
    surfacing a *running* import as a red error. Instead we now emit a periodic
    heartbeat so the stream never idles into a false failure, and only END the
    stream with the job's REAL status (from the in-memory final event, or the DB
    once the job has left memory) — never a synthetic error.
    """
    async def event_generator():
        import json as _json
        last_idx = 0
        idle = 0.0
        HEARTBEAT = 10.0  # keepalive cadence while progress is stalled (paused)
        while True:
            if await request.is_disconnected():
                return
            events = _job_progress.get(job_id, [])
            new = False
            while last_idx < len(events):
                evt = events[last_idx]
                last_idx += 1
                new = True
                yield {"event": "progress", "data": _json.dumps(evt)}
                # "cancelled" is terminal too — and carries NO pct, so the
                # client keeps the bar where the work stopped.
                if evt.get("pct", 0) >= 100 or evt.get("phase") in ("error", "done", "cancelled"):
                    yield {"event": "done", "data": _json.dumps(evt)}
                    return
            if new:
                idle = 0.0
                continue
            await asyncio.sleep(0.5)
            idle += 0.5
            if idle >= HEARTBEAT:
                idle = 0.0
                # If the job has left the in-memory buffer, the run is over — emit
                # the DB's terminal status and stop. Otherwise it's still running
                # (possibly paused on backpressure): send a heartbeat and wait.
                if job_id not in _job_progress:
                    try:
                        job = _db(request).get_job(job_id)
                    except Exception:
                        job = None
                    if job and job.status.value in ("completed", "failed", "cancelled"):
                        term = {"phase": job.status.value}
                        if job.status.value != "cancelled":
                            term["pct"] = 100
                        yield {"event": "done", "data": _json.dumps(term)}
                        return
                yield {"event": "heartbeat", "data": _json.dumps({"phase": "heartbeat"})}

    return EventSourceResponse(event_generator())


# --- Schedules ---

@router.get("/schedules")
def list_schedules(request: Request):
    db = _db(request)
    schedules = db.list_schedules()
    # Map schedule name -> the started_at of its currently-running export, so
    # the row can show "running (since …)" instead of a cron-computed next-run
    # that will not actually fire while a previous run is still going. A large
    # first-time backlog export can run for WEEKS (backpressure-throttled): the
    # daily fire is skipped, last_run stays stale, and next_run alone reads as
    # "the schedule is broken" when it is simply still working.
    running = {}
    try:
        for j in db.list_running_jobs():
            src = j.source or ""
            if src.startswith("scheduled:") and src.count(":") >= 2:
                sched_name = src.split(":", 2)[2]
                # keep the earliest start if somehow more than one
                if sched_name not in running and j.started_at:
                    running[sched_name] = j.started_at.isoformat()
    except Exception as e:
        log.warning("Could not read running jobs for schedule list", error=str(e))
    return {"items": [_schedule_to_dict(s, running_since=running.get(s.name))
                      for s in schedules]}


@router.post("/schedules")
async def save_schedule(request: Request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"error": "Invalid JSON"}, status_code=400)
    if not body.get("name") or not body.get("cron_expr"):
        return JSONResponse({"error": "name and cron_expr are required"}, status_code=400)
    db = _db(request)
    from glogarch.core.models import ScheduleRecord
    import json as _json
    # An EDIT arrives with the fields the form shows — but the form has no
    # "enabled" switch and never saved the server it offers. The old handler
    # defaulted `enabled` to True, so editing a schedule another admin had
    # disabled for maintenance silently switched it back on, and it dropped
    # `server`, so every UI-created export schedule ran against the default
    # server. Merge onto the stored record: what the form does not send, it keeps.
    job_type = body.get("job_type", "export")
    existing = next((s for s in db.list_schedules() if s.name == body["name"]), None)
    old_cfg = {}
    if existing and existing.config_json and existing.job_type == job_type:
        try:
            old_cfg = _json.loads(existing.config_json) or {}
        except Exception as e:
            log.warning("Stored schedule config unreadable — saving only the submitted fields",
                        name=body["name"], error=str(e))
    config_data = {}
    if job_type == "export":
        server = (body.get("server") or "").strip()
        if server and not _settings(request).has_server(server):
            return JSONResponse({"error": f"Unknown Graylog server '{server}'"}, status_code=400)
        config_data = dict(old_cfg)
        config_data.update({
            "mode": body.get("mode", "api"),
            "days": body.get("days", 180),
            "index_set": body.get("index_set", ""),
            "streams": body.get("streams", []),
            "auto_resume": True,
        })
        if server:
            config_data["server"] = server
        elif body.get("server_default") is True:
            # set back to the default server (an empty "server" alone means "unchanged")
            config_data.pop("server", None)
        if body.get("keep_indices"):
            config_data["keep_indices"] = int(body["keep_indices"])
        else:
            config_data.pop("keep_indices", None)
    elif job_type == "cleanup":
        config_data = {
            "retention_days": body.get("retention_days", _settings(request).retention.retention_days),
            # Set here by the operator under a version that honours it: the
            # startup reconciliation must leave it alone (it used to reset it
            # on every restart).
            "retention_set_in_ui": True,
        }
    elif job_type == "report_cleanup":
        config_data = {"days": int(body.get("days", 720) or 720)}
    enabled = body["enabled"] if "enabled" in body else (existing.enabled if existing else True)
    sched = ScheduleRecord(
        name=body["name"],
        job_type=job_type,
        cron_expr=body["cron_expr"],
        config_json=_json.dumps(config_data) if config_data else None,
        enabled=enabled,
    )
    db.save_schedule(sched)
    _apply_to_runtime(request, sched)
    _audit(request, "schedule_saved", f"name={sched.name} cron={sched.cron_expr}")
    return {"status": "saved", "name": sched.name}


@router.post("/schedules/{name}/toggle")
async def toggle_schedule(request: Request, name: str):
    """Enable or disable a schedule."""
    body = await request.json()
    enabled = body.get("enabled", True)
    db = _db(request)
    schedules = db.list_schedules()
    found = [s for s in schedules if s.name == name]
    if not found:
        return JSONResponse({"error": "Schedule not found"}, status_code=404)
    s = found[0]
    s.enabled = enabled
    db.save_schedule(s)
    _apply_to_runtime(request, s)

    # For auto-* schedules, also update config.yaml
    if name.startswith("auto-"):
        from glogarch.core.config_writer import update_config
        config_path = _config_path(request)
        if config_path.exists():
            try:
                def _mut(cfg):
                    sch = cfg.setdefault("schedule", {})
                    if name == "auto-export":
                        sch["export_cron"] = s.cron_expr if enabled else None
                    elif name == "auto-cleanup":
                        sch["cleanup_cron"] = s.cron_expr if enabled else None
                update_config(config_path, _mut)
            except Exception as e:
                log.warning("config.yaml cron write failed — schedule toggle will revert on restart", error=str(e))

    _audit(request, "schedule_toggled", f"{name} enabled={enabled}")
    return {"status": "ok", "name": name, "enabled": enabled}


@router.post("/schedules/{name}/run")
async def run_schedule_now(request: Request, name: str, background_tasks: BackgroundTasks):
    """Immediately run a schedule's export using its saved config."""
    import json as _json
    from datetime import timedelta

    db = _db(request)
    settings = _settings(request)
    schedules = db.list_schedules()
    found = [s for s in schedules if s.name == name]
    if not found:
        return JSONResponse({"error": "Schedule not found"}, status_code=404)
    sched = found[0]
    if sched.job_type not in ("export", "cleanup", "verify"):
        return JSONResponse({"error": "This schedule type cannot be run manually"}, status_code=400)

    # Cleanup / verify run in the BACKGROUND, through the scheduler's own handlers.
    # They used to run inside this async handler, on the event loop every page,
    # API call, SSE stream and the audit syslog listener share — a multi-hour
    # verify made the whole service unresponsive for every administrator. The
    # cleanup path also ignored the schedule's own retention_days and applied
    # config.yaml's, so "Run now" could delete archives that the schedule — shown
    # as keeping them longer — was keeping. The scheduler's handlers honour the
    # schedule, share its "already running" guard, write the job row and last_run.
    if sched.job_type in ("cleanup", "verify"):
        arch = getattr(request.app.state, "scheduler", None)
        if arch is None:
            return JSONResponse({"error": "Scheduler is not running"}, status_code=503)
        kind = sched.job_type
        if arch._running_jobs.get(kind):
            return JSONResponse({"error": f"A {kind} run is already in progress.",
                                 "code": f"{kind}_already_running"}, status_code=409)
        handler = arch._run_cleanup if kind == "cleanup" else arch._run_verify
        asyncio.get_event_loop().run_in_executor(
            None, lambda: handler(name, source=f"manual:{kind}:{name}"))
        _audit(request, "schedule_run_now", f"{name} {kind} started")
        return {"status": "started", "job_type": kind}

    cfg = {}
    if sched.config_json:
        try:
            cfg = _json.loads(sched.config_json)
        except Exception as e:
            log.warning("Corrupt schedule config ignored — run-now export uses DEFAULTS", error=str(e))

    export_mode = cfg.get("mode", settings.export_mode)
    export_days = cfg.get("days", settings.schedule.export_days)
    server_config = settings.get_server(cfg.get("server"))
    stream_ids = cfg.get("streams") or None
    index_set = cfg.get("index_set") or None
    keep_indices = cfg.get("keep_indices") or None

    time_to = datetime.utcnow()
    time_from = time_to - timedelta(days=export_days)

    if cfg.get("server") and not settings.has_server(cfg.get("server")):
        log.error("Schedule's Graylog server is not configured — Run Now uses the default "
                  "server instead", schedule=name, server=cfg.get("server"),
                  default=server_config.name)
    # The same refusal /api/export already makes. Without it, Run Now while an
    # export of this server was still running (or still unwinding from a cancel)
    # answered "started", failed on the lock inside the thread, left NO job row,
    # and still advanced the schedule's last_run.
    from glogarch.export.exporter import is_export_running
    from glogarch.opensearch.exporter import is_os_export_running
    _use_os = export_mode == "opensearch" and settings.get_opensearch(cfg.get("server")).hosts
    if (is_os_export_running(server_config.name) if _use_os
            else is_export_running(server_config.name)):
        return JSONResponse(
            {"error": f"An export is already running for '{server_config.name}'. "
                      f"Wait for it to finish, or cancel it from Job History first.",
             "code": "export_already_running"}, status_code=409)

    job_id = str(uuid.uuid4())
    _job_progress[job_id] = []

    def _cb(info):
        if _cancel_flags.get(job_id):
            raise RuntimeError("Job cancelled by user")
        info["job_id"] = job_id
        events = _job_progress.setdefault(job_id, [])
        if len(events) > 100:
            _job_progress[job_id] = events[-50:]
        events.append(info)

    os_config = settings.get_opensearch(cfg.get("server"))
    if export_mode == "opensearch" and os_config.hosts and os_config.datanode:
        from glogarch.graylog.datanode import ensure_working
        from glogarch.utils.sanitize import sanitize as _san
        os_config, _dn_problem = await ensure_working(settings, server_config.name)
        if _dn_problem:
            return JSONResponse(
                {"error": f"Data Node OpenSearch is not usable: {_san(_dn_problem)}",
                 "code": "datanode_unusable"}, status_code=400)
    if export_mode == "opensearch" and os_config.hosts:
        from glogarch.opensearch.exporter import OpenSearchExporter
        os_exporter = OpenSearchExporter(
            server_config, os_config, settings.export,
            settings.rate_limit, db, integrity=settings.integrity,
        )
        # OpenSearch mode: do NOT use resume point to skip indices.
        # Rely on per-chunk dedup instead, to avoid missing gaps.

        def _run_in_thread():
            started = False
            try:
                result = asyncio.run(os_exporter.export(
                    time_from=time_from, time_to=time_to,
                    index_set_ids=normalize_index_set_ids(index_set, settings.export.index_sets),
                    progress_callback=_cb, source=f"manual:opensearch:{name}",
                    job_id=job_id, keep_indices=int(keep_indices) if keep_indices else None,
                ))
                started = True
                _publish_export_end(job_id, result)
            except Exception as e:
                started = db.get_job(job_id) is not None   # the exporter made its row
                _job_progress.setdefault(job_id, []).append(
                    {"phase": "error", "error": str(e), "pct": 100}
                )
                _record_unstarted_job(db, job_id, f"manual:opensearch:{name}", e)
            finally:
                if started:
                    try:
                        db.update_schedule_last_run(name)
                    except Exception as e:
                        log.warning("Schedule last_run write failed — schedule state now wrong in UI", error=str(e))
    else:
        exporter = Exporter(server_config, settings.export, settings.rate_limit, db, integrity=settings.integrity)
        # same plan as the scheduled run: resume point + holes earlier runs left
        time_from, refill, _rp = exporter.plan_scheduled_run(time_from, time_to, stream_ids)

        def _run_in_thread():
            started = False
            try:
                result = asyncio.run(exporter.export(
                    time_from=time_from, time_to=time_to,
                    streams=stream_ids, progress_callback=_cb, source=f"manual:api:{name}",
                    job_id=job_id, refill_windows=refill or None,
                ))
                started = True
                _publish_export_end(job_id, result)
            except Exception as e:
                started = db.get_job(job_id) is not None   # the exporter made its row
                _job_progress.setdefault(job_id, []).append(
                    {"phase": "error", "error": str(e), "pct": 100}
                )
                _record_unstarted_job(db, job_id, f"manual:api:{name}", e)
            finally:
                if started:
                    try:
                        db.update_schedule_last_run(name)
                    except Exception as e:
                        log.warning("Schedule last_run write failed — schedule state now wrong in UI", error=str(e))

    asyncio.get_event_loop().run_in_executor(None, _run_in_thread)
    _audit(request, "schedule_run_now", f"{name} mode={export_mode} job={job_id}")
    return {"job_id": job_id, "status": "started", "mode": export_mode}


@router.delete("/schedules/{name}")
def delete_schedule(request: Request, name: str):
    db = _db(request)
    db.delete_schedule(name)
    arch_sched = getattr(request.app.state, "scheduler", None)
    if arch_sched is not None:
        try:
            arch_sched.remove_schedule(name)
        except Exception as e:
            log.warning("Failed to remove schedule from runtime",
                        name=name, error=str(e))
    _audit(request, "schedule_deleted", f"name={name}")
    return {"status": "deleted", "name": name}


# --- Status ---

@router.get("/health")
def get_health(request: Request):
    """Lightweight liveness/readiness probe for monitoring tools.

    Returns 200 + JSON when DB is reachable, archive disk is writable, and
    free space is above the configured min. Returns 503 otherwise. Designed
    to be polled by external healthchecks (Prometheus blackbox, k8s probes,
    Uptime Kuma, etc.).
    """
    import shutil as _sh
    from pathlib import Path as _P
    settings = _settings(request)
    db = _db(request)
    issues: list[str] = []

    # DB ping
    try:
        db.conn.execute("SELECT 1").fetchone()
        db_ok = True
    except Exception as e:
        db_ok = False
        issues.append(f"db: {e}")

    # Disk free
    disk_free_mb = 0
    disk_ok = True
    try:
        base = _P(settings.export.base_path)
        if base.exists():
            disk_free_mb = _sh.disk_usage(str(base)).free // (1024 * 1024)
            min_mb = settings.export.min_disk_space_mb or 0
            if disk_free_mb < min_mb:
                disk_ok = False
                issues.append(f"disk: free={disk_free_mb}MB < min={min_mb}MB")
        else:
            disk_ok = False
            issues.append(f"disk: archive path not found: {base}")
    except Exception as e:
        disk_ok = False
        issues.append(f"disk: {e}")

    # Scheduler (best-effort — may not be present in pure-CLI deployments)
    sched_ok = True
    schedules_registered = None
    try:
        sched = getattr(request.app.state, "scheduler", None)
        if sched and hasattr(sched, "running") and not sched.running:
            sched_ok = False
            issues.append("scheduler: not running")
        elif sched is not None:
            # "Running" only means the APScheduler loop is alive — it says nothing
            # about whether the SCHEDULES are registered. An enabled schedule that
            # never got registered silently never fires: the Schedules page still
            # computes a plausible "next run" from the cron expression, so the UI
            # looks correct while archiving has quietly stopped (a customer's
            # export sat un-run for ~6 weeks this way). An upgrade must never stop
            # scheduled archiving, so surface the mismatch here where upgrade.sh
            # and monitoring can see it.
            try:
                enabled = {s.name for s in _db(request).list_schedules() if s.enabled}
                registered = {j.id for j in sched.scheduler.get_jobs()}
                missing = sorted(enabled - registered)
                schedules_registered = f"{len(enabled - set(missing))}/{len(enabled)}"
                if missing:
                    sched_ok = False
                    issues.append(
                        "scheduler: enabled schedule(s) not registered — they will "
                        f"never run: {', '.join(missing[:5])}")
            except Exception as e:
                issues.append(f"scheduler: could not verify registration ({e})")
    except Exception as e:
        log.warning("Health check could not inspect the scheduler", error=str(e))

    # Named, but not "unhealthy": archiving does not depend on it
    audit_error = getattr(getattr(request.app.state, "audit_listener", None), "bind_error", "")
    if audit_error:
        issues.append(f"audit: not listening on UDP {settings.op_audit.listen_port}: {audit_error}")

    healthy = db_ok and disk_ok and sched_ok

    try:
        from glogarch import __version__  # type: ignore
    except Exception:
        __version__ = "unknown"  # type: ignore[assignment]

    body = {
        "status": "healthy" if healthy else "unhealthy",
        "version": __version__,
        "checks": {
            "db": db_ok,
            "disk": disk_ok,
            "scheduler": sched_ok,
        },
        # "<registered>/<enabled>" — lets an upgrade or a monitor assert that
        # scheduled archiving survived, not merely that the scheduler is alive.
        "schedules_registered": schedules_registered,
        "disk_free_mb": disk_free_mb,
        "issues": issues,
    }
    return JSONResponse(body, status_code=200 if healthy else 503)


@router.get("/status")
def get_status(request: Request):
    settings = _settings(request)
    db = _db(request)
    storage = ArchiveStorage(settings.export)

    stats = db.get_archive_stats()
    storage_stats = storage.get_storage_stats()

    # Projected remaining archive retention: compressed footprint per month of
    # LOG (from the archived days) × free disk → months of headroom left.
    from glogarch.core.retention_estimate import archive_retention
    avail_bytes = int((storage_stats.get("available_mb") or 0) * 1024 * 1024)
    archive_days = db.get_archive_day_coverage()
    retention_estimate = archive_retention(db, avail_bytes, stats, archive_days["days"])

    # Sparkline data: daily aggregates for last 30 days
    sparkline = _get_sparkline_data(db)
    try:
        db.record_disk_sample(storage_stats.get("available_mb") or 0)
    except Exception as e:                  # a trend point is not worth failing the dashboard for
        log.warning("Disk sample not stored", error=str(e))
    try:
        trends = db.dashboard_trends()
    except Exception as e:
        log.warning("Dashboard trends unavailable", error=str(e))
        trends = {}

    return {
        "archive_stats": stats,
        "storage_stats": storage_stats,
        "retention_estimate": retention_estimate,
        "archive_days": archive_days,
        "health": db.dashboard_health(),
        "disk_alert_months": settings.retention.disk_alert_months,
        "sparkline": sparkline,
        "trends": trends,
        "servers": [
            {"name": s.name, "url": s.url}
            for s in settings.servers
        ],
        "retention_days": settings.retention.retention_days,
        "export_path": settings.export.base_path,
    }


# Graylog index ranges per server for the dashboard's deletion estimate: read-only, cached
# 10 minutes (the dashboard reloads often; ranges move once per rotation).
_HORIZON_CACHE: dict[str, tuple[float, list, list]] = {}
_HORIZON_TTL = 600


async def _graylog_index_ranges(settings, srv) -> tuple[list, list]:
    import time as _time
    hit = _HORIZON_CACHE.get(srv.name)
    if hit and _time.monotonic() - hit[0] < _HORIZON_TTL:
        return hit[1], hit[2]
    from glogarch.graylog.client import GraylogClient
    from glogarch.ratelimit.limiter import RateLimiter
    async with GraylogClient(srv, RateLimiter(settings.rate_limit)) as client:
        sets = (await client.get("/api/system/indices/index_sets", params={"stats": "false"})).get("index_sets") or []
        ranges = (await client.get("/api/system/indices/ranges")).get("ranges") or []
    _HORIZON_CACHE[srv.name] = (_time.monotonic(), sets, ranges)
    return sets, ranges


@router.get("/archive-alerts")
async def get_archive_alerts(request: Request):
    """Dashboard warnings: archiving blocked by the archive disk (the exporters' own start
    rule), nobody receiving alerts, and when Graylog starts deleting logs that were never
    archived. Reads Graylog only (index sets + ranges); every part is advisory."""
    import asyncio as _asyncio
    from glogarch.core import archive_alerts as AA
    from glogarch.core.retention_estimate import archive_retention
    from glogarch.graylog.maintenance import is_graylog_internal_prefix
    settings = _settings(request)
    db = _db(request)

    def _local():
        storage_stats = ArchiveStorage(settings.export).get_storage_stats()
        free_mb = float(storage_stats.get("available_mb") or 0)
        est = archive_retention(db, int(free_mb * 1024 * 1024))
        latest = {s.name: db.latest_archived_to(s.name) for s in settings.servers}
        return free_mb, est, latest

    free_mb, est, latest = await _asyncio.to_thread(_local)
    min_mb = float(settings.export.min_disk_space_mb or 0)
    alert_m = float(settings.retention.disk_alert_months or 0)
    blocked = AA.disk_blocked(free_mb, min_mb)
    low = bool(est.get("available")) and alert_m > 0 and est.get("remaining_months", 99) < alert_m

    now = datetime.utcnow()
    horizons = []
    for srv in settings.servers:
        if not latest.get(srv.name):
            continue
        try:
            sets, ranges = await _graylog_index_ranges(settings, srv)
        except Exception as e:
            log.warning("Graylog index ranges unavailable - no deletion estimate on the dashboard",
                        server=srv.name, error=str(e) or type(e).__name__)
            continue
        h = AA.deletion_horizon(AA.log_index_sets(sets, is_graylog_internal_prefix), ranges,
                                latest[srv.name], now)
        if h:
            h["server"] = srv.name
            horizons.append(h)

    rcv = AA.receivers(settings.notify)
    return {
        "disk": {"blocked": blocked, "low": low, "free_mb": round(free_mb, 1), "min_mb": min_mb,
                 "remaining_months": est.get("remaining_months") if est.get("available") else None},
        "receivers": rcv,
        "unheard": (blocked or low or bool(horizons)) and not rcv["anyone"],
        "horizons": sorted(horizons, key=lambda h: h["days_left"]),
    }


@router.get("/sizing")
def get_sizing(request: Request):
    """Hardware sizing advice for THIS box, computed from real readings:
    /proc/meminfo, CPU count, and the co-located Graylog/OpenSearch JVM -Xmx
    found by scanning /proc. Sized against the archive corpus (big corpora mean
    big imports, the peak-memory event)."""
    from glogarch.core.sizing import recommend_spec
    from glogarch.core.retention_estimate import archive_retention
    db = _db(request)
    settings = _settings(request)
    stats = {}
    try:
        stats = db.get_archive_stats() or {}
    except Exception as e:
        log.warning("Archive statistics unavailable - dashboard totals will read zero", error=str(e))
    archive_count = int(stats.get("total") or 0)

    # Feed the MEASURED archive growth rate + configured retention in, so the
    # advice covers disk (the archive host's real capacity driver), not just RAM.
    bytes_per_month = None
    free_bytes = used_bytes = None
    try:
        sstats = ArchiveStorage(settings.export).get_storage_stats()
        free_bytes = int((sstats.get("available_mb") or 0) * 1024 * 1024)
        used_bytes = int(stats.get("total_bytes") or 0)
        est = archive_retention(db, free_bytes, stats)
        if est.get("available"):
            bytes_per_month = est.get("bytes_per_month")
    except Exception as e:
        log.debug("Retention estimate could not be computed", error=str(e))

    return recommend_spec(
        archive_count=archive_count,
        archive_bytes_per_month=bytes_per_month,
        retention_days=getattr(settings.retention, "retention_days", None),
        archive_free_bytes=free_bytes,
        archive_used_bytes=used_bytes,
    )


def _get_sparkline_data(db: ArchiveDB) -> dict:
    """Get daily aggregates for sparkline charts (last 30 days)."""
    from datetime import timedelta
    cutoff = datetime.utcnow() - timedelta(days=30)
    cutoff_str = cutoff.strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = db.conn.execute(
        """SELECT date(created_at) as day,
                  COUNT(*) as count,
                  COALESCE(SUM(message_count), 0) as messages,
                  COALESCE(SUM(file_size_bytes), 0) as bytes,
                  COALESCE(SUM(original_size_bytes), 0) as original_bytes
           FROM archives
           WHERE status = 'completed' AND created_at >= ?
           GROUP BY date(created_at)
           ORDER BY day""",
        (cutoff_str,),
    ).fetchall()
    return {
        "archives": [{"day": r[0], "count": r[1]} for r in rows],
        "messages": [{"day": r[0], "count": r[2]} for r in rows],
        "original_bytes": [{"day": r[0], "count": r[4]} for r in rows],
        "bytes": [{"day": r[0], "count": r[3]} for r in rows],
    }


@router.get("/servers")
async def list_servers(request: Request):
    """List servers with connectivity status, including Data Node detection."""
    settings = _settings(request)
    from glogarch.graylog.client import GraylogClient
    from glogarch.ratelimit.limiter import RateLimiter
    import asyncio as _asyncio

    import httpx as _httpx

    async def _probe(srv):
        rl = RateLimiter(settings.rate_limit)
        async with GraylogClient(srv, rl) as client:
            info = await client.check_connectivity()
            info["name"] = srv.name
            info["url"] = srv.url
            info["has_datanode"] = False
            # jt-glogarch holds a Data Node client certificate for this server
            # (beta): OpenSearch Direct export and Bulk import work through it.
            info["datanode_access"] = bool(srv.opensearch is not None and srv.opensearch.datanode
                                           and srv.opensearch.hosts)
            # Detect Data Node via a DIRECT, single-shot call (5s, NO retry).
            # On Graylog without data nodes /api/datanodes returns 404 — routing
            # it through client.get() would trip the retry decorator's 2+4+8s
            # backoff (~14s) and stall the dashboard's Servers table. Skip the
            # probe entirely if the server is unreachable.
            if info.get("connected"):
                try:
                    if srv.auth_token:
                        auth = _httpx.BasicAuth(srv.auth_token, "token")
                    else:
                        auth = _httpx.BasicAuth(srv.username or "", srv.password or "")
                    # `/api/system/cluster/datanodes` is the listing (paginated,
                    # `elements`). `/api/datanodes` answered 404 on 7.2.2, so
                    # this probe never found a Data Node there; it stays as the
                    # fallback for whatever version it once worked on.
                    async with _httpx.AsyncClient(verify=srv.verify_ssl, timeout=5.0) as hc:
                        for _p in ("/api/system/cluster/datanodes", "/api/datanodes"):
                            r = await hc.get(f"{srv.url.rstrip('/')}{_p}",
                                             auth=auth, headers={"Accept": "application/json"})
                            if r.status_code != 200:
                                continue
                            d = r.json()
                            if isinstance(d, dict):
                                d = d.get("elements") or []
                            if isinstance(d, list) and len(d) > 0:
                                info["has_datanode"] = True
                                info["datanode_count"] = len(d)
                            break
                except Exception as e:
                    log.debug("Data Node detection failed - assuming no Data Node", error=str(e))
            return info

    # Probe all servers concurrently so N unreachable servers don't add up
    # serially. Each probe already returns {"connected": False} on failure.
    results = await _asyncio.gather(*[_probe(srv) for srv in settings.servers])
    return {"items": list(results)}


# --- Settings ---

@router.get("/settings/archive-path")
def get_archive_path(request: Request):
    settings = _settings(request)
    return {"base_path": settings.export.base_path}


@router.post("/settings/archive-path")
async def set_archive_path(request: Request):
    """Update archive base path with validation. Does NOT move files."""
    body = await request.json()
    # the setup wizard sent {"path"} until 1.34 and got 400, so a custom path could not be set there
    new_path = str(body.get("base_path") or body.get("path") or "").strip()
    if not new_path:
        return JSONResponse({"error": "base_path is required"}, status_code=400)

    import os
    import shutil
    import yaml
    _Path = Path

    target = _Path(new_path)
    errors = []

    # 1. Check if path exists, try to create if not
    if not target.exists():
        try:
            target.mkdir(parents=True, exist_ok=True)
        except PermissionError:
            errors.append(f"Cannot create directory: {new_path} (permission denied)")
        except Exception as e:
            errors.append(f"Cannot create directory: {new_path} ({e})")

    # 2. Check write permission
    if target.exists():
        test_file = target / ".jt-glogarch-write-test"
        try:
            test_file.write_text("test")
            test_file.unlink()
        except PermissionError:
            errors.append(f"No write permission on: {new_path}")
        except Exception as e:
            errors.append(f"Write test failed: {e}")

    # 3. Check disk space
    if target.exists():
        try:
            usage = shutil.disk_usage(target)
            avail_mb = usage.free / (1024 * 1024)
            if avail_mb < 500:
                errors.append(f"Insufficient disk space: {avail_mb:.0f} MB available (minimum 500 MB)")
        except Exception as e:
            errors.append(f"Cannot check disk space: {e}")

    # 4. Check it's not the same path
    settings = _settings(request)
    old_path = settings.export.base_path
    if os.path.realpath(new_path) == os.path.realpath(old_path):
        errors.append("New path is the same as current path")

    if errors:
        return JSONResponse({"error": "; ".join(errors)}, status_code=400)

    # All checks passed — update config
    settings.export.base_path = new_path

    config_path = _config_path(request)
    if config_path.exists():
        from glogarch.core.config_writer import update_config
        update_config(config_path,
                      lambda cfg: cfg.setdefault("export", {}).update({"base_path": new_path}))

    # Return with disk info
    usage = shutil.disk_usage(target)
    avail_mb = usage.free / (1024 * 1024)

    _audit(request, "archive_path_changed", f"{old_path} → {new_path}")

    return {
        "old_path": old_path,
        "new_path": new_path,
        "available_mb": round(avail_mb, 0),
    }


@router.post("/settings/rescan")
def rescan_archive_path(request: Request):
    """Scan the archive directory for .json.gz files not in DB and register them."""
    import gzip as _gzip
    settings = _settings(request)
    db = _db(request)
    base = Path(settings.export.base_path)

    if not base.exists():
        return JSONResponse({"error": f"Path does not exist: {base}"}, status_code=400)

    from glogarch.archive.integrity import compute_sha256
    from glogarch.core.models import ArchiveMetadata, ArchiveRecord, ArchiveStatus

    # Get all known file paths from DB
    known = {a.file_path for a in db.list_archives()}

    registered = 0
    errors = []

    for gz_file in sorted(base.rglob("*.json.gz")):
        file_str = str(gz_file)
        if file_str in known:
            continue

        try:
            with _gzip.open(gz_file, "rt", encoding="utf-8") as f:
                import json as _json
                data = _json.load(f)
            meta = data.get("metadata", {})
            msgs = data.get("messages", [])

            def _parse(s):
                for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%dT%H:%M:%S"):
                    try: return datetime.strptime(s, fmt)
                    except ValueError: continue
                return datetime.utcnow()

            checksum = compute_sha256(gz_file)
            record = ArchiveRecord(
                server_name=meta.get("server", "unknown"),
                stream_id=meta.get("stream_id"),
                stream_name=meta.get("stream_name"),
                time_from=_parse(meta.get("time_from", "")),
                time_to=_parse(meta.get("time_to", "")),
                file_path=file_str,
                file_size_bytes=gz_file.stat().st_size,
                message_count=len(msgs),
                part_number=meta.get("part", 1),
                total_parts=meta.get("total_parts", 1),
                checksum_sha256=checksum,
                status=ArchiveStatus.COMPLETED,
            )
            db.record_archive(record)
            registered += 1
        except Exception as e:
            errors.append(f"{gz_file.name}: {e}")

    # Reverse check: DB records whose files no longer exist → mark as deleted
    removed = 0
    all_archives = db.list_archives(status=ArchiveStatus.COMPLETED)
    for archive in all_archives:
        if not Path(archive.file_path).exists():
            db.update_archive_status(archive.id, ArchiveStatus.DELETED)
            removed += 1

    # Rescan adds and removes archive DB records — a state change, and the one
    # that reconciles what the operator sees against what is on disk.
    _audit(request, "archive_rescan",
           f"registered={registered} removed={removed} errors={len(errors)}")
    return {"registered": registered, "removed": removed, "errors": errors}


# --- Streams & Index Sets ---

@router.get("/streams")
async def list_streams(request: Request):
    settings = _settings(request)
    server_config = settings.get_server()
    from glogarch.graylog.client import GraylogClient
    from glogarch.ratelimit.limiter import RateLimiter
    import httpx as _httpx
    rl = RateLimiter(settings.rate_limit)
    try:
        async with GraylogClient(server_config, rl) as client:
            streams = await client.get_streams()
    except _httpx.HTTPStatusError as e:
        if e.response.status_code == 401:
            return JSONResponse({"error": "Graylog API authentication failed (401). Check API token.", "items": []}, status_code=401)
        return JSONResponse({"error": f"Graylog API error: HTTP {e.response.status_code}", "items": []}, status_code=502)
    except Exception as e:
        return JSONResponse({"error": f"Cannot reach Graylog: {e}", "items": []}, status_code=502)
    return {"items": [{"id": s["id"], "title": s.get("title", ""), "index_set_id": s.get("index_set_id", "")} for s in streams]}


@router.get("/index-sets")
async def list_index_sets(request: Request):
    settings = _settings(request)
    server_config = settings.get_server()
    from glogarch.graylog.client import GraylogClient
    from glogarch.ratelimit.limiter import RateLimiter
    import httpx as _httpx
    rl = RateLimiter(settings.rate_limit)
    try:
        async with GraylogClient(server_config, rl) as client:
            index_sets = await client.get_index_sets()
    except _httpx.HTTPStatusError as e:
        if e.response.status_code == 401:
            return JSONResponse({"error": "Graylog API authentication failed (401). Check API token.", "items": []}, status_code=401)
        return JSONResponse({"error": f"Graylog API error: HTTP {e.response.status_code}", "items": []}, status_code=502)
    except Exception as e:
        return JSONResponse({"error": f"Cannot reach Graylog: {e}", "items": []}, status_code=502)
    return {"items": [{"id": s["id"], "title": s.get("title", ""), "index_prefix": s.get("index_prefix", ""), "default": s.get("default", False)} for s in index_sets]}


# --- OpenSearch ---

@router.get("/opensearch/status")
async def opensearch_status(request: Request, server: str | None = None):
    """Get OpenSearch connection status and config.

    When `server` is given, reports that Graylog server's resolved cluster
    (per-server block if set, else the global fallback)."""
    settings = _settings(request)
    os_config = settings.get_opensearch(server)
    has_config = bool(os_config.hosts)
    # Tell the UI whether this cluster came from the server's OWN opensearch block
    # or the global fallback, so a multi-cluster dashboard can label each server
    # correctly (and users don't misread a per-server cluster as "API mode").
    source = "none"
    if has_config:
        source = "global"
        if server:
            try:
                srv = settings.get_server(server)
                if srv.opensearch is not None and srv.opensearch.hosts:
                    source = "per-server"
            except Exception as e:
                log.debug("Could not read the per-server OpenSearch configuration", error=str(e))
    return {
        "configured": has_config,
        "hosts": os_config.hosts,
        "export_mode": settings.export_mode,
        "server": server,
        "source": source,
    }


@router.get("/opensearch/indices")
async def list_opensearch_indices(request: Request, prefix: str | None = None, server: str | None = None):
    """Get available OpenSearch indices with time ranges for coverage visualization."""
    settings = _settings(request)
    os_config = settings.get_opensearch(server)
    if not os_config.hosts:
        return {"indices": [], "active_index": None}

    from glogarch.opensearch.client import OpenSearchClient

    # Resolve prefix
    if not prefix:
        try:
            from glogarch.graylog.client import GraylogClient
            from glogarch.ratelimit.limiter import RateLimiter
            rl = RateLimiter(settings.rate_limit)
            async with GraylogClient(settings.get_server(server), rl) as gl:
                index_sets = await gl.get_index_sets()
                prefix = "graylog"
                for iset in index_sets:
                    if iset.get("default"):
                        prefix = iset.get("index_prefix", "graylog")
                        break
        except Exception:
            prefix = "graylog"

    async with OpenSearchClient(os_config) as client:
        indices = await client.list_indices(prefix)
        active = await client.get_active_write_index(prefix)

        # Get time ranges for each index
        result = []
        for idx in indices:
            min_ts, max_ts = await client.get_index_time_range(idx["index"])
            result.append({
                "index": idx["index"],
                "docs_count": idx["docs_count"],
                "store_size": idx.get("store_size", ""),
                "min_ts": min_ts,
                "max_ts": max_ts,
            })

        return {"indices": result, "active_index": active, "prefix": prefix,
                "max_indices": settings.export.batch_size}  # placeholder


@router.post("/opensearch/reorder")
async def reorder_opensearch(request: Request):
    """Reorder OpenSearch hosts — first host is primary."""
    body = await request.json()
    from_idx = body.get("from_index", 0)
    to_idx = body.get("to_index", 0)
    server = body.get("server") or None
    settings = _settings(request)

    # Reorder the correct cluster: the server's OWN opensearch block when it has
    # one (multi-cluster), otherwise the global block. Reordering the global list
    # when the user clicked a per-server node used to be a silent mistake.
    target_server = None
    if server:
        try:
            srv = settings.get_server(server)
            if srv.opensearch is not None and srv.opensearch.hosts:
                target_server = srv
        except Exception:
            target_server = None

    hosts = list(target_server.opensearch.hosts if target_server else settings.opensearch.hosts)
    if from_idx < 0 or from_idx >= len(hosts) or to_idx < 0 or to_idx >= len(hosts):
        return JSONResponse({"error": "Invalid index"}, status_code=400)

    # Move host from from_idx to to_idx
    host = hosts.pop(from_idx)
    hosts.insert(to_idx, host)

    from glogarch.core.config_writer import update_config
    config_path = _config_path(request)
    if target_server is not None:
        target_server.opensearch.hosts = hosts
        _sname = target_server.name

        def _mutate(cfg):
            for s in cfg.get("servers", []) or []:
                if s.get("name") == _sname:
                    s.setdefault("opensearch", {})["hosts"] = hosts
        if config_path.exists():
            update_config(config_path, _mutate)
    else:
        settings.opensearch.hosts = hosts
        if config_path.exists():
            update_config(config_path,
                          lambda cfg: cfg.setdefault("opensearch", {}).update({"hosts": hosts}))
    _audit(request, "opensearch_hosts_reordered",
           f"server={server or 'global'} from={from_idx} to={to_idx}")

    return {"hosts": hosts, "primary": hosts[0], "server": server}


@router.post("/opensearch/test")
async def test_opensearch(request: Request):
    """Test OpenSearch connection."""
    settings = _settings(request)

    # Allow testing with ad-hoc connection info from request body
    try:
        body = await request.json()
    except Exception:
        body = {}
    os_config = settings.get_opensearch(body.get("server"))
    hosts = body.get("hosts") or os_config.hosts
    username = body.get("username") or os_config.username
    password = body.get("password") or os_config.password

    if not hosts:
        return JSONResponse({"connected": False, "error": "No OpenSearch hosts configured"}, status_code=400)

    # SSRF guard (OWASP A01): refuse link-local / cloud-metadata targets.
    from glogarch.utils.netguard import ssrf_block_reason
    for h in (hosts if isinstance(hosts, list) else [hosts]):
        reason = ssrf_block_reason(h)
        if reason:
            return JSONResponse({"connected": False, "error": reason}, status_code=400)

    from glogarch.opensearch.client import OpenSearchClient

    # Copy the resolved block so a client certificate (Graylog Data Node,
    # beta) and its CA come along; only what the form overrides changes.
    test_config = os_config.model_copy(update={
        "hosts": hosts if isinstance(hosts, list) else [hosts],
        "username": username,
        "password": password,
    })

    async with OpenSearchClient(test_config) as client:
        result = await client.test_connection()
    return result


# --- Notifications ---

@router.get("/notify/status")
def notify_status(request: Request):
    """Get notification channel status."""
    settings = _settings(request)
    n = settings.notify
    channels = []
    if n.telegram.enabled:
        channels.append({"name": "telegram", "enabled": True})
    if n.discord.enabled:
        channels.append({"name": "discord", "enabled": True})
    if n.slack.enabled:
        channels.append({"name": "slack", "enabled": True})
    if n.teams.enabled:
        channels.append({"name": "teams", "enabled": True})
    if n.nextcloud_talk.enabled:
        channels.append({"name": "nextcloud_talk", "enabled": True})
    if n.zulip.enabled:
        channels.append({"name": "zulip", "enabled": True})
    if n.webhook.enabled:
        channels.append({"name": "webhook", "enabled": True})
    if n.email.enabled:
        channels.append({"name": "email", "enabled": True})
    return {
        "channels": channels,
        "on_export_complete": n.on_export_complete,
        "on_import_complete": n.on_import_complete,
        "on_cleanup_complete": n.on_cleanup_complete,
        "on_error": n.on_error,
        "on_verify_failed": n.on_verify_failed,
        "on_sensitive_operation": n.on_sensitive_operation,
        "on_audit_alert": n.on_audit_alert,
    }


@router.post("/notify/test")
async def test_notify(request: Request):
    """Send a test notification to all enabled channels (skips event type check)."""
    from glogarch.notify.sender import _has_any_channel, deliver_to_channels
    settings = _settings(request)
    config = settings.notify

    if not _has_any_channel(config):
        return {"results": [], "message": "No notification channels enabled"}

    timestamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    # Use notification language from config
    if config.language == "zh-TW":
        title = "測試通知"
        body = "這是一則來自 jt-glogarch 的測試通知。"
    elif config.language == "ja":
        title = "テスト通知"
        body = "これは jt-glogarch からのテスト通知です。"
    else:
        title = "Test Notification"
        body = "This is a test notification from jt-glogarch."
    # The same delivery path as a real notification, so a passing test means the
    # real one is sent the same way.
    results = await deliver_to_channels(config, title, body, timestamp)

    _audit(request, "notify_test_sent", f"channels={len(results) if isinstance(results, list) else 0}")

    return {"results": results}


# --- Logs ---

# --- Operation Audit ---

@router.get("/audit/stats")
def get_audit_stats(request: Request, hours: int = 24):
    db = _db(request)
    return db.get_api_audit_stats(hours=hours)


@router.get("/audit/status")
def get_audit_status(request: Request):
    listener = getattr(request.app.state, "audit_listener", None)
    if not listener:
        return {"enabled": False}
    status = listener.get_status()
    status["retention_days"] = _settings(request).op_audit.retention_days
    return status


@router.post("/audit/toggle")
async def toggle_audit(request: Request):
    """Toggle op_audit.enabled and save to config.yaml. Requires restart."""
    settings = _settings(request)
    # The page sends the state it is asking FOR. "Flip whatever it is now" let a
    # stale Disable button — another admin had already disabled it — switch
    # auditing back ON (and a stale Enable switch it off), silently. A request
    # without a body still flips, for scripts written against the old API.
    desired = None
    try:
        body = await request.json()
        if isinstance(body, dict) and "enabled" in body:
            desired = bool(body["enabled"])
    except Exception as e:
        log.debug("Audit toggle without a JSON body — flipping the current state", error=str(e))
    if desired is not None and desired == settings.op_audit.enabled:
        return JSONResponse({"error": "Operation Audit is already in that state",
                             "enabled": settings.op_audit.enabled,
                             "code": "already_in_state"}, status_code=409)
    new_val = (not settings.op_audit.enabled) if desired is None else desired
    settings.op_audit.enabled = new_val

    # Save to config.yaml
    from glogarch.core.config_writer import update_config
    config_path = _config_path(request)
    if config_path.exists():
        def _mut(cfg):
            cfg.setdefault("op_audit", {})["enabled"] = new_val
            cfg.pop("api_audit", None)  # remove old key if present
        update_config(config_path, _mut)

    _audit(request, "audit_toggle", f"op_audit.enabled={new_val}")

    # Restart listener if toggling on (best effort — full restart recommended)
    listener = getattr(request.app.state, "audit_listener", None)
    if listener:
        if new_val and not listener.transport:
            listener.config.enabled = True
            import asyncio
            asyncio.ensure_future(listener.start())
        elif not new_val:                       # also when it is still trying to get its port
            listener.config.enabled = False
            await listener.stop()

    return {"enabled": new_val, "restart_required": False}


@router.get("/audit/nginx-config")
def get_audit_nginx_config(request: Request):
    """Return the nginx config snippet for users to copy."""
    settings = _settings(request)
    port = settings.op_audit.listen_port
    # nginx convention: 8-space indent
    I = "        "  # 8 spaces (inside block)
    II = "                "  # 16 spaces (continuation)
    log_format = (
        f"{I}log_format graylog_audit escape=json\n"
        f"{II}'{{'\n"
        f"{II}'\"time\":\"$time_iso8601\",'\n"
        f"{II}'\"remote_addr\":\"$remote_addr\",'\n"
        f"{II}'\"method\":\"$request_method\",'\n"
        f"{II}'\"uri\":\"$uri\",'\n"
        f"{II}'\"args\":\"$args\",'\n"
        f"{II}'\"status\":$status,'\n"
        f"{II}'\"body_bytes_sent\":$body_bytes_sent,'\n"
        f"{II}'\"request_body\":\"$request_body\",'\n"
        f"{II}'\"http_authorization\":\"$http_authorization\",'\n"
        f"{II}'\"http_cookie\":\"$cookie_authentication\",'\n"
        f"{II}'\"user_agent\":\"$http_user_agent\",'\n"
        f"{II}'\"request_time\":$request_time,'\n"
        f"{II}'\"server_name\":\"$server_name\"'\n"
        f"{II}'}}';",
    )
    server_block = (
        f"{I}access_log syslog:server=JT_GLOGARCH_IP:{port},facility=local7,tag=graylog_audit graylog_audit;\n"
        f"{I}client_body_buffer_size 64k;"
    )
    return {"log_format": log_format, "server_block": server_block}


@router.get("/audit")
def list_audit(request: Request, page: int = 1, page_size: int = 50,
               username: str = "", method: str = "", uri: str = "",
               status_code: str = "", sensitive_only: bool = False,
               time_from: str = "", time_to: str = "", sort: str = "", order: str = "desc"):
    db = _db(request)
    offset = (page - 1) * page_size
    items, total = db.list_api_audit(
        limit=page_size, offset=offset,
        username=username, method=method, uri=uri,
        status_code=status_code, sensitive_only=sensitive_only,
        time_from=time_from, time_to=time_to, sort=sort, order=order,
    )
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/audit/{entry_id}")
def get_audit_detail(request: Request, entry_id: int):
    db = _db(request)
    entry = db.get_api_audit_entry(entry_id)
    if not entry:
        return JSONResponse({"error": "Not found"}, status_code=404)
    return entry


@router.get("/logs/realtime")
def get_realtime_log(request: Request, lines: int = 100, app_only: bool = True):
    """Recent journalctl lines for the service.

    `app_only` (default ON) drops the uvicorn HTTP access lines. The UI polls
    `/api/jobs` every few seconds, so those access lines alone can fill the whole
    window and push the actual application events out of view — twice now that
    has blocked diagnosing a stuck job from this page. Ask journalctl for a
    bigger slab and filter, so the requested number of APPLICATION lines is what
    comes back.
    """
    import subprocess  # nosec B404 - fixed argv below, no shell, no user input
    import re as _re
    want = min(lines, 1000)
    # Over-fetch, because most lines are usually access noise.
    fetch = min(want * 12, 12000) if app_only else want
    try:
        # nosec: fixed argv, shell=False; the only interpolated value is an int
        # already clamped to <= 12000, and journalctl is resolved from PATH
        # because its location is distro-specific.
        result = subprocess.run(  # nosec B603 B607
            ["journalctl", "-u", "jt-glogarch", "-n", str(fetch), "--no-pager"],
            capture_output=True, text=True, timeout=15,
        )
        out = result.stdout
        if app_only:
            # uvicorn access format: '<ip>:<port> - "GET /path HTTP/1.1" 200 OK'
            noise = _re.compile(r'"\s*(GET|POST|PUT|DELETE|HEAD|PATCH)\s+\S+\s+HTTP/[\d.]+"\s+\d{3}')
            kept = [ln for ln in out.splitlines() if not noise.search(ln)]
            out = "\n".join(kept[-want:])
        return {"lines": out}
    except Exception as e:
        return {"lines": f"Error reading log: {e}"}


@router.get("/logs/history")
def get_operation_history(request: Request, limit: int = 100):
    """Get operation history from jobs table."""
    db = _db(request)
    jobs = db.list_jobs(limit=limit)
    return {"items": [_job_to_dict(j) for j in jobs]}


@router.get("/logs/audit/stats")
def get_app_audit_stats(request: Request):
    return _db(request).get_app_audit_stats(hours=24)


@router.get("/logs/audit/timeline")
def get_app_audit_timeline(request: Request, days: int = 30):
    """Per-day counts of jt-glogarch's own operations (the chart above the list)."""
    return _db(request).app_audit_timeline(days=days)


@router.get("/logs/audit")
def get_audit_log(request: Request, limit: int = 100, offset: int = 0,
                  username: str | None = None, action: str | None = None,
                  time_from: str | None = None, time_to: str | None = None):
    """jt-glogarch's own operation log — who did what in THIS tool.

    Distinct from /api/audit, which reports operations on Graylog collected
    from the nginx syslog feed.
    """
    db = _db(request)
    items, total = db.query_audit(username=username, action=action,
                                  time_from=time_from, time_to=time_to,
                                  limit=limit, offset=offset)
    return {"items": items, "total": total, "limit": limit, "offset": offset,
            "actions": db.distinct_audit_actions()}


# --- Notification Settings ---

def _mask(val: str) -> str:
    """Mask sensitive strings for API responses. Show first/last 3 chars."""
    if not val or len(val) <= 6:
        return "***" if val else ""
    # Always embed at least THREE asterisks so reconcile_secret() (which treats
    # any value containing "***" as an unchanged mask) reliably recognises the
    # masked value on save. A 7- or 8-char secret would otherwise mask to only
    # 1-2 asterisks, slip past reconcile, and get persisted literally — silently
    # replacing e.g. an 8-char admin password with "abc**xyz". (real-world bug)
    return val[:3] + "*" * max(3, len(val) - 6) + val[-3:]


@router.get("/notify/config")
def get_notify_config(request: Request):
    """Get full notification config for the settings form."""
    settings = _settings(request)
    n = settings.notify
    return {
        "language": n.language,
        "link_base_url": n.link_base_url,
        "on_export_complete": n.on_export_complete,
        "on_import_complete": n.on_import_complete,
        "on_cleanup_complete": n.on_cleanup_complete,
        "on_error": n.on_error,
        "on_verify_failed": n.on_verify_failed,
        "on_sensitive_operation": n.on_sensitive_operation,
        "on_audit_alert": n.on_audit_alert,
        "on_security_incident": n.on_security_incident,
        "telegram": {"enabled": n.telegram.enabled, "bot_token": _mask(n.telegram.bot_token), "chat_id": n.telegram.chat_id},
        "discord": {"enabled": n.discord.enabled, "webhook_url": _mask(n.discord.webhook_url)},
        "slack": {"enabled": n.slack.enabled, "webhook_url": _mask(n.slack.webhook_url)},
        "teams": {"enabled": n.teams.enabled, "webhook_url": _mask(n.teams.webhook_url)},
        "nextcloud_talk": {"enabled": n.nextcloud_talk.enabled, "server_url": n.nextcloud_talk.server_url,
                           "token": _mask(n.nextcloud_talk.token), "username": n.nextcloud_talk.username,
                           "password": _mask(n.nextcloud_talk.password)},
        "zulip": {"enabled": n.zulip.enabled, "server_url": n.zulip.server_url,
                  "bot_email": n.zulip.bot_email, "api_key": _mask(n.zulip.api_key),
                  "stream": n.zulip.stream, "topic": n.zulip.topic},
        "webhook": {"enabled": n.webhook.enabled, "webhook_url": _mask(n.webhook.webhook_url),
                    "secret": _mask(n.webhook.secret), "verify_ssl": n.webhook.verify_ssl},
        "email": {"enabled": n.email.enabled, "smtp_host": n.email.smtp_host, "smtp_port": n.email.smtp_port,
                  "smtp_tls": n.email.smtp_tls, "smtp_user": n.email.smtp_user,
                  "smtp_password": _mask(n.email.smtp_password),
                  "from_addr": n.email.from_addr, "to_addrs": n.email.to_addrs, "subject_prefix": n.email.subject_prefix},
    }


@router.post("/notify/config")
async def save_notify_config(request: Request):
    """Save notification config to config.yaml."""
    body = await request.json()
    settings = _settings(request)

    # Update in-memory
    n = settings.notify
    # validated now, applied only once every channel below has passed its checks
    language = link = None
    if "language" in body:
        # sent by the form since the language setting existed, and never stored until 1.34
        if body["language"] not in ("en", "zh-TW", "ja"):
            return JSONResponse({"error": "Notification language must be en, zh-TW or ja"}, status_code=400)
        language = body["language"]
    if "link_base_url" in body:
        link, why = normalize_link_base(body.get("link_base_url"))
        if why:
            return JSONResponse({"error": why}, status_code=400)
    for key in ("on_export_complete", "on_import_complete", "on_cleanup_complete", "on_error", "on_verify_failed", "on_sensitive_operation", "on_audit_alert", "on_security_incident"):
        if key in body:
            setattr(n, key, body[key])

    channel_map = {
        "telegram": n.telegram, "discord": n.discord, "slack": n.slack,
        "teams": n.teams, "nextcloud_talk": n.nextcloud_talk, "zulip": n.zulip,
        "webhook": n.webhook, "email": n.email,
    }
    # Secret fields that are masked in GET responses — skip if unchanged
    _SECRET_FIELDS = {"bot_token", "webhook_url", "token", "password", "smtp_password", "api_key", "secret"}
    # Outbound URLs must pass the same SSRF check as every other URL the UI
    # accepts (server test, OpenSearch test, import target, flush). This endpoint
    # was the one place that skipped it, so a notification channel could be
    # pointed at localhost or a cloud metadata endpoint and used to probe the
    # internal network from the service's own network position.
    _URL_FIELDS = {"webhook_url", "server_url"}
    from glogarch.utils.netguard import ssrf_block_reason
    for ch_name, ch_obj in channel_map.items():
        if ch_name in body:
            ch_data = body[ch_name]
            for k, v in ch_data.items():
                if hasattr(ch_obj, k):
                    # Don't overwrite with masked value
                    if k in _SECRET_FIELDS and isinstance(v, str) and "***" in v:
                        continue
                    if k in _URL_FIELDS and isinstance(v, str) and v.strip():
                        reason = ssrf_block_reason(v.strip())
                        if reason:
                            return JSONResponse(
                                {"error": f"{ch_name}.{k}: {reason}"}, status_code=400)
                    setattr(ch_obj, k, v)

    if language is not None:
        n.language = language
    if link is not None:
        n.link_base_url = link

    # Save to config.yaml — persist the RECONCILED model (with real secrets),
    # never the raw request body, which may carry masked "***" placeholders for
    # unchanged secrets. Writing the body verbatim used to overwrite real
    # secrets with their masked form, breaking notifications after restart.
    from glogarch.core.config_writer import update_config
    config_path = _config_path(request)
    if config_path.exists():
        update_config(config_path, lambda cfg: cfg.update({"notify": n.model_dump()}))

    _audit(request, "notify_config_saved", "Notification settings updated")
    return {"status": "saved"}


# --- Helpers ---

def _same_url(a: str | None, b: str | None) -> bool:
    return (a or "").strip().rstrip("/") == (b or "").strip().rstrip("/")


def target_credentials(body: dict, ic, url: str) -> tuple[str, str, str]:
    """(token, username, password) for an import target: what the request typed,
    the stored import defaults for an empty or masked field. ONE rule for every
    endpoint that talks to the target.
    - A username + real password typed with no token is a choice: the default token
      must not come back and win over it (the token is used first; until 1.34 typed
      credentials were ignored).
    - Stored secrets go only to the stored target URL: a request naming another
      server gets nothing it did not type (the AI settings' rule, since 1.34)."""
    raw_user = (body.get("target_api_username") or "").strip()
    raw_pw = body.get("target_api_password") or ""
    raw_token = (body.get("target_api_token") or "").strip()
    stored_ok = _same_url(url, ic.target_api_url)
    typed = lambda v: bool(v) and "***" not in v
    typed_userpass = bool(raw_user) and typed(raw_pw)
    if typed(raw_token):
        token = raw_token
    else:
        token = "" if (typed_userpass or not stored_ok) else (ic.target_api_token or "").strip()
    user = raw_user or ((ic.target_api_username or "").strip() if stored_ok else "")
    pw = raw_pw if typed(raw_pw) else ((ic.target_api_password or "") if stored_ok else "")
    return token, user, pw


def normalize_link_base(value) -> tuple[str, str]:
    """The jt-glogarch address for links in notifications: http(s)://host[:port],
    no path, query or credentials. Only ever written into messages, never fetched."""
    import re as _re
    v = str(value or "").strip().rstrip("/")
    if not v:
        return "", ""
    # scheme://host[:port] and nothing else: letters, digits, dots, hyphens, an IPv6
    # literal in brackets, a numeric port (no path, query, fragment, credentials)
    m = _re.fullmatch(r"(https?)://(\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9.-]+)(?::(\d{1,5}))?", v)
    if not m or len(v) > 200 or (m.group(3) and not 0 < int(m.group(3)) < 65536):
        return "", "jt-glogarch address must look like https://host:8990 (no path)"
    return v, ""


def _parse_dt(s: str | None) -> datetime | None:
    if not s:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _archive_to_dict(a) -> dict:
    return {
        "id": a.id,
        "server_name": a.server_name,
        "stream_id": a.stream_id,
        "stream_name": a.stream_name,
        "time_from": a.time_from.isoformat() if a.time_from else None,
        "time_to": a.time_to.isoformat() if a.time_to else None,
        "file_path": a.file_path,
        "file_size_bytes": a.file_size_bytes,
        "original_size_bytes": a.original_size_bytes,
        "message_count": a.message_count,
        "part_number": a.part_number,
        "total_parts": a.total_parts,
        "checksum_sha256": a.checksum_sha256,
        "status": a.status.value,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


def _job_to_dict(j) -> dict:
    d = {
        "id": j.id,
        "job_type": j.job_type.value if hasattr(j.job_type, "value") else j.job_type,
        "status": j.status.value,
        "progress_pct": j.progress_pct,
        "messages_done": j.messages_done,
        "messages_total": j.messages_total,
        "error_message": j.error_message,
        "source": getattr(j, "source", "") or "",
        "started_at": j.started_at.isoformat() if j.started_at else None,
        "completed_at": j.completed_at.isoformat() if j.completed_at else None,
        "phase": "",
        "current_detail": "",
    }
    # Structured post-completion result (e.g. OpenSearch index-set coverage), parsed
    # so the UI can render a badge without re-parsing free text.
    _rj = getattr(j, "result_json", None)
    if _rj:
        try:
            import json as _json
            d["result"] = _json.loads(_rj)
        except Exception:
            d["result"] = None
    # Parsed retry config (archives + target, no secrets) for the one-click retry.
    _cj = getattr(j, "config_json", None)
    if _cj:
        try:
            import json as _json2
            d["retry_config"] = _json2.loads(_cj)
        except Exception:
            d["retry_config"] = None
    # Enrich with live progress info from in-memory store
    if j.id in _job_progress and _job_progress[j.id]:
        events = _job_progress[j.id]
        last = events[-1]
        d["phase"] = last.get("phase", "")
        idx_name = last.get("index", "")
        chunk = last.get("chunk_index")
        total = last.get("total_chunks")
        # Find detail from the most recent event that has it
        detail_str = ""
        for evt in reversed(events[-10:]):
            if evt.get("detail"):
                detail_str = evt["detail"]
                break
        if detail_str:
            d["current_detail"] = detail_str
        elif idx_name:
            d["current_detail"] = f"{idx_name}"
        elif chunk and total:
            d["current_detail"] = f"chunk {chunk}/{total}"
        # Use live progress if more up-to-date
        live_done = last.get("messages_done", 0)
        live_pct = last.get("pct", 0)
        if live_done > d["messages_done"]:
            d["messages_done"] = live_done
            d["progress_pct"] = live_pct
        if last.get("messages_total"):
            d["messages_total"] = last["messages_total"]
    d["eta_seconds"] = _job_eta_seconds(d)
    return d




def _schedule_to_dict(s, running_since: str | None = None) -> dict:
    import json as _json
    config = {}
    if s.config_json:
        try:
            config = _json.loads(s.config_json)
        except Exception as e:
            log.warning("Schedule config_json could not be parsed - the schedule will run with defaults", error=str(e))
    # Compute next fire time from cron expression if enabled
    next_run = None
    if s.enabled and s.cron_expr:
        # POSIX cron -> what apply_schedule() registers (scheduler's local tz)
        from glogarch.scheduler.scheduler import next_fire_time
        next_fire = next_fire_time(s.cron_expr)
        if next_fire:
            next_run = next_fire.isoformat()
    return {
        "id": s.id,
        "name": s.name,
        "job_type": s.job_type,
        "cron_expr": s.cron_expr,
        "enabled": s.enabled,
        "config": config,
        "last_run_at": s.last_run_at.isoformat() if s.last_run_at else None,
        "next_run_at": next_run,
        # When this schedule's export is still running, the cron-computed
        # next_run_at is misleading (the daily fire is skipped until the current
        # run finishes). The UI shows "running since …" instead.
        "running_since": running_since,
    }


# ============================================================
# Connection settings — Graylog servers + OpenSearch (Web UI editable)
# and first-run setup wizard. All writes go through the atomic config_writer.
# ============================================================


def _is_unconfigured(settings: Settings) -> bool:
    """Fresh install with no Graylog server yet — triggers the setup wizard."""
    return len(settings.servers) == 0


def _server_to_dict(s) -> dict:
    """Serialize a GraylogServerConfig with secrets masked for GET responses."""
    d = {
        "name": s.name,
        "url": s.url,
        "auth_token": _mask(s.auth_token or ""),
        "username": s.username or "",
        "password": _mask(s.password or ""),
        "verify_ssl": s.verify_ssl,
        "has_opensearch": bool(s.opensearch and s.opensearch.hosts),
    }
    if s.opensearch:
        d["opensearch"] = {
            "hosts": list(s.opensearch.hosts),
            "username": s.opensearch.username or "",
            "password": _mask(s.opensearch.password or ""),
            "verify_ssl": s.opensearch.verify_ssl,
        }
    from glogarch.graylog.datanode import status as _dn_status
    d["datanode"] = _dn_status(s.opensearch)
    return d


@router.get("/config/servers")
def get_config_servers(request: Request):
    """List Graylog servers (secrets masked), plus default_server + export_mode."""
    settings = _settings(request)
    return {
        "items": [_server_to_dict(s) for s in settings.servers],
        "default_server": settings.default_server,
        "export_mode": settings.export_mode,
    }


@router.post("/config/servers")
async def save_config_server(request: Request):
    """Create or update ONE Graylog server (keyed by name).

    Partial-update friendly: masked/empty secrets are reconciled against the
    stored value, and an omitted per-server ``opensearch`` block is preserved —
    so editing a server never wipes fields the UI didn't surface (important for
    upgraded customers whose config may carry username+password AND a token)."""
    body = await request.json()
    settings = _settings(request)
    name = (body.get("name") or "").strip()
    url = (body.get("url") or "").strip()
    if not name or not url:
        return JSONResponse({"error": "name and url are required"}, status_code=400)

    from glogarch.core.config import GraylogServerConfig, OpenSearchConfig
    from glogarch.core.config_writer import update_config, reconcile_secret

    existing = next((s for s in settings.servers if s.name == name), None)

    auth_token = reconcile_secret(body.get("auth_token"),
                                  existing.auth_token if existing else None)
    password = reconcile_secret(body.get("password"),
                                existing.password if existing else None)
    username = body.get("username")
    if username is None and existing:
        username = existing.username
    if body.get("auth_type") == "password":
        # Switching a server from token to username/password: the form's empty token
        # means "unchanged" to reconcile_secret, so the old token stayed and, used
        # first by the client, the new credentials never took effect (until 1.34).
        if not (username or "").strip():
            return JSONResponse({"error": "Enter the Graylog username"}, status_code=400)
        if not password:   # typed now or already stored: without one the next export gets 401
            return JSONResponse({"error": "Enter the Graylog password"}, status_code=400)
        auth_token = None
    verify_ssl = bool(body.get("verify_ssl", existing.verify_ssl if existing else True))

    # Per-server OpenSearch: present with hosts → rebuild; key omitted → keep
    # existing; present but empty hosts → drop it.
    os_block = None
    os_in = body.get("opensearch")
    existing_dn = (existing.opensearch if (existing and existing.opensearch is not None
                                           and existing.opensearch.datanode) else None)
    if existing_dn is not None:
        # A Data Node certificate block is managed by Connect / Disconnect,
        # never rebuilt from the edit form: rebuilding it from the form's
        # hosts/user/password would drop the certificate and break every
        # OpenSearch-direct schedule of this server.
        os_block = existing_dn
    elif os_in and os_in.get("hosts"):
        existing_os = existing.opensearch if (existing and existing.opensearch) else None
        os_block = OpenSearchConfig(
            hosts=[h.strip() for h in os_in.get("hosts", []) if isinstance(h, str) and h.strip()],
            username=(os_in.get("username") or None),
            password=reconcile_secret(os_in.get("password"),
                                      existing_os.password if existing_os else None),
            verify_ssl=bool(os_in.get("verify_ssl", existing_os.verify_ssl if existing_os else False)),
        )
    elif os_in is None and existing and existing.opensearch:
        os_block = existing.opensearch

    new_server = GraylogServerConfig(
        name=name, url=url, auth_token=(auth_token or None),
        username=(username or None), password=(password or None),
        verify_ssl=verify_ssl, opensearch=os_block,
    )

    # In-memory: replace by name or append (applies live to new operations)
    settings.servers = [s for s in settings.servers if s.name != name] + [new_server]
    if not settings.default_server:
        settings.default_server = name
    new_default = settings.default_server

    def _mut(cfg):
        srv_list = cfg.setdefault("servers", [])
        entry = new_server.model_dump(exclude_none=True)
        for i, e in enumerate(srv_list):
            if isinstance(e, dict) and e.get("name") == name:
                srv_list[i] = entry
                break
        else:
            srv_list.append(entry)
        if not cfg.get("default_server"):
            cfg["default_server"] = new_default
    update_config(_config_path(request), _mut)

    _audit(request, "config_server_saved", f"server={name} url={url}")
    return {"status": "saved", "name": name}


@router.delete("/config/servers/{name}")
def delete_config_server(request: Request, name: str):
    """Delete a Graylog server; reassign default_server if it pointed here."""
    settings = _settings(request)
    if not any(s.name == name for s in settings.servers):
        return JSONResponse({"error": "Server not found"}, status_code=404)
    # Refuse while something still points at this server: an unknown server
    # name falls back to the FIRST server, so its schedules and reports would
    # quietly run against a different Graylog under their own names.
    import json as _json
    db = _db(request)
    refs = []
    for s in db.list_schedules():
        try:
            cfg = _json.loads(s.config_json) if s.config_json else {}
        except Exception as e:
            log.debug("Unreadable schedule config while checking server references",
                      schedule=s.name, error=str(e))
            cfg = {}
        if cfg.get("server") == name:
            refs.append(f"schedule '{s.name}'")
    for r in db.list_reports():
        try:
            cfg = _json.loads(r.get("config_json") or "{}")
        except Exception as e:
            log.debug("Unreadable report config while checking server references",
                      report=r.get("name"), error=str(e))
            cfg = {}
        if cfg.get("server") == name:
            refs.append(f"report '{r.get('name')}'")
    srv = next(s for s in settings.servers if s.name == name)
    if srv.opensearch is not None and srv.opensearch.datanode:
        # its private key (all_access) and its role mapping in Graylog would stay behind
        return JSONResponse(
            {"error": f"Server '{name}' has a connected Data Node. Disconnect it first: that removes "
                      "its certificate and its access in Graylog.", "code": "datanode_connected"},
            status_code=409)
    if refs:
        return JSONResponse(
            {"error": f"Server '{name}' is still used by {', '.join(refs)}. Point them at "
                      f"another server first, or they would run against a different one.",
             "code": "server_in_use", "references": refs}, status_code=409)
    if len(settings.servers) == 1 and not settings.web.localadmin_password_hash:
        # everybody signs in with a Graylog account: without a server nobody could, and the setup wizard
        # would open to whoever asks for it first
        return JSONResponse(
            {"error": "This is the last Graylog server and no local admin password is set, so nobody could "
                      "sign in without it. Set the local admin password first.", "code": "last_server"}, status_code=409)
    settings.servers = [s for s in settings.servers if s.name != name]
    if settings.default_server == name:
        settings.default_server = settings.servers[0].name if settings.servers else ""
    new_default = settings.default_server

    from glogarch.core.config_writer import update_config

    def _mut(cfg):
        cfg["servers"] = [e for e in cfg.get("servers", [])
                          if not (isinstance(e, dict) and e.get("name") == name)]
        if cfg.get("default_server") == name:
            cfg["default_server"] = new_default
    update_config(_config_path(request), _mut)

    _audit(request, "config_server_deleted", f"server={name}")
    return {"status": "deleted", "name": name}


async def _fetch_heap_advice(client, base_url: str, auth):
    """After a successful Graylog connection, read its JVM heap and return sizing
    advice for the UI (current -Xmx + a recommended minimum). Best-effort."""
    from glogarch.graylog.system import heap_advice
    try:
        r = await client.get(f"{base_url.rstrip('/')}/api/system/jvm", auth=auth,
                             headers={"Accept": "application/json"})
        if r.status_code == 200:
            j = r.json()
            mx = (j.get("max_memory") or {}).get("bytes", 0)
            used = (j.get("used_memory") or {}).get("bytes", 0)
            pct = (used / mx * 100.0) if mx else None
            return heap_advice(mx, pct)
    except Exception as e:
        log.debug("Could not read JVM heap information from Graylog", error=str(e))
    return None


@router.post("/config/servers/test")
async def test_config_server(request: Request):
    """Test a Graylog server connection from ad-hoc form values (no save).

    Uses a direct 10s httpx call (no retry) for fast feedback, mirroring the
    login flow's auth (token as username / "token" as password)."""
    import httpx
    from glogarch.utils.sanitize import sanitize
    from glogarch.core.config_writer import reconcile_secret
    body = await request.json()
    settings = _settings(request)
    name = (body.get("name") or "").strip()
    url = (body.get("url") or "").strip()
    if not url:
        return JSONResponse({"error": "url is required"}, status_code=400)
    # SSRF guard (OWASP A01): refuse link-local / cloud-metadata targets.
    from glogarch.utils.netguard import ssrf_block_reason
    _reason = ssrf_block_reason(url)
    if _reason:
        return JSONResponse({"connected": False, "error": _reason}, status_code=400)
    existing = next((s for s in settings.servers if s.name == name), None)
    auth_token = reconcile_secret(body.get("auth_token"),
                                  existing.auth_token if existing else None)
    username = body.get("username") or (existing.username if existing else None)
    password = reconcile_secret(body.get("password"),
                                existing.password if existing else None)
    verify_ssl = bool(body.get("verify_ssl", False))
    if auth_token:
        auth = httpx.BasicAuth(auth_token, "token")
    else:
        auth = httpx.BasicAuth(username or "", password or "")
    try:
        async with httpx.AsyncClient(verify=verify_ssl, timeout=10.0) as client:
            resp = await client.get(f"{url.rstrip('/')}/api/system", auth=auth,
                                    headers={"Accept": "application/json"})
            if resp.status_code == 200:
                data = resp.json()
                heap = await _fetch_heap_advice(client, url, auth)
                return {"connected": True, "version": data.get("version"),
                        "hostname": data.get("hostname"), "heap": heap}
            if resp.status_code in (401, 403):
                return {"connected": False, "error": "Authentication failed (check token / credentials)"}
            return {"connected": False, "error": f"HTTP {resp.status_code}"}
    except Exception as e:
        return {"connected": False, "error": sanitize(str(e))}


@router.post("/config/servers/{name}/test")
async def test_saved_server(request: Request, name: str):
    """Test connectivity to an already-saved Graylog server (uses stored creds)."""
    import httpx
    from glogarch.utils.sanitize import sanitize
    settings = _settings(request)
    srv = next((s for s in settings.servers if s.name == name), None)
    if not srv:
        return JSONResponse({"error": "Server not found"}, status_code=404)
    if srv.auth_token:
        auth = httpx.BasicAuth(srv.auth_token, "token")
    else:
        auth = httpx.BasicAuth(srv.username or "", srv.password or "")
    try:
        async with httpx.AsyncClient(verify=srv.verify_ssl, timeout=10.0) as client:
            resp = await client.get(f"{srv.url.rstrip('/')}/api/system", auth=auth,
                                    headers={"Accept": "application/json"})
            if resp.status_code == 200:
                data = resp.json()
                heap = await _fetch_heap_advice(client, srv.url, auth)
                return {"connected": True, "version": data.get("version"),
                        "hostname": data.get("hostname"), "heap": heap}
            if resp.status_code in (401, 403):
                return {"connected": False, "error": "Authentication failed (check token / credentials)"}
            return {"connected": False, "error": f"HTTP {resp.status_code}"}
    except Exception as e:
        return {"connected": False, "error": sanitize(str(e))}


# Graylog heap -> API export speed hint (export / schedule dialogs, sizing card).
# Read-only (/api/system/jvm with the server's stored connection), cached so
# opening a dialog does not query Graylog every time.
_API_HEAP_CACHE: dict[str, tuple[float, dict]] = {}
_API_HEAP_TTL_SEC = 600


def _api_mode_in_use(settings, db, server_name: str) -> bool:
    """Is API mode what this server's exports actually use: the default export
    mode, or an enabled export schedule for this server set to API mode."""
    import json as _json
    if (settings.export_mode or "api") == "api":
        return True
    try:
        for s in db.list_schedules():
            if not s.enabled or s.job_type != "export":
                continue
            try:
                cfg = _json.loads(s.config_json or "{}") or {}
            except ValueError:
                cfg = {}
            if settings.get_server(cfg.get("server")).name != server_name:
                continue
            if cfg.get("mode", settings.export_mode) == "api":
                return True
    except Exception as e:
        log.debug("Could not read schedules for the API heap hint", error=str(e))
    return False


@router.get("/servers/api-heap")
async def server_api_heap(request: Request, server: str = ""):
    """The Graylog's -Xmx and roughly how fast an API export can read from it.
    `server` empty = the default server. Never an error status: the hint is
    advisory, so a failure is {"available": false}."""
    import time as _time
    import httpx
    from glogarch.graylog.system import api_export_estimate
    settings = _settings(request)
    if server and not settings.has_server(server):
        return {"available": False, "reason": "unknown_server"}
    try:
        srv = settings.get_server(server or None)
    except ValueError:
        return {"available": False, "reason": "no_server"}
    now = _time.monotonic()
    hit = _API_HEAP_CACHE.get(srv.name)
    if hit and now - hit[0] < _API_HEAP_TTL_SEC:
        est = hit[1]
    else:
        est = None
        auth = (httpx.BasicAuth(srv.auth_token, "token") if srv.auth_token
                else httpx.BasicAuth(srv.username or "", srv.password or ""))
        try:
            async with httpx.AsyncClient(verify=srv.verify_ssl, timeout=5.0) as client:
                r = await client.get(f"{srv.url.rstrip('/')}/api/system/jvm", auth=auth,
                                     headers={"Accept": "application/json"})
                if r.status_code == 200:
                    est = api_export_estimate((r.json().get("max_memory") or {}).get("bytes", 0))
        except Exception as e:
            log.debug("Could not read Graylog heap for the API export hint",
                      server=srv.name, error=str(e))
        if est is None:
            return {"available": False, "server": srv.name, "reason": "unreadable"}
        _API_HEAP_CACHE[srv.name] = (now, est)
    return {"available": True, "server": srv.name, **est,
            "api_in_use": _api_mode_in_use(settings, _db(request), srv.name)}


# --- Graylog Data Node access (beta) ---------------------------------------
# A Data Node's OpenSearch takes only client certificates. These endpoints ask
# the server's Graylog to issue one (POST /api/ca/clientcert, needs an Admin
# account), keep it next to config.yaml (0600) and point the server's
# OpenSearch block at the Data Nodes. The private key never leaves this host
# and is never returned by any endpoint.

def _dn_server(request: Request, name: str):
    settings = _settings(request)
    if not settings.has_server(name):
        return settings, None
    return settings, settings.get_server(name)


@router.get("/config/servers/{name}/datanode")
async def get_server_datanode(request: Request, name: str):
    """Data Nodes Graylog lists for this server + our certificate status."""
    from glogarch.graylog import datanode as dn
    from glogarch.utils.sanitize import sanitize as _san
    settings, srv = _dn_server(request, name)
    if srv is None:
        return JSONResponse({"error": "Server not found"}, status_code=404)
    out = {"status": dn.status(srv.opensearch), "nodes": [], "discovered_hosts": []}
    try:
        nodes = await dn.list_datanodes(srv)
        out["nodes"] = [{"hostname": n.get("hostname"), "status": dn.node_status(n),
                         "address": n.get("transport_address"),
                         "version": n.get("datanode_version"),
                         "cert_valid_until": n.get("cert_valid_until")} for n in nodes]
        out["discovered_hosts"] = dn.opensearch_hosts(nodes)
    except Exception as e:
        out["error"] = _san(str(e))
    out["has_other_opensearch"] = bool(srv.opensearch is not None and srv.opensearch.hosts
                                       and not srv.opensearch.datanode)
    return out


@router.post("/config/servers/{name}/datanode/connect")
async def connect_server_datanode(request: Request, name: str):
    """Issue a client certificate through Graylog, test it, save it."""
    from glogarch.graylog import datanode as dn
    from glogarch.utils.sanitize import sanitize as _san
    body = await request.json() if (await request.body()) else {}
    settings, srv = _dn_server(request, name)
    if srv is None:
        return JSONResponse({"error": "Server not found"}, status_code=404)
    if srv.opensearch is not None and srv.opensearch.hosts and not srv.opensearch.datanode \
            and not body.get("replace_opensearch"):
        return JSONResponse(
            {"error": "This server already has its own OpenSearch connection, which "
                      "connecting the Data Node replaces",
             "code": "replace_opensearch"}, status_code=409)
    hosts = [h for h in (body.get("hosts") or []) if isinstance(h, str) and h.strip()]
    for h in hosts:
        if not h.strip().lower().startswith("https://"):
            return JSONResponse({"error": f"A Data Node address must start with https:// ({h})"},
                                status_code=400)
    try:
        lifetime = int(body.get("lifetime_days") or dn.DEFAULT_LIFETIME_DAYS)
    except (TypeError, ValueError):
        return JSONResponse({"error": "lifetime_days must be a number"}, status_code=400)
    try:
        res = await dn.connect(settings, name, hosts=hosts or None, lifetime_days=lifetime,
                               verify_hostname=bool(body.get("verify_hostname")))
    except Exception as e:
        _audit(request, "datanode_connect_failed", f"server={name} error={_san(str(e))[:200]}")
        return JSONResponse({"error": _san(str(e))}, status_code=400)
    _audit(request, "datanode_connected",
           f"server={name} hosts={','.join(res['hosts'])} principal={res['principal']} "
           f"roles={','.join(res['roles'])} not_after={res['not_after']}")
    return {"status": "connected", **res, "datanode": dn.status(settings.get_server(name).opensearch)}


@router.post("/config/servers/{name}/datanode/renew")
async def renew_server_datanode(request: Request, name: str):
    from glogarch.graylog import datanode as dn
    settings, srv = _dn_server(request, name)
    if srv is None:
        return JSONResponse({"error": "Server not found"}, status_code=404)
    if srv.opensearch is None or not srv.opensearch.datanode:
        return JSONResponse({"error": "Data Node access is not set up for this server"},
                            status_code=400)
    cfg, renewed, err = await dn.ensure_fresh(settings, name, force=True)
    if err or not renewed:
        return JSONResponse({"error": err or "Another renewal of this certificate is in progress"},
                            status_code=400)
    test = await dn.probe(cfg)
    _audit(request, "datanode_cert_renewed", f"server={name} not_after={cfg.cert_not_after}")
    return {"status": "renewed", "test": test, "datanode": dn.status(cfg)}


@router.post("/config/servers/{name}/datanode/test")
async def test_server_datanode(request: Request, name: str):
    from glogarch.graylog import datanode as dn
    settings, srv = _dn_server(request, name)
    if srv is None:
        return JSONResponse({"error": "Server not found"}, status_code=404)
    if srv.opensearch is None or not srv.opensearch.datanode:
        return JSONResponse({"error": "Data Node access is not set up for this server"},
                            status_code=400)
    return {"test": await dn.probe(srv.opensearch), "datanode": dn.status(srv.opensearch)}


@router.post("/config/servers/{name}/datanode/disconnect")
async def disconnect_server_datanode(request: Request, name: str):
    """Revoke our role mapping, delete the PEM files, drop the OpenSearch block.
    Refused while an OpenSearch-direct export of this server is running, and
    while a schedule of this server is set to OpenSearch Direct (it would
    silently become an API export)."""
    import json as _json
    from glogarch.graylog import datanode as dn
    from glogarch.opensearch.exporter import is_os_export_running
    settings, srv = _dn_server(request, name)
    if srv is None:
        return JSONResponse({"error": "Server not found"}, status_code=404)
    if srv.opensearch is None or not srv.opensearch.datanode:
        return JSONResponse({"error": "Data Node access is not set up for this server"},
                            status_code=400)
    if is_os_export_running(name):
        return JSONResponse({"error": f"An OpenSearch Direct export of '{name}' is running, "
                                      "wait for it to finish or cancel it first",
                             "code": "export_already_running"}, status_code=409)
    users = []
    for sch in _db(request).list_schedules():
        try:
            c = _json.loads(sch.config_json) if sch.config_json else {}
        except Exception as e:
            log.debug("Unreadable schedule config while checking Data Node use",
                      schedule=sch.name, error=str(e))
            continue
        if (c.get("mode") or settings.export_mode) == "opensearch" and sch.job_type == "export" \
                and (c.get("server") or settings.default_server) == name:
            users.append(sch.name)
    body = await request.json() if (await request.body()) else {}
    if users and not body.get("confirm"):
        return JSONResponse(
            {"error": "These schedules export this server with OpenSearch Direct and will "
                      "fall back to the Graylog API: " + ", ".join(users),
             "code": "schedules_use_datanode", "schedules": users}, status_code=409)
    res = await dn.disconnect(settings, name)
    _audit(request, "datanode_disconnected",
           f"server={name} revoke_errors={';'.join(res['revoke_errors'])}")
    return {"status": "disconnected", **res}


@router.get("/config/opensearch")
def get_config_opensearch(request: Request):
    """Global OpenSearch config (password masked)."""
    os_cfg = _settings(request).opensearch
    return {
        "hosts": list(os_cfg.hosts),
        "username": os_cfg.username or "",
        "password": _mask(os_cfg.password or ""),
        "verify_ssl": os_cfg.verify_ssl,
    }


@router.post("/config/opensearch")
async def save_config_opensearch(request: Request):
    """Save the global OpenSearch config (password reconciled if masked)."""
    body = await request.json()
    settings = _settings(request)
    from glogarch.core.config_writer import update_config, reconcile_secret
    hosts = [h.strip() for h in body.get("hosts", []) if isinstance(h, str) and h.strip()]
    password = reconcile_secret(body.get("password"), settings.opensearch.password)
    username = body.get("username")
    if username is None:
        username = settings.opensearch.username
    verify_ssl = bool(body.get("verify_ssl", settings.opensearch.verify_ssl))
    # model_copy: client-certificate fields set by hand in config.yaml (the
    # form does not show them) survive a save from the Settings page.
    new_os = settings.opensearch.model_copy(update={
        "hosts": hosts, "username": (username or None),
        "password": (password or None), "verify_ssl": verify_ssl})
    settings.opensearch = new_os
    update_config(_config_path(request),
                  lambda cfg: cfg.update({"opensearch": new_os.model_dump(exclude_none=True)}))
    _audit(request, "config_opensearch_saved", f"hosts={len(hosts)}")
    return {"status": "saved"}


@router.post("/config/general")
async def save_config_general(request: Request):
    """Save export_mode and/or default_server."""
    body = await request.json()
    settings = _settings(request)
    from glogarch.core.config_writer import update_config
    updates: dict = {}
    if "export_mode" in body:
        mode = body["export_mode"]
        if mode not in ("api", "opensearch"):
            return JSONResponse({"error": "export_mode must be 'api' or 'opensearch'"}, status_code=400)
        settings.export_mode = mode
        updates["export_mode"] = mode
    if "default_server" in body:
        ds = (body["default_server"] or "")
        if ds and not any(s.name == ds for s in settings.servers):
            return JSONResponse({"error": "default_server not found"}, status_code=400)
        settings.default_server = ds
        updates["default_server"] = ds
    if updates:
        update_config(_config_path(request), lambda cfg: cfg.update(updates))
    _audit(request, "config_general_saved", str(updates))
    return {"status": "saved", **updates}


@router.get("/config/import-defaults")
def get_config_import_defaults(request: Request):
    """Default restore target for the import dialog (secrets masked).

    The import modal reads this on open and pre-fills the target fields so the
    operator doesn't retype the Graylog host/API URL/token every time.
    """
    ic = _settings(request).import_config
    return {
        "gelf_host": ic.gelf_host or "",
        "gelf_port": ic.gelf_port,
        "gelf_protocol": ic.gelf_protocol or "tcp",
        "target_api_url": ic.target_api_url or "",
        "target_api_token": _mask(ic.target_api_token or ""),
        "target_api_username": ic.target_api_username or "",
        "target_api_password": _mask(ic.target_api_password or ""),
        # Flags so the modal knows a secret default exists even though it's
        # masked (used to decide whether to show the masked placeholder).
        "has_token": bool(ic.target_api_token),
        "has_password": bool(ic.target_api_password),
    }


@router.post("/config/import-defaults")
async def save_config_import_defaults(request: Request):
    """Save the default restore target (secrets reconciled if masked)."""
    body = await request.json()
    settings = _settings(request)
    from glogarch.core.config_writer import update_config, reconcile_secret
    ic = settings.import_config
    # Non-secret fields: take provided value, else keep current.
    if "gelf_host" in body:
        ic.gelf_host = (body.get("gelf_host") or "").strip() or "localhost"
    if body.get("gelf_port"):
        try:
            ic.gelf_port = int(body["gelf_port"])
        except (TypeError, ValueError):
            return JSONResponse({"error": "gelf_port must be an integer"}, status_code=400)
    if body.get("gelf_protocol") in ("tcp", "udp"):
        ic.gelf_protocol = body["gelf_protocol"]
    old_url = ic.target_api_url
    if "target_api_url" in body:
        ic.target_api_url = (body.get("target_api_url") or "").strip()
    if "target_api_username" in body:
        ic.target_api_username = (body.get("target_api_username") or "").strip()
    # Secrets: a masked/empty value keeps the stored secret, with the same two exceptions
    # as target_credentials (what "Test" uses): a typed username + password with an empty
    # token removes the token, and a new URL does not inherit the old server's secrets.
    raw_token = body.get("target_api_token") or ""
    raw_pw = body.get("target_api_password") or ""
    typed_pw = bool(raw_pw) and "***" not in raw_pw
    moved = not _same_url(old_url, ic.target_api_url)
    if moved:
        ic.target_api_token = ""  # nosec B105 - clearing a stored secret, not a hardcoded one
        ic.target_api_password = ""  # nosec B105 - clearing a stored secret, not a hardcoded one
    ic.target_api_token = reconcile_secret(raw_token, ic.target_api_token) or ""
    ic.target_api_password = reconcile_secret(raw_pw, ic.target_api_password) or ""
    if not raw_token.strip() and ic.target_api_username and typed_pw:
        ic.target_api_token = ""  # nosec B105 - clearing a stored secret, not a hardcoded one

    # Persist the whole 'import' section (alias of import_config) atomically.
    section = ic.model_dump()
    update_config(_config_path(request),
                  lambda cfg: cfg.update({"import": section}))
    _audit(request, "config_import_defaults_saved",
           f"api_url={ic.target_api_url} host={ic.gelf_host}")
    return {"status": "saved"}


@router.post("/config/import-defaults/test")
async def test_config_import_defaults(request: Request):
    """Test the restore-target Graylog API from form values (secrets reconciled
    against the stored defaults so a masked field still tests)."""
    import httpx
    from glogarch.utils.sanitize import sanitize
    from glogarch.utils.netguard import ssrf_block_reason
    body = await request.json()
    ic = _settings(request).import_config
    url = (body.get("target_api_url") or "").strip() or (ic.target_api_url or "")
    if not url:
        return JSONResponse({"error": "target_api_url is required"}, status_code=400)
    _reason = ssrf_block_reason(url)
    if _reason:
        return JSONResponse({"connected": False, "error": _reason}, status_code=400)
    token, username, password = target_credentials(body, ic, url)
    if token:
        auth = httpx.BasicAuth(token, "token")
    elif username and password:
        auth = httpx.BasicAuth(username, password)
    else:
        return JSONResponse({"connected": False, "error": "Provide a token or username + password"}, status_code=400)
    try:
        async with httpx.AsyncClient(verify=verify_for_url(_settings(request), url),
                                     timeout=10.0) as client:
            resp = await client.get(f"{url.rstrip('/')}/api/system", auth=auth,
                                    headers={"Accept": "application/json"})
            if resp.status_code == 200:
                data = resp.json()
                return {"connected": True, "version": data.get("version"),
                        "hostname": data.get("hostname")}
            if resp.status_code in (401, 403):
                return {"connected": False, "error": "Authentication failed (check token / credentials)"}
            return {"connected": False, "error": f"HTTP {resp.status_code}"}
    except Exception as e:
        return {"connected": False, "error": sanitize(str(e))}


@router.post("/graylog/flush")
async def flush_target_graylog(request: Request):
    """Non-destructive 'relieve / flush' a wedged target Graylog. NEVER deletes
    data — cycles the write index (deflector) and/or rebuilds index ranges, with
    before/after backpressure snapshots.

    Two contexts, both supported:
      * ``{"server": "<name>"}`` — a configured server (Settings server list).
      * ``{"target_api_url": ..., "target_api_token"/"username"/"password": ...}``
        — an import target (import progress screen); secrets reconciled against
        the stored import defaults so a masked field still works.
    """
    from glogarch.graylog.maintenance import GraylogFlusher
    from glogarch.utils.netguard import ssrf_block_reason
    from glogarch.utils.sanitize import sanitize

    body = await request.json()
    settings = _settings(request)
    index_set_id = (body.get("index_set_id") or "").strip() or None
    do_cycle = body.get("do_cycle", True)
    do_rebuild = body.get("do_rebuild", True)

    server_name = (body.get("server") or "").strip()
    if server_name:
        # get_server() falls back to servers[0] for an unknown name, which would
        # silently flush the WRONG server — validate the name matches exactly.
        srv = next((s for s in settings.servers if s.name == server_name), None)
        if srv is None:
            return JSONResponse({"error": f"Unknown server: {server_name}"}, status_code=404)
        url, token = srv.url, (srv.auth_token or "")
        username, password, verify_ssl = (srv.username or ""), (srv.password or ""), srv.verify_ssl
    else:
        ic = settings.import_config
        url = (body.get("target_api_url") or "").strip() or (ic.target_api_url or "")
        token, username, password = target_credentials(body, ic, url)
        verify_ssl = False

    if not url:
        return JSONResponse({"error": "target_api_url or server is required"}, status_code=400)
    _reason = ssrf_block_reason(url)
    if _reason:
        return JSONResponse({"ok": False, "error": _reason}, status_code=400)
    if not token and not (username and password):
        return JSONResponse({"ok": False, "error": "Provide a token or username + password"},
                            status_code=400)

    flusher = GraylogFlusher(
        api_url=url, api_token=token, api_username=username,
        api_password=password, verify_ssl=verify_ssl,
    )
    try:
        report = await flusher.flush(index_set_id=index_set_id,
                                     do_cycle=bool(do_cycle), do_rebuild=bool(do_rebuild))
    except Exception as e:
        return JSONResponse({"ok": False, "error": sanitize(str(e))}, status_code=500)

    acts = ",".join(a["name"] + ":" + a["status"] for a in report.get("actions", []))
    _audit(request, "graylog_flush",
           f"target={url} index_set={report.get('index_set_id')} actions=[{acts}]")
    return report


@router.post("/config/admin-password")
async def save_admin_password(request: Request):
    """Set or clear the emergency local admin password (authenticated).

    For already-configured (e.g. upgraded) installs to opt into a break-glass
    localadmin. Empty password clears/disables it."""
    body = await request.json()
    pw = body.get("password", "") or ""
    if pw and len(pw) < 8:
        return JSONResponse({"error": "Password must be at least 8 characters"}, status_code=400)
    settings = _settings(request)
    from glogarch.web.passwords import hash_password
    h = await asyncio.to_thread(hash_password, pw) if pw else ""
    settings.web.localadmin_password_hash = h
    from glogarch.core.config_writer import update_config
    update_config(_config_path(request),
                  lambda cfg: cfg.setdefault("web", {}).update({"localadmin_password_hash": h}))
    _audit(request, "admin_password_changed", "localadmin " + ("set" if pw else "cleared"))
    return {"status": "saved", "enabled": bool(pw)}


def _target_creds(request: Request, body: dict):
    """Resolve the import-target Graylog credentials the same way /graylog/flush
    does: a configured server by exact name, else the import defaults reconciled
    with any masked secrets in the body. Returns (url, token, user, pw, verify)
    or raises ValueError with a message for the caller to return as 400/404."""
    settings = _settings(request)
    server_name = (body.get("server") or "").strip()
    if server_name:
        srv = next((s for s in settings.servers if s.name == server_name), None)
        if srv is None:
            raise ValueError(f"Unknown server: {server_name}")
        return (srv.url, srv.auth_token or "", srv.username or "",
                srv.password or "", srv.verify_ssl)
    ic = settings.import_config
    url = (body.get("target_api_url") or "").strip() or (ic.target_api_url or "")
    token, user, pw = target_credentials(body, ic, url)
    if not url:
        raise ValueError("target_api_url or server is required")
    from glogarch.utils.netguard import ssrf_block_reason
    reason = ssrf_block_reason(url)
    if reason:
        raise ValueError(reason)
    if not token and not (user and pw):
        raise ValueError("Provide a token or username + password")
    return url, token, user, pw, False


@router.post("/graylog/index-sets")
async def list_target_index_sets(request: Request):
    """Index sets on the IMPORT TARGET that may be cleared, with index count and
    total size. Graylog's internal event index sets are never listed."""
    from glogarch.graylog.maintenance import GraylogIndexCleaner
    from glogarch.utils.sanitize import sanitize
    body = await request.json()
    try:
        url, token, user, pw, verify = _target_creds(request, body)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    cleaner = GraylogIndexCleaner(api_url=url, api_token=token,
                                  api_username=user, api_password=pw, verify_ssl=verify)
    try:
        return {"index_sets": await cleaner.list_index_sets()}
    except Exception as e:
        return JSONResponse({"error": sanitize(str(e))}, status_code=502)


def _running_imports_into(request: Request, api_url: str) -> list[str]:
    """Job ids of imports still running against the Graylog at `api_url`."""
    import json as _json
    try:
        from glogarch.import_.importer import _import_controls
    except Exception as e:
        log.debug("Import registry unavailable while checking running imports", error=str(e))
        return []
    want = (api_url or "").rstrip("/")
    db = _db(request)
    hits = []
    for jid in list(_import_controls):
        j = db.get_job(jid)
        if not j or j.status.value not in ("running", "pending"):
            continue
        try:
            cfg = _json.loads(j.config_json) if j.config_json else {}
        except Exception as e:
            log.debug("Unreadable import job config while checking the target", job=jid, error=str(e))
            cfg = {}
        if (cfg.get("target_api_url") or "").rstrip("/") == want:
            hits.append(jid)
    return hits


@router.post("/graylog/clear-index-set")
async def clear_target_index_set(request: Request):
    """DESTRUCTIVE. Rotate, then delete every index of ONE index set on the
    import target so an import starts from a known-empty state.

    Guards: the caller must echo back the exact `index_prefix` as `confirm`
    (so a mis-click cannot wipe an index set), Graylog-internal event index sets
    are refused outright, and the freshly created write index is always kept so
    ingestion is not wedged. The action is written to the Operation Audit.
    """
    from glogarch.graylog.maintenance import GraylogIndexCleaner
    from glogarch.utils.sanitize import sanitize
    body = await request.json()
    index_set_id = (body.get("index_set_id") or "").strip()
    confirm = (body.get("confirm") or "").strip()
    if not index_set_id:
        return JSONResponse({"error": "index_set_id is required"}, status_code=400)
    try:
        url, token, user, pw, verify = _target_creds(request, body)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    # Another admin's restore may be writing into this Graylog right now;
    # clearing would delete what it has already imported. Refuse before
    # touching the target at all.
    busy = _running_imports_into(request, url)
    if busy:
        return JSONResponse(
            {"error": f"An import into this Graylog is running (job {busy[0][:8]}). "
                      f"Clearing now would delete what it has written. Wait for it to "
                      f"finish, or cancel it first.",
             "code": "import_running", "jobs": busy}, status_code=409)

    cleaner = GraylogIndexCleaner(api_url=url, api_token=token,
                                  api_username=user, api_password=pw, verify_ssl=verify)
    try:
        sets = await cleaner.list_index_sets()
        target = next((x for x in sets if x["id"] == index_set_id), None)
        if target is None:
            return JSONResponse(
                {"error": "That index set cannot be cleared (unknown, or a "
                          "Graylog-internal event index set)."}, status_code=400)
        if confirm != target["index_prefix"]:
            return JSONResponse(
                {"error": f"Confirmation does not match. Type the index prefix "
                          f"'{target['index_prefix']}' to confirm."}, status_code=400)
        report = await cleaner.clear_index_set(index_set_id)
    except Exception as e:
        return JSONResponse({"error": sanitize(str(e))}, status_code=500)

    _audit(request, "graylog_index_set_cleared",
           f"prefix={report['index_prefix']} deleted={report['deleted_count']} "
           f"bytes_freed={report['bytes_freed']}")
    return report


@router.get("/setup/status")
def setup_status(request: Request):
    """First-run wizard state. Public (read-only booleans)."""
    settings = _settings(request)
    return {
        "configured": not _is_unconfigured(settings),
        "has_admin_password": bool(settings.web.localadmin_password_hash),
    }


@router.post("/setup/admin-password")
async def setup_admin_password(request: Request):
    """First-run ONLY: set the localadmin password and open an authenticated
    session so the rest of the wizard can use the normal /api/config/* endpoints.

    Gated on authz.setup_open: granted only by GET /setup on a box without a server
    and without an admin password. The local admin password is the LAST wizard step,
    so by the time it runs a Graylog server already exists; gating on
    _is_unconfigured (servers empty) would wrongly reject it. Setting the password
    ends that right, for every browser that had it."""
    from glogarch.web.authz import close_setup, mark_authenticated, setup_open
    if not setup_open(request.session, _settings(request)):
        return JSONResponse({"error": "Setup already completed"}, status_code=403)
    body = await request.json()
    pw = body.get("password", "") or ""
    if len(pw) < 8:
        return JSONResponse({"error": "Password must be at least 8 characters"}, status_code=400)
    settings = _settings(request)
    from glogarch.web.passwords import hash_password
    h = await asyncio.to_thread(hash_password, pw)
    if not setup_open(request.session, settings):       # another browser was faster
        return JSONResponse({"error": "Setup already completed"}, status_code=403)
    settings.web.localadmin_password_hash = h
    from glogarch.core.config_writer import update_config
    update_config(_config_path(request),
                  lambda cfg: cfg.setdefault("web", {}).update({"localadmin_password_hash": h}))
    # Password set (the wizard's last input) → authenticate as the local admin
    # and close the pre-auth setup window.
    close_setup(request.session)
    mark_authenticated(request.session, "localadmin")
    request.session["emergency_mode"] = True
    _audit(request, "setup_admin_password", "First-run admin password set")
    return {"status": "ok"}


# ============================================================
# Reports (beta) — Graylog dashboard → PDF, branded, scheduled, emailed
# ============================================================

_REPORT_SECRET_KEYS = {"graylog_web_password"}
_reports_running: set = set()  # report names currently generating (concurrency guard)


def _report_public(rec: dict) -> dict:
    import json as _json
    cfg = {}
    try:
        cfg = _json.loads(rec.get("config_json") or "{}")
    except Exception:
        cfg = {}
    for k in _REPORT_SECRET_KEYS:
        if cfg.get(k):
            cfg[k] = _mask(cfg[k])
    return {
        "id": rec["id"], "name": rec["name"], "enabled": bool(rec["enabled"]),
        "last_run_at": rec.get("last_run_at"), "config": cfg,
    }


@router.get("/reports")
def list_reports(request: Request):
    db = _db(request)
    return {"items": [_report_public(r) for r in db.list_reports()]}


@router.post("/reports")
async def save_report(request: Request):
    import json as _json
    import sqlite3
    from glogarch.core.config_writer import reconcile_secret
    body = await request.json()
    name = (body.get("name") or "").strip()
    if not name:
        return JSONResponse({"error": "name is required"}, status_code=400)
    db = _db(request)
    # Identity is the stable numeric id, so the NAME can be edited freely. When
    # editing, `id` is present → update that row (rename-capable). When creating,
    # the name must be free.
    report_id = body.get("id")
    old_rec = db.get_report_by_id(int(report_id)) if report_id else None
    old_cfg = {}
    if old_rec:
        try:
            old_cfg = _json.loads(old_rec.get("config_json") or "{}")
        except Exception:
            old_cfg = {}
    else:
        # Creating (or the id vanished): the target name must not already exist.
        if db.get_report(name):
            return JSONResponse({"error": f"A report named '{name}' already exists."},
                                status_code=409)
    cfg = dict(body.get("config") or {})
    # reconcile masked secrets against stored values
    for k in _REPORT_SECRET_KEYS:
        cfg[k] = reconcile_secret(cfg.get(k), old_cfg.get(k))
    cfg_json = _json.dumps(cfg, ensure_ascii=False)
    # a client that does not send it keeps the stored state (never re-enables a disabled report)
    enabled = bool(body["enabled"]) if "enabled" in body else (bool(old_rec["enabled"]) if old_rec else True)
    old_name = old_rec["name"] if old_rec else None
    try:
        if old_rec:
            db.update_report(int(report_id), name, cfg_json, enabled)
        else:
            db.save_report(name, cfg_json, enabled)
    except sqlite3.IntegrityError:
        return JSONResponse({"error": f"A report named '{name}' already exists."},
                            status_code=409)
    sched = getattr(request.app.state, "scheduler", None)
    if sched:
        try:
            # On rename, drop the old cron job before (re)registering the new name.
            if old_name and old_name != name:
                sched.remove_report(old_name)
            sched.apply_report(name)
        except Exception as e:
            log.warning("Report cron registration failed — saved schedule will NOT fire until restart", error=str(e))
    _audit(request, "report_saved", f"report={name}")
    return {"status": "saved", "name": name}


@router.post("/reports/{name}/enabled")
async def set_report_enabled(request: Request, name: str):
    """The switch in the report list: on = its schedule runs; off = it
    does not (Generate now still works). Registered / removed in the scheduler at once."""
    body = await request.json() or {}
    if not isinstance(body.get("enabled"), bool):
        return JSONResponse({"error": "enabled: true or false"}, status_code=400)
    db = _db(request)
    if not db.set_report_enabled(name, body["enabled"]):
        return JSONResponse({"error": "Report not found"}, status_code=404)
    sched = getattr(request.app.state, "scheduler", None)
    if sched:
        try:
            sched.apply_report(name)      # removes the job first; adds it back only when enabled
        except Exception as e:
            log.warning("Report schedule could not be updated - takes effect after a restart", error=str(e))
    _audit(request, "report_enabled" if body["enabled"] else "report_disabled", f"report={name}")
    return {"status": "enabled" if body["enabled"] else "disabled", "name": name}


@router.delete("/reports/{name}")
def delete_report(request: Request, name: str):
    db = _db(request)
    if not db.get_report(name):
        return JSONResponse({"error": "Report not found"}, status_code=404)
    db.delete_report(name)
    sched = getattr(request.app.state, "scheduler", None)
    if sched:
        try:
            sched.remove_report(name)
        except Exception as e:
            log.warning("Report schedule could not be removed from the scheduler - it may still fire until restart", error=str(e))
    _audit(request, "report_deleted", f"report={name}")
    return {"status": "deleted", "name": name}


@router.get("/reports/dashboards")
async def report_dashboards(request: Request, server: str = Query(default="")):
    """List Graylog dashboards for the report content picker."""
    settings = _settings(request)
    try:
        srv = settings.get_server(server or None)
    except Exception:
        return {"items": []}
    from glogarch.report import graylog_data
    items = await graylog_data.list_dashboards(srv)
    return {"items": items}


@router.get("/reports/dashboard-tabs")
async def report_dashboard_tabs(request: Request, server: str = Query(default=""),
                                id: str = Query(default="")):
    """List a dashboard's tabs for the report tab picker."""
    settings = _settings(request)
    try:
        srv = settings.get_server(server or None)
    except Exception:
        return {"items": []}
    if not id:
        return {"items": []}
    from glogarch.report import graylog_data
    items = await graylog_data.list_dashboard_tabs(srv, id)
    return {"items": items}


@router.get("/reports/status")
def report_status(request: Request):
    """Beta capability check — is the PDF render engine available?"""
    ok = True
    detail = ""
    try:
        import playwright  # noqa: F401
    except Exception as e:
        ok = False
        detail = f"playwright not installed: {e}"
    return {"beta": True, "render_engine": ok, "detail": detail}


@router.post("/reports/{name}/generate")
async def generate_report_now(request: Request, name: str):
    import json as _json
    db = _db(request)
    settings = _settings(request)
    rec = db.get_report(name)
    if not rec:
        return JSONResponse({"error": "Report not found"}, status_code=404)
    cfg = {}
    try:
        cfg = _json.loads(rec.get("config_json") or "{}")
    except Exception as e:
        log.warning("Report config_json could not be parsed", error=str(e))
    cfg["name"] = name

    # Optional ONE-OFF time range for this run only. It rides on the cfg dict
    # (a fresh parse of config_json), so it is never written back to the
    # report — the next scheduled run uses the saved settings unchanged.
    adhoc_note = ""
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}
    a_from, a_to = (body.get("time_from") or "").strip(), (body.get("time_to") or "").strip()
    if a_from or a_to:
        if not (a_from and a_to):
            return JSONResponse({"error": "Both time_from and time_to are required for a one-off range"},
                                status_code=400)
        from glogarch.report.generator import _parse_local
        tz = datetime.now().astimezone().tzinfo
        f, t = _parse_local(a_from, tz), _parse_local(a_to, tz)
        if not f or not t:
            return JSONResponse({"error": "Invalid time_from/time_to (use YYYY-MM-DDTHH:MM)"},
                                status_code=400)
        if t <= f:
            return JSONResponse({"error": "time_to must be after time_from"}, status_code=400)
        if (t - f).days > 400:
            return JSONResponse({"error": "One-off range too wide (max 400 days)"}, status_code=400)
        cfg["_adhoc_from"], cfg["_adhoc_to"] = f.isoformat(), t.isoformat()
        adhoc_note = f" | one-off range {f:%Y-%m-%d %H:%M} → {t:%Y-%m-%d %H:%M}"

    # Guard against duplicate concurrent generations of the same report (double
    # clicks / overlapping runs) each spawning a heavy Chromium process.
    if name in _reports_running:
        return JSONResponse({"error": "already running"}, status_code=409)
    _reports_running.add(name)

    def _run():
        from glogarch.report import generator
        from glogarch.utils.sanitize import sanitize
        from glogarch.core.models import JobRecord, JobType, JobStatus
        import uuid as _uuid
        from datetime import datetime as _dt
        job_id = str(_uuid.uuid4())
        try:
            db.create_job(JobRecord(id=job_id, job_type=JobType.REPORT, status=JobStatus.RUNNING,
                                    source="manual:report", started_at=_dt.utcnow()))
        except Exception:
            job_id = None
        try:
            _res = asyncio.run(generator.generate_report(db, settings, cfg, triggered_by="manual", job_id=job_id))
            _units = int((_res or {}).get("units", 0) or 0)
            _note = f"report={name}{adhoc_note}"
            if (_res or {}).get("email_error"):
                _note += f" | ⚠ Email failed: {_res['email_error']}"
            elif (_res or {}).get("emailed"):
                _note += " | Email sent"
            if job_id:
                db.update_job(job_id, status=JobStatus.COMPLETED, completed_at=_dt.utcnow(),
                              progress_pct=100.0, messages_done=_units, messages_total=_units,
                              error_message=_note)
        except Exception as e:
            if job_id:
                try:
                    db.update_job(job_id, status=JobStatus.FAILED, completed_at=_dt.utcnow(),
                                  error_message=sanitize(str(e)))
                except Exception as e:
                    log.warning("Report job FAILED-status write failed — job stuck 'running'", error=str(e))
            try:
                db.record_report_history(name, "", "", 0, "failed", sanitize(str(e)),
                                         triggered_by="manual")
            except Exception as e:
                log.warning("Report failure history record failed — failure leaves no trace", error=str(e))
        finally:
            _reports_running.discard(name)

    asyncio.get_event_loop().run_in_executor(None, _run)
    _audit(request, "report_generate", f"report={name}")
    return {"status": "started"}


@router.get("/reports/history")
def report_history(request: Request, limit: int = Query(default=50)):
    db = _db(request)
    return {"items": db.list_report_history(limit=limit)}


@router.get("/reports/history/{hist_id}/download")
def report_download(request: Request, hist_id: int):
    from fastapi.responses import FileResponse
    db = _db(request)
    rec = db.get_report_history_entry(hist_id)
    if not rec or not rec.get("file_path"):
        return JSONResponse({"error": "Not found"}, status_code=404)
    # an AI-chat-only login downloads only the summary PDFs it made itself
    if session_access(request.session, _settings(request)) == ACCESS_AI and not (
            rec.get("report_name") == "ai-summary"
            and rec.get("triggered_by") == f"ai:{request.session.get('username', '')}"):
        return JSONResponse({"error": "Not found"}, status_code=404)
    # A01 (Broken Access Control) defense-in-depth: only ever serve files that
    # resolve to inside the reports directory — never an arbitrary path, even if
    # a DB row were tampered with.
    reports_dir = (Path(_settings(request).export.base_path) / "reports").resolve()
    try:
        p = Path(rec["file_path"]).resolve()
        p.relative_to(reports_dir)
    except (ValueError, OSError):
        return JSONResponse({"error": "Not found"}, status_code=404)
    if not p.is_file():
        return JSONResponse({"error": "File missing"}, status_code=404)
    _audit(request, "report_downloaded", f"report={rec.get('report_name')} file={rec.get('filename') or p.name}")
    # Force download (no inline rendering).
    return FileResponse(str(p), media_type="application/pdf",
                        filename=rec.get("filename") or p.name,
                        content_disposition_type="attachment")
