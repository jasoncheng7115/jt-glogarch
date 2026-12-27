# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""AI threat hunt (added 1.55): what the hunts found, start / stop one, and people's answers."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from glogarch.security import hunt as H
from glogarch.utils.logging import get_logger
from glogarch.web.routes.api import _audit, _db, _settings

log = get_logger("web.security.hunt")
router = APIRouter()
_tasks: set[asyncio.Task] = set()           # the event loop keeps only weak references to tasks


def _err(msg: str, code: int = 400) -> JSONResponse:
    return JSONResponse({"error": msg}, status_code=code)


async def _body(request: Request) -> dict:
    try:
        b = await request.json()
    except ValueError:
        return {}
    return b if isinstance(b, dict) else {}


@router.get("/security/hunts")
def list_hunts(request: Request):
    s = _settings(request)
    return {"hunts": _db(request).list_hunts(), "running": H.progress(), "unavailable": H.blocked(s),
            "enabled": s.security.hunt_enabled, "cron": s.security.hunt_cron}


@router.get("/security/hunts/{hid}")
def one_hunt(request: Request, hid: int):
    from glogarch.web.routes.security import _graylog_search_url
    h = _db(request).get_hunt(hid)
    if h is None:
        return _err("This hunt is no longer kept", 404)
    r, settings, to = h["result"], _settings(request), datetime.fromisoformat(h["ran_at"].rstrip("Z"))
    urls: dict[str, str] = {}               # a finding opens the search of its lead, else of its first step
    for lead in r["leads"]:
        lead["url"] = _graylog_search_url(settings, h["server"], lead["query"], to - timedelta(hours=H.HOURS), to)
        urls.setdefault(lead["value"].lower(), lead["url"])
    for st in r["steps"]:
        if st.get("query"):
            st["url"] = _graylog_search_url(settings, h["server"], st["query"], st["from"], st["to"])
            urls.setdefault(str(st["value"]).lower(), st["url"])
    r["findings"] = [{**f, "url": urls.get(f["subject"].lower(), ""), "answer": h["marks"].get(str(n))}
                     for n, f in enumerate(r["findings"])]
    h.pop("marks")
    return h


@router.post("/security/hunts")
async def start_hunt(request: Request):
    settings, db = _settings(request), _db(request)
    user = request.session.get("username", "")
    why = H.blocked(settings)
    if why:
        return _err(why)
    from glogarch.ai import llm
    why = llm.limits_left(settings.ai, settings.ai.llm(), db, user)
    if why:
        return _err(why, 429)
    b = await _body(request)
    lang = b.get("lang") if b.get("lang") in ("en", "zh-TW", "ja") else "en"
    try:
        H.begin()
    except H.Busy as e:
        return _err(str(e), 409)
    _audit(request, "security_hunt_started", f"lang={lang}")
    # its own thread and event loop: a search or a database write must not hold up the pages
    task = asyncio.create_task(asyncio.to_thread(
        lambda: asyncio.run(H.hunt(settings, db, lang=lang, trigger="manual", username=user))))
    _tasks.add(task)
    task.add_done_callback(_done)
    return JSONResponse({"status": "running"}, status_code=202)


def _done(task: asyncio.Task) -> None:
    _tasks.discard(task)
    if not task.cancelled() and task.exception():
        log.warning("Threat hunt was not stored", error=str(task.exception())[:300])


@router.post("/security/hunts/stop")
def stop_hunt(request: Request):
    if not H.stop():
        return _err("No hunt is collecting evidence", 409)
    _audit(request, "security_hunt_stopped", "")
    return {"status": "stopping"}


@router.post("/security/hunts/{hid}/findings/{n}")
async def answer(request: Request, hid: int, n: int):
    """`mark`: useful / harmless, or "" to take the answer back."""
    b = await _body(request)
    mark = b.get("mark")
    if mark not in (*H.MARKS, ""):
        return _err("Unknown answer")
    said = {"mark": mark, "note": " ".join(str(b.get("note") or "").split())[:300],
            "by": request.session.get("username", ""), "at": datetime.utcnow().isoformat(timespec="seconds")}
    if not _db(request).mark_hunt(hid, n, said if mark else None):
        return _err("Finding not found", 404)
    _audit(request, "security_hunt_answer", f"hunt={hid} finding={n + 1} answer={mark or 'cleared'}")
    return {"status": "saved"}
