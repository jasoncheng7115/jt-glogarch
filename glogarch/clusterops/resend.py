# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Refused messages into an index set of their own, `jt_failures`, so that they can be searched.

`set_up()` runs as the signed-in Graylog user: an index set copied from the default one, its one free
field pinned as string, and a stream that takes every message carrying `jt_failure_id` out of the
default stream. `send()` writes the copies to a GELF TCP input; `confirm()` searches for their ids.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import datetime, timezone

from glogarch.clusterops import capture as K
from glogarch.graylog.client import GraylogClient
from glogarch.ratelimit.limiter import RateLimiter

PREFIX = K.FAIL_PREFIX
TITLE = "jt_failures"
_COPY = ("shards", "replicas", "rotation_strategy_class", "rotation_strategy", "retention_strategy_class", "retention_strategy",
         "index_analyzer", "index_optimization_max_num_segments", "index_optimization_disabled", "field_type_refresh_interval",
         "use_legacy_rotation", "data_tiering")
_HOST = re.compile(r"^[A-Za-z0-9_.:\-]{1,253}$")
CONFIRM_SEC = 900          # a copy not searchable by then may be sent once more
CONFIRM_EVERY = 10
_confirmed_at: dict[str, float] = {}
_locks: dict[str, asyncio.Lock] = {}


def gelf_inputs(rows: list[dict]) -> list[dict]:
    return [{"id": r["id"], "title": r["title"], "port": r["port"], "null_end": r["null_end"]} for r in rows
            if r["family"] == "gelf" and r["protocol"] == "tcp" and r["running"] and r["port"] and not r["tls"]]


def clean_target(host, port) -> tuple[str, int]:
    host, port = str(host or "").strip(), int(port)
    if not _HOST.match(host) or not 0 < port < 65536 or port in K.NEVER_PORTS:
        raise ValueError("The address or the port is not valid")
    return host, port


async def _open(host: str, port: int):
    try:
        return await asyncio.wait_for(asyncio.open_connection(host, port), 8)
    except (OSError, asyncio.TimeoutError) as e:
        raise ValueError(f"No connection to the GELF TCP input at {host}:{port}") from e


async def set_up(c, host: str, port: int, null_end: bool) -> dict:
    """`c` = AlertingClient of the signed-in user. Safe to run again: what exists is used."""
    _r, w = await _open(host, port)
    w.close()
    sets = (await c._req("GET", "/system/indices/index_sets", params={"skip": 0, "limit": 500})).get("index_sets") or []
    mine, made = next((s for s in sets if s.get("index_prefix") == PREFIX), None), []
    if mine is None:
        base = next((s for s in sets if s.get("default")), None)
        if base is None:
            raise ValueError("Graylog has no default index set to copy the settings from")
        body = {k: base[k] for k in _COPY if k in base}
        body.update(title=TITLE, index_prefix=PREFIX, writable=True, creation_date=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    description="Messages OpenSearch refused, sent again by jt-glogarch")
        mine = await c._req("POST", "/system/indices/index_sets", json=body)
        made.append("index_set")
    sid = str(mine["id"])
    await c._req("PUT", "/system/indices/mappings", json={"rotate": False, "field": "jt_failure_value", "index_sets": [sid], "type": "string"})
    streams = (await c._req("GET", "/streams")).get("streams") or []
    st = next((s for s in streams if s.get("index_set_id") == sid and s.get("title") == TITLE), None)
    if st is None:
        body = {"title": TITLE, "description": "Messages OpenSearch refused, sent again by jt-glogarch", "matching_type": "AND",
                "rules": [{"field": "jt_failure_id", "type": 5, "value": "", "inverted": False, "description": ""}],
                "remove_matches_from_default_stream": True, "index_set_id": sid}
        try:
            r = await c._req("POST", "/streams", json={"entity": body, "share_request": None})     # Graylog 7
        except RuntimeError as e:
            if "HTTP 400" not in str(e):
                raise
            r = await c._req("POST", "/streams", json=body)                                        # Graylog 6
        stream_id = str(r.get("stream_id") or r.get("id") or "")
        made.append("stream")
    else:
        stream_id = str(st["id"])
    if st is None or st.get("disabled"):
        await c._req("POST", f"/streams/{stream_id}/resume")
    return {"host": host, "port": port, "null_end": bool(null_end), "index_set_id": sid, "stream_id": stream_id,
            "at": time.time(), "made": made}


async def send(db, server: str, ids: list[int]) -> int:
    """Each stored message once: what arrived, or was sent minutes ago, is skipped. ValueError when the
    input cannot be reached."""
    cfg, _ = db.ops_get(server, "resend")
    if not cfg:
        raise ValueError("Sending again is not set up yet")
    async with _locks.setdefault(server, asyncio.Lock()):
        rows = [r for r in db.ops_caught_get(server, ids) if not r["confirmed"] and time.time() - r["sent_at"] > CONFIRM_SEC]
        if not rows:
            return 0
        _r, w = await _open(cfg["host"], int(cfg["port"]))
        try:
            end, done = b"\0" if cfg.get("null_end", True) else b"\n", []
            for r in rows:
                w.write(json.dumps(K.gelf_copy(r), ensure_ascii=False).encode("utf-8", "replace") + end)
                await asyncio.wait_for(w.drain(), 15)
                done.append(r["id"])
        except (OSError, asyncio.TimeoutError) as e:
            raise ValueError("The connection to the GELF TCP input broke while sending") from e
        finally:
            db.ops_caught_mark(server, done, sent_at=time.time())
            w.close()
        return len(done)


async def confirm(settings, db, server) -> int:
    """Mark the sent messages that are searchable now. Returns how many were newly found."""
    cfg, _ = db.ops_get(server.name, "resend")
    rows = db.ops_caught_unconfirmed(server.name, time.time() - CONFIRM_SEC)
    if not cfg or not rows or time.time() - _confirmed_at.get(server.name, 0.0) < CONFIRM_EVERY:
        return 0
    _confirmed_at[server.name] = time.time()
    async with GraylogClient(server, RateLimiter(settings.rate_limit)) as c:
        d = await c.post_once("/api/search/messages", headers={"X-Requested-By": "jt-glogarch", "Accept": "application/json"}, json={
            "query": "jt_failure_id:(" + " OR ".join(f'"{K.copy_id(r)}"' for r in rows) + ")", "streams": [cfg["stream_id"]],
            "timerange": {"type": "relative", "range": 30 * 86400}, "fields": ["jt_failure_id"], "size": len(rows)})
    found = {str(v) for row in d.get("datarows") or [] for v in row}
    got = [r["id"] for r in rows if K.copy_id(r) in found]
    db.ops_caught_mark(server.name, got, confirmed=True)
    return len(got)
