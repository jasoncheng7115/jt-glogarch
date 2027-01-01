# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""One security-analysis run: health check -> detectors -> incidents -> notify.

Called by the scheduler's internal job `internal-security-analysis` (only while
`security.enabled`) and by "Run now" in the UI.
"""
from __future__ import annotations

import asyncio
import threading
import time
from dataclasses import asdict
from datetime import datetime, timedelta, timezone

from glogarch.core.config import Settings
from glogarch.core.database import ArchiveDB
from glogarch.graylog.client import GraylogClient
from glogarch.graylog.system import SystemMonitor
from glogarch.ratelimit.limiter import RateLimiter
from glogarch.security.detectors import NEW_SOURCE_LEARN_DAYS, NEW_SOURCE_MEMORY_DAYS, sev_rank
from glogarch.security.campaign import multi_findings
from glogarch.security.baseline import critical_sources, decide_and_record
from glogarch.security.context import add_context
from glogarch.security.engine import run_detectors
from glogarch.security.fieldmap import FieldMap
from glogarch.security.inside import add_inside
from glogarch.security.known_benign import own_networks
from glogarch.security.graylog_fetch import make_fetch, make_group_fetch, make_pair_fetch, make_sum_fetch
from glogarch.security.outcome import add_outcome
from glogarch.security.suppress import apply_conditions, split_suppressions
from glogarch.security.usage import record_usage, usage_findings, volume_findings
from glogarch.utils.logging import get_logger

log = get_logger("security")

# One run at a time, scheduled or Run now: two overlapping runs could both see a new
# incident as un-notified and notify (and analyse) it twice (review 2026-11-20).
RUN_LOCK = threading.Lock()
# Set while the quick check (security/fastlane.py) holds RUN_LOCK: it is short, so a full run waits for it
# instead of being skipped until its next turn.
QUICK = threading.Event()
QUICK_LIMIT = 120          # seconds a quick check may take
QUICK_FINDINGS = 3         # of a quick check, looked up further: who and where, and what came of it
# One automatic AI analysis at a time: a full run's and a quick check's would compete for one model.
AI_LOCK = threading.Lock()


def take_run_lock() -> bool:
    """For a full run. May wait as long as a quick check takes: not to be called on the event loop."""
    if RUN_LOCK.acquire(timeout=0.2):       # the quick check sets QUICK just after it took the lock
        return True
    return QUICK.is_set() and RUN_LOCK.acquire(timeout=QUICK_LIMIT + 30)


LEARNING_HOURS = 24        # no NEW badge during the first day of runs
FAILING_RUNS_ALERT = 3     # consecutive failed runs before "analysis is not running"


def parse_db_ts(value: str | None) -> datetime | None:
    """sec_* timestamps are stored by `_dt_to_str` as naive UTC with a trailing
    `Z`, which `datetime.fromisoformat` rejects before Python 3.11."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value[:-1] if value.endswith("Z") else value)
    except ValueError:
        return None


def _under_pressure(health: dict | None, hard_pct: float) -> str | None:
    """Same fail-safe as the export guard: unreadable health = pressure."""
    if health is None:
        return "Graylog health could not be read"
    after = health.get("heap_after_gc_pct")
    heap = after if after is not None else health.get("jvm_pct")
    if heap is not None and heap >= hard_pct:
        return f"Graylog heap at {heap:.0f}%"
    return None


def notify_decision(change: dict, min_sev: str, now: datetime, renotify_hours: float) -> bool:
    """Should this incident appear in this run's notification?

    new / escalated at or above `min_sev`: yes. Ongoing: only when it was
    never notified (it rose past `min_sev` earlier without one) or was last
    notified more than `renotify_hours` ago — held otherwise, never dropped
    from the incident list. `answered` (1.66): an attack that nothing had come of got an answer or
    got in during this run, which is news even when the severity stays."""
    if min_sev == "off" or sev_rank(change["severity"]) < sev_rank(min_sev):
        return False
    if change["change"] in ("new", "escalated") or change.get("answered"):
        return True
    last_dt = parse_db_ts(change.get("notified_at"))
    if last_dt is None:
        return True
    return (now - last_dt) >= timedelta(hours=renotify_hours)


