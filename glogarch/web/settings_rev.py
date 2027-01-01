# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Warn before one administrator's save replaces what another one saved meanwhile (added 1.45).

A settings form is filled when it is opened and saved as a whole. When two people have the same form
open, the second save puts the first one's fields back without a word. Every form's part of the
settings therefore has a revision: the request that fills the form returns it, the save sends it back,
and a save from an older revision is refused with 409 and who saved in between. The page then asks
whether to replace it.

* The revision is a keyed hash with a key made at start, so it says nothing about the stored secrets.
* The key does not survive a restart: a form opened before one is saved without the check (an upgrade
  may add settings, which is no change by a person).
* A save without the header (a script, the setup wizard) works as it always did.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import secrets
from datetime import datetime

from starlette.requests import Request
from starlette.responses import JSONResponse

from glogarch.utils.logging import get_logger

log = get_logger("web.settings_rev")

HEADER = "X-JT-Rev"
FORCE_HEADER = "X-JT-Overwrite"

_TI = ("ti_enabled", "ti_feeds", "ti_refresh_hours")
_SIGMA_LIB = ("sigma_library_enabled", "sigma_library_package", "sigma_library_auto_update")
_BLOCK = ("block_enabled", "block_hours", "block_ai_propose", "block_auto", "block_auto_hours", "block_auto_max_per_hour", "block_protected", "block_readers")
_MAPS = ("field_map", "sigma_field_map")

# form -> (settings attribute, only these keys, all but these keys)
FORMS: dict[str, tuple[str, tuple, tuple]] = {
    "ai": ("ai", (), ()),
    "ipam": ("ipam", (), ()),
    "misp": ("misp", (), ()),
    "websearch": ("web_search", (), ()),
    "cve": ("cve_lookup", (), ()),
    "privacy": ("privacy", (), ()),
    "offsite": ("offsite", (), ()),
    "drill": ("restore_drill", (), ()),
    "ops": ("ops", (), ()),
    "notify": ("notify", (), ()),
    "servers": ("servers", (), ()),
    "opensearch": ("opensearch", (), ()),
    "import": ("import_config", (), ()),
    "security": ("security", (), _TI + _SIGMA_LIB + _MAPS + _BLOCK + ("block_token_hash",)),
    "ti": ("security", _TI, ()),
    "block": ("security", _BLOCK, ()),
    "sigmalib": ("security", _SIGMA_LIB, ()),
    "fieldmap": ("security", ("field_map",), ()),
    "sigmamap": ("security", ("sigma_field_map",), ()),
}

# the requests that fill the forms
LOADS: dict[str, tuple[str, ...]] = {
    "/api/ai/status": ("ai",),
    "/api/ipam": ("ipam",),
    "/api/misp": ("misp",),
    "/api/web-search": ("websearch",),
    "/api/cve-lookup": ("cve",),
    "/api/privacy": ("privacy",),
    "/api/offsite": ("offsite",),
    "/api/restore-drill": ("drill",),
    "/api/ops": ("ops",),
    "/api/notify/config": ("notify",),
    "/api/config/servers": ("servers",),
    "/api/config/opensearch": ("opensearch",),
    "/api/config/import-defaults": ("import",),
    "/api/security/overview": ("security", "fieldmap"),
    "/api/security/ti": ("ti",),
    "/api/security/blocks": ("block",),
    "/api/security/sigma-library": ("sigmalib",),
    "/api/security/sigma": ("sigmamap",),
}

# the requests that save them (POST)
SAVES: dict[str, str] = {
    "/api/ai/settings": "ai",
    "/api/ipam/config": "ipam",
    "/api/misp/config": "misp",
    "/api/web-search/config": "websearch",
    "/api/cve-lookup/config": "cve",
    "/api/privacy/config": "privacy",
    "/api/offsite/config": "offsite",
    "/api/restore-drill/config": "drill",
    "/api/ops/settings": "ops",
    "/api/notify/config": "notify",
    "/api/config/servers": "servers",
    "/api/config/opensearch": "opensearch",
    "/api/config/import-defaults": "import",
    "/api/security/settings": "security",
    "/api/security/fieldmap": "fieldmap",
    "/api/security/ti/settings": "ti",
    "/api/security/blocks/settings": "block",
    "/api/security/sigma-library/settings": "sigmalib",
    "/api/security/sigma-fieldmap": "sigmamap",
}


class Revisions:
    """One per running application."""

    def __init__(self) -> None:
        self._key = secrets.token_bytes(32)
        self.boot = secrets.token_hex(4)
        self.last: dict[str, tuple[str, str, str]] = {}      # form -> (revision it made, user, when)
        self.lock = asyncio.Lock()

    def of(self, settings, form: str) -> str:
        attr, only, but = FORMS[form]
        val = getattr(settings, attr)
        if isinstance(val, list):
            data = [x.model_dump(mode="json") for x in val]
        else:
            data = val.model_dump(mode="json")
            if only:
                data = {k: data.get(k) for k in only}
            else:
                data = {k: v for k, v in data.items() if k not in but}
        raw = json.dumps([form, data], sort_keys=True, ensure_ascii=False, default=str).encode()
        return f"{self.boot}.{hmac.new(self._key, raw, hashlib.sha256).hexdigest()[:20]}"


def parse(header: str) -> dict[str, str]:
    """`ai=<rev>,ops=<rev>` -> {form: rev}; anything else in it is ignored."""
    out = {}
    for part in (header or "")[:2000].split(","):
        form, _, rev = part.strip().partition("=")
        if form in FORMS and rev:
            out[form] = rev
    return out


def concerns(method: str, path: str) -> bool:
    return (method == "GET" and path in LOADS) or (method == "POST" and path in SAVES)


async def guard(request: Request, call_next):
    """Runs a request `concerns()` picked: adds the revision to a load, checks and renews it on a save."""
    app = request.app
    revs: Revisions = app.state.settings_revs
    path = request.url.path
    if request.method == "GET":
        # read before the handler: a save in between leaves an old revision with new data, and the
        # worst of that is one question too many
        head = ",".join(f"{f}={revs.of(app.state.settings, f)}" for f in LOADS[path])
        resp = await call_next(request)
        if resp.status_code == 200:
            resp.headers[HEADER] = head
        return resp

    form = SAVES[path]
    sent = parse(request.headers.get(HEADER, "")).get(form, "")
    async with revs.lock:
        before = revs.of(app.state.settings, form)
        changed = bool(sent) and sent.startswith(revs.boot + ".") and sent != before
        if changed and request.headers.get(FORCE_HEADER) != form:
            made, user, when = revs.last.get(form, ("", "", ""))
            if made != before:
                user = when = ""            # changed some other way (reordered hosts): nobody to name
            log.info("Settings save refused: changed since the form was opened", form=form, by=user or "unknown")
            return JSONResponse({"error": "These settings were changed after you opened them. Nothing was saved.",
                                 "conflict": {"form": form, "user": user, "at": when}}, status_code=409)
        resp = await call_next(request)
        after = revs.of(app.state.settings, form)
        if after != before:
            revs.last[form] = (after, str(request.session.get("username") or ""),
                               datetime.utcnow().isoformat(timespec="seconds"))
    if resp.status_code == 200:
        resp.headers[HEADER] = f"{form}={after}"
        if changed:
            _audit_overwrite(request, form)
    return resp


def _audit_overwrite(request: Request, form: str) -> None:
    try:
        request.app.state.db.audit("settings_overwritten", f"form={form}",
                                   str(request.session.get("username") or ""),
                                   request.client.host if request.client else "")
    except Exception as e:
        log.warning("Audit record could not be written", form=form, error=str(e))
