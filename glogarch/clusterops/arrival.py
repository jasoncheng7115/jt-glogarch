# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Why a log that was sent does not show up in Search.

A watch takes the counters of the Graylog inputs, waits for the sender to send, reads the counters
again and says how far the log came: input not running, nothing arrived, arrived but not readable as
this input's format, refused by the index, dropped by a pipeline rule, or stored with a time Search
does not cover. Everything here is read-only and uses the server connection's account.

Measured on Graylog 7.2.3 (one node):
* `POST /api/system/inputs` answers 201 even when the port is taken; the state FAILED and its
  `detailed_message` are only in `inputstates`. A stopped input has no state at all.
* An undecodable message raises the codec's `failures` meter and is NOT in the indexer failures. Its
  text is nowhere in the API: only a listener (`testport.py`) can show it.
* A counter that never counted does not exist: missing = 0.
* A message stored with a time in the future is missed by every relative range, "all time" too; an
  absolute range whose end is in the future finds it.
* `gl2_receive_timestamp` needs the quoted space form; the ISO form finds nothing, without an error.
"""
from __future__ import annotations

import asyncio
import ipaddress
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from glogarch.graylog.client import GraylogClient
from glogarch.ratelimit.limiter import RateLimiter
from glogarch.utils.errtext import exc_text
from glogarch.utils.logging import get_logger
from glogarch.utils.sanitize import sanitize

log = get_logger(__name__)
_H = {"X-Requested-By": "jt-glogarch"}
CODECS = ("org.graylog2.inputs.codecs.SyslogCodec", "org.graylog2.inputs.codecs.GelfCodec",
          "org.graylog2.inputs.codecs.RawCodec", "org.graylog2.inputs.codecs.JsonPathCodec",
          "org.graylog.plugins.cef.codec.CEFCodec", "org.graylog.plugins.netflow.codecs.NetFlowCodec",
          "org.graylog.plugins.beats.BeatsCodec", "org.graylog.plugins.beats.Beats2Codec")
FILTERED = "org.graylog2.shared.buffers.processors.ProcessBufferProcessor.filteredOutMessages"
RULE = "org.graylog.plugins.pipelineprocessor.ast.Rule."
COUNTERS = ("bytes", "incoming", "empty", "connections", "undecodable", "refused")
ROLLING = ("undecodable_gauge", "refused")
FIELDS = ["timestamp", "gl2_receive_timestamp", "source", "gl2_remote_ip", "gl2_source_input", "message"]
WATCH_SEC = 300            # a watch is forgotten after this
SETTLE_SEC = 20            # received but not stored: only judged after this long
MAX_WATCHES = 20
BUSY_MESSAGES = 5          # more than this without a sender IP: they may be other devices' logs
MAX_INPUTS = 300           # inputs whose counters one watch reads
OFFSET_OK_SEC = 120
PAST_HOURS, FUTURE_HOURS = 15, 48     # every time zone error fits in here
WIDE_DAYS = 400
_watches: dict[str, dict] = {}


class Refused(ValueError):
    """Said to the user as it is (English, translated by the page)."""


def protocol(type_class: str) -> str:
    """'udp' / 'tcp' / 'http' / '' (an input that fetches instead of listening)."""
    t = str(type_class or "").rsplit(".", 1)[-1].lower()
    if "udp" in t:
        return "udp"
    if "http" in t:
        return "http"
    return "tcp" if "tcp" in t or "beats" in t else ""


def family(type_class: str) -> str:
    t = str(type_class or "").lower()
    return next((f for f in ("syslog", "gelf", "beats", "cef", "netflow", "raw") if f in t.rsplit(".", 1)[-1]), "other")


def clean_ip(text: str) -> str:
    """A sender address, '' when none was given; ValueError when it is not an address."""
    s = str(text or "").strip()
    return str(ipaddress.ip_address(s)) if s else ""


def inputs_view(inputs: list[dict], states: dict, nodes: dict) -> list[dict]:
    """One row per input: where it listens and how it runs on each node it belongs to."""
    by: dict[str, dict[str, dict]] = {}
    for node, items in (states or {}).items():
        for s in items or []:
            by.setdefault(str(s.get("id") or ""), {})[node] = s
    out = []
    for i in inputs:
        attrs = i.get("attributes") or {}
        where = list(nodes) if i.get("global") else [n for n in nodes if n == i.get("node")]
        run = []
        for n in where:
            s = by.get(i.get("id"), {}).get(n)
            run.append({"node": nodes[n], "state": str((s or {}).get("state") or "STOPPED").upper(),
                        "detail": sanitize(str((s or {}).get("detailed_message") or ""))[:300]})
        try:
            port = int(attrs.get("port"))
        except (TypeError, ValueError):
            port = None
        out.append({"id": str(i.get("id") or ""), "title": str(i.get("title") or ""), "type": str(i.get("type") or ""),
                    "family": family(i.get("type")), "protocol": protocol(i.get("type")), "port": port,
                    "bind": str(attrs.get("bind_address") or ""), "nodes": run,
                    "tls": bool(attrs.get("tls_enable")), "null_end": bool(attrs.get("use_null_delimiter", True)),
                    # unticked: a log whose time cannot be read is thrown away instead of stored with now
                    # (an input made through the API without this setting behaves as unticked)
                    "strict_date": family(i.get("type")) == "syslog" and not attrs.get("allow_override_date"),
                    "running": any(r["state"] == "RUNNING" for r in run)})
    return sorted(out, key=lambda x: x["title"].lower())


def metric_names(rows: list[dict], rule_ids: list[str]) -> dict[str, tuple[str, str]]:
    """metric name -> (input id or rule id or '', counter)."""
    names = {FILTERED: ("", "filtered")}
    for r in rows:
        i, base = r["id"], f"{r['type']}.{r['id']}."
        names[base + "read_bytes_total"] = (i, "bytes")
        names[base + "incomingMessages"] = (i, "incoming")
        names[base + "emptyMessages"] = (i, "empty")
        names[base + "total_connections"] = (i, "connections")
        if r["family"] == "other":        # no codec counter known: this one rises seconds late
            names[f"org.graylog2.inputs.{i}.failures.input"] = (i, "undecodable_gauge")
        names[f"org.graylog2.inputs.{i}.failures.indexing"] = (i, "refused")
        for c in CODECS:
            names[f"{c}.{i}.failures"] = (i, "undecodable")
    for r in rule_ids:
        names[f"{RULE}{r}.matched"] = (r, "matched")
    return names


def metric_value(m: dict) -> int:
    d = m.get("metric") or {}
    for v in ((d.get("rate") or {}).get("total") if isinstance(d.get("rate"), dict) else None, d.get("value"), d.get("count")):
        if isinstance(v, (int, float)):
            return int(v)
    return 0


def read_counters(answer: dict, names: dict) -> dict:
    """{(node, id, counter): value}. Kept per node: a node that restarts starts again at 0."""
    out: dict = {}
    for node, part in (answer or {}).items():
        for m in (part or {}).get("metrics") or []:
            hit = names.get(m.get("full_name"))
            if hit:
                k = (node, *hit)
                out[k] = out.get(k, 0) + metric_value(m)
    return out


def add_gains(gains: dict, prev: dict, now: dict) -> None:
    """Add what the rolling-window values rose by since the last read. Graylog counts these two over
    the last minutes only, so they also fall; a fall is old entries leaving, not a new count."""
    for k, v in now.items():
        if k[2] in ROLLING and v > prev.get(k, 0):
            gains[k[1:]] = gains.get(k[1:], 0) + v - prev.get(k, 0)


def deltas(before: dict, now: dict) -> dict:
    """{(id, counter): how much it rose}, all nodes together (the rolling ones: see `add_gains`)."""
    out: dict = {}
    for k, v in now.items():
        if k[2] in ROLLING:
            continue
        old = before.get(k, 0)
        out[k[1:]] = out.get(k[1:], 0) + (v - old if v >= old else v)
    return out


def counts_for(rise: dict, input_id: str) -> dict:
    c = {k: rise.get((input_id, k), 0) for k in COUNTERS}
    c["undecodable"] = max(c["undecodable"], rise.get((input_id, "undecodable_gauge"), 0))
    return c


def parse_time(v) -> datetime | None:
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(v / 1000, timezone.utc)
    try:
        d = datetime.fromisoformat(str(v).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def rows_of(answer: dict) -> list[dict]:
    """The messages of a `/api/search/messages` answer, newest received first."""
    cols = [str(c.get("field") or c.get("name") or "") for c in (answer or {}).get("schema") or []]
    if len(cols) != len(FIELDS) or set(cols) != set(FIELDS):
        cols = FIELDS                     # the columns come back in the order asked
    out = []
    for r in (answer or {}).get("datarows") or []:
        d = dict(zip(cols, r))
        ts, got = parse_time(d.get("timestamp")), parse_time(d.get("gl2_receive_timestamp"))
        if ts is None or got is None:
            continue
        out.append({"timestamp": ts, "received": got, "offset": int(round((ts - got).total_seconds())),
                    "source": str(d.get("source") or ""), "remote_ip": str(d.get("gl2_remote_ip") or ""),
                    "input": str(d.get("gl2_source_input") or ""), "message": str(d.get("message") or "")[:300]})
    return out


def offset_kind(sec: int) -> str:
    """ok / zone (a whole number of quarter hours, 14 h at most: a time zone error) / clock."""
    if abs(sec) <= OFFSET_OK_SEC:
        return "ok"
    near = round(sec / 900) * 900
    return "zone" if near and abs(near) <= 14 * 3600 and abs(sec - near) <= OFFSET_OK_SEC else "clock"


def judge(row: dict, c: dict, *, new: list[dict], focused: bool, waited: float, rules: list[dict],
          filtered: int, node_paused: bool, backlog: int, sender: str = "") -> dict:
    """How far the log came on one input: {"code", "params"}. `waited` = seconds since the first
    message was counted. Codes are translated by the page (`arr_v_<code>`)."""
    bad = [n for n in row["nodes"] if n["state"] != "RUNNING"]

    def out(code, **params):
        return {"code": code, "params": params}

    if new:
        off = new[0]["offset"]
        kind = offset_kind(off)
        if kind == "ok":
            return out("stored_ok")
        return out(("future_" if off > 0 else "past_") + kind, sec=abs(off))
    if not row["running"]:
        failed = next((n for n in bad if n["state"] in ("FAILED", "FAILING")), None)
        if failed:
            return out("failed", detail=failed["detail"], node=failed["node"])
        if any(n["state"] not in ("STOPPED", "TERMINATED") for n in bad):
            return out("starting")
        return out("stopped")
    if c["undecodable"]:
        return out("undecodable", n=c["undecodable"])
    if c["refused"]:
        return out("refused", n=c["refused"])
    if c["incoming"]:
        if not focused:
            return out("receiving", n=c["incoming"])
        if node_paused:
            return out("paused", n=c["incoming"])
        if rules:
            return out("dropped", rules=", ".join(r["title"] for r in rules))
        if waited < SETTLE_SEC:
            return out("processing", n=c["incoming"])
        if filtered:
            return out("dropped_unknown", n=filtered)
        if sender:
            return out("other_senders", n=c["incoming"], ip=sender)
        if backlog > 1000:
            return out("backlog", n=backlog)
        return out("not_found", n=c["incoming"])
    if c["bytes"] and row["protocol"] == "tcp":
        return out("tcp_incomplete", n=c["bytes"])
    if c["connections"]:
        return out("tcp_silent", n=c["connections"])
    if c["empty"]:
        return out("empty", n=c["empty"])
    return out("nothing")


def side_notes(verdict: dict, c: dict, sender: str, rules: list[dict], strict_date: bool = False) -> list[dict]:
    """What else happened on this input, so that one device's stored log does not hide another
    device's lost one. The counters do not know the sender; only a stored message does."""
    code, got = verdict["code"], c["incoming"]
    out = []
    if c["undecodable"] and strict_date:
        out.append({"code": "strict_date", "params": {}})
    if c["undecodable"] and code != "undecodable":
        out.append({"code": "undecodable", "params": {"n": c["undecodable"]}})
    if c["refused"] and code != "refused":
        out.append({"code": "refused", "params": {"n": c["refused"]}})
    if rules and code in ("stored_ok", "future_zone", "future_clock", "past_zone", "past_clock"):
        out.append({"code": "dropped", "params": {"rules": ", ".join(r["title"] for r in rules)}})
    if not sender and got > BUSY_MESSAGES:
        out.append({"code": "busy", "params": {"n": got}})
    elif sender and code in ("undecodable", "refused", "dropped", "tcp_incomplete", "tcp_silent"):
        out.append({"code": "any_sender", "params": {}})
    return out