def _tag_people(db, server_name: str, findings: list[dict]) -> None:
    """metrics.person = {label, names, fields} on findings whose entity is an account the identity
    directory knows: the saved person's name, else the account part; how many names they have here."""
    from glogarch.identity import directory as D, names as N, resolve as IR
    d = D.load(db, server_name)
    if not d:
        return
    ov = D.overrides(db, server_name)
    known = d.get("fields") or {}
    for f in findings:
        fld = str(f.get("entity_field") or "")
        if not (fld in known or N.is_identity_field(fld)):
            continue
        ent = str(f.get("entity") or "")
        term = N.term_of(ent)
        ids = IR.resolve(d, term, ov, domain=N.mail_domain(ent))
        if not ids:
            continue
        people = IR.person_of(term, ov)
        f.setdefault("metrics", {})["person"] = {
            "label": people[0]["label"] if people else term, "names": len(ids),
            "fields": sorted({i["field"] for i in ids})[:10]}


def _min_count_for(cfg, sigma_rules):
    """detector id -> the minimum a finding needs (the site's setting, else the detection's default;
    a Sigma rule's threshold)."""
    from glogarch.security.detectors import DETECTORS
    mins = {d.id: int((cfg.detectors.get(d.id) or {}).get("min_count") or d.min_count) for d in DETECTORS}
    for r in sigma_rules or []:
        mins[f"sigma:{r['id']}"] = max(1, int(r.get("threshold") or 1))
    return lambda det: mins.get(det, 1)


def _ipam_nets(settings, db):
    """The site's own space: jt-ipam's subnets (internal even when public) when that use is on, and
    security.internal_domains for host names. None when neither is set."""
    from glogarch.security.engine import InternalSpace
    nets = None
    try:
        from glogarch.integrations import ipam
        nets = ipam.internal_networks(settings, db)
    except Exception as e:   # a broken cache must not stop the analysis
        log.warning("jt-ipam networks not read", error=str(e))
    doms = list(getattr(settings.security, "internal_domains", None) or [])
    own = own_networks(settings)     # the site's own public addresses (1.41) are not external
    if nets is None and not doms and not own:
        return None
    return InternalSpace([*(nets or []), *own], doms)


# ---- shared by the full run and the quick check (security/fastlane.py) -------------------------

async def hold_known_benign(settings, db, server, findings: list[dict], t_from: datetime, now: datetime, res,
                            min_count, *, quick: bool = False) -> tuple[list[dict], int]:
    """(the findings the suppressions leave, how many they held). `res` counts queries and errors. A quick
    check sees the same events several times: it does not add to how often a suppression held something."""
    try:
        findings, hits, pending = split_suppressions(findings, server.name, db.list_suppressions(), now)
        if pending:
            # conditional suppressions (1.41): one count per finding of what is left without the
            # known-benign events; a failed count keeps the finding as it was
            async with GraylogClient(server, RateLimiter(settings.rate_limit)) as client:
                findings, more, n = await apply_conditions(
                    make_fetch(client), findings, pending, t_from.replace(tzinfo=timezone.utc),
                    now.replace(tzinfo=timezone.utc), min_count, res.errors)
            res.queries += n
            for rid, k in more.items():
                hits[rid] = hits.get(rid, 0) + k
        if not quick:
            db.record_suppression_hits(hits, now)
        return findings, sum(hits.values())
    except Exception as e:   # a broken suppression list must not stop the analysis
        log.warning("Suppressions not applied", error=str(e))
        return findings, 0


