# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Blind spots of the detections (added 1.52): checked when an administrator asks; and rule upkeep (1.60)."""
from __future__ import annotations

import asyncio
import threading
from datetime import datetime

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from glogarch.integrations.ipam_assets import inventory
from glogarch.security import blindspots as B
from glogarch.security.coverage import detector_rows
from glogarch.security.fieldmap import FieldMap
from glogarch.security.upkeep import upkeep
from glogarch.utils.logging import get_logger
from glogarch.web.routes.api import _audit, _db, _settings

log = get_logger("web.security.blindspots")
router = APIRouter()

_lock = threading.Lock()
_run: dict = {"status": ""}
_task: asyncio.Task | None = None       # the event loop keeps only weak references to tasks


async def _check(run: dict, settings, server, db) -> None:
    from glogarch.graylog.client import GraylogClient
    from glogarch.graylog.system import SystemMonitor
    from glogarch.ratelimit.limiter import RateLimiter
    from glogarch.security.graylog_fetch import make_group_fetch
    from glogarch.security.runner import _under_pressure
    cfg = settings.security
    try:
        async with GraylogClient(server, RateLimiter(settings.rate_limit)) as c:
            async def progress(i, n):
                run["done"], run["total"] = i, n
                busy = _under_pressure(await SystemMonitor(c).get_health(), settings.export.jvm_memory_hard_pct)
                if busy:
                    raise RuntimeError(f"Blind spot check stopped: {busy}")
            now = datetime.utcnow()
            fm = FieldMap.from_config(cfg.field_map)
            raw = await B.collect(make_group_fetch(c), fm, now, exclude=cfg.exclude_query, progress=progress)
        hits = db.rule_last_hits()
        rules = [(d, r, max(filter(None, (hits.get(d), r.get("last_hit_at"))), default=None))
                 for d, r in [(f"corr:{x['id']}", x) for x in db.list_corr_rules(enabled_only=True)]
                 + [(f"sigma:{x['id']}", x) for x in db.list_sigma_rules(enabled_only=True)]]
        res = B.judge(raw, detector_rows(cfg), db.list_security_assets(), rules, now, inventory(settings, db))
        if res["source_count"] == 0 and res["errors"]:
            raise RuntimeError(res["errors"][0])       # an older result is worth more than an empty one
        db.save_blind_check(server.name, run["by"], res)
        run["status"] = "done"
    except Exception as e:
        log.warning("Blind spot check failed", server=server.name, error=str(e))
        run["error"], run["status"] = str(e)[:400] or type(e).__name__, "error"
    except asyncio.CancelledError:          # the service is stopping
        run["status"] = "error"
        raise


@router.get("/security/upkeep")
def rule_upkeep(request: Request):
    return upkeep(_db(request), _settings(request).security)


@router.get("/security/blindspots")
def blindspots(request: Request):
    settings = _settings(request)
    try:
        name = settings.get_server(settings.security.server or None).name
    except ValueError:
        name = ""
    view = {k: v for k, v in _run.items() if k != "by"} if _run["status"] else None
    return {"last": _db(request).get_blind_check(name), "current": view}


@router.post("/security/blindspots/check")
async def check_now(request: Request):
    global _run, _task
    settings, db = _settings(request), _db(request)
    try:
        server = settings.get_server(settings.security.server or None)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    with _lock:
        if _run["status"] == "running":
            return JSONResponse({"error": "A blind spot check is already running"}, status_code=409)
        run = _run = {"status": "running", "done": 0, "total": B.STEPS, "by": request.session.get("username", "")}
        _task = asyncio.create_task(_check(run, settings, server, db))
    _audit(request, "security_blind_check", f"server={server.name}")
    return {"status": "running"}
