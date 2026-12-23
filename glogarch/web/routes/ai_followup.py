# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""What can be done with an AI chat answer once it is there (1.45): a block list file, a saved search in
Graylog, the comparison with an earlier period, a message to colleagues, and the handover of a shift."""
from __future__ import annotations

import asyncio
import time
import uuid
from datetime import datetime

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from glogarch.ai import llm
from glogarch.ai.graylog_tools import Ctx
from glogarch.utils.errtext import exc_text
from glogarch.utils.logging import get_logger
from glogarch.utils.sanitize import sanitize
from glogarch.web import gl_identity
from glogarch.web.authz import ACCESS_AI, session_access
from glogarch.web.routes.ai import _LANGS, _alert_queries, _specs_for_message, _user
from glogarch.web.routes.api import _audit, _db, _settings

log = get_logger("web.ai_followup")
router = APIRouter()        # under /api


def _answer(request: Request, mid: int) -> dict | None:
    m = _db(request).ai_get_message(mid, _user(request))
    return m if m and m.get("role") == "assistant" else None


def _not_found() -> JSONResponse:
    return JSONResponse({"error": "Message not found"}, status_code=404)


async def _body(request: Request) -> dict:
    b = await request.json()
    return b if isinstance(b, dict) else {}


def _lang(v) -> str:
    return v if v in _LANGS else "en"


def _identity(request: Request, name: str):
    """(server, identity) of a Graylog server by its exact name, or the refusal."""
    srv = next((s for s in _settings(request).servers if s.name == name), None)
    if srv is None:
        return None, JSONResponse({"error": f"Graylog server {name} is no longer configured"}, status_code=400)
    ident = gl_identity.get(request.session, srv.name)
    if ident is None:
        return None, JSONResponse({"error": "Sign in to Graylog to continue", "need_signin": True,
                                   "server": srv.name}, status_code=403)
    return srv, ident


# --- block list -----------------------------------------------------------------------------------

def _blocklist(request: Request, m: dict) -> dict:
    from glogarch.ai import blocklist as B
    from glogarch.security.known_benign import active_rules, own_networks
    from glogarch.security.threat_intel import matcher_for
    settings, db = _settings(request), _db(request)
    return B.candidates(m, own_networks(settings), active_rules(db, m.get("server") or ""), matcher_for(settings, db))


@router.get("/ai/messages/{mid}/blocklist")
def ai_blocklist(request: Request, mid: int):
    from glogarch.ai import blocklist as B
    m = _answer(request, mid)
    if not m:
        return _not_found()
    return {**_blocklist(request, m), "formats": list(B.FORMATS), "name": f"jt-block-{datetime.now():%Y%m%d-%H%M}"}


@router.post("/ai/messages/{mid}/blocklist")
async def ai_blocklist_file(request: Request, mid: int):
    """The file, as text for the page to save. Nothing is sent to a firewall."""
    from glogarch.ai import blocklist as B
    m = _answer(request, mid)
    if not m:
        return _not_found()
    body = await _body(request)
    want = {str(v) for v in (body.get("values") or [])} if isinstance(body.get("values"), list) else set()
    items = [x for x in _blocklist(request, m)["items"] if x["value"] in want]
    if len(items) != len(want):
        return JSONResponse({"error": "A picked value is not one of this answer"}, status_code=400)
    note = f"jt-glogarch AI chat {m['conversation_id']} {datetime.now():%Y-%m-%d %H:%M}"
    try:
        name, content, left = B.render(items, str(body.get("format") or ""), str(body.get("name") or ""), note)
    except B.BlocklistError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    _audit(request, "ai_blocklist_exported", f"message={mid} format={body.get('format')} items={len(items) - left} "
                                             f"values={','.join(x['value'] for x in items)[:600]}")
    return {"filename": name, "content": content, "items": len(items) - left, "left": left}


# --- saved search in Graylog ----------------------------------------------------------------------

def _searches(m: dict) -> list[dict]:
    """The answer's searches with the time range of the first call of each."""
    out = _alert_queries(m)
    calls = m.get("calls") or []
    for q in out:
        rng = (calls[q["k"]] or {}).get("range") or {}
        q["range"] = {"from": rng["from"], "to": rng["to"]} \
            if isinstance(rng.get("from"), str) and isinstance(rng.get("to"), str) else None
    return out