async def enrich(settings, db, server, findings: list[dict], t_from: datetime, now: datetime, nets, res, *,
                 quick: bool = False) -> tuple[list[dict], int]:
    """Who, where and what came of it, added to the findings (never fatal), and the addresses that attack in
    several ways. Returns (findings, how many of those a suppression held). `quick`: for the most important
    few (QUICK_FINDINGS), who and where only without an incident yet, and what came of it until the answer
    is one that stays; the next full run fills in the rest."""
    if not findings:
        return findings, 0
    cfg, held = settings.security, 0
    fm = FieldMap.from_config(cfg.field_map)
    # who reported it, which site, which paths (security/context.py): a few
    # top-value aggregations, stored with the incident, never fatal
    try:
        from glogarch.security.sigma_library import graylog_fields
        t0, t1 = t_from.replace(tzinfo=timezone.utc), now.replace(tzinfo=timezone.utc)
        fields = lambda: graylog_fields(server, settings.rate_limit)        # noqa: E731
        async with GraylogClient(server, RateLimiter(settings.rate_limit)) as client:
            known = db.current_security_keys(server.name, now, cfg.reopen_hours)
            asked, unsure, most, so_far = findings, findings, {}, {}
            if quick:
                so_far = db.current_security_outcomes(server.name, now, cfg.reopen_hours)
                stays = {k for k, o in so_far.items() if o.get("result") == "look"}
                asked = [f for f in findings if (f["detector"], f["entity"]) not in known]
                unsure = [f for f in findings if (f["detector"], f["entity"]) not in stays]
                most = {"most": QUICK_FINDINGS}
            if asked:
                res.queries += await add_context(make_fetch(client), asked, fm, t0, t1, res.errors, known=known, **most)
                # an IDS alert from the site's own public address: who inside is behind the NAT (inside.py)
                res.queries += await add_inside(make_group_fetch(client), asked, fm, own_networks(settings), nets, t0, t1,
                                                res.errors, known=known, known_fields=fields, **most)
            # did it get anywhere: the web answers, logins and connections of the attacker (1.66)
            res.queries += await add_outcome(make_group_fetch(client), unsure, fm, own_networks(settings), nets, t0, t1,
                                             res.errors, known=known, known_fields=fields, **most)
            # not looked up again: what is known already counts for the attacks in several ways below
            for f in findings:
                if (o := so_far.get((f["detector"], f["entity"]))) and "outcome" not in f.get("metrics", {}):
                    f.setdefault("metrics", {})["outcome"] = o
    except Exception as e:
        log.warning("Incident context not collected", error=str(e))
    # one address attacking in several ways, from what was found above and in the last day (1.66)
    try:
        more = multi_findings(findings, db, server.name, now, cfg.detectors, fm,
                              own_networks(settings), nets, cfg.exclude_query)
        more, hits, _ = split_suppressions(more, server.name, db.list_suppressions(), now)
        if not quick:
            db.record_suppression_hits(hits, now)
        held = sum(hits.values())
        findings = findings + more
    except Exception as e:
        log.warning("Attacks in several ways not looked for", error=str(e))
    # the jt-ipam record of each address (host, device, owner, switch port...): never fatal
    try:
        from glogarch.integrations import ipam
        await ipam.enrich(settings, findings, nets)
    except Exception as e:
        log.warning("jt-ipam enrichment failed", error=str(e))
    # an account entity named as the person it is (identity/): same directory as AI chat, no Graylog call
    try:
        _tag_people(db, server.name, findings)
    except Exception as e:
        log.warning("Person tags not added", error=str(e))
    return findings, held


async def notify_changes(settings, db, server_name: str, findings: list[dict], changes: list[dict], now: datetime,
                         window_minutes: int) -> int:
    """Sends the notification of this run; returns how many incidents it names."""
    cfg = settings.security
    to_notify, sev_by_id = [], {}
    for f, ch in zip(findings, changes):
        if notify_decision(ch, cfg.notify_min_severity, now, cfg.renotify_hours):
            inc = db.get_security_incident(ch["id"]) or {}
            to_notify.append({**f, "id": ch["id"], "change": ch["change"], "severity": ch["severity"],
                              "answered": bool(ch.get("answered")),
                              "is_new": bool(inc.get("is_new")) and ch["change"] == "new"})
            sev_by_id[ch["id"]] = ch["severity"]
    if to_notify:
        try:
            from glogarch.notify.sender import notify_security_incidents
            await notify_security_incidents(to_notify, server_name, window_minutes)
            db.mark_security_notified(list(sev_by_id), sev_by_id, now)
        except Exception as e:  # the incidents are recorded either way
            log.warning("Security notification failed", error=str(e))
    return len(to_notify)


async def renew_blocks(settings, db, changes: list[dict]) -> None:
    """An address whose automatic block ended and that attacks again (blocking.auto_renew). Never fatal."""
    if not settings.security.block_enabled or settings.security.block_auto == "off":
        return
    try:
        from glogarch.security.blocking import auto_renew
        auto_renew(settings, db, [c["id"] for c in changes])
    except Exception as e:
        log.warning("Automatic blocks not renewed", error=str(e)[:200])


