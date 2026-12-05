# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Graphs drawn from Graylog data by jt-glogarch, not by the model (1.39): a process tree from
process-creation events. The model only decides to ask for one; every node is a message Graylog
returned, so nothing in the picture is made up.

Field names differ between collectors, so the known layouts are tried and the one with data in the
asked range is used (measured on log4 2026-12-02, 7 days: Sysmon EventID 1 40,777 with Image /
ParentImage / ProcessGuid / ParentProcessGuid / CommandLine; Windows 4688 36,097 with NewProcessName /
ParentProcessName / NewProcessId / ProcessId; both from two Windows hosts over GELF UDP)."""
from __future__ import annotations

import re
from dataclasses import dataclass

from glogarch.utils.logging import get_logger

log = get_logger(__name__)

MAX_EVENTS = 2000         # process-creation messages read for one tree
MAX_NODES = 150           # nodes drawn; the rest is summarised
CMD_CHARS = 300


@dataclass(frozen=True)
class Layout:
    name: str
    query: str            # the process-creation events of this layout
    image: str
    parent_image: str
    cmd: str
    user: str
    pid: str = ""
    ppid: str = ""
    guid: str = ""        # a unique process id (best: no PID reuse)
    parent_guid: str = ""
    parent_cmd: str = ""
    hashes: str = ""


# Graylog replaces dots in field names with underscores (Winlogbeat ECS: process.parent.executable)
LAYOUTS = (
    Layout("sysmon", "EventID:1 AND _exists_:ParentImage", "Image", "ParentImage", "CommandLine", "User",
           "ProcessId", "ParentProcessId", "ProcessGuid", "ParentProcessGuid", "ParentCommandLine", "Hashes"),
    Layout("wazuh_sysmon", "_exists_:data_win_eventdata_parentImage", "data_win_eventdata_image",
           "data_win_eventdata_parentImage", "data_win_eventdata_commandLine", "data_win_eventdata_user",
           "data_win_eventdata_processId", "data_win_eventdata_parentProcessId", "data_win_eventdata_processGuid",
           "data_win_eventdata_parentProcessGuid", "data_win_eventdata_parentCommandLine", "data_win_eventdata_hashes"),
    Layout("ecs", "_exists_:process_parent_executable", "process_executable", "process_parent_executable",
           "process_command_line", "user_name", "process_pid", "process_parent_pid", "process_entity_id",
           "process_parent_entity_id", "process_parent_command_line", "process_hash_sha256"),
    Layout("windows_4688", "EventID:4688 AND _exists_:NewProcessName", "NewProcessName", "ParentProcessName",
           "CommandLine", "SubjectUserName", "NewProcessId", "ProcessId"),
)

# Command lines worth a second look: each is a plain text match, shown as "matches: <reason>" (a hint
# for the reader, never a verdict). Kept to well-known attacker tooling and living-off-the-land use.
WATCH = (
    (re.compile(r"(?i)\s-(e|en|enc|enco|encodedcommand)\s+[A-Za-z0-9+/=]{16,}"), "encoded PowerShell"),
    (re.compile(r"(?i)\s-(nop|noprofile)\b.*\s-(w|windowstyle)\s+hidden"), "hidden PowerShell"),
    (re.compile(r"(?i)\b(invoke-mimikatz|sekurlsa|lsadump|dumpcreds|mimikatz)\b"), "credential dumping"),
    (re.compile(r"(?i)procdump.*lsass|comsvcs\.dll.*minidump"), "LSASS memory dump"),
    (re.compile(r"(?i)\bvssadmin(\.exe)?\s+delete\s+shadows|\bwmic\b.*shadowcopy\s+delete"), "shadow copies deleted"),
    (re.compile(r"(?i)\bwevtutil(\.exe)?\s+cl\b|clear-eventlog"), "event log cleared"),
    (re.compile(r"(?i)\bnet1?(\.exe)?\s+(user|localgroup|group)\b.*\s/add\b"), "account or group added"),
    (re.compile(r"(?i)\bcertutil(\.exe)?\b.*-urlcache"), "certutil download"),
    (re.compile(r"(?i)\b(mshta|regsvr32|rundll32)(\.exe)?\b.*(https?://|javascript:|scrobj)"), "script proxy execution"),
    (re.compile(r"(?i)\bwhoami(\.exe)?\b|\bnltest\b|\bnet1?(\.exe)?\s+(group|view)\b"), "discovery"),
    (re.compile(r"(?i)\bschtasks(\.exe)?\s+/create\b"), "scheduled task created"),
)


def watch_reasons(cmd: str) -> list[str]:
    return [why for rx, why in WATCH if rx.search(cmd or "")]


def base_name(path) -> str:
    p = str(path or "").strip().strip('"')
    return re.split(r"[\\/]", p)[-1] or p


def _q(v: str) -> str:
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def scope_query(layout: Layout, host: str = "", user: str = "", extra: str = "") -> str:
    parts = [f"({layout.query})"]
    if host:
        parts.append(f"source:{_q(host)}")
    if user:
        parts.append(f"{layout.user}:{_q(user)}")
    if extra:
        parts.append(f"({extra})")
    return " AND ".join(parts)


def build_tree(messages: list[dict], layout: Layout, focus: str = "") -> dict:
    """{nodes, edges, roots, total, truncated} from process-creation messages (oldest first).
    A process is joined to its parent by GUID when the layout has one, else by host + PID (the newest
    earlier process with that PID: Windows reuses PIDs). A parent that started before the range is
    drawn once from the child's ParentImage, marked `outside`. Identical siblings (same image and
    command line) are folded into one node with a count."""
    nodes: dict[str, dict] = {}
    by_pid: dict[tuple, str] = {}
    edges: list[list[str]] = []
    for m in messages:
        img = str(m.get(layout.image) or "")
        if not img:
            continue
        host = str(m.get("source") or "")
        nid = str(m.get(layout.guid) or "") if layout.guid else ""
        pid = str(m.get(layout.pid) or "") if layout.pid else ""
        nid = nid or f"{host}|{pid}|{m.get('timestamp')}"
        cmd = str(m.get(layout.cmd) or "")
        node = {"id": nid, "label": base_name(img), "image": img, "cmd": cmd[:CMD_CHARS], "user": str(m.get(layout.user) or ""),
                "host": host, "time": str(m.get("timestamp") or ""), "pid": pid, "message_id": str(m.get("_id") or ""),
                "flags": watch_reasons(cmd)}
        if layout.hashes and m.get(layout.hashes):
            node["hash"] = str(m.get(layout.hashes))[:200]
        nodes[nid] = node
        if pid:
            by_pid[(host, pid)] = nid
        # the parent
        pg = str(m.get(layout.parent_guid) or "") if layout.parent_guid else ""
        pp = str(m.get(layout.ppid) or "") if layout.ppid else ""
        parent = pg if pg and pg in nodes else (by_pid.get((host, pp)) if pp and not pg else None)
        if parent is None:
            pimg = str(m.get(layout.parent_image) or "")
            parent = pg or f"{host}|{pp}|parent:{pimg}"
            if parent not in nodes:
                nodes[parent] = {"id": parent, "label": base_name(pimg) or "?", "image": pimg,
                                 "cmd": str(m.get(layout.parent_cmd) or "")[:CMD_CHARS] if layout.parent_cmd else "",
                                 "user": "", "host": host, "time": "", "pid": pp, "outside": True,
                                 "flags": watch_reasons(str(m.get(layout.parent_cmd) or "")) if layout.parent_cmd else []}
        if parent != nid:
            edges.append([parent, nid])
    # fold identical siblings
    kids: dict[str, list[str]] = {}
    for a, b in edges:
        kids.setdefault(a, []).append(b)
    fold: dict[str, str] = {}
    for a, cs in kids.items():
        seen: dict[tuple, str] = {}
        for c in cs:
            n = nodes[c]
            k = (n["image"].lower(), n["cmd"], n["user"])
            if k in seen and not kids.get(c) and not n["flags"]:
                fold[c] = seen[k]
                nodes[seen[k]]["count"] = nodes[seen[k]].get("count", 1) + 1
            else:
                seen[k] = c
    edges = [[a, b] for a, b in edges if b not in fold and a not in fold]
    for c in fold:
        nodes.pop(c, None)
    keep = set(nodes)
    if focus:
        f = focus.lower()
        hit = {n for n, v in nodes.items() if f in v["image"].lower() or f in v["cmd"].lower()}
        up = {b: a for a, b in edges}
        down: dict[str, list[str]] = {}
        for a, b in edges:
            down.setdefault(a, []).append(b)
        keep = set()
        for h in hit:
            x = h
            while x is not None and x not in keep:      # every ancestor
                keep.add(x)
                x = up.get(x)
            stack = [h]
            while stack:                                 # every descendant
                y = stack.pop()
                keep.add(y)
                stack += down.get(y, [])
    total = len(keep)
    if len(keep) > MAX_NODES:
        # flagged processes and their ancestors first, then the oldest
        up = {b: a for a, b in edges}
        pri = []
        for n in sorted(keep, key=lambda n: (not nodes[n]["flags"], nodes[n]["time"])):
            x = n
            while x is not None and x not in pri:
                pri.append(x)
                x = up.get(x)
            if len(pri) >= MAX_NODES:
                break
        keep = set(pri[:MAX_NODES])
    out_nodes = [nodes[n] for n in nodes if n in keep]
    out_edges = [[a, b] for a, b in edges if a in keep and b in keep]
    has_parent = {b for _, b in out_edges}
    return {"nodes": out_nodes, "edges": out_edges, "roots": [n["id"] for n in out_nodes if n["id"] not in has_parent],
            "total": total, "truncated": total > len(out_nodes),
            "flagged": sum(1 for n in out_nodes if n["flags"])}


async def pick_layout(ctx, tr: dict, host: str = "", user: str = "") -> tuple[Layout | None, dict]:
    """The first layout with process-creation events in the range (one count per layout, the GUID
    layouts first), and the counts seen."""
    from glogarch.ai.graylog_tools import _graylog_post
    seen = {}
    for lo in LAYOUTS:
        try:
            res = await _graylog_post(ctx, "/api/search/aggregate", {
                "query": scope_query(lo, host, user), "timerange": tr,
                "group_by": [{"field": "source", "limit": 20}], "metrics": [{"function": "count"}]})
            n = sum(int(r[-1] or 0) for r in res.get("datarows") or [])
        except Exception as e:
            log.info("Process layout not counted", layout=lo.name, error=str(e)[:150])
            n = 0
        seen[lo.name] = n
        if n:
            return lo, seen
    return None, seen


def drawable(t: dict) -> bool:
    """A tree worth drawing has a parent with a name: at least one arrow from a known process, or two
    processes under the same parent. A lone process under an unrecorded parent ("?") is not."""
    by = {n["id"]: n for n in t["nodes"]}
    known = [e for e in t["edges"] if (by.get(e[0]) or {}).get("label", "?") != "?"]
    kids: dict = {}
    for a, b in t["edges"]:
        kids.setdefault(a, []).append(b)
    return bool(known) or any(len(v) >= 2 for v in kids.values())


async def process_tree(args: dict, ctx) -> dict:
    """The process_tree tool."""
    from glogarch.ai.graylog_tools import _graylog_get, _timerange
    host = str(args.get("host") or "").strip()[:200]
    user = str(args.get("user") or "").strip()[:200]
    focus = str(args.get("process") or "").strip()[:200]
    extra = str(args.get("query") or "").strip()
    tr = _timerange(args)
    lo, seen = await pick_layout(ctx, tr, host, user)
    if lo is None:
        return {"timerange": tr, "graph": None, "layouts_checked": seen,
                "note": "No process-creation events (Sysmon EventID 1, Windows 4688, Winlogbeat or Wazuh) in this range"
                        + (f" for {host}" if host else "") + ". This site may not collect them from that host."}
    q = scope_query(lo, host, user, extra if extra not in ("", "*") else "")
    fields = [f for f in ("timestamp", "source", lo.image, lo.parent_image, lo.cmd, lo.user, lo.pid, lo.ppid,
                          lo.guid, lo.parent_guid, lo.parent_cmd, lo.hashes) if f]
    res = await _graylog_get(ctx, "/api/search/universal/absolute", {
        "query": q, "from": tr["from"], "to": tr["to"], "limit": MAX_EVENTS, "fields": ",".join(fields),
        "sort": "timestamp:asc", "decorate": "false"})
    msgs = []
    for m in res.get("messages") or []:
        msg = dict(m.get("message") or {})
        msg["_id"] = msg.get("_id") or msg.get("gl2_message_id") or ""
        msgs.append(msg)
    t = build_tree(msgs, lo, focus)
    total = int(res.get("total_results") or len(msgs))
    if not drawable(t):
        # one process under a parent nobody recorded is a "?" box and an arrow: say it in words instead
        return {"query": q, "timerange": tr, "layout": lo.name, "events_read": len(msgs), "events_total": total,
                "graph": None, "processes": [{"process": n["label"], "host": n["host"], "time": n["time"],
                                              "cmd": n["cmd"][:160], "matches": n["flags"]}
                                             for n in t["nodes"] if not n.get("outside")][:20],
                "note": "Too little to draw: the parent of these processes is not in the logs. No tree is shown; "
                        "describe the processes above in words."}
    flagged = [{"process": n["label"], "host": n["host"], "time": n["time"], "matches": n["flags"], "cmd": n["cmd"][:160]}
               for n in t["nodes"] if n["flags"]][:20]
    return {"query": q, "timerange": tr, "layout": lo.name, "events_read": len(msgs), "events_total": total,
            "graph": {"kind": "process_tree", "nodes": t["nodes"], "edges": t["edges"], "roots": t["roots"],
                      "fields": {"guid": lo.guid, "image": lo.image, "pid": lo.pid},
                      "truncated": t["truncated"] or total > len(msgs)},
            "processes": len(t["nodes"]), "flagged": flagged,
            "note": ("jt-glogarch draws this tree on the page from the events above; describe what it shows, do not "
                     "redraw it. 'matches' are text patterns worth a look, not verdicts."
                     + (f" Only the oldest {len(msgs):,} of {total:,} events were read: narrow by host, user or time."
                        if total > len(msgs) else ""))}


# --- network behaviour: who talked to whom --------------------------------------------------------
# (source, destination, destination port) layouts, tried by how much data each has for the query.
# Measured on log4 2026-12-02, one day: GIM source_ip/destination_ip/destination_port ~3.0M, NetFlow
# nf_src_address/nf_dst_address/nf_dst_port ~1.26M; gl2_remote_ip is the log sender, not a connection.
NET_LAYOUTS = (
    ("gim", "source_ip", "destination_ip", "destination_port"),
    ("netflow", "nf_src_address", "nf_dst_address", "nf_dst_port"),
    ("netflow_v4", "nf_ipv4_src_addr", "nf_ipv4_dst_addr", "nf_l4_dst_port"),
    ("sysmon", "SourceIp", "DestinationIp", "DestinationPort"),
    ("short", "src_ip", "dst_ip", "dst_port"),
    ("fortinet", "srcip", "dstip", "dstport"),
    ("wazuh", "data_srcip", "data_dstip", "data_dstport"),
    ("wazuh_flow", "data_flow_src_ip", "data_flow_dest_ip", "data_flow_dest_port"),
)
BLOCK_WORDS = ("block", "blocked", "deny", "denied", "drop", "dropped", "reject", "rejected")
NET_EDGES = 80
NET_ROWS = (40, 40, 5)          # src x dst x port groupings: at most 8,000 rows (OpenSearch caps 65,535 buckets)


def blocked_query() -> str:
    words = [w for b in BLOCK_WORDS for w in (b, b.capitalize(), b.upper())]
    vals = " OR ".join(words)
    return f"(event_action:({vals}) OR action:({vals}))"


async def pick_net_layout(ctx, q: str, tr: dict) -> tuple[tuple | None, dict]:
    """The (name, src, dst, port) layout with the most connections for this query: one aggregation with
    a count of every candidate field (count with a field = messages that have it)."""
    from glogarch.ai.graylog_tools import _graylog_post
    fields = sorted({f for lo in NET_LAYOUTS for f in lo[1:]})
    try:
        res = await _graylog_post(ctx, "/api/search/aggregate", {
            "query": q, "timerange": tr, "group_by": [{"field": "gl2_source_input", "limit": 200}],
            "metrics": [{"function": "count", "field": f} for f in fields]})
        rows = res.get("datarows") or []
        have = {f: int(sum(float(r[1 + i] or 0) for r in rows)) for i, f in enumerate(fields)}
    except Exception as e:
        log.info("Network layouts not counted", error=str(e)[:150])
        return None, {}
    best = max(NET_LAYOUTS, key=lambda lo: min(have.get(lo[1], 0), have.get(lo[2], 0)))
    n = min(have.get(best[1], 0), have.get(best[2], 0))
    return (best if n else None), {lo[0]: min(have.get(lo[1], 0), have.get(lo[2], 0)) for lo in NET_LAYOUTS}


def build_network(rows: list, blocked: dict, focus: str = "", ordered: bool = False,
                  internal=None, ports: list | None = None) -> dict:
    """{nodes, edges} from aggregation rows [src, dst, count, distinct ports, first, last] (totals per pair,
    whatever the port) + `ports` rows [src, dst, port, count] (the top ports of each pair) + blocked counts
    per (src, dst). Totals never come from the port rows: those keep only the top ports of a pair, and a
    scan over 1,000 ports would then read as a handful of connections. The busiest NET_EDGES edges are
    kept, always with the focus address's; ordered numbers the edges by first seen (an attack path)."""
    edges: dict[tuple, dict] = {}
    for r in rows:
        if len(r) < 6:
            continue
        s, d = str(r[0]), str(r[1])
        if "(Empty Value)" in (s, d) or not s or not d:
            continue
        e = edges.setdefault((s, d), {"from": s, "to": d, "count": 0, "ports": {}, "first": "", "last": "", "port_count": 0})
        e["count"] += int(float(r[2] or 0))
        e["port_count"] = max(e["port_count"], int(float(r[3] or 0)))
        f, l = _ts(r[4]), _ts(r[5])
        e["first"] = min(x for x in (e["first"], f) if x) if (e["first"] or f) else ""
        e["last"] = max(e["last"], l)
    for r in ports or []:
        if len(r) >= 4 and (str(r[0]), str(r[1])) in edges and str(r[2]) not in ("", "(Empty Value)"):
            e = edges[(str(r[0]), str(r[1]))]
            e["ports"][str(r[2])] = e["ports"].get(str(r[2]), 0) + int(float(r[3] or 0))
    for (s, d), n in (blocked or {}).items():
        if (s, d) in edges:
            edges[(s, d)]["blocked"] = min(n, edges[(s, d)]["count"])
    allv = sorted(edges.values(), key=lambda e: -e["count"])
    keep = allv[:NET_EDGES]
    if focus:
        keep += [e for e in allv[NET_EDGES:] if focus in (e["from"], e["to"])][:40]
    if ordered:
        keep.sort(key=lambda e: e["first"] or "9")
        for i, e in enumerate(keep, 1):
            e["step"] = i
    out_edges = []
    for e in keep:
        ports = sorted(e["ports"].items(), key=lambda x: -x[1])
        out_edges.append({**{k: v for k, v in e.items() if k not in ("ports", "port_count")},
                          "ports": [[p, n] for p, n in ports[:5]],
                          "ports_more": max(0, max(e.get("port_count", 0), len(ports)) - min(5, len(ports)))})
    names = {}
    for e in out_edges:
        for side, role in ((e["from"], "out"), (e["to"], "in")):
            nd = names.setdefault(side, {"id": side, "label": side, "in": 0, "out": 0, "blocked": 0})
            nd[role] += e["count"]
            nd["blocked"] += e.get("blocked", 0)
    for nd in names.values():
        if internal is not None:
            try:
                ext = internal(nd["id"])
                nd["zone"] = "external" if ext is True else ("internal" if ext is False else "")
            except Exception as e:
                log.info("Address zone not read", error=str(e)[:100])
                nd["zone"] = ""
        if focus and nd["id"] == focus:
            nd["focus"] = True
    return {"nodes": list(names.values()), "edges": out_edges, "edges_total": len(allv),
            "truncated": len(allv) > len(out_edges)}


