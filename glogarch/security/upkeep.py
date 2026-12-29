# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Rule upkeep (added 1.60): every rule with what it found, what people said about it and what it costs, and
which ones deserve a look. Reads this tool's own database only; nothing is asked of Graylog."""
from __future__ import annotations

from datetime import datetime, timedelta

from glogarch.core.config import SecurityConfig
from glogarch.security.coverage import detector_rows, recent_coverage
from glogarch.security.runner import parse_db_ts

DAYS = 30
MANY = 100                  # incidents in DAYS days
MIN_JUDGED = 5              # answers people gave before their share means something
HARMLESS_PCT = 80
SLOW_MS = 5000              # one query
OBSERVE_DAYS = 14           # long enough in observe mode to decide
# what a row is told, the most urgent first
ADVICE = ("error", "harmless", "many", "slow", "decide", "quiet")


def _advice(r: dict, since: datetime) -> list[str]:
    if not r["enabled"]:
        return []
    born = parse_db_ts(r["created_at"])
    out = []
    if r["error"]:
        out.append("error")
    if r["judged"] >= MIN_JUDGED and r["harmless"] * 100 >= HARMLESS_PCT * r["judged"]:
        out.append("harmless")
    if r["incidents"] >= MANY:
        out.append("many")
    if (r["ms"] or 0) >= SLOW_MS:
        out.append("slow")
    if r["mode"] == "observe" and born and born <= since + timedelta(days=DAYS - OBSERVE_DAYS):
        out.append("decide")
    # a built-in detection that is quiet has nothing to say; a rule somebody added may have the wrong fields
    if r["kind"] != "builtin" and born and born <= since and r["last_run_at"] \
            and (parse_db_ts(r["last_hit"]) or datetime.min) < since:
        out.append("quiet")
    return out


def upkeep(db, cfg: SecurityConfig, now: datetime | None = None) -> dict:
    now = now or datetime.utcnow()
    since = now - timedelta(days=DAYS)
    seen = db.rule_upkeep(since)
    cov, ran, at = recent_coverage(db)
    none = {"incidents": 0, "open": 0, "judged": 0, "harmless": 0, "ignored": 0, "observed": 0, "last_hit": ""}
    rows: list[dict] = []

    def add(det, kind, title, enabled, mode, **kw):
        r = {"detector": det, "kind": kind, "title": title, "enabled": bool(enabled), "mode": mode,
             "ms": None, "queries": None, "error": "", "created_at": "", "last_run_at": "", "shared": 0,
             **none, **seen.get(det, {}), **kw}
        r["advice"] = _advice(r, since)
        rows.append(r)

    built = detector_rows(cfg)
    for d in built:
        mine = [c for c in cov if c["probe"] == d["probe"]]
        took = [c["ms"] for c in mine if c["ms"] is not None]
        bad = [c["error"] for c in mine if c["error"]]
        add(d["id"], "builtin", "", d["enabled"], "active", ms=sum(took) if took and d["enabled"] else None,
            queries=len(mine) if d["enabled"] else None,
            error=bad[0] if bad and len(bad) == len(mine) else "", last_run_at=at or "",
            shared=sum(1 for x in built if x["enabled"] and x["probe"] == d["probe"] and x["id"] != d["id"]))
    for kind, rules in (("corr", db.list_corr_rules()), ("sigma", db.list_sigma_rules())):
        for x in rules:
            det = f"{kind}:{x['id']}"
            last = max(filter(None, (seen.get(det, {}).get("last_hit"), x.get("last_hit_at"))), default="")
            add(det, kind, x["title"], x["enabled"], x.get("mode") or "active", ms=x.get("last_ms"),
                queries=x.get("last_queries") if kind == "corr" else 1,
                error=(x.get("last_error") or "") or ((x.get("error") or "") if kind == "sigma" else ""),
                created_at=x.get("created_at") or "", last_run_at=x.get("last_run_at") or "", last_hit=last)
    order = {a: i for i, a in enumerate(ADVICE)}
    rows.sort(key=lambda r: (order[r["advice"][0]] if r["advice"] else len(ADVICE), not r["enabled"],
                             -r["incidents"], r["detector"]))
    on = [r for r in rows if r["enabled"]]
    return {"rows": rows, "days": DAYS, "ran": ran,
            "counts": {a: sum(1 for r in rows if a in r["advice"]) for a in ADVICE},
            "enabled": len(on), "total": len(rows),
            # built-in detections share their queries, so those are added up per query and not per detection
            "ms": sum(c["ms"] or 0 for c in cov) + sum(r["ms"] or 0 for r in on if r["kind"] != "builtin"),
            "limits": {"many": MANY, "judged": MIN_JUDGED, "harmless": HARMLESS_PCT, "slow": SLOW_MS // 1000,
                       "observe": OBSERVE_DAYS, "quiet": DAYS}}
