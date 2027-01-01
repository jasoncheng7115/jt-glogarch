# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Records for an ISO/IEC 27001 audit, as sections of a PDF report (added 1.70).

An auditor asks for records: are the logs kept, for how long, is anything missing, were they checked,
who signed in, who changed what, what was done about an incident. jt-glogarch has them in its own
database. This puts one period of them together, next to the Annex A controls they are about.

It shows records; it does not judge. Nothing here says "compliant", and where a function is switched
off or left no record the report says exactly that, because an auditor who finds the gap later has no
reason to believe the rest.

Two steps, so the second can be tested without a database: `collect` reads (jt-glogarch's database and
settings only, nothing is asked of Graylog), `build` writes. A part that cannot be read is reported as
unread in the report; it is never left out without a word.
"""
from __future__ import annotations

import ctypes
import html
import json
import re
from datetime import datetime, timedelta, timezone

from glogarch.core.database import _dt_to_str
from glogarch.report import builder
from glogarch.report.evidence_text import ALSO, CONTROLS, TEXT
from glogarch.utils.logging import get_logger

log = get_logger("report.evidence")

DAYS_DEFAULT, DAYS_MIN, DAYS_MAX = 90, 7, 366
ROWS = 18                       # of one table; what is left out is counted under it
LATE_DAYS = 2                   # a nightly run plus a retry: one day without archives at the end is normal
RUNS_KEPT_DAYS = 30             # how long db.prune_security keeps the analysis runs

YES, PART, NO = "records", "partial", "none"

# What a person changed, by the kind of change: (key, GLOB patterns of audit_log.action).
CHANGES = (
    ("settings", ("config_*", "*_settings_saved", "settings_overwritten", "notify_config_saved", "identity_overrides_saved",
                  "security_fieldmap_saved", "security_sigma_fieldmap", "audit_toggle", "archive_path_changed", "security_block_settings",
                  "security_block_url", "security_ti_settings", "security_lookback_settings", "security_sigma_library_settings",
                  "opensearch_hosts_reordered", "ai_external_llm_allowed", "ops_agent_installed", "ops_agent_removed",
                  "security_asset_saved", "security_asset_deleted", "security_assets_imported", "security_knowledge_*", "identity_rebuild")),
    ("accounts", ("admin_password_changed", "setup_admin_password", "two_step_*")),
    ("schedules", ("schedule_cron", "schedule_deleted", "schedule_saved", "schedule_toggled", "report_saved", "report_deleted", "report_enabled",
                   "report_disabled", "ai_schedule_saved", "ai_schedule_deleted")),
    ("archives", ("archive_deleted", "cleanup_run", "archive_rescan", "import_started", "export_started", "verify_run")),
    ("graylog", ("graylog_*", "index_set_retention_changed", "pack_install", "pack_uninstall", "pack_start_streams",
                 "alerting_apply", "ai_graylog_*_created", "ops_field_pinned_*", "ops_messages_sent_again",
                 "ops_resend_set_up", "ops_testport_*", "datanode_connected", "datanode_disconnected", "datanode_cert_renewed")),
    ("rules", ("security_sigma_added", "security_sigma_updated", "security_sigma_deleted", "security_corr_added",
               "security_corr_updated", "security_corr_deleted", "security_suppression_*", "security_sigma_library_added",
               "security_sigma_library_refresh")),
    ("handling", ("security_incident_status", "security_incidents_settled", "security_incidents_reopened", "security_case_created",
                  "security_case_updated", "security_case_note", "security_case_incidents", "security_block_approved",
                  "security_block_added", "security_block_auto", "security_block_rejected", "security_block_released",
                  "security_block_end_changed", "ai_conversation_to_case")),
)
# In the audit log, but nothing was changed by it: sign-ins, questions, searches, checks, tests, downloads, and what
# was started by hand although a schedule does it too. An action in neither list is counted as "other", so that a
# new one can never make the report say nothing was changed (tests/test_report_evidence.py asks for a decision).
NO_CHANGE = (
    "login_*", "logout", "alerting_signin", "*_failed", "*_test", "*_test_*", "alerting_test_notification", "notify_test_sent", "ai_tool_call",
    "search_started", "search_exported", "ai_chat", "ai_chat_stopped", "ai_answer_shared", "ai_blocklist_exported", "ai_conversation_deleted", "ai_conversation_pinned",
    "ai_conversation_renamed", "ai_handover",
    "ai_schedule_run", "ai_summary_pdf", "cve_lookup_test", "import_paused", "import_resumed", "import_rate_changed", "job_cancelled",
    "ipam_*_refreshed", "misp_sync", "offsite_run", "ops_agent_command", "ops_arrival_watched", "ops_check", "ops_message_viewed", "ops_messages_caught",
    "ops_perf_*", "pack_delete", "pack_edit", "pack_library_*", "pack_sensitive_kept", "pack_upload", "report_downloaded",
    "report_generate", "restore_drill_run", "restore_drills_exported", "schedule_run_now", "security_ai_*", "security_blind_check",
    "security_block_proposed", "security_block_observed", "security_briefing_sent", "security_digest_sent", "security_case_evidence_*", "security_corr_draft*",
    "security_decoys_draft*", "security_hunt*", "security_incidents_exported", "security_lookback", "security_lookback_cancel",
    "security_lookback_index_clear", "security_outcomes_checked", "security_rule_backtest", "security_run_now", "security_ti_refresh",
)


def clamp_days(v) -> int:
    try:
        return max(DAYS_MIN, min(int(v), DAYS_MAX))
    except (TypeError, ValueError):
        return DAYS_DEFAULT


# --- reading -----------------------------------------------------------------

def _rows(db, sql: str, args: tuple = ()) -> list[dict]:
    with db._lock:
        return [dict(r) for r in db.conn.execute(sql, args).fetchall()]


def _utc(s) -> datetime | None:
    """A stored time (UTC, with or without an offset) as an aware one."""
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d


def _archives(db, settings, a: str, b: str, now: datetime) -> dict:
    per = _rows(db, """SELECT COUNT(*) n, COALESCE(SUM(message_count), 0) records, COALESCE(SUM(file_size_bytes), 0) bytes
                       FROM archives WHERE status = 'completed' AND time_from >= ? AND time_from < ?""", (a, b))[0]
    daily = {r["d"]: int(r["m"] or 0) for r in _rows(
        db, """SELECT date(time_from, 'localtime') d, SUM(message_count) m FROM archives
               WHERE status = 'completed' AND time_from >= ? AND time_from < ? GROUP BY d""", (a, b))}
    servers = _rows(db, """SELECT server_name, COUNT(*) n, COALESCE(SUM(message_count), 0) records, MIN(time_from) first,
                           MAX(CASE WHEN time_to <= ? THEN time_to END) last
                           FROM archives WHERE status = 'completed' GROUP BY server_name ORDER BY records DESC""", (db._not_future(),))
    # every gap, not the first few: the ones of the period are the newest
    return {"coverage": db.get_archive_day_coverage(max_ranges=10 ** 6), "period": per, "daily": daily, "servers": servers,
            "stats": db.get_archive_stats()}


def _jobs(db, settings, a: str, b: str, now: datetime) -> dict:
    counts: dict[str, dict] = {}
    for r in _rows(db, "SELECT job_type, status, COUNT(*) n, MAX(completed_at) last FROM jobs "
                       "WHERE created_at >= ? AND created_at < ? GROUP BY job_type, status", (a, b)):
        c = counts.setdefault(r["job_type"], {"completed": 0, "failed": 0, "other": 0, "last": ""})
        c[r["status"] if r["status"] in ("completed", "failed") else "other"] += int(r["n"])
        if r["status"] == "completed":
            c["last"] = max(c["last"], str(r["last"] or ""))
    return {
        "counts": counts,
        "schedules": _rows(db, "SELECT name, job_type, cron_expr, config_json, enabled, last_run_at FROM schedules ORDER BY enabled DESC, name"),
        "failed": _rows(db, "SELECT job_type, created_at, source, error_message FROM jobs WHERE status = 'failed' "
                            "AND created_at >= ? AND created_at < ? ORDER BY created_at DESC LIMIT ?", (a, b, ROWS)),
        "keep_days": int(settings.retention.job_history_days or 0),
    }


_VERIFY_NOTE = re.compile(r"(?P<valid>\d+) valid, (?P<damaged>\d+) corrupted, (?:(?P<tampered>\d+) tampered, )?(?P<missing>\d+) missing of (?P<total>\d+)")
# of a run started by a person: VerifyResult.audit_text
_VERIFY_AUDIT = re.compile(r"checked=(?P<total>\d+) valid=(?P<valid>\d+) corrupted=(?P<damaged>\d+) tampered=(?P<tampered>\d+) missing=(?P<missing>\d+)")


def _check(at, m, ok: bool, total=None) -> dict:
    n = {k: int(v or 0) for k, v in m.groupdict().items()} if m else dict.fromkeys(("valid", "damaged", "tampered", "missing"))
    if m:       # also for a run from before 1.71, which did not count changed archives as a failure or name them
        n["tampered"] = max(n["tampered"], n["total"] - n["valid"] - n["damaged"] - n["missing"], 0)
        ok = ok and not (n["damaged"] or n["tampered"] or n["missing"])
    return {"total": total, **n, "at": at, "ok": ok}


def _integrity(db, settings, a: str, b: str, now: datetime) -> dict:
    state = {r["status"]: int(r["n"]) for r in _rows(db, "SELECT status, COUNT(*) n FROM archives GROUP BY status")}
    seal = _rows(db, """SELECT COUNT(*) n, COALESCE(SUM(checksum_sha256 IS NOT NULL AND checksum_sha256 <> ''), 0) sha,
                               COALESCE(SUM(hmac_sha256 IS NOT NULL AND hmac_sha256 <> ''), 0) mac
                        FROM archives WHERE status = 'completed'""")[0]
    checks = []
    for r in _rows(db, "SELECT status, completed_at, created_at, error_message, messages_done FROM jobs WHERE job_type = 'verify' "
                       "AND status IN ('completed', 'failed') AND created_at >= ? AND created_at < ? ORDER BY created_at DESC LIMIT ?",
                   (a, b, ROWS)):
        checks.append(_check(r["completed_at"] or r["created_at"], _VERIFY_NOTE.search(str(r["error_message"] or "")),
                             r["status"] == "completed", r["messages_done"] or None))
    for r in _rows(db, "SELECT timestamp, detail FROM audit_log WHERE action = 'verify_run' AND timestamp >= ? AND timestamp < ? "
                       "ORDER BY timestamp DESC LIMIT ?", (a, b, ROWS)):
        if m := _VERIFY_AUDIT.search(str(r["detail"] or "")):
            checks.append(_check(r["timestamp"], m, True))
    checks = sorted(checks, key=lambda c: _dt_to_str(_utc(c["at"])), reverse=True)[:ROWS]
    return {"state": state, "sealed": seal, "checks": checks, "hmac_on": bool(settings.integrity.enabled),
            "ledger": _rows(db, "SELECT COUNT(*) n, MAX(sealed_at) last FROM integrity_ledger")[0]}


def _copies(db, settings, a: str, b: str, now: datetime) -> dict:
    out = {"offsite_on": bool(settings.offsite.enabled), "offsite": None,
           "drill_on": bool(settings.restore_drill.enabled), "drill_every": int(settings.restore_drill.interval_days),
           "drills": _rows(db, "SELECT started_at, status, server_name, time_from, time_to, expected, read_count, indexed, error "
                               "FROM restore_drills WHERE started_at >= ? AND started_at < ? ORDER BY started_at DESC, id DESC LIMIT ?", (a, b, ROWS))}
    if out["offsite_on"]:
        from glogarch.offsite.targets import target_id
        out["offsite"] = {"kind": settings.offsite.kind, **db.offsite_counts(target_id(settings.offsite))}
    return out


def _access(db, settings, a: str, b: str, now: datetime) -> dict:
    who = _rows(db, """SELECT username, SUM(action = 'login_success') ok,
                              SUM(action IN ('login_failed', 'login_code_failed', 'login_limited')) bad,
                              MAX(CASE WHEN action = 'login_success' THEN timestamp END) last
                       FROM audit_log WHERE action IN ('login_success', 'login_failed', 'login_code_failed', 'login_limited')
                       AND timestamp >= ? AND timestamp < ? GROUP BY username ORDER BY ok DESC, bad DESC""", (a, b))
    done = []
    for key, pats in CHANGES:
        w = " OR ".join(["action GLOB ?"] * len(pats))
        r = _rows(db, f"SELECT COUNT(*) n, COUNT(DISTINCT username) people, MAX(timestamp) last FROM audit_log "
                      f"WHERE timestamp >= ? AND timestamp < ? AND ({w})", (a, b, *pats))[0]   # nosec B608 - only placeholders
        done.append({"key": key, **r})
    known = [p for _, pats in CHANGES for p in pats] + list(NO_CHANGE)
    r = _rows(db, "SELECT COUNT(*) n, COUNT(DISTINCT username) people, MAX(timestamp) last FROM audit_log WHERE timestamp >= ? "
                  f"AND timestamp < ? AND NOT ({' OR '.join(['action GLOB ?'] * len(known))})", (a, b, *known))[0]  # nosec B608 - only placeholders
    if r["n"]:
        done.append({"key": "other", **r})
    first = _rows(db, "SELECT MIN(timestamp) t FROM audit_log")[0]["t"]
    return {"accounts": who, "changes": done, "first": first, "two_step": len(db.two_step_accounts()),
            "two_step_required": bool(settings.web.two_step_required),
            "roles": [str(r) for r in (settings.web.allowed_graylog_roles or [])]}


def _graylog_audit(db, settings, a: str, b: str, now: datetime) -> dict:
    # a stored time may carry an offset: the text comparison (indexed) takes a day more on both sides
    lo, hi = _dt_to_str(_utc(a) - timedelta(days=1)), _dt_to_str(_utc(b) + timedelta(days=1))
    w = "timestamp >= ? AND timestamp <= ? AND julianday(timestamp) >= julianday(?) AND julianday(timestamp) < julianday(?)"
    who = _rows(db, f"""SELECT COALESCE(NULLIF(username, ''), '-') username, COUNT(*) n, COALESCE(SUM(is_sensitive), 0) important,
                               SUM(operation = 'auth.login' AND status_code >= 400) bad, MAX(timestamp) last
                        FROM api_audit WHERE {w} GROUP BY 1 ORDER BY n DESC""", (lo, hi, a, b))   # nosec B608 - fixed text
    return {"on": bool(settings.op_audit.enabled), "keep_days": int(settings.op_audit.retention_days), "accounts": who}


def _monitoring(db, settings, a: str, b: str, now: datetime) -> dict:
    from glogarch.security.detectors import DETECTORS
    cfg = settings.security
    runs = {r["status"]: int(r["n"]) for r in _rows(
        db, "SELECT status, COUNT(*) n FROM sec_runs WHERE started_at >= ? AND started_at < ? GROUP BY status", (a, b))}
    return {"on": bool(cfg.enabled), "every": int(cfg.interval_minutes), "fast": int(cfg.fast_minutes) if cfg.fast_enabled else 0,
            "runs": runs, "last": _rows(db, "SELECT MAX(finished_at) t FROM sec_runs WHERE status IN ('ok', 'partial')")[0]["t"],
            "detections": sum(1 for d in DETECTORS if (cfg.detectors.get(d.id) or {}).get("enabled", d.default_enabled)),
            "detections_all": len(DETECTORS),
            "sigma": _rows(db, "SELECT COUNT(*) n FROM sec_sigma_rules WHERE enabled = 1")[0]["n"],
            "corr": _rows(db, "SELECT COUNT(*) n FROM sec_corr_rules WHERE enabled = 1")[0]["n"]}


def _incidents(db, settings, a: str, b: str, now: datetime) -> dict:
    grid = _rows(db, "SELECT severity, status, COUNT(*) n FROM sec_incidents WHERE first_seen >= ? AND first_seen < ? "
                     "GROUP BY severity, status", (a, b))
    auto = _rows(db, "SELECT COUNT(*) n FROM sec_incidents WHERE first_seen >= ? AND first_seen < ? AND status = 'closed' "
                     "AND status_by = 'auto'", (a, b))[0]["n"]
    # until a person last changed the status; what closed by itself says nothing about how fast people are
    took = sorted(max(0.0, (_utc(r["status_at"]) - _utc(r["first_seen"])).total_seconds() / 3600) for r in _rows(
        db, "SELECT first_seen, status_at FROM sec_incidents WHERE first_seen >= ? AND first_seen < ? AND status <> 'open' "
            "AND status_at IS NOT NULL AND COALESCE(status_by, '') NOT IN ('', 'auto')", (a, b))
        if _utc(r["status_at"]) and _utc(r["first_seen"]))
    return {"grid": grid, "auto": auto, "people": len(took), "median_h": took[len(took) // 2] if took else None,
            "cases": _rows(db, "SELECT id, title, status, severity, assignee, created_at, closed_at FROM sec_cases "
                               "WHERE created_at < ? AND (status <> 'closed' OR closed_at >= ?) ORDER BY id DESC", (b, a)),
            "suppressions": _rows(db, "SELECT detector, entity, reason, created_by, created_at, expires_at, hits FROM sec_suppressions "
                                      "WHERE expires_at IS NULL OR expires_at > ? ORDER BY hits DESC, id DESC", (b,)),
            "keep_days": int(settings.security.retention_days),
            "evidence_files": _rows(db, "SELECT COUNT(*) n FROM audit_log WHERE action = 'security_case_evidence_downloaded' "
                                        "AND timestamp >= ? AND timestamp < ?", (a, b))[0]["n"],
            "ai": _rows(db, "SELECT COUNT(*) n FROM sec_ai_analyses WHERE created_at >= ? AND created_at < ?", (a, b))[0]["n"]}


def _intel(db, settings, a: str, b: str, now: datetime) -> dict:
    from glogarch.security.threat_intel import info
    feeds = _rows(db, "SELECT feed, refreshed_at, count, error FROM sec_ti_feeds ORDER BY feed")
    for f in feeds:
        f["name"] = info(f["feed"])["name"]
    return {"on": bool(settings.security.ti_enabled), "feeds": feeds, "every": int(settings.security.ti_refresh_hours)}


def clock_synchronised() -> bool | None:
    """Whether the kernel says its clock is kept in step; None where that cannot be asked."""
    try:
        buf = ctypes.create_string_buffer(512)          # struct timex is 208 bytes; all zero = only read
        state = ctypes.CDLL(None, use_errno=True).adjtimex(buf)
    except (OSError, AttributeError):
        return None
    return None if state < 0 else state != 5            # 5 = TIME_ERROR: not synchronised


def _clock(db, settings, a: str, b: str, now: datetime) -> dict:
    local = datetime.now().astimezone()
    return {"synchronised": clock_synchronised(), "zone": local.tzname() or "", "offset": local.strftime("%z")}


def _deletion(db, settings, a: str, b: str, now: datetime) -> dict:
    gone = _rows(db, "SELECT COUNT(*) n, COALESCE(SUM(message_count), 0) records, MAX(time_to) newest FROM archives "
                     "WHERE status = 'deleted' AND deleted_at >= ? AND deleted_at < ?", (a, b))[0]
    rules = []
    for s in _rows(db, "SELECT name, config_json, enabled FROM schedules WHERE job_type = 'cleanup'"):
        try:
            c = json.loads(s["config_json"] or "{}")
        except ValueError:
            c = {}
        rules.append({"name": s["name"], "enabled": bool(s["enabled"]),
                      "days": int(c.get("retention_days") or settings.retention.retention_days)})
    return {"gone": gone, "rules": rules, "days": int(settings.retention.retention_days), "on": bool(settings.retention.enabled)}


PARTS = {"archives": _archives, "jobs": _jobs, "integrity": _integrity, "copies": _copies, "access": _access,
         "graylog_audit": _graylog_audit, "monitoring": _monitoring, "incidents": _incidents, "intel": _intel,
         "clock": _clock, "deletion": _deletion}


def collect(db, settings, days: int = DAYS_DEFAULT, now: datetime | None = None, span: tuple | None = None) -> dict:
    """Everything the report says. A part that cannot be read is {"unread": why}.

    The period is the last `days` days up to now, or `span` (from, to) for a run with its own dates."""
    now = (now or datetime.now()).astimezone()
    days = clamp_days(days)
    start = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    if span:
        now = min(span[1].astimezone(), now)
        start = max(min(span[0].astimezone(), now), now - timedelta(days=DAYS_MAX))
        days = (now - start).days + 1
    a, b = _dt_to_str(start), _dt_to_str(now)
    facts: dict = {"days": days, "from": start, "to": now}
    for name, read in PARTS.items():
        try:
            facts[name] = read(db, settings, a, b, now)
        except Exception as e:
            log.warning("A part of the audit record could not be read; the report says so", part=name, error=str(e))
            facts[name] = {"unread": type(e).__name__}
    return facts


# --- what the records amount to, per control ---------------------------------

def states(f: dict) -> dict[str, str]:
    """Control -> records / partial / none / unread. About the records, never about the control being met."""
    def read(*parts):
        return all("unread" not in f[p] for p in parts)

    s: dict[str, str] = {}
    if read("intel"):
        fresh = [x for x in f["intel"]["feeds"] if (_utc(x["refreshed_at"]) or datetime.min.replace(tzinfo=timezone.utc)) >= f["from"]]
        s["A.5.7"] = YES if f["intel"]["on"] and fresh and not any(x["error"] for x in fresh) else PART if fresh else NO
    if read("incidents"):
        i = f["incidents"]
        total = sum(g["n"] for g in i["grid"])
        decided = sum(g["n"] for g in i["grid"] if g["status"] != "open")
        s["A.5.25"] = NO if not total else YES if decided else PART
        s["A.5.26"] = YES if i["people"] and i["cases"] else PART if i["people"] or i["cases"] else NO
        s["A.5.28"] = YES if i["evidence_files"] else PART if i["cases"] else NO
    if read("archives", "integrity"):
        n, g = f["archives"]["stats"].get("total", 0), f["integrity"]
        last = g["checks"][0] if g["checks"] else None
        s["A.5.33"] = NO if not n else YES if last and last["ok"] and g["hmac_on"] else PART
    if read("access"):
        ac = f["access"]
        signed = any(x["ok"] for x in ac["accounts"])
        s["A.8.5"] = NO if not signed else YES if ac["two_step_required"] else PART
        if read("graylog_audit"):
            changed, ops = any(c["n"] for c in ac["changes"]), bool(f["graylog_audit"]["accounts"])
            s["A.8.2"] = YES if changed and ops else PART if changed or ops else NO
    if read("deletion"):
        on = any(r["enabled"] for r in f["deletion"]["rules"])
        s["A.8.10"] = YES if on and f["deletion"]["gone"]["n"] else PART if on or f["deletion"]["gone"]["n"] else NO
    if read("copies"):
        c = f["copies"]
        copied = bool(c["offsite"] and c["offsite"]["copied"])
        whole = copied and not c["offsite"]["failed"]
        last = next((d for d in c["drills"] if d["status"] != "error"), None)      # "error" = could not be tried
        tried = bool(last) and last["status"] == "passed"
        s["A.8.13"] = YES if whole and tried else PART if copied or c["drills"] else NO
    if read("archives", "jobs"):
        new = f["archives"]["period"]["n"]
        runs = any(x["enabled"] and x["job_type"] == "export" for x in f["jobs"]["schedules"])
        s["A.8.15"] = YES if new and runs and not _missing_in(f) and not any(_outside(f)) else PART if new or f["archives"]["stats"].get("total", 0) else NO
    if read("monitoring"):
        m = f["monitoring"]
        good, bad = (sum(m["runs"].get(k, 0) for k in ks) for ks in (("ok", "partial"), ("error", "skipped")))
        s["A.8.16"] = NO if not good else YES if m["on"] and bad < good else PART
    if read("clock"):
        s["A.8.17"] = {True: YES, False: PART, None: NO}[f["clock"]["synchronised"]]
    return {c: s.get(c, "unread") for c, _ in CONTROLS}


def _missing_in(f: dict) -> list[list[str]]:
    """Days without archives that lie inside the period."""
    a = f["from"].date().isoformat()
    return [[max(x, a), y] for x, y in f["archives"]["coverage"]["missing_ranges"] if y >= a]


def _outside(f: dict) -> tuple[int, int]:
    """Days of the period before the first archive, and after the last one (archiving stopped, or is late)."""
    cov, a, b = f["archives"]["coverage"], f["from"].date(), f["to"].date()
    if not cov["last_day"]:
        return 0, 0
    first, last = (datetime.fromisoformat(cov[k]).date() for k in ("first_day", "last_day"))
    late = (b - max(last, a - timedelta(days=1))).days - 1      # the last day is not over yet
    return max(0, (min(first, b) - a).days), late if late >= LATE_DAYS else 0


# --- writing -----------------------------------------------------------------

class _W:
    """One language's words and formats."""

    def __init__(self, lang: str):
        self.lang = lang if lang in TEXT else "zh-TW"
        self.d = TEXT[self.lang]

    def __call__(self, key: str, **kw) -> str:
        s = self.d[key]
        for k, v in kw.items():
            s = s.replace("{" + k + "}", str(v))
        return s

    def n(self, v) -> str:
        return "-" if v is None else f"{int(v):,}"

    def at(self, v) -> str:
        d = v if isinstance(v, datetime) else _utc(v)
        return d.astimezone().strftime("%Y-%m-%d %H:%M") if d else "-"

    def size(self, v) -> str:
        from glogarch.report.graylog_data import _fmt_bytes
        return _fmt_bytes(v)

    def or_raw(self, prefix: str, v) -> str:
        """The word for a stored value; the value itself when it is one this version does not know."""
        return self.d.get(f"{prefix}_{v}", str(v or "-"))


