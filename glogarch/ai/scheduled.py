# SPDX-License-Identifier: AGPL-3.0-or-later
"""Scheduled questions (1.39): the AI chat answers a question on a schedule, as the Graylog server's own
configured connection (no signed-in user is there at 08:00). Each run is a new conversation of the
schedule's owner; then, as chosen, a summary PDF (report history, e-mailed to the recipients) and a
notification to the configured channels with the start of the answer and a link to the conversation."""
from __future__ import annotations

import asyncio
import re
from datetime import datetime, timedelta

from glogarch.utils.logging import get_logger
from glogarch.utils.sanitize import sanitize

log = get_logger("ai.scheduled")

MAX_NAME = 100
MAX_QUESTION = 4000
MAX_RECIPIENTS = 20
MIN_GAP = timedelta(minutes=55)          # at most hourly: every run holds the model for minutes
EXCERPT = 1500
LANGS = ("en", "zh-TW", "ja")
_EMAIL = re.compile(r"[^@\s,;<>\"']+@[^@\s,;<>\"']+\.[^@\s,;<>\"']+")
_RUNNING: set[int] = set()               # schedule ids running in this process

_T = {
    "title": {"en": "Scheduled question", "zh-TW": "定期問答", "ja": "定期質問"},
    "open": {"en": "Open the conversation", "zh-TW": "開啟這則對話", "ja": "会話を開く"},
    "pdf": {"en": "Summary PDF e-mailed to {n} recipient(s).", "zh-TW": "摘要 PDF 已寄給 {n} 位收件者。",
            "ja": "要約 PDF を {n} 件の宛先に送信しました。"},
    "more": {"en": "(continued in the conversation)", "zh-TW": "（完整內容請開啟對話）", "ja": "（続きは会話で確認してください）"},
    "known": {"en": "ℹ️ Every address this answer names is on the known-benign list (the site's own addresses or "
                    "accepted suppressions).",
              "zh-TW": "ℹ️ 這次回答提到的位址都在已知正常清單內（自家位址或已接受的抑制規則）。",
              "ja": "ℹ️ この回答に出てくるアドレスはすべて既知の正常リスト（自組織のアドレスまたは承認済みの抑制ルール）にあります。"},
    "problem": {"en": "Scheduled question not completed", "zh-TW": "定期問答未完成", "ja": "定期質問が完了しませんでした"},
    "unchecked": {"en": "The answer was not sent as a result because it could not be checked against Graylog:",
                  "zh-TW": "這次的回答無法用 Graylog 的查詢結果核對，所以沒有當成結果送出：",
                  "ja": "回答を Graylog の検索結果で確認できなかったため、結果として送信していません："},
    "stopped": {"en": "The run stopped before asking the model:", "zh-TW": "執行在詢問模型前就停止了：",
                "ja": "モデルに質問する前に実行を停止しました："},
}
# a run stopped for one of these needs an administrator, so it is reported even when the schedule's
# own notification is off
CONFIG_PROBLEMS = ("is no longer configured", "No LLM server is configured")


class ScheduleError(ValueError):
    """A value the schedule cannot be saved with (the message says which)."""


def cron_problem(cron: str) -> str:
    """'' when the POSIX cron fires and at most hourly, else why not."""
    from apscheduler.triggers.cron import CronTrigger
    from glogarch.scheduler.scheduler import posix_cron_to_apscheduler
    c = " ".join(str(cron or "").split())
    if len(c.split()) != 5:
        return "The schedule needs five cron fields (minute hour day month weekday)"
    try:
        trig = CronTrigger.from_crontab(posix_cron_to_apscheduler(c))
        now = datetime.now().astimezone()
        a = trig.get_next_fire_time(None, now)
        b = trig.get_next_fire_time(a, a + timedelta(seconds=1)) if a else None
    except Exception as e:      # any bad field (a weekday 8 raised KeyError in the digest's cron)
        log.debug("Cron not accepted", cron=c, error=str(e)[:120])
        return "The schedule is not a valid cron expression"
    if a is None:
        return "The schedule never runs"
    if b is not None and b - a < MIN_GAP:
        return "A question can run at most once an hour"
    return ""


