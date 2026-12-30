# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Off-site copies and restore drills (their own page): settings, test, run now, history.

The secrets are never returned (masked), and a stored one is used only for the address it was saved
with. Turning copies on writes the marker file, so a target that cannot be used is refused here."""
from __future__ import annotations

import asyncio
import csv
import io
import re
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from glogarch.core.config import OffsiteConfig, RestoreDrillConfig
from glogarch.core.config_writer import reconcile_secret, update_config
from glogarch.offsite import drill as D
from glogarch.offsite import runner as R
from glogarch.offsite import targets as T
from glogarch.web.routes.api import _audit, _config_path, _db, _mask, _settings

router = APIRouter()

CHECK_SECONDS = 60


def _url_ok(url: str) -> bool:
    try:
        u = urlsplit(url)
        return bool(u.scheme in ("http", "https") and u.hostname and not u.query and not u.fragment
                    and u.path in ("", "/") and "@" not in u.netloc and (u.port is None or u.port > 0)
                    and not re.search(r"\s", url))
    except ValueError:
        return False


def _merge(body: dict, cur, model, secret: str, url: str):
    """The form over the stored settings. A stored secret never follows a new address."""
    vals = {k: (v.strip() if isinstance(v, str) else v) for k, v in body.items() if k in model.model_fields}
    vals[url] = str(vals.get(url, getattr(cur, url)) or "").rstrip("/")
    key = body.get(secret)
    if vals[url] == getattr(cur, url):
        key = reconcile_secret(key, getattr(cur, secret))
    elif key is None or "***" in str(key):
        key = ""
    vals[secret] = str(key or "").strip()
    return model(**{**cur.model_dump(), **vals})


# --- off-site copies --------------------------------------------------------------------------

def _public(cfg: OffsiteConfig) -> dict:
    d = cfg.model_dump()
    d["s3_secret_key"] = _mask(cfg.s3_secret_key)
    d.pop("site_id")
    return d


def _form(body, cur: OffsiteConfig) -> tuple[OffsiteConfig | None, str]:
    if not isinstance(body, dict):
        return None, "Invalid settings: an object is expected"
    body.pop("site_id", None)
    try:
        new = _merge(body, cur, OffsiteConfig, "s3_secret_key", "s3_endpoint")
    except ValueError as e:                  # pydantic's error is one too
        return None, f"Invalid settings: {e}"
    new.check_hours = max(1, min(new.check_hours, 24))
    new.max_mb_per_second = max(0, min(new.max_mb_per_second, 10000))
    new.timeout_seconds = max(10, min(new.timeout_seconds, 600))
    new.s3_prefix = new.s3_prefix.strip("/")
    new.s3_region = new.s3_region or "us-east-1"
    if new.kind not in ("path", "s3"):
        return None, "Unknown kind of storage"
    return new, ""


def _incomplete(cfg: OffsiteConfig) -> str:
    if cfg.kind == "path":
        if not cfg.path.startswith("/") or "\0" in cfg.path:
            return "Enter the full path of the folder, starting with /"
        return ""
    if not _url_ok(cfg.s3_endpoint):
        return "The S3 address must look like https://host:port"
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,62}", cfg.s3_bucket):
        return "Enter the name of the bucket"
    if not re.fullmatch(r"[A-Za-z0-9-]{1,40}", cfg.s3_region):
        return "The region may hold only letters, digits and hyphens"
    if ".." in cfg.s3_prefix.split("/") or len(cfg.s3_prefix) > 200 or re.search(r"[\x00-\x1f\\]", cfg.s3_prefix):
        return "The prefix is not usable as part of an object name"
    if not cfg.s3_access_key or not cfg.s3_secret_key:
        return "Enter the access key and the secret key"
    if any(ord(c) < 33 or ord(c) > 126 for c in cfg.s3_access_key + cfg.s3_secret_key):
        return "The access key or secret key holds characters a key cannot have"
    return ""


def _check(cfg: OffsiteConfig, root: str, marker: str) -> None:
    target = T.make(cfg, root)
    try:
        target.check(marker)
    finally:
        target.close()


async def _checked(cfg: OffsiteConfig, root: str, marker: str) -> None:
    try:
        await asyncio.wait_for(asyncio.to_thread(_check, cfg, root, marker), CHECK_SECONDS)
    except asyncio.TimeoutError:             # an NFS mount whose server is gone hangs
        raise T.TargetError("The off-site storage did not answer in time") from None


@router.get("/offsite")
def offsite_get(request: Request):
    s = _settings(request)
    return {"config": _public(s.offsite), "status": R.status(s, _db(request))}


@router.get("/offsite/status")
def offsite_status(request: Request):
    return R.status(_settings(request), _db(request))


@router.post("/offsite/test")
async def offsite_test(request: Request):
    s = _settings(request)
    new, err = _form(await request.json(), s.offsite)
    err = err or _incomplete(new)
    if err:
        return JSONResponse({"error": err}, status_code=400)
    try:
        await _checked(new, s.export.base_path, "test")
    except T.OtherSite as e:
        return {"ok": False, "error": str(e), "other_site": True}
    except T.TargetError as e:
        return {"ok": False, "error": str(e)}
    _audit(request, "offsite_test", f"target={T.describe(new)}")
    return {"ok": True}


@router.post("/offsite/config")
async def offsite_save(request: Request):
    s, db = _settings(request), _db(request)
    body = await request.json()
    old = s.offsite
    new, err = _form(body, old)
    err = err or (_incomplete(new) if new.enabled else "")
    if err:
        return JSONResponse({"error": err}, status_code=400)
    adopted = False
    if new.enabled:
        new.site_id = old.site_id or uuid.uuid4().hex
        try:
            try:
                await _checked(new, s.export.base_path, "create")
            except T.OtherSite as e:
                # its own marker from before it was installed again, or really another one: a person says which
                if body.get("adopt") is not True:
                    return JSONResponse({"error": str(e), "other_site": True}, status_code=400)
                new.site_id, adopted = e.site, True
                await _checked(new, s.export.base_path, "create")
        except T.TargetError as e:
            return JSONResponse({"error": str(e)}, status_code=400)

    def _mut(cfg):
        cfg["offsite"] = new.model_dump()
    update_config(_config_path(request), _mut)
    s.offsite = new
    changed = not new.enabled or not old.enabled or T.target_id(new) != T.target_id(old)
    if changed:
        R.cancel_running()                   # it was copying to the place set before
    sched = getattr(request.app.state, "scheduler", None)
    if sched is not None:
        sched.apply_offsite_schedule()
        if changed and new.enabled:
            R.start(s, db, "manual:offsite", wait=120)
    _audit(request, "offsite_settings_saved", f"enabled={new.enabled} target={T.describe(new)} every={new.check_hours}h "
                                              f"limit={new.max_mb_per_second}MB/s{' marker_taken_over' if adopted else ''}")
    return {"ok": True, "config": _public(new), "status": R.status(s, db)}


@router.post("/offsite/run")
def offsite_run(request: Request):
    s = _settings(request)
    if not R.ready(s.offsite):
        return JSONResponse({"error": "Turn on off-site copies and save first"}, status_code=400)
    started = R.start(s, _db(request), "manual:offsite")
    if started:
        _audit(request, "offsite_run", "")
    return {"ok": True, "started": started}


# --- restore drill ----------------------------------------------------------------------------

def _drill_public(cfg: RestoreDrillConfig) -> dict:
    d = cfg.model_dump()
    d["target_password"] = _mask(cfg.target_password)
    return d


@router.get("/restore-drill")
def drill_get(request: Request):
    s = _settings(request)
    return {"config": _drill_public(s.restore_drill), "status": D.status(s, _db(request)),
            "offsite_ready": R.ready(s.offsite)}


@router.get("/restore-drill/status")
def drill_status(request: Request):
    return D.status(_settings(request), _db(request))


@router.post("/restore-drill/config")
async def drill_save(request: Request):
    s = _settings(request)
    body = await request.json()
    if not isinstance(body, dict):
        return JSONResponse({"error": "Invalid settings: an object is expected"}, status_code=400)
    try:
        new = _merge(body, s.restore_drill, RestoreDrillConfig, "target_password", "target_url")
    except ValueError as e:
        return JSONResponse({"error": f"Invalid settings: {e}"}, status_code=400)
    new.interval_days = max(1, min(new.interval_days, 365))
    new.hour = max(0, min(new.hour, 23))
    new.max_messages = max(100, min(new.max_messages, 1_000_000))
    err = ""
    if new.source not in ("local", "offsite"):
        err = "Unknown source of the restore drill"
    elif new.source == "offsite" and not R.ready(s.offsite) and new.enabled:
        err = "The restore drill reads the off-site copy, but off-site copies are switched off"
    elif new.target_url and not _url_ok(new.target_url):
        err = "The OpenSearch address must look like https://host:port"
    if err:
        return JSONResponse({"error": err}, status_code=400)

    def _mut(cfg):
        cfg["restore_drill"] = new.model_dump()
    update_config(_config_path(request), _mut)
    s.restore_drill = new
    sched = getattr(request.app.state, "scheduler", None)
    if sched is not None:
        sched.apply_drill_schedule()
    _audit(request, "restore_drill_settings_saved", f"enabled={new.enabled} every={new.interval_days}d hour={new.hour} "
                                                    f"source={new.source} max={new.max_messages} target={new.target_url or 'archive server'}")
    return {"ok": True, "config": _drill_public(new), "status": D.status(s, _db(request))}


@router.post("/restore-drill/run")
def drill_run(request: Request):
    """One drill with the saved settings; does not need the schedule to be on."""
    started = D.start(_settings(request), _db(request), str(request.session.get("username") or ""))
    if started:
        _audit(request, "restore_drill_run", "")
    return {"ok": True, "started": started}


_CSV = ["id", "started_at", "finished_at", "started_by", "status", "source", "file", "server_name", "stream_name",
        "time_from", "time_to", "expected", "read_count", "indexed", "sampled", "sha256", "target", "seconds", "error"]


@router.get("/restore-drill/export.csv")
def drill_csv(request: Request):
    from glogarch.web.routes.security import csv_cell
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([c + "_utc" if c in ("started_at", "finished_at", "time_from", "time_to") else c for c in _CSV])
    rows = _db(request).drill_list(5000)
    for r in rows:
        r["file"] = Path(r["file_path"]).name
        w.writerow([csv_cell(r[c]) for c in _CSV])
    _audit(request, "restore_drills_exported", f"rows={len(rows)}")
    name = f"jt-glogarch-restore-drills-{datetime.now():%Y%m%d-%H%M}.csv"
    return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
