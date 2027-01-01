# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""One attacker, one story (1.66).

An address that scans the web site, sets off IDS alerts and then guesses passwords leaves three
incidents in three places of the list. This puts them back together, by the address they share:

  multi_findings   the detection `multi_attack`: one external address seen in at least two kinds of
                   attack, in this run and the incidents of the last LOOKBACK_HOURS. No query of its own.
  overview         the Attacks tab: open incidents by external address, what the attacker tried, how
                   far it got (security/outcome.py), and what needs a person first.
  check_outcomes   looks up the outcome of incidents found before there was one, on request.

Addresses that stand for many people (content delivery networks, public DNS servers) are never one
attacker: they are listed as shared and are left out of `multi_attack`.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from glogarch.security.detectors import DETECTORS, rule_title, sev_rank
from glogarch.security.engine import build_query, is_external, lucene_quote
from glogarch.security.outcome import DETECTORS as WITH_OUTCOME, attackers, covers, unread, worse
from glogarch.security.shared_sources import shared_kind
from glogarch.utils.logging import get_logger

log = get_logger("security.campaign")

LOOKBACK_HOURS = 24
DETECTOR = "multi_attack"
KIND_OF = {"waf_scanner": "web", "decoy_path": "web", "ai_service_probe": "ai", "ids_alert_passed": "ids", "auth_bruteforce": "login",
           "auth_spray": "login", "auth_multi_host": "login", "auth_success_after_fail": "access",
           "account_new_source": "access"}
KINDS = ("web", "ai", "ids", "login", "access", "rule")
MAX_INCIDENTS = 1000        # open incidents read for the overview
MAX_CHECK = 24              # incidents one request looks up (each a few queries on the site's Graylog)
MAX_CLOSE = 500
LOOKUP_HOURS = 72           # a look-up reads the newest this many hours of an incident that lasted longer
_CTX = ("vhost", "source", "destination_ip", "user_name", "uri")
_TARGETS = ("vhost", "destination_ip", "source")
_DEF = next(d for d in DETECTORS if d.id == DETECTOR)


def kind_of(detector: str) -> str:
    return "rule" if detector.startswith(("sigma:", "corr:")) else KIND_OF.get(detector, "")


def addresses(f: dict, own, nets) -> list[str]:
    """The external addresses a finding or incident is about; [] when it is not about any."""
    det = str(f.get("detector") or "")
    if det == "account_new_source":
        out = []
        for v in (f.get("metrics") or {}).get("new_sources") or []:
            out += [a for a in attackers({"entity": v}, own, nets) if a not in out]
        return out
    if not kind_of(det) and det != DETECTOR:
        return []
    if det != "ids_alert_passed" and is_external(str(f.get("entity") or ""), nets) is not True:
        return []
    return attackers(f, own, nets)


def _is_reply(f: dict) -> bool:
    """An IDS alert on the answer to a request from inside: nobody attacked from that address."""
    return "reply" in (((f.get("metrics") or {}).get("outcome") or {}).get("basis") or [])


def _part_query(kind: str, addr: str, fm) -> str:
    q = lucene_quote(addr)

    def peer(fields):
        ors = " OR ".join(f"{x}:{q}" for x in fields)
        return f"({ors})" if len(fields) > 1 else ors
    if kind in ("web", "ai"):
        return f"(({fm.q_web_attack}) AND {peer(fm.waf_peer)})"
    if kind == "ids":
        return f"(({fm.q_ids_passed}) AND {fm.ids_peer}:{q})"
    if kind == "login":
        return f"(({fm.q_auth_failure}) AND {peer(fm.peer)})"
    if kind == "access":
        return f"((({fm.q_auth_success}) OR ({fm.q_auth_failure})) AND {peer(fm.peer)})"
    return ""


def _events(f: dict, addr: str) -> int:
    """How many of the finding's events are this address's own."""
    m = f.get("metrics") or {}
    if str(f.get("entity")) == addr:
        return int(m.get("count") or 0)
    for v, n in (m.get("context") or {}).get("source_ip") or []:
        if str(v) == addr:
            return int(n)
    return 0