@router.get("/ai/messages/{mid}/saved-search")
def ai_saved_search_options(request: Request, mid: int):
    m = _answer(request, mid)
    if not m:
        return _not_found()
    qs = _searches(m)
    name = qs[0]["server"] if qs else (m.get("server") or "")
    return {"queries": qs, "server": name, "need_signin": bool(qs) and gl_identity.get(request.session, name) is None}


@router.post("/ai/messages/{mid}/saved-search")
async def ai_saved_search_create(request: Request, mid: int):
    """Creates (never changes or deletes) one saved search, as the signed-in user's Graylog session."""
    from glogarch.ai import gl_dashboard as D
    from glogarch.ai import gl_search as GS
    from glogarch.web.routes.alerting import _web_url
    m = _answer(request, mid)
    if not m:
        return _not_found()
    body = await _body(request)
    q = next((x for x in _searches(m) if x["k"] == body.get("k")), None)
    if q is None:
        return JSONResponse({"error": "Pick one of the searches of this answer"}, status_code=400)
    try:
        if body.get("range") == "answer":
            if not q["range"]:
                return JSONResponse({"error": "This search has no time range of its own; pick another range"}, status_code=400)
            tr = D.timerange_for("custom", q["range"]["from"], q["range"]["to"])
        else:
            tr = D.timerange_for(str(body.get("range") or ""), "", "")
        search, view = GS.build(title=str(body.get("title") or ""), query=q["query"], streams=q["streams"], timerange=tr,
                                fields=q["fields"], description=f"jt-glogarch AI chat {m['conversation_id']}")
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    srv, ident = _identity(request, q["server"])
    if srv is None:
        return ident
    try:
        vid = await D.create(srv, ident.auth, search, view)
    except Exception as e:
        log.info("Graylog saved search from an AI answer failed", server=srv.name, error=str(e)[:300])
        _audit(request, "ai_graylog_search_failed",
               f"message={mid} server={srv.name} graylog_user={ident.username} error={sanitize(str(e))[:200]}")
        return JSONResponse({"error": sanitize(str(e))[:400]}, status_code=502)
    _audit(request, "ai_graylog_search_created",
           f"message={mid} server={srv.name} graylog_user={ident.username} search={vid} range={body.get('range')} "
           f"title={view['title'][:80]}")
    return {"id": vid, "url": _web_url(srv.url) + f"/search/{vid}"}


# --- comparison with an earlier period ------------------------------------------------------------

@router.get("/ai/messages/{mid}/compare")
def ai_compare_options(request: Request, mid: int):
    from glogarch.ai import compare as CP
    m = _answer(request, mid)
    if not m:
        return _not_found()
    specs = [{k: s.get(k) for k in ("id", "title", "query", "kind", "group_by", "metrics", "range")} for s in _specs_for_message(m)]
    return {"searches": specs, "days": list(CP.DAYS), "server": m.get("server") or ""}


@router.get("/ai/messages/{mid}/compare/{spec_id}")
async def ai_compare(request: Request, mid: int, spec_id: str, days: int = 7):
    """One search of the answer, now and `days` earlier, both asked of Graylog as the signed-in user."""
    from glogarch.ai import compare as CP
    m = _answer(request, mid)
    if not m:
        return _not_found()
    spec = next((s for s in _specs_for_message(m) if s["id"] == spec_id), None)
    if spec is None or days not in CP.DAYS:
        return JSONResponse({"error": "Pick one of the searches of this answer"}, status_code=400)
    srv, ident = _identity(request, spec.get("server") or m.get("server") or "")
    if srv is None:
        return ident
    settings = _settings(request)
    ctx = Ctx(settings=settings, db=_db(request), server=srv, auth=ident.auth, username=ident.username or _user(request),
              channel="chat", local_data=session_access(request.session, settings) != ACCESS_AI)
    res = await CP.run(spec, ctx, days)
    if not res["ok"]:
        return JSONResponse({"error": sanitize(str(res["error"]))[:400]}, status_code=502)
    return res