def _ts(v) -> str:
    """min/max(timestamp) come back as epoch ms (measured 7.2.2) or text."""
    from datetime import datetime, timezone
    s = str(v if v is not None else "")
    if re.fullmatch(r"\d{11,}(\.\d+)?", s):
        return datetime.fromtimestamp(float(s) / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return s if s not in ("0", "0.0") else ""


NET_HOPS_MAX = 6          # how far a chain is followed from the address asked about (the page draws up to 8 columns)
NET_HOP_FANOUT = 8        # per hop, only the busiest reached addresses are followed (a server's normal traffic would flood it)
NET_HABIT_DAYS = 7        # a connection a host already made in the days before it was reached is its normal traffic, not a hop


def _q_any(field: str, values: list[str]) -> str:
    return f"{field}:(" + " OR ".join(_q(v) for v in values) + ")"


def reached(rows: list, refused: dict, sources: set, since: dict) -> dict:
    """Addresses the `sources` got into: a pair with at least one connection that was neither blocked nor a failed
    login, seen at or after the source itself was reached (`since`, ISO text; '' = from the start). Returns
    {address: first time it was reached}, the busiest NET_HOP_FANOUT."""
    got = {}
    for r in rows:
        if len(r) < 6:
            continue
        s, d = str(r[0]), str(r[1])
        if s not in sources or not d or d in sources or "(Empty Value)" in (s, d):
            continue
        n = int(float(r[2] or 0))
        if n - refused.get((s, d), 0) <= 0:
            continue
        first, last = _ts(r[4]), _ts(r[5])
        if since.get(s) and last and last < since[s]:
            continue                       # only traffic after the source itself was reached
        t = max(first, since.get(s) or "") if first else (since.get(s) or "")
        if d not in got or (t and t < got[d][1]):
            got[d] = (n, t)
    best = sorted(got.items(), key=lambda kv: -kv[1][0])[:NET_HOP_FANOUT]
    return {a: t for a, (n, t) in best}


async def network_graph(args: dict, ctx) -> dict:
    """The network_graph tool."""
    from glogarch.ai.graylog_tools import _graylog_post, _timerange
    tr = _timerange(args)
    base = str(args.get("query") or "*").strip() or "*"
    focus = str(args.get("ip") or "").strip()[:100]
    lo, seen = await pick_net_layout(ctx, base if base not in ("*", "*:*") else "*", tr)
    if lo is None:
        return {"timerange": tr, "graph": None, "layouts_checked": seen,
                "note": "No connection fields (source and destination addresses) in these messages. Try another "
                        "query, or find_fields on the firewall, NetFlow or proxy messages first."}
    name, sf, df, pf = lo
    q = base if base not in ("*", "*:*") else ""
    if focus:
        qf = f'({sf}:{_q(focus)} OR {df}:{_q(focus)})'
        q = f"({q}) AND {qf}" if q else qf
    q = q or f"_exists_:{sf}"
    # totals per pair (whatever the port), then the top ports of each pair apart
    res = await _graylog_post(ctx, "/api/search/aggregate", {
        "query": q, "timerange": tr,
        "group_by": [{"field": sf, "limit": NET_ROWS[0]}, {"field": df, "limit": NET_ROWS[1]}],
        "metrics": [{"function": "count", "sort": "desc"}, {"function": "card", "field": pf},
                    {"function": "min", "field": "timestamp"}, {"function": "max", "field": "timestamp"}]})
    port_rows = []
    try:
        pres = await _graylog_post(ctx, "/api/search/aggregate", {
            "query": q, "timerange": tr,
            "group_by": [{"field": sf, "limit": NET_ROWS[0]}, {"field": df, "limit": NET_ROWS[1]}, {"field": pf, "limit": NET_ROWS[2]}],
            "metrics": [{"function": "count", "sort": "desc"}]})
        port_rows = pres.get("datarows") or []
    except Exception as e:
        log.info("Top ports not read", error=str(e)[:150])
    async def per_pair(query: str) -> dict:
        try:
            r = await _graylog_post(ctx, "/api/search/aggregate", {
                "query": query, "timerange": tr,
                "group_by": [{"field": sf, "limit": NET_ROWS[0]}, {"field": df, "limit": NET_ROWS[1]}],
                "metrics": [{"function": "count"}]})
            return {(str(x[0]), str(x[1])): int(float(x[2] or 0)) for x in r.get("datarows") or [] if len(x) >= 3}
        except Exception as e:
            log.info("Connections not counted", error=str(e)[:150])
            return {}
    # red on the page = refused: blocked by a firewall, or a failed login (a spray shows where it failed and where it got in)
    refused_q = f"{blocked_query()} OR event_outcome:failure"
    internal = None
    try:
        from glogarch.security.engine import is_external
        from glogarch.security.runner import _ipam_nets
        nets = _ipam_nets(ctx.settings, ctx.db) if getattr(ctx, "db", None) is not None else None
        internal = lambda v: is_external(v, nets)
    except Exception as e:
        log.info("Internal networks not read; zones from private ranges only", error=str(e)[:150])
    blocked = await per_pair(f"({q}) AND ({refused_q})")
    rows = list(res.get("datarows") or [])
    async def habitual(hq: str, sources: dict) -> set:
        """Pairs these sources already had before they were reached (NET_HABIT_DAYS back)."""
        starts = [t for t in sources.values() if t]
        if not starts:
            return set()
        from datetime import datetime, timedelta
        try:
            end = datetime.fromisoformat(max(starts).replace("Z", "+00:00"))
        except ValueError:
            return set()
        f = lambda d: d.strftime("%Y-%m-%dT%H:%M:%S.000Z")
        try:
            r = await _graylog_post(ctx, "/api/search/aggregate", {
                "query": hq, "timerange": {"type": "absolute", "from": f(end - timedelta(days=NET_HABIT_DAYS)), "to": f(end)},
                "group_by": [{"field": sf, "limit": NET_ROWS[0]}, {"field": df, "limit": NET_ROWS[1]}],
                "metrics": [{"function": "count"}, {"function": "min", "field": "timestamp"}]})
        except Exception as e:
            log.info("Earlier connections not read", error=str(e)[:150])
            return set()
        out = set()
        for x in r.get("datarows") or []:          # [src, dst, count, min(timestamp)]
            if len(x) >= 4:
                first = _ts(x[3])
                if first and sources.get(str(x[0])) and first < sources[str(x[0])]:
                    out.add((str(x[0]), str(x[1])))
        return out
    # follow the chain: what the addresses the focus got into did afterwards (a hop is followed only through a
    # connection that was neither blocked nor a failed login)
    hops_done, hop_info = 0, []
    # how far is not the model's choice (it asked for 3 hops in a recording and the chain stopped half way):
    # the tool schema has no `hops`; only a caller in code may pass one
    try:
        hops = int(args.get("_hops") if args.get("_hops") is not None else (NET_HOPS_MAX if focus else 0))
    except (TypeError, ValueError):
        hops = NET_HOPS_MAX if focus else 0
    hops = max(0, min(NET_HOPS_MAX, hops)) if focus else 0
    if hops:
        seen_pairs = {(str(r[0]), str(r[1])) for r in rows if len(r) >= 2}
        refused = dict(blocked)
        since = {focus: ""}
        visited = {focus}
        frontier = reached(rows, refused, {focus}, since)
        # the hops follow every connection: the model's query narrows only the address's own connections (in a
        # recording it sent `source_ip:"<ip>" OR destination_ip:"<ip>"`, which kept every hop empty)
        base_q = ""
        def outside(a):          # an address outside the site is drawn but not followed: what it does is not our host's
            try:
                return internal is not None and internal(a) is True
            except Exception as e:
                log.info("Address zone not read", error=str(e)[:100])
                return False
        for h in range(1, hops):
            new = {a: t for a, t in frontier.items() if a not in visited and not outside(a)}
            if not new:
                break
            visited |= set(new)
            since.update(new)
            hop_info.append({"hop": h, "reached": sorted(new)})
            hq = _q_any(sf, sorted(new))
            hq = f"({base_q}) AND {hq}" if base_q else hq
            try:
                hres = await _graylog_post(ctx, "/api/search/aggregate", {
                    "query": hq, "timerange": tr,
                    "group_by": [{"field": sf, "limit": NET_ROWS[0]}, {"field": df, "limit": NET_ROWS[1]}],
                    "metrics": [{"function": "count", "sort": "desc"}, {"function": "card", "field": pf},
                                {"function": "min", "field": "timestamp"}, {"function": "max", "field": "timestamp"}]})
            except Exception as e:
                log.info("Next hop not read", hop=h, error=str(e)[:150])
                break
            hrefused = await per_pair(f"({hq}) AND ({refused_q})")
            # a hop is a NEW connection: the pair must not appear before the source was reached (in that time range,
            # or in the NET_HABIT_DAYS before it); a host's own backups, DNS and browsing are its normal traffic
            habit = await habitual(hq, new)
            hrows = []
            for r in hres.get("datarows") or []:
                if len(r) < 6:
                    continue
                pair = (str(r[0]), str(r[1]))
                first = _ts(r[4])
                if pair in seen_pairs or pair in habit or (since.get(pair[0]) and first and first < since[pair[0]]):
                    continue
                hrows.append(r)
            for r in hrows:
                pair = (str(r[0]), str(r[1]))
                seen_pairs.add(pair)
                rows.append(r)
                if pair in hrefused:
                    blocked[pair] = hrefused[pair]
            if hrows:
                try:
                    hp = await _graylog_post(ctx, "/api/search/aggregate", {
                        "query": hq, "timerange": tr,
                        "group_by": [{"field": sf, "limit": NET_ROWS[0]}, {"field": df, "limit": NET_ROWS[1]}, {"field": pf, "limit": NET_ROWS[2]}],
                        "metrics": [{"function": "count", "sort": "desc"}]})
                    keep = {(str(r[0]), str(r[1])) for r in hrows}
                    port_rows += [r for r in hp.get("datarows") or [] if len(r) >= 4 and (str(r[0]), str(r[1])) in keep]
                except Exception as e:
                    log.info("Ports of a hop not read", hop=h, error=str(e)[:150])
            refused.update(hrefused)
            frontier = reached(hrows, hrefused, set(new), since)
            hops_done = h
        last_new = {a: t for a, t in frontier.items() if a not in visited and not outside(a)}
        if hops_done and last_new:
            hop_info.append({"hop": hops_done + 1, "reached": sorted(last_new)})
    g = build_network(rows, blocked, focus, bool(args.get("ordered")), internal, port_rows)
    if not g["edges"]:
        # nothing is drawn on the page: the model must not describe a graph "above"
        return {"query": q, "timerange": tr, "layout": name, "fields": {"source": sf, "destination": df, "port": pf},
                "graph": None, "connections": 0, "connections_total": 0,
                "note": "No connections between two addresses were found for this query in this time range, so no "
                        "graph is drawn; say so, and do not refer to a graph."}
    busiest = [{"from": e["from"], "to": e["to"], "count": e["count"], "ports": e["ports"][:3], "other_ports": e.get("ports_more", 0),
                "blocked": e.get("blocked", 0), "first": e["first"], "last": e["last"]} for e in g["edges"][:15]]
    return {"query": q, "timerange": tr, "layout": name, "fields": {"source": sf, "destination": df, "port": pf},
            "graph": {"kind": "network", "nodes": g["nodes"], "edges": g["edges"], "ordered": bool(args.get("ordered")),
                      "fields": {"source": sf, "destination": df, "port": pf},
                      "focus": focus, "truncated": g["truncated"]},
            "connections": len(g["edges"]), "connections_total": g["edges_total"], "busiest": busiest,
            **({"chain": hop_info} if hop_info else {}),
            "note": "jt-glogarch draws this graph on the page from Graylog's counts; describe what it shows, do not redraw it."
                    + (" Edges are numbered by first seen." if args.get("ordered") else "")
                    + (f" The chain was followed from {focus}: `chain` lists, hop by hop, the addresses it got into (only through"
                       " connections that were neither blocked nor failed logins, and only NEW connections after they were reached,"
                       " not the ones they already made before); red lines were blocked or failed logins;"
                       " describe the path in that order." if hop_info else "")
                    + (f" Only the busiest {len(g['edges'])} of {g['edges_total']} connections are drawn." if g["truncated"] else "")}
