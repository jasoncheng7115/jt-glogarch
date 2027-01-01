# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Quick check between two full runs (added 1.67). OFF by default.

A full run asks every detection and looks back over a long window, so a password attack can be an hour
old when it is reported. The quick check asks only the detections that mean "under attack now", over the
last few minutes, every few minutes.

* The thresholds are the site's own, not scaled down to the short window: what reaches 20 failures in 15
  minutes is a stronger signal than 20 in an hour, so the quick check adds no finding a full run over the
  same records would not have made.
* A finding goes through the same suppressions, outcome lookup, incident and notification as one of a full
  run (security/runner.py), so an attack is one incident whichever of the two saw it first.
* It never replaces a full run: sec_runs, coverage, baselines, the failing alert and retention are left to
  it. Nothing is looked at before the first full run, which decides what is new.
* Only one of them runs at a time. The quick check gives way; a full run waits for it (QUICK_LIMIT).
* The AI analyses what it opened in a thread of its own, one incident at a time and at most
  `ai_auto_max_per_run` per hour: an attack from many addresses must not use up the model for hours.
"""
from __future__ import annotations

import asyncio
import threading
import time
from dataclasses import asdict
from datetime import datetime, timedelta, timezone

from glogarch.graylog.client import GraylogClient
from glogarch.graylog.system import SystemMonitor
from glogarch.ratelimit.limiter import RateLimiter
from glogarch.security import runner as R
from glogarch.security.detectors import DETECTORS
from glogarch.security.engine import run_detectors
from glogarch.security.graylog_fetch import make_fetch, make_group_fetch, make_pair_fetch, make_sum_fetch
from glogarch.utils.logging import get_logger

log = get_logger("security.fastlane")

QUICK_DETECTORS = ("auth_bruteforce", "auth_spray", "auth_multi_host", "auth_success_after_fail",
                   "ids_alert_passed", "waf_scanner", "ai_service_probe", "decoy_path", "decoy_used", "multi_attack")
MIN_MINUTES, MAX_MINUTES = 2, 30
MIN_WINDOW = 15             # minutes: records arrive late
AI_KEEP_HOURS = 6           # an analysis that could not start within this is dropped
AI_MAX_WAITING = 50


def clamp(minutes) -> int:
    return max(MIN_MINUTES, min(int(minutes or 5), MAX_MINUTES))


def minutes_of(cfg) -> int:
    """Minutes between two quick checks; 0 = none (off, or no more often than the full run)."""
    n = clamp(cfg.fast_minutes)
    return n if cfg.enabled and cfg.fast_enabled and n < int(cfg.interval_minutes) else 0


def window_of(cfg) -> int:
    """Two intervals, so that a check that was skipped leaves no gap; never more than a full run's window."""
    return min(max(MIN_WINDOW, clamp(cfg.fast_minutes) * 2), int(cfg.window_minutes))


def only_quick(detectors: dict | None) -> dict:
    """The site's detector settings with every other detection turned off."""
    out = dict(detectors or {})
    for d in DETECTORS:
        if d.id not in QUICK_DETECTORS:
            out[d.id] = {**(out.get(d.id) or {}), "enabled": False}
    return out


def run_quick_check(settings, db) -> dict:
    """One check, called by the scheduler's own thread. Returns what was stored about it."""
    cfg = settings.security
    if not minutes_of(cfg):
        return {"status": "off"}
    if not R.RUN_LOCK.acquire(blocking=False):
        # a full run is going: it asks the same and more
        log.debug("Quick check left out: a full run is going")
        _start_ai(settings, db)
        return {"status": "busy"}
    R.QUICK.set()
    try:
        out, changes = asyncio.run(_check(settings, db))
    finally:
        R.QUICK.clear()
        R.RUN_LOCK.release()
    _queue_ai(settings, changes)
    _start_ai(settings, db)
    return out


async def _check(settings, db) -> tuple[dict, list[dict]]:
    cfg, t0 = settings.security, time.monotonic()
    now = datetime.utcnow().replace(microsecond=0)
    out = {"server": cfg.server or settings.default_server, "started_at": now, "status": "error", "queries": 0,
           "findings": 0, "opened": 0, "note": ""}
    changes: list[dict] = []
    try:
        server = settings.get_server(cfg.server or None)
        out["server"] = server.name
        first = R.parse_db_ts(db.first_security_run_at())
        if first is None:
            out.update(status="skipped", note="Waiting for the first full run")
            return out, []
        t_from = now - timedelta(minutes=window_of(cfg))
        # a slow Graylog must not hold up the full run
        findings, nets, res = await asyncio.wait_for(_find(settings, db, server, t_from, now), R.QUICK_LIMIT)
        if res is None:
            out.update(status="skipped", note=findings)
            return out, []
        changes = db.apply_security_findings(
            server.name, findings, now, reopen_hours=cfg.reopen_hours, new_days=cfg.new_days,
            learning=first > now - timedelta(hours=R.LEARNING_HOURS), quick=True)
        await R.notify_changes(settings, db, server.name, findings, changes, now, window_of(cfg))
        await R.renew_blocks(settings, db, changes)
        failed = sum(1 for c in res.coverage if c.error)
        out.update(status="ok" if not failed else ("error" if failed == len(res.coverage) else "partial"),
                   queries=res.queries, findings=len(findings), note="; ".join(res.errors)[:500],
                   opened=sum(1 for c in changes if c["change"] == "new"))
    except asyncio.TimeoutError:
        out["note"] = f"Graylog did not answer within {R.QUICK_LIMIT} seconds"
        log.warning("Quick check stopped", reason=out["note"])
    except Exception as e:
        out["note"] = str(e)[:500] or type(e).__name__
        log.warning("Quick check failed", error=out["note"])
    finally:
        out["ms"] = int((time.monotonic() - t0) * 1000)
        db.add_fast_run(out)
    if out["opened"]:
        log.info("Quick check found new incidents", opened=out["opened"], queries=out["queries"], ms=out["ms"])
    return out, changes