async def run_security_analysis(settings: Settings, db: ArchiveDB, *,
                                source: str = "scheduled", ai_inline: bool = True) -> dict:
    cfg = settings.security
    try:
        server = settings.get_server(cfg.server or None)
    except ValueError as e:
        return {"status": "error", "error": str(e)}
    now = datetime.utcnow().replace(microsecond=0)
    t_from = now - timedelta(minutes=int(cfg.window_minutes))
    run_id = db.start_security_run(server.name, t_from, now)
    summary: dict = {"run_id": run_id, "server": server.name, "status": "error"}
    try:
        async with GraylogClient(server, RateLimiter(settings.rate_limit)) as client:
            health = await SystemMonitor(client).get_health()
            if health is None:
                # Unreachable counts as a FAILED run, not a skipped one, so the
                # failing-streak alert fires: a dead connection must not look
                # like a quiet network.
                raise RuntimeError("Graylog health could not be read")
            reason = _under_pressure(health, settings.export.jvm_memory_hard_pct)
            if reason:
                db.finish_security_run(run_id, status="skipped", note=reason)
                log.warning("Security analysis skipped", server=server.name, reason=reason)
                return {**summary, "status": "skipped", "note": reason}
            rules = db.list_sigma_rules(enabled_only=True)[:max(0, int(cfg.sigma_max_rules))]
            corr_rules = db.list_corr_rules(enabled_only=True)[:max(0, int(cfg.corr_max_rules))]
            nets = _ipam_nets(settings, db)
            assets = db.list_security_assets()
            res = await run_detectors(
                make_fetch(client),
                t_from.replace(tzinfo=timezone.utc), now.replace(tzinfo=timezone.utc),
                settings=cfg.detectors, global_exclude=cfg.exclude_query, sigma_rules=rules,
                fetch_pairs=make_pair_fetch(client), field_map=cfg.field_map, internal_nets=nets,
                fetch_groups=make_group_fetch(client), critical_sources=critical_sources(assets),
                fetch_sums=make_sum_fetch(client), service_accounts=cfg.service_accounts, decoys=cfg.decoys)
            corr: dict = {"findings": [], "observed": [], "queries": 0, "errors": []}
            if corr_rules:
                from glogarch.security.correlation_run import run_rules
                from glogarch.security.graylog_fetch import make_events_fetch
                try:
                    corr = await run_rules(db, server.name, corr_rules, make_fetch(client), make_events_fetch(client), now,
                                           window_minutes=int(cfg.window_minutes), exclude=cfg.exclude_query, nets=nets)
                except Exception as e:      # the detections' own findings are kept
                    log.warning("Correlation rules failed", server=server.name, error=str(e))
                    corr["errors"].append(f"correlation: {str(e)[:200]}")
            regular: list[dict] = []
            if res.contacts is not None:
                from glogarch.security import beacon
                from glogarch.security.graylog_fetch import make_events_fetch
                from glogarch.security.threat_intel import matcher_for
                try:
                    regular = await beacon.find(db, server.name, res.contacts, make_events_fetch(client), t_from, now, res,
                                                fm=FieldMap.from_config(cfg.field_map), nets=nets, exclude=cfg.exclude_query,
                                                matcher=matcher_for(settings, db), important=critical_sources(assets))
                except Exception as e:      # the other detections' findings are kept
                    log.warning("Regular connections not judged", server=server.name, error=str(e))
                    res.errors.append(f"beaconing: {str(e)[:200]}")
            if cfg.use_wazuh_vulns:
                from glogarch.security import vulns
                from glogarch.security.graylog_fetch import make_rows_fetch
                try:
                    res.queries += await vulns.read(db, server.name, make_rows_fetch(client), now, exclude=cfg.exclude_query,
                                                    agent_field=FieldMap.from_config(cfg.field_map).agent)
                except Exception as e:      # read again by the next run, from the same place
                    log.warning("Vulnerability events not read", server=server.name, error=str(e))
                    res.errors.append(f"vulnerabilities: {str(e)[:200]}")
            res.queries += corr["queries"]
            res.errors += corr["errors"]
    except Exception as e:
        db.finish_security_run(run_id, status="error", errors=[str(e)])
        log.warning("Security analysis failed", server=server.name, error=str(e))
        await _maybe_alert_failing(db, server.name, str(e))
        return {**summary, "error": str(e)}

    for rid, out in res.sigma.items():
        try:
            db.record_sigma_result(rid, out["count"], out["error"], out.get("ms"))
        except Exception as e:
            log.warning("Sigma rule result not recorded", rule=rid, error=str(e))
    first = parse_db_ts(db.first_security_run_at())
    learning = first is not None and first > now - timedelta(hours=LEARNING_HOURS)
    findings = [asdict(f) for f in res.findings] + corr["findings"] + regular
    # a rule in observe mode (1.49): kept beside the rule, never an incident
    watching = {f"sigma:{r['id']}" for r in rules if r.get("mode") == "observe"}
    observed = corr["observed"] + [f for f in findings if f["detector"] in watching]
    findings = [f for f in findings if f["detector"] not in watching]
    try:
        db.record_observed(server.name, observed, now)
    except Exception as e:
        log.warning("Observed findings not recorded", error=str(e))
    if res.pairs:
        findings += new_source_findings(db, server.name, res.pairs, now, cfg.exclude_query,
                                        fm=FieldMap.from_config(cfg.field_map))
        db.record_pairs(server.name, [(a, b) for a, b, _ in res.pairs], now)
    if res.groups:
        findings += decide_and_record(db, server.name, res.groups, t_from, now,
                                      fm=FieldMap.from_config(cfg.field_map), assets=assets, nets=nets,
                                      exclude=cfg.exclude_query, service_accounts=cfg.service_accounts)
    if res.volume_settings is not None:
        findings += volume_findings(db, server.name, res.volumes, now, int(cfg.window_minutes),
                                    min_count=res.volume_settings["min_count"],
                                    exclude=res.volume_settings["exclude"], global_exclude=cfg.exclude_query,
                                    host_field=FieldMap.from_config(cfg.field_map).host)
        rate = 60.0 / max(1, int(cfg.window_minutes))
        db.record_volumes(server.name, [(f, k, n * rate) for f, k, n in res.volumes], now.replace(minute=0, second=0))
    if res.usage:
        findings += usage_findings(db, server.name, res.usage, now, int(cfg.window_minutes),
                                   fm=FieldMap.from_config(cfg.field_map), global_exclude=cfg.exclude_query, nets=nets)
        record_usage(db, server.name, res.usage, now, int(cfg.window_minutes))
    findings, suppressed = await hold_known_benign(settings, db, server, findings, t_from, now, res, _min_count_for(cfg, rules))
    findings, more = await enrich(settings, db, server, findings, t_from, now, nets, res)
    suppressed += more
    changes = db.apply_security_findings(
        server.name, findings, now, reopen_hours=cfg.reopen_hours,
        new_days=cfg.new_days, learning=learning)
    notified = await notify_changes(settings, db, server.name, findings, changes, now, int(cfg.window_minutes))
    await renew_blocks(settings, db, changes)

    probes_failed = sum(1 for c in res.coverage if c.error)
    status = "ok" if not probes_failed else ("error" if probes_failed == len(res.coverage) else "partial")
    db.finish_security_run(
        run_id, status=status, queries=res.queries, findings=len(findings),
        opened=sum(1 for c in changes if c["change"] == "new"),
        coverage=[asdict(c) for c in res.coverage], errors=res.errors,
        note="Learning period: no NEW badges during the first 24 hours" if learning else None)
    if status == "error":
        await _maybe_alert_failing(db, server.name, "; ".join(res.errors))
    try:
        db.prune_security(int(cfg.retention_days))
    except Exception as e:
        log.warning("Security retention prune failed", error=str(e))
    try:
        from glogarch.security.entity import record_today
        record_today(settings, db, now)
    except Exception as e:      # the trend misses a day; the analysis itself is complete
        log.warning("The risk scores of today could not be recorded", error=str(e))
    try:
        from glogarch.security.settle import run_auto
        await run_auto(settings, db, now)
    except Exception as e:      # they stay open until the next run
        log.warning("Incidents that are over were not closed", error=str(e))
    log.info("Security analysis finished", server=server.name, source=source, status=status,
             queries=res.queries, findings=len(findings), suppressed=suppressed, notified=notified)
    extra = {}
    if ai_inline:
        extra["ai_analysed"] = await _auto_ai_analysis(settings, db, changes)
    else:
        extra["_changes"] = changes          # the caller runs the AI after answering
    return {**summary, "status": status, "queries": res.queries, "findings": len(findings),
            "notified": notified, "suppressed": suppressed, "errors": res.errors, **extra}


