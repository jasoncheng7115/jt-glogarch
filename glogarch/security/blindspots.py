# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Blind spots (added 1.52): what the detections cannot see here, and why.

Asked for by an administrator, never by itself: STEPS small aggregations over the last
24 hours. Per log source it says whether any built-in detection reads its events; per
important asset whether it sends logs at all; with jt-ipam's device and Wazuh agent lists (1.59)
which of its devices send no logs and which important assets have no working agent; plus sources whose clock is ahead and rules
that fail or have not matched for a long time. A source without a detection is not a fault
(a switch may have nothing to detect), it is a thing to know.
"""

from __future__ import annotations

import ipaddress
from datetime import datetime, timedelta

from glogarch.security.baseline import network_of
from glogarch.security.detectors import DETECTORS
from glogarch.security.engine import EMPTY, build_query

HOURS = 24
MAX_SOURCES = 1000
AHEAD_MINUTES = 10           # a clock this far ahead (or a time zone read wrongly)
AHEAD_DAYS = 3650            # a wrong year puts events a year ahead, not hours; few indices reach there, so it stays cheap
RULE_QUIET_DAYS = 30
MAX_ROWS = 300               # rows kept for the page
ORDER = ("unparsed", "off", "basic", "detected")

# which field-map query a detection reads (the volume and silence detections read everything)
QUERY_OF_PROBE = {"auth_fail_peer": "q_auth_failure", "auth_fail_account": "q_auth_failure",
                  "ids_passed": "q_ids_passed", "waf_peer": "q_web_attack",
                  "auth_ok_pairs": "q_auth_success", "auth_ok_accounts": "q_auth_success",
                  "auth_ok_hosts": "q_auth_success", "auth_ok_places": "q_auth_success",
                  "net_destinations": "q_traffic", "net_outbound": "q_traffic",
                  "net_contacts": "q_traffic",
                  # interactive logins are successful logins already
                  "interactive_hosts": "q_auth_success", "admin_hosts": "q_admin",
                  "file_accounts": "q_file", "dns_clients": "q_dns", "wazuh_agents": "q_wazuh",
                  "ai_paths": "q_web_attack"}
READ_QUERIES = tuple(dict.fromkeys(QUERY_OF_PROBE.values()))
STEPS = 3 + len(READ_QUERIES)        # aggregations per check


def feeds(rows: list[dict]) -> dict[str, dict]:
    """{query key: {"on": [...], "off": [...]}} of the built-in detections (coverage.detector_rows)."""
    enabled = {r["id"]: r["enabled"] for r in rows}
    out: dict[str, dict] = {}
    for d in DETECTORS:
        q = QUERY_OF_PROBE.get(d.probe)
        if q:
            out.setdefault(q, {"on": [], "off": []})["on" if enabled.get(d.id) else "off"].append(d.id)
    return out


async def collect(fetch_groups, fm, now: datetime, *, exclude: str = "", progress=None) -> dict:
    """The aggregations, one after the other. A query that fails is recorded and the rest go on."""
    frm, vals = now - timedelta(hours=HOURS), fm.values()
    raw: dict = {"errors": []}
    jobs = [("cats", "*", (fm.host, fm.category), [MAX_SOURCES, 30], frm, now),
            ("addrs", "*", (fm.host, "gl2_remote_ip"), [MAX_SOURCES, 5], frm, now),
            ("ahead", "*", (fm.host,), [MAX_SOURCES], now + timedelta(minutes=AHEAD_MINUTES),
             now + timedelta(days=AHEAD_DAYS))]
    jobs += [(k, vals[k], (fm.host,), [MAX_SOURCES], frm, now)
             for k in READ_QUERIES]
    for i, (name, q, fields, limits, a, b) in enumerate(jobs):
        if progress:
            await progress(i, len(jobs))
        try:
            raw[name] = await fetch_groups(q if q == "*" else build_query(q, "", exclude), fields, a, b, limits)
        except Exception as e:      # shown on the page next to what could be read
            raw[name] = None
            raw["errors"].append(f"{name}: {str(e)[:200]}")
    return raw


def _is_ip(v: str) -> bool:
    try:
        ipaddress.ip_address(v)
        return True
    except ValueError:
        return False


class _Senders:
    """Who sent something in the window, by name and by sending address."""

    def __init__(self, names: set[str], addrs: set[str]):
        self.names = names
        self.short = {n.split(".")[0] for n in names if not _is_ip(n)}
        self.ips = {ipaddress.ip_address(x) for x in names | addrs if _is_ip(x)}

    def saw(self, kind: str, val: str) -> bool | None:
        """None = this kind cannot be compared."""
        if kind == "ip":
            return _is_ip(val) and ipaddress.ip_address(val) in self.ips
        if kind == "host":
            return val in self.names or val.split(".")[0] in self.short
        net = network_of(val) if kind == "cidr" else None
        if net is None:
            return None
        return any(ip.version == net.version and ip in net for ip in self.ips)


_ASSET_KEYS = ("kind", "value", "name", "criticality", "owner")


def _silent_assets(assets: list[dict], sent: _Senders) -> list[dict]:
    return [{k: a.get(k) for k in _ASSET_KEYS} for a in assets
            if sent.saw(a.get("kind"), str(a.get("value") or "").lower()) is False]


def _silent_devices(devices: list[dict], sent: _Senders) -> list[dict]:
    """jt-ipam's devices in use, per type: how many there are and which sent nothing."""
    from glogarch.integrations.ipam_assets import NOT_A_LOG_SOURCE, NOT_IN_USE
    out: dict[str, dict] = {}
    for d in devices:
        if d["type"] in NOT_A_LOG_SOURCE or d.get("lifecycle") in NOT_IN_USE:
            continue
        r = out.setdefault(d["type"], {"type": d["type"], "total": 0, "silent": 0, "names": []})
        r["total"] += 1
        known = [("ip", d.get("ip")), ("host", d["name"].lower()), ("host", (d.get("fqdn") or "").lower())]
        if not any(v and sent.saw(k, v) for k, v in known):
            r["silent"] += 1
            if len(r["names"]) < 50:
                r["names"].append({"name": d["name"], "ip": d.get("ip") or ""})
    return sorted(out.values(), key=lambda r: (-r["silent"], r["type"]))


