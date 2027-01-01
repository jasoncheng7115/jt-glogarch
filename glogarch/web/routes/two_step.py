# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Pages and API of two-step sign-in (1.69, web/two_step.py).

`/login/code` and `/login/two-step` belong to a sign-in whose password was right; `/two-step` to a signed-in
account, AI-chat-only ones too; `/api/two-step*` to an administrator, for everybody's accounts."""
from __future__ import annotations

import asyncio
import hmac
import secrets
import sqlite3
import time
from urllib.parse import urlencode

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from glogarch.core.config_writer import update_config
from glogarch.utils.logging import get_logger
from glogarch.web import two_step as ts
from glogarch.web.qr import svg
from glogarch.web.routes import pages
from glogarch.web.routes.api import _config_path, _db, _settings

log = get_logger("web.two_step")
router, api = APIRouter(), APIRouter()
_CSRF = "two_step_csrf"
_ERRORS = {"bad_code", "clock", "wait", "required", "db"}


def _csrf(request: Request) -> str:
    """One per session, so that two open tabs both work."""
    if not request.session.get(_CSRF):
        request.session[_CSRF] = secrets.token_urlsafe(32)
    return request.session[_CSRF]


def _csrf_ok(request: Request, form) -> bool:
    want = str(request.session.get(_CSRF) or "")
    return bool(want) and hmac.compare_digest(want.encode(), str(form.get("csrf_token") or "").encode())


def _go(path: str, **q) -> RedirectResponse:
    q = {k: v for k, v in q.items() if v}
    return RedirectResponse(url=path + ("?" + urlencode(q) if q else ""), status_code=303)


def _page(request: Request, mode: str, **ctx) -> HTMLResponse:
    error = request.query_params.get("error", "")
    return pages._render("two_step.html", request, {
        "mode": mode, "csrf_token": _csrf(request), "error": error if error in _ERRORS else "",
        "n": pages._wait_param(request.query_params.get("n")),
        "required": request.app.state.settings.web.two_step_required, **ctx})


def _setup_page(request: Request, account: str, post: str, **ctx) -> HTMLResponse:
    """The QR code. The same secret again after a mistyped code or a reload."""
    kept = ts.setup.get(request.session.get(ts.SETUP_KEY))
    if not kept or kept[0] != account:
        kept = (account, ts.new_secret())
        request.session[ts.SETUP_KEY] = ts.setup.put(kept)
    secret = kept[1]
    return _page(request, "setup", post=post, account=account, qr=svg(ts.address(secret, account, request.url.hostname or "")),
                 secret=" ".join(secret[i:i + 4] for i in range(0, len(secret), 4)), **ctx)


def _confirm(request: Request, account: str, typed, back: str) -> tuple[list[str] | None, RedirectResponse | None]:
    """Turns it on when the code proves that the app has the secret: (recovery codes, None), or
    (None, where to go instead)."""
    kept = ts.setup.get(request.session.get(ts.SETUP_KEY))
    if not kept or kept[0] != account:
        return None, _go(back)                  # expired or restarted: the page shows a new QR code
    code, now = ts.clean_code(typed), time.time()
    step = ts.find_step(kept[1], code, now)
    if not step:
        off = ts.clock_off_minutes(kept[1], code, now)
        return None, _go(back, error="clock", n=off) if off else _go(back, error="bad_code")
    codes = ts.new_recovery_codes()
    try:
        if not _db(request).two_step_on(account, kept[1], step, [ts.hash_recovery(c) for c in codes]):
            return None, _go(back)              # set up in another browser meanwhile
    except sqlite3.Error as e:
        return None, _no_db(back, e)
    ts.setup.pop(request.session.pop(ts.SETUP_KEY, None))
    return codes, None


async def _check(request: Request, account: str, username: str, typed) -> tuple[str, int]:
    """two_step.check, and a wrong code goes to the audit log: whoever gets this far knew the password."""
    try:
        how, n = await asyncio.to_thread(ts.check, _db(request), account, typed)
    except sqlite3.Error as e:      # a code that cannot be marked as used is not accepted
        return "db", e
    if how in ("wrong", "paused"):
        pages._audit(request, "login_code_failed" if how == "wrong" else "login_code_paused", f"User: {username}; wrong code "
                     "after the right password" + (f", paused for {n} s" if n else ""), username)
    return how, n


def _no_db(path: str, e: Exception) -> RedirectResponse:
    log.error("Two-step sign-in: the database cannot be written", error=str(e))
    return _go(path, error="db")


def _refused(path: str, how: str, n) -> RedirectResponse:
    if how == "db":
        return _no_db(path, n)
    return _go(path, error="bad_code") if how == "wrong" else _go(path, error="wait", n=n)


# --- between the password and the code ---------------------------------------------------------------

def _pending(request: Request) -> ts.Pending | None:
    return ts.pending.get(request.session.get(ts.PENDING_KEY))


_EXPIRED = "/login?error=code_expired"


@router.get("/login/code", response_class=HTMLResponse)
def code_page(request: Request):
    p = _pending(request)
    if not p:
        return _go(_EXPIRED)
    return _page(request, "code", post="/login/code", account=p.username)