def new_source_findings(db: ArchiveDB, server: str, pairs: list[tuple[str, str, int]], now: datetime,
                        global_exclude: str = "", fm: FieldMap | None = None) -> list[dict]:
    """One finding per account that logged in from a source it has not used for
    NEW_SOURCE_MEMORY_DAYS, once its history is at least NEW_SOURCE_LEARN_DAYS old.
    Called BEFORE the pairs of this run are recorded."""
    from glogarch.security.engine import build_query, is_external, lucene_quote
    from glogarch.security.fieldmap import DEFAULT
    from glogarch.security.usual_network import usual_networks
    fm = fm or DEFAULT
    accounts = sorted({a for a, _, _ in pairs})
    known, first = db.pair_history(server, accounts)
    memory = now - timedelta(days=NEW_SOURCE_MEMORY_DAYS)
    learned = now - timedelta(days=NEW_SOURCE_LEARN_DAYS)
    by_acct: dict[str, list[tuple[str, int]]] = {}
    for a, b, n in pairs:
        f = parse_db_ts(first.get(a))
        if f is None or f > learned:
            continue                      # still learning this account
        last = parse_db_ts(known.get((a, b)))
        if last is not None and last >= memory:
            continue                      # a source it uses
        by_acct.setdefault(a, []).append((b, n))
    out = []
    for a, srcs in by_acct.items():
        srcs.sort(key=lambda x: -x[1])
        ext = any(is_external(b) for b, _ in srcs)
        ors = " OR ".join(lucene_quote(b) for b, _ in srcs[:20])
        usual = usual_networks(db, server, a, [b for b, _ in srcs], now) if ext else []
        out.append({"detector": "account_new_source", "entity": a, "entity_field": fm.account,
                    "severity": "medium" if ext and not usual else "low",
                    "metrics": {"count": sum(n for _, n in srcs), "new_sources": [b for b, _ in srcs[:20]],
                                **({"usual_networks": usual} if usual else {})},
                    "external": True if ext else (False if all(is_external(b) is False for b, _ in srcs) else None),
                    "query": build_query(f"{fm.q_auth_success} AND {fm.account}:{lucene_quote(a)} "
                                         f"AND {fm.peer[0]}:({ors})", global_exclude)})
    return out


