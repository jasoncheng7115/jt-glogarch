# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Performance analysis on the Cluster Ops page (1.46): what limits the way of a message through Graylog,
with the figures it is judged by, a recommendation, its trend, a PDF and an explanation by the AI model.
Reads only; no setting of Graylog or OpenSearch is changed."""
from __future__ import annotations

import asyncio
import time
import uuid
from datetime import datetime
from functools import partial

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from glogarch.clusterops import perf as P, perf_report as R, perf_text as X
from glogarch.utils.errtext import exc_text
from glogarch.utils.logging import get_logger
from glogarch.utils.sanitize import sanitize
from glogarch.web.routes.api import _audit, _db, _settings
from glogarch.web.routes.ops import _server

log = get_logger("web.ops_perf")
router = APIRouter()        # under /api
HOURS = (1, 6, 24, 72, 168)
_JOBS: dict[str, dict] = {}     # explanation id -> {user, done, error, conversation_id, started}


def _lang(v) -> str:
    return v if v in X.LANGS else "en"


def _since(hours: int) -> float:
    return time.time() - (hours if hours in HOURS else 24) * 3600


def view(db, cfg, server: str, lang: str) -> dict:
    """The current diagnosis in words."""
    d = P.current(db, server, cfg.perf_interval_seconds)
    for f in d["findings"]:
        f.update(X.describe(f, lang))
    for x in d["past"]:
        x["title"] = X.describe(x["f"], lang)["title"]
        x["host"] = x.pop("f")["host"]
    for n in d["nodes"]:
        n["flow"] = X.flow(n, d, lang)
        n["steps"] = [{"name": X.step_name(x, lang), "ms": x["ms"], "text": X.ms(x["ms"])} for x in n.get("steps") or [] if x.get("ms")]
        n["tops"] = [{"name": X.step_name(x, lang), "ms": x["ms"], "text": X.ms(x["ms"]), "per_s": x["per_s"], "rate": X.rate(x["per_s"]),
                      "share": x["share"], "busy": X.ms(x["share"] * 10)} for x in n.get("tops") or []]
    for o in d["os"] or []:
        o["reason_text"] = X.reasons(o.get("reasons") or [], lang)
    return d


@router.get("/ops/perf")
def ops_perf(request: Request, server: str = "", lang: str = "en", hours: int = 24):
    srv = _server(request, server)
    if srv is None:
        return JSONResponse({"error": "No Graylog server configured"}, status_code=404)
    db, settings = _db(request), _settings(request)
    d = view(db, settings.ops, srv.name, _lang(lang))
    since = _since(hours)
    # a week of minute samples is read thinned out in SQL, not as 10,000 rows
    every = max(1, int((time.time() - since) / max(15, settings.ops.perf_interval_seconds) / 1500))
    d["trend"] = P.trend(db.perf_rows(srv.name, since, every=every), since, time.time())
    ai = settings.ai
    d.update(server=srv.name, enabled=settings.ops.perf_enabled, interval=settings.ops.perf_interval_seconds, hours=hours,
             running=srv.name in P._busy, ai=bool(ai.enabled and ai.llm() is not None))
    return d


@router.post("/ops/perf/check")
async def ops_perf_check(request: Request):
    """Take a sample now, with the single extractors and lookup tables."""
    body = await request.json() or {}
    srv = _server(request, body.get("server"))
    if srv is None:
        return JSONResponse({"error": "Unknown server"}, status_code=400)
    res = await P.run_sample(_settings(request), _db(request), srv, detail=True)
    if res.get("busy"):
        return JSONResponse({"error": "A check of this server is already running"}, status_code=409)
    _audit(request, "ops_perf_check", f"server={srv.name} findings={res.get('findings', '-')} error={res.get('error', '')[:120]}")
    if res.get("error"):
        return JSONResponse({"error": res["error"]}, status_code=502)
    return res


@router.get("/ops/perf/pdf")
async def ops_perf_pdf(request: Request, server: str = "", lang: str = "en", hours: int = 24):
    srv = _server(request, server)
    if srv is None:
        return JSONResponse({"error": "No Graylog server configured"}, status_code=404)
    db, cfg = _db(request), _settings(request).ops
    since = _since(hours)
    d = P.current(db, srv.name, cfg.perf_interval_seconds)
    if not d["nodes"]:
        return JSONResponse({"error": "There is no sample of this server yet"}, status_code=404)
    every = max(1, int((time.time() - since) / max(15, cfg.perf_interval_seconds) / 1500))
    tr = P.trend(db.perf_rows(srv.name, since, every=every), since, time.time())
    try:
        data = await asyncio.get_running_loop().run_in_executor(
            None, partial(R.pdf, d, tr, srv.name, _lang(lang), str(request.session.get("username") or "")))
    except Exception as e:
        log.warning("Performance PDF failed", server=srv.name, error=exc_text(e)[:300])
        return JSONResponse({"error": sanitize(exc_text(e))[:300]}, status_code=500)
    _audit(request, "ops_perf_pdf", f"server={srv.name} hours={hours}")
    safe = "".join(c if c.isascii() and (c.isalnum() or c in "-_") else "_" for c in srv.name)
    return Response(data, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="graylog-performance-{safe}-{datetime.now():%Y%m%d-%H%M}.pdf"'})


@router.post("/ops/perf/explain")
async def ops_perf_explain(request: Request):
    """The site's AI model explains the diagnosis, as a conversation the administrator can ask further in."""
    from glogarch.ai import llm, model_profile
    from glogarch.ai.chat import ANSWER_TOKENS_MAX
    from glogarch.web.routes.ai import _user
    settings, db, user = _settings(request), _db(request), _user(request)
    if not settings.ai.enabled or settings.ai.llm() is None:
        return JSONResponse({"error": "AI chat is turned off"}, status_code=400)
    body = await request.json() or {}
    srv = _server(request, body.get("server"))
    if srv is None:
        return JSONResponse({"error": "Unknown server"}, status_code=400)
    cfg = settings.ai.llm()
    why = llm.limits_left(settings.ai, cfg, db, user)
    if why:
        return JSONResponse({"error": why}, status_code=429)
    if any(j["user"] == user and not j["done"] for j in _JOBS.values()):
        return JSONResponse({"error": "An explanation is already being written"}, status_code=409)
    lang = _lang(body.get("lang"))
    diag = P.current(db, srv.name, settings.ops.perf_interval_seconds)
    if not diag["nodes"]:
        return JSONResponse({"error": "There is no sample of this server yet"}, status_code=404)
    jid = uuid.uuid4().hex
    job = _JOBS[jid] = {"user": user, "done": False, "error": "", "conversation_id": None, "started": time.time()}
    while len(_JOBS) > 50:
        _JOBS.pop(next(iter(_JOBS)))
    _audit(request, "ops_perf_explain", f"server={srv.name} llm={cfg.name}")

    async def work():
        t0, used = time.monotonic(), {"tokens": 0}

        def spent(rep):
            used["tokens"] += rep.tokens
            db.ai_add_usage(rep.tokens, llm=cfg.name, username=user)
        try:
            ctx = int((await model_profile.profile(cfg))["context"])
            text = await R.explain(cfg, diag, srv.name, lang=lang, spent=spent,
                                   answer_tokens=min(ANSWER_TOKENS_MAX, 8000) if llm.is_claude(cfg) else max(1024, ctx // 3))
            cid = db.ai_create_conversation(user, srv.name, f"{R.w('ai_title', lang)} {datetime.now():%Y-%m-%d %H:%M}")
            # the figures the model was given stay in the conversation: later questions refer to them
            db.ai_add_message(cid, "user", f"{R.w('ai_ask', lang, s=srv.name)}\n\n{R.w('ai_given', lang)}\n{R.source(diag, srv.name, lang)}")
            db.ai_add_message(cid, "assistant", text, model=cfg.model, llm=cfg.name, tokens=used["tokens"],
                              elapsed_ms=int((time.monotonic() - t0) * 1000), checks={"sources": ["perf"]})
            job["conversation_id"] = cid
        except Exception as e:
            job["error"] = sanitize(exc_text(e))[:300]
            log.warning("Performance explanation failed", error=job["error"])
        finally:
            job["done"] = True
    job["task"] = asyncio.create_task(work())
    return {"id": jid}


@router.get("/ops/perf/explain/{jid}")
def ops_perf_explain_state(request: Request, jid: str):
    from glogarch.web.routes.ai import _user
    j = _JOBS.get(jid)
    if not j or j["user"] != _user(request):
        return JSONResponse({"error": "Explanation not found"}, status_code=404)
    return {"done": j["done"], "error": j["error"], "conversation_id": j["conversation_id"], "seconds": int(time.time() - j["started"])}
