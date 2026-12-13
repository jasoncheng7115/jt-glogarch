# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Web search settings (1.40, System Settings page): read, save, test the mcp_searxng server.
The test opens an MCP session and lists the tools; it searches nothing."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from glogarch.core.config import WebSearchConfig
from glogarch.core.config_writer import update_config
from glogarch.integrations import websearch as W
from glogarch.utils.logging import get_logger
from glogarch.web.routes.api import _audit, _config_path, _settings

log = get_logger(__name__)
router = APIRouter()


def _form(body: dict, cur: WebSearchConfig) -> tuple[WebSearchConfig | None, str]:
    body = dict(body or {})
    merged = {**cur.model_dump(), **{k: v for k, v in body.items() if k in WebSearchConfig.model_fields}}
    merged["url"] = str(merged.get("url") or "").strip().rstrip("/")
    try:
        new = WebSearchConfig(**merged)
    except Exception as e:
        return None, f"Invalid settings: {e}"
    new.timeout_seconds = max(5, min(int(new.timeout_seconds), 120))
    new.max_results = max(1, min(int(new.max_results), 10))
    new.max_per_question = max(1, min(int(new.max_per_question), 10))
    if new.language not in W.LANGUAGES:
        new.language = "en-US"
    new.blocked_words = list(dict.fromkeys(str(x).strip()[:80] for x in new.blocked_words or [] if str(x).strip()))[:100]
    err = W.check_url(new.url) if (new.enabled or new.url) else ""
    if err:
        return None, err
    return new, ""


@router.get("/web-search")
def web_search_get(request: Request):
    return {"config": _settings(request).web_search.model_dump(), "languages": list(W.LANGUAGES)}


@router.post("/web-search/test")
async def web_search_test(request: Request):
    new, err = _form(await request.json(), _settings(request).web_search)
    if err:
        return JSONResponse({"error": err}, status_code=400)
    try:
        res = await W.probe(new)
    except W.WebSearchError as e:
        return {"ok": False, "error": str(e)}
    _audit(request, "web_search_test", f"url={new.url} server={res['server']} web_search={res['ok']}")
    return {**res, "error": "" if res["ok"] else "The server does not offer web_search"}


@router.post("/web-search/config")
async def web_search_save(request: Request):
    settings = _settings(request)
    new, err = _form(await request.json(), settings.web_search)
    if err:
        return JSONResponse({"error": err}, status_code=400)
    if new.enabled:
        try:
            res = await W.probe(new)
        except W.WebSearchError as e:
            return JSONResponse({"error": f"Web search test failed: {e}"}, status_code=400)
        if not res["ok"]:
            return JSONResponse({"error": "The server does not offer web_search"}, status_code=400)

    def _mut(cfg):
        cfg["web_search"] = new.model_dump()
    update_config(_config_path(request), _mut)
    settings.web_search = new
    W._sessions.clear()
    _audit(request, "web_search_settings_saved",
           f"enabled={new.enabled} url={new.url} per_question={new.max_per_question} "
           f"ai_only={new.ai_only_accounts} blocked_words={len(new.blocked_words)}")
    return {"ok": True, "config": new.model_dump()}
