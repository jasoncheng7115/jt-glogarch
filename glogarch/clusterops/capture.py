# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""The text and the sender of messages OpenSearch refused, found by the packet-capture agent.

Graylog Open keeps neither. The agent (`jt_ops_agent.py`, one per Graylog host) keeps the last minutes
of what reached the input ports in memory and calls `turn()` every few seconds. While an agent is
connected, new indexer failures are read every LOOK_SEC instead of hourly (one count request), and each
refused field and value becomes a question every agent of that server is asked once. Only the packets
that match come back; they are stored here, admin only, for `capture_days` days.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import hmac
import json
import re
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone

from glogarch.clusterops import arrival as A, failures as F
from glogarch.clusterops.collector import _iso, _parse_ts
from glogarch.clusterops.jt_ops_agent import NEVER_PORTS
from glogarch.graylog.client import GraylogClient
from glogarch.ratelimit.limiter import RateLimiter
from glogarch.utils.errtext import exc_text
from glogarch.utils.logging import get_logger
from glogarch.utils.sanitize import sanitize

log = get_logger(__name__)
LOOK_SEC = 20              # how often new failures are looked for while an agent is connected
WAIT_SEC = 10              # an agent's pause between two turns
PORTS_SEC = 300            # how long the list of input ports is used
SETTLE_SEC = 1.0
ASK_SEC = 900              # a question nobody answered is dropped
PAGE = 200
PAGES = 5                  # failure pages read per look
ASKS_PER_FIELD = 10        # distinct values of one field asked per look
ASKS_MAX = 50
KEEP_ROWS = 5000           # stored messages per server
DAY_ROWS = 1000            # stored messages per server and day
DAY_BYTES = 10 * 1024 * 1024
PRUNE_SEC = 3600
RETRY_SEC = 3600           # a message that could not be sent again is tried this long
ONLINE_SEC = 60
MAX_RAW = 64 * 1024
CODE_SEC = 1800            # an install command works this long, once
MAX_BODY = 16 * 1024 * 1024 # one call of an agent
FAIL_PREFIX = "jt_failures"

_state: dict[str, dict] = {}         # server -> {ports, ports_at, look_at, busy, asks}
_codes: dict[str, dict] = {}         # one-time install codes
_tasks: set = set()


def _st(server: str) -> dict:
    return _state.setdefault(server, {"ports": [], "blind": [], "ports_at": 0.0, "look_at": 0.0, "busy": False, "asks": {},
                                      "error": "", "prune_at": 0.0, "resend_failed": 0.0, "resend_error": ""})


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_code(server: str, user: str, **more) -> str:
    now = time.time()
    for k in [k for k, v in _codes.items() if v["until"] < now]:
        del _codes[k]
    code = secrets.token_urlsafe(24)
    _codes[code] = {"server": server, "user": user, "until": now + CODE_SEC, **more}
    return code


def code_info(code: str) -> dict | None:
    c = _codes.get(str(code or ""))
    return c if c and c["until"] >= time.time() else None


def use_code(db, code: str, host: str) -> dict | None:
    """Trade a one-time code for an agent's own token. A host that installs again replaces its old one."""
    c = code_info(code)
    if c is None:
        return None
    del _codes[code]
    token = secrets.token_urlsafe(32)
    host = re.sub(r"[^A-Za-z0-9_.\-]", "", str(host or ""))[:100] or "unknown"
    db.ops_agent_add(c["server"], host, token_hash(token), c["user"])
    return {"token": token, "server": c["server"], "host": host, "user": c["user"]}


def agent_for(db, header: str) -> dict | None:
    scheme, _, token = str(header or "").partition(" ")
    if scheme.lower() != "bearer" or not 20 <= len(token) <= 100:
        return None
    h = token_hash(token)
    a = db.ops_agent_by_hash(h)
    return a if a and hmac.compare_digest(a["token_hash"], h) else None


