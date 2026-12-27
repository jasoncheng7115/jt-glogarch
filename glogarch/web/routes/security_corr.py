# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Correlation rules, observe mode and rule backtests (added 1.49)."""
from __future__ import annotations

import asyncio
import re
import threading
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from glogarch.security import correlation as C
from glogarch.security import correlation_run as R
from glogarch.security import rule_draft as D
from glogarch.security.attack import techniques_for
from glogarch.utils.logging import get_logger
from glogarch.web.routes.api import _audit, _db, _settings

log = get_logger("web.security.correlation")
router = APIRouter()

TEST_QUERIES = 60
DETECTOR = re.compile(r"(corr|sigma):(\d{1,9})")
# one backtest at a time on the whole site: it reads up to 90 days of a Graylog people work on
_bt_lock = threading.Lock()
_bt: R.Backtest | None = None
_bt_task: asyncio.Task | None = None        # the event loop keeps only weak references to tasks
# one AI draft per account, in memory: {state: running|done|failed, step, text, started, result, error, task}
_drafts: dict[str, dict] = {}
MAX_DRAFTS = 3              # being written at the same time on the whole site


def _err(msg: str, code: int = 400) -> JSONResponse:
    return JSONResponse({"error": msg}, status_code=code)


def _user(request: Request) -> str:
    return request.session.get("username", "")


def _parse(body: dict) -> dict:
    """The rule of a request: `yaml` text or the form's `rule` object. {**rule, mode}"""
    if isinstance(body.get("yaml"), str):
        return C.from_yaml(body["yaml"])
    raw = body.get("rule")
    out = C.normalize(raw)
    out["mode"] = "active" if body.get("mode") == "active" else "observe"
    return out


def _attack(tags) -> list:
    return techniques_for("corr:0", "", tags)


@router.get("/security/corr")
def list_corr(request: Request):
    db = _db(request)
    seen = db.observed_counts()
    rules = db.list_corr_rules()
    for r in rules:
        rule = r["rule"]
        r["attack"] = _attack(rule["tags"])
        r["steps"] = [{k: s[k] for k in ("name", "count", "distinct", "absent")} for s in rule["steps"]]
        r["by"], r["window"], r["order"] = rule["by"], rule["window"], rule["order"]
        r["observed"] = seen.get(f"corr:{r['id']}", 0)
        r.pop("rule")
    return {"rules": rules, "max_rules": _settings(request).security.corr_max_rules,
            "enabled": sum(1 for r in rules if r["enabled"]), "max_steps": C.MAX_STEPS, "max_window": C.MAX_WINDOW}


@router.get("/security/corr/templates")
def corr_templates(request: Request):
    from glogarch.security.fieldmap import FieldMap
    fm = FieldMap.from_config(_settings(request).security.field_map)
    return {"templates": [{**t, "attack": _attack(t["tags"])} for t in R.templates(fm)]}


def _draft_blocked(settings) -> str | None:
    """Why a draft cannot be written here, or None. Any AI function that is on is enough."""
    if not (settings.ai.enabled or settings.ai.analysis_enabled):
        return "AI functions are turned off in the settings"
    if settings.ai.llm() is None:
        return "Set up an LLM server first"
    return None


@router.get("/security/corr/draft")
def get_draft(request: Request):
    """The caller's own draft: how far it is, or what came out."""
    d = _drafts.get(_user(request)) or {"state": "none"}
    out = {k: v for k, v in d.items() if k not in ("task", "started")}
    if "started" in d:
        out["seconds"] = int(time.monotonic() - d["started"])
    return {**out, "unavailable": _draft_blocked(_settings(request)), "max_text": D.MAX_TEXT}