def _without_agent(assets: list[dict], inv) -> list[dict]:
    """Critical and high assets whose host has no working Wazuh agent. What the list cannot say
    (cut short, never read) is left out."""
    out = []
    for a in assets:
        if a.get("kind") in ("ip", "host") and a.get("criticality") in ("critical", "high"):
            d = inv.describe(a["kind"], str(a.get("value") or ""))
            if d["agent"] and d["agent"] != "active":
                out.append({**{k: a.get(k) for k in _ASSET_KEYS}, "agent": d["agent"], "agent_last": d.get("agent_last", "")})
    return out


def _rules(rules: list[tuple[str, dict, str | None]], now: datetime) -> list[dict]:
    """(detector, rule row, last time it matched or None) of the enabled rules -> what needs a look."""
    from glogarch.security.runner import parse_db_ts
    out = []
    old = now - timedelta(days=RULE_QUIET_DAYS)
    for det, r, hit in rules:
        if r.get("last_error"):
            out.append({"detector": det, "title": r["title"], "why": "error", "note": r["last_error"][:300]})
            continue
        made, last = parse_db_ts(r.get("created_at")), parse_db_ts(hit)
        if last and last >= old or not made or made >= old:
            continue                          # matched lately, or too young to judge
        out.append({"detector": det, "title": r["title"], "why": "quiet", "last": hit})
    return out


def judge(raw: dict, det_rows: list[dict], assets: list[dict], rules: list, now: datetime, inv=None) -> dict:
    """The page's data out of what `collect` read. `inv`: ipam_assets.Inventory or None. Pure."""
    fd = feeds(det_rows)
    src: dict[str, dict] = {}
    for (host, cat), n in raw.get("cats") or []:
        if host == EMPTY:
            continue
        s = src.setdefault(str(host), {"source": str(host), "events": 0, "categorised": 0, "cats": {}, "reads": {}})
        s["events"] += n
        if cat != EMPTY:
            s["categorised"] += n
            s["cats"][str(cat)] = s["cats"].get(str(cat), 0) + n
    for q in fd:
        for (host,), n in raw.get(q) or []:
            if str(host) in src and n:
                src[str(host)]["reads"][q] = n
    uses_category = any(s["categorised"] for s in src.values())
    counts = dict.fromkeys(ORDER, 0)
    for s in src.values():
        if any(fd[q]["on"] for q in s["reads"]):
            v = "detected"
        elif s["reads"]:
            v = "off"
        elif uses_category and not s["categorised"]:
            v = "unparsed"
        else:
            v = "basic"
        s["verdict"] = v
        counts[v] += 1
        s["cats"] = [c for c, _ in sorted(s["cats"].items(), key=lambda x: -x[1])[:4]]
    rows = sorted(src.values(), key=lambda s: (ORDER.index(s["verdict"]), -s["events"]))
    addrs = {str(a) for (_, a), _ in raw.get("addrs") or [] if a != EMPTY}
    sent = _Senders({n.lower() for n in src}, addrs)
    watched = [a for a in assets if a.get("kind") in ("ip", "host", "cidr")]
    ahead = sorted(({"source": str(k[0]), "events": n} for k, n in raw.get("ahead") or [] if k[0] != EMPTY and n),
                   key=lambda x: -x["events"])
    return {
        "hours": HOURS, "sources": rows[:MAX_ROWS], "source_count": len(rows), "counts": counts,
        "truncated": len(src) >= MAX_SOURCES, "uses_category": uses_category,
        "feeds": fd, "errors": raw.get("errors") or [],
        # nothing read = nothing can be said about an asset
        "assets_total": len(watched), "assets_silent": _silent_assets(watched, sent) if src else [],
        "devices": _silent_devices(inv.devices, sent) if inv and src else [],
        "no_agent": _without_agent(assets, inv) if inv else [], "agents_known": bool(inv and inv.agents),
        "ahead": ahead[:50], "rules": _rules(rules, now), "rules_total": len(rules),
    }