def _table(title: str, columns: list, rows: list, align: str = "", note: str = "", desc: str = "") -> dict:
    """`align`: one letter per column, n = number."""
    return {"kind": "table", "title": title, "columns": columns, "rows": rows, "rows_note": note, "description": desc,
            "col_align": ["num" if c == "n" else "" for c in align.ljust(len(columns), "t")]}


def _say(title: str, text: str) -> dict:
    return {"kind": "text", "title": title, "text": text}


def _cut(s, n: int = 160) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[:n - 1] + "…"


def _more(w: _W, rows: list, shown: int = ROWS) -> str:
    return w("more", n=w.n(len(rows) - shown)) if len(rows) > shown else ""


def _sec_archives(f, w) -> list[dict]:
    x, cov = f["archives"], f["archives"]["coverage"]
    if not x["stats"].get("total"):
        return [_say("", w("arch_none"))]
    before, after = _outside(f)
    out = [_table(w("arch_facts"), [w("item"), w("value")], [
        [w("arch_all"), w("arch_all_v", n=w.n(x["stats"]["total"]), r=w.n(x["stats"]["total_messages"]), s=w.size(x["stats"]["total_bytes"]))],
        [w("arch_span"), w("arch_span_v", a=cov["first_day"] or "-", b=cov["last_day"] or "-", n=w.n(cov["days"]))],
        [w("arch_period"), w("arch_all_v", n=w.n(x["period"]["n"]), r=w.n(x["period"]["records"]), s=w.size(x["period"]["bytes"]))],
        [w("arch_missing"), w("arch_missing_v", n=w.n(cov["missing_days"])) if cov["missing_days"] else w("arch_missing_0")],
        *([[w("arch_outside"), w("arch_outside_v", a=w.n(before), b=w.n(after))]] if before or after else []),
        *([[w("arch_future"), w("arch_future_v", n=w.n(cov["future_days"]), t=cov["future_last"])]] if cov["future_days"] else []),
    ])]
    d, labels, values = f["from"].date(), [], []
    # a long period passes the same day twice: 01/02 of two different years must not read the same
    fmt = "%Y/%m/%d" if (f["to"].date() - d).days > 180 else "%m/%d"
    while d <= f["to"].date():
        labels.append(d.strftime(fmt))
        values.append(x["daily"].get(d.isoformat(), 0))
        d += timedelta(days=1)
    if any(values):
        out.append({"kind": "chart", "title": w("arch_chart"), "tall": True, "description": w("arch_chart_d"),
                    "config": builder.line_chart(labels, [{"label": w("arch_chart"), "data": values}])})
    if cov["missing_ranges"]:
        gaps = cov["missing_ranges"][::-1][:ROWS]
        left = cov["missing_ranges_total"] - len(gaps)
        out.append(_table(w("arch_gaps"), [w("from"), w("to")], gaps, desc=w("arch_gaps_d"),
                          note=w("more", n=w.n(left)) if left > 0 else ""))
    out.append(_table(w("arch_servers"), [w("server"), w("archives"), w("records"), w("arch_first"), w("arch_last")],
                      [[s["server_name"], w.n(s["n"]), w.n(s["records"]), w.at(s["first"]), w.at(s["last"])] for s in x["servers"][:ROWS]],
                      "tnn", _more(w, x["servers"])))
    return out