@router.post("/security/corr/draft")
async def start_draft(request: Request):
    """A rule written by the LLM from a description. Nothing is saved: the page opens it in the editor."""
    settings, db, user = _settings(request), _db(request), _user(request)
    why = _draft_blocked(settings)
    if why:
        return _err(why)
    body = await request.json() or {}
    text = str(body.get("text") or "").strip()
    if len(text) < D.MIN_TEXT:
        return _err("Describe what the rule should find")
    if len(text) > D.MAX_TEXT:
        return _err(f"At most {D.MAX_TEXT} characters")
    from glogarch.ai import llm
    why = llm.limits_left(settings.ai, settings.ai.llm(), db, user)
    if why:
        return _err(why, 429)
    if (_drafts.get(user) or {}).get("state") == "running":
        return _err("A draft is already being written", 409)
    if sum(1 for d in _drafts.values() if d["state"] == "running") >= MAX_DRAFTS:
        return _err("Other drafts are being written at the moment, try again in a few minutes", 429)
    lang = body.get("lang") if body.get("lang") in ("en", "zh-TW", "ja") else "en"
    job = {"state": "running", "step": "fields", "text": text, "started": time.monotonic(), "result": None, "error": ""}

    async def work():
        try:
            res = await D.draft(settings, db, text, lang=lang, username=user, progress=lambda st: job.update(step=st))
            if res["rule"]:
                res["attack"] = _attack(res["rule"]["tags"])
            job.update(state="done", result=res)
        except D.DraftError as e:
            job.update(state="failed", error=str(e))
        except asyncio.CancelledError:
            job.update(state="none")
            raise
        except Exception as e:
            log.warning("Correlation rule draft failed", error=str(e)[:300])
            job.update(state="failed", error=f"The draft failed: {str(e)[:200]}")

    _drafts[user] = job
    _audit(request, "security_corr_drafted", f"lang={lang} text={text[:200]}")
    job["task"] = asyncio.create_task(work())
    return JSONResponse({"state": "running"}, status_code=202)


@router.post("/security/corr/draft/cancel")
async def cancel_draft(request: Request):
    """Stops the caller's draft, or forgets a finished one."""
    d = _drafts.pop(_user(request), None)
    if d and d["state"] == "running":
        d["task"].cancel()
        _audit(request, "security_corr_draft_stopped", "")
    return {"state": "none"}


@router.get("/security/corr/{rule_id}")
def get_corr(request: Request, rule_id: int):
    db = _db(request)
    r = db.get_corr_rule(rule_id)
    if not r:
        return _err("Correlation rule not found", 404)
    return {**r, "yaml": C.to_yaml(r["rule"], r["mode"]), "attack": _attack(r["rule"]["tags"]),
            "versions": [{**{k: v[k] for k in ("version", "saved_by", "saved_at", "note")}, "yaml": C.to_yaml(v["rule"])}
                         for v in db.list_corr_versions(rule_id)]}


@router.get("/security/corr/{rule_id}/export")
def export_corr(request: Request, rule_id: int):
    r = _db(request).get_corr_rule(rule_id)
    if not r:
        return _err("Correlation rule not found", 404)
    return Response(C.to_yaml(r["rule"], r["mode"]), media_type="application/yaml",
                    headers={"Content-Disposition": f'attachment; filename="correlation-rule-{rule_id}.yaml"'})


@router.post("/security/corr/preview")
async def preview_corr(request: Request):
    """Checks a rule and returns both its forms, so the form and the YAML view follow each other."""
    try:
        rule = _parse(await request.json() or {})
    except C.CorrelationError as e:
        return _err(str(e))
    mode = rule.pop("mode")
    return {"rule": rule, "mode": mode, "yaml": C.to_yaml(rule, mode), "attack": _attack(rule["tags"])}


@router.post("/security/corr/test")
async def test_corr(request: Request):
    """The rule against the last 24 hours, saved or not: nothing is recorded. Each step's own figure is
    returned too, so a rule that finds nothing shows where it stops."""
    try:
        rule = _parse(await request.json() or {})
    except C.CorrelationError as e:
        return _err(str(e))
    settings = _settings(request)
    try:
        server = settings.get_server(settings.security.server or None)
    except ValueError as e:
        return _err(str(e))
    from glogarch.graylog.client import GraylogClient
    from glogarch.ratelimit.limiter import RateLimiter
    from glogarch.security.graylog_fetch import make_events_fetch, make_fetch
    now, budget = datetime.now(timezone.utc), C.Budget(TEST_QUERIES)
    try:
        async with GraylogClient(server, RateLimiter(settings.rate_limit)) as c:
            ev = await C.evaluate(rule, make_fetch(c), make_events_fetch(c), now - timedelta(hours=24), now,
                                  exclude=settings.security.exclude_query, budget=budget, max_candidates=10, all_steps=True)
    except C.BudgetReached:
        return _err(f"The test stopped at its limit of {TEST_QUERIES} queries")
    except Exception as e:
        return _err(f"The test query failed: {str(e)[:300]}", 502)
    return {"steps": [{"name": s["name"], "absent": s["absent"], "entities": ev.reached.get(i)}
                      for i, s in enumerate(rule["steps"])],
            "hits": [{"entity": h.entity, "times": len(h.completions), **{k: v for k, v in C.metrics_of(rule, h).items()
                      if k in ("corr_steps", "corr_from", "corr_to")}} for h in ev.hits[:20]],
            "total": len(ev.hits), "notes": ev.notes, "queries": budget.used}


