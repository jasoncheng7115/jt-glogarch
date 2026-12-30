# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Personal data masking settings (System Settings page): read and save."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from glogarch.core.config import PrivacyConfig
from glogarch.core.config_writer import update_config
from glogarch.web.routes.api import _audit, _config_path, _settings

router = APIRouter()


@router.get("/privacy")
def privacy_get(request: Request):
    return {"config": _settings(request).privacy.model_dump()}


@router.post("/privacy/config")
async def privacy_save(request: Request):
    settings = _settings(request)
    body = await request.json()
    if not isinstance(body, dict):
        return JSONResponse({"error": "Invalid settings: an object is expected"}, status_code=400)
    new = settings.privacy.model_copy(update={k: bool(v) for k, v in body.items() if k in PrivacyConfig.model_fields})

    def _mut(cfg):
        cfg["privacy"] = new.model_dump()
    update_config(_config_path(request), _mut)
    settings.privacy = new
    _audit(request, "privacy_settings_saved", f"notify={new.mask_tw_id_notify} ai={new.mask_tw_id_ai}")
    return {"ok": True, "config": new.model_dump()}