def _sec_jobs(f, w) -> list[dict]:
    x, out = f["jobs"], []
    if x["schedules"]:
        out.append(_table(w("sched"), [w("name"), w("kind"), w("when"), w("state"), w("last_run")],
                          [[s["name"], w.or_raw("job", s["job_type"]), s["cron_expr"], w("on") if s["enabled"] else w("off"),
                            w.at(s["last_run_at"])] for s in x["schedules"][:ROWS]], note=_more(w, x["schedules"])))
    else:
        out.append(_say(w("sched"), w("sched_none")))
    if x["counts"]:
        out.append(_table(w("jobs_done"), [w("kind"), w("job_ok"), w("job_failed"), w("job_other"), w("job_last")],
                          [[w.or_raw("job", k), w.n(c["completed"]), w.n(c["failed"]), w.n(c["other"]), w.at(c["last"])]
                           for k, c in sorted(x["counts"].items())], "tnnn",
                          note=w("jobs_kept", n=x["keep_days"]) if 0 < x["keep_days"] < f["days"] else ""))
    else:
        out.append(_say(w("jobs_done"), w("jobs_none")))
    if x["failed"]:
        total = sum(c["failed"] for c in x["counts"].values())
        out.append(_table(w("jobs_bad"), [w("time"), w("kind"), w("message")],
                          [[w.at(r["created_at"]), w.or_raw("job", r["job_type"]), _cut(r["error_message"])] for r in x["failed"]],
                          desc=w("raw_message"), note=w("more", n=w.n(total - len(x["failed"]))) if total > len(x["failed"]) else ""))
    return out


