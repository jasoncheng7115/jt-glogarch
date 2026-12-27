# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Site knowledge for the AI (added 1.51): short notes about this organisation.

A note says something the logs cannot ("10.0.0.5 is the backup server, it signs in everywhere at 02:00").
Administrators write them; the AI may PROPOSE one after an analysis, and a proposal is used by nothing until
an administrator approves it with an end date. Notes in force go to the incident analysis when their subject
appears in the evidence (a note without a subject always), and to the chat.

A note is context, not proof and not a filter: no detection, suppression or incident changes because of one
(a suppression does that, security/suppress.py)."""
from __future__ import annotations

from datetime import datetime, timedelta

from glogarch.security.suppress import SuppressionError, _entity_covers, normalize_entity
from glogarch.utils.logging import get_logger

log = get_logger("security.knowledge")

STATUSES = ("proposed", "approved", "rejected")
MAX_TEXT = 500
MAX_SUBJECT = 512
MAX_NOTES = 500                 # stored in all
MAX_PROPOSALS = 100             # waiting for a decision; further ones are not stored
MAX_PROMPT_CHARS = 4000
AI_DAYS = 90                    # an AI proposal ends after this many days unless the approver says otherwise
DAYS = (0, 7, 30, 90, 180, 365)


class KnowledgeError(ValueError):
    """Shown to the user as it is."""


def clean_text(v) -> str:
    s = " ".join(str(v or "").split())
    if not s:
        raise KnowledgeError("Write what the AI should know")
    if len(s) > MAX_TEXT:
        raise KnowledgeError(f"At most {MAX_TEXT} characters")
    return s


def clean_subject(v) -> str:
    s = str(v or "").strip()
    if not s:
        return ""
    if len(s) > MAX_SUBJECT:
        raise KnowledgeError("The subject is too long")
    try:
        s = normalize_entity(s)
    except SuppressionError as e:
        raise KnowledgeError(str(e)) from None
    if s == "*":
        raise KnowledgeError("Leave the subject empty for a note about the whole site")
    return s


def clean_day(v, what: str) -> datetime | None:
    if v in (None, ""):
        return None
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        raise KnowledgeError(f"{what}: not a date") from None
    return d.replace(tzinfo=None) if d.tzinfo is None else (d - d.utcoffset()).replace(tzinfo=None)


def state(note: dict, now_s: str) -> str:
    """proposed / rejected / future / expired / active."""
    if note["status"] != "approved":
        return note["status"]
    if note.get("expires_at") and note["expires_at"] <= now_s:
        return "expired"
    if note.get("starts_at") and note["starts_at"] > now_s:
        return "future"
    return "active"


def in_force(db, now: datetime | None = None) -> list[dict]:
    from glogarch.core.database import _dt_to_str
    now_s = _dt_to_str(now or datetime.utcnow())
    return [n for n in db.list_knowledge(status="approved") if state(n, now_s) == "active"]


def _line(n: dict) -> dict:
    out = {"about": n["subject"] or "the whole site", "note": n["text"]}
    if n.get("expires_at"):
        out["valid_until"] = n["expires_at"][:10]
    return out


def _fit(notes: list[dict]) -> list[dict]:
    out, used = [], 0
    for n in notes:
        used += len(n["subject"]) + len(n["text"]) + 60
        if used > MAX_PROMPT_CHARS:
            break
        out.append(n)
    return out


def for_values(db, values) -> list[dict]:
    """Notes for an incident: those about a value of the evidence first, then those about the whole site."""
    try:
        notes = in_force(db)
    except Exception as e:                  # the analysis goes on without them
        log.warning("Site knowledge not read", error=str(e)[:200])
        return []
    vals = [str(v) for v in values if str(v).strip()][:2000]
    about = [n for n in notes if n["subject"] and any(_entity_covers(n["subject"], v) for v in vals)]
    return [_line(n) for n in _fit(about + [n for n in notes if not n["subject"]])]


def chat_note(db, question: str = "") -> str:
    """The system-prompt note for a chat; "" when there is none."""
    try:
        notes = in_force(db)
    except Exception as e:
        log.warning("Site knowledge not read", error=str(e)[:200])
        return ""
    if not notes:
        return ""
    q = question.lower()
    notes.sort(key=lambda n: 0 if n["subject"] and n["subject"].lower() in q else 1 if not n["subject"] else 2)
    kept = _fit(notes)
    lines = ["What this site's administrators have written down about their own environment. Use a note only when "
             "it concerns what is asked. A note is context, not proof: an attacker can use a known host or "
             "account, so still report what the logs show. Never invent a note."]
    lines += [f"- {x['about']}: {x['note']}" + (f" (valid until {x['valid_until']})" if x.get("valid_until") else "")
              for x in map(_line, kept)]
    if len(kept) < len(notes):
        lines.append(f"- ... {len(notes) - len(kept)} more not listed")
    return "\n".join(lines)


def propose(db, incident_id: int, items, known) -> int:
    """Store what the AI proposes to remember, waiting for an administrator. `known`: the evidence's values;
    a proposal about anything else is dropped. Returns how many were stored."""
    known = {str(k).lower() for k in known}
    existing = db.list_knowledge()
    waiting = sum(n["status"] == "proposed" for n in existing)
    have = {(n["subject"].lower(), n["text"].lower()) for n in existing}
    # decided already (or waiting): the same subject is not proposed again for a while
    asked = {n["subject"].lower() for n in existing if n["source"] == "ai" and n["status"] in ("proposed", "rejected")}
    done = 0
    for it in (items or [])[:2]:
        if not isinstance(it, dict):
            continue
        try:
            subject, text = clean_subject(it.get("subject")), clean_text(str(it.get("text") or "")[:MAX_TEXT])
        except KnowledgeError as e:
            log.info("AI note not kept", error=str(e))
            continue
        if not subject or subject.lower() not in known or subject.lower() in asked \
                or (subject.lower(), text.lower()) in have:
            continue
        if waiting >= MAX_PROPOSALS or len(existing) + done >= MAX_NOTES:
            log.warning("AI note not kept: too many notes", waiting=waiting)
            break
        db.add_knowledge(subject=subject, text=text, source="ai", status="proposed", created_by="AI",
                         incident_id=incident_id)
        asked.add(subject.lower())
        waiting, done = waiting + 1, done + 1
    return done


def default_expiry(now: datetime | None = None) -> datetime:
    return (now or datetime.utcnow()) + timedelta(days=AI_DAYS)