# --- to colleagues --------------------------------------------------------------------------------

def _share_parts(request: Request, m: dict) -> dict:
    """What the message is made of: the question before the answer, the case saved from the conversation."""
    from glogarch.notify.sender import _link
    db = _db(request)
    conv = db.ai_get_conversation(m["conversation_id"], _user(request)) or {}
    question = ""
    for x in conv.get("messages") or []:
        if x["id"] == m["id"]:
            break
        if x["role"] == "user":
            question = x["content"]
    case_id = db.case_of_conversation(m["conversation_id"])
    return {"title": conv.get("title") or "", "question": question, "case": case_id,
            "link": _link(f"/security?case={case_id}") if case_id else ""}


@router.get("/ai/messages/{mid}/share")
def ai_share_options(request: Request, mid: int, lang: str = "en"):
    from glogarch.ai import share as SH
    m = _answer(request, mid)
    if not m:
        return _not_found()
    p = _share_parts(request, m)
    title, text = SH.compose(lang=_lang(lang), conv_title=p["title"], user=_user(request), note="", question=p["question"],
                             answer=m["content"], case_link=p["link"])
    return {"channels": SH.channels(_settings(request).notify), "case": p["case"], "case_linked": bool(p["link"]),
            "title": title, "preview": text}


@router.post("/ai/messages/{mid}/share")
async def ai_share(request: Request, mid: int):
    from glogarch.ai import share as SH
    from glogarch.notify.sender import deliver_to_channels
    m = _answer(request, mid)
    if not m:
        return _not_found()
    body = await _body(request)
    notify = _settings(request).notify
    picked = [c for c in SH.channels(notify) if c in (body.get("channels") or [])]
    if not picked:
        return JSONResponse({"error": "Pick at least one channel"}, status_code=400)
    p = _share_parts(request, m)
    title, text = SH.compose(lang=_lang(body.get("lang")), conv_title=p["title"], user=_user(request),
                             note=str(body.get("note") or ""), question=p["question"], answer=m["content"], case_link=p["link"])
    res = await deliver_to_channels(SH.only(notify, picked), title, text, f"{datetime.now().astimezone():%Y-%m-%d %H:%M:%S %Z}")
    ok = [r["channel"] for r in res if r.get("success")]
    bad = [{"channel": r["channel"], "error": sanitize(str(r.get("error") or ""))[:200]} for r in res if not r.get("success")]
    _audit(request, "ai_answer_shared", f"message={mid} conversation={m['conversation_id']} sent={','.join(ok) or '-'} "
                                        f"failed={','.join(b['channel'] for b in bad) or '-'}")
    return {"sent": ok, "failed": bad}


# --- handover of a shift --------------------------------------------------------------------------

_HANDOVERS: dict[str, dict] = {}       # id -> {user, done, error, conversation_id, started}


@router.get("/ai/handover")
def ai_handover_options(request: Request, hours: int = 8):
    from glogarch.ai import handover as H
    hours = hours if hours in H.HOURS else H.HOURS[0]
    rows = H.of_period(_db(request), _user(request), hours)
    return {"hours": hours, "choices": list(H.HOURS),
            "conversations": [{k: c[k] for k in ("id", "title", "server", "first", "last", "questions", "unanswered")} for c in rows]}


