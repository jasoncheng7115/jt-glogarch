# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Evidence a case keeps from an AI chat conversation.

A conversation saved as a case keeps more than its text: each dashboard, diagram,
reference and record on its own and viewable, the conversation rendered (not raw
Markdown), and the matching log messages as compressed .json.

The case keeps its OWN copy (a conversation can be deleted, a case cannot):
- the conversation (questions, answers, the queries behind each answer), rendered on the page;
- every dashboard / diagram block of the answers (the blocks the preview offers), shown in the same sandbox;
- the queries the AI ran (with a Graylog link worked out when read);
- the summary PDFs made for the conversation (copied, sha256 checked);
- the log messages that matched each query, fetched again with the same query and absolute range
  through the user's own Graylog session, as one `.json.gz` per query plus a manifest (sha256 each).

Items are written through `ArchiveDB.add_case_artifacts` only. Log content is sensitive: it goes to
the evidence files and nowhere else (never a log line, an audit detail or an error text).
"""
from __future__ import annotations

import asyncio
import gzip
import hashlib
import json
import os
import re
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from glogarch.utils.logging import get_logger

log = get_logger("security.case_evidence")

CONV_MAX_CHARS = 2_000_000       # the conversation copy
MAX_BLOCKS = 40                  # dashboard / diagram items per save
MAX_CALLS = 300                  # recorded queries per save
LOG_QUERIES_MAX = 30             # queries whose messages are fetched
LOG_PER_QUERY = 10_000           # messages per query file
LOG_TOTAL = 50_000               # messages per save
LOG_TOTAL_BYTES = 50 * 1024 * 1024   # compressed bytes per save
# A query with more matches than its share (100,000, say) keeps the OLDEST half
# and the NEWEST half (it used to keep the oldest 10,000 only, and the end of an incident is often what matters).
# The rest can be saved in full on request (start_full_collection), paced like the API export.
FULL_MAX_MESSAGES = 1_000_000         # one full save; more = read the archives / an export
FULL_CASE_BYTES = 2 * 1024 ** 3       # every evidence file of one case together
FULL_MIN_FREE_BYTES = 1024 ** 3       # free disk a full save leaves at least
FULL_PROGRESS_SEC = 3                 # how often a full save writes its progress
FULL_EST_BYTES_PER_MSG = 400          # compressed size guess when the sampled file cannot tell
PDF_MAX_BYTES = 100 * 1024 * 1024

KINDS = ("conversation", "html", "mermaid", "svg", "markdown", "queries", "summary_pdf", "logs", "manifest")
PREVIEW_KINDS = ("html", "mermaid", "svg", "markdown")
FILE_KINDS = ("summary_pdf", "logs", "manifest")

_RUNNING: set[int] = set()       # artifact ids being collected in this process
_RUN_LOCK = threading.Lock()
_CANCEL: set[int] = set()        # full saves asked to stop
_PROGRESS: dict[int, dict] = {}  # artifact id -> {fetched, total, want} while its query is being read
_FULL_SERVERS: dict[str, int] = {}   # server name -> the full save running against it (one at a time)

_WORDS = {
    "en": {"block": "(left out here, kept as the attachment “{t}”)", "html": "HTML dashboard",
           "mermaid": "Mermaid diagram", "svg": "SVG drawing", "markdown": "Markdown document"},
    "zh-TW": {"block": "（此處省略，已另存為附件「{t}」）", "html": "HTML 看板", "mermaid": "Mermaid 圖",
              "svg": "SVG 圖", "markdown": "Markdown 文件"},
    "ja": {"block": "（ここでは省略し、添付「{t}」として保存しました）", "html": "HTML ダッシュボード",
           "mermaid": "Mermaid 図", "svg": "SVG 図", "markdown": "Markdown 文書"},
}


def evidence_root(db_path: str) -> Path:
    """Next to the database (like the pack library), never on the archive path. JT_CASE_EVIDENCE overrides."""
    env = os.environ.get("JT_CASE_EVIDENCE", "").strip()
    return Path(env) if env else Path(db_path).resolve().parent / "case-evidence"


def case_dir(db_path: str, case_id: int, create: bool = False) -> Path:
    d = evidence_root(db_path) / f"case-{int(case_id)}"
    if create:
        evidence_root(db_path).mkdir(mode=0o700, parents=True, exist_ok=True)
        d.mkdir(mode=0o700, exist_ok=True)
        for p in (evidence_root(db_path), d):
            try:
                os.chmod(p, 0o700)
            except OSError as e:
                log.warning("Case evidence: could not set the folder mode", error=type(e).__name__)
    return d


def evidence_file(db_path: str, case_id: int, name: str | None) -> Path | None:
    """The stored file of an item, only inside its case folder (a name is never a path)."""
    if not name or "/" in name or "\\" in name or name.startswith("."):
        return None
    p = case_dir(db_path, case_id) / name
    try:
        p.resolve().relative_to(case_dir(db_path, case_id).resolve())
    except ValueError:
        return None
    return p


def _ident(msg: dict) -> str:
    """The same identity GraylogSearch de-duplicates by: message id, else the whole message."""
    mid = msg.get("gl2_message_id") or msg.get("_id")
    return str(mid) if mid else json.dumps(msg, sort_keys=True, default=str)


def _sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _private(p: Path) -> None:
    try:
        os.chmod(p, 0o600)
    except OSError as e:
        log.warning("Case evidence: could not set the file mode", error=type(e).__name__)


def _block_title(kind: str, question: str, n: int, lang: str) -> str:
    w = _WORDS.get(lang) or _WORDS["en"]
    q = re.sub(r"\s+", " ", question or "").strip()
    q = q[:60] + ("…" if len(q) > 60 else "")
    return f"{w.get(kind, kind)} {n}" + (f" · {q}" if q else "")


SPAN_JOIN = timedelta(minutes=1)    # ranges this close count as one


def _iso(v) -> datetime | None:
    if not isinstance(v, str) or not v:
        return None
    try:
        d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (d.astimezone(timezone.utc) if d.tzinfo else d.replace(tzinfo=timezone.utc)).replace(tzinfo=None)


def plan_items(conv: dict, lang: str) -> list[dict]:
    """The items a conversation becomes (no files yet): conversation, blocks, queries, log placeholders."""
    from glogarch.ai.chat import visible_answer
    from glogarch.web.routes.ai import _FENCE, preview_blocks
    w = _WORDS.get(lang) or _WORDS["en"]
    cid = conv.get("id")
    items: list[dict] = []
    blocks: list[dict] = []
    calls: list[dict] = []
    msgs: list[dict] = []
    question = ""
    counts: dict[str, int] = {}
    for m in conv.get("messages") or []:
        role = m.get("role")
        if role == "user":
            question = str(m.get("content") or "")
            msgs.append({"role": "user", "content": question, "created_at": m.get("created_at")})
            continue
        if role != "assistant":
            continue
        text = visible_answer(str(m.get("content") or ""))
        mine = []
        for kind, src in preview_blocks(text):
            if len(blocks) >= MAX_BLOCKS:
                break
            counts[kind] = counts.get(kind, 0) + 1
            title = _block_title(kind, question, counts[kind], lang)
            blocks.append({"kind": kind, "title": title, "content": src, "message_id": m.get("id"),
                           "conversation_id": cid, "meta": {"chars": len(src)}})
            mine.append((src, title))

        def keep(mt, mine=mine):
            # every dashboard / diagram is its own item: the conversation names it instead of holding its code
            src = mt.group(2)
            title = next((t_ for s_, t_ in mine if s_ == src), "")
            if not title:
                return mt.group(0)
            return w["block"].replace("{t}", title)
        shown = _FENCE.sub(keep, text)
        mc = []
        for c in (m.get("calls") or [])[:MAX_CALLS]:
            rec = {k: c.get(k) for k in ("name", "args", "ok", "error", "query", "range", "count", "rows", "ms", "server", "web", "cve")}
            rec["server"] = c.get("server") or conv.get("server") or ""
            mc.append(rec)
        calls += mc
        msgs.append({"role": "assistant", "content": shown, "created_at": m.get("created_at"), "id": m.get("id"),
                     "model": m.get("model"), "calls": mc, "truncated": bool(m.get("truncated")),
                     "stopped": bool(m.get("stopped_at"))})
    body = json.dumps({"conversation_id": cid, "title": conv.get("title") or "", "server": conv.get("server") or "",
                       "messages": msgs}, ensure_ascii=False, default=str)
    cut = len(body) > CONV_MAX_CHARS
    if cut:     # still valid JSON: drop the oldest answers' text until it fits
        for mm in msgs:
            if len(body) <= CONV_MAX_CHARS:
                break
            if mm["role"] == "assistant" and len(mm["content"]) > 2000:
                mm["content"] = mm["content"][:2000] + "\n\n…"
                body = json.dumps({"conversation_id": cid, "title": conv.get("title") or "",
                                   "server": conv.get("server") or "", "messages": msgs}, ensure_ascii=False, default=str)
    items.append({"kind": "conversation", "title": conv.get("title") or f"#{cid}", "content": body,
                  "conversation_id": cid, "meta": {"messages": len(msgs), "cut": cut}})
    items += blocks
    if calls:
        items.append({"kind": "queries", "title": str(len(calls)), "conversation_id": cid,
                      "content": json.dumps(calls, ensure_ascii=False, default=str),
                      "meta": {"calls": len(calls)}})
    n_logs = 0
    for (server, q), spans in log_spans(calls).items():
        for f, t, tool in spans:
            n_logs += 1
            if n_logs > LOG_QUERIES_MAX:
                return items
            items.append({"kind": "logs", "title": q or "*", "state": "collecting", "conversation_id": cid,
                          "meta": {"query": q, "range": {"from": f, "to": t}, "server": server, "tool": tool}})
    return items


def log_spans(calls: list[dict]) -> dict:
    """{(server, query): [(from, to, tool)]} for the successful calls, in order of first use. The same
    query asked again a few seconds later ("last 24 hours" twice) overlaps its earlier range: it becomes
    ONE span over both, so the case holds those messages once (2026-11-29: a real conversation saved
    three queries twice each, 10,000 messages of `*` among them)."""
    from glogarch.ai.graylog_tools import call_search
    out: dict = {}
    for c in calls:
        # the same search "Open in Graylog" runs: the query AND the arguments that narrowed it
        q, rng = call_search(c), c.get("range") or {}
        f, t = _iso(rng.get("from")), _iso(rng.get("to"))
        if not (q is not None and f and t):
            continue
        out.setdefault((c.get("server") or "", q), []).append((f, t, rng["from"], rng["to"], c.get("name")))
    merged: dict = {}
    for key, spans in out.items():
        spans.sort(key=lambda x: x[0])
        cur: list = []
        for f, t, fs, ts, tool in spans:
            if cur and f <= cur[1] + SPAN_JOIN:
                if t > cur[1]:
                    cur[1], cur[3] = t, ts
                continue
            if cur:
                merged.setdefault(key, []).append((cur[2], cur[3], cur[4]))
            cur = [f, t, fs, ts, tool]
        merged.setdefault(key, []).append((cur[2], cur[3], cur[4]))
    return merged


def summary_pdfs(db, conv_id: int, username: str) -> list[dict]:
    """Summary PDFs made for this conversation: the job note names the conversation, the history row
    was written inside that job's run by the same user."""
    out = []
    jobs = db.conn.execute(
        "SELECT started_at, completed_at FROM jobs WHERE source = 'manual:ai-summary' AND status = 'completed' "
        "AND (error_message = ? OR error_message LIKE ?)",
        (f"ai-summary conversation={int(conv_id)}", f"ai-summary conversation={int(conv_id)} %")).fetchall()
    for j in jobs:
        if not j["started_at"] or not j["completed_at"]:
            continue
        for h in db.conn.execute(
                "SELECT id, file_path, filename, sha256, title, created_at FROM report_history WHERE report_name = 'ai-summary' "
                "AND status = 'completed' AND triggered_by = ? AND created_at >= ? AND created_at <= ?",
                (f"ai:{username}", j["started_at"], j["completed_at"])).fetchall():
            if all(o["id"] != h["id"] for o in out):
                out.append(dict(h))
    return out