@router.post("/security/corr")
async def add_corr(request: Request):
    body = await request.json() or {}
    try:
        rule = _parse(body)
    except C.CorrelationError as e:
        return _err(str(e))
    mode = rule.pop("mode")
    rid = _db(request).add_corr_rule(rule, mode, _user(request))
    _audit(request, "security_corr_added", f"rule={rid} mode={mode} title={rule['title'][:120]}")
    return {"id": rid}


def _cap_error(request: Request, db) -> JSONResponse | None:
    cap = int(_settings(request).security.corr_max_rules)
    if len(db.list_corr_rules(enabled_only=True)) >= cap:
        return _err(f"At most {cap} correlation rules can be enabled")
    return None


@router.post("/security/corr/{rule_id}")
async def update_corr(request: Request, rule_id: int):
    body = await request.json() or {}
    db = _db(request)
    cur = db.get_corr_rule(rule_id)
    if not cur:
        return _err("Correlation rule not found", 404)
    done = []
    rule = None
    if "rule" in body or "yaml" in body:
        try:
            rule = _parse(body)
        except C.CorrelationError as e:
            return _err(str(e))
        ymode = rule.pop("mode")
        if "yaml" in body and "mode" not in body:
            body["mode"] = ymode
        if "version" in body and body["version"] != cur["version"]:
            return _err("Someone else saved this rule in the meantime: open it again", 409)
    if "mode" in body and body["mode"] not in C.MODES:
        return _err("Mode: active or observe")
    if body.get("enabled") is True and not cur["enabled"]:
        bad = _cap_error(request, db)
        if bad:
            return bad
    version = cur["version"]
    if rule is not None:
        version = db.save_corr_definition(rule_id, rule, _user(request))
        if version != cur["version"]:
            done.append(f"version={version}")
    if isinstance(body.get("enabled"), bool) and body["enabled"] != cur["enabled"]:
        done.append(f"enabled={body['enabled']}")
        db.set_corr_rule(rule_id, enabled=body["enabled"])
    if "mode" in body and body["mode"] != cur["mode"]:
        done.append(f"mode={body['mode']}")
        db.set_corr_rule(rule_id, mode=body["mode"])
    if done:
        _audit(request, "security_corr_updated", f"rule={rule_id} " + " ".join(done))
    return {"id": rule_id, "version": version, "changed": done}


@router.post("/security/corr/{rule_id}/rollback")
async def rollback_corr(request: Request, rule_id: int):
    """An earlier version saved again as the newest one: nothing is taken out of the history."""
    want = (await request.json() or {}).get("version")
    db = _db(request)
    v = next((x for x in db.list_corr_versions(rule_id) if x["version"] == want), None)
    if not v:
        return _err("This version is no longer kept", 404)
    new = db.save_corr_definition(rule_id, v["rule"], _user(request), note=f"v{want}")
    _audit(request, "security_corr_updated", f"rule={rule_id} back_to={want} version={new}")
    return {"version": new}


@router.delete("/security/corr/{rule_id}")
def delete_corr(request: Request, rule_id: int):
    r = _db(request).delete_corr_rule(rule_id)
    if not r:
        return _err("Correlation rule not found", 404)
    _audit(request, "security_corr_deleted", f"rule={rule_id} title={r['title'][:120]}")
    return {"status": "deleted"}


# --- observe mode and backtest, for correlation and Sigma rules --------------------------

def _rule_of(db, detector: str):
    m = DETECTOR.fullmatch(detector or "")
    if not m:
        return None, None
    return m[1], (db.get_corr_rule if m[1] == "corr" else db.get_sigma_rule)(int(m[2]))


