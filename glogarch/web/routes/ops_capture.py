# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Graylog Ops page (1.44): packet-capture agents, the refused messages they found, and sending those
into an index set of their own.

`/ops/agent/install`, `/register` and `/turn` are called by a Graylog host, not by a browser: they are
outside the session check (`APIAuthMiddleware.PUBLIC_API_PATHS`) and check a one-time code or the
agent's token themselves, before anything else is read."""
from __future__ import annotations

import asyncio
import json
import logging
import time

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from glogarch.clusterops import agent_install as I, arrival as A, capture as K, resend as R
from glogarch.clusterops.jt_ops_agent import VERSION as AGENT_VERSION
from glogarch.utils.errtext import exc_text
from glogarch.utils.logging import get_logger
from glogarch.utils.sanitize import sanitize
from glogarch.web import gl_identity
from glogarch.web.routes.alerting import _call, _web_url
from glogarch.web.routes.api import _audit, _db, _settings
from glogarch.web.routes.ops import _server

log = get_logger(__name__)
router = APIRouter()
LIST_MAX = 300


class _QuietTurns(logging.Filter):
    """An agent calls every few seconds: its successful calls stay out of the service's log."""

    def filter(self, record: logging.LogRecord) -> bool:
        a = record.args
        return not (isinstance(a, tuple) and len(a) == 5 and str(a[2]).startswith("/api/ops/agent/turn") and a[4] == 200)


logging.getLogger("uvicorn.access").addFilter(_QuietTurns())


def _denied(what: str) -> JSONResponse:
    return JSONResponse({"error": what}, status_code=401)


# --- called by the agent's host ---------------------------------------------------------------------

@router.get("/ops/agent/install")
def agent_script(request: Request):
    code = request.headers.get("x-code", "")
    c = K.code_info(code)
    if c is None:
        return _denied("This install command is used up or expired")
    return PlainTextResponse(I.script(c["url"], c["pin"], code), headers={"Cache-Control": "no-store"})


@router.post("/ops/agent/register")
async def agent_register(request: Request):
    code = request.headers.get("x-code", "")
    c = K.code_info(code)
    if c is None:
        return _denied("This install command is used up or expired")
    raw = await _body(request, 4096)
    if raw is None:
        return JSONResponse({"error": "Too large"}, status_code=413)
    try:
        host = json.loads(raw or b"{}").get("host")
    except (ValueError, AttributeError):
        return JSONResponse({"error": "Invalid request"}, status_code=400)
    got = K.use_code(_db(request), code, host)
    if got is None:
        return _denied("This install command is used up or expired")
    _db(request).audit("ops_agent_installed", f"server={got['server']} host={got['host']}", got["user"],
                       request.client.host if request.client else "")
    return JSONResponse({"url": c["url"], "fingerprint": c["fingerprint"], "token": got["token"], "max_mb": 256},
                        headers={"Cache-Control": "no-store"})


async def _body(request: Request, limit: int) -> bytes | None:
    """The request body, or None when it is larger than `limit` (it is not read to the end then)."""
    out = bytearray()
    async for part in request.stream():
        out += part
        if len(out) > limit:
            return None
    return bytes(out)


@router.post("/ops/agent/turn")
async def agent_turn(request: Request):
    agent = K.agent_for(_db(request), request.headers.get("authorization", ""))
    if agent is None:
        return _denied("Unknown agent")
    raw = await _body(request, K.MAX_BODY)
    if raw is None:
        return JSONResponse({"error": "Too large"}, status_code=413)
    try:
        body = json.loads(raw)
        if not isinstance(body, dict):
            raise ValueError("not an object")
        return K.turn(_settings(request), _db(request), agent, body, request.client.host if request.client else "")
    except (ValueError, TypeError, OverflowError) as e:
        log.warning("A capture agent sent something unreadable", host=agent["host"], error=exc_text(e)[:200])
        return JSONResponse({"error": "Invalid request"}, status_code=400)


# --- called by the page -----------------------------------------------------------------------------