FINAL = {"stored_ok", "future_zone", "future_clock", "past_zone", "past_clock", "failed", "stopped", "undecodable",
         "refused", "paused", "dropped", "dropped_unknown", "tcp_incomplete", "other_senders", "backlog", "not_found"}


def _iso(d: datetime) -> str:
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _space(d: datetime) -> str:
    return d.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S.000")


def base_query(input_id: str, sender: str) -> str:
    parts = ([f"gl2_source_input:{input_id}"] if input_id else []) + ([f'gl2_remote_ip:"{sender}"'] if sender else [])
    return " AND ".join(parts)


def search_body(q: str, received_from: datetime, now: datetime, wide: bool) -> dict:
    back = timedelta(days=WIDE_DAYS) if wide else timedelta(hours=PAST_HOURS)
    ahead = timedelta(days=WIDE_DAYS) if wide else timedelta(hours=FUTURE_HOURS)
    got = f'gl2_receive_timestamp:["{_space(received_from)}" TO "{_space(now + timedelta(days=1))}"]'
    return {"query": f"{q} AND {got}", "fields": FIELDS, "size": 5, "sort": "gl2_receive_timestamp",
            "sort_order": "Descending",
            "timerange": {"type": "absolute", "from": _iso(now - back), "to": _iso(now + ahead)}}


