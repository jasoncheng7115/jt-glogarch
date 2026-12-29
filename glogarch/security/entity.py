# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""One source or subject over time (added 1.50): its risk score now, how the score moved, and
everything jt-glogarch recorded about it in one timeline.

The score is kept once per local day (sec_risk_daily, the last analysis of the day wins), so a trend
exists only from the first analysis after the upgrade to 1.50: a day that was not recorded is a gap,
never a zero. Reads jt-glogarch's own database only; nothing is asked of Graylog.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from glogarch.core.config import Settings
from glogarch.core.database import ArchiveDB
from glogarch.security.detectors import rule_title
from glogarch.integrations.ipam_assets import inventory
from glogarch.security.risk import match_asset, score_entities, split_nameless
from glogarch.security.runner import parse_db_ts
from glogarch.security.threat_intel import matcher_for
from glogarch.security.vulns import host_vulns

RISK_DAYS = 30          # the window of the score that is recorded and shown by default
KEEP_ENTITIES = 500     # recorded per day, highest first
TREND_DAYS = 30
CHANGE_DAYS = 7
MAX_EVENTS = 300


def current_risk(settings: Settings, db: ArchiveDB, now: datetime | None = None, days: int = RISK_DAYS,
                 limit: int = 50) -> tuple[list[dict], list[dict]]:
    """(ranked entities, ALL incidents of the period), scored with age and history. Incidents that name an
    IDS signature are in the second list only (risk.split_nameless)."""
    now = now or datetime.utcnow()
    incs = db.security_incidents_since(now - timedelta(days=days), limit=20000)
    ranked = score_entities(split_nameless(incs)[0], db.list_security_assets(), db.latest_security_verdicts([i["id"] for i in incs]),
                            limit=limit, ti=matcher_for(settings, db), now=now, vulns=host_vulns(settings, db))
    return ranked, incs


def local_day(now: datetime) -> str:
    """The site's own calendar day of a naive UTC time (what the pages show)."""
    from datetime import timezone
    return now.replace(tzinfo=timezone.utc).astimezone().strftime("%Y-%m-%d")


def record_today(settings: Settings, db: ArchiveDB, now: datetime | None = None) -> None:
    now = now or datetime.utcnow()
    ranked, _ = current_risk(settings, db, now, limit=100000)
    db.record_risk_day(local_day(now), round(sum(r["score"] for r in ranked), 1), ranked[:KEEP_ENTITIES])


def trends(db: ArchiveDB, entities: list[str], now: datetime | None = None,
           days: int = TREND_DAYS) -> dict[str, dict]:
    """{entity: {points: [{day, score|None}], change: float|None}}. One point per calendar day; None =
    nothing was recorded that day. `change` = the newest record against the one CHANGE_DAYS earlier (or
    the nearest before it); None when no record is that old."""
    now = now or datetime.utcnow()
    labels = [local_day(now - timedelta(days=k)) for k in range(days - 1, -1, -1)]
    recorded, scores = db.risk_days(list(entities), labels[0])
    have = set(recorded)
    ref_day = local_day(now - timedelta(days=CHANGE_DAYS))
    older = [d for d in recorded if d <= ref_day]
    out = {}
    for e in entities:
        mine = scores.get(e, {})
        pts = [{"day": d, "score": round(mine.get(d, 0.0), 1) if d in have else None} for d in labels]
        change = None
        if older and recorded:
            change = round(mine.get(recorded[-1], 0.0) - mine.get(older[-1], 0.0), 1)
        out[e] = {"points": pts, "change": change}
    return out


def _ev(at, kind: str, **kw) -> dict | None:
    return {"at": str(at), "kind": kind, **kw} if at else None


def timeline(incidents: list[dict], analyses: dict[int, list[dict]], cases: dict[int, list[dict]],
             case_rows: dict[int, dict], mentions: list[dict], observed: list[dict],
             logins: list[tuple[str, dict]]) -> list[dict]:
    """Every recorded event of one entity, newest first. Pure."""
    ev: list[dict | None] = []
    for i in incidents:
        base = {"incident": i["id"], "detector": i["detector"], "title": rule_title(i["detector"], i.get("metrics")),
                "severity": i["severity"]}
        ev.append(_ev(i.get("first_seen"), "opened", **base, status=i.get("status")))
        a, b = parse_db_ts(i.get("first_seen")), parse_db_ts(i.get("last_seen"))
        if a and b and (b - a).total_seconds() >= 3600:
            ev.append(_ev(i.get("last_seen"), "last_seen", **base, runs=i.get("runs")))
        if i.get("status_at") and i.get("status") != "open":
            ev.append(_ev(i["status_at"], "status", **base, status=i["status"], by=i.get("status_by") or ""))
        for x in analyses.get(i["id"], []):
            if x.get("verdict"):
                ev.append(_ev(x.get("created_at"), "ai", **base, verdict=x["verdict"], confidence=x.get("confidence")))
        for c in cases.get(i["id"], []):
            full = case_rows.get(c["id"]) or {}
            ev.append(_ev(full.get("created_at"), "case", **base, case=c["id"], case_title=c.get("title") or "",
                          case_status=c.get("status") or ""))
    for i in mentions:
        ev.append(_ev(i.get("last_seen"), "mentioned", incident=i["id"], detector=i["detector"],
                      title=rule_title(i["detector"], i.get("metrics")), severity=i["severity"], entity=i["entity"]))
    for o in observed:
        ev.append(_ev(o.get("last_seen"), "observed", detector=o["detector"], severity=o["severity"], runs=o["runs"]))
    for what, p in logins:
        ev.append(_ev(p.get("first_seen"), "login_first", other=p[what], server=p.get("server")))
    seen, out = set(), []
    for e in sorted((e for e in ev if e), key=lambda e: e["at"], reverse=True):
        k = (e["kind"], e.get("case")) if e["kind"] == "case" else None      # one case holds several incidents
        if k and k in seen:
            continue
        seen.add(k)
        out.append(e)
    return out