def _sec_integrity(f, w) -> list[dict]:
    x, st, seal = f["integrity"], f["integrity"]["state"], f["integrity"]["sealed"]
    bad = {k: st.get(k, 0) for k in ("corrupted", "missing", "tampered")}
    out = [_table(w("int_facts"), [w("item"), w("value")], [
        [w("int_sha"), w("int_sha_v", a=w.n(seal["sha"]), b=w.n(seal["n"]))],
        [w("int_hmac"), w("int_hmac_v", a=w.n(seal["mac"]), b=w.n(seal["n"])) if x["hmac_on"] else w("int_hmac_off")],
        [w("int_ledger"), w("int_ledger_v", n=w.n(x["ledger"]["n"]), t=w.at(x["ledger"]["last"])) if x["ledger"]["n"] else w("none_yet")],
        [w("int_bad"), w("int_bad_v", a=w.n(bad["corrupted"]), b=w.n(bad["missing"]), c=w.n(bad["tampered"]))],
    ])]
    kept = w("jobs_kept", n=f["jobs"]["keep_days"]) if f["jobs"] and 0 < f["jobs"]["keep_days"] < f["days"] else ""
    if x["checks"]:
        out.append(_table(w("int_checks"), [w("time"), w("result"), w("int_total"), w("int_valid"), w("int_damaged"), w("int_changed"), w("int_missing")],
                          [[w.at(c["at"]), w("ok") if c["ok"] else w("failed"), w.n(c["total"]), w.n(c["valid"]), w.n(c["damaged"]),
                            w.n(c["tampered"]), w.n(c["missing"])] for c in x["checks"]], "ttnnnnn", desc=w("int_checks_d"), note=kept))
    else:
        out.append(_say(w("int_checks"), " ".join(filter(None, (w("int_checks_none"), kept)))))
    return out