def copy_pdfs(db_path: str, case_id: int, pdfs: list[dict], conv_id: int) -> list[dict]:
    """Copies each PDF into the case folder; an item per PDF (sha256 compared with the history's)."""
    items = []
    for h in pdfs:
        src = Path(h["file_path"])
        meta = {"history_id": h["id"], "filename": h["filename"], "made_at": h["created_at"]}
        try:
            if not src.is_file() or src.stat().st_size > PDF_MAX_BYTES:
                raise FileNotFoundError("missing or too large")
            d = case_dir(db_path, case_id, create=True)
            name = f"summary-{int(h['id'])}.pdf"
            dst = d / name
            with open(src, "rb") as fi, open(dst, "wb") as fo:
                for chunk in iter(lambda: fi.read(1 << 20), b""):
                    fo.write(chunk)
            _private(dst)
            sha = _sha256_file(dst)
            meta["sha256_matches_report"] = (not h.get("sha256")) or sha == h["sha256"]
            items.append({"kind": "summary_pdf", "title": h.get("title") or h["filename"], "file_name": name,
                          "sha256": sha, "size_bytes": dst.stat().st_size, "conversation_id": conv_id, "meta": meta})
        except OSError as e:
            meta["error"] = f"The PDF could not be copied ({type(e).__name__})"
            items.append({"kind": "summary_pdf", "title": h.get("title") or h["filename"], "state": "failed",
                          "conversation_id": conv_id, "meta": meta})
    return items


