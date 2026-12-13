# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Vulnerability lookup settings (System Settings page): read, save, test.
The test looks up CVE-2021-44228 in each enabled source. The NVD API key is never returned
(masked); a masked or empty key on save keeps the stored one, `nvd_api_key_clear` removes it."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from glogarch.core.config import CveLookupConfig
from glogarch.core.config_writer import reconcile_secret, update_config
from glogarch.integrations import cve as C
from glogarch.web.routes.api import _audit, _config_path, _mask, _settings

router = APIRouter()


def _public(cfg: CveLookupConfig) -> dict:
    d = cfg.model_dump()
    d["nvd_api_key"] = _mask(cfg.nvd_api_key)
    return d


def _form(body: dict, cur: CveLookupConfig) -> tuple[CveLookupConfig | None, str]:
    body = dict(body or {})
    merged = {**cur.model_dump(), **{k: v for k, v in body.items() if k in CveLookupConfig.model_fields}}
    # an empty box keeps the stored key (it is shown masked); removing it is its own choice
    key = "" if body.get("nvd_api_key_clear") else reconcile_secret(body.get("nvd_api_key"), cur.nvd_api_key)
    merged["nvd_api_key"] = str(key or "").strip()
    try:
        new = CveLookupConfig(**merged)
    except Exception as e:
        return None, f"Invalid settings: {e}"
    new.timeout_seconds = max(5, min(int(new.timeout_seconds), 120))
    new.max_per_question = max(1, min(int(new.max_per_question), 20))
    if new.enabled and not (new.nvd or new.kev or new.msrc):
        return None, "Turn on at least one vulnerability source"
    return new, ""


@router.get("/cve-lookup")
def cve_lookup_get(request: Request):
    return {"config": _public(_settings(request).cve_lookup)}


@router.post("/cve-lookup/test")
async def cve_lookup_test(request: Request):
    new, err = _form(await request.json(), _settings(request).cve_lookup)
    if err:
        return JSONResponse({"error": err}, status_code=400)
    res = await C.probe(new)
    _audit(request, "cve_lookup_test", " ".join(f"{k}={'ok' if v['ok'] else 'failed'}" for k, v in res.items()))
    return {"ok": bool(res) and all(v["ok"] for v in res.values()), "sources": res}


@router.post("/cve-lookup/config")
async def cve_lookup_save(request: Request):
    settings = _settings(request)
    new, err = _form(await request.json(), settings.cve_lookup)
    if err:
        return JSONResponse({"error": err}, status_code=400)

    def _mut(cfg):
        cfg["cve_lookup"] = new.model_dump()
    update_config(_config_path(request), _mut)
    settings.cve_lookup = new
    _audit(request, "cve_lookup_settings_saved",
           f"enabled={new.enabled} nvd={new.nvd} kev={new.kev} msrc={new.msrc} "
           f"nvd_key={'set' if new.nvd_api_key else 'none'} per_question={new.max_per_question} "
           f"ai_only={new.ai_only_accounts}")
    return {"ok": True, "config": _public(new)}