def _sec_copies(f, w) -> list[dict]:
    x, o, out = f["copies"], f["copies"]["offsite"], []
    if o:
        out.append(_table(w("offsite"), [w("item"), w("value")], [
            [w("off_kind"), w("off_s3") if o["kind"] == "s3" else w("off_path")],
            [w("off_done"), w("off_done_v", a=w.n(o["copied"]), b=w.n(o["archives"]))],
            [w("off_failed"), w.n(o["failed"])],
            [w("off_last"), w.at(o["last_copied_at"])],
            [w("off_wait"), w.at(o["oldest_pending"]) if o["oldest_pending"] else w("off_wait_0")]]))
    else:
        out.append(_say(w("offsite"), w("off_none")))
    if x["drills"]:
        out.append(_table(w("drill"), [w("time"), w("result"), w("server"), w("drill_expected"), w("drill_read"), w("drill_indexed")],
                          [[w.at(d["started_at"]), w({"passed": "passed", "failed": "failed"}.get(d["status"], "drill_error")), d["server_name"] or "-",
                            *("-" if d["status"] == "error" else w.n(d[k]) for k in ("expected", "read_count", "indexed"))] for d in x["drills"]], "tttnnn", desc=w("drill_d")))
    else:
        out.append(_say(w("drill"), w("drill_due", n=x["drill_every"]) if x["drill_on"] else w("drill_none")))
    out.append(_say(w("dbcopy"), w("dbcopy_v")))
    return out