@router.post("/ops/agent/command")
async def agent_command(request: Request):
    """An install command for one Graylog host: works once, for 30 minutes."""
    body = await request.json() or {}
    srv = _server(request, body.get("server"))
    if srv is None:
        return JSONResponse({"error": "Unknown server"}, status_code=400)
    try:
        url = I.clean_url(body.get("url"))
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    try:
        ids = await asyncio.to_thread(I.pins, url, _settings(request).web.ssl_certfile)
    except (OSError, ValueError, IndexError) as e:
        log.warning("The certificate for an agent could not be read", url=url, error=exc_text(e))
        return JSONResponse({"error": "The certificate of this address could not be read"}, status_code=400)
    code = K.new_code(srv.name, str(request.session.get("username") or ""), url=url, **ids)
    _audit(request, "ops_agent_command", f"server={srv.name} url={url}")
    return {"command": I.command(url, ids["pin"], code), "minutes": K.CODE_SEC // 60}


@router.post("/ops/agent/remove")
async def agent_remove(request: Request):
    body = await request.json() or {}
    srv = _server(request, body.get("server"))
    try:
        aid = int(body.get("id"))
    except (TypeError, ValueError):
        aid = 0
    row = next((a for a in _db(request).ops_agents(srv.name) if a["id"] == aid), None) if srv is not None else None
    if row is None:
        return JSONResponse({"error": "Unknown agent"}, status_code=404)
    _db(request).ops_agent_delete(srv.name, aid)
    _audit(request, "ops_agent_removed", f"server={srv.name} host={row['host']}")
    return {"ok": True}


@router.get("/ops/capture")
async def capture_get(request: Request, server: str = ""):
    settings, db = _settings(request), _db(request)
    srv = _server(request, server)
    if srv is None:
        return JSONResponse({"error": "Unknown server"}, status_code=400)
    try:
        await R.confirm(settings, db, srv)
    except Exception as e:
        log.info("Messages sent again could not be looked up", server=srv.name, error=exc_text(e)[:200])
    st, now = K._st(srv.name), time.time()
    db.ops_caught_prune(srv.name, settings.ops.capture_days, K.KEEP_ROWS)
    agents = [{"id": a["id"], "host": a["host"], "seen_at": a["seen_at"], "online": now - a["seen_at"] < K.ONLINE_SEC,
               "old": bool(a["seen_at"]) and int(a["status"].get("version") or 0) < AGENT_VERSION, **{
                   k: a["status"].get(k) for k in ("ports", "span", "bytes", "seen", "lost", "error")}}
              for a in db.ops_agents(srv.name)]
    rows = db.ops_caught_list(srv.name, now - settings.ops.capture_days * 86400, LIST_MAX)
    for r in rows:
        r["state"] = "arrived" if r["confirmed"] else "" if not r["sent_at"] else "sent" if now - r["sent_at"] < R.CONFIRM_SEC else "missing"
    cfg, _ = db.ops_get(srv.name, "resend")
    today, used = db.ops_caught_today(srv.name)
    return {"server": srv.name, "agents": agents, "blind": st["blind"], "error": st["error"], "rows": rows,
            "not_found": K.not_found(srv.name), "full": today >= K.DAY_ROWS or used >= K.DAY_BYTES,
            "resend": {k: cfg.get(k) for k in ("host", "port", "stream_id")} if cfg else None, "resend_error": st["resend_error"],
            "search_url": f"{_web_url(srv.url)}/streams/{cfg['stream_id']}/search" if cfg else "",
            "config": {k: getattr(settings.ops, k) for k in ("capture_days", "capture_ports", "resend_auto")},
            "signed_in": srv.name in gl_identity.signed_in_servers(request.session)}


@router.get("/ops/capture/message")
async def capture_message(request: Request, server: str = "", id: int = 0):
    """The original text of one refused message: it can hold personal data, so opening it is audited."""
    srv = _server(request, server)
    rows = _db(request).ops_caught_get(srv.name, [id]) if srv is not None else []
    if not rows:
        return JSONResponse({"error": "This message is no longer stored"}, status_code=404)
    r = rows[0]
    _audit(request, "ops_message_viewed", f"server={srv.name} id={id} field={r['field']} sender={r['src']}")
    raw = r.pop("raw")
    return {**r, "text": K.text_of(raw), "cut": r["bytes"] > len(raw)}


@router.get("/ops/resend/inputs")
async def resend_inputs(request: Request, server: str = ""):
    srv = _server(request, server)
    if srv is None:
        return JSONResponse({"error": "Unknown server"}, status_code=400)
    try:
        rows = R.gelf_inputs(await A.list_inputs(_settings(request), srv))
    except Exception as e:
        return JSONResponse({"error": f"Graylog could not be read: {sanitize(exc_text(e))[:300]}"}, status_code=502)
    return {"inputs": rows, "host": I.urlsplit(srv.url).hostname or ""}


@router.post("/ops/resend/setup")
async def resend_setup(request: Request):
    body = await request.json() or {}
    srv = _server(request, body.get("server"))
    if srv is None:
        return JSONResponse({"error": "Unknown server"}, status_code=400)
    try:
        host, port = R.clean_target(body.get("host"), body.get("port"))
    except (TypeError, ValueError):
        return JSONResponse({"error": "The address or the port is not valid"}, status_code=400)
    res, err = await _call(request, srv, lambda c: R.set_up(c, host, port, body.get("null_end") is not False))
    if err is not None:
        return err
    _db(request).ops_set(srv.name, "resend", res)
    who = getattr(gl_identity.get(request.session, srv.name), "username", "")
    _audit(request, "ops_resend_set_up", f"server={srv.name} input={host}:{port} created={','.join(res['made']) or 'nothing'} graylog_user={who}")
    return {"ok": True, "made": res["made"]}


@router.post("/ops/resend/send")
async def resend_send(request: Request):
    body = await request.json() or {}
    srv = _server(request, body.get("server"))
    if srv is None:
        return JSONResponse({"error": "Unknown server"}, status_code=400)
    try:
        ids = [int(i) for i in (body.get("ids") or [])[:LIST_MAX]]
        n = await R.send(_db(request), srv.name, ids)
    except (TypeError, ValueError) as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    _audit(request, "ops_messages_sent_again", f"server={srv.name} count={n}")
    return {"ok": True, "sent": n}