def multi_findings(findings: list[dict], db, server: str, now: datetime, settings: dict | None, fm, own, nets,
                   global_exclude: str = "") -> list[dict]:
    """The addresses that attack in several ways. `findings` = this run's, after suppressions, context
    and outcome; an address counts only when at least one of its kinds is in this run."""
    from glogarch.core.database import _dt_to_str
    s = (settings or {}).get(DETECTOR) or {}
    if not s.get("enabled", _DEF.default_enabled):
        return []
    need = max(2, int(s.get("min_count") or _DEF.min_count))
    by: dict[str, list[dict]] = {}
    for f in findings:
        if kind_of(f["detector"]) in ("", "rule") or _is_reply(f):
            continue
        for a in addresses(f, own, nets):
            if not shared_kind(a):
                by.setdefault(a, []).append(f)
    if not by:
        return []
    now_parts = {a: list(fs) for a, fs in by.items()}
    recent, _ = db.list_security_incidents(server=server, limit=MAX_INCIDENTS,
                                           since=_dt_to_str(now - timedelta(hours=LOOKBACK_HOURS)))
    for inc in recent:
        if inc["status"] == "closed" or kind_of(inc["detector"]) in ("", "rule") or _is_reply(inc):
            continue
        for a in addresses(inc, own, nets):
            if a in by and not any((x["detector"], x["entity"]) == (inc["detector"], inc["entity"]) for x in by[a]):
                by[a].append(inc)
    out = []
    for a, parts in by.items():
        kinds = [k for k in KINDS if any(kind_of(p["detector"]) == k for p in parts)]
        # "ai" is a web scan of a special kind: together they are one way of attacking
        ways = len(set("web" if k == "ai" else k for k in kinds))
        if ways < need:
            continue
        outcome = None
        for p in parts:
            outcome = worse(outcome, (p.get("metrics") or {}).get("outcome"))
        sev = "high" if ways >= 3 or "access" in kinds or (outcome or {}).get("result") == "look" else "medium"
        ctx: dict[str, dict[str, int]] = {}
        for p in parts:
            pc = (p.get("metrics") or {}).get("context") or {}
            for k in _CTX:
                for v, n in pc.get(k) or []:
                    d = ctx.setdefault(k, {})
                    d[str(v)] = max(d.get(str(v), 0), int(n))
        m = {"count": sum(_events(p, a) for p in now_parts[a]), "kinds": kinds,
             "detectors": list(dict.fromkeys(p["detector"] for p in parts))}
        if ctx:
            m["context"] = {k: sorted(([v, n] for v, n in d.items()), key=lambda x: (-x[1], x[0]))[:5]
                            for k, d in ctx.items()}
        if outcome:
            m["outcome"] = outcome
        out.append({"detector": DETECTOR, "entity": a, "entity_field": fm.peer[0], "severity": sev, "metrics": m,
                    "external": True,
                    "query": build_query(" OR ".join(dict.fromkeys(_part_query(k, a, fm) for k in kinds)), global_exclude)})
    return out


# ---- the Attacks tab ---------------------------------------------------------------

_RESULT_ORDER = {"look": 0, "unknown": 1, "": 2, "no_sign": 3, "stopped": 4}


def open_incidents(db, server: str | None) -> tuple[list[dict], int]:
    rows: list[dict] = []
    total = 0
    for st in ("open", "acknowledged"):
        r, n = db.list_security_incidents(server=server or None, status=st, limit=MAX_INCIDENTS)
        rows += r
        total += n
    return rows, total


