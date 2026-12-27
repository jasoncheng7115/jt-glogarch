# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""AI verdicts: feedback, quality numbers, the Stop button, and the site's notes for the AI (added 1.51)."""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from glogarch.security import investigate as inv
from glogarch.security import knowledge as K
from glogarch.security.ai_analysis import VERDICTS
from glogarch.security.detectors import rule_title
from glogarch.web.routes.api import _audit, _db, _settings

router = APIRouter()


def _err(msg: str, code: int = 400) -> JSONResponse:
    return JSONResponse({"error": msg}, status_code=code)


async def _body(request: Request) -> dict:
    try:
        b = await request.json()
    except ValueError:
        return {}
    return b if isinstance(b, dict) else {}


@router.post("/security/incidents/{incident_id}/analyze/stop")
def stop_analysis(request: Request, incident_id: int):
    """Stop collecting evidence and give the verdict from what is there."""
    if not inv.request_stop(incident_id):
        return _err("No investigation of this incident is collecting evidence", 409)
    _audit(request, "security_ai_stop", f"incident={incident_id}")
    return {"status": "stopping"}


@router.post("/security/analyses/{analysis_id}/feedback")
async def feedback(request: Request, analysis_id: int):
    b = await _body(request)
    fb = b.get("feedback")
    if fb not in ("right", "wrong", ""):
        return _err("Say whether the verdict was right or wrong")
    verdict = b.get("verdict") or ""
    if fb == "wrong" and verdict and verdict not in VERDICTS:
        return _err("Unknown verdict")
    if not _db(request).set_analysis_feedback(
            analysis_id, feedback=fb, verdict=verdict if fb == "wrong" else "",
            note=" ".join(str(b.get("note") or "").split())[:500] if fb else "",
            username=request.session.get("username", "")):
        return _err("Analysis not found", 404)
    _audit(request, "security_ai_feedback", f"analysis={analysis_id} feedback={fb or 'cleared'}"
                                            + (f" verdict={verdict}" if fb == "wrong" and verdict else ""))
    return {"status": "saved"}


@router.get("/security/ai-quality")
def quality(request: Request, days: int = 90):
    import json
    days = max(1, min(int(days), 365))
    q = _db(request).ai_quality(datetime.utcnow() - timedelta(days=days))
    for c in q["corrections"]:
        try:
            m = json.loads(c.pop("metrics") or "{}") or {}
        except ValueError:
            m = {}
        c["detector_title"] = rule_title(str(c["detector"] or ""), m)
    s = _settings(request)
    return {**q, "days": days, "analysis_enabled": s.ai.analysis_enabled, "auto": s.security.ai_auto,
            "auto_runs": q["auto"], "investigate": s.security.ai_investigate}


# --- the site's notes ---------------------------------------------------------------

def _fields(b: dict) -> dict:
    out = {"subject": K.clean_subject(b.get("subject")), "text": K.clean_text(b.get("text")),
           "starts_at": K.clean_day(b.get("starts_at"), "From"), "expires_at": K.clean_day(b.get("expires_at"), "Until")}
    if out["expires_at"] and out["expires_at"] <= (out["starts_at"] or datetime.utcnow()):
        raise K.KnowledgeError("The end must lie after the start and after now")
    return out


@router.get("/security/knowledge")
def list_knowledge(request: Request):
    from glogarch.core.database import _dt_to_str
    now = _dt_to_str(datetime.utcnow())
    rows = [{**n, "state": K.state(n, now)} for n in _db(request).list_knowledge()]
    order = {"proposed": 0, "active": 1, "future": 2, "expired": 3, "rejected": 4}
    rows.sort(key=lambda n: order[n["state"]])
    return {"notes": rows, "max": K.MAX_NOTES}


@router.post("/security/knowledge")
async def add_knowledge(request: Request):
    db = _db(request)
    try:
        f = _fields(await _body(request))
    except K.KnowledgeError as e:
        return _err(str(e))
    if len(db.list_knowledge()) >= K.MAX_NOTES:
        return _err(f"At most {K.MAX_NOTES} notes")
    kid = db.add_knowledge(**f, source="manual", status="approved", created_by=request.session.get("username", ""))
    _audit(request, "security_knowledge_added", f"note={kid} subject={f['subject'][:120] or '(site)'}")
    return {"id": kid}


@router.post("/security/knowledge/{kid}")
async def update_knowledge(request: Request, kid: int):
    """Change a note, or decide about one the AI proposed (`decision`: approve / reject)."""
    db, b = _db(request), await _body(request)
    cur = db.get_knowledge(kid)
    if not cur:
        return _err("Note not found", 404)
    decision = b.get("decision") or ""
    if decision not in ("", "approve", "reject"):
        return _err("Unknown decision")
    status = {"approve": "approved", "reject": "rejected"}.get(decision, cur["status"])
    try:
        if decision == "reject":            # as it was proposed
            f = {"subject": cur["subject"], "text": cur["text"], "starts_at": None, "expires_at": None}
        else:
            f = _fields({**{k: cur[k] for k in ("subject", "text", "starts_at", "expires_at")}, **b})
    except K.KnowledgeError as e:
        return _err(str(e))
    if decision == "approve" and cur["source"] == "ai" and not f["expires_at"]:
        f["expires_at"] = K.default_expiry()    # what an AI wrote is looked at again some day
    db.update_knowledge(kid, **f, status=status, username=request.session.get("username", ""))
    _audit(request, {"approve": "security_knowledge_approved", "reject": "security_knowledge_rejected"}.get(
        decision, "security_knowledge_updated"), f"note={kid} subject={f['subject'][:120] or '(site)'}")
    return {"status": status}


@router.delete("/security/knowledge/{kid}")
def delete_knowledge(request: Request, kid: int):
    db = _db(request)
    cur = db.get_knowledge(kid)
    if not cur or not db.delete_knowledge(kid):
        return _err("Note not found", 404)
    _audit(request, "security_knowledge_deleted", f"note={kid} subject={cur['subject'][:120] or '(site)'}")
    return {"status": "deleted"}
