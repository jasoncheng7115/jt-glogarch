# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Runs the correlation rules in a security analysis, the backtest of a rule, and the example rules
(added 1.49).

Observe mode: what a rule in it finds is kept in `sec_observed` and shown beside the rule. It opens no
incident, notifies nobody and is not given to the AI, so a new rule can be watched on real events first.
New rules start in it.

Backtest: the same evaluation over past days, one day at a time, on request only. It stops at its query
and time limits and says how far it got; between days it waits while Graylog is under pressure.
"""
from __future__ import annotations

import asyncio
import threading
import time
from dataclasses import dataclass, field as dfield
from datetime import datetime, timedelta, timezone

from glogarch.security import correlation as C
from glogarch.security.engine import build_query, is_external
from glogarch.utils.logging import get_logger

log = get_logger("security.correlation")

OVERLAP_MIN = 10             # a message can reach Graylog later than its own time
CATCH_UP_HOURS = 24          # after a gap (service stopped, Graylog down)
BACKTEST_DAYS = (7, 30, 90)
BACKTEST_QUERIES = 3000
BACKTEST_SECONDS = 1200
BACKTEST_CANDIDATES = 50     # per day
SIGMA_GROUPS = 200           # entities per hour bucket and day of a Sigma backtest
TOP_ENTITIES = 20
SAMPLES = 20
PRESSURE_WAIT = 15           # seconds between two looks at a loaded Graylog
PRESSURE_MAX = 300


def _utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


async def run_rules(db, server: str, rules: list[dict], fetch, fetch_events, now: datetime, *, window_minutes: int,
                    exclude: str = "", nets=None, budget: int = C.RUN_BUDGET) -> dict:
    """One analysis run over the enabled rules, the ones that waited longest first.
    {findings, observed, queries, errors}; each rule's own result is stored on it. `now` = naive UTC."""
    from glogarch.core.database import _dt_to_str
    from glogarch.security.runner import parse_db_ts
    out: dict = {"findings": [], "observed": [], "queries": 0, "errors": []}
    b = C.Budget(budget)
    for r in sorted(rules, key=lambda r: (r.get("last_run_at") or "", r["id"])):
        rule, t_start, before = r["rule"], time.monotonic(), b.used
        last = parse_db_ts(r.get("last_until"))
        since = max(now - timedelta(hours=CATCH_UP_HOURS),
                    (last - timedelta(minutes=OVERLAP_MIN)) if last else now - timedelta(minutes=window_minutes))
        res = {"count": None, "error": "", "note": "", "until": None}
        try:
            ev = await C.evaluate(rule, fetch, fetch_events, _utc(since), _utc(now), exclude=exclude,
                                  used=db.corr_state(r["id"], server), budget=b)
            res.update(count=len(ev.hits), note="; ".join(dict.fromkeys(ev.notes))[:500], until=_dt_to_str(now))
            for h in ev.hits:
                f = {"detector": f"corr:{r['id']}", "entity": h.entity, "entity_field": rule["by"],
                     "severity": rule["severity"], "metrics": C.metrics_of(rule, h),
                     "external": is_external(h.key, nets), "query": C.events_query(rule, h, exclude)}
                out["observed" if r.get("mode") != "active" else "findings"].append(f)
            db.save_corr_state(r["id"], server, {h.key: h.completions[-1].used for h in ev.hits}, now)
        except C.BudgetReached:
            # its time range stays open: the next run starts with this rule and reads what is missing
            res["error"] = f"Not evaluated in this run: the limit of {budget} queries for correlation rules was reached"
        except Exception as e:
            res["error"] = str(e)[:400] or type(e).__name__
        res["ms"] = int((time.monotonic() - t_start) * 1000)
        res["queries"] = b.used - before
        if res["error"]:
            out["errors"].append(f"correlation rule {r['id']}: {res['error'][:200]}")
        db.record_corr_result(r["id"], res)
    out["queries"] = b.used
    return out


# --- backtest -------------------------------------------------------------------

@dataclass
class Backtest:
    detector: str
    days: int
    by: str = ""
    started: float = dfield(default_factory=time.time)
    done_days: int = 0
    status: str = "running"          # running | done | error | cancelled
    waiting: bool = False
    error: str = ""
    result: dict | None = None
    cancel: threading.Event = dfield(default_factory=threading.Event)

    def view(self) -> dict:
        return {"detector": self.detector, "days": self.days, "by": self.by, "done_days": self.done_days,
                "status": self.status, "waiting": self.waiting, "error": self.error, "result": self.result,
                "seconds": round(time.time() - self.started, 1) if self.status == "running" else None}