def overview(db, settings, *, server: str = "", nets=None, rows: list[dict] | None = None) -> dict:
    """Open incidents by external address, the ones a person should look at first. `rows`: these instead of
    the newest ones."""
    from glogarch.security.attack import TACTICS, incident_techniques
    from glogarch.security.known_benign import own_networks
    own = own_networks(settings)
    rows, total = open_incidents(db, server) if rows is None else (rows, len(rows))
    verdicts = db.latest_security_verdicts([r["id"] for r in rows])
    order = [t for t, _ in TACTICS]
    groups: dict[tuple[str, str], dict] = {}
    other = unchecked = 0
    for inc in rows:
        m = inc.get("metrics") or {}
        addrs = addresses(inc, own, nets)
        if not addrs:
            other += 1
            continue
        o = m.get("outcome") or {}
        if unread(inc):
            unchecked += 1
        item = {"id": inc["id"], "detector": inc["detector"], "title": rule_title(inc["detector"], m),
                "entity": inc["entity"], "severity": inc["severity"], "status": inc["status"],
                "first_seen": inc["first_seen"], "last_seen": inc["last_seen"], "result": o.get("result", ""),
                "part": bool(o) and inc["detector"] in WITH_OUTCOME and not covers(inc),
                "verdict": (verdicts.get(inc["id"]) or {}).get("verdict") or "", "reply": _is_reply(inc),
                "ai_outcome": (verdicts.get(inc["id"]) or {}).get("outcome") or ""}
        for a in addrs:
            g = groups.setdefault((inc["server"], a), {
                "server": inc["server"], "address": a, "shared": shared_kind(a), "incidents": [], "kinds": set(),
                "tactics": set(), "targets": {}, "outcome": None, "severity": "low", "first_seen": inc["first_seen"],
                "last_seen": inc["last_seen"], "events": 0})
            g["incidents"].append(item)
            if kind_of(inc["detector"]):
                g["kinds"].add(kind_of(inc["detector"]))
            g["kinds"].update(k for k in m.get("kinds") or [] if k in KINDS)
            for t in incident_techniques(inc):
                if t["tactics"]:
                    g["tactics"].add(t["tactics"][0])
            ctx = m.get("context") or {}
            key = next((k for k in _TARGETS if ctx.get(k)), "")
            for v, n in ctx.get(key) or []:
                if str(v) not in (a, "_", "-", ""):     # "_" = the web server's default site: no target's name
                    g["targets"][str(v)] = max(g["targets"].get(str(v), 0), int(n))
            g["outcome"] = worse(g["outcome"], o or None)
            if sev_rank(inc["severity"]) > sev_rank(g["severity"]):
                g["severity"] = inc["severity"]
            g["first_seen"] = min(g["first_seen"], inc["first_seen"])
            g["last_seen"] = max(g["last_seen"], inc["last_seen"])
            if inc["detector"] != DETECTOR:
                g["events"] += _events(inc, a)
    out = []
    for g in groups.values():
        g["incidents"].sort(key=lambda i: i["last_seen"], reverse=True)
        g["kinds"] = [k for k in KINDS if k in g["kinds"]]
        g["tactics"] = [t for t in order if t in g["tactics"]]
        g["targets"] = [v for v, _ in sorted(g["targets"].items(), key=lambda x: (-x[1], x[0]))[:5]]
        g["result"] = (g["outcome"] or {}).get("result", "")
        out.append(g)
    out.sort(key=lambda g: g["last_seen"], reverse=True)
    out.sort(key=lambda g: (_RESULT_ORDER.get(g["result"], 2), bool(g["shared"]), -len(g["kinds"]), -sev_rank(g["severity"])))
    closable = closable_ids(out)
    return {"attackers": out, "open": total, "read": len(rows), "other": other, "unchecked": unchecked,
            "look": sum(1 for g in out if g["result"] == "look"), "closable": closable}


def closable_ids(groups: list[dict], most: int | None = MAX_CLOSE) -> list[int]:
    """Open incidents whose records show no success, of addresses with nothing to look at. One the AI
    found to have succeeded stays: a person reads that one. So does one looked at for a part of its time."""
    keep = {i["id"] for g in groups if g["result"] == "look" for i in g["incidents"]}
    # an attack in several ways has no look-up of its own: its result is its parts'
    keep |= {i["id"] for g in groups if any(p["part"] for p in g["incidents"])
             for i in g["incidents"] if i["part"] or i["detector"] == DETECTOR}
    out: dict[int, None] = {}
    for g in groups:
        for i in g["incidents"]:
            if i["id"] in keep or i["id"] in out or i["result"] not in ("stopped", "no_sign"):
                continue
            if i["ai_outcome"] == "succeeded":
                continue
            out[i["id"]] = None
    return list(out)[:most]


