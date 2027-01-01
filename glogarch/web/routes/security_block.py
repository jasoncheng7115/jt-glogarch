# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Block list for firewalls (added 1.56): what waits for a decision, what is on the list, its secret
address, and the text file the firewalls read."""
from __future__ import annotations

import logging
import re
import threading
import time
from datetime import datetime, timedelta

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from glogarch.security import blocking as B
from glogarch.utils.logging import get_logger
from glogarch.web.routes.api import _audit, _config_path, _db, _settings

log = get_logger("web.security.block")
router = APIRouter()
list_router = APIRouter()
HISTORY = 200


class _HideToken(logging.Filter):
    """The access log names the address asked for; the list's address is a credential."""

    def filter(self, record: logging.LogRecord) -> bool:
        a = record.args
        if isinstance(a, tuple) and len(a) == 5 and "blocklist" in str(a[2]).lower():
            record.args = (a[0], a[1], re.sub(r"(?i)(blocklist)[^?]*", r"\1/***.txt", str(a[2])), a[3], a[4])
        return True


logging.getLogger("uvicorn.access").addFilter(_HideToken())


def _err(msg: str, code: int = 400) -> JSONResponse:
    return JSONResponse({"error": msg}, status_code=code)


async def _body(request: Request) -> dict:
    try:
        b = await request.json()
    except ValueError:
        return {}
    return b if isinstance(b, dict) else {}


def _host(request: Request) -> str:
    return request.client.host if request.client else ""


def _guard(request: Request) -> B.Guard:
    return B.Guard(_settings(request), _db(request), requester=_host(request))


@router.get("/security/blocks")
def list_blocks(request: Request):
    settings, db, now = _settings(request), _db(request), datetime.utcnow()
    sec, guard = settings.security, B.Guard(settings, db)
    rows = [{**r, "state": B.state(r, now)} for r in db.list_blocks()]
    active = [{**r, "held_back": B.held_back(guard, r["value"])} for r in rows if r["state"] == "active"]
    ended = [r for r in rows if r["state"] not in ("active", "proposed", "observed")]
    observed = [r for r in rows if r["state"] == "observed"]
    return {
        "enabled": sec.block_enabled, "hours": sec.block_hours, "hours_choices": B.HOURS,
        "ai_propose": sec.block_ai_propose, "protected": sec.block_protected, "readers": sec.block_readers,
        "auto": sec.block_auto, "auto_hours": sec.block_auto_hours, "auto_max_per_hour": sec.block_auto_max_per_hour,
        "ai_auto": sec.ai_auto and settings.ai.analysis_enabled,
        "observed": observed[:HISTORY], "observed_total": len(observed),
        "has_url": bool(sec.block_token_hash), "ai_ready": settings.ai.llm() is not None,
        "active": sorted(active, key=lambda r: r["expires_at"]),
        "proposed": [r for r in rows if r["state"] == "proposed"], "proposal_days": B.PROPOSAL_DAYS,
        "ended": ended[:HISTORY], "ended_total": len(ended), "reads": db.block_reads(),
    }


@router.get("/security/blocks/check")
def check_block(request: Request, value: str = ""):
    """May this address be blocked, and what is known about it. Changes nothing."""
    settings, db = _settings(request), _db(request)
    try:
        net = B.check(_guard(request), value)
    except ValueError as e:
        return {"ok": False, "refused": str(e)}
    now = datetime.utcnow()
    on = [r for r in db.active_blocks(now) if r["value"] == B.text_of(net)]
    return {"ok": not on, "value": B.text_of(net), "addresses": net.num_addresses if net.version == 4 else None,
            "until": on[0]["expires_at"] if on else None, "facts": B.facts(settings, db, net)}