async def _find(settings, db, server, t_from: datetime, now: datetime):
    """(findings, networks, detector result), or (why not, None, None)."""
    cfg, utc = settings.security, timezone.utc
    async with GraylogClient(server, RateLimiter(settings.rate_limit)) as client:
        health = await SystemMonitor(client).get_health()
        if health is None:
            raise RuntimeError("Graylog health could not be read")
        reason = R._under_pressure(health, settings.export.jvm_memory_hard_pct)
        if reason:
            return reason, None, None
        nets = R._ipam_nets(settings, db)
        res = await run_detectors(
            make_fetch(client), t_from.replace(tzinfo=utc), now.replace(tzinfo=utc),
            settings=only_quick(cfg.detectors), global_exclude=cfg.exclude_query, sigma_rules=[],
            fetch_pairs=make_pair_fetch(client), field_map=cfg.field_map, internal_nets=nets,
            fetch_groups=make_group_fetch(client), critical_sources=[], fetch_sums=make_sum_fetch(client),
            service_accounts=cfg.service_accounts, decoys=cfg.decoys)
    findings = [asdict(f) for f in res.findings if f.detector in QUICK_DETECTORS]
    findings, _ = await R.hold_known_benign(settings, db, server, findings, t_from, now, res,
                                            R._min_count_for(cfg, []), quick=True)
    findings, _ = await R.enrich(settings, db, server, findings, t_from, now, nets, res, quick=True)
    return findings, nets, res


# ---- AI analysis of what a quick check opened ------------------------------------------------

_ai_lock = threading.Lock()
_ai_waiting: list[tuple[float, dict]] = []      # (queued at, change)
_ai_done: list[float] = []                      # when the analyses of the last hour started
_ai_busy = False


def _queue_ai(settings, changes: list[dict]) -> None:
    from glogarch.security.ai_analysis import auto_candidates
    cfg = settings.security
    if not cfg.ai_auto:
        return
    ids = set(auto_candidates(changes, cfg.ai_auto_min_severity, AI_MAX_WAITING))
    with _ai_lock:
        have = {c["id"] for _, c in _ai_waiting}
        _ai_waiting.extend((time.monotonic(), c) for c in changes if c["id"] in ids - have)
        del _ai_waiting[:-AI_MAX_WAITING]


def _next_ai(limit: int) -> dict | None:
    """The next incident to analyse; None when nothing waits or the hour's share is used."""
    with _ai_lock:
        now = time.monotonic()
        _ai_waiting[:] = [x for x in _ai_waiting if now - x[0] < AI_KEEP_HOURS * 3600]
        _ai_done[:] = [t for t in _ai_done if now - t < 3600]
        if not _ai_waiting or len(_ai_done) >= limit:
            return None
        from glogarch.security.detectors import sev_rank
        i = max(range(len(_ai_waiting)), key=lambda k: (sev_rank(_ai_waiting[k][1]["severity"]), -k))
        _ai_done.append(now)
        return _ai_waiting.pop(i)[1]


def _start_ai(settings, db) -> bool:
    """Starts the thread unless it is going or nothing waits."""
    global _ai_busy
    with _ai_lock:
        if _ai_busy or not _ai_waiting:
            return False
        _ai_busy = True
    threading.Thread(target=_ai_work, args=(settings, db), name="security-quick-ai", daemon=True).start()
    return True


def _ai_work(settings, db) -> None:
    global _ai_busy
    try:
        while (change := _next_ai(int(settings.security.ai_auto_max_per_run))) is not None:
            inc = db.get_security_incident(change["id"])
            if not inc or inc["status"] == "closed":
                continue
            asyncio.run(R._auto_ai_analysis(settings, db, [change]))
    except Exception as e:
        log.warning("AI analysis after a quick check failed", error=str(e)[:200])
    finally:
        with _ai_lock:
            _ai_busy = False