@router.post("/login/code")
async def code_submit(request: Request):
    form = await request.form()
    p = _pending(request)
    if not p or not _csrf_ok(request, form):
        return _go(_EXPIRED)
    how, n = await _check(request, p.account, p.username, form.get("code"))
    if how in ("code", "recovery"):
        ts.pending.pop(request.session.get(ts.PENDING_KEY))
        left = len(_recovery(request, p.account))
        return pages.sign_in(request, p, "; code" if how == "code" else f"; recovery code, {left} left", second=True)
    if how == "off":                            # taken off by an administrator meanwhile
        ts.pending.pop(request.session.get(ts.PENDING_KEY))
        return pages._password_ok(request, p)
    return _refused("/login/code", how, n)


@router.get("/login/two-step", response_class=HTMLResponse)
def required_setup_page(request: Request):
    p = _pending(request)
    if not p:
        return _go(_EXPIRED)
    if _db(request).two_step(p.account):
        return _go("/login/code")
    return _setup_page(request, p.account, "/login/two-step", signing_in=True)


@router.post("/login/two-step")
async def required_setup_submit(request: Request):
    form = await request.form()
    p = _pending(request)
    if not p or not _csrf_ok(request, form):
        return _go(_EXPIRED)
    codes, instead = _confirm(request, p.account, form.get("code"), "/login/two-step")
    if instead:
        return instead
    ts.pending.pop(request.session.get(ts.PENDING_KEY))
    pages.sign_in(request, p, "; two-step sign-in set up", second=True)
    _audit_own(request, "two_step_on")
    return _page(request, "codes", codes=codes, next=p.next)


# --- a signed-in account, for itself -----------------------------------------------------------------

def _audit_own(request: Request, action: str) -> None:
    pages._audit(request, action, f"User: {request.session.get('username', '')}")


def _recovery(request: Request, account: str) -> list:
    import json
    row = _db(request).two_step(account)
    return json.loads(row["recovery"]) if row else []


@router.get("/two-step", response_class=HTMLResponse)
def own_page(request: Request):
    if not pages._is_logged_in(request):
        return pages._to_login(request)
    account = ts.account_of(request.session)
    row = _db(request).two_step(account)
    if not row:
        return _setup_page(request, account, "/two-step", signing_in=False)
    return _page(request, "on", post="/two-step", account=account, since=row["created_at"],
                 left=len(_recovery(request, account)))


@router.post("/two-step")
async def own_submit(request: Request):
    form = await request.form()
    if not pages._is_logged_in(request) or not _csrf_ok(request, form):
        return _go("/two-step")
    account, action = ts.account_of(request.session), str(form.get("action") or "")
    if action == "on":
        codes, instead = _confirm(request, account, form.get("code"), "/two-step")
        if instead:
            return instead
        ts.passed(request.session, _db(request))        # other sessions of this account end here
        _audit_own(request, "two_step_on")
        return _page(request, "codes", codes=codes, next="/two-step")
    if action not in ("off", "codes"):
        return _go("/two-step")
    if action == "off" and request.app.state.settings.web.two_step_required:
        return _go("/two-step", error="required")
    how, n = await _check(request, account, request.session.get("username", ""), form.get("code"))
    if how == "off":
        return _go("/two-step")
    if how not in ("code", "recovery"):
        return _refused("/two-step", how, n)
    if action == "off":
        _db(request).two_step_off(account)
        _audit_own(request, "two_step_off")
        return _go("/two-step")
    codes = ts.new_recovery_codes()
    _db(request).two_step_recovery(account, [ts.hash_recovery(c) for c in codes])
    _audit_own(request, "two_step_new_codes")
    return _page(request, "codes", codes=codes, next="/two-step")


# --- an administrator, for all accounts --------------------------------------------------------------

def _state(request: Request) -> dict:
    me, rows = ts.account_of(request.session), _db(request).two_step_accounts()
    return {"required": _settings(request).web.two_step_required, "me": me,
            "me_on": any(r["account"] == me for r in rows), "accounts": rows}


@api.get("/two-step")
def state(request: Request):
    return _state(request)


@api.post("/two-step/required")
async def set_required(request: Request):
    body = await request.json()
    on = body.get("required") if isinstance(body, dict) else None
    if not isinstance(on, bool):
        return JSONResponse({"error": "Invalid settings: an object is expected"}, status_code=400)
    st = _state(request)
    if on and not st["me_on"]:      # proves that the clock and the app work before everybody depends on them
        return JSONResponse({"error": "Turn on two-step sign-in for your own account first"}, status_code=409)
    update_config(_config_path(request), lambda cfg: cfg.setdefault("web", {}).update({"two_step_required": on}))
    _settings(request).web.two_step_required = on
    pages._audit(request, "two_step_required", "on" if on else "off")
    return _state(request)


@api.post("/two-step/reset")
async def reset(request: Request):
    """A lost phone: the account signs in with its password again and may set it up anew."""
    body = await request.json()
    account = ts.account_key(body.get("account")) if isinstance(body, dict) else ""
    if account and account == ts.account_of(request.session):
        return JSONResponse({"error": "Your own two-step sign-in is turned off on its page, with a code"}, status_code=400)
    if not account or not _db(request).two_step_off(account):
        return JSONResponse({"error": "This account has no two-step sign-in"}, status_code=404)
    pages._audit(request, "two_step_reset", f"User: {account}")
    return _state(request)
