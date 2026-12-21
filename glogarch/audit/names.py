# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Names for the resources an audit entry acts on.

The listener names a resource from a cache of Graylog's lists (refreshed every few minutes). A
resource created and removed between two refreshes was shown as its id ("stream:6b27dc4a...").
Two facts recover the name without asking Graylog about a resource that may no longer exist:

* Graylog 7 sends a create as `{"entity": {...}, "share_request": ...}`, so the title sits one level
  down (measured on 7.2: stream and dashboard creates through the web UI).
* A Graylog id is a MongoDB ObjectId; its first 8 hex digits are the second it was made. The create
  request that made it is the one of the same kind whose request was running in that second.
"""

from __future__ import annotations

import json
import re
from collections import deque
from datetime import datetime

# create operation -> resource-cache prefix of what it makes
CREATE_KIND = {
    "stream.create": "stream",
    "view.create": "view",
    "dashboard.create": "view",
    "input.create": "input",
    "indexset.create": "indexset",
    "event.create": "event",
    "event_notif.create": "event_notif",
    "pipeline.create": "pipeline_pipeline",
    "pipeline_rule.create": "pipeline_rule",
    "output.create": "output",
    "auth_service.create": "auth_backend",
}

# the label of a stored "<label>:<8 hex>..." placeholder -> resource-cache prefix
PLACEHOLDER_KIND = {
    "stream": "stream", "view": "view", "dashboard": "view", "search": "view", "input": "input",
    "indexset": "indexset", "event": "event", "event_definition": "event",
    "notif": "event_notif", "notification": "event_notif", "pipeline": "pipeline_pipeline",
    "rule": "pipeline_rule", "output": "output", "backend": "auth_backend",
}
PLACEHOLDER_RE = re.compile(r"^(\w+):([a-f0-9]{8})\.\.\.$")
OBJECT_ID_RE = re.compile(r"^[a-f0-9]{24}$")
# a body cut short (nginx/syslog or max_body_size) no longer parses; its first title is still there
_TITLE_RE = re.compile(r'"(?:title|name)"\s*:\s*("(?:[^"\\]|\\.){1,400}")')

SLACK_SEC = 1          # ObjectId seconds vs the log's whole seconds
KEEP = 2000            # creates remembered in memory


def body_target(op: str, body_raw: str) -> str:
    """The name a request body gives its target ('' when none)."""
    if not body_raw or body_raw == "-":
        return ""
    try:
        body = json.loads(body_raw)
    except ValueError:
        if not (op.endswith(".create") or op.endswith(".modify")):
            return ""
        m = _TITLE_RE.search(body_raw)
        if not m:
            return ""
        try:
            return str(json.loads(m.group(1)))[:120]
        except ValueError:
            return ""
    if not isinstance(body, dict):
        return ""
    ent = body.get("entity")
    if isinstance(ent, dict) and not (body.get("title") or body.get("name")):
        body = ent                                  # Graylog 7 create / update shape
    if op == "auth.login":
        t = body.get("username", "")
    elif op.startswith("user."):
        t = body.get("username") or body.get("full_name") or ""
    elif op == "processing.config":
        procs = body.get("processor_order", [])
        names = [p.get("name", "") for p in procs if isinstance(p, dict) and p.get("name")]
        t = ", ".join(names)
    elif op in ("role.create", "role.modify"):
        t = body.get("name") or body.get("description") or ""
    else:
        t = body.get("title") or body.get("name") or ""
    return str(t)[:120] if t else ""


def epoch_of(ts: str) -> int | None:
    """Whole seconds of an nginx `$time_iso8601` (or a stored timestamp with an offset)."""
    try:
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        return None                                  # no offset: cannot be compared with an id
    return int(dt.timestamp())


class CreateLog:
    """Recent successful creates: (kind, first second, last second, title)."""

    def __init__(self, keep: int = KEEP):
        self._items: deque = deque(maxlen=keep)

    def record(self, op: str, ts: str, request_ms: float, title: str, status: int) -> None:
        kind = CREATE_KIND.get(op)
        end = epoch_of(ts)
        if not kind or not title or end is None or not 200 <= int(status or 0) < 300:
            return
        start = end - int((request_ms or 0) / 1000.0 + 0.999)
        self._items.append((kind, start, end, title))

    def match(self, kind: str, id_hex: str) -> str | None:
        """The title of the one create of `kind` running when this id was made, else None."""
        return match_create(self._items, kind, id_hex)


def match_create(items, kind: str, id_hex: str) -> str | None:
    try:
        t = int(id_hex[:8], 16)
    except (TypeError, ValueError):
        return None
    titles = {title for k, start, end, title in items
              if k == kind and start - SLACK_SEC <= t <= end + SLACK_SEC}
    return titles.pop() if len(titles) == 1 else None


def fill_stored(rows: list[dict]) -> list[tuple[int, str]]:
    """(id, name) for stored audit rows a name can now be given to.

    `rows` = id, timestamp, operation, status_code, request_time_ms, request_body, target_name, in any
    order. A create row with no name gets the one its body gives; a "<label>:<8 hex>..." row gets the
    title of the matching create. Nothing that already has a real name is touched."""
    out: list[tuple[int, str]] = []
    creates = []
    for r in rows:
        op = r.get("operation") or ""
        name = r.get("target_name") or ""
        if op not in CREATE_KIND:
            continue
        if not name:
            name = body_target(op, r.get("request_body") or "")
            if name:
                out.append((r["id"], name))
        if name:
            end = epoch_of(r.get("timestamp") or "")
            if end is not None and 200 <= int(r.get("status_code") or 0) < 300:
                start = end - int((r.get("request_time_ms") or 0) / 1000.0 + 0.999)
                creates.append((CREATE_KIND[op], start, end, name))
    for r in rows:
        m = PLACEHOLDER_RE.match(r.get("target_name") or "")
        if not m:
            continue
        kind = PLACEHOLDER_KIND.get(m.group(1))
        title = match_create(creates, kind, m.group(2)) if kind else None
        if title:
            out.append((r["id"], title))
    return out
