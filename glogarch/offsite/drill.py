# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Restore drill: restore one archive into a throwaway OpenSearch index and compare it.

What passes: the file has its SHA-256, holds as many records as the database says, all of them
are indexed and found by time, sampled records come back unchanged, and a search for one finds it.
The index is outside every Graylog index set and is deleted at the end; Graylog is not involved,
so a drill says nothing about Graylog inputs or streams.
"""
from __future__ import annotations

import asyncio
import json
import random
import re
import shutil
import threading
import time
import uuid
import zlib
from datetime import datetime, timedelta
from pathlib import Path

import httpx

from glogarch.archive.storage import ArchiveIterator
from glogarch.core.config import OpenSearchConfig
from glogarch.core.models import JobRecord, JobStatus, JobType
from glogarch.import_.bulk import BulkImporter
from glogarch.offsite import runner as R
from glogarch.offsite import targets as T
from glogarch.opensearch.tls import httpx_options
from glogarch.utils import jobctl
from glogarch.utils.logging import get_logger
from glogarch.utils.sanitize import sanitize

log = get_logger("offsite.drill")

PREFIX = "jt-restore-drill-"
INDEX_RE = re.compile(r"^jt-restore-drill-(\d{14})-[0-9a-f]{6}$")
LEFTOVER_AGE = timedelta(hours=6)
TMP_PREFIX = ".restore-drill-"
BATCH_DOCS, BATCH_BYTES = 1000, 4 * 1024 * 1024
SAMPLES = 20
MAX_DISK_PCT, MAX_HEAP_PCT = 85, 90

MAPPING = {
    "settings": {"index": {"number_of_shards": 1, "number_of_replicas": 0, "refresh_interval": "-1"}},
    "mappings": {"dynamic": False, "properties": {
        "timestamp": {"type": "date", "format": "uuuu-MM-dd HH:mm:ss.SSS||strict_date_optional_time||epoch_millis"},
        "message": {"type": "text"},
        "record": {"type": "object", "enabled": False}}},       # kept as it is, not indexed: any fields fit
}

_lock = threading.Lock()
_running: dict = {"job_id": ""}


class DrillFailed(Exception):
    """The archive did not come back as it should."""


class DrillError(Exception):
    """The drill could not be run; says nothing about the archive."""


def is_running() -> bool:
    return _lock.locked()


class _OS:
    def __init__(self, cfg: OpenSearchConfig, transport: httpx.BaseTransport | None = None):
        if not cfg.hosts:
            raise DrillError("No OpenSearch is known for this archive; enter one in the restore drill settings")
        opts = httpx_options(cfg) if transport is None else {"transport": transport}
        self.http = httpx.Client(timeout=httpx.Timeout(60, connect=10), **opts)
        self.base, problem = "", ""
        for h in cfg.hosts:
            try:
                r = self.http.get(h.rstrip("/") + "/_cluster/health")
            except httpx.HTTPError as e:
                problem = f"{type(e).__name__} {e}".strip()
                continue
            if r.status_code == 200:
                self.base, self.health = h.rstrip("/"), r.json()
                return
            problem = f"HTTP {r.status_code}"
        self.http.close()
        raise DrillError(f"OpenSearch did not answer: {problem}")

    def call(self, method: str, path: str, ok=(200, 201), **kw) -> dict | list:
        try:
            r = self.http.request(method, f"{self.base}/{path}", **kw)
        except httpx.HTTPError as e:
            raise DrillError(f"OpenSearch did not answer: {type(e).__name__} {e}".strip()) from None
        if r.status_code not in ok:
            raise DrillError(f"OpenSearch answered HTTP {r.status_code}: {r.text[:200]}")
        try:
            return r.json() if r.content else {}
        except ValueError:                       # a proxy's page; for _bulk that is "try again"
            if r.status_code in (429, 503):
                return {}
            raise DrillError("OpenSearch gave an answer that is not JSON") from None

    def close(self) -> None:
        self.http.close()


def _room(osc: _OS, need: int) -> None:
    """Refuse a cluster that is already short of something."""
    if osc.health.get("status") == "red":
        raise DrillError("The OpenSearch cluster is red; the drill was not run")
    nodes = (osc.call("GET", "_nodes/stats/jvm,fs").get("nodes") or {}).values()
    heap = max((n.get("jvm", {}).get("mem", {}).get("heap_used_percent") or 0 for n in nodes), default=0)
    if heap >= MAX_HEAP_PCT:
        raise DrillError(f"OpenSearch is short of memory (heap {heap}%); the drill was not run")
    for n in nodes:
        if "data" not in (n.get("roles") or ["data"]):
            continue
        fs = n.get("fs", {}).get("total", {})
        size, free = fs.get("total_in_bytes") or 0, fs.get("available_in_bytes") or 0
        if not size or (100 * (size - free + need) / size < MAX_DISK_PCT):
            return
    raise DrillError("OpenSearch is short of disk space; the drill was not run")


def _sweep(osc: _OS, now: datetime) -> None:
    """Indices left by a drill whose process was killed. Only names of this exact form, and old ones:
    another jt-glogarch may be running a drill on the same cluster."""
    for row in osc.call("GET", f"_cat/indices/{PREFIX}*", params={"format": "json", "h": "index"}, ok=(200,)):
        m = INDEX_RE.match(str(row.get("index") or ""))
        if m and now - datetime.strptime(m.group(1), "%Y%m%d%H%M%S") > LEFTOVER_AGE:
            log.info("Removing an index left by an interrupted restore drill", index=m.group(0))
            osc.call("DELETE", m.group(0), ok=(200, 404))


def _ndjson(n: int, rec: dict) -> bytes:
    doc = {"timestamp": BulkImporter.normalize_timestamp(rec.get("timestamp")),
           "message": rec["message"] if isinstance(rec.get("message"), str) else None, "record": rec}
    return f'{{"index":{{"_id":"{n}"}}}}\n'.encode() + json.dumps(doc, ensure_ascii=False).encode("utf-8", "replace") + b"\n"


def _reason(item: dict) -> str:
    e = item.get("error") or {}
    return f"{e.get('type', '')} {e.get('reason', '')}".strip()[:250] if isinstance(e, dict) else str(e)[:250]


def _bulk(osc: _OS, index: str, body: list[bytes]) -> int:
    data, why = b"".join(body), ""
    for wait in (2, 5, 10, None):
        res = osc.call("POST", f"{index}/_bulk", content=data, headers={"content-type": "application/x-ndjson"},
                       ok=(200, 429, 503))
        bad = [i["index"] for i in res.get("items") or [] if i.get("index", {}).get("status", 500) >= 300]
        if res.get("items") and not bad:
            return len(res["items"])
        refused = next((b for b in bad if b.get("status") == 400), None)
        if refused:
            raise DrillFailed(f"OpenSearch refused a record of the archive: {_reason(refused)}")
        why = _reason(bad[0]) if bad else "HTTP 429"
        if wait is None:
            break
        time.sleep(wait)               # overloaded: the same batch again, the ids make that safe
    raise DrillError(f"OpenSearch did not take the records: {why}")


def _restore(osc: _OS, index: str, path: Path, row: dict, step) -> None:
    expected = row["expected"]
    want = set(random.sample(range(expected), min(SAMPLES, expected)))  # nosec B311 - a sample, not a secret
    samples: dict[int, dict] = {}
    lo = hi = None
    n, body, size = 0, [], 0
    try:
        for batch in ArchiveIterator(path, batch_size=500):
            for m in batch:
                if not isinstance(m, dict):
                    raise DrillFailed("The archive holds something that is not a record")
                if n in want:
                    samples[n] = m
                ts = BulkImporter.normalize_timestamp(m.get("timestamp"))
                if isinstance(ts, str):
                    lo, hi = ts if lo is None or ts < lo else lo, ts if hi is None or ts > hi else hi
                line = _ndjson(n, m)
                n += 1
                if body and (len(body) >= BATCH_DOCS or size + len(line) > BATCH_BYTES):
                    row["indexed"] += _bulk(osc, index, body)
                    body, size = [], 0
                    step(n)
                body.append(line)
                size += len(line)
    except (OSError, EOFError, zlib.error, UnicodeDecodeError, ValueError) as e:
        raise DrillFailed(f"The archive could not be read: {type(e).__name__} {e}") from None
    finally:
        row["read_count"] = n
    if body:
        row["indexed"] += _bulk(osc, index, body)
    step(n)
    if n != expected:
        raise DrillFailed(f"The archive holds {n} records, but {expected} are listed for it")
    osc.call("POST", f"{index}/_refresh")
    found = osc.call("GET", f"{index}/_count")["count"]
    row["indexed"] = found
    if found != n:
        raise DrillFailed(f"{n} records were restored, but {found} are in the index")
    if lo is not None:
        q = {"query": {"range": {"timestamp": {"gte": lo, "lte": hi}}}}
        found = osc.call("POST", f"{index}/_count", json=q)["count"]
        if found != n:
            raise DrillFailed(f"{n} records were restored, but a search by time finds {found}")
    got = osc.call("POST", f"{index}/_mget", json={"ids": [str(i) for i in samples]})
    back = {d["_id"]: (d.get("_source") or {}).get("record") for d in got.get("docs") or []}
    for i, m in samples.items():
        # through JSON once, as the restored one went
        if back.get(str(i)) != json.loads(json.dumps(m, ensure_ascii=False).encode("utf-8", "replace")):
            raise DrillFailed(f"Record {i + 1} came back different from the archive")
        row["sampled"] += 1
    for i, m in samples.items():
        # Only words that stand between spaces: OpenSearch keeps user_name or www.example.com as one word,
        # so a search for a part of it finds nothing although the record is there.
        words = re.findall(r"(?<!\S)[A-Za-z0-9]{3,40}(?!\S)", m["message"])[:3] if isinstance(m.get("message"), str) else []
        if not words:
            continue
        q = {"size": 0, "query": {"bool": {"filter": [{"ids": {"values": [str(i)]}}] + [
            {"match": {"message": w}} for w in words]}}}
        if osc.call("POST", f"{index}/_search", json=q)["hits"]["total"]["value"] != 1:
            raise DrillFailed("A search for a restored record does not find it")
        break


def _pick(settings, db, cfg) -> dict:
    tid = ""
    if cfg.source == "offsite":
        if not R.ready(settings.offsite):
            raise DrillError("The restore drill reads the off-site copy, but off-site copies are switched off")
        tid = T.target_id(settings.offsite)
    rows = db.drill_candidates(cfg.max_messages, tid, 1)
    if not rows:
        raise DrillError("There is no archive to restore: none has an off-site copy and is within the limit" if tid else
                         "There is no archive to restore: none has records and is within the limit")
    return rows[0]


def _source_file(settings, cfg, a: dict, tmp: Path, pace: T.Pace, db) -> tuple[Path, str]:
    if cfg.source != "offsite":
        try:
            return Path(a["file_path"]), T.hash_file(Path(a["file_path"]), pace)[0]
        except OSError as e:
            if not R._still_kept(db, a["file_path"]):
                raise DrillError("Retention removed the archive while the drill was starting") from None
            raise DrillFailed(f"The archive could not be read: {e.strerror or e}") from None
    if shutil.disk_usage(tmp.parent).free < (a["file_size_bytes"] or 0) + T.KEEP_FREE:
        raise DrillError("There is no room in the archive folder for the copy to be read back")
    target = T.make(settings.offsite, settings.export.base_path)
    try:
        target.check()
        return tmp, target.fetch(a["copy_key"], tmp, pace)
    except T.FileError as e:
        raise DrillFailed(str(e)) from None
    except T.TargetError as e:
        raise DrillError(str(e)) from None
    finally:
        target.close()


def _cluster(settings, cfg, server: str) -> OpenSearchConfig:
    if cfg.target_url:
        return OpenSearchConfig(hosts=[cfg.target_url], username=cfg.target_username or None,
                                password=cfg.target_password or None, verify_ssl=cfg.verify_ssl)
    return settings.get_opensearch(server)


def run(settings, db, source: str = "scheduled:drill", started_by: str = "scheduled",
        transport: httpx.BaseTransport | None = None) -> dict:
    if not _lock.acquire(blocking=False):
        return {"busy": True}
    job_id = str(uuid.uuid4())
    _running["job_id"] = job_id
    jobctl.register(job_id)
    try:
        return _run(settings, db, source, started_by, job_id, transport)
    finally:
        jobctl.forget(job_id)
        _running["job_id"] = ""
        _lock.release()


def _run(settings, db, source, started_by, job_id, transport) -> dict:
    cfg = settings.restore_drill.model_copy(deep=True)
    now, t0 = datetime.utcnow(), time.monotonic()
    row = {"started_at": now, "started_by": started_by, "source": cfg.source, "status": "passed", "expected": 0,
           "read_count": 0, "indexed": 0, "sampled": 0, "job_id": job_id, "error": None}
    index = f"{PREFIX}{now:%Y%m%d%H%M%S}-{uuid.uuid4().hex[:6]}"
    base = Path(settings.export.base_path)
    tmp = base / f"{TMP_PREFIX}{job_id}.tmp"
    pace = T.Pace(settings.offsite.max_mb_per_second if cfg.source == "offsite" else 0,
                  lambda: jobctl.cancelled(job_id))
    osc, created, cancelled = None, False, False
    db.create_job(JobRecord(id=job_id, job_type=JobType.DRILL, status=JobStatus.RUNNING, source=source, started_at=now))

    def step(n: int) -> None:
        pace.step(0)
        db.update_job(job_id, messages_done=n, progress_pct=min(99.0, 100.0 * n / max(1, row["expected"])))

    try:
        for old in base.glob(f"{TMP_PREFIX}*.tmp"):         # this process runs one drill at a time
            old.unlink(missing_ok=True)
        a = _pick(settings, db, cfg)
        row.update(file_path=a["file_path"], server_name=a["server_name"], stream_name=a["stream_name"],
                   time_from=a["time_from"], time_to=a["time_to"], expected=a["message_count"])
        db.update_job(job_id, messages_total=a["message_count"])
        osc = _OS(_cluster(settings, cfg, a["server_name"]), transport)
        row["target"] = osc.base
        path, sha = _source_file(settings, cfg, a, tmp, pace, db)
        row["sha256"] = sha
        wanted = (a["checksum_sha256"] or a.get("copy_sha") or "").lower()
        if wanted and sha != wanted:
            raise DrillFailed("The file no longer matches its SHA-256")
        _sweep(osc, now)
        _room(osc, 15 * (a["file_size_bytes"] or 0))        # .json.gz to an index: ten to fifteen times
        created = True                                       # from here on the index is removed, whatever happens
        osc.call("PUT", index, json=MAPPING)
        _restore(osc, index, path, row, step)
    except T.Cancelled:
        cancelled = True
    except DrillFailed as e:
        row.update(status="failed", error=sanitize(str(e)))
    except DrillError as e:
        row.update(status="error", error=sanitize(str(e)))
    except Exception as e:
        log.exception("Restore drill stopped", error=str(e))
        row.update(status="error", error=sanitize(f"Unexpected error: {type(e).__name__}: {e}"))
    finally:
        if created:
            try:
                osc.call("DELETE", index, ok=(200, 404))
            except DrillError as e:                          # the next drill removes it
                log.warning("The drill index could not be removed", index=index, error=str(e))
        if osc is not None:
            osc.close()
        try:
            tmp.unlink(missing_ok=True)
        except OSError as e:
            log.warning("The file read back for the drill could not be removed", file=str(tmp), error=str(e))
    row.update(finished_at=datetime.utcnow(), seconds=round(time.monotonic() - t0, 1))
    if cancelled:
        db.update_job(job_id, status=JobStatus.CANCELLED, completed_at=datetime.utcnow())
        return {"cancelled": True}
    last = db.drill_list(1)
    row["id"] = db.drill_add(row)
    ok = row["status"] == "passed"
    db.update_job(job_id, status=JobStatus.COMPLETED if ok else JobStatus.FAILED, completed_at=datetime.utcnow(),
                  messages_done=row["indexed"], progress_pct=100.0 if ok else 99.0, error_message=row["error"])
    log.info("Restore drill finished", result=row["status"], file=row.get("file_path"), records=row["indexed"],
             seconds=row["seconds"], error=row["error"])
    if row["status"] == "failed" or (row["status"] == "error" and not (last and last[0]["status"] == "error")):
        from glogarch.notify.sender import notify_drill_failed
        try:
            asyncio.run(notify_drill_failed(row["status"], Path(row.get("file_path") or "-").name, row["error"] or ""))
        except Exception as e:
            log.warning("Restore drill notification failed", error=str(e))
    return row


def _at(d: dict) -> datetime:
    return datetime.fromisoformat(d["started_at"].rstrip("Z"))       # UTC, stored with a Z


def due(cfg, last: list[dict], now: datetime) -> bool:
    """Asked once a day: is a scheduled drill wanted? One that could not be run is tried again the next day."""
    if not cfg.enabled:
        return False
    done = next((d for d in last if d["status"] in ("passed", "failed")), None)
    if done is None:
        return True
    # half a day of slack: a drill that took ten minutes must not move the next one by a day
    return now - _at(done) >= timedelta(days=cfg.interval_days) - timedelta(hours=12)


def start(settings, db, user: str, source: str = "manual:drill") -> bool:
    if is_running():
        return False
    threading.Thread(target=run, args=(settings, db, source, user), name="restore-drill", daemon=True).start()
    return True


def status(settings, db) -> dict:
    cfg = settings.restore_drill
    rows = db.drill_list(100)
    done = next((d for d in rows if d["status"] in ("passed", "failed")), None)
    nxt = None
    if cfg.enabled and done:
        nxt = (_at(done) + timedelta(days=cfg.interval_days)).isoformat() + "Z"
    return {"running": is_running(), "job_id": _running["job_id"], "next_after": nxt,
            "drills": [{**d, "name": Path(d["file_path"]).name} for d in rows]}