def _sec_access(f, w) -> list[dict]:
    x = f["access"]
    late = _utc(x["first"]) if x["first"] else None
    out = [_table(w("acc_facts"), [w("item"), w("value")], [
        [w("acc_roles"), (w("list_sep").join(x["roles"]) or w("acc_roles_0"))],
        [w("acc_two"), w("acc_two_req") if x["two_step_required"] else w("acc_two_own")],
        [w("acc_two_n"), w.n(x["two_step"])],
        [w("acc_since"), w.at(x["first"])]], desc=w("acc_late") if late and late > f["from"] else "")]
    if x["accounts"]:
        out.append(_table(w("acc_signins"), [w("account"), w("acc_ok"), w("acc_bad"), w("acc_last")],
                          [[_cut(a["username"], 60) or w("acct_none"), w.n(a["ok"]), w.n(a["bad"]), w.at(a["last"])] for a in x["accounts"][:ROWS]],
                          "tnn", _more(w, x["accounts"])))
    else:
        out.append(_say(w("acc_signins"), w("acc_signins_0")))
    done = [c for c in x["changes"] if c["n"]]
    if done:
        out.append(_table(w("chg"), [w("chg_kind"), w("chg_n"), w("chg_people"), w("chg_last")],
                          [[w("chg_" + c["key"]), w.n(c["n"]), w.n(c["people"]), w.at(c["last"])] for c in done], "tnn", desc=w("chg_d")))
    else:
        out.append(_say(w("chg"), w("chg_0")))
    return out