@router.post("/security/blocks")
async def add_block(request: Request):
    settings, db, b = _settings(request), _db(request), await _body(request)
    if not settings.security.block_enabled:
        return _err("The block list is turned off")
    reason = " ".join(str(b.get("reason") or "").split())[:500]
    if not reason:
        return _err("A reason is required")
    try:
        hours, net = B.hours_of(b.get("hours")), B.check(_guard(request), b.get("value"))
    except ValueError as e:
        return _err(str(e))
    inc = b.get("incident_id")
    if inc is not None and (not isinstance(inc, int) or db.get_security_incident(inc) is None):
        return _err("Incident not found", 404)
    now = datetime.utcnow()
    bid = db.add_block({"value": B.text_of(net), "status": "active", "origin": "person", "reason": reason,
                        "incident_id": inc, "created_at": now, "created_by": request.session.get("username", ""),
                        "expires_at": now + timedelta(hours=hours)}, B.MAX_ACTIVE)
    if bid is None:
        return _err(f"{B.text_of(net)} is on the block list already, or the list is full", 409)
    _audit(request, "security_block_added", f"address={B.text_of(net)} hours={hours} block={bid} reason={reason[:200]}")
    return {"status": "saved", "id": bid, "value": B.text_of(net)}


@router.post("/security/blocks/settings")
async def save_block_settings(request: Request):
    settings, b = _settings(request), await _body(request)
    cur = settings.security
    for k in ("enabled", "ai_propose"):
        if not isinstance(b.get(k, False), bool):
            return _err(f"{k} must be true or false")
    if b.get("auto", cur.block_auto) not in B.AUTO_MODES:
        return _err("Automatic blocking must be off, observe or on")
    try:
        new = {"block_auto": b.get("auto", cur.block_auto),
               "block_auto_hours": B.hours_auto(b.get("auto_hours", cur.block_auto_hours)),
               "block_auto_max_per_hour": B.per_hour(b.get("auto_max_per_hour", cur.block_auto_max_per_hour)),
               "block_enabled": b.get("enabled", cur.block_enabled),
               "block_ai_propose": b.get("ai_propose", cur.block_ai_propose),
               "block_hours": B.hours_of(b.get("hours", cur.block_hours)),
               "block_protected": B.normalize_list(b.get("protected", cur.block_protected), f"At most {B.MAX_LIST} protected addresses"),
               "block_readers": B.normalize_list(b.get("readers", cur.block_readers), f"At most {B.MAX_LIST} firewall addresses")}
    except ValueError as e:
        return _err(str(e))
    _store(request, new)
    _audit(request, "security_block_settings", f"enabled={new['block_enabled']} ai_propose={new['block_ai_propose']} "
           f"auto={new['block_auto']}/{new['block_auto_hours']}h/{new['block_auto_max_per_hour']} "
           f"hours={new['block_hours']} protected={len(new['block_protected'])} readers={','.join(new['block_readers'])}")
    return {"status": "saved"}


def _store(request: Request, update: dict) -> None:
    from glogarch.core.config_writer import update_config
    settings = _settings(request)
    new = settings.security.model_copy(update=update)

    def _mut(cfg):
        cfg["security"] = new.model_dump()
    update_config(_config_path(request), _mut)
    settings.security = new


@router.post("/security/blocks/url")
async def new_url(request: Request):
    """A new secret address. It is shown this once; the one before it stops working."""
    if not _settings(request).security.block_enabled:
        return _err("The block list is turned off")
    token, stored = B.new_token()
    _store(request, {"block_token_hash": stored})
    _audit(request, "security_block_url", "a new address for the block list; the old one stopped working")
    return {"path": f"{B.PATH}{token}.txt"}


@router.post("/security/blocks/{bid}/approve")
async def approve(request: Request, bid: int):
    settings, db, b = _settings(request), _db(request), await _body(request)
    if not settings.security.block_enabled:
        return _err("The block list is turned off")
    row = db.get_block(bid)
    if row is None:
        return _err("This entry is no longer kept", 404)
    try:
        hours = B.hours_of(b.get("hours"))
        B.check(_guard(request), row["value"])
    except ValueError as e:
        return _err(str(e))
    now = datetime.utcnow()
    if not db.approve_block(bid, request.session.get("username", ""), now, now + timedelta(hours=hours),
                            now - timedelta(days=B.PROPOSAL_DAYS), B.MAX_ACTIVE):
        return _err("This proposal was answered or has ended, or the address is on the list already", 409)
    _audit(request, "security_block_approved", f"address={row['value']} hours={hours} block={bid} incident={row['incident_id']}")
    return {"status": "saved", "value": row["value"]}


