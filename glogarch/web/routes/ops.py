# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Cluster Ops page (1.42): Graylog write failures and who most likely sent them, fields typed
differently in different indices, field counts per index set, and one action: pin a field as
string on an index set, made as the signed-in Graylog user and audited."""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from glogarch.clusterops import collector as C, failures as F
from glogarch.core.config import OpsConfig
from glogarch.core.config_writer import update_config
from glogarch.graylog import alerting as gla
from glogarch.graylog.maintenance import is_graylog_internal_prefix
from glogarch.opensearch import clause_limit
from glogarch.web import gl_identity
from glogarch.web.routes.alerting import _call
from glogarch.web.routes.api import _audit, _config_path, _db, _settings

router = APIRouter()
DAYS = 7


def _server(request: Request, name: str | None):
    settings = _settings(request)
    if name:
        return next((s for s in settings.servers if s.name == name), None)
    try:
        return settings.get_server(None)
    except ValueError:
        return None


def summarize(db, server: str, now: datetime | None = None) -> dict:
    """The last DAYS local days of failures, one row per kind/field/type/index set."""
    now = (now or datetime.now()).astimezone()
    days = [(now - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(DAYS - 1, -1, -1)]
    sets = {s.get("index_prefix"): s for s in (db.ops_get(server, "index_sets")[0] or [])}
    rows: dict[tuple, dict] = {}
    for g in db.ops_failures_since(server, days[0]):
        k = (g["kind"], g["field"], g["ftype"], g["index_set"])
        r = rows.setdefault(k, {"kind": g["kind"], "field": g["field"], "ftype": g["ftype"],
                                "index_set": g["index_set"], "index_set_id": (sets.get(g["index_set"]) or {}).get("id"),
                                "index_set_title": (sets.get(g["index_set"]) or {}).get("title") or g["index_set"],
                                "per_day": {d: 0 for d in days}, "total": 0, "last_at": "", "last_index": "",
                                "samples": []})
        r["per_day"][g["day"]] = r["per_day"].get(g["day"], 0) + g["count"]
        r["total"] += g["count"]
        if (g["last_at"] or "") >= r["last_at"]:
            r["last_at"], r["last_index"] = g["last_at"] or "", g["last_index"]
        r["samples"] = list(dict.fromkeys(r["samples"] + g["samples"]))[:5]
    out_fields, out_other = [], []
    for r in rows.values():
        r["today"] = r["per_day"].get(days[-1], 0)
        r["per_day"] = [[d, r["per_day"][d]] for d in days]
        if r["kind"] == F.FIELD_TYPE and r["field"]:
            src = db.ops_source_get(server, r["field"])
            r["inference"] = (src or {}).get("result")
            r["inferred_at"] = (src or {}).get("inferred_at")
            r["can_pin"] = bool(r["index_set_id"]) and F.can_pin_string(r["field"]) \
                and not is_graylog_internal_prefix(r["index_set"])
            out_fields.append(r)
        else:
            out_other.append(r)
    out_fields.sort(key=lambda r: (-r["today"], -r["total"]))
    out_other.sort(key=lambda r: -r["total"])
    return {"days": days, "fields": out_fields, "other": out_other}


def _field_limit(srv, fields: dict | None) -> dict:
    """The limit the last field check read for this server, else the last one known, else
    OpenSearch's default (stated as such on the page)."""
    if fields and isinstance(fields.get("limit"), int):
        return {"limit": fields["limit"], "source": fields.get("limit_source") or "default"}
    return clause_limit.peek(clause_limit.key_for(srv)) or {"limit": clause_limit.OPENSEARCH_DEFAULT,
                                                            "source": "unknown"}


@router.get("/ops")
def ops_get(request: Request, server: str = ""):
    settings = _settings(request)
    srv = _server(request, server)
    if srv is None:
        return JSONResponse({"error": "No Graylog server configured"}, status_code=404)
    db = _db(request)
    s = summarize(db, srv.name)
    fields, fields_at = db.ops_get(srv.name, "fields")
    failing = {r["field"] for r in s["fields"]}
    lim = _field_limit(srv, fields)
    if fields:
        for c in fields.get("conflicts") or []:
            c["failing"] = c["field"] in failing
        for x in fields.get("index_sets") or []:
            # a check stored by an older release carries no limit and was judged against a fixed 2,048: judge again here
            if isinstance(x.get("fields"), int):
                x["level"] = F.field_level(x["fields"], lim["limit"])
    last, _ = db.ops_get(srv.name, "last_run")
    unread, _ = db.ops_get(srv.name, "unread")
    cursor, _ = db.ops_get(srv.name, "cursor")
    return {"server": srv.name, "servers": [x.name for x in settings.servers],
            "config": settings.ops.model_dump(), "last_run": last, "unread": unread,
            "read_up_to": (cursor or {}).get("ts"), "running": srv.name in C._busy,
            "signed_in": srv.name in gl_identity.signed_in_servers(request.session),
            "limit": lim["limit"], "limit_source": lim["source"], "fields_check": fields, "fields_checked_at": fields_at, **s}


