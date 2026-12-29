# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Cluster Ops page (1.42): Graylog write failures and who most likely sent them, fields typed
differently in different indices, field counts per index set, and one action: pin a field as
string on an index set, made as the signed-in Graylog user and audited."""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from glogarch.clusterops import arrival as A, collector as C, failures as F, perf as P, testport as T
from glogarch.clusterops.jt_ops_agent import NEVER_PORTS
from glogarch.core.config import OpsConfig
from glogarch.core.config_writer import update_config
from glogarch.graylog import alerting as gla
from glogarch.graylog.maintenance import is_graylog_internal_prefix
from glogarch.opensearch import clause_limit
from glogarch.utils.errtext import exc_text
from glogarch.utils.logging import get_logger
from glogarch.utils.sanitize import sanitize
from glogarch.web import gl_identity
from glogarch.web.routes.alerting import _call
from glogarch.web.routes.api import _audit, _config_path, _db, _settings

log = get_logger(__name__)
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
        if r["kind"] in (F.FIELD_TYPE, F.TYPE_CHANGE) and r["field"]:
            src = db.ops_source_get(server, r["field"]) if r["kind"] == F.FIELD_TYPE else None
            r["inference"] = (src or {}).get("result")
            r["inferred_at"] = (src or {}).get("inferred_at")
            r["pin_type"] = F.pin_type(r["ftype"])
            r["pinned"] = _pinned_for(((sets.get(r["index_set"]) or {}).get("pinned") or {}).get(r["field"]), r["pin_type"])
            r["can_pin"] = not r["pinned"] and bool(r["index_set_id"]) and F.can_pin_string(r["field"]) \
                and not is_graylog_internal_prefix(r["index_set"])
            out_fields.append(r)
        else:
            out_other.append(r)
    out_fields.sort(key=lambda r: (-r["today"], -r["total"]))
    out_other.sort(key=lambda r: -r["total"])
    return {"days": days, "fields": out_fields, "other": out_other}


def _pinned_for(pinned: str | None, want: str) -> str:
    """The custom type already set, when it solves the refusal ("" otherwise): string takes every value."""
    return pinned if pinned == "string" or (pinned == "double" and want == "double") else ""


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
            c["pin_type"] = F.pin_type(c.get("types"))
            c["can_pin"] = F.can_pin_string(c["field"])
        pinned = {x.get("id"): x.get("pinned") or {} for x in db.ops_get(srv.name, "index_sets")[0] or []}
        for x in fields.get("index_sets") or []:
            x["pinned"] = pinned.get(x.get("id")) or {}
            # a check stored by an older release carries no limit and was judged against a fixed 2,048: judge again here
            if isinstance(x.get("fields"), int):
                x["level"] = F.field_level(x["fields"], lim["limit"])
    last, _ = db.ops_get(srv.name, "last_run")
    unread, _ = db.ops_get(srv.name, "unread")
    cursor, _ = db.ops_get(srv.name, "cursor")
    perf = P.current(db, srv.name, settings.ops.perf_interval_seconds)
    worst = [{k: f[k] for k in ("id", "level", "host", "stage")} for f in perf["findings"] if f["level"] in ("bad", "warn")]
    return {"server": srv.name, "servers": [x.name for x in settings.servers],
            "config": settings.ops.model_dump(), "last_run": last, "unread": unread,
            "perf": {"at": perf["at"], "findings": worst, "error": perf["error"]},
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
    new.perf_interval_seconds = max(15, min(int(new.perf_interval_seconds), 3600))
    new.perf_minutes = max(1, min(int(new.perf_minutes), 1440))
    new.perf_days = max(1, min(int(new.perf_days), 90))
    new.capture_days = max(1, min(int(new.capture_days), 365))
    new.capture_ports = sorted({p for p in new.capture_ports if 0 < p < 65536 and p not in NEVER_PORTS})[:50]

    def _mut(cfg):
        cfg["ops"] = new.model_dump()
    update_config(_config_path(request), _mut)
    settings.ops = new
    sched = getattr(request.app.state, "scheduler", None)
    if sched is not None and hasattr(sched, "apply_ops_schedule"):
        sched.apply_ops_schedule()
        sched.apply_perf_schedule()
    _audit(request, "ops_settings_saved",
           f"enabled={new.enabled} interval={new.interval_minutes} notify={new.notify} "
           f"digest={new.digest}@{new.digest_hour} infer_days={new.infer_days} capture_days={new.capture_days} "
           f"capture_ports={new.capture_ports} resend_auto={new.resend_auto} "
           f"perf={new.perf_enabled}@{new.perf_interval_seconds}s perf_notify={new.perf_notify}@{new.perf_minutes}min "
           f"perf_days={new.perf_days}")
    return {"ok": True, "config": new.model_dump()}


MAX_PIN = 200


@router.post("/ops/pin-string")
async def ops_pin_string(request: Request):
    """Pin fields on one index set to a type every value fits in, Graylog's own custom field type:
    string (keyword) or double. `field` + `type`, or `fields: [{field, type}]` for several. Takes
    effect at the next index rotation: rotate=false, so no index is rotated (or deleted) early."""
    body = await request.json() or {}
    srv = _server(request, body.get("server"))
    if srv is None:
        return JSONResponse({"error": "Unknown server"}, status_code=400)
    items = body.get("fields") if isinstance(body.get("fields"), list) else [body]
    want: dict[str, str] = {}
    for x in items:
        x = x if isinstance(x, dict) else {}
        want[str(x.get("field") or "")] = str(x.get("type") or "string")
    if not want or len(want) > MAX_PIN or not all(F.can_pin_string(f) and tp in F.PIN_TYPES for f, tp in want.items()):
        return JSONResponse({"error": "This field cannot be changed here"}, status_code=400)
    set_id = str(body.get("index_set_id") or "")
    if not set_id or not set_id.isalnum() or len(set_id) > 64:
        return JSONResponse({"error": "Unknown index set"}, status_code=400)
    done: dict[str, str] = {}

    async def go(c: gla.AlertingClient):
        s = await c._req("GET", f"/system/indices/index_sets/{set_id}")
        prefix = (s or {}).get("index_prefix") or ""
        if not prefix or is_graylog_internal_prefix(prefix):
            return {"refused": True}
        for field, tp in want.items():
            if field in done:                 # a retry after a new sign-in does not repeat what is set
                continue
            await c._req("PUT", "/system/indices/mappings",
                         json={"rotate": False, "field": field, "index_sets": [set_id], "type": tp})
            done[field] = tp
        return {"index_set": (s or {}).get("title") or prefix, "prefix": prefix}

    res, err = await _call(request, srv, go)
    if err is None and res.get("refused"):
        return JSONResponse({"error": "Graylog's own index sets are not changed here"}, status_code=400)
    who = getattr(gl_identity.get(request.session, srv.name), "username", "")
    where = (res or {}).get("prefix") or set_id
    for field, tp in done.items():            # those set before a failure are recorded too
        _audit(request, "ops_field_pinned_string" if tp == "string" else "ops_field_pinned_number",
               f"server={srv.name} index_set={where} field={field} graylog_user={who}")
        _note_pinned(_db(request), srv.name, set_id, field, tp)
    if err is not None:
        if getattr(err, "status_code", 0) != 403:
            left = [f for f in want if f not in done]
            _audit(request, "ops_field_pin_failed", f"server={srv.name} index_set={set_id} field={','.join(left)[:300]}")
        return err
    return {"ok": True, "fields": done, **res}


def _note_pinned(db, server: str, set_id: str, field: str, tp: str) -> None:
    """Show the field as pinned at once instead of after the next hourly read."""
    sets, _ = db.ops_get(server, "index_sets")
    for s in sets or []:
        if s.get("id") == set_id:
            s["pinned"] = {**(s.get("pinned") or {}), field: tp}
            db.ops_set(server, "index_sets", sets)


# --- a sent log that does not show in Search (1.43): arrival.py watches the inputs' counters,
# testport.py receives on this host and shows what the device really sends ---------------------

def _unreadable(e: Exception) -> JSONResponse:
    log.info("Arrival check failed", error=exc_text(e)[:300])
    return JSONResponse({"error": f"Graylog could not be read: {sanitize(exc_text(e))[:300]}"}, status_code=502)


@router.get("/ops/arrival/inputs")
async def arrival_inputs(request: Request, server: str = ""):
    srv = _server(request, server)
    if srv is None:
        return JSONResponse({"error": "Unknown server"}, status_code=400)
    try:
        return {"inputs": await A.list_inputs(_settings(request), srv)}
    except Exception as e:
        return _unreadable(e)


@router.post("/ops/arrival/start")
async def arrival_start(request: Request):
    body = await request.json() or {}
    srv = _server(request, body.get("server"))
    if srv is None:
        return JSONResponse({"error": "Unknown server"}, status_code=400)
    input_id = str(body.get("input_id") or "")
    if input_id and not (input_id.isalnum() and len(input_id) <= 64):
        return JSONResponse({"error": "Unknown input"}, status_code=400)
    try:
        sender = A.clean_ip(body.get("sender"))
    except ValueError:
        return JSONResponse({"error": "The sender must be an IP address"}, status_code=400)
    try:
        v = await A.start(_settings(request), srv, input_id, sender)
        _audit(request, "ops_arrival_watched", f"server={srv.name} input={v['rows'][0]['title'] if input_id else 'all'} sender={sender or 'any'}")
        return v
    except A.Refused as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    except Exception as e:
        return _unreadable(e)


@router.get("/ops/arrival/poll")
async def arrival_poll(request: Request, server: str = "", id: str = ""):
    srv = _server(request, server)
    w = A.get_watch(id, srv.name) if srv is not None else None
    if w is None:
        return JSONResponse({"error": "This check has ended, start it again"}, status_code=404)
    try:
        return await A.poll(_settings(request), srv, w)
    except Exception as e:
        return _unreadable(e)


@router.get("/ops/testport")
async def testport_get(request: Request):
    return T.current()


@router.post("/ops/testport/open")
async def testport_open(request: Request):
    body = await request.json() or {}
    try:
        port, minutes = int(body.get("port")), int(body.get("minutes") or 10)
    except (TypeError, ValueError):
        return JSONResponse({"error": "The test port must be between 1024 and 65535"}, status_code=400)
    try:
        sender = A.clean_ip(body.get("sender"))
    except ValueError:
        return JSONResponse({"error": "The sender must be an IP address"}, status_code=400)
    try:
        p = await T.open_port(port, minutes, sender, str(request.session.get("username") or ""))
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=409)
    _audit(request, "ops_testport_opened", f"port={port} minutes={minutes} sender={sender or 'any'}")
    return p.view()


@router.post("/ops/testport/close")
async def testport_close(request: Request):
    p = T.close_port()
    if p is not None:
        _audit(request, "ops_testport_closed", f"port={p.port} received={p.total}")
    return T.current()