# ---- outcomes of older incidents ---------------------------------------------------

async def check_outcomes(settings, db, incidents: list[dict]) -> dict:
    """Looks up the outcome of stored incidents for the whole time they lasted (1.68; the newest
    LOOKUP_HOURS of a longer one), as a run would have. Incidents of the same time share their queries.
    Returns {"checked": n, "errors": [...]}."""
    from glogarch.graylog.client import GraylogClient
    from glogarch.ratelimit.limiter import RateLimiter
    from glogarch.security.fieldmap import FieldMap
    from glogarch.security.graylog_fetch import make_group_fetch
    from glogarch.security.known_benign import own_networks
    from glogarch.security.outcome import add_outcome
    from glogarch.security.runner import _ipam_nets, parse_db_ts
    from glogarch.security.sigma_library import graylog_fields
    cfg, own, nets = settings.security, own_networks(settings), _ipam_nets(settings, db)
    fm, window = FieldMap.from_config(cfg.field_map), timedelta(minutes=int(cfg.window_minutes))
    todo = [i for i in incidents if i["detector"] in WITH_OUTCOME and i.get("query")][:MAX_CHECK]
    batches: dict[tuple[str, str, str], list[dict]] = {}
    for i in todo:
        batches.setdefault((i["server"], i["first_seen"], i["last_seen"]), []).append(i)
    checked, errors, fields = 0, [], {}
    for (name, first, last), incs in batches.items():
        if name and not settings.has_server(name):
            errors.append(f"Graylog server {name} is no longer configured")
            continue
        server, seen, t1 = settings.get_server(name or None), parse_db_ts(first), parse_db_ts(last)
        if t1 is None:
            continue
        t1 += timedelta(minutes=1)
        start = min(seen or t1, t1) - window
        t0 = max(start, t1 - timedelta(hours=LOOKUP_HOURS))

        async def known(server=server):
            if server.name not in fields:
                fields[server.name] = await graylog_fields(server, settings.rate_limit)
            return fields[server.name]
        found = [{**i, "metrics": dict(i.get("metrics") or {})} for i in incs]
        for f in found:
            f["metrics"].pop("outcome", None)
        part = {f["id"] for f in found} if t0 > start else set()
        try:
            async with GraylogClient(server, RateLimiter(settings.rate_limit)) as client:
                fetch = make_group_fetch(client)
                for k in range(0, len(found), 12):
                    await add_outcome(fetch, found[k:k + 12], fm, own, nets, t0.replace(tzinfo=timezone.utc),
                                      t1.replace(tzinfo=timezone.utc), errors, known_fields=known)
                # the first records of a long one may be deleted by now: then this is the rest of it
                for f in found if not part and t1 - start > 2 * window else []:
                    fld = str(f.get("entity_field") or "") or fm.peer[0]
                    if not await fetch(f["query"], [fld], start.replace(tzinfo=timezone.utc),
                                       (start + window + timedelta(minutes=1)).replace(tzinfo=timezone.utc), [1]):
                        part.add(f["id"])
        except Exception as e:
            log.warning("Outcome of older incidents not read", server=name, error=str(e)[:200])
            errors.append(str(e)[:200])
            continue
        for f in found:
            # one without an external attacker has nothing to look up; stored, so that it is not asked again
            out = f["metrics"].get("outcome") or {"result": "unknown", "basis": [], "tried": "none"}
            if f["id"] in part and not out.get("tried"):
                out = {**out, "tried": "part"}
                if t0 == start:
                    out.pop("since", None)
            db.set_security_outcome(f["id"], out)
            checked += 1
    return {"checked": checked, "errors": errors[:5]}