def _sec_graylog(f, w) -> list[dict]:
    x = f["graylog_audit"]
    if not x["accounts"]:
        return [_say("", w("gl_0") if x["on"] else w("gl_off"))]
    a = x["accounts"]
    out = [_table(w("gl_facts"), [w("item"), w("value")], [
        [w("gl_n"), w.n(sum(r["n"] for r in a))], [w("gl_people"), w.n(len(a))],
        [w("gl_important"), w.n(sum(r["important"] or 0 for r in a))], [w("gl_bad"), w.n(sum(r["bad"] or 0 for r in a))]],
        desc=w("gl_kept", n=x["keep_days"]) if x["keep_days"] < f["days"] else "")]
    out.append(_table(w("gl_who"), [w("account"), w("gl_n"), w("gl_important"), w("gl_bad"), w("gl_last")],
                      [[_cut(r["username"], 60), w.n(r["n"]), w.n(r["important"]), w.n(r["bad"]), w.at(r["last"])] for r in a[:ROWS]],
                      "tnnn", _more(w, a)))
    return out


def _sec_monitoring(f, w) -> list[dict]:
    x, r = f["monitoring"], f["monitoring"]["runs"]
    if not x["on"] and not r:
        return [_say("", w("mon_off"))]
    return [_table(w("mon_facts"), [w("item"), w("value")], [
        [w("mon_state"), w("mon_on", n=x["every"]) if x["on"] else w("off")],
        [w("mon_fast"), w("mon_on", n=x["fast"]) if x["fast"] else w("off")],
        [w("mon_rules"), w("mon_rules_v", a=x["detections"], b=x["detections_all"], c=w.n(x["sigma"]), d=w.n(x["corr"]))],
        [w("mon_runs"), w("mon_runs_v", a=w.n(r.get("ok", 0)), b=w.n(r.get("partial", 0)), c=w.n(r.get("error", 0)), d=w.n(r.get("skipped", 0)))],
        [w("mon_last"), w.at(x["last"])]],
        desc=w("mon_kept", n=RUNS_KEPT_DAYS) if f["days"] > RUNS_KEPT_DAYS else "")]


def _sec_incidents(f, w) -> list[dict]:
    x, out = f["incidents"], []
    kept = w("inc_kept", n=x["keep_days"]) if x["keep_days"] < f["days"] else ""
    if x["grid"]:
        g = {(r["severity"], r["status"]): r["n"] for r in x["grid"]}
        sts = ("open", "acknowledged", "closed")
        out.append(_table(w("inc"), [w("severity"), *(w("st_" + s) for s in sts), w("total")],
                          [[w("sev_" + s), *(w.n(g.get((s, t), 0)) for t in sts), w.n(sum(g.get((s, t), 0) for t in sts))]
                           for s in ("high", "medium", "low")], "tnnnn", desc=w("inc_d"), note=kept))
    else:
        out.append(_say(w("inc"), " ".join(filter(None, (w("inc_0"), kept)))))
    rows = [[w("inc_people"), w.n(x["people"])], [w("inc_auto"), w.n(x["auto"])],
            [w("inc_median"), "-" if x["median_h"] is None else w("hours", n=f"{x['median_h']:,.1f}")],
            [w("inc_ai"), w.n(x["ai"])], [w("inc_files"), w.n(x["evidence_files"])]]
    out.append(_table(w("inc_done"), [w("item"), w("value")], rows, desc=w("inc_done_d")))
    if x["cases"]:
        out.append(_table(w("case"), [w("case_title"), w("state"), w("severity"), w("case_who"), w("case_from"), w("case_to")],
                          [[f"#{c['id']} {_cut(c['title'], 80)}", w.or_raw("cst", c["status"]), w.or_raw("sev", c["severity"]),
                            c["assignee"] or "-", w.at(c["created_at"]), w.at(c["closed_at"])] for c in x["cases"][:ROWS]],
                          note=_more(w, x["cases"])))
    else:
        out.append(_say(w("case"), w("case_0")))
    if x["suppressions"]:
        out.append(_table(w("sup"), [w("sup_what"), w("sup_why"), w("sup_who"), w("sup_until"), w("sup_hits")],
                          [[_cut(f"{s['entity'] or '*'} ({s['detector'] or '*'})", 90), _cut(s["reason"], 120) or w("sup_no_reason"), s["created_by"] or "-",
                            w.at(s["expires_at"]) if s["expires_at"] else w("sup_no_end"), w.n(s["hits"])] for s in x["suppressions"][:ROWS]],
                          "ttttn", _more(w, x["suppressions"]), w("sup_d")))
    return out