def clean(body: dict, settings, username: str) -> dict:
    """The values to store, checked; raises ScheduleError with the reason."""
    name = re.sub(r"\s+", " ", str(body.get("name") or "")).strip()[:MAX_NAME]
    if not name:
        raise ScheduleError("Give the schedule a name")
    question = str(body.get("question") or "").strip()
    if not question:
        raise ScheduleError("Write the question to ask")
    if len(question) > MAX_QUESTION:
        raise ScheduleError(f"Question too long (over {MAX_QUESTION} characters)")
    cron = " ".join(str(body.get("cron") or "").split())
    why = cron_problem(cron)
    if why:
        raise ScheduleError(why)
    server = str(body.get("server") or "")
    if server not in {s.name for s in settings.servers}:
        raise ScheduleError("Unknown server")
    llm_name = str(body.get("llm") or "")
    if llm_name and not any(x.name == llm_name for x in settings.ai.llm_servers):
        raise ScheduleError(f"Unknown LLM server {llm_name}")
    lang = body.get("lang") if body.get("lang") in LANGS else "en"
    raw = [x for x in re.split(r"[\s,;]+", str(body.get("recipients") or "")) if x]
    bad = [x for x in raw if not _EMAIL.fullmatch(x)]
    if bad:
        raise ScheduleError(f"Not an e-mail address: {bad[0][:80]}")
    if len(raw) > MAX_RECIPIENTS:
        raise ScheduleError(f"At most {MAX_RECIPIENTS} recipients")
    return {"name": name, "username": username, "server": server, "llm": llm_name, "lang": lang,
            "question": question, "cron": cron, "recipients": ",".join(dict.fromkeys(raw)),
            "notify": 1 if body.get("notify") is True else 0, "pdf": 0 if body.get("pdf") is False else 1,
            "enabled": 0 if body.get("enabled") is False else 1}


def excerpt(answer: str, limit: int = EXCERPT) -> tuple[str, bool]:
    """The start of an answer for a notification, as plain text: code blocks (dashboards, diagrams) and
    tables left out, heading marks and ** dropped (a notification channel shows them as written), UTC
    times in local time. `code spans` stay: the rich notification renders them."""
    text = re.sub(r"```.*?(?:```|\Z)", "", answer or "", flags=re.S)
    lines = []
    for line in text.split("\n"):
        t = line.strip()
        if t.startswith("|"):                 # a table row or its |---| rule
            continue
        t = re.sub(r"^#{1,6}\s+", "", t)
        lines.append(t.replace("**", ""))
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    try:
        from glogarch.ai.summary_report import localize_times
        text = localize_times(text)
    except Exception as e:
        log.debug("Scheduled answer times not localized", error=str(e))
    return (text, False) if len(text) <= limit else (text[:limit].rsplit("\n", 1)[0].rstrip(), True)


def _server_auth(srv) -> tuple[str, str]:
    return (srv.auth_token, "token") if getattr(srv, "auth_token", "") else (srv.username, srv.password)


async def run(settings, db, sid: int, source: str = "scheduled") -> dict:
    """One run of schedule `sid`: {status: ok|failed|skipped, conversation_id, error, pdf, mailed, notified}."""
    sched = db.ai_schedule(sid)
    if not sched:
        return {"status": "skipped", "error": "Schedule not found"}
    if sid in _RUNNING:
        return {"status": "skipped", "error": "This schedule is already running"}
    _RUNNING.add(sid)
    out = {"status": "failed", "conversation_id": None, "error": "", "pdf": None, "mailed": 0, "notified": 0}
    try:
        await _run(settings, db, sched, source, out)
    except Exception as e:
        out["error"] = sanitize(str(e))[:400] or type(e).__name__
        log.warning("Scheduled question failed", schedule=sched.get("name"), error=out["error"])
        if sched.get("notify") or any(p in out["error"] for p in CONFIG_PROBLEMS):
            try:
                out["notified"] = await _notify_problem(settings, sched, out.get("conversation_id"), "stopped",
                                                        [out["error"]])
            except Exception as ne:
                log.warning("Scheduled question problem not notified", schedule=sched.get("name"), error=str(ne))
    finally:
        _RUNNING.discard(sid)
        try:
            db.ai_schedule_ran(sid, out["status"], out["error"], out["conversation_id"])
        except Exception as e:
            log.warning("Scheduled question result not stored", schedule=sid, error=str(e))
    return out