def ports_of(rows: list[dict]) -> tuple[list[int], list[dict]]:
    """(ports to watch, inputs whose traffic cannot be read) from `arrival.list_inputs`."""
    ports, blind = set(), []
    for r in rows:
        if not r.get("port") or not r.get("protocol") or not r.get("running"):
            continue
        # an HTTP input's requests carry headers and may be compressed: only its text would be found
        why = "never" if r["port"] in NEVER_PORTS else "tls" if r.get("tls") else "beats" if r["family"] == "beats" else ""
        if why:
            blind.append({"title": r["title"], "port": r["port"], "why": why})
        else:
            ports.add(r["port"])
    return sorted(ports - {b["port"] for b in blind})[:100], blind


def group_asks(items: list[dict]) -> list[dict]:
    """Failure records -> one question per field, type and value (newest first, bounded)."""
    groups: dict[tuple, dict] = {}
    for it in items:
        ts = _parse_ts(it.get("timestamp"))
        idx = str(it.get("index") or "")
        if ts is None or idx.startswith(FAIL_PREFIX + "_"):       # never chase our own copies
            continue
        p = F.parse(it.get("message"))
        if p["kind"] != F.FIELD_TYPE or not p["field"] or not str(p["value"]).strip():
            continue
        k, t = (p["field"], p["type"], p["value"]), ts.timestamp()
        g = groups.get(k)
        if g is None:
            groups[k] = {"field": k[0], "ftype": k[1], "value": k[2], "index": idx, "first": t, "last": t, "n": 1}
        else:
            g["first"], g["last"], g["n"] = min(g["first"], t), max(g["last"], t), g["n"] + 1
    out, per = [], {}
    for g in sorted(groups.values(), key=lambda g: -g["last"]):
        per[g["field"]] = per.get(g["field"], 0) + 1
        if per[g["field"]] <= ASKS_PER_FIELD:
            out.append(g)
    return out[:ASKS_MAX]


async def look(settings, db, server) -> None:
    """New failures of one server -> questions. Called at most every LOOK_SEC, never twice at once."""
    st = _st(server.name)
    if st["busy"] or time.time() - st["look_at"] < LOOK_SEC:
        return
    st["busy"] = True
    try:
        async with GraylogClient(server, RateLimiter(settings.rate_limit)) as client:
            if time.time() - st["ports_at"] > PORTS_SEC:
                st["ports"], st["blind"] = ports_of(await A.list_inputs(settings, server))
                st["ports_at"] = time.time()
            cur, _ = db.ops_get(server.name, "capture_cursor")
            floor = datetime.now(timezone.utc) - timedelta(seconds=ASK_SEC)
            since = _parse_ts((cur or {}).get("ts")) if (cur or {}).get("ts") else None
            since = max(since, floor) if since else floor
            probe = _iso(since + timedelta(milliseconds=1))
            cnt = await client.get("/api/system/indexer/failures/count", params={"since": probe})
            if int((cnt or {}).get("count") or 0) > 0:
                items: list[dict] = []
                for page in range(PAGES):
                    d = await client.get("/api/system/indexer/failures", params={"limit": PAGE, "offset": page * PAGE})
                    rows = (d or {}).get("failures") or []
                    new = [r for r in rows if (_parse_ts(r.get("timestamp")) or since) > since]
                    items += new
                    if len(new) < PAGE:
                        break
                if items:
                    db.ops_set(server.name, "capture_cursor", {"ts": _iso(max(_parse_ts(r["timestamp"]) for r in items))})
                    for g in group_asks(items):
                        st["asks"][uuid.uuid4().hex[:16]] = {**g, "made": time.time(), "asked": set()}
            st["error"] = ""
    except Exception as e:
        st["error"] = sanitize(exc_text(e))[:200]
        log.warning("Reading indexer failures for the capture agents failed", server=server.name, error=exc_text(e))
    finally:
        st["look_at"], st["busy"] = time.time(), False


def clean_status(s) -> dict:
    s = s if isinstance(s, dict) else {}
    out = {k: int(s.get(k) or 0) for k in ("version", "seen", "lost", "bytes") if isinstance(s.get(k) or 0, (int, float))}
    out["span"] = float(s["span"]) if isinstance(s.get("span"), (int, float)) else 0.0
    out["ports"] = [int(p) for p in (s.get("ports") or [])[:100] if isinstance(p, int)]
    out["python"], out["error"] = str(s.get("python") or "")[:10], sanitize(str(s.get("error") or ""))[:200]
    return out


