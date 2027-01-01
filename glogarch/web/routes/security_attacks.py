# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""The Attacks tab: open incidents by external address and how far each attacker got (1.66)."""
from __future__ import annotations

import asyncio
import threading
from datetime import datetime

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from glogarch.security import campaign
from glogarch.security.blocking import blocked_until
from glogarch.security.outcome import DETECTORS as WITH_OUTCOME
from glogarch.security.runner import _ipam_nets
from glogarch.utils.logging import get_logger
from glogarch.web.routes.api import _audit, _db, _settings

log = get_logger("web.attacks")
router = APIRouter()
MAX_LISTED = 300        # addresses sent to the page; the ones to look at come first
MAX_ITEMS = 50          # incidents listed for one address
MAX_CHECK_ALL = 240     # incidents one click looks up, campaign.MAX_CHECK at a time
_checking = threading.Lock()
_progress: dict = {}


def _view(request: Request) -> dict:
    settings, db = _settings(request), _db(request)
    return campaign.overview(db, settings, nets=_ipam_nets(settings, db))


@router.get("/security/attacks")
def attacks(request: Request):
    d = _view(request)
    rows, active = d["attackers"], _db(request).active_blocks(datetime.utcnow())
    d["total"], d["attackers"] = len(rows), rows[:MAX_LISTED]
    for g in d["attackers"]:
        g["blocked_until"] = blocked_until(g["address"], active)
        g["more"], g["incidents"] = max(0, len(g["incidents"]) - MAX_ITEMS), g["incidents"][:MAX_ITEMS]
    return {**d, "lookback_hours": campaign.LOOKBACK_HOURS, "checking": _checking.locked(), "progress": dict(_progress)}


@router.post("/security/attacks/check")
async def check(request: Request):
    """Reads the outcome of open incidents that have none yet: a few searches in Graylog for each batch."""
    settings, db = _settings(request), _db(request)
    if not _checking.acquire(blocking=False):
        return JSONResponse({"error": "The results are already being looked up"}, status_code=409)
    try:
        rows, _ = campaign.open_incidents(db, "")
        todo = [r for r in rows if r["detector"] in WITH_OUTCOME and not (r.get("metrics") or {}).get("outcome")]
        todo.sort(key=lambda r: r["last_seen"], reverse=True)
        todo = todo[:MAX_CHECK_ALL]
        _progress.clear()
        _progress.update(total=len(todo), done=0, errors=[])
        _audit(request, "security_outcomes_checked", f"incidents={len(todo)}")
    except Exception:
        _checking.release()
        raise

    def _work():
        try:
            for k in range(0, len(todo), campaign.MAX_CHECK):
                r = asyncio.run(campaign.check_outcomes(settings, db, todo[k:k + campaign.MAX_CHECK]))
                _progress["done"] = k + len(todo[k:k + campaign.MAX_CHECK])
                _progress["errors"] = [*_progress["errors"], *r["errors"]][:5]
                if r["errors"] and not r["checked"]:
                    break       # Graylog does not answer: the rest would only wait for the same
        except Exception as e:
            log.warning("Outcomes not looked up", error=str(e))
            _progress["errors"] = [*_progress["errors"], str(e)[:200]][:5]
        finally:
            _checking.release()

    try:
        asyncio.get_running_loop().run_in_executor(None, _work)
    except Exception:
        _checking.release()
        raise
    return JSONResponse({"status": "running", "total": len(todo)}, status_code=202)


@router.post("/security/attacks/close")
async def close(request: Request):
    """Closes the incidents a person saw as closable, as far as they still are: one that got an
    answer or a login since then stays open."""
    try:
        body = await request.json()
    except ValueError:
        body = {}
    ids = (body or {}).get("ids") if isinstance(body, dict) else None
    if not isinstance(ids, list) or not ids or len(ids) > campaign.MAX_CLOSE or not all(type(i) is int for i in ids):
        return JSONResponse({"error": "No incidents given"}, status_code=400)
    user, db = request.session.get("username", ""), _db(request)
    can = set((await asyncio.get_running_loop().run_in_executor(None, _view, request))["closable"])
    done = [i for i in dict.fromkeys(ids) if i in can and db.set_security_status(i, "closed", user)]
    if done:
        _audit(request, "security_incident_status",
               f"incidents={len(done)} status=closed reason=no_success ids={','.join(map(str, done))}"[:900])
    return {"closed": len(done), "kept": len(set(ids)) - len(done)}