async def _run(settings, db, sched: dict, source: str, out: dict) -> None:
    from glogarch.ai import llm
    from glogarch.ai.chat import run_chat
    from glogarch.ai.graylog_tools import Ctx
    from glogarch.web.routes.ai import conversation_title
    if not settings.ai.enabled:
        out.update(status="skipped", error="AI chat is turned off")
        return
    srv = next((s for s in settings.servers if s.name == sched["server"]), None)
    if srv is None:
        raise RuntimeError(f"Graylog server {sched['server']} is no longer configured")
    want = sched.get("llm") or ""
    if want and not any(x.name == want for x in settings.ai.llm_servers):
        # never the default instead: it may be another server, even one outside the private network
        raise RuntimeError(f"LLM server {want} is no longer configured")
    cfg = settings.ai.llm(want or None)
    if cfg is None:
        raise RuntimeError("No LLM server is configured")
    user = sched.get("username") or ""
    why = llm.limits_left(settings.ai, cfg, db, user)
    if why:
        raise RuntimeError(why)
    lang = sched.get("lang") or "en"
    ctx = Ctx(settings=settings, db=db, server=srv, auth=_server_auth(srv), username=user, channel="chat",
              local_data=True)
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
    cid = db.ai_create_conversation(user, srv.name, conversation_title(f"{sched['name']} · {stamp}"))
    out["conversation_id"] = cid
    db.ai_add_message(cid, "user", sched["question"])
    log.info("Scheduled question started", schedule=sched["name"], conversation=cid, source=source)

    async def emit(ev):          # nobody watches a scheduled run live
        return None

    res = await run_chat(cfg, ctx, [], sched["question"], lang, emit, ip="", username=user, theme="light")
    if not res.get("answer"):
        raise RuntimeError(res.get("error") or "The model gave no answer")
    for c in res.get("calls") or []:
        c["server"] = srv.name
    db.ai_add_message(cid, "assistant", res["answer"], model=res["model"], tools=res["tools"], tokens=res["tokens"],
                      elapsed_ms=res["elapsed_ms"], truncated=bool(res.get("truncated")), calls=res.get("calls") or [],
                      followups=res.get("followups") or [], llm=cfg.name, chart_ideas=res.get("chart_ideas") or [],
                      checks=res.get("checks") or {})
    problems = unchecked(res)
    if problems:
        # kept in the conversation for a person to read; no PDF, no e-mail, no "result" notification
        out["status"] = "failed"
        out["error"] = "; ".join(problems)[:400]
        out["notified"] = await _notify_problem(settings, sched, cid, "unchecked", problems)
        log.warning("Scheduled question answer not checked", schedule=sched["name"], conversation=cid,
                    problems=out["error"])
        return
    recipients = [r for r in (sched.get("recipients") or "").split(",") if r]
    pdf_path = pdf_name = None
    if sched.get("pdf"):
        pdf_path, pdf_name = await _summary_pdf(settings, db, ctx, cid, user, lang, cfg, sched["name"])
        out["pdf"] = pdf_name
        if recipients:
            from glogarch.report.generator import _email_pdf
            data = pdf_path.read_bytes()
            await asyncio.to_thread(_email_pdf, settings, recipients, f"{sched['name']} ({stamp})", data, pdf_name, lang)
            out["mailed"] = len(recipients)
    if sched.get("notify"):
        out["notified"] = await _notify(settings, sched, cid, res["answer"], out["mailed"], db=db, server=srv.name)
    out["status"] = "ok"
    log.info("Scheduled question finished", schedule=sched["name"], conversation=cid, pdf=pdf_name,
             mailed=out["mailed"], notified=out["notified"])


def unchecked(res: dict) -> list[str]:
    """Why an answer cannot go out as a scheduled result: cut off, finished with an error, written without
    querying Graylog, or every query failed. A scheduled question asks about the logs, so an answer with no
    query result behind it is not a result. [] = fine."""
    out = []
    if res.get("truncated"):
        out.append("The answer was cut off")
    if res.get("error"):
        out.append(f"The answer ended with an error: {str(res['error'])[:200]}")
    calls = [c for c in (res.get("calls") or []) if isinstance(c, dict)]
    if not calls:
        out.append("The answer was written without querying Graylog")
    elif not any(c.get("ok") for c in calls):
        out.append("Every Graylog query of the answer failed")
    return out