@router.post("/ai/handover")
async def ai_handover_start(request: Request):
    """Writes the handover in the background (a local model may take minutes); the page asks for its state."""
    from glogarch.ai import handover as H
    from glogarch.ai import model_profile
    from glogarch.ai.chat import ANSWER_TOKENS_MAX, uses_ipam, withhold_ipam
    from glogarch.integrations import ipam as I
    settings, db, user = _settings(request), _db(request), _user(request)
    if not settings.ai.enabled or settings.ai.llm() is None:
        return JSONResponse({"error": "AI chat is turned off"}, status_code=400)
    body = await _body(request)
    want_llm = str(body.get("llm") or "")
    if want_llm and not any(x.name == want_llm for x in settings.ai.llm_servers):
        return JSONResponse({"error": f"Unknown LLM server {want_llm}"}, status_code=400)
    cfg = settings.ai.llm(want_llm or None)
    why = llm.limits_left(settings.ai, cfg, db, user)
    if why:
        return JSONResponse({"error": why}, status_code=429)
    if any(j["user"] == user and not j["done"] for j in _HANDOVERS.values()):
        return JSONResponse({"error": "A handover is already being written"}, status_code=409)
    hours = body.get("hours") if body.get("hours") in H.HOURS else H.HOURS[0]
    ids = {str(i) for i in body.get("ids") or []} if isinstance(body.get("ids"), list) else set()
    convs = [c for c in H.of_period(db, user, hours) if str(c["id"]) in ids]
    if not convs:
        return JSONResponse({"error": "Pick at least one conversation"}, status_code=400)
    lang = _lang(body.get("lang"))
    # jt-ipam data goes to an LLM outside the private network only when allowed, as in a chat
    ipam = any(uses_ipam(m) for c in convs for m in c["messages"])
    if ipam and I.llm_is_external(cfg) and not getattr(settings.ipam, "allow_external_llm", False):
        ipam = False
        for c in convs:
            c["messages"] = withhold_ipam(c["messages"])
    hid = uuid.uuid4().hex
    job = _HANDOVERS[hid] = {"user": user, "done": False, "error": "", "conversation_id": None, "started": time.time()}
    while len(_HANDOVERS) > 50:
        _HANDOVERS.pop(next(iter(_HANDOVERS)))
    _audit(request, "ai_handover", f"hours={hours} conversations={','.join(str(c['id']) for c in convs)} llm={cfg.name}")

    async def work():
        t0 = time.monotonic()
        used = {"tokens": 0}

        def spent(rep):
            used["tokens"] += rep.tokens
            db.ai_add_usage(rep.tokens, llm=cfg.name, username=user)
        try:
            prof = await model_profile.profile(cfg)
            ctx_tokens = int(prof["context"])
            text = await H.write(cfg, convs, lang=lang, ctx_tokens=ctx_tokens, spent=spent,
                                 answer_tokens=ANSWER_TOKENS_MAX if llm.is_claude(cfg) else max(1024, ctx_tokens // 3))
            servers = {c["server"] for c in convs}
            cid = db.ai_create_conversation(user, servers.pop() if len(servers) == 1 else convs[-1]["server"],
                                            f"{H.word('title', lang)} {datetime.now():%Y-%m-%d %H:%M}")
            db.ai_add_message(cid, "user", H.word("ask", lang).replace("{h}", str(hours)).replace("{n}", str(len(convs))))
            db.ai_add_message(cid, "assistant", text, model=cfg.model, llm=cfg.name, tokens=used["tokens"],
                              elapsed_ms=int((time.monotonic() - t0) * 1000),
                              checks={"sources": ["handover", *(["ipam"] if ipam else [])]})
            job["conversation_id"] = cid
        except Exception as e:
            job["error"] = sanitize(exc_text(e))[:300]
            log.warning("Shift handover failed", error=job["error"])
        finally:
            job["done"] = True
    job["task"] = asyncio.create_task(work())
    return {"id": hid}


@router.get("/ai/handover/{hid}")
def ai_handover_state(request: Request, hid: str):
    j = _HANDOVERS.get(hid)
    if not j or j["user"] != _user(request):
        return JSONResponse({"error": "Handover not found"}, status_code=404)
    return {"done": j["done"], "error": j["error"], "conversation_id": j["conversation_id"],
            "seconds": int(time.time() - j["started"])}