@router.post("/ops/check")
async def ops_check(request: Request):
    body = await request.json() or {}
    srv = _server(request, body.get("server"))
    if srv is None:
        return JSONResponse({"error": "Unknown server"}, status_code=400)
    res = await C.run_check(_settings(request), _db(request), srv, force=True)
    if res.get("busy"):
        return JSONResponse({"error": "A check of this server is already running"}, status_code=409)
    _audit(request, "ops_check", f"server={srv.name} new={res.get('new', 0)} errors={len(res.get('errors') or [])}")
    return res


@router.post("/ops/settings")
async def ops_settings(request: Request):
    body = await request.json() or {}
    settings = _settings(request)
    merged = {**settings.ops.model_dump(), **{k: v for k, v in body.items() if k in OpsConfig.model_fields}}
    try:
        new = OpsConfig(**merged)
    except Exception as e:
        return JSONResponse({"error": f"Invalid settings: {e}"}, status_code=400)
    new.interval_minutes = max(1, min(int(new.interval_minutes), 1440))
    new.digest_hour = max(0, min(int(new.digest_hour), 23))
    new.infer_days = max(1, min(int(new.infer_days), 90))
    new.max_failures_per_run = max(200, min(int(new.max_failures_per_run), 20000))

    def _mut(cfg):
        cfg["ops"] = new.model_dump()
    update_config(_config_path(request), _mut)
    settings.ops = new
    sched = getattr(request.app.state, "scheduler", None)
    if sched is not None and hasattr(sched, "apply_ops_schedule"):
        sched.apply_ops_schedule()
    _audit(request, "ops_settings_saved",
           f"enabled={new.enabled} interval={new.interval_minutes} notify={new.notify} "
           f"digest={new.digest}@{new.digest_hour} infer_days={new.infer_days}")
    return {"ok": True, "config": new.model_dump()}


@router.post("/ops/pin-string")
async def ops_pin_string(request: Request):
    """Pin a field as string (keyword) on one index set, Graylog's own custom field type. Takes
    effect at the next index rotation: rotate=false, so no index is rotated (or deleted) early."""
    body = await request.json() or {}
    srv = _server(request, body.get("server"))
    if srv is None:
        return JSONResponse({"error": "Unknown server"}, status_code=400)
    field = str(body.get("field") or "")
    set_id = str(body.get("index_set_id") or "")
    if not F.can_pin_string(field):
        return JSONResponse({"error": "This field cannot be changed here"}, status_code=400)
    if not set_id or not set_id.isalnum() or len(set_id) > 64:
        return JSONResponse({"error": "Unknown index set"}, status_code=400)

    async def go(c: gla.AlertingClient):
        s = await c._req("GET", f"/system/indices/index_sets/{set_id}")
        prefix = (s or {}).get("index_prefix") or ""
        if not prefix or is_graylog_internal_prefix(prefix):
            return {"refused": True}
        await c._req("PUT", "/system/indices/mappings",
                     json={"rotate": False, "field": field, "index_sets": [set_id], "type": "string"})
        return {"index_set": (s or {}).get("title") or prefix, "prefix": prefix}

    res, err = await _call(request, srv, go)
    if err is None and res.get("refused"):
        return JSONResponse({"error": "Graylog's own index sets are not changed here"}, status_code=400)
    if err is not None:
        if getattr(err, "status_code", 0) != 403:
            _audit(request, "ops_field_pin_failed", f"server={srv.name} index_set={set_id} field={field}")
        return err
    who = getattr(gl_identity.get(request.session, srv.name), "username", "")
    _audit(request, "ops_field_pinned_string",
           f"server={srv.name} index_set={res['prefix']} field={field} graylog_user={who}")
    return {"ok": True, **res}