def day_ranges(now: datetime, days: int) -> list[tuple[datetime, datetime, str]]:
    """The last `days` calendar days in the server's time zone, oldest first; today ends now."""
    local = now.astimezone()
    out = []
    for k in range(days - 1, -1, -1):
        d = (local - timedelta(days=k)).date()
        a = datetime(d.year, d.month, d.day).astimezone()
        n = d + timedelta(days=1)
        b = datetime(n.year, n.month, n.day).astimezone()
        out.append((a.astimezone(timezone.utc), min(b.astimezone(timezone.utc), now), d.isoformat()))
    return out


def episodes(times: list[int], gap_ms: int) -> list[int]:
    """The start of each incident these findings would become: one is joined to an open incident
    while no more than the reopen time passes."""
    out: list[int] = []
    last = None
    for t in sorted(times):
        if last is None or t - last > gap_ms:
            out.append(t)
        last = t
    return out


def _naive(ms: int) -> str:
    """UTC without an offset, like every stored time the page reads."""
    return C.from_ms(ms).replace(tzinfo=None).isoformat(timespec="seconds")


def summarize(per_day: list[dict], hits: dict[str, list[int]], samples: list[dict], reopen_hours: float) -> dict:
    """The figures of a backtest from {entity: completion times}."""
    gap = int(reopen_hours * 3600000)
    index = {d["day"]: d for d in per_day}
    incidents = 0
    ents = []
    for e, ts in hits.items():
        ep = episodes(ts, gap)
        incidents += len(ep)
        for t in ep:
            day = C.from_ms(t).astimezone().date().isoformat()
            if day in index:
                index[day]["incidents"] += 1
        ents.append({"entity": e, "hits": len(ts), "incidents": len(ep), "first": _naive(min(ts)),
                     "last": _naive(max(ts))})
    ents.sort(key=lambda x: (-x["hits"], x["entity"]))
    covered = sum(1 for d in per_day if d["read"])
    return {"per_day": per_day, "hits": sum(len(t) for t in hits.values()), "incidents": incidents,
            "entities": len(ents), "top": ents[:TOP_ENTITIES], "samples": samples[-SAMPLES:][::-1],
            "days_read": covered, "per_day_avg": round(incidents / covered, 2) if covered else 0}


async def _wait_for_graylog(bt: Backtest, pressure) -> None:
    """Holds the backtest while Graylog is short of memory; gives up after PRESSURE_MAX seconds."""
    t0 = time.monotonic()
    while not bt.cancel.is_set():
        reason = await pressure()
        bt.waiting = bool(reason)
        if not reason:
            return
        if time.monotonic() - t0 > PRESSURE_MAX:
            raise RuntimeError(f"Stopped: Graylog stayed under load ({reason})")
        await asyncio.sleep(PRESSURE_WAIT)


async def backtest_corr(bt: Backtest, rule: dict, fetch, fetch_events, pressure, now: datetime, *, exclude: str = "",
                        reopen_hours: float = 24) -> dict:
    t0 = time.monotonic()
    b = C.Budget(BACKTEST_QUERIES)
    per_day, hits, samples, used, notes = [], {}, [], {}, []
    stopped = ""
    for a, z, day in day_ranges(now, bt.days):
        row = {"day": day, "hits": 0, "incidents": 0, "read": False}
        per_day.append(row)
        if stopped or bt.cancel.is_set():
            continue
        if time.monotonic() - t0 > BACKTEST_SECONDS:
            stopped = f"Stopped after {BACKTEST_SECONDS // 60} minutes"
            continue
        await _wait_for_graylog(bt, pressure)
        if bt.cancel.is_set():
            continue
        try:
            ev = await C.evaluate(rule, fetch, fetch_events, a, z, exclude=exclude, used=used, budget=b,
                                  max_candidates=BACKTEST_CANDIDATES)
        except C.BudgetReached:
            stopped = f"Stopped after {BACKTEST_QUERIES} queries"
            continue
        row["read"] = True
        for h in ev.hits:
            used[h.key] = h.completions[-1].used
            hits.setdefault(h.entity, []).extend(c.at for c in h.completions)
            row["hits"] += len(h.completions)
            m = C.metrics_of(rule, h)
            samples.append({"entity": h.entity, "at": m["corr_to"], "steps": m["corr_steps"]})
        notes += [f"{day}: {n}" for n in ev.notes]
        bt.done_days += 1
    samples.sort(key=lambda s: s["at"])
    return {**summarize(per_day, hits, samples, reopen_hours), "queries": b.used, "stopped": stopped,
            "seconds": round(time.monotonic() - t0, 1), "notes": list(dict.fromkeys(notes))[:10]}