@router.get("/security/rule-observed")
def rule_observed(request: Request, detector: str = ""):
    from glogarch.web.routes.security import _graylog_search_url
    db, settings = _db(request), _settings(request)
    kind, rule = _rule_of(db, detector)
    if not rule:
        return _err("Rule not found", 404)
    rows = db.list_observed(detector)
    for r in rows:
        r["graylog_url"] = _graylog_search_url(settings, r["server"], r["query"], r["first_seen"], r["last_seen"],
                                               detector, r["metrics"])
    return {"detector": detector, "mode": rule["mode"], "title": rule["title"], "rows": rows}


async def _run_backtest(bt: R.Backtest, kind: str, rule: dict, settings, server, db) -> None:
    from glogarch.graylog.client import GraylogClient
    from glogarch.graylog.system import SystemMonitor
    from glogarch.ratelimit.limiter import RateLimiter
    from glogarch.security.graylog_fetch import make_bucket_fetch, make_events_fetch, make_fetch
    from glogarch.security.runner import _under_pressure
    cfg = settings.security
    try:
        async with GraylogClient(server, RateLimiter(settings.rate_limit)) as c:
            async def pressure():
                return _under_pressure(await SystemMonitor(c).get_health(), settings.export.jvm_memory_hard_pct) or ""
            now, kw = datetime.now(timezone.utc), {"exclude": cfg.exclude_query, "reopen_hours": float(cfg.reopen_hours)}
            if kind == "corr":
                res = await R.backtest_corr(bt, rule["rule"], make_fetch(c), make_events_fetch(c), pressure, now, **kw)
            else:
                res = await R.backtest_sigma(bt, rule, make_bucket_fetch(c), pressure, now, **kw)
        bt.result = res
        cancelled = bt.cancel.is_set()
        if not cancelled:
            db.save_backtest(bt.detector, bt.days, rule.get("version"), bt.by, res)
        # last: a page that reads "done" must find the stored result
        bt.status = "cancelled" if cancelled else "done"
    except Exception as e:
        log.warning("Rule backtest failed", detector=bt.detector, error=str(e))
        bt.error, bt.status = str(e)[:400] or type(e).__name__, "error"
    except asyncio.CancelledError:          # the service is stopping
        bt.status = "cancelled"
        raise
    finally:
        bt.waiting = False


@router.get("/security/backtest")
def get_backtest(request: Request, detector: str = ""):
    db = _db(request)
    kind, rule = _rule_of(db, detector)
    if not rule:
        return _err("Rule not found", 404)
    cur = _bt
    view = cur.view() if cur and cur.detector == detector else None      # before the stored result, see _run_backtest
    last = db.get_backtest(detector)
    if last:
        last["outdated"] = kind == "corr" and last["version"] != rule["version"]
    return {"detector": detector, "title": rule["title"], "days": list(R.BACKTEST_DAYS), "last": last,
            "current": view,
            "busy": cur.detector if cur and cur.status == "running" and cur.detector != detector else ""}


@router.post("/security/backtest")
async def start_backtest(request: Request):
    global _bt, _bt_task
    body = await request.json() or {}
    settings, db = _settings(request), _db(request)
    detector = str(body.get("detector") or "")
    kind, rule = _rule_of(db, detector)
    if not rule:
        return _err("Rule not found", 404)
    if body.get("days") not in R.BACKTEST_DAYS:
        return _err("Days: 7, 30 or 90")
    if kind == "sigma" and not rule["query"]:
        return _err("This rule does not convert; fix it or the field map first")
    try:
        server = settings.get_server(settings.security.server or None)
    except ValueError as e:
        return _err(str(e))
    with _bt_lock:
        if _bt and _bt.status == "running":
            return _err("Another backtest is running: wait for it or stop it first", 409)
        bt = _bt = R.Backtest(detector, body["days"], by=_user(request))
        _bt_task = asyncio.create_task(_run_backtest(bt, kind, rule, settings, server, db))
    _audit(request, "security_rule_backtest", f"rule={detector} days={bt.days}")
    return bt.view()


@router.delete("/security/backtest")
def stop_backtest(request: Request):
    if _bt and _bt.status == "running":
        _bt.cancel.set()
        _audit(request, "security_rule_backtest", f"rule={_bt.detector} stopped")
    return {"status": "stopping"}