def graylog_link(web: str, q: str, msgs: list[dict]) -> str:
    """Graylog's own search page, over a range that covers these messages' stored times."""
    ts = [m["timestamp"] for m in msgs]
    return web + "/search?" + urlencode({"q": q, "rangetype": "absolute", "from": _iso(min(ts) - timedelta(minutes=5)),
                                         "to": _iso(max(ts) + timedelta(minutes=5))})


async def _read_inputs(c: GraylogClient) -> tuple[list[dict], dict]:
    cluster = await c.get("/api/cluster")
    nodes = {n: str((v or {}).get("hostname") or n[:8]) for n, v in cluster.items()}
    inputs = (await c.get("/api/system/inputs")).get("inputs") or []
    states = await c.get("/api/cluster/inputstates")
    paused = any((v or {}).get("is_processing") is False for v in cluster.values())
    return inputs_view(inputs, states, nodes), {"nodes": nodes, "paused": paused}


async def list_inputs(settings, server) -> list[dict]:
    async with GraylogClient(server, RateLimiter(settings.rate_limit)) as c:
        return (await _read_inputs(c))[0]


async def _counters(c: GraylogClient, names: dict) -> dict:
    return read_counters(await c.post_once("/api/cluster/metrics/multiple", json={"metrics": list(names)}, headers=_H), names)


