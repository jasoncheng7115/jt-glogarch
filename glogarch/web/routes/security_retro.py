# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Look back in the archives (added 1.53): the archive index and the questions asked of it."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from glogarch.archive import index_builder
from glogarch.security import retro_run
from glogarch.security.retro import InputError
from glogarch.security.threat_intel import FEEDS
from glogarch.web.routes.api import _audit, _config_path, _db, _settings

router = APIRouter()


@router.get("/security/retro")
def overview(request: Request):
    settings, db = _settings(request), _db(request)
    cur = retro_run.current()
    return {"index": index_builder.status(settings, db), "auto": settings.security.retro_auto,
            "ti_enabled": settings.security.ti_enabled, "current": cur.view() if cur else None, "history": db.list_retro()}


@router.get("/security/retro/{rid}")
def one(request: Request, rid: int):
    r = _db(request).get_retro(rid)
    if r is None:
        return JSONResponse({"error": "This look back is no longer kept"}, status_code=404)
    r["result"].pop("reported", None)
    for v in r["result"]["values"]:
        v["feeds"] = [FEEDS[f]["name"] if f in FEEDS else f for f in v["feeds"]]
    return r


@router.post("/security/retro")
async def ask(request: Request):
    body = await request.json() or {}
    settings, db, by = _settings(request), _db(request), request.session.get("username", "") or "admin"
    try:
        if body.get("mode") == "feeds":
            lb = retro_run.start_feeds(settings, db, by)
        else:
            text = body.get("values")
            if not isinstance(text, str) or len(text) > 60_000:
                return JSONResponse({"error": "Enter at least one address, domain, account or file hash"}, status_code=400)
            lb = retro_run.start_values(settings, db, text, by)
    except retro_run.Busy as e:
        return JSONResponse({"error": str(e)}, status_code=409)
    except (InputError, ValueError) as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    _audit(request, "security_lookback", f"mode={lb.mode} values={lb.wanted.asked.count(chr(10)) + 1 if lb.wanted.asked else 0}")
    return {"status": "running"}


@router.post("/security/retro/cancel")
def cancel(request: Request):
    cur = retro_run.current()
    if cur is not None and cur.status == "running":
        cur.cancel.set()
        _audit(request, "security_lookback_cancel", "")
    return {"status": "ok"}


@router.post("/security/retro/settings")
async def save(request: Request):
    body = await request.json() or {}
    settings = _settings(request)
    new = {}
    for key, name in (("index", "archive_index"), ("auto", "retro_auto")):
        if key in body:
            if not isinstance(body[key], bool):
                return JSONResponse({"error": f"{key} must be true or false"}, status_code=400)
            new[name] = body[key]
    from glogarch.core.config_writer import update_config
    sec = settings.security.model_copy(update=new)

    def _mut(cfg):
        cfg["security"] = sec.model_dump()
    update_config(_config_path(request), _mut)
    settings.security = sec
    sched = getattr(request.app.state, "scheduler", None)
    if sched is not None:
        sched.apply_security_schedule()
    _audit(request, "security_lookback_settings", " ".join(f"{k}={v}" for k, v in new.items()))
    return {"status": "saved"}


@router.post("/security/retro/index/clear")
def clear_index(request: Request):
    """Deletes the index (never an archive); it is built again when it is turned on."""
    settings = _settings(request)
    if settings.security.archive_index or index_builder.state["running"]:
        return JSONResponse({"error": "Turn the archive index off before deleting it"}, status_code=409)
    index_builder.index_of(settings).clear()
    _audit(request, "security_lookback_index_clear", "")
    return {"status": "ok"}