@router.post("/security/blocks/{bid}/close")
async def close(request: Request, bid: int):
    """Turn a proposal down, or take an address off the list."""
    db, b = _db(request), await _body(request)
    row = db.get_block(bid)
    if row is None:
        return _err("This entry is no longer kept", 404)
    reason = " ".join(str(b.get("reason") or "").split())[:500]
    to = db.close_block(bid, request.session.get("username", ""), datetime.utcnow(), reason)
    if not to:
        return _err("This entry had ended already", 409)
    _audit(request, f"security_block_{to}", f"address={row['value']} block={bid} reason={reason[:200]}")
    return {"status": to, "value": row["value"]}


@router.post("/security/blocks/{bid}/hours")
async def change_end(request: Request, bid: int):
    db, b = _db(request), await _body(request)
    row = db.get_block(bid)
    if row is None:
        return _err("This entry is no longer kept", 404)
    try:
        hours = B.hours_of(b.get("hours"))
    except ValueError as e:
        return _err(str(e))
    now = datetime.utcnow()
    if not db.move_block_end(bid, now, now + timedelta(hours=hours)):
        return _err("This entry had ended already", 409)
    _audit(request, "security_block_end_changed", f"address={row['value']} hours={hours} block={bid}")
    return {"status": "saved", "value": row["value"]}


# --- read by the firewalls ----------------------------------------------------------------

_lock = threading.Lock()
_reads: dict[str, list] = {}            # address -> [reads not stored yet, when stored last (monotonic)]
_warned: dict[str, float] = {}


def _refuse(request: Request, why: str) -> PlainTextResponse:
    host, now = _host(request), time.monotonic()
    with _lock:
        quiet = now - _warned.get(host, -3600.0) < 3600
        if not quiet:
            if len(_warned) > 500:
                _warned.clear()
            _warned[host] = now
    if not quiet:
        log.warning("Block list refused", ip=host, reason=why)
    return PlainTextResponse("Not found\n", status_code=404)


def _count(db, host: str, entries: int) -> None:
    """When which firewall read the list; stored at most once a minute per address."""
    now = time.monotonic()
    with _lock:
        if len(_reads) > 500:
            _reads.clear()
        r = _reads.setdefault(host, [0, -60.0])
        r[0] += 1
        if now - r[1] < 60:
            return
        n, r[0], r[1] = r[0], 0, now
    try:
        db.note_block_read(host, n, entries, datetime.utcnow())
    except Exception as e:                  # the firewall still gets its list
        log.warning("Could not store that the block list was read", error=str(e)[:200])


@list_router.api_route(B.PATH + "{name}", methods=["GET", "HEAD"], include_in_schema=False)
def read_list(request: Request, name: str, v: str = ""):
    settings, db = _settings(request), _db(request)
    if not B.token_ok(settings, name.removesuffix(".txt")):
        return _refuse(request, "unknown address of the list")
    if not B.reader_ok(settings, _host(request)):
        return _refuse(request, "this address may not read the list")
    try:
        nets = B.published(settings, db)
    except Exception as e:                  # an error keeps the list a firewall has; a short list would not
        log.error("Block list could not be read", error=str(e)[:300])
        return PlainTextResponse("Not available\n", status_code=503, headers={"Retry-After": "60"})
    version = int(v) if v in ("4", "6") else None
    _count(db, _host(request), sum(1 for n in nets if version in (None, n.version)))
    return PlainTextResponse(B.render(nets, version), headers={"Cache-Control": "no-store"})
