#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""A conversation saved to an investigation case keeps the matching log messages -
against a REAL Graylog (throwaway stack only).

    bash scripts/datanode-stack/up.sh          # prints GL_URL / GL_PASS / GELF_PORT
    GL_URL=... GL_PASS=... GELF_PORT=... PYTHONPATH=<repo> python3 scripts/e2e-case-evidence-test.py
    bash scripts/datanode-stack/down.sh

Seeds 300 messages (100 failures) over GELF, signs in to Graylog through jt-glogarch's own
sign-in (the user's session, like the AI chat page), stores a conversation whose answer ran two
queries, saves it with 「轉存調查」 and waits for the evidence: each query's .json.gz must hold
exactly Graylog's count, no duplicates, only seeded messages, sha256 as recorded, a manifest
listing both; a second save with a lower per-query cap keeps exactly the cap and says so.
NEVER against production: it writes messages. Prints RESULT: ALL PASS.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import socket
import sys
import tempfile
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

GL = os.environ.get("GL_URL", "http://127.0.0.1:19000").rstrip("/")
USER = os.environ.get("GL_USER", "admin")
PW = os.environ.get("GL_PASS", "")
GELF_PORT = int(os.environ.get("GELF_PORT", "32212"))
HDR = {"X-Requested-By": "jt-e2e", "Accept": "application/json"}
FAIL: list[str] = []


def check(ok, what):
    print(("PASS " if ok else "FAIL ") + what, flush=True)
    if not ok:
        FAIL.append(what)


def gl(method, path, **kw):
    r = httpx.request(method, GL + path, auth=(USER, PW), headers=HDR, timeout=30, **kw)
    r.raise_for_status()
    return r.json() if r.content else {}


def seed(tag: str, n: int = 300) -> None:
    if not any(i["type"].endswith("GELFTCPInput") for i in gl("GET", "/api/system/inputs").get("inputs", [])):
        gl("POST", "/api/system/inputs", json={"title": "e2e gelf", "type": "org.graylog2.inputs.gelf.tcp.GELFTCPInput",
                                               "global": True, "configuration": {"bind_address": "0.0.0.0", "port": 32202}})  # nosec B104 - GELF input inside the throwaway docker Graylog
        time.sleep(5)
    s = socket.create_connection(("127.0.0.1", GELF_PORT), timeout=10)
    now = time.time()
    for i in range(n):
        m = {"version": "1.1", "host": f"web{i % 3}", "short_message": f"e2e evidence {i}", "timestamp": now - 60 - i,
             "_e2e": tag, "_event_outcome": "failure" if i % 3 == 0 else "success", "_n": i}
        s.sendall(json.dumps(m).encode() + b"\0")
    s.close()


def count(q: str, rng: dict) -> int:
    r = httpx.get(GL + "/api/search/universal/absolute", auth=(USER, PW), headers=HDR, timeout=30,
                  params={"query": q, "from": rng["from"], "to": rng["to"], "limit": 1})
    r.raise_for_status()
    return int(r.json().get("total_results", 0))


def main() -> int:
    if not PW:
        print("GL_PASS is required (throwaway stack only)")
        return 2
    tag = uuid.uuid4().hex[:10]
    seed(tag)
    now = datetime.now(timezone.utc)
    rng = {"from": (now - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
           "to": (now + timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S.000Z")}
    q_all, q_fail = f"e2e:{tag}", f"e2e:{tag} AND event_outcome:failure"
    for _ in range(40):
        if count(q_all, rng) >= 300:
            break
        time.sleep(3)
    n_all, n_fail = count(q_all, rng), count(q_fail, rng)
    check(n_all == 300 and n_fail == 100, f"seeded and indexed ({n_all}/300, {n_fail}/100)")

    tmp = Path(tempfile.mkdtemp(prefix="jt-e2e-evidence-"))
    os.environ["JT_CASE_EVIDENCE"] = str(tmp / "case-evidence")
    lpw = uuid.uuid4().hex
    cfg = tmp / "config.yaml"
    cfg.write_text(f"servers:\n  - name: e2e\n    url: {GL}\n    username: {USER}\n    password: '{PW}'\n"
                   f"database_path: {tmp / 'e.db'}\n"
                   f"web:\n  localadmin_password_hash: '{hashlib.sha256(lpw.encode()).hexdigest()}'\n")
    from fastapi.testclient import TestClient
    from glogarch.core import config as C
    C.load_settings(str(cfg))
    from glogarch.security import case_evidence as CE
    from glogarch.web.app import create_app
    app = create_app()
    with TestClient(app, base_url="https://testserver") as client:
        page = client.get("/login")
        m = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
        client.post("/login", data={"username": "localadmin", "password": lpw, "csrf_token": m.group(1) if m else ""})
        r = client.post("/api/alerting/signin", json={"server": "e2e", "username": USER, "password": PW})
        check(r.status_code == 200, f"signed in to Graylog through jt-glogarch ({r.status_code})")
        db = app.state.db
        cid = db.ai_create_conversation("localadmin", "e2e", "e2e evidence")
        db.ai_add_message(cid, "user", "How many failures?")
        calls = [{"name": "count_messages", "ok": True, "args": {"query": q}, "query": q, "range": rng,
                  "count": n, "server": "e2e"} for q, n in ((q_fail, n_fail), (q_all, n_all))]
        db.ai_add_message(cid, "assistant", f"There were **{n_fail}** failures.\n\n```mermaid\ngraph LR\nA-->B\n```",
                          calls=calls)

        def save_and_wait():
            d = client.post(f"/api/ai/conversations/{cid}/to-case", json={"lang": "en"}).json()
            case_id = d["id"]
            for _ in range(120):
                arts = client.get(f"/api/security/cases/{case_id}").json()["artifacts"]
                if not any(a["state"] == "collecting" for a in arts):
                    return case_id, arts
                time.sleep(1)
            return case_id, arts

        case_id, arts = save_and_wait()
        kinds = [a["kind"] for a in arts]
        check(kinds.count("logs") == 2 and "manifest" in kinds and "conversation" in kinds and "mermaid" in kinds,
              f"items: {kinds}")
        logs = {a["meta"]["query"]: a for a in arts if a["kind"] == "logs"}
        for q, want in ((q_fail, n_fail), (q_all, n_all)):
            a = logs.get(q) or {}
            check(a.get("state") == "done", f"{q}: collected ({a.get('state')}, {a.get('meta', {}).get('error')})")
            r = client.get(f"/api/security/cases/{case_id}/artifacts/{a.get('id')}/download")
            rows = json.loads(gzip.decompress(r.content)) if r.status_code == 200 else []
            ids = {x.get("gl2_message_id") or x.get("_id") or x.get("id") for x in rows}
            check(len(rows) == want == a["meta"].get("fetched") == a["meta"].get("total"),
                  f"{q}: file holds Graylog's count ({len(rows)} rows, Graylog {want})")
            check(len(ids) == len(rows), f"{q}: no duplicate messages")
            check(all(str(x.get("e2e")) == tag for x in rows), f"{q}: only the query's messages")
            check(hashlib.sha256(r.content).hexdigest() == a.get("sha256"), f"{q}: sha256 as recorded")
        man = next(a for a in arts if a["kind"] == "manifest")
        mf = json.loads(client.get(f"/api/security/cases/{case_id}/artifacts/{man['id']}/download").content)
        check(sorted(f["fetched"] for f in mf["files"]) == sorted([n_fail, n_all]), "manifest lists both files")
        acts = [x for (a, x) in db.conn.execute("SELECT action, detail FROM audit_log").fetchall()
                if a == "security_case_evidence_downloaded"]
        check(len(acts) >= 3 and tag not in " ".join(acts), "downloads audited, no log text in the audit")

        CE.LOG_PER_QUERY = 120
        case2, arts2 = save_and_wait()
        a = next(x for x in arts2 if x["kind"] == "logs" and x["meta"]["query"] == q_all)
        rows = json.loads(gzip.decompress(client.get(f"/api/security/cases/{case2}/artifacts/{a['id']}/download").content))
        check(len(rows) == 120 and a["meta"]["truncated"] and a["meta"]["capped_by"] == "query"
              and a["meta"]["total"] == n_all, f"per-query cap kept exactly 120 of {n_all} and said so")
        d = Path(os.environ["JT_CASE_EVIDENCE"]) / f"case-{case_id}"
        check(oct(d.stat().st_mode & 0o777) == "0o700"
              and all(oct(p.stat().st_mode & 0o777) == "0o600" for p in d.iterdir()), "folder 0700, files 0600")
    print("RESULT: ALL PASS" if not FAIL else f"RESULT: {len(FAIL)} FAIL")
    return 0 if not FAIL else 1


if __name__ == "__main__":
    sys.exit(main())
