# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Decoy names proposed by the LLM (added 1.71). A proposal is kept in memory for the account that asked
for it and stored nowhere; the page puts a picked name into the form, and saving the form is a step of
its own."""
from __future__ import annotations

import asyncio
import time

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from glogarch.security import decoy_draft as D
from glogarch.utils.logging import get_logger
from glogarch.web.routes.api import _audit, _db, _settings
from glogarch.web.routes.security_corr import _draft_blocked, _err, _user

log = get_logger("web.security.decoys")
router = APIRouter()

# one per account: {state: running|done|failed, step, started, result, error, task}
_jobs: dict[str, dict] = {}
MAX_RUNNING = 2             # on the whole site: each one counts names over 30 days of Graylog


@router.get("/security/decoys/draft")
def get_draft(request: Request):
    d = _jobs.get(_user(request)) or {"state": "none"}
    out = {k: v for k, v in d.items() if k not in ("task", "started")}
    if "started" in d:
        out["seconds"] = int(time.monotonic() - d["started"])
    return {**out, "unavailable": _draft_blocked(_settings(request))}


@router.post("/security/decoys/draft")
async def start_draft(request: Request):
    settings, db, user = _settings(request), _db(request), _user(request)
    why = _draft_blocked(settings)
    if why:
        return _err(why)
    from glogarch.ai import llm
    why = llm.limits_left(settings.ai, settings.ai.llm(), db, user)
    if why:
        return _err(why, 429)
    body = await request.json() or {}
    if (_jobs.get(user) or {}).get("state") == "running":
        return _err("A draft is already being written", 409)
    if sum(1 for d in _jobs.values() if d["state"] == "running") >= MAX_RUNNING:
        return _err("Other drafts are being written at the moment, try again in a few minutes", 429)
    lang = body.get("lang") if body.get("lang") in ("en", "zh-TW", "ja") else "en"
    have = body.get("decoys") if isinstance(body.get("decoys"), dict) else None
    job = {"state": "running", "step": "names", "started": time.monotonic(), "result": None, "error": ""}

    async def work():
        try:
            res = await D.draft(settings, db, have=have, lang=lang, username=user, progress=lambda st: job.update(step=st))
            job.update(state="done", result=res)
        except D.DraftError as e:
            job.update(state="failed", error=str(e))
        except asyncio.CancelledError:
            job.update(state="none")
            raise
        except Exception as e:
            log.warning("Decoy names not proposed", error=str(e)[:300])
            job.update(state="failed", error=f"The draft failed: {str(e)[:200]}")

    _jobs[user] = job
    _audit(request, "security_decoys_drafted", f"lang={lang}")
    job["task"] = asyncio.create_task(work())
    return JSONResponse({"state": "running"}, status_code=202)


@router.post("/security/decoys/draft/cancel")
async def cancel_draft(request: Request):
    """Stops the caller's proposals, or forgets finished ones."""
    d = _jobs.pop(_user(request), None)
    if d and d["state"] == "running":
        d["task"].cancel()
        _audit(request, "security_decoys_draft_stopped", "")
    return {"state": "none"}
