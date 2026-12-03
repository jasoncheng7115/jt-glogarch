# SPDX-License-Identifier: AGPL-3.0-or-later
"""A query an AI answer ran -> a Graylog event definition (1.39). Create only, as the signed-in user's
Graylog session; never changes or deletes one.

Measured on Graylog 7.2.2 (2026-12-03): POST /api/events/definitions takes {"entity", "share_request"};
an aggregation counts with series {"id", "type": "count"}; ?schedule=false stores it DISABLED,
?schedule=true ENABLED. Graylog 6 takes the definition flat (the Alerting page's notes), so a 400 to
the wrapper is tried once flat, like the dashboard export."""
from __future__ import annotations

import re

from glogarch.ai import graylog_tools as G

OPS = (">", ">=")
WINDOW_MIN = (1, 1440)           # minutes searched each run (1 minute .. 1 day)
EVERY_MIN = (1, 1440)            # minutes between runs
THRESHOLD = (0, 10_000_000)
MAX_TITLE = 200
MAX_NOTIFICATIONS = 10
_ID = re.compile(r"[0-9a-f]{24}")
_FIELD = re.compile(r"[A-Za-z0-9_@.\-]{1,100}")
SERIES_ID = "count-"


class AlertError(ValueError):
    """A value the definition cannot be made from (the message says which)."""


def clean_title(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()[:MAX_TITLE]


def definition(*, title: str, query: str, streams: list[str], op: str, threshold, window_min, every_min,
               group_by: str = "", notifications: list[str] | None = None, priority: int = 2,
               description: str = "") -> dict:
    """The event definition: count the query's messages over the last window_min minutes, every
    every_min minutes; an event when the count (per group_by value, when given) is op threshold."""
    title = clean_title(title)
    if not title:
        raise AlertError("Give the alert a title")
    if op not in OPS:
        raise AlertError("The condition must be > or >=")
    try:
        threshold, window_min, every_min = int(threshold), int(window_min), int(every_min)
    except (TypeError, ValueError):
        raise AlertError("The threshold, the time range and the interval must be whole numbers") from None
    if not THRESHOLD[0] <= threshold <= THRESHOLD[1]:
        raise AlertError(f"The threshold must be between {THRESHOLD[0]} and {THRESHOLD[1]}")
    if not WINDOW_MIN[0] <= window_min <= WINDOW_MIN[1]:
        raise AlertError(f"The time range must be between {WINDOW_MIN[0]} and {WINDOW_MIN[1]} minutes")
    if not EVERY_MIN[0] <= every_min <= EVERY_MIN[1]:
        raise AlertError(f"The interval must be between {EVERY_MIN[0]} and {EVERY_MIN[1]} minutes")
    group_by = str(group_by or "").strip()
    if group_by and not _FIELD.fullmatch(group_by):
        raise AlertError("The field to group by is not a field name")
    streams = [s for s in (streams or []) if isinstance(s, str) and _ID.fullmatch(s)]
    notes = [n for n in dict.fromkeys(notifications or []) if isinstance(n, str) and _ID.fullmatch(n)][:MAX_NOTIFICATIONS]
    if priority not in (1, 2, 3):
        priority = 2
    q = (query or "").strip()
    return {
        "title": title, "description": str(description or "")[:1000], "priority": priority, "alert": True,
        "config": {"type": "aggregation-v1", "query": "" if q in ("*", "*:*") else q, "query_parameters": [],
                   "streams": streams, "filters": [],
                   "search_within_ms": window_min * 60_000, "execute_every_ms": every_min * 60_000,
                   "group_by": [group_by] if group_by else [],
                   "series": [{"id": SERIES_ID, "type": "count"}],
                   "conditions": {"expression": {"expr": op, "left": {"expr": "number-ref", "ref": SERIES_ID},
                                                 "right": {"expr": "number", "value": threshold}}},
                   "event_limit": 100},
        # Graylog accepts a key field only when field_spec defines it (400 "key_spec can only contain fields
        # defined in field_spec", measured 7.2.2): the grouped value is copied from the message onto the event
        "field_spec": ({group_by: {"data_type": "string", "providers": [
            {"type": "template-v1", "template": "${source.%s}" % group_by, "require_values": False}]}}
            if group_by else {}),
        "key_spec": [group_by] if group_by else [],
        "notification_settings": {"grace_period_ms": every_min * 60_000, "backlog_size": 0},
        "notifications": [{"notification_id": n} for n in notes],
        "storage": [{"type": "persist-to-streams-v1", "streams": ["000000000000000000000002"]}],
    }


def _message(r) -> str:
    try:
        return str(r.json().get("message") or r.text)
    except ValueError:
        return r.text


async def create(server, auth: tuple[str, str], defn: dict, enable: bool) -> str:
    """POST the definition; returns its id. Wrapped first (Graylog 7), flat once on a 400 (Graylog 6)."""
    import httpx
    hdr = {"X-Requested-By": "jt-glogarch", "Accept": "application/json"}
    params = {"schedule": "true" if enable else "false"}
    url = G._base_url(server) + "/api/events/definitions"
    async with httpx.AsyncClient(verify=bool(server.verify_ssl), timeout=G.GRAYLOG_TIMEOUT_SEC,
                                 auth=auth, headers=hdr) as c:
        r = await c.post(url, params=params, json={"entity": defn, "share_request": None})
        if r.status_code == 400:
            flat = await c.post(url, params=params, json=defn)
            if flat.status_code < 400:
                r = flat
        if r.status_code >= 400:
            raise RuntimeError(f"Graylog refused the alert (HTTP {r.status_code}): {_message(r)[:300]}")
        did = r.json().get("id")
        if not isinstance(did, str) or not _ID.fullmatch(did):
            raise RuntimeError("Graylog did not return an event definition id")
        return did


async def notifications(server, auth: tuple[str, str]) -> list[dict]:
    """The Graylog notifications the user may attach: id, title, type (never their settings)."""
    import httpx
    hdr = {"X-Requested-By": "jt-glogarch", "Accept": "application/json"}
    out, page = [], 1
    async with httpx.AsyncClient(verify=bool(server.verify_ssl), timeout=G.GRAYLOG_TIMEOUT_SEC,
                                 auth=auth, headers=hdr) as c:
        while page <= 10:
            r = await c.get(G._base_url(server) + "/api/events/notifications", params={"page": page, "per_page": 100})
            if r.status_code >= 400:
                raise RuntimeError(f"Graylog refused the notification list (HTTP {r.status_code}): {_message(r)[:200]}")
            d = r.json()
            for n in d.get("notifications") or []:
                if isinstance(n, dict) and _ID.fullmatch(str(n.get("id", ""))):
                    out.append({"id": n["id"], "title": str(n.get("title") or "")[:200],
                                "type": str((n.get("config") or {}).get("type") or "")[:60]})
            if page * 100 >= int(d.get("total") or 0):
                break
            page += 1
    return out