async def _auto_ai_analysis(settings: Settings, db: ArchiveDB, changes: list[dict]) -> int:
    """After the run is recorded and notified: the model looks at the new or
    escalated incidents (security.ai_auto). Its time never delays a
    notification, and its failure never fails the run."""
    cfg, ai = settings.security, settings.ai
    if not (cfg.ai_auto and ai.analysis_enabled and ai.llm() is not None):
        return 0
    from glogarch.security.ai_analysis import analyze_incident, auto_candidates
    done = 0
    notify = []
    # this runs inside the detection schedule: investigations share most of one interval, so the next run starts on time
    deadline = time.monotonic() + max(120.0, float(cfg.interval_minutes) * 60 * 0.6)
    for inc_id in auto_candidates(changes, cfg.ai_auto_min_severity, cfg.ai_auto_max_per_run):
        while not AI_LOCK.acquire(blocking=False):
            await asyncio.sleep(1)
        try:
            row = await analyze_incident(settings, db, inc_id, lang=settings.notify.language,
                                         trigger="auto", username="scheduler", deadline=deadline)
        except Exception as e:
            log.warning("Automatic incident AI analysis failed", incident=inc_id, error=str(e))
            continue
        finally:
            AI_LOCK.release()
        db.audit("security_ai_analysis", f"incident={inc_id} trigger=auto verdict={row.get('verdict')} "
                                         f"error={(row.get('error') or '')[:120]}", "scheduler", "")
        if row.get("error"):
            break   # the LLM is down or the budget is used up: do not try the rest now
        done += 1
        if row.get("verdict") in (cfg.ai_notify_verdicts or []):
            notify.append({"incident": db.get_security_incident(inc_id) or {"id": inc_id, "detector": "", "entity": ""},
                           "row": row})
    if notify:
        try:
            from glogarch.notify.sender import notify_security_ai
            server = settings.get_server(cfg.server or None).name
            await notify_security_ai(notify, server)
        except Exception as e:  # the analyses are stored either way
            log.warning("AI verdict notification failed", error=str(e))
    return done


async def _maybe_alert_failing(db: ArchiveDB, server: str, error: str) -> None:
    """Exactly once per failing streak: when the streak first reaches
    FAILING_RUNS_ALERT. A silent analysis looks like a quiet network."""
    runs = db.list_security_runs(server, limit=FAILING_RUNS_ALERT + 1)
    statuses = [r["status"] for r in runs]
    streak = 0
    for s in statuses:
        if s != "error":
            break
        streak += 1
    if streak == FAILING_RUNS_ALERT:
        try:
            from glogarch.notify.sender import notify_security_failing
            await notify_security_failing(server, streak, error)
        except Exception as e:
            log.warning("Security failing notification failed", error=str(e))
