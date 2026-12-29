# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""MISP connection settings (1.61, System Settings page): read, save, test, sync now.

As with jt-ipam the API key is never returned (masked), a stored key is used only for the URL it was
saved with, and a key that can change data is refused."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from glogarch.core.config import MispConfig
from glogarch.core.config_writer import reconcile_secret, update_config
from glogarch.integrations import misp as M
from glogarch.web.routes.api import _audit, _config_path, _db, _mask, _settings

router = APIRouter()


def _public(cfg: MispConfig) -> dict:
    d = cfg.model_dump()
    d["api_key"] = _mask(cfg.api_key)
    d["cert_sha256"] = M.pretty(cfg.cert_sha256)
    return d


@router.get("/misp")
def misp_get(request: Request):
    return {"config": _public(_settings(request).misp), "status": M.status(_db(request))}


@router.get("/misp/status")
def misp_status(request: Request):
    return M.status(_db(request))


def _form(request_body: dict, cur: MispConfig) -> tuple[MispConfig | None, str]:
    body = dict(request_body or {})
    url = str(body.get("url", cur.url) or "").strip().rstrip("/")
    key = body.get("api_key")
    if cur.url == url:
        key = reconcile_secret(key, cur.api_key)
    elif key is None or "***" in str(key):
        key = ""                         # a stored key never follows a new URL
    try:
        new = MispConfig(**{**cur.model_dump(), **{k: v for k, v in body.items() if k in MispConfig.model_fields},
                            "url": url, "api_key": str(key or "").strip()})
        new.cert_sha256 = M.fingerprint(new.cert_sha256)
    except ValueError as e:              # pydantic's error is one too
        return None, str(e) if str(e).startswith("The certificate") else f"Invalid settings: {e}"
    if any(ord(c) < 33 or ord(c) > 126 for c in new.api_key):
        return None, "The MISP API key holds characters a key cannot have"
    new.timeout_seconds = max(10, min(new.timeout_seconds, 600))
    new.days = max(0, min(new.days, 3650))
    new.refresh_hours = max(1, min(new.refresh_hours, 168))
    new.skip_events = [s.strip()[:120] for s in new.skip_events if s.strip()][:20]
    err = M.check_url(new.url) if new.url or new.enabled else ""
    if err:
        return None, err
    if new.enabled and not new.api_key:
        return None, "Enter the MISP API key"
    return new, ""


@router.post("/misp/test")
async def misp_test(request: Request):
    new, err = _form(await request.json(), _settings(request).misp)
    if err:
        return JSONResponse({"error": err}, status_code=400)
    if not new.url or not new.api_key:
        return JSONResponse({"error": "Enter the MISP address and API key"}, status_code=400)
    try:
        res = await M.probe(new)
    except M.MispError as e:
        return {"ok": False, "error": str(e)}
    _audit(request, "misp_test", f"url={new.url} version={res['version']} readonly={res['readonly']}")
    return {"ok": res["readonly"], **res, "error": "" if res["readonly"] else M.NOT_READ_ONLY}


@router.post("/misp/config")
async def misp_save(request: Request):
    settings, db = _settings(request), _db(request)
    old = settings.misp
    new, err = _form(await request.json(), old)
    if err:
        return JSONResponse({"error": err}, status_code=400)
    if new.enabled:
        try:
            res = await M.probe(new)
        except M.MispError as e:
            return JSONResponse({"error": f"MISP test failed: {e}"}, status_code=400)
        if not res["readonly"]:
            return JSONResponse({"error": M.NOT_READ_ONLY}, status_code=400)

    def _mut(cfg):
        cfg["misp"] = new.model_dump()
    update_config(_config_path(request), _mut)
    settings.misp = new
    if new.url != old.url:               # another MISP: what the old one listed no longer counts
        db.clear_ti_feed(M.FEED)
        db.ipam_set(M.STATE_KEY, {})
    sched = getattr(request.app.state, "scheduler", None)
    read_now = M.filter_id(new) != M.filter_id(old) or not db.ti_status().get(M.FEED)
    if sched is not None:
        sched.apply_misp_schedule(soon=read_now)
    _audit(request, "misp_settings_saved", f"enabled={new.enabled} url={new.url} days={new.days} to_ids={new.to_ids_only} "
                                           f"published={new.published_only} every={new.refresh_hours}h")
    return {"ok": True, "config": _public(new), "status": M.status(db),
            "reading": bool(sched is not None and read_now and M.ready(new))}


@router.post("/misp/refresh")
def misp_refresh(request: Request):
    settings = _settings(request)
    if not M.ready(settings.misp):
        return JSONResponse({"error": "Tick Connect to MISP, then Save first"}, status_code=400)
    started = M.start_sync(settings, _db(request))
    if started:
        _audit(request, "misp_sync", "")
    return {"ok": True, "started": started}
