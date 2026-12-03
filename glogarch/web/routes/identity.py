# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Identity directory page (1.39, Security -> Identities): what the directory found per server, a
try-a-name box, and the admin's corrections (fields left out, fields added, links set by hand)."""
from __future__ import annotations

import asyncio
import re

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from glogarch.identity import directory as D, names as N, resolve as IR
from glogarch.utils.logging import get_logger
from glogarch.web.routes.api import _audit, _db, _settings

log = get_logger(__name__)
router = APIRouter()
_FIELD = re.compile(r"[A-Za-z0-9_.@\-]{1,200}")


def _server(request: Request, name: str):
    settings = _settings(request)
    try:
        return settings.get_server(name or None)
    except ValueError:
        return None


@router.get("/identity")
def identity_get(request: Request, server: str = ""):
    srv = _server(request, server)
    if srv is None:
        return JSONResponse({"error": "Unknown server"}, status_code=400)
    db = _db(request)
    d = D.load(db, srv.name) or {}
    settings = _settings(request)
    fields = [{"name": f, "role": e.get("role"), "count": e.get("count", 0), "inputs": e.get("inputs") or {},
               "values": len((d.get("values") or {}).get(f) or [])} for f, e in (d.get("fields") or {}).items()]
    links = [{k: lk.get(k) for k in ("from", "to", "table", "rule")} | {"pairs": len(lk.get("pairs") or [])}
             for lk in d.get("links") or []]
    return {"server": srv.name, "servers": [s.name for s in settings.servers],
            "built_at": d.get("built_at"), "seconds": d.get("seconds"), "candidates": d.get("candidates"),
            "fields": fields, "links": links, "errors": d.get("errors") or [],
            "overrides": D.overrides(db, srv.name), "building": srv.name in D._building,
            "suggestions": _open_suggestions(d, D.overrides(db, srv.name)),
            "expand_on": bool(getattr(settings.ai, "identity_expand", True)), "ai_on": bool(settings.ai.enabled)}


def _open_suggestions(d: dict, ov: dict) -> list[dict]:
    """Suggestions not yet confirmed (in a saved person) or rejected."""
    rej = {(str(a).lower(), str(b).lower()) for a, b in (ov.get("rejected") or [])}
    out = []
    for sg in IR.suggestions(d):
        if (sg["login"], sg["name"].lower()) in rej:
            continue
        if any(sg["login"] in [N.parts(a)[0] for a in p.get("aliases") or []]
               and sg["name"].lower() in [str(a).lower() for a in p.get("aliases") or []] for p in ov.get("people") or []):
            continue
        out.append(sg)
    return out[:50]


@router.post("/identity/rebuild")
async def identity_rebuild(request: Request):
    body = await request.json() or {}
    srv = _server(request, body.get("server", ""))
    if srv is None:
        return JSONResponse({"error": "Unknown server"}, status_code=400)
    if srv.name in D._building:
        return {"status": "building"}
    D.refresh_soon(_settings(request), _db(request), srv)
    _audit(request, "identity_rebuild", f"server={srv.name}")
    await asyncio.sleep(0)
    return {"status": "building"}


@router.post("/identity/overrides")
async def identity_overrides(request: Request):
    body = await request.json() or {}
    srv = _server(request, body.get("server", ""))
    if srv is None:
        return JSONResponse({"error": "Unknown server"}, status_code=400)

    def names(key):
        out = []
        for v in body.get(key) or []:
            v = str(v).strip()
            if not _FIELD.fullmatch(v):
                raise ValueError(v)
            if v not in out:
                out.append(v)
        return out[:200]
    try:
        ov = {"disabled_fields": names("disabled_fields"), "extra_fields": names("extra_fields"), "links": []}
        for lk in body.get("links") or []:
            a, b = str(lk.get("from") or "").strip(), str(lk.get("to") or "").strip()
            if not (_FIELD.fullmatch(a) and _FIELD.fullmatch(b)) or a == b:
                raise ValueError(f"{a} -> {b}")
            ov["links"].append({"from": a, "to": b})
        ov["links"] = ov["links"][:50]
        ov["people"] = []
        for p in body.get("people") or []:
            label = str(p.get("label") or "").strip()[:200]
            aliases = []
            for a in p.get("aliases") or []:
                a = str(a).strip()[:200]
                if a and a not in aliases:
                    aliases.append(a)
            if label and aliases:
                ov["people"].append({"label": label, "aliases": aliases[:30]})
        ov["people"] = ov["people"][:500]
        ov["rejected"] = [[str(a).strip()[:200], str(b).strip()[:200]] for a, b in (body.get("rejected") or [])
                          if str(a).strip() and str(b).strip()][:1000]
    except ValueError as e:
        return JSONResponse({"error": f"Not a field name: {str(e)[:100]}"}, status_code=400)
    db = _db(request)
    db.identity_set(srv.name, "overrides", ov)
    _audit(request, "identity_overrides_saved",
           f"server={srv.name} disabled={len(ov['disabled_fields'])} extra={len(ov['extra_fields'])} links={len(ov['links'])} "
           f"people={len(ov['people'])} rejected={len(ov['rejected'])}")
    D.refresh_soon(_settings(request), db, srv)     # added fields and links need the data read again
    await asyncio.sleep(0)
    return {"ok": True, "overrides": ov}


@router.get("/identity/resolve")
def identity_resolve(request: Request, term: str = "", server: str = ""):
    srv = _server(request, server)
    if srv is None:
        return JSONResponse({"error": "Unknown server"}, status_code=400)
    term = str(term or "").strip()[:200]
    db = _db(request)
    d = D.load(db, srv.name)
    if not d:
        return JSONResponse({"error": "The identity directory has not been built yet"}, status_code=409)
    ov = D.overrides(db, srv.name)
    ids = IR.resolve(d, N.term_of(term), ov, domain=N.mail_domain(term))
    first = next(iter(d.get("fields") or {}), "user_name")
    q, _ = IR.expand(f'{first}:{IR._quote(term)}', d, ov) if ids else ("", [])
    return {"term": term, "identities": ids, "query": q}
