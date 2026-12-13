#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""The 1.40 AI fixes against a REAL Graylog (throwaway stack only): an account without the Admin role that
reads two overlapping streams one by one, and (with AI_URL) a real model's answer checked for its figures.

    bash scripts/datanode-stack/up.sh          # prints GL_URL / GL_PASS / GELF_PORT
    GL_URL=... GL_PASS=... GELF_PORT=... [AI_URL=http://host:8080/v1 AI_MODEL=... AI_KEY=...] \\
        PYTHONPATH=<repo> python3 scripts/e2e-ai-review-test.py

Seeds over GELF: 110 messages in stream A only, 10 in B only, 10 in both (A 120, B 20, 130 distinct; the
per-stream totals add up to 140). A Reader account with both streams shared then checks:
  1. count_messages = 130 (an aggregation covers the shared streams, each message once),
  2. sample_messages reads stream by stream and says total_matching 130, not 140,
  3. summarize_messages with 100 messages stops in the first stream: partial, never "all of them";
     with room for all 130 it says "all of them",
  4. with the stream limit lowered to 1, the result says partial and how many streams there were,
  5. with AI_URL, a real model answers "how many" for stream A and its figures are found in the results.
NEVER against production: it writes messages, streams and a user (the user and streams are deleted).
Prints RESULT: ALL PASS.
"""
from __future__ import annotations

import asyncio
import json
import os
import socket
import sys
import time
import uuid

import httpx

GL_URL = os.environ.get("GL_URL", "http://127.0.0.1:19000").rstrip("/")
GL_PASS = os.environ["GL_PASS"]
GELF_PORT = int(os.environ.get("GELF_PORT", "32212"))
AI_URL = os.environ.get("AI_URL", "")
TAG = "rv" + uuid.uuid4().hex[:8]
READER, READER_PW = f"jt-rv-{TAG}", "Rv-" + uuid.uuid4().hex
H = {"X-Requested-By": "jt-e2e", "Accept": "application/json"}
FAILS: list[str] = []


def check(name: str, ok: bool, detail="") -> None:
    print(("PASS " if ok else "FAIL ") + name + (f"  ({detail})" if detail else ""))
    if not ok:
        FAILS.append(name)


def gl(method: str, path: str, body=None, auth=("admin", GL_PASS)):
    r = httpx.request(method, GL_URL + path, json=body, auth=auth, headers=H, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(f"{method} {path}: HTTP {r.status_code} {r.text[:300]}")
    return r.json() if r.content else {}


def gelf_input() -> None:
    for i in gl("GET", "/api/system/inputs").get("inputs", []):
        if i.get("type", "").endswith("GELFTCPInput") and int(i.get("attributes", {}).get("port", 0)) == 32202:
            return
    gl("POST", "/api/system/inputs", {"title": "e2e gelf tcp", "type": "org.graylog2.inputs.gelf.tcp.GELFTCPInput",
                                       "global": True, "configuration": {"bind_address": "0.0.0.0", "port": 32202,  # nosec B104 - GELF input inside the throwaway docker Graylog
                                                                         "decompress_size_limit": 8388608}})
    time.sleep(5)


def seed() -> None:
    with socket.create_connection(("127.0.0.1", GELF_PORT), timeout=10) as s:
        def send(n, extra):
            for i in range(n):
                m = {"version": "1.1", "host": "rv-host", "short_message": f"{TAG} event {extra} {i}",
                     "_rv": TAG, **extra}
                s.sendall(json.dumps(m).encode() + b"\0")
        send(110, {"_sa": "1"})
        send(10, {"_sb": "1"})
        send(10, {"_sa": "1", "_sb": "1"})


def stream(title: str, field: str) -> str:
    isid = next(x["id"] for x in gl("GET", "/api/system/indices/index_sets")["index_sets"] if x.get("default"))
    body = {"title": title, "description": "jt e2e", "index_set_id": isid, "matching_type": "AND",
            "remove_matches_from_default_stream": False,
            "rules": [{"field": field, "type": 1, "value": "1", "inverted": False},
                      {"field": "rv", "type": 1, "value": TAG, "inverted": False}]}
    try:
        sid = gl("POST", "/api/streams", {"entity": body, "share_request": None})["stream_id"]
    except RuntimeError:
        sid = gl("POST", "/api/streams", body)["stream_id"]
    gl("POST", f"/api/streams/{sid}/resume")
    return sid


def main() -> int:
    sys.path.insert(0, os.environ.get("PYTHONPATH", "."))
    from glogarch.ai import graylog_tools as gt
    from glogarch.core.config import GraylogServerConfig, Settings
    gelf_input()
    sa, sb = stream(f"rv A {TAG}", "sa"), stream(f"rv B {TAG}", "sb")
    gl("POST", "/api/users", {"username": READER, "password": READER_PW, "email": f"{READER}@example.invalid",
                              "first_name": "rv", "last_name": "e2e", "roles": ["Reader"], "permissions": []})
    uid = gl("GET", f"/api/users/{READER}")["id"]
    for sid in (sa, sb):
        gl("POST", f"/api/authz/shares/entities/grn::::stream:{sid}",
           {"selected_grantee_capabilities": {f"grn::::user:{uid}": "view"}})
    time.sleep(3)
    seed()
    q = f"rv:{TAG}"
    for _ in range(40):          # until all 130 are searchable
        n = gl("POST", "/api/search/aggregate", {"query": q, "timerange": {"type": "relative", "from": 3600},
                                                 "group_by": [{"field": "source", "limit": 5}],
                                                 "metrics": [{"function": "count"}]}).get("datarows") or []
        if sum(int(r[-1]) for r in n) >= 130:
            break
        time.sleep(3)
    srv = GraylogServerConfig(name="e2e", url=GL_URL, auth_token="unused")   # nosec B106 - placeholder, the Reader signs in below
    st = Settings(servers=[srv], ai=dict(enabled=True, identity_expand=False))
    ctx = gt.Ctx(st, None, srv, (READER, READER_PW), username=READER)
    rng = {"range_from": "now-1h"}
    try:
        c = asyncio.run(gt._count({"query": q, **rng}, ctx))
        check("count_messages as the Reader = 130 distinct", c["count"] == 130 and c["exact"], c["count"])
        s = asyncio.run(gt._sample({"query": q, **rng, "limit": 5}, ctx))
        check("sample_messages reads stream by stream", s.get("streams_searched") == 2, s.get("streams_searched"))
        check("sample_messages total is 130 (not the per-stream 140)", s.get("total_matching") == 130,
              s.get("total_matching"))
        sm = asyncio.run(gt._summarize({"query": q, **rng, "max_messages": 100}, ctx))
        check("summary stopped by its quota is partial", sm.get("partial") is True and sm["covers"] != "all of them",
              f"{sm['covers']} / {sm.get('partial_note')}")
        sm = asyncio.run(gt._summarize({"query": q, **rng, "max_messages": 500}, ctx))
        check("summary that read every stream says all", sm["covers"] == "all of them" and sm["messages_read"] == 130
              and sm.get("total_matching") == 130, f"{sm['covers']} read {sm['messages_read']}")
        old = gt.STREAM_SCOPE_MAX
        gt.STREAM_SCOPE_MAX = 1
        try:
            s1 = asyncio.run(gt._sample({"query": q, **rng, "limit": 5}, ctx))
        finally:
            gt.STREAM_SCOPE_MAX = old
        check("a stream limit says partial", s1.get("partial") is True and s1.get("streams_total") == 2,
              s1.get("partial_note"))
        if AI_URL:
            from unittest.mock import AsyncMock
            from glogarch.ai import chat
            st2 = Settings(servers=[srv], ai=dict(enabled=True, identity_expand=False, llm_servers=[dict(
                name="e2e", url=AI_URL, model=os.environ.get("AI_MODEL", ""), api_key=os.environ.get("AI_KEY", ""))]))
            import tempfile
            from glogarch.core.database import ArchiveDB
            adb = ArchiveDB(os.path.join(tempfile.mkdtemp(prefix="jt-rv-"), "e2e.db"))
            actx = gt.Ctx(st2, adb, srv, ("admin", GL_PASS), username="admin")
            t0 = time.monotonic()
            res = asyncio.run(chat.run_chat(st2.ai.llm(), actx, [], f"How many messages have sa:1 AND rv:{TAG} in "
                                            "the last hour? Use count_messages.", "en", AsyncMock()))
            fig = (res.get("checks") or {}).get("figures")
            print(f"     model answer ({int(time.monotonic() - t0)} s): {res['answer']!r}")
            print("     calls:", json.dumps([{k: c.get(k) for k in ('name', 'args', 'count', 'rows', 'ok')} for c in res.get('calls') or []], ensure_ascii=False))
            # the count itself must be checked; other figures the model adds (its own sums of what it read
            # elsewhere) may be listed as not found: that is the warning doing its job, so it is only shown
            check("a real model's count is found in its results", "120" in res["answer"].replace(",", "")
                  and "120" not in ((fig or {}).get("figures") or []) and (fig or {}).get("kind") in (None, "unmatched"),
                  fig)
    finally:
        for sid in (sa, sb):
            try:
                gl("DELETE", f"/api/streams/{sid}")
            except RuntimeError as e:
                print("cleanup:", e)
        try:
            gl("DELETE", f"/api/users/id/{uid}")
        except RuntimeError as e:
            print("cleanup:", e)
    print("RESULT: ALL PASS" if not FAILS else f"RESULT: {len(FAILS)} FAILED: {FAILS}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
