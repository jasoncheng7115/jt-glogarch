# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Which detections run and what they saw: shared by the Security page, the
ATT&CK view and the weekly digest (moved out of web/routes/security.py in 1.32)."""
from __future__ import annotations

from datetime import datetime, timedelta

from glogarch.core.config import SecurityConfig
from glogarch.security import decoys as lures
from glogarch.security.detectors import DETECTORS
from glogarch.security.fieldmap import FieldMap
from glogarch.security.runner import parse_db_ts


def detector_rows(cfg: SecurityConfig) -> list[dict]:
    out = []
    fm = FieldMap.from_config(cfg.field_map)
    probes = fm.probes()
    traps = lures.usable(cfg.decoys)
    for d in DETECTORS:
        s = cfg.detectors.get(d.id) or {}
        p = probes[d.probe]
        default_ex = fm.exclude_default(d.exclude, d.id)
        out.append({
            "id": d.id,
            "enabled": bool(s.get("enabled", d.default_enabled)),
            "min_count": int(s.get("min_count") or d.min_count),
            "default_min_count": d.min_count,
            # WAF scans (1.35): blocked scans below this stay low; 0 = not applicable
            "blocked_min_count": int(s.get("blocked_min_count") or d.blocked_min_count) if d.blocked_min_count else 0,
            "default_blocked_min_count": d.blocked_min_count,
            "exclude": s["exclude"] if "exclude" in s else default_ex,
            "default_exclude": default_ex,
            "probe": d.probe,
            "query": p.query or lures.shown_query(d.id, traps, fm),
            "fields": list(p.fields),
            # a decoy: silence is what is expected of it, and without a name nothing is asked
            "decoys": lures.count_for(d.id, traps),
        })
    return out


def recent_coverage(db, hours: int = 24) -> tuple[list[dict], bool, str | None]:
    """Coverage merged over the finished runs of the last `hours`: a probe field
    counts its events across them, and is an error only if it failed in all.
    One quiet hour (no WAF traffic at 3 am) must not read as "no data"."""
    since = datetime.utcnow() - timedelta(hours=hours)
    runs = [r for r in db.list_security_runs(limit=500) if r["status"] in ("ok", "partial")
            and (parse_db_ts(r.get("started_at")) or datetime.min) >= since]
    merged: dict[tuple, dict] = {}
    for r in runs:
        for c in r.get("coverage") or []:
            m = merged.setdefault((c.get("probe"), c.get("field")),
                                  {"probe": c.get("probe"), "field": c.get("field"), "events": 0, "missing": 0,
                                   "error": "", "ok_runs": 0, "err_runs": 0, "ms": []})
            if c.get("ms") is not None:         # runs before 1.60 did not measure it
                m["ms"].append(int(c["ms"]))
            if c.get("error"):
                m["err_runs"] += 1
                m["error"] = c["error"]
            else:
                m["ok_runs"] += 1
                m["events"] += int(c.get("events") or 0)
                m["missing"] += int(c.get("missing") or 0)
    out = []
    for m in merged.values():
        if m["ok_runs"]:
            m["error"] = ""
        out.append({k: m[k] for k in ("probe", "field", "events", "missing", "error")}
                   | {"ms": round(sum(m["ms"]) / len(m["ms"])) if m["ms"] else None})
    return out, bool(runs), (runs[0].get("finished_at") if runs else None)