def store(db, settings, agent: dict, answers: list) -> list[dict]:
    """Keep what an agent found. Returns the rows that are new."""
    st, new = _st(agent["server"]), []
    rows, used = db.ops_caught_today(agent["server"])
    for a in answers[:ASKS_MAX] if isinstance(answers, list) else []:
        ask = st["asks"].get(str((a or {}).get("id") or "")) if isinstance(a, dict) else None
        if ask is None or agent["id"] not in ask["asked"]:
            continue
        ask.setdefault("answers", {})[agent["id"]] = {"total": a.get("total"), "covered": bool(a.get("covered"))}
        for f in (a.get("found") or [])[:20]:
            if rows + len(new) >= DAY_ROWS or used >= DAY_BYTES:
                log.warning("Refused messages not stored: the daily limit is reached", server=agent["server"], limit=DAY_ROWS)
                return new
            try:
                raw = base64.b64decode(f["raw"], validate=True)[:MAX_RAW]
                if not 0 < float(f["ts"]) < time.time() + 86400:
                    raise ValueError("time")
                row = {"server": agent["server"], "host": agent["host"], "ts": float(f["ts"]), "src": A.clean_ip(f["src"]),
                       "port": int(f["port"]), "proto": "tcp" if f.get("proto") == "tcp" else "udp", "field": ask["field"],
                       "ftype": ask["ftype"], "value": ask["value"][:300], "index_name": ask["index"], "failed_at": ask["last"],
                       "named": bool(f.get("named")), "total": int(a.get("total") or 1), "refused": ask["n"],
                       "bytes": int(f.get("bytes") or len(raw)), "raw": raw}
            except (KeyError, TypeError, ValueError, binascii.Error):
                log.warning("An answer of a capture agent could not be read", server=agent["server"], host=agent["host"])
                continue
            rid = db.ops_caught_add(row)
            if rid:
                used += len(raw)
                new.append({**row, "id": rid})
    return new


def audit(db, action: str, detail: str, ip: str = "") -> None:
    """An audit entry for what happens without a signed-in user. Its failure never undoes the work."""
    try:
        db.audit(action, detail, "", ip)
    except Exception as e:
        log.warning("Audit record could not be written - this operation is NOT in the audit log", action=action, error=exc_text(e))


def turn(settings, db, agent: dict, body: dict, ip: str = "") -> dict:
    """One call of an agent: its answers are stored, the open questions go back. Graylog is read, and
    messages are sent again, in the background (`work`): an agent never waits for that.
    `ip` = the caller's address, for the audit log."""
    server = next((s for s in settings.servers if s.name == agent["server"]), None)
    db.ops_agent_seen(agent["id"], clean_status(body.get("status")))
    if server is None:
        return {"ports": [], "fields": [], "asks": [], "wait": 60}
    new = store(db, settings, agent, body.get("answers") or [])
    if new:        # a turn that only says "still here" changes nothing and is not recorded
        audit(db, "ops_messages_caught", f"server={server.name} host={agent['host']} count={len(new)} "
              f"fields={','.join(sorted({r['field'] for r in new}))[:200]}", ip)
    st, now = _st(server.name), time.time()
    first = not st["ports_at"]
    t = asyncio.get_running_loop().create_task(work(settings, db, server, new))
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)
    for k in [k for k, v in st["asks"].items() if now - v["made"] > ASK_SEC]:
        del st["asks"][k]
    if now - st["prune_at"] > PRUNE_SEC:
        st["prune_at"] = now
        db.ops_caught_prune(server.name, settings.ops.capture_days, KEEP_ROWS)
    asks = []
    for k, v in st["asks"].items():
        if agent["id"] not in v["asked"] and len(asks) < ASKS_MAX:
            v["asked"].add(agent["id"])
            asks.append({"id": k, "field": v["field"], "value": v["value"], "first": v["first"], "last": v["last"], "n": v["n"]})
    day = (datetime.now().astimezone() - timedelta(days=7)).strftime("%Y-%m-%d")
    fields = list(dict.fromkeys(g["field"] for g in reversed(db.ops_failures_since(server.name, day))
                                if g["kind"] == F.FIELD_TYPE and g["field"]))[:20]
    ports = sorted(set(st["ports"]) | {int(p) for p in settings.ops.capture_ports if int(p) not in NEVER_PORTS})
    # None right after a start, before the inputs were read: the agent goes on with the ports it has
    return {"ports": None if first else ports, "fields": fields, "asks": asks, "wait": 3 if first else WAIT_SEC}