async def _notify_problem(settings, sched: dict, cid, kind: str, reasons: list[str]) -> int:
    from glogarch.notify.sender import _link, deliver_to_channels
    nl = getattr(settings.notify, "language", "en") or "en"
    L = {k: v.get(nl, v["en"]) for k, v in _T.items()}
    lines = [L[kind]] + [f"- {r}" for r in reasons]
    link = _link(f"/ai-chat?c={cid}") if cid else ""
    if link:
        lines.append(f"{L['open']}: {link}")
    ts = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    results = await deliver_to_channels(settings.notify, f"⚠️ {L['problem']}: {sched.get('name', '')}", "\n".join(lines),
                                        ts, rich=True)
    return sum(1 for r in results if r.get("success"))


async def _summary_pdf(settings, db, ctx, cid: int, user: str, lang: str, cfg, name: str):
    """The conversation's summary PDF as a report job (Task Log) and a report-history row of the owner."""
    import uuid
    from glogarch.core.models import JobRecord, JobStatus, JobType
    from glogarch.report.generator import _reports_dir
    from glogarch.web.routes import ai as R
    conv = db.ai_get_conversation(cid, user)
    job_id = str(uuid.uuid4())
    db.create_job(JobRecord(id=job_id, job_type=JobType.REPORT, status=JobStatus.RUNNING,
                            source="scheduled:ai-question", started_at=datetime.utcnow()))
    try:
        res = await R._make_summary_pdf(settings, db, ctx, conv, job_id, lang=lang, cfg=cfg, user=user, title=name,
                                        ids=None, titles={}, style_cfg=dict(settings.ai.summary_style or {}),
                                        cancelled=lambda: False)
    except Exception as e:
        db.update_job(job_id, status=JobStatus.FAILED, completed_at=datetime.utcnow(), error_message=sanitize(str(e))[:400])
        raise
    db.update_job(job_id, status=JobStatus.COMPLETED, completed_at=datetime.utcnow(), progress_pct=100.0,
                  messages_done=res["charts"], messages_total=res["charts"],
                  error_message=f"Scheduled question {name}: conversation {cid}")
    row = db.conn.execute("SELECT filename FROM report_history WHERE id = ?", (res["hist_id"],)).fetchone()
    fname = row[0]
    return _reports_dir(settings) / fname, fname


def _answer_known(settings, db, server: str, answer: str) -> bool:
    """Every address the answer names is the site's own or on an accepted suppression (1.41): the
    notification says so at the top, and is still sent."""
    if db is None:
        return False
    try:
        from glogarch.ai.summary_report import _addrs
        from glogarch.security.known_benign import answer_is_known
        return answer_is_known(settings, db, server, _addrs(answer or ""))
    except Exception as e:
        log.warning("Known-benign check of a scheduled answer skipped", error=str(e)[:200])
        return False


async def _notify(settings, sched: dict, cid: int, answer: str, mailed: int, *, db=None, server: str = "") -> int:
    from glogarch.notify.sender import _link, deliver_to_channels
    nl = getattr(settings.notify, "language", "en") or "en"
    L = {k: v.get(nl, v["en"]) for k, v in _T.items()}
    text, cut = excerpt(answer)
    lines = [text]
    if _answer_known(settings, db, server, answer):
        lines.insert(0, L["known"])
    if cut:
        lines.append(L["more"])
    if mailed:
        lines.append(L["pdf"].replace("{n}", str(mailed)))
    link = _link(f"/ai-chat?c={cid}")
    if link:
        lines.append(f"{L['open']}: {link}")
    ts = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    results = await deliver_to_channels(settings.notify, f"🗓 {L['title']}: {sched['name']}", "\n\n".join(lines), ts, rich=True)
    for r in results:
        if not r.get("success"):
            log.warning("Scheduled question notification failed", channel=r.get("channel"), error=r.get("error"))
    return sum(1 for r in results if r.get("success"))
