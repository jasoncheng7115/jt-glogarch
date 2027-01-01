# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Who may sign in to jt-glogarch, and whether a session still counts.

A Graylog account signs in only if it holds a role listed in
`web.allowed_graylog_roles` (default Admin) or the `*` permission.

The roles are read at every sign-in: `GET /api/system/sessions` gives the
caller's user name for a password and a token login alike, and
`GET /api/users/{name}` gives its roles and permissions (measured on 6.3.15 and
7.1.9). If they cannot be read, the sign-in is refused.

Every session carries `auth_v`. A session without the current value counts as
signed out, so an upgrade makes everybody sign in again under the check.
"""
from __future__ import annotations

import re
import time
from urllib.parse import quote

import httpx

from glogarch.web import gl_identity, two_step

SESSION_AUTH_VERSION = 4   # 3: Graylog logins carry gl_boot; 4: sign-in time, account and second step
SESSION_S = 8 * 3600       # from the sign-in, however often the cookie is written again


def signed_out_by_restart(session) -> tuple[str, str]:
    """Why a browser that was signed in lands on the login page: ("upgrade", new version) when the service
    now runs another version than at sign-in, ("restart", "") when it restarted (a Graylog login's identity
    lives in the service's memory only), ("", "") otherwise. Read from the browser's own session cookie."""
    from glogarch import __version__
    if not session.get("authenticated"):
        return "", ""
    v = str(session.get("ver") or "")
    if v and v != __version__:
        return "upgrade", __version__
    if gl_identity.login_lost(session):
        return "restart", ""
    return "", ""


def session_is_authenticated(session) -> bool:
    """The ONE test of a signed-in session, used by pages and the API alike (with second_step_done)."""
    if gl_identity.login_lost(session):
        return False     # restarted: the Graylog identity this login acts as is gone
    return (bool(session.get("authenticated")) and session.get("auth_v") == SESSION_AUTH_VERSION
            and time.time() - float(session.get("at") or 0) < SESSION_S)


def mark_authenticated(session, username: str, access: str = "full", roles=None, account: str = "") -> None:
    from glogarch import __version__
    session["at"] = int(time.time())
    session["account"] = account or two_step.account_key(username)
    session.pop("second", None)
    session["authenticated"] = True
    session["ver"] = __version__        # the login page can tell an upgrade from a plain restart
    session["auth_v"] = SESSION_AUTH_VERSION
    session["username"] = username
    session["access"] = access
    session["gl_roles"] = [str(r) for r in (roles or [])][:50]
    session.pop(gl_identity.BOOT_KEY, None)


# --- AI chat only (1.39) ----------------------------------------------------------------------
# A Graylog account without an allowed role may still sign in when its role or user name is listed
# in ai.chat_roles / ai.chat_users: it gets the AI chat page and that page's own APIs, nothing else.
ACCESS_FULL, ACCESS_AI = "full", "ai"


def _names(values) -> set[str]:
    return {str(v).strip().lower() for v in (values or []) if str(v).strip()}


def ai_chat_allowed(roles, username: str, ai_cfg) -> bool:
    """May this account sign in for AI chat only? AI chat must be on."""
    if not getattr(ai_cfg, "enabled", False):
        return False
    if _names(roles) & _names(getattr(ai_cfg, "chat_roles", None)):
        return True
    return bool(username) and str(username).strip().lower() in _names(getattr(ai_cfg, "chat_users", None))


def second_step_done(session, db) -> bool:
    """False for a session of an account that has two-step sign-in now, when this session never passed it:
    it was signed in with the password alone before, perhaps by somebody else. `second` names the setup
    the session passed, so one from before a lost phone was replaced ends too."""
    since = db.two_step_since().get(str(session.get("account") or ""))
    return not since or session.get("second") == since


def session_access(session, settings) -> str:
    """'full', 'ai', or '' when an AI-chat-only login no longer qualifies (its role or name was
    taken off the list, or AI chat turned off): such a session counts as signed out at once."""
    if session.get("access") != ACCESS_AI:
        return ACCESS_FULL
    ai_cfg = getattr(settings, "ai", None)
    return ACCESS_AI if ai_chat_allowed(session.get("gl_roles"), session.get("username", ""), ai_cfg) else ""


# --- first-run setup -----------------------------------------------------------------------------
# The wizard writes the configuration before anybody can sign in, and its last step sets the password of
# the local admin. Whoever may do that is kept here, not in the cookie: a signed cookie could not be taken
# back, and one from the day of the installation would still open the wizard's last step years later.
_SETUP_KEY = "setup"
_setup = two_step.Box(SESSION_S)


def open_setup(session, settings) -> None:
    """Only for a box without a server and without an admin password."""
    if not settings.servers and not settings.web.localadmin_password_hash and not setup_open(session, settings):
        session[_SETUP_KEY] = _setup.put(True)


def setup_open(session, settings) -> bool:
    return not settings.web.localadmin_password_hash and bool(_setup.get(session.get(_SETUP_KEY)))


def close_setup(session) -> None:
    session.pop(_SETUP_KEY, None)
    _setup.clear()


# The APIs an AI-chat-only login may call: (method, path pattern, switch it also needs).
_AI_ONLY_API = [
    ("GET", r"/api/ai/status", ""),
    ("GET", r"/api/ai/account", ""),
    ("GET", r"/api/ai/conversations", ""),
    ("GET", r"/api/ai/conversations/\d+", ""),
    ("PATCH", r"/api/ai/conversations/\d+", ""),
    ("DELETE", r"/api/ai/conversations/\d+", ""),
    ("POST", r"/api/ai/conversations/\d+/stop", ""),
    ("POST", r"/api/ai/chat", ""),
    ("GET", r"/api/ai/messages/\d+/preview/\d+", ""),
    ("GET", r"/api/ai/conversations/\d+/live-preview/\d+", ""),
    ("POST", r"/api/alerting/signin", ""),           # the page's own Graylog sign-in
    ("GET", r"/api/ai/messages/\d+/charts", "chat_export"),
    ("GET", r"/api/ai/conversations/\d+/charts", "chat_export"),
    ("POST", r"/api/ai/messages/\d+/graylog-dashboard", "chat_export"),
    ("POST", r"/api/ai/conversations/\d+/summary-pdf", "chat_export"),
    ("GET", r"/api/ai/summary-jobs/[\w-]+", "chat_export"),
    ("GET", r"/api/reports/history/\d+/download", "chat_export"),   # the route checks it is their own PDF
    ("POST", r"/api/ai/conversations/\d+/to-case", "chat_to_case"),
]
_AI_ONLY_RE = [(m, re.compile(p + r"\Z"), sw) for m, p, sw in _AI_ONLY_API]


def ai_only_api_allowed(method: str, path: str, ai_cfg) -> bool:
    for m, rx, sw in _AI_ONLY_RE:
        if m == method and rx.match(path):
            return not sw or bool(getattr(ai_cfg, sw, False))
    return False


class RoleCheck:
    """Outcome of checking a Graylog account against the allowed roles."""

    def __init__(self, allowed: bool | None, username: str = "", roles: list | None = None, reason: str = ""):
        self.allowed = allowed          # None = could not be determined
        self.username = username
        self.roles = roles or []
        self.reason = reason


def role_allowed(roles, permissions, allowed_roles) -> bool:
    allowed = {str(r).strip().lower() for r in (allowed_roles or []) if str(r).strip()}
    if "*" in allowed:
        return True
    if "*" in (permissions or []):
        return True
    return any(str(r).strip().lower() in allowed for r in (roles or []))


async def check_graylog_role(client: httpx.AsyncClient, base_url: str, auth, allowed_roles) -> RoleCheck:
    """Read the signed-in account's roles from Graylog. Never raises.

    Anything that keeps the roles from being read gives `allowed=None`; the
    caller refuses the login then (fail closed).
    """
    base = base_url.rstrip("/")
    hdr = {"Accept": "application/json"}
    try:
        r = await client.get(f"{base}/api/system/sessions", auth=auth, headers=hdr)
        name = (r.json() or {}).get("username") if r.status_code == 200 else None
        if not name:
            return RoleCheck(None, reason=f"user name not readable (sessions HTTP {r.status_code})")
        r = await client.get(f"{base}/api/users/{quote(name, safe='')}", auth=auth, headers=hdr)
        if r.status_code != 200:
            return RoleCheck(None, name, reason=f"roles not readable (users HTTP {r.status_code})")
        u = r.json() or {}
        roles = list(u.get("roles") or [])
        ok = role_allowed(roles, u.get("permissions") or [], allowed_roles)
        return RoleCheck(ok, name, roles, "" if ok else "no allowed role")
    except Exception as e:  # network error, non-JSON body: refuse, say why
        return RoleCheck(None, reason=f"roles not readable ({type(e).__name__})")
