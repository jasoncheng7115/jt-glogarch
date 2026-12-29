# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""jt-ipam connection settings (1.39, System Settings page): read, save, test, sync now.

The API key is never returned (masked); a masked or empty key on save keeps the stored one, but
only for the same URL: a changed URL needs the key typed again, so a stored key never goes to a
new address. A key whose tool list shows a tool that changes data is refused."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from glogarch.core.config import IpamConfig
from glogarch.core.config_writer import reconcile_secret, update_config
from glogarch.integrations import ipam as I
from glogarch.integrations import ipam_assets as IA
from glogarch.utils.logging import get_logger
from glogarch.web.routes.api import _audit, _config_path, _db, _mask, _settings

log = get_logger(__name__)
router = APIRouter()


def _norm(url: str) -> str:
    return str(url or "").strip().rstrip("/")


def _public(cfg: IpamConfig) -> dict:
    d = cfg.model_dump()
    d["api_key"] = _mask(cfg.api_key)
    return d


def _status(db) -> dict:
    st, _ = db.ipam_get("status")
    subs, _ = db.ipam_get("subnets")
    return {**(st or {}), "subnets": len(subs or []), "assets": db.ipam_get("assets_status")[0]}


@router.get("/ipam")
def ipam_get(request: Request):
    return {"config": _public(_settings(request).ipam), "status": _status(_db(request)),
            "chat_default": list(I.CHAT_DEFAULT), "chat_optional": list(I.CHAT_OPTIONAL)}


def _form(request_body: dict, cur: IpamConfig) -> tuple[IpamConfig | None, str]:
    body = dict(request_body or {})
    url = _norm(body.get("url", cur.url))
    key = body.get("api_key")
    if _norm(cur.url) == url:
        key = reconcile_secret(key, cur.api_key)
    elif key is None or "***" in str(key):
        key = ""                         # a stored key never follows a new URL
    merged = {**cur.model_dump(), **{k: v for k, v in body.items() if k in IpamConfig.model_fields}}
    merged.update(url=url, api_key=str(key or "").strip())
    try:
        new = IpamConfig(**merged)
    except Exception as e:
        return None, f"Invalid settings: {e}"
    new.timeout_seconds = max(3, min(int(new.timeout_seconds), 120))
    new.enrich_max_per_run = max(0, min(int(new.enrich_max_per_run), 200))
    new.internal_customers = [str(x).strip()[:120] for x in new.internal_customers or [] if str(x).strip()][:50]
    new.internal_sections = [str(x).strip()[:120] for x in new.internal_sections or [] if str(x).strip()][:50]
    if new.enabled:
        err = I.check_url(new.url)
        if err:
            return None, err
        if not new.api_key:
            return None, "Enter the jt-ipam API key"
    elif new.url and I.check_url(new.url):
        return None, I.check_url(new.url)
    return new, ""


@router.post("/ipam/test")
async def ipam_test(request: Request):
    cur = _settings(request).ipam
    new, err = _form(await request.json(), cur)
    if err:
        return JSONResponse({"error": err}, status_code=400)
    if not new.url or not new.api_key:
        return JSONResponse({"error": "Enter the jt-ipam URL and API key"}, status_code=400)
    try:
        res = await I.probe(new)
    except I.IpamError as e:
        return {"ok": False, "error": str(e)}
    _audit(request, "ipam_test", f"url={new.url} version={res['version']} tools={res['tools']} readonly={res['readonly']}")
    return {"ok": res["readonly"], **res,
            "error": "" if res["readonly"] else "This API key can change data in jt-ipam; use a read-only key"}


@router.post("/ipam/config")
async def ipam_save(request: Request):
    settings = _settings(request)
    new, err = _form(await request.json(), settings.ipam)
    if err:
        return JSONResponse({"error": err}, status_code=400)
    if new.enabled:
        try:
            res = await I.probe(new)
        except I.IpamError as e:
            return JSONResponse({"error": f"jt-ipam test failed: {e}"}, status_code=400)
        if not res["readonly"]:
            return JSONResponse({"error": "This API key can change data in jt-ipam; use a read-only key"}, status_code=400)

    def _mut(cfg):
        cfg["ipam"] = new.model_dump()
    update_config(_config_path(request), _mut)
    settings.ipam = new
    I._specs.clear()
    sched = getattr(request.app.state, "scheduler", None)
    if sched is not None:
        sched.apply_ipam_schedule()
    _audit(request, "ipam_settings_saved",
           f"enabled={new.enabled} url={new.url} internal={new.use_internal} enrich={new.use_enrich} assets={new.use_assets} "
           f"chat={new.use_chat} external_llm={new.allow_external_llm}")
    return {"ok": True, "config": _public(new), "status": _status(_db(request))}


@router.post("/ipam/refresh")
async def ipam_refresh(request: Request):
    settings = _settings(request)
    cfg, db = settings.ipam, _db(request)
    if not (I.ready(cfg) and (cfg.use_internal or cfg.use_assets)):
        return JSONResponse({"error": "Tick Connect to jt-ipam and Internal networks or Assets, then Save first"}, status_code=400)
    errors = []
    if cfg.use_internal:
        st = await I.refresh_subnets(settings, db)
        errors.append(st.get("error"))
        _audit(request, "ipam_subnets_refreshed", f"count={st.get('count')} error={(st.get('error') or '')[:100]}")
    if cfg.use_assets:
        st = await IA.refresh_assets(settings, db)
        parts = [st.get(k) or {} for k in ("devices", "agents")]
        errors += [p.get("error") for p in parts]
        _audit(request, "ipam_assets_refreshed", " ".join(
            f"{k}={p.get('count')} error={(p.get('error') or '')[:80]}" for k, p in zip(("devices", "agents"), parts)))
    return {"ok": not any(errors), "status": _status(db)}
