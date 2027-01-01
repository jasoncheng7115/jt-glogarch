# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Daily security briefing (added 1.50): what to look at first this morning.

The last 24 hours against the 7 days before them, the incidents that wait for a person, the sources
or subjects with the highest risk and WHY, and the hosts that stopped sending. Like the weekly
summary it reads jt-glogarch's own database only, and its title says so when the analysis did not
run: "nothing found" from an analysis that did not run must not read as good news.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from glogarch.core.config import Settings
from glogarch.core.database import ArchiveDB
from glogarch.security import blocking
from glogarch.security.detectors import rule_title
from glogarch.security.digest import server_name
from glogarch.security.entity import current_risk, trends
from glogarch.security.runner import parse_db_ts

HOURS = 24
COMPARE_DAYS = 7
TOP = 3
LIST = 5
WAITING_VERDICTS = ("malicious", "suspicious")


def _at(row: dict, key: str) -> datetime:
    return parse_db_ts(row.get(key)) or datetime.min


def _waiting(open_rows: list[dict], verdicts: dict[int, dict]) -> list[dict]:
    """Open incidents nobody acknowledged that a person should decide on: high severity, or read as
    malicious/suspicious by the AI analysis. Malicious first, then severity, then the newest. The same
    detection on the same subject is one row with `times`, so a recurring one does not fill the list."""
    order = {"high": 0, "medium": 1, "low": 2}
    rows = []
    for i in open_rows:
        v = (verdicts.get(i["id"]) or {}).get("verdict")
        if i.get("status") == "open" and (i["severity"] == "high" or v in WAITING_VERDICTS):
            rows.append({"id": i["id"], "detector": i["detector"], "title": rule_title(i["detector"], i.get("metrics")),
                         "entity": i["entity"], "severity": i["severity"], "verdict": v, "last_seen": i["last_seen"]})
    rows.sort(key=lambda r: str(r["last_seen"]), reverse=True)
    rows.sort(key=lambda r: (r["verdict"] != "malicious", order.get(r["severity"], 3)))
    one: dict[tuple, dict] = {}
    for r in rows:
        one.setdefault((r["detector"], r["entity"]), {**r, "times": 0})["times"] += 1
    return list(one.values())


def _reason(row: dict) -> dict:
    """The one incident that adds most to a score, with what multiplied it."""
    p = max(row["parts"], key=lambda x: x["points"])
    return {"detector": p["detector"], "title": p.get("title"), "incident": p["incident"], "points": p["points"],
            "factors": [f for f in p["factors"] if f["k"] not in ("severity", "ai_held")]}


def build_briefing(settings: Settings, db: ArchiveDB, now: datetime | None = None) -> dict:
    now = now or datetime.utcnow()
    since, before = now - timedelta(hours=HOURS), now - timedelta(hours=HOURS, days=COMPARE_DAYS)
    ranked, incs = current_risk(settings, db, now, limit=TOP)      # 30 days: covers the comparison too
    new = [i for i in incs if _at(i, "first_seen") >= since]
    by_sev = {s: sum(1 for i in new if i["severity"] == s) for s in ("high", "medium", "low")}
    # the comparison needs days on which the analysis was running: a site that started it on Tuesday
    # has no Monday to compare with
    first_run = parse_db_ts(db.first_security_run())
    days = min(COMPARE_DAYS, int((since - first_run).total_seconds() // 86400)) if first_run else 0
    usual = None
    if days >= 1:
        start = max(before, since - timedelta(days=days))
        usual = round(sum(1 for i in incs if start <= _at(i, "first_seen") < since) / days, 1)
    dets: dict[str, dict] = {}
    for i in new:
        d = dets.setdefault(i["detector"], {"detector": i["detector"], "count": 0, "title": None})
        d["count"] += 1
        d["title"] = rule_title(i["detector"], i.get("metrics")) or d["title"]
    waiting = _waiting([i for i in incs if i["status"] != "closed"], db.latest_security_verdicts([i["id"] for i in incs]))
    silent = sorted({i["entity"] for i in incs if i["detector"] == "source_silent" and i["status"] != "closed"
                     and _at(i, "last_seen") >= since})
    moved = trends(db, [r["entity"] for r in ranked], now)
    top = [{"entity": r["entity"], "score": r["score"], "change": moved[r["entity"]]["change"],
            "incidents": r["open"], "asset": (r.get("asset") or {}).get("name") or None, "why": _reason(r)}
           for r in ranked]
    runs = [r for r in db.list_security_runs(limit=2000) if _at(r, "started_at") >= since]
    good = [_at(r, "started_at") for r in runs if r.get("status") in ("ok", "partial")]
    open_counts = db.open_security_counts()
    back = db.last_retro("feeds")
    at = parse_db_ts(back["ran_at"]) if back else None
    lookback = {"found": back["found"], "at": at.replace(tzinfo=timezone.utc).astimezone().strftime("%m-%d %H:%M")} \
        if at and at >= since and back["found"] else None
    last = next((h for h in db.list_hunts(5) if h["status"] == "ok" and h["findings"]
                 and _at(h, "ran_at") >= since), None)
    blocks = blocking.waiting(db, now) if settings.security.block_enabled else []
    return {
        "settled": db.settled_counts(since).get("auto", 0),
        "lookback": lookback,
        "blocks": {"total": len(blocks), "values": [b["value"] for b in blocks[:LIST]]} if blocks else None,
        "hunt": {"findings": last["findings"], "titles": [
            f["title"] for f in db.get_hunt(last["id"])["result"]["findings"][:LIST]]} if last else None,
        "since": since.isoformat(), "until": now.isoformat(), "hours": HOURS,
        "enabled": settings.security.enabled,
        "new": by_sev, "new_total": sum(by_sev.values()), "usual_per_day": usual, "usual_days": days,
        "top_detectors": sorted(dets.values(), key=lambda x: (-x["count"], x["detector"]))[:LIST],
        "open": {s: int(open_counts.get(s, 0)) for s in ("high", "medium", "low")},
        "waiting": waiting[:LIST], "waiting_total": sum(w["times"] for w in waiting),
        "risk_top": top, "silent": silent[:LIST], "silent_total": len(silent),
        "runs": {s: sum(1 for r in runs if r.get("status") == s) for s in ("ok", "partial", "error", "skipped")},
        "runs_total": len(runs),
        "last_good_age_h": round((now - max(good)).total_seconds() / 3600, 1) if good else None,
    }


async def send_briefing(settings: Settings, db: ArchiveDB) -> dict:
    from glogarch.notify.sender import notify_security_briefing
    d = build_briefing(settings, db)
    await notify_security_briefing(d, server_name(settings))
    return d