async def work(settings, db, server, new: list[dict]) -> None:
    """What one turn starts: look for new failures, tell people, send again, see what arrived."""
    from glogarch.clusterops import resend
    st = _st(server.name)
    if new and settings.ops.notify:
        try:
            rows = fresh_senders(db, server.name, new)
            if rows:
                from glogarch.notify.sender import notify_ops_caught
                await notify_ops_caught(server.name, rows)
        except Exception as e:
            log.warning("Notification of a refused message failed", server=server.name, error=exc_text(e))
    await look(settings, db, server)
    try:
        if settings.ops.resend_auto and db.ops_get(server.name, "resend")[0] and time.time() - st["resend_failed"] > 60:
            ids = db.ops_caught_unsent(server.name, time.time() - RETRY_SEC)
            if ids:
                n = await resend.send(db, server.name, ids)
                st["resend_error"] = ""
                log.info("Refused messages sent again", server=server.name, count=n)
                if n:
                    audit(db, "ops_messages_sent_again", f"server={server.name} count={n} trigger=auto")
    except Exception as e:
        st["resend_failed"], st["resend_error"] = time.time(), sanitize(exc_text(e))[:200]
        log.warning("Sending refused messages again failed", server=server.name, error=exc_text(e))
    try:
        await resend.confirm(settings, db, server)
    except Exception as e:
        log.info("Messages sent again could not be looked up", server=server.name, error=exc_text(e)[:200])


def not_found(server: str) -> list[dict]:
    """Values asked in the last minutes that no agent held (with whether its memory reached back far enough)."""
    out = []
    for v in _st(server)["asks"].values():
        a = list((v.get("answers") or {}).values())
        if a and not any(x["total"] for x in a):
            out.append({"field": v["field"], "value": v["value"][:300], "at": v["last"], "covered": any(x["covered"] for x in a)})
    return sorted(out, key=lambda r: -r["at"])[:20]


def fresh_senders(db, server: str, rows: list[dict]) -> list[dict]:
    """One row per field and sender address not notified before (and remember them)."""
    seen, _ = db.ops_get(server, "capture_notified")
    seen, out = list(seen or []), []
    for r in rows:
        k = f"{r['field']}|{r['src']}"
        if r["named"] and k not in seen:
            seen.append(k)
            out.append(r)
    if out:
        db.ops_set(server, "capture_notified", seen[-2000:])
    return out


def text_of(raw: bytes) -> str:
    """A stored message as text; bytes that are not UTF-8 are shown as \\xNN."""
    return raw.decode("utf-8", "backslashreplace").replace("\x00", "")


def copy_id(row: dict) -> str:
    """The row number alone would meet older copies again after the database was made anew."""
    return f"c{row['id']}-{int(row['stored_at'])}"


def gelf_copy(row: dict) -> dict:
    """The message sent into the `jt_failures` index set. Always the same few fields, all but one of
    them ours: whatever the original holds, this copy cannot be refused for a field's type."""
    text = text_of(row["raw"])
    host, short = "", text
    try:
        d = json.loads(text)
        if isinstance(d, dict):
            host = str(d.get("host") or d.get("source") or "")
            short = str(d.get("short_message") or d.get("message") or text)
    except ValueError:
        host = ""                    # not JSON: the text itself is the message
    out = {"version": "1.1", "host": host[:200] or row["src"], "short_message": short[:32000] or "-", "timestamp": round(row["ts"], 3),
           "_jt_failure_id": copy_id(row), "_jt_failure_field": row["field"], "_jt_failure_value": row["value"],
           "_jt_failure_type": row["ftype"], "_jt_failure_index": row["index_name"], "_jt_failure_ip": row["src"],
           "_jt_failure_port": str(row["port"])}
    if short != text:
        out["full_message"] = text
    return out