def _host(settings: Settings, db: ArchiveDB, name: str, inv, vulns,
          ours: bool = False) -> dict | None:
    """What jt-ipam and Wazuh know about a host: device type, agent, open vulnerabilities (1.59)."""
    import ipaddress
    try:
        outside = ipaddress.ip_address(name).is_global and not ours
        kind = "ip"
    except ValueError:
        kind, outside = "host", True
    out = inv.describe(kind, name) if inv else {}
    # an account name is no host and an attacker's address is not ours: "no agent" is said of a device jt-ipam
    # knows, an asset, or an internal address
    if out.get("agent") == "none" and outside and not out.get("device"):
        out = {}
    v = vulns.of(name) if vulns else None
    if v:
        server = settings.get_server(settings.security.server or None).name
        out = {**out, "vulns": {**v, "since": (db.vuln_state(server) or {}).get("since", ""),
                                "list": db.host_vuln_list(server, v["host"])}}
    return out if any(out.values()) else None


def entity_view(settings: Settings, db: ArchiveDB, value: str, now: datetime | None = None,
                days: int = 90) -> dict:
    now = now or datetime.utcnow()
    since = now - timedelta(days=days)
    incs = db.entity_incidents(value, since)
    # the stored spelling (an account is matched whatever its letter case)
    name = incs[0]["entity"] if incs else value
    assets, ti = db.list_security_assets(), matcher_for(settings, db)
    inv = inventory(settings, db)
    vulns = host_vulns(settings, db, inv)
    ids = [i["id"] for i in incs]
    recent = [i for i in incs if (parse_db_ts(i.get("last_seen")) or datetime.min) >= now - timedelta(days=RISK_DAYS)]
    scored = score_entities([{**i, "entity": name} for i in recent], assets, db.latest_security_verdicts(ids),
                            limit=1, ti=ti, now=now, closed_only=True, vulns=vulns)
    row = scored[0] if scored else None
    from_sources, accounts = db.entity_logins(value)
    cases = db.cases_for_incidents(ids)
    case_rows = {}
    for cid in {c["id"] for cs in cases.values() for c in cs}:
        c = db.get_security_case(cid)
        if c:
            case_rows[cid] = c
    asset = match_asset(name, assets)
    events = timeline(incs, {i: db.list_security_analyses(i) for i in ids[:50]}, cases, case_rows,
                      db.entity_mentions(value, since), db.entity_observed(value),
                      [("source", p) for p in from_sources] + [("account", p) for p in accounts])
    m = next((i["metrics"] for i in incs if (i.get("metrics") or {}).get("ipam")), {})
    person = next((i["metrics"]["person"] for i in incs if (i.get("metrics") or {}).get("person")), None)
    tr = trends(db, [name], now, days=TREND_DAYS)[name]
    return {
        "entity": name, "days": days,
        "entity_field": incs[0].get("entity_field", "") if incs else "",
        "score": row["score"] if row and row["open"] else 0.0,
        # what a closed history alone would add: said apart, not mixed into the ranking score
        "history_score": row["score"] if row and not row["open"] else 0.0,
        "parts": row["parts"] if row else [],
        "trend": tr["points"], "change": tr["change"],
        "open": sum(1 for i in incs if i["status"] != "closed"), "incidents": len(incs),
        "external": incs[0].get("external") if incs else None,
        "max_severity": row["max_severity"] if row else None,
        "asset": {k: asset.get(k) for k in ("id", "kind", "value", "name", "criticality", "owner", "notes")} if asset else None,
        "threat_intel": ti.describe(name) if ti else [],
        "ipam": m.get("ipam"), "person": person,
        "host": _host(settings, db, name, inv, vulns, ours=bool(asset)),
        "login_sources": from_sources, "login_accounts": accounts,
        "events": events[:MAX_EVENTS], "events_total": len(events),
        "recent": incs,          # for the caller's Graylog link; not part of the answer
    }
