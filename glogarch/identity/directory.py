# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""The identity directory of one Graylog server: which fields name a person (per input, with their
role), the values seen in them, and the name links read from the pipeline rules. Built in the
background (daily while AI chat is on, and on first use), from the site's own data only.

Measured on log4 (7.2.2, 3,541 fields): 45 candidate fields checked per input in one aggregation
for a day of data, 12 s; values one aggregation per field. Checking every pair of fields for
co-occurrence took 305 s and links actors with their targets (Target_Account with user_name), so
it is not done: only lookups the site itself configured link two names."""
from __future__ import annotations

import asyncio
import time
from datetime import datetime

from glogarch.graylog import by_input
from glogarch.identity import names as N
from glogarch.identity.rules import lookup_links
from glogarch.utils.logging import get_logger

log = get_logger(__name__)

RANGE_SEC = 86400        # a day of data
MAX_FIELDS = 60          # identity fields kept (most used first)
VALUES_PER_FIELD = 1000
LINK_ROWS = 2000
METRIC_CHUNK = 50        # count(field) metrics per aggregation


def _post(ctx, path, body):
    from glogarch.ai.graylog_tools import _graylog_post
    return _graylog_post(ctx, path, body)


def _get(ctx, path, params=None):
    from glogarch.ai.graylog_tools import _graylog_get
    return _graylog_get(ctx, path, params or {})


def _rows(d) -> tuple[list, list]:
    return (d or {}).get("schema") or [], (d or {}).get("datarows") or []


async def _presence(ctx, cands: list[str], range_sec: int) -> dict:
    """{field: {count, inputs: {input_id: n}}} for the candidates with data in the range."""
    out: dict[str, dict] = {}
    for i in range(0, len(cands), METRIC_CHUNK):
        chunk = cands[i:i + METRIC_CHUNK]
        body = {"query": "*", "timerange": {"type": "relative", "range": range_sec},
                "group_by": [{"field": "gl2_source_input", "limit": 200}],
                "metrics": [{"function": "count"}] + [{"function": "count", "field": f} for f in chunk]}
        schema, rows = _rows(await by_input.ask(lambda b: _post(ctx, "/api/search/aggregate", b), body, total=False))
        for row in rows:
            inp = str(row[0])
            for j, col in enumerate(schema):
                f = col.get("field") if col.get("function") == "count" else None
                n = row[j] if j < len(row) else 0
                if f and isinstance(n, (int, float)) and n > 0:
                    e = out.setdefault(f, {"count": 0, "inputs": {}})
                    e["count"] += int(n)
                    e["inputs"][inp] = e["inputs"].get(inp, 0) + int(n)
    return out


async def _values(ctx, field: str, range_sec: int) -> list:
    body = {"query": "*", "timerange": {"type": "relative", "range": range_sec},
            "group_by": [{"field": field, "limit": VALUES_PER_FIELD}], "metrics": [{"function": "count"}]}
    _, rows = _rows(await _post(ctx, "/api/search/aggregate", body))
    return [[str(r[0]), int(r[-1] or 0)] for r in rows if r and N.is_person_value(r[0])]


async def _pairs(ctx, link: dict, range_sec: int) -> list:
    body = {"query": f"_exists_:{link['to']} AND _exists_:{link['from']}",
            "timerange": {"type": "relative", "range": range_sec},
            "group_by": [{"field": link["to"], "limit": 500}, {"field": link["from"], "limit": 10}],
            "metrics": [{"function": "count"}]}
    _, rows = _rows(await _post(ctx, "/api/search/aggregate", body))
    return [[str(r[0]), str(r[1]), int(r[-1] or 0)] for r in rows[:LINK_ROWS]
            if len(r) >= 3 and N.is_person_value(r[0]) and str(r[1]) not in ("", "(Empty Value)")]


async def build(ctx, overrides: dict | None = None, range_sec: int = RANGE_SEC) -> dict:
    """Read the directory from Graylog with `ctx`'s connection (the server's own account)."""
    t0 = time.monotonic()
    ov = overrides or {}
    off = set(ov.get("disabled_fields") or [])
    errors: list[str] = []
    fields = (await _get(ctx, "/api/system/fields")).get("fields") or []
    cands = sorted({f for f in fields if N.is_identity_field(f)} | set(ov.get("extra_fields") or []))
    cands = [f for f in cands if f not in off and f in fields]
    present = await _presence(ctx, cands, range_sec)
    keep = sorted(present, key=lambda f: -present[f]["count"])[:MAX_FIELDS]
    try:
        inputs = {str(x.get("id")): str(x.get("title") or "") for x in (await _get(ctx, "/api/system/inputs")).get("inputs") or []}
    except Exception as e:
        errors.append(f"inputs: {str(e)[:150]}")
        inputs = {}
    sem = asyncio.Semaphore(4)
    values: dict[str, list] = {}

    async def one(f):
        async with sem:
            try:
                values[f] = await _values(ctx, f, range_sec)
            except Exception as e:
                errors.append(f"values {f}: {str(e)[:150]}")
    await asyncio.gather(*(one(f) for f in keep))
    links: list[dict] = []
    try:
        rules = await _get(ctx, "/api/system/pipelines/rule")
        rules = rules if isinstance(rules, list) else []
    except Exception as e:
        errors.append(f"pipeline rules: {str(e)[:150]}")
        rules = []
    found = lookup_links(rules) + [dict(x, table="", rule="(set by hand)") for x in ov.get("links") or []]
    for lk in found:
        if not (N.is_identity_field(lk["to"]) or N.is_identity_field(lk["from"]) or lk.get("rule") == "(set by hand)"):
            continue                       # a lookup of something else (VM names, DNS ...)
        if lk["to"] not in present and lk["from"] not in present:
            continue
        try:
            lk["pairs"] = await _pairs(ctx, lk, range_sec)
            links.append(lk)
        except Exception as e:
            errors.append(f"link {lk['from']}->{lk['to']}: {str(e)[:150]}")
    # a field with no person's name in it (numbers, addresses only) is no identity field here,
    # unless a link names it (a UUID field behind a display-name lookup)
    linked = {f for lk in links for f in (lk["from"], lk["to"])}
    keep = [f for f in keep if values.get(f) or f in linked]
    return {
        "built_at": datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
        "range_sec": range_sec, "seconds": round(time.monotonic() - t0, 1),
        "fields": {f: {"count": present[f]["count"], "role": N.role(f),
                       "inputs": {inputs.get(i, i): n for i, n in present[f]["inputs"].items()}} for f in keep},
        "values": values, "links": links, "candidates": len(cands), "errors": errors[:20],
    }


# ---- in memory, per server ----------------------------------------------------------------
_mem: dict[str, tuple[str, dict]] = {}
_building: set[str] = set()


def load(db, server: str) -> dict | None:
    d, at = db.identity_get(server, "directory")
    if d is None:
        return None
    hit = _mem.get(server)
    if hit and hit[0] == at:
        return hit[1]
    _mem[server] = (at, d)
    return d


def overrides(db, server: str) -> dict:
    d, _ = db.identity_get(server, "overrides")
    return d or {}


async def refresh(settings, db, server) -> dict:
    """Build and store the directory of `server` with its own connection; one at a time per server."""
    from glogarch.security.ai_analysis import server_ctx
    if server.name in _building:
        return {"skipped": "already building"}
    _building.add(server.name)
    try:
        d = await build(server_ctx(settings, db, server), overrides(db, server.name))
        db.identity_set(server.name, "directory", d)
        _mem.pop(server.name, None)
        log.info("Identity directory built", server=server.name, fields=len(d["fields"]),
                 links=len(d["links"]), seconds=d["seconds"], errors=len(d["errors"]))
        return {"fields": len(d["fields"]), "links": len(d["links"]), "seconds": d["seconds"], "errors": d["errors"]}
    finally:
        _building.discard(server.name)


_tasks: set = set()


_tried: dict[str, float] = {}
RETRY_SEC = 900          # a failed or unfinished build is not started again within 15 minutes


def refresh_soon(settings, db, server) -> None:
    """Start a background build when none runs (called from the chat: the chat never waits for it).
    Only while AI chat is on, and at most once per RETRY_SEC per server."""
    if server.name in _building or not getattr(getattr(settings, "ai", None), "enabled", False):
        return
    now = time.monotonic()
    if now - _tried.get(server.name, -RETRY_SEC) < RETRY_SEC:
        return
    _tried[server.name] = now
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    t = loop.create_task(_refresh_logged(settings, db, server))
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)


async def _refresh_logged(settings, db, server):
    try:
        await refresh(settings, db, server)
    except Exception as e:
        log.warning("Identity directory not built", server=server.name, error=str(e)[:200])


def stale(d: dict | None, hours: float = 24) -> bool:
    if not d:
        return True
    try:
        at = datetime.fromisoformat(str(d.get("built_at", "")).rstrip("Z"))
    except ValueError:
        return True
    return (datetime.utcnow() - at).total_seconds() > hours * 3600
