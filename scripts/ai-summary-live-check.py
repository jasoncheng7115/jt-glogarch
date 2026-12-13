#!/usr/bin/env python3
"""Real AI summary PDF from a real conversation, for every release check.

Run ON the jt-glogarch host, as the service user, while the service keeps running:

    sudo -u jt-glogarch env HOME=/opt/jt-glogarch PLAYWRIGHT_BROWSERS_PATH=/opt/jt-glogarch/.playwright \\
        TMPDIR=/opt/jt-glogarch/.playwright/tmp python3 ai-summary-live-check.py --conversation 19 --user admin

- The live database is only READ: it is copied (sqlite online backup) to --work, and the job and the
  report-history row go into the copy, so the running service's write lock is never touched.
- Graylog is queried read-only with the configured server connection (the browser's Graylog
  session is not available here); the summary text uses the configured LLM server.
- Prints "DONE <hist_id> <charts> <text_error> <file name>"; the PDF is in the reports folder.
- Then checks the layout (pdf-layout-check.py next to this script): a section title alone at the foot
  of a page fails the run; pages left mostly empty are listed.
  Then render every page (fitz) and read them: cover rows, findings, every picture (dashboard
  blocks whole and light, none cut at a page end), timelines (events / columns / bars), charts,
  recommendations and the query list.
"""
import argparse
import asyncio
import os
import tempfile
import sqlite3
import sys
import traceback
import uuid
from datetime import datetime


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="/opt/jt-glogarch/config.yaml")
    ap.add_argument("--conversation", type=int, required=True)
    ap.add_argument("--user", default="admin")
    ap.add_argument("--title", default="")
    ap.add_argument("--lang", default="zh-TW")
    ap.add_argument("--work", default="")      # default: a new private temp folder
    a = ap.parse_args()

    from glogarch.ai.graylog_tools import Ctx
    from glogarch.core.config import load_settings
    from glogarch.core.database import ArchiveDB
    from glogarch.core.models import JobRecord, JobStatus, JobType
    from glogarch.web.routes import ai as R

    settings = load_settings(a.config)
    a.work = a.work or tempfile.mkdtemp(prefix="jtsum-")
    os.makedirs(a.work, exist_ok=True)
    copy = os.path.join(a.work, "jtsum.db")
    src = sqlite3.connect("file:" + settings.database_path + "?mode=ro", uri=True)
    dst = sqlite3.connect(copy)
    src.backup(dst)
    dst.close()
    src.close()
    db = ArchiveDB(copy)
    conv = db.ai_get_conversation(a.conversation, a.user)
    if not conv:
        sys.exit(f"conversation {a.conversation} of {a.user} not found")
    srv = next(s for s in settings.servers if s.name == (conv.get("server") or settings.servers[0].name))
    auth = (srv.auth_token, "token") if getattr(srv, "auth_token", "") else (srv.username, srv.password)
    ctx = Ctx(settings=settings, db=db, server=srv, auth=auth, username=a.user, channel="chat")
    cfg = settings.ai.llm(None)
    job_id = str(uuid.uuid4())
    db.create_job(JobRecord(id=job_id, job_type=JobType.REPORT, status=JobStatus.RUNNING,
                            source="manual:ai-summary", started_at=datetime.utcnow()))
    R._SUMMARY_JOBS[job_id] = {"user": a.user, "cid": a.conversation, "hist_id": None, "error": "", "done": False}
    try:
        res = asyncio.run(R._make_summary_pdf(settings, db, ctx, conv, job_id, lang=a.lang, cfg=cfg, user=a.user,
                                              title=a.title or conv.get("title") or "", ids=None, titles={},
                                              style_cfg=dict(settings.ai.summary_style or {}), cancelled=lambda: False))
        h = db.conn.execute("select filename from report_history where id=?", (res["hist_id"],)).fetchone()
        print("DONE", res["hist_id"], res["charts"], res["text_error"] or "-", h[0] if h else "")
        if h:
            # the layout check: a section title alone at the foot of a page fails the run
            import importlib.util
            from glogarch.report.generator import _reports_dir
            spec = importlib.util.spec_from_file_location(
                "pdf_layout_check", os.path.join(os.path.dirname(os.path.abspath(__file__)), "pdf-layout-check.py"))
            lc = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(lc)
            r = lc.check(str(_reports_dir(settings) / h[0]))
            for t in r["alone"]:
                print(f"TITLE ALONE page {t['page']}: {t['title']}")
            for t in r["thin"]:
                print(f"low page {t['page']}: content ends at {t['fill']}%")
            print(f"LAYOUT pages {r['pages']}, titles alone {len(r['alone'])}, low pages {len(r['thin'])}")
            if r["alone"]:
                sys.exit(1)
    except Exception:
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