async def _search(c: GraylogClient, w: dict, received_from: datetime, wide: bool = False) -> list[dict]:
    body = search_body(w["query"], received_from, datetime.now(timezone.utc), wide)
    return rows_of(await c.post_once("/api/search/messages", json=body, headers=_H))


async def _drop_rules(c: GraylogClient) -> list[dict]:
    """Pipeline rules that can drop a message; none when the account may not read rules."""
    try:
        rules = await c.get("/api/system/pipelines/rule")
    except Exception as e:
        log.info("Pipeline rules not readable", error=exc_text(e)[:200])
        return []
    return [{"id": str(r.get("id")), "title": str(r.get("title") or "")} for r in rules or []
            if "drop_message" in str(r.get("source") or "")]


async def start(settings, server, input_id: str, sender: str, owner: str = "") -> dict:
    """Take the counters now; `poll` compares with them. Raises `Refused`."""
    async with GraylogClient(server, RateLimiter(settings.rate_limit)) as c:
        rows, info = await _read_inputs(c)
        if input_id:
            rows = [r for r in rows if r["id"] == input_id]
            if not rows:
                raise Refused("This input no longer exists")
        rules = await _drop_rules(c)
        w = {"id": uuid.uuid4().hex, "server": server.name, "input_id": input_id, "sender": sender, "owner": owner,
             "rows": rows[:MAX_INPUTS], "left_out": max(0, len(rows) - MAX_INPUTS), "rules": rules, "info": info,
             "query": base_query(input_id, sender), "at": time.monotonic(), "wall": datetime.now(timezone.utc),
             "first_in": None, "newest": None, "recent": [], "last": None, "wide_at": 0.0, "lock": asyncio.Lock(), "found": []}
        w["names"] = metric_names(w["rows"], [r["id"] for r in rules])
        if w["query"]:
            w["recent"] = await _search(c, w, w["wall"] - timedelta(hours=1))
            w["newest"] = max((m["received"] for m in w["recent"]), default=None)
        w["before"] = w["prev"] = await _counters(c, w["names"])
        w["gains"] = {}
    now = time.monotonic()
    for k in [k for k, v in _watches.items() if now - v["at"] > WATCH_SEC]:
        _watches.pop(k, None)
    while len(_watches) >= MAX_WATCHES:
        _watches.pop(min(_watches, key=lambda k: _watches[k]["at"]))
    _watches[w["id"]] = w
    return view(w, {}, [], server)


