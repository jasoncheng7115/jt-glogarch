# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Closing the incidents that are over, with a reason each (1.68, security/settle.py)."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from glogarch.security import settle
from glogarch.web.routes.api import _audit, _db, _settings

router = APIRouter()
MAX_LISTED = 200        # of each reason; the counts are of all of them


@router.get("/security/settle")
def preview(request: Request):
    """What would be closed and why, what stays and why. Changes nothing."""
    settings, db = _settings(request), _db(request)
    p = settle.plan(db, settings)
    groups = []
    for reason in settle.REASONS:
        items = [i for i in p["close"] if i["reason"] == reason]
        if items:
            groups.append({"reason": reason, "count": len(items), "ids": [i["id"] for i in items],
                           "items": items[:MAX_LISTED]})
    return {"open": p["open"], "days": p["days"], "auto": settings.security.settle_auto, "groups": groups,
            "lookup": len(p["lookup"]), "keep": p["keep"], "batches": db.settled_batches()}


@router.post("/security/settle")
async def close(request: Request):
    """Closes the incidents a person was shown, as far as the plan still names them."""
    try:
        body = await request.json()
    except ValueError:
        body = {}
    ids = body.get("ids") if isinstance(body, dict) else None
    if not isinstance(ids, list) or not ids or not all(type(i) is int for i in ids):
        return JSONResponse({"error": "No incidents given"}, status_code=400)
    settings, db, user = _settings(request), _db(request), request.session.get("username", "")
    want = set(ids)

    def _work():
        items = [i for i in settle.plan(db, settings)["close"] if i["id"] in want]
        return items, settle.settle(db, items, user)

    items, done = await asyncio.get_running_loop().run_in_executor(None, _work)
    if done:
        _audit(request, "security_incidents_settled", settle.audit_text(items, done))
    return {"closed": len(done), "kept": len(want) - len(done)}


@router.post("/security/settle/undo")
async def undo(request: Request):
    """Opens again what was closed together at one time."""
    try:
        body = await request.json()
    except ValueError:
        body = {}
    at = body.get("at") if isinstance(body, dict) else None
    if not isinstance(at, str) or not at:
        return JSONResponse({"error": "No incidents given"}, status_code=400)
    n = _db(request).unsettle_batch(at, request.session.get("username", ""))
    if n:
        _audit(request, "security_incidents_reopened", f"incidents={n} closed_at={at[:20]}")
    return {"opened": n}
