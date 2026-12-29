# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Cluster Ops checks against one Graylog server (read-only; the server connection's account).

Per run:
  1. `GET /api/system/indexer/failures/count?since=<last read>`: one request. Only when there are
     new failures are their details read (newest first, `max_failures_per_run` at most) and counted
     per local day, kind, field, type and index set.
  2. For each field whose values were rejected: at most once an hour, ONE aggregation over the last
     `infer_days` days of messages that do have the field, by input and source, with Graylog's
     `latest(field)` per sender -> `failures.infer()`. Measured on log4 (7.2.2, 10 days): 5 s.
  3. At most once an hour: index sets, the field count of each (`index_sets/types/{id}`, one
     request each) and the fields typed differently in different indices (`POST /api/views/fields`,
     about 1 s for 3,378 fields).
No message text is read; no full-text search is made.
"""
from __future__ import annotations

import re
import threading
from datetime import datetime, timedelta, timezone

from glogarch.clusterops import failures as F
from glogarch.graylog import by_input
from glogarch.graylog.client import GraylogClient
from glogarch.graylog.maintenance import is_graylog_internal_prefix
from glogarch.opensearch import clause_limit
from glogarch.ratelimit.limiter import RateLimiter
from glogarch.utils.errtext import exc_text
from glogarch.utils.logging import get_logger
from glogarch.utils.sanitize import sanitize

log = get_logger(__name__)
_H = {"X-Requested-By": "jt-glogarch"}
PAGE = 200
INFER_EVERY_SEC = 3600
FIELDS_EVERY_SEC = 3600
FIRST_LOOK_HOURS = 24          # a first run reads back this far, not the whole failure history
_busy: set[str] = set()
_busy_lock = threading.Lock()
_LUCENE_SPECIAL = re.compile(r'([+\-&|!(){}\[\]^"~*?:\\/ ])')


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _parse_ts(s: str) -> datetime | None:
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None


def _local_day(dt: datetime) -> str:
    return dt.astimezone().strftime("%Y-%m-%d")


def exists_query(field: str) -> str:
    return "_exists_:" + _LUCENE_SPECIAL.sub(r"\\\1", field)


def group_failures(items: list[dict], sets: list[dict]) -> list[dict]:
    """Failure records -> counted groups for `ArchiveDB.ops_add_failures`."""
    groups: dict[tuple, dict] = {}
    for it in items:
        ts = _parse_ts(it.get("timestamp"))
        if ts is None:
            continue
        p = F.parse(it.get("message"))
        idx = str(it.get("index") or "")
        s = F.index_set_for(idx, sets)
        iset = (s or {}).get("index_prefix") or re.sub(r"_\d+$", "", idx)
        key = (_local_day(ts), p["kind"], p["field"], p["type"], iset)
        g = groups.get(key)
        stamp = _iso(ts)
        if g is None:
            g = groups[key] = {"day": key[0], "kind": key[1], "field": key[2], "ftype": key[3], "index_set": iset,
                               "count": 0, "first_at": stamp, "last_at": stamp, "last_index": idx, "samples": []}
        g["count"] += 1
        g["first_at"] = min(g["first_at"], stamp)
        if stamp >= g["last_at"]:
            g["last_at"], g["last_index"] = stamp, idx
        v = p["value"] or sanitize(p.get("reason") or "")
        if v and v not in g["samples"] and len(g["samples"]) < 5:
            g["samples"].append(v)
    return list(groups.values())


async def read_new_failures(client: GraylogClient, db, server: str, cfg, sets: list[dict]) -> dict:
    """Read the failures added since the last run and store their counts."""
    cursor, _ = db.ops_get(server, "cursor")
    cursor = cursor or {}
    since = _parse_ts(cursor.get("ts")) if cursor.get("ts") else None
    first = since is None
    if first:
        since = datetime.now(timezone.utc) - timedelta(hours=FIRST_LOOK_HOURS)
    seen_ids = set(cursor.get("ids") or [])
    # after the newest one already read (one at that very millisecond is picked up with the next)
    probe = since if first else since + timedelta(milliseconds=1)
    cnt = await client.get("/api/system/indexer/failures/count", params={"since": _iso(probe)})
    total_new = int((cnt or {}).get("count") or 0)
    if total_new <= 0:
        if first:
            db.ops_set(server, "cursor", {"ts": _iso(since), "ids": []})
        return {"new": 0, "read": 0, "unread": 0, "fields": {}}
    limit = max(PAGE, min(int(cfg.max_failures_per_run or 2000), 20000))
    items, offset, done = [], 0, False
    while not done and len(items) < limit:
        page = await client.get("/api/system/indexer/failures", params={"limit": PAGE, "offset": offset})
        rows = (page or {}).get("failures") or []
        if not rows:
            break
        for r in rows:
            ts = _parse_ts(r.get("timestamp"))
            if ts is None:
                continue
            if ts < since or (ts == since and r.get("letter_id") in seen_ids):
                done = True
                break
            items.append(r)
            if len(items) >= limit:
                break
        offset += PAGE
    if items:
        newest = max(_parse_ts(r["timestamp"]) for r in items)
        ids = [r.get("letter_id") for r in items if _parse_ts(r["timestamp"]) == newest]
        if newest == since:
            ids = list(seen_ids | set(ids))
        db.ops_set(server, "cursor", {"ts": _iso(newest), "ids": ids[:500]})
    groups = group_failures(items, sets)
    db.ops_add_failures(server, groups)
    fields: dict[str, dict] = {}
    for g in groups:
        if g["kind"] == F.FIELD_TYPE and g["field"]:
            f = fields.setdefault(g["field"], {"type": g["ftype"], "values": [], "count": 0})
            f["count"] += g["count"]
            f["values"] = list(dict.fromkeys(f["values"] + g["samples"]))[:5]
    unread = max(0, total_new - len(items)) if not done else 0
    return {"new": len(items), "read": len(items), "unread": unread, "fields": fields}


async def senders(client: GraylogClient, field: str, days: int) -> list[dict]:
    """Who sent messages with `field` that did get in: one aggregation (input x source)."""
    body = {"query": exists_query(field),
            "timerange": {"type": "relative", "range": int(max(1, min(days, 90)) * 86400)},
            "group_by": [{"field": "gl2_source_input", "limit": 20}, {"field": "source", "limit": 20}],
            "metrics": [{"function": "count"}, {"function": "latest", "field": field}]}
    resp = await by_input.ask(lambda b: client.post_once("/api/search/aggregate", json=b, headers=_H), body, total=False)
    rows = []
    for r in (resp or {}).get("datarows") or []:
        if isinstance(r, list) and len(r) == 4:
            n = r[2]
            rows.append({"input": r[0], "source": r[1], "count": int(n) if isinstance(n, (int, float)) else 0,
                         "sample": r[3] if isinstance(r[3], (str, int, float, bool)) else ""})
    return rows


async def infer_field(client: GraylogClient, field: str, values: list, ftype: str, days: int) -> dict:
    rows = await senders(client, field, days)
    res = F.infer(values, ftype, rows)
    res.update(field=field, ftype=ftype, values=list(values)[:5], days=days)
    return res


async def index_sets(client: GraylogClient) -> list[dict]:
    d = await client.get("/api/system/indices/index_sets", params={"skip": 0, "limit": 200})
    out = [{"id": s.get("id"), "title": s.get("title"), "index_prefix": s.get("index_prefix")}
           for s in (d or {}).get("index_sets") or [] if s.get("id")]
    for s in out:
        s["pinned"] = {} if is_graylog_internal_prefix(s["index_prefix"]) else await pinned_fields(client, s["id"])
    return out


async def pinned_fields(client: GraylogClient, set_id: str) -> dict:
    """{field: type} of the custom field types set on one index set ({} when Graylog does not say:
    the page then only keeps offering to pin). They apply from the next index on."""
    try:
        d = await client.get(f"/api/system/indices/index_sets/types/{set_id}",
                             params={"page": 1, "per_page": 500, "filters": "origin:OVERRIDDEN_INDEX"})
    except Exception as e:
        log.info("Custom field types not read", index_set=set_id, error=sanitize(exc_text(e))[:200])
        return {}
    return {x["field_name"]: x.get("type") for x in (d or {}).get("elements") or []
            if x.get("field_name") and x.get("origin") == "OVERRIDDEN_INDEX"}


async def check_fields(client: GraylogClient, sets: list[dict], days: int, limit: dict,
                       index_limits: dict[str, int] | None = None) -> dict:
    """Field count of every log index set, judged twice: `level` against what a search without a field
    name takes (`limit` = {limit, source}, `clause_limit.get_limit`), and `index_level` against how
    many fields its index may hold (`index_limits` = {prefix: n}; None where it could not be read)."""
    index_limits = index_limits or {}
    n_limit = int(limit["limit"])
    counts = []
    for s in sets:
        if is_graylog_internal_prefix(s.get("index_prefix")):
            continue
        try:
            d = await client.get(f"/api/system/indices/index_sets/types/{s['id']}",
                                 params={"page": 1, "per_page": 1})
            n = int(((d or {}).get("pagination") or {}).get("total") or (d or {}).get("total") or 0)
            cap = index_limits.get(s.get("index_prefix"))
            counts.append({**s, "fields": n, "level": F.field_level(n, n_limit), "index_limit": cap,
                           "index_level": F.field_level(n, cap) if cap else None})
        except Exception as e:
            counts.append({**s, "fields": None, "level": "error", "error": sanitize(exc_text(e))[:200]})
    fl = await client.post_once("/api/views/fields", headers=_H, json={
        "streams": [], "timerange": {"type": "relative", "range": int(max(1, min(days, 90)) * 86400)}})
    fl = fl if isinstance(fl, list) else []
    return {"index_sets": counts, "conflicts": F.compound_types(fl), "fields_total": len(fl),
            "limit": n_limit, "limit_source": limit.get("source"), "index_limits_read": bool(index_limits)}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _age_sec(at: str | None) -> float:
    t = _parse_ts(at) if at else None
    if t is None:
        return float("inf")
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return (_now() - t).total_seconds()


async def run_check(settings, db, server, force: bool = False, notify: bool = True) -> dict:
    """One Cluster Ops run for one server. `force` (the page's Check now) re-runs the inference and
    the field checks even if they ran within the hour."""
    with _busy_lock:
        if server.name in _busy:
            return {"busy": True}
        _busy.add(server.name)
    cfg = settings.ops
    out = {"server": server.name, "at": _iso(_now()), "errors": []}
    try:
        async with GraylogClient(server, RateLimiter(settings.rate_limit)) as client:
            sets_cache, sets_at = db.ops_get(server.name, "index_sets")
            sets = sets_cache or []
            if force or not sets or "pinned" not in sets[0] or _age_sec(sets_at) > FIELDS_EVERY_SEC:
                try:
                    sets = await index_sets(client)
                    db.ops_set(server.name, "index_sets", sets)
                except Exception as e:
                    out["errors"].append(f"index sets: {sanitize(exc_text(e))[:200]}")
            res = await read_new_failures(client, db, server.name, cfg, sets)
            out.update(new=res["new"], unread=res["unread"])
            if res["unread"]:
                db.ops_set(server.name, "unread", {"count": res["unread"], "at": out["at"]})
            fields = dict(res["fields"])
            if force:      # re-infer every field rejected in the last 7 days
                day_from = (datetime.now().astimezone() - timedelta(days=7)).strftime("%Y-%m-%d")
                for g in db.ops_failures_since(server.name, day_from):
                    if g["kind"] == F.FIELD_TYPE and g["field"]:
                        f = fields.setdefault(g["field"], {"type": g["ftype"], "values": [], "count": 0})
                        f["values"] = list(dict.fromkeys(f["values"] + g["samples"]))[:5]
                        f["type"] = f["type"] or g["ftype"]
            inferred = []
            for field, info in sorted(fields.items())[:30]:
                prev = db.ops_source_get(server.name, field)
                if prev and not force and _age_sec(prev.get("inferred_at")) < INFER_EVERY_SEC:
                    continue
                try:
                    r = await infer_field(client, field, info["values"], info["type"], int(cfg.infer_days or 10))
                except Exception as e:
                    out["errors"].append(f"{field}: {sanitize(exc_text(e))[:200]}")
                    continue
                notified = list((prev or {}).get("notified") or [])
                fresh = _new_senders(r, notified)
                caught = db.ops_get(server.name, "capture_notified")[0] or []
                if any(k.startswith(field + "|") for k in caught):
                    pass                     # an agent found the real sender and that was notified
                elif fresh and notify and cfg.notify:
                    try:
                        from glogarch.notify.sender import notify_ops_sources
                        await notify_ops_sources(server.name, r, fresh, info.get("count", 0))
                    except Exception as e:
                        log.warning("Cluster Ops notification failed", server=server.name, field=field,
                                    error=exc_text(e))
                notified = list(dict.fromkeys(notified + fresh))[:200]
                db.ops_source_set(server.name, field, r, notified)
                inferred.append(field)
            out["inferred"] = inferred
            fc, fc_at = db.ops_get(server.name, "fields")
            if force or not fc or "index_limits_read" not in fc or _age_sec(fc_at) > FIELDS_EVERY_SEC:
                try:
                    lim = await clause_limit.get_limit(settings, server, gl_get=lambda p: client.get(p), force=force)
                    caps = await clause_limit.index_field_limits(
                        settings, server, [s["index_prefix"] for s in sets
                                           if not is_graylog_internal_prefix(s.get("index_prefix"))])
                    db.ops_set(server.name, "fields", await check_fields(
                        client, sets, int(cfg.infer_days or 10), lim, caps))
                except Exception as e:
                    out["errors"].append(f"field check: {sanitize(exc_text(e))[:200]}")
    except Exception as e:
        out["errors"].append(sanitize(exc_text(e))[:300])
        log.warning("Cluster Ops check failed", server=server.name, error=exc_text(e))
    finally:
        with _busy_lock:
            _busy.discard(server.name)
    db.ops_set(server.name, "last_run", out)
    return out


def _new_senders(r: dict, notified: list) -> list[str]:
    """Keys of senders not notified before; `?` stands for "sender unknown" (said once)."""
    keys = [f"{s.get('input')}|{s.get('source')}" for s in r.get("sources") or []]
    if not keys:
        keys = ["?"]
    return [k for k in keys if k not in notified]


def digest_rows(db, server: str, day: str) -> list[dict]:
    """One day's failures per kind/field with the inferred senders (for the daily summary)."""
    rows: dict[tuple, dict] = {}
    for g in db.ops_failures_since(server, day):
        if g["day"] != day:
            continue
        k = (g["kind"], g["field"])
        r = rows.setdefault(k, {"kind": g["kind"], "field": g["field"], "ftype": g["ftype"], "count": 0})
        r["count"] += g["count"]
    out = []
    for r in rows.values():
        src = db.ops_source_get(server, r["field"]) if r["field"] else None
        r["sources"] = ((src or {}).get("result") or {}).get("sources") or []
        r["confidence"] = ((src or {}).get("result") or {}).get("confidence") or ""
        out.append(r)
    return sorted(out, key=lambda r: -r["count"])