def view(w: dict, rise: dict, new: list[dict], server) -> dict:
    """What the page shows for a watch."""
    from glogarch.web.routes.alerting import _web_url
    now = time.monotonic()
    rules = [r for r in w["rules"] if rise.get((r["id"], "matched"), 0)]
    waited = now - w["first_in"] if w["first_in"] else 0.0
    rows = []
    for r in w["rows"]:
        c = counts_for(rise, r["id"])
        v = judge(r, c, new=new if w["input_id"] else [m for m in new if m["input"] in (r["id"], r["title"])],
                  focused=bool(w["input_id"]), waited=waited, rules=rules, filtered=rise.get(("", "filtered"), 0),
                  node_paused=w["info"]["paused"], backlog=w.get("backlog", 0), sender=w["sender"])
        rows.append({**{k: r[k] for k in ("id", "title", "family", "protocol", "port", "bind", "nodes", "running")},
                     "counts": c, "verdict": v,
                     "notes": side_notes(v, c, w["sender"], rules, r["strict_date"]) if w["input_id"] else []})
    shown = new or w["recent"]
    q = w["query"]

    def msg(m):
        return {**m, "timestamp": _iso(m["timestamp"]), "received": _iso(m["received"]), "offset_kind": offset_kind(m["offset"])}
    code = rows[0]["verdict"]["code"] if w["input_id"] and rows else ""
    return {"id": w["id"], "server": w["server"], "input_id": w["input_id"], "sender": w["sender"],
            "elapsed": int(now - w["at"]), "rows": rows, "left_out": w["left_out"], "messages": [msg(m) for m in shown],
            "is_new": bool(new), "link": graylog_link(_web_url(server.url), q, shown) if shown and q else "",
            "done": code in FINAL or bool(not w["input_id"] and w["sender"] and new)}


async def poll(settings, server, w: dict) -> dict:
    if w["lock"].locked() and w["last"]:
        return w["last"]
    async with w["lock"]:
        async with GraylogClient(server, RateLimiter(settings.rate_limit)) as c:
            read = await _counters(c, w["names"])
            add_gains(w["gains"], w["prev"], read)
            w["prev"] = read
            rise = {**deltas(w["before"], read), **w["gains"]}
            now = time.monotonic()
            inc = sum(rise.get((r["id"], "incoming"), 0) for r in w["rows"])
            if inc and w["first_in"] is None:
                w["first_in"] = now
            if w["query"] and not w["found"] and inc:
                got = await _search(c, w, w["wall"] - timedelta(hours=1))
                w["found"] = [m for m in got if w["newest"] is None or m["received"] > w["newest"]]
                # stored, but dated outside the usual range (a clock years or weeks off)
                if not w["found"] and w["wide_at"] < 2 and now - w["first_in"] > 4 + 8 * w["wide_at"]:
                    w["wide_at"] += 1
                    got = await _search(c, w, w["newest"] or w["wall"] - timedelta(minutes=5), wide=True)
                    w["found"] = [m for m in got if w["newest"] is None or m["received"] > w["newest"]]
            if w["input_id"] and not w["found"] and (not inc or now - (w["first_in"] or now) > SETTLE_SEC / 2):
                w["rows"], w["info"] = await _refresh(c, w)
                if inc:
                    w["backlog"] = await _backlog(c, w["info"]["nodes"])
        w["last"] = view(w, rise, w["found"], server)
        return w["last"]


async def _refresh(c: GraylogClient, w: dict) -> tuple[list[dict], dict]:
    """The input may be started, stopped or fail while it is watched."""
    rows, info = await _read_inputs(c)
    return [r for r in rows if r["id"] == w["input_id"]] or w["rows"], info


async def _backlog(c: GraylogClient, nodes: dict) -> int:
    total = 0
    for n in nodes:
        try:
            total += int((await c.get(f"/api/cluster/{n}/journal")).get("uncommitted_journal_entries") or 0)
        except Exception as e:
            log.info("Journal not readable", node=nodes[n], error=exc_text(e)[:200])
    return total


def get_watch(watch_id: str, server: str) -> dict | None:
    w = _watches.get(str(watch_id or ""))
    return w if w and w["server"] == server and time.monotonic() - w["at"] <= WATCH_SEC else None