def _sec_intel(f, w) -> list[dict]:
    x = f["intel"]
    if not x["feeds"]:
        return [_say("", w("ti_0") if x["on"] else w("ti_off"))]
    return [_table(w("ti"), [w("name"), w("ti_n"), w("ti_at"), w("result")],
                   [[r["name"], w.n(r["count"]), w.at(r["refreshed_at"]), _cut(r["error"], 120) or w("ok")] for r in x["feeds"][:ROWS]],
                   "tn", desc=w("ti_d", n=x["every"]) if x["on"] else w("ti_stopped"))]


def _sec_clock(f, w) -> list[dict]:
    x = f["clock"]
    return [_table(w("clk"), [w("item"), w("value")], [
        [w("clk_state"), w({True: "clk_yes", False: "clk_no", None: "clk_unknown"}[x["synchronised"]])],
        [w("clk_zone"), f"{x['zone']} ({x['offset']})"], [w("clk_read"), w.at(f["to"])]], desc=w("clk_d"))]


def _sec_deletion(f, w) -> list[dict]:
    x = f["deletion"]
    rows = [[r["name"], w("days", n=w.n(r["days"])), w("on") if r["enabled"] else w("off")] for r in x["rules"]]
    out = [_table(w("del_rules"), [w("name"), w("del_keep"), w("state")], rows) if rows else _say(w("del_rules"), w("del_rules_0"))]
    g = x["gone"]
    out.append(_say(w("del_done"), w("del_done_v", n=w.n(g["n"]), r=w.n(g["records"]), t=w.at(g["newest"])) if g["n"] else w("del_done_0")))
    return out


# order of the report; the controls each part holds records for
SECTIONS = (("archives", _sec_archives), ("jobs", _sec_jobs), ("integrity", _sec_integrity), ("copies", _sec_copies),
            ("access", _sec_access), ("graylog_audit", _sec_graylog), ("monitoring", _sec_monitoring),
            ("incidents", _sec_incidents), ("intel", _sec_intel), ("clock", _sec_clock), ("deletion", _sec_deletion))


def build(f: dict, lang: str) -> dict:
    """{"kpis", "summary" (HTML), "period", "sections"} out of what `collect` read."""
    w = _W(lang)
    num = {name: i + 2 for i, (name, _) in enumerate(SECTIONS)}       # the table of contents numbers from 1
    st = states(f)
    over = _table("", [w("control"), w("shows"), w("state"), w("part")],
                  [[f"{c} {w('c_' + c)}", w("s_" + c), w("state_" + st[c]),
                    w("list_sep").join(w.n(num[p]) for p in (part, ALSO.get(c)) if p)] for c, part in CONTROLS],
                  "tttn", desc=w("over_d"))
    over["keep_words"] = w.lang == "en"
    sections = [{"type": "charts", "title": w("t_over"), "widgets": [over]}]
    for name, write in SECTIONS:
        if "unread" in f[name]:
            cards = [_say("", w("unread", e=f[name]["unread"]))]
        else:
            cards = write(f, w)
        about = w("list_sep").join(c for c, part in CONTROLS if name in (part, ALSO.get(c)))
        sections.append({"type": "charts", "title": w("t_" + name), "widgets": cards,
                         "description": w("about", c=about) if about else ""})
    sections.append({"type": "text", "title": w("t_limits"), "items": [w(f"limit_{i}") for i in range(1, 7)]})

    have = {s: sum(1 for v in st.values() if v == s) for s in (YES, PART, NO, "unread")}
    kpis = []
    if "unread" not in f["archives"]:
        kpis += [{"value": w.n(f["archives"]["coverage"]["days"]), "label": w("kpi_days")},
                 {"value": w.n(f["archives"]["stats"].get("total", 0)), "label": w("kpi_archives")}]
    if "unread" not in f["integrity"]:
        s = f["integrity"]["state"]
        kpis.append({"value": w.n(sum(s.get(k, 0) for k in ("corrupted", "missing", "tampered"))), "label": w("kpi_bad")})
    if "unread" not in f["incidents"]:
        kpis.append({"value": w.n(sum(g["n"] for g in f["incidents"]["grid"])), "label": w("kpi_inc")})
    period = f"{w.at(f['from'])} – {w.at(f['to'])}"
    gaps = [c for c, _ in CONTROLS if st[c] in (NO, "unread")]
    paras = [w("sum_what", p=period), w("sum_count", n=len(st), a=have[YES], b=have[PART], c=have[NO] + have["unread"])]
    if gaps:
        paras.append(w("sum_gaps", c=w("list_sep").join(f"{c} {w('c_' + c)}" for c in gaps)))
    paras.append(w("sum_judge"))
    return {"kpis": kpis, "period": period, "sections": sections, "states": st,
            "summary": "".join(f"<p>{html.escape(p)}</p>" for p in paras)}


def evidence(db, settings, days, lang: str, now: datetime | None = None, span: tuple | None = None) -> dict:
    return build(collect(db, settings, clamp_days(days), now, span), lang)