def is_running(artifact_id: int) -> bool:
    with _RUN_LOCK:
        return artifact_id in _RUNNING


def start_log_collection(db, case_id: int, jobs: list[dict], manifest_id: int | None) -> None:
    """jobs: {id, server (GraylogServerConfig with the user's credentials), query, range}. Runs in a
    thread with its own loop: gzip + JSON work never sits on the web server's event loop."""
    if not jobs:
        return
    with _RUN_LOCK:
        _RUNNING.update(j["id"] for j in jobs)
        if manifest_id:
            _RUNNING.add(manifest_id)
    threading.Thread(target=lambda: asyncio.run(_collect(db, case_id, jobs, manifest_id)),
                     name=f"case-evidence-{case_id}", daemon=True).start()


async def _newest(search, q: str, t_from, t_to, n: int) -> list[dict]:
    """The n newest matches, newest first (n <= LOG_PER_QUERY, inside Graylog's 10,000 window)."""
    out: list[dict] = []
    while len(out) < n:
        want = min(1000, n - len(out))
        r = await search.search_messages(q, t_from, t_to, limit=want, offset=len(out), sort_order="desc")
        out += r.messages
        if len(r.messages) < want:
            break
        await asyncio.sleep(0.05)
    return out[:n]


async def _fetch_one(db, case_id: int, job: dict, budget: dict) -> dict:
    from glogarch.core.config import RateLimitConfig
    from glogarch.graylog.client import GraylogClient
    from glogarch.graylog.search import GraylogSearch
    from glogarch.ratelimit.limiter import RateLimiter
    q = job["query"] or "*"
    t_from, t_to = _iso(job["range"]["from"]), _iso(job["range"]["to"])
    meta = {"query": job["query"], "range": job["range"], "server": job["server"].name, "tool": job.get("tool"),
            "cap": LOG_PER_QUERY}
    d = case_dir(db.db_path, case_id, create=True)
    name = f"logs-{int(job['id'])}.json.gz"
    path = d / name
    client = GraylogClient(job["server"], RateLimiter(RateLimitConfig()))
    fetched = 0
    prog = _PROGRESS[job["id"]] = {"fetched": 0, "total": None, "want": None}
    try:
        search = GraylogSearch(client, delay_between_requests_ms=50)
        total = int(await search.count_messages(q, t_from, t_to) or 0)
        cap = max(0, min(LOG_PER_QUERY, LOG_TOTAL - budget["messages"]))
        prog.update(total=total, want=min(cap, total))
        # more than fits: the oldest half and the newest half, so the start AND the end of what happened are kept
        n_head = cap if total <= cap else (cap + 1) // 2
        n_tail = 0 if total <= cap else cap - n_head
        head_ids: set[str] = set()
        head_to = tail_from = None
        n_tail_kept = 0
        with gzip.open(path, "wt", encoding="utf-8", compresslevel=6) as f:
            f.write("[\n")
            over = False
            if total and cap:
                async for batch in search.iter_all_messages(q, t_from, t_to, batch_size=1000):
                    for msg in batch:
                        if fetched >= n_head:
                            break
                        f.write((",\n" if fetched else "") + json.dumps(msg, ensure_ascii=False, default=str))
                        fetched += 1
                        if n_tail:
                            head_ids.add(_ident(msg))
                            head_to = msg.get("timestamp") or head_to
                    prog["fetched"] = fetched
                    over = budget["bytes"] + path.stat().st_size >= LOG_TOTAL_BYTES
                    if fetched >= n_head or over:
                        break
            if n_tail and not over:
                tail = [m for m in await _newest(search, q, t_from, t_to, n_tail)
                        if _ident(m) not in head_ids]
                tail.reverse()
                for msg in tail:
                    f.write((",\n" if fetched else "") + json.dumps(msg, ensure_ascii=False, default=str))
                    fetched += 1
                    n_tail_kept += 1
                prog["fetched"] = fetched
                tail_from = tail[0].get("timestamp") if tail else None
            f.write("\n]\n")
        _private(path)
        size = path.stat().st_size
        budget["messages"] += fetched
        budget["bytes"] += size
        sha = _sha256_file(path)
        meta.update({"total": total, "fetched": fetched, "truncated": fetched < total,
                     "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
        if n_tail:
            meta.update({"sampled": "head_tail", "head": fetched - n_tail_kept, "tail": n_tail_kept,
                         "head_to": head_to, "tail_from": tail_from})
        if fetched < total:
            meta["capped_by"] = "query" if cap >= LOG_PER_QUERY and not over else "total"
        db.update_case_artifact(job["id"], state="done", file_name=name, sha256=sha, size_bytes=size, meta=meta)
        return {**meta, "artifact_id": job["id"], "file": name, "sha256": sha, "size_bytes": size}
    except Exception as e:      # noqa: BLE001 - recorded on the item, never the messages themselves
        try:
            path.unlink(missing_ok=True)
        except OSError as e2:
            log.warning("Case evidence: partial file left", error=type(e2).__name__)
        from glogarch.utils.errtext import exc_text
        err = exc_text(e)[:300]
        meta["error"] = err
        log.warning("Case evidence: a query could not be fetched", case=case_id, artifact=job["id"],
                    error=type(e).__name__)
        db.update_case_artifact(job["id"], state="failed", meta=meta)
        return {**meta, "artifact_id": job["id"]}
    finally:
        _PROGRESS.pop(job["id"], None)
        await client.close()


async def _collect(db, case_id: int, jobs: list[dict], manifest_id: int | None) -> None:
    budget = {"messages": 0, "bytes": 0}
    done = []
    try:
        for job in jobs:
            try:
                if budget["messages"] >= LOG_TOTAL or budget["bytes"] >= LOG_TOTAL_BYTES:
                    meta = {"query": job["query"], "range": job["range"], "server": job["server"].name,
                            "skipped": "total"}
                    db.update_case_artifact(job["id"], state="skipped", meta=meta)
                    done.append({**meta, "artifact_id": job["id"]})
                    continue
                done.append(await _fetch_one(db, case_id, job, budget))
            finally:
                with _RUN_LOCK:
                    _RUNNING.discard(job["id"])
        if manifest_id:
            d = case_dir(db.db_path, case_id, create=True)
            name = f"manifest-{int(manifest_id)}.json"
            man = {"case": case_id, "made_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                   "limits": {"per_query": LOG_PER_QUERY, "total": LOG_TOTAL, "total_bytes": LOG_TOTAL_BYTES},
                   "files": [{k: x.get(k) for k in ("artifact_id", "file", "sha256", "size_bytes", "query", "range",
                                                    "server", "tool", "total", "fetched", "truncated", "capped_by",
                                                    "sampled", "head", "tail",
                                                    "skipped", "error", "fetched_at")} for x in done]}
            p = d / name
            p.write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
            _private(p)
            db.update_case_artifact(manifest_id, state="done", file_name=name, sha256=_sha256_file(p),
                                    size_bytes=p.stat().st_size,
                                    meta={"files": len(done), "messages": budget["messages"], "bytes": budget["bytes"]})
    except Exception as e:      # noqa: BLE001 - the manifest records what was collected; never message text
        log.warning("Case evidence: collection stopped", case=case_id, error=type(e).__name__)
        if manifest_id:
            db.update_case_artifact(manifest_id, state="failed", meta={"error": type(e).__name__})
    finally:
        with _RUN_LOCK:
            for j in jobs:
                _RUNNING.discard(j["id"])
            if manifest_id:
                _RUNNING.discard(manifest_id)


def with_progress(artifacts: list[dict]) -> list[dict]:
    """A collecting logs item gets `live`: {queued: true} while it waits for its turn (queries are read
    one after another), else how many messages of how many are read so far (total None until counted)."""
    for a in artifacts:
        if a.get("state") == "collecting" and a.get("kind") == "logs" and not (a.get("meta") or {}).get("full"):
            p = _PROGRESS.get(a["id"])
            a["live"] = dict(p) if p else {"queued": True}
    return artifacts


def settle_interrupted(db, artifacts: list[dict]) -> list[dict]:
    """An item still 'collecting' that no thread here works on was cut by a restart: say so (and drop
    the file it was writing: an unrecorded half file is not evidence)."""
    for a in artifacts:
        if a["state"] == "collecting" and not is_running(a["id"]):
            meta = {**(a.get("meta") or {}), "error": "Interrupted by a service restart"}
            if a["kind"] == "logs":
                p = evidence_file(db.db_path, a["case_id"], f"logs-{int(a['id'])}.json.gz") if a.get("case_id") else None
                try:
                    if p is not None:
                        p.unlink(missing_ok=True)
                except OSError as e:
                    log.warning("Case evidence: partial file left", error=type(e).__name__)
            db.update_case_artifact(a["id"], state="failed", meta=meta)
            a["state"], a["meta"] = "failed", meta
    return artifacts


# --- the archives that hold a logs item's time range --------------------------------------------

def archives_for(db, server: str, rng: dict, limit: int = 12) -> dict:
    """A case says where the complete messages of a saved query's time range are
    archived. Completed archives of that Graylog server overlapping the range (an archive holds EVERY
    message of its stream or index set, not only the ones the query matched)."""
    from glogarch.core.database import _dt_to_str
    f, t = _iso((rng or {}).get("from")), _iso((rng or {}).get("to"))
    if not server or not f or not t:
        return {"count": 0, "items": []}
    args = (server, _dt_to_str(t), _dt_to_str(f))
    where = "server_name = ? AND status = 'completed' AND time_from < ? AND time_to > ?"
    row = db.conn.execute(f"SELECT COUNT(*), COALESCE(SUM(message_count), 0), MIN(time_from), MAX(time_to) "  # nosec B608 - fixed fragment
                          f"FROM archives WHERE {where}", args).fetchone()
    items = [dict(r) for r in db.conn.execute(
        f"SELECT id, stream_id, stream_name, time_from, time_to, message_count FROM archives WHERE {where} "  # nosec B608 - fixed fragment
        "ORDER BY time_from, id LIMIT ?", (*args, int(limit))).fetchall()]
    # covered without a hole? (stored times are UTC strings of one format: they compare as text)
    reach, covers = _dt_to_str(f), False
    for a, b in db.conn.execute(f"SELECT time_from, time_to FROM archives WHERE {where} ORDER BY time_from "  # nosec B608 - fixed fragment
                                "LIMIT 20000", args).fetchall():
        if a > reach:
            break
        reach = max(reach, b)
        if reach >= _dt_to_str(t):
            covers = True
            break
    return {"count": int(row[0] or 0), "messages": int(row[1] or 0), "from": row[2], "to": row[3],
            "covers": covers, "items": items}


# --- saving every message of one query, on request ----------------------------------------------

class FullSaveRefused(ValueError):
    """A full save that must not start; the text is the English server message."""


def case_bytes(db, case_id: int) -> int:
    row = db.conn.execute("SELECT COALESCE(SUM(size_bytes), 0) FROM sec_case_artifacts WHERE case_id = ?",
                          (int(case_id),)).fetchone()
    return int(row[0] or 0)


def full_save_plan(db, case_id: int, src: dict, total: int, siblings: list[dict]) -> dict:
    """Checks a full save of `src` (a logs item) before it starts; raises FullSaveRefused."""
    import shutil
    m = src.get("meta") or {}
    if src.get("kind") != "logs" or m.get("full"):
        raise FullSaveRefused("Only a saved query's messages can be saved in full")
    if src.get("state") not in ("done", "skipped", "failed") or not m.get("range"):
        raise FullSaveRefused("This item is still being collected")
    for x in siblings:
        xm = x.get("meta") or {}
        if x.get("kind") == "logs" and xm.get("full") and xm.get("of") == src["id"] and x.get("state") in ("collecting", "done"):
            raise FullSaveRefused("These messages are already saved in full")
    if src.get("state") == "done" and not m.get("truncated"):
        raise FullSaveRefused("Every matching message is already saved")
    if total <= 0:
        raise FullSaveRefused("Graylog finds no matching message in this time range any more")
    if total > FULL_MAX_MESSAGES:
        raise FullSaveRefused(f"{total:,} messages are over the {FULL_MAX_MESSAGES:,} a case can save in full; "
                              "the archives hold them, or narrow the query")
    per = (src.get("size_bytes") or 0) / max(1, m.get("fetched") or 0) if src.get("size_bytes") else FULL_EST_BYTES_PER_MSG
    est = int(total * max(per, 50))
    used = case_bytes(db, case_id)
    if used + est > FULL_CASE_BYTES:
        raise FullSaveRefused(f"About {est / 1024 ** 2:,.0f} MB would take this case's evidence over its "
                              f"{FULL_CASE_BYTES / 1024 ** 3:,.0f} GB limit; the archives hold these messages")
    root = evidence_root(db.db_path)
    probe = root if root.exists() else root.parent
    free = shutil.disk_usage(probe).free
    if free - est < FULL_MIN_FREE_BYTES:
        raise FullSaveRefused(f"Not enough free disk space: about {est / 1024 ** 2:,.0f} MB needed, "
                              f"{free / 1024 ** 2:,.0f} MB free")
    return {"total": total, "estimate_bytes": est}


def full_running(server: str) -> int | None:
    with _RUN_LOCK:
        return _FULL_SERVERS.get(server)


def cancel_full(artifact_id: int) -> bool:
    with _RUN_LOCK:
        if artifact_id not in _RUNNING:
            return False
        _CANCEL.add(artifact_id)
        return True


def start_full_collection(db, case_id: int, aid: int, job: dict, export_cfg) -> bool:
    """job: {server (user's credentials), query, range, total}. False when that server already has one."""
    name = job["server"].name
    with _RUN_LOCK:
        if name in _FULL_SERVERS:
            return False
        _FULL_SERVERS[name] = aid
        _RUNNING.add(aid)
    threading.Thread(target=lambda: asyncio.run(_full_collect(db, case_id, aid, job, export_cfg)),
                     name=f"case-evidence-full-{case_id}", daemon=True).start()
    return True


class _Stop(Exception):
    def __init__(self, why: str):
        super().__init__(why)
        self.why = why


async def _full_collect(db, case_id: int, aid: int, job: dict, export_cfg) -> None:
    """Every matching message, oldest first, through the same backpressure guard and pacing as the API
    export (Graylog 7 keeps each result 5 minutes: 100,000 messages held at once is ~1 GB of its heap)."""
    import shutil
    import time
    from glogarch.core.config import RateLimitConfig
    from glogarch.export.health_guard import HealthGuard
    from glogarch.graylog.client import GraylogClient
    from glogarch.graylog.search import GraylogSearch
    from glogarch.graylog.system import SystemMonitor
    from glogarch.ratelimit.limiter import RateLimiter
    q = job["query"] or "*"
    t_from, t_to = _iso(job["range"]["from"]), _iso(job["range"]["to"])
    total = int(job.get("total") or 0)
    meta = {"query": job["query"], "range": job["range"], "server": job["server"].name, "tool": job.get("tool"),
            "full": True, "of": job.get("of"), "total": total, "fetched": 0}
    d = case_dir(db.db_path, case_id, create=True)
    name = f"logs-{int(aid)}.json.gz"
    path = d / name
    others = case_bytes(db, case_id)
    fetched = 0
    stop = None
    client = GraylogClient(job["server"], RateLimiter(RateLimitConfig()))
    try:
        monitor = SystemMonitor(client)

        def on_pause(p: dict) -> None:
            meta["paused"] = str(p.get("detail") or "")[:300]
            db.update_case_artifact(aid, meta=meta)

        guard = HealthGuard(monitor, export_cfg, on_pause, cancel_check=lambda: aid in _CANCEL, pace_searches=True)
        search = GraylogSearch(client, monitor, delay_between_requests_ms=getattr(export_cfg, "delay_between_requests_ms", 50))
        last = time.monotonic()
        with gzip.open(path, "wt", encoding="utf-8", compresslevel=6) as f:
            f.write("[\n")
            async for batch in search.iter_all_messages(q, t_from, t_to, batch_size=1000):
                if aid in _CANCEL:
                    raise _Stop("cancelled")
                for msg in batch:
                    f.write((",\n" if fetched else "") + json.dumps(msg, ensure_ascii=False, default=str))
                    fetched += 1
                if fetched >= FULL_MAX_MESSAGES:
                    stop = "limit"
                    break
                if time.monotonic() - last >= FULL_PROGRESS_SEC:
                    last = time.monotonic()
                    f.flush()
                    size = path.stat().st_size
                    if others + size >= FULL_CASE_BYTES:
                        stop = "case_size"
                        break
                    if shutil.disk_usage(d).free < FULL_MIN_FREE_BYTES:
                        stop = "disk"
                        break
                    meta.pop("paused", None)
                    meta["fetched"] = fetched
                    db.update_case_artifact(aid, meta=meta)
                await guard.checkpoint({"messages_done": fetched, "messages_total": total})
                await guard.pace()
            f.write("\n]\n")
        _private(path)
        size = path.stat().st_size
        meta.pop("paused", None)
        total = max(total, fetched)
        meta.update({"total": total, "fetched": fetched, "truncated": fetched < total,
                     "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
        if stop:
            meta["capped_by"] = stop
        if guard.pause_count:
            meta["paused_sec"] = guard.total_paused_sec
        db.update_case_artifact(aid, state="done", file_name=name, sha256=_sha256_file(path), size_bytes=size, meta=meta)
        log.info("Case evidence: full save done", case=case_id, artifact=aid, messages=fetched, bytes=size)
    except Exception as e:      # noqa: BLE001 - recorded on the item, never message text
        from glogarch.export.exporter import _is_cancellation
        from glogarch.utils.errtext import exc_text
        try:
            path.unlink(missing_ok=True)
        except OSError as e2:
            log.warning("Case evidence: partial file left", error=type(e2).__name__)
        meta.pop("paused", None)
        meta["fetched"] = fetched
        if isinstance(e, _Stop) or _is_cancellation(e):
            meta["error"] = "Cancelled by user"
            db.update_case_artifact(aid, state="cancelled", meta=meta)
        else:
            meta["error"] = exc_text(e)[:300]
            log.warning("Case evidence: full save failed", case=case_id, artifact=aid, error=type(e).__name__)
            db.update_case_artifact(aid, state="failed", meta=meta)
    finally:
        await client.close()
        with _RUN_LOCK:
            _RUNNING.discard(aid)
            _CANCEL.discard(aid)
            if _FULL_SERVERS.get(job["server"].name) == aid:
                _FULL_SERVERS.pop(job["server"].name, None)