async def backtest_sigma(bt: Backtest, rule: dict, fetch_buckets, pressure, now: datetime, *, exclude: str = "",
                         reopen_hours: float = 24) -> dict:
    """A Sigma rule: events per entity and hour; an hour with at least the threshold is a finding.
    The analysis looks at overlapping windows, so a burst across the full hour can be missed here."""
    t0 = time.monotonic()
    per_day, hits, samples, notes, queries, stopped = [], {}, [], [], 0, ""
    need = max(1, int(rule.get("threshold") or 1))
    q = build_query(rule["query"], exclude)
    for a, z, day in day_ranges(now, bt.days):
        row = {"day": day, "hits": 0, "incidents": 0, "read": False}
        per_day.append(row)
        if stopped or bt.cancel.is_set():
            continue
        if time.monotonic() - t0 > BACKTEST_SECONDS:
            stopped = f"Stopped after {BACKTEST_SECONDS // 60} minutes"
            continue
        await _wait_for_graylog(bt, pressure)
        if bt.cancel.is_set():
            continue
        queries += 1
        rows = await fetch_buckets(q, rule["group_by"], "1h", a, z, SIGMA_GROUPS)
        row["read"] = True
        per_hour: dict[str, int] = {}
        for bucket, ent, n in rows:
            per_hour[bucket] = per_hour.get(bucket, 0) + 1
            if n < need:
                continue
            t = C.ms(datetime.fromisoformat(bucket.replace("Z", "+00:00")))
            hits.setdefault(ent, []).append(t)
            row["hits"] += 1
            samples.append({"entity": ent, "at": C.from_ms(t).strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "steps": [{"name": rule["title"], "count": n}]})
        if any(n >= SIGMA_GROUPS for n in per_hour.values()):
            notes.append(f"{day}: more than {SIGMA_GROUPS} entities in one hour, the ones with fewest events were not read")
        bt.done_days += 1
    samples.sort(key=lambda s: s["at"])
    return {**summarize(per_day, hits, samples, reopen_hours), "queries": queries, "stopped": stopped,
            "seconds": round(time.monotonic() - t0, 1), "notes": notes[:10]}


# --- example rules --------------------------------------------------------------

def templates(fm) -> list[dict]:
    """Starting points written with this site's own fields and queries (security.field_map)."""
    fail, ok, acct, peer = fm.q_auth_failure, fm.q_auth_success, fm.account, fm.peer[0]
    host = fm.host
    ids_peer, waf_peer = fm.field("source_ip", True), fm.waf_peer[0]
    raw = [
        {"id": "fail_then_ok", "title": "Many login failures, then a successful login", "severity": "high", "by": acct,
         "window": 60, "tags": ["attack.t1110", "attack.t1078"],
         "steps": [{"name": "Login failures", "query": fail, "count": 10},
                   {"name": "Successful login", "query": ok, "within": 30}]},
        {"id": "spray_then_ok", "title": "One source tries many accounts, then gets in", "severity": "high", "by": peer,
         "window": 120, "tags": ["attack.t1110.003", "attack.t1078"],
         "steps": [{"name": "Failures on different accounts", "query": fail, "count": 5,
                    "distinct": {"field": acct, "count": 5}},
                   {"name": "Successful login", "query": ok, "within": 60}]},
        {"id": "ids_then_login", "title": "An intrusion alert, then a login from the same address", "severity": "high",
         "by": peer, "window": 240, "tags": ["attack.t1190", "attack.t1078"],
         "steps": [{"name": "Intrusion alert that was let through", "query": fm.q_ids_passed, "by": ids_peer},
                   {"name": "Successful login", "query": ok}]},
        {"id": "web_and_ids", "title": "Web attack and intrusion alert from one address", "severity": "medium",
         "by": waf_peer, "window": 60, "order": "any", "tags": ["attack.t1190"],
         "steps": [{"name": "Web attack requests", "query": fm.q_web_attack, "count": 5},
                   {"name": "Intrusion alert that was let through", "query": fm.q_ids_passed, "by": ids_peer}]},
        {"id": "many_hosts", "title": "One account logs in to many hosts", "severity": "medium", "by": acct, "window": 30,
         "tags": ["attack.t1021", "attack.t1078"],
         "steps": [{"name": "Successful logins on different hosts", "query": ok,
                    "distinct": {"field": host, "count": 5}}]},
    ]
    out = []
    for t in raw:
        tid = t.pop("id")
        try:
            out.append({"id": tid, **C.normalize(t)})
        except C.CorrelationError as e:        # a site's own query without a field: leave that example out
            log.info("Example correlation rule not offered", template=tid, reason=str(e))
    return out
