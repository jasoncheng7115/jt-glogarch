# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""The same queries over an earlier period of the same length: what is more, fewer, new or gone.

No model takes part: both periods are asked of Graylog with the answer's own recorded query, and the
figures are compared here. A value counts as new only when the earlier list was read to its end;
otherwise it is "not among the earlier top N", which is what is actually known.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from glogarch.ai import charts as C
from glogarch.ai import graylog_tools as G

DAYS = (1, 7, 28)
ROWS = 100            # values of a list compared
ROWS_BEFORE = 1000    # values read of the earlier period, so "new" can be told from "further down"
SHOWN = 30


def _iso(v: str) -> datetime:
    d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def shifted(rng: dict, days: int) -> dict:
    def f(d):
        return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    return {k: f(_iso(rng[k]) - timedelta(days=days)) for k in ("from", "to")}


def change(now: float, before: float) -> float | None:
    """Percent, None when there was nothing before."""
    return None if not before else round((now - before) * 100.0 / before, 1)


def _keys(data: dict, n: int) -> dict[tuple, float]:
    """Row keys -> first metric. A row of an aggregation is a list: the group values, then the metrics."""
    out: dict[tuple, float] = {}
    for r in data.get("rows") or []:
        vals = list(r.values()) if isinstance(r, dict) else list(r)
        key = tuple(str(v) for v in vals[:n])
        if len(vals) > n:
            out[key] = C._num(vals[n])
    return out


def rows_of(now: dict[tuple, float], before: dict[tuple, float], before_complete: bool, now_complete: bool) -> list[dict]:
    out = [{"key": list(k), "now": v, "before": before.get(k), "pct": change(v, before[k]) if k in before else None,
            "state": "both" if k in before else ("new" if before_complete else "not_listed")} for k, v in now.items()]
    if now_complete:
        out += [{"key": list(k), "now": None, "before": v, "pct": None, "state": "gone"}
                for k, v in before.items() if k not in now]
    order = {"new": 0, "not_listed": 0, "both": 1, "gone": 1}
    out.sort(key=lambda r: (order[r["state"]], -abs((r["now"] or 0) - (r["before"] or 0))))
    return out


async def run(spec: dict, ctx, days: int) -> dict:
    """One chart of an answer, now and `days` earlier. {"ok": False, "error"} when Graylog refused."""
    if days not in DAYS:
        return {"ok": False, "error": "Unknown period"}
    r_now, r_before = spec["range"], shifted(spec["range"], days)
    fields = [C._group_field(g) for g in spec.get("group_by") or [] if C._group_field(g) != "timestamp"]
    total = {**spec, "kind": "number", "group_by": [], "metrics": ["count"]}
    a, b = await C.run_spec(total, ctx, r_now), await C.run_spec(total, ctx, r_before)
    for x in (a, b):
        if not x["ok"]:
            return {"ok": False, "error": x["error"]}
    out = {"ok": True, "id": spec["id"], "query": spec.get("query") or "*", "range": r_now, "before_range": r_before,
           "now": a["count"], "before": b["count"], "pct": change(a["count"], b["count"]), "fields": fields,
           "metric": "", "rows": [], "more": 0, "before_empty": False, "before_complete": True}
    if not b["count"]:
        # nothing matched then: did Graylog hold anything at all for that time (index retention, an outage)?
        everything = await C.run_spec({**total, "query": "*"}, ctx, r_before)
        out["before_empty"] = bool(everything["ok"] and not everything["count"])
    if not fields:
        return out
    metric = (spec.get("metrics") or ["count"])[0]
    out["metric"] = metric

    def top(n: int) -> dict:
        per = [n] + [max(1, min(20, G.AGG_MAX_ROWS // (n * 20 ** k))) for k in range(len(fields) - 1)]
        return {**spec, "kind": "table", "group_by": [f"{f}:{k}" for f, k in zip(fields, per)], "metrics": [metric],
                "sort": "", "limit": None}
    da, db = await C.run_spec(top(ROWS), ctx, r_now), await C.run_spec(top(ROWS_BEFORE), ctx, r_before)
    for x in (da, db):
        if not x["ok"]:
            return {**out, "rows_error": x["error"]}
    n = len(fields)
    ka, kb = _keys(da, n), _keys(db, n)
    # one field: the list is complete when it is shorter than what was asked for. Several fields: each
    # level has its own limit, so completeness cannot be read from the row count
    out["before_complete"] = n == 1 and len(kb) < ROWS_BEFORE
    rows = rows_of(ka, kb, out["before_complete"], n == 1 and len(ka) < ROWS)
    out["rows"], out["more"] = rows[:SHOWN], max(0, len(rows) - SHOWN)
    return out
