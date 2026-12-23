# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""A search an AI answer ran -> a saved search in Graylog. Create only, as the signed-in user's Graylog
session, so it is theirs and Graylog's own sharing decides who else sees it.

Measured on Graylog 7.2.3 (2026-12-22): a saved search is a view of type SEARCH made like a dashboard
(POST /api/views/search, then POST /api/views); streams go into the query's `filter`; it is then listed by
GET /api/search/saved and opened at /search/<view id>."""
from __future__ import annotations

import re

from glogarch.ai.gl_dashboard import _uid, clean_title

_ID = re.compile(r"[0-9a-f]{24}")
_FIELD = re.compile(r"[A-Za-z0-9_@.\-]{1,100}")
MAX_FIELDS = 8


class SearchError(ValueError):
    """A value the saved search cannot be made from."""


def build(*, title: str, query: str, streams: list[str], timerange: dict, fields: list[str] | None = None,
          description: str = "") -> tuple[dict, dict]:
    """(search body, view body without search_id): the message histogram and the message table."""
    title = clean_title(title)
    if not title:
        raise SearchError("Give the search a title")
    q = (query or "").strip()
    q = "" if q in ("*", "*:*") else q
    streams = [s for s in (streams or []) if isinstance(s, str) and _ID.fullmatch(s)]
    cols = [f for f in dict.fromkeys(fields or []) if isinstance(f, str) and _FIELD.fullmatch(f)
            and f not in ("timestamp", "source", "message")][:MAX_FIELDS]
    cols = ["timestamp", "source", *cols, "message"]
    qid, w_hist, w_msgs, s_hist, s_msgs = (_uid() for _ in range(5))
    interval = {"type": "auto", "scaling": 1.0}
    none = {"timerange": None, "query": None, "streams": [], "stream_categories": [], "filter": None, "filters": []}
    search = {"parameters": [], "queries": [{
        "id": qid, "query": {"type": "elasticsearch", "query_string": q}, "timerange": dict(timerange),
        "filter": {"type": "or", "filters": [{"type": "stream", "id": s} for s in streams]} if streams else None,
        "filters": [],
        "search_types": [
            {"id": s_hist, "type": "pivot", "name": "chart", **none, "rollup": True,
             "row_groups": [{"type": "time", "fields": ["timestamp"], "interval": interval}], "column_groups": [],
             "series": [{"type": "count", "id": "count()", "field": None}], "sort": []},
            {"id": s_msgs, "type": "messages", "name": None, **none, "limit": 100, "offset": 0,
             "sort": [{"field": "timestamp", "order": "DESC"}], "decorators": []}]}]}
    widgets = [
        {"id": w_hist, "type": "aggregation", **none,
         "config": {"visualization": "bar", "event_annotation": False,
                    "row_pivots": [{"fields": ["timestamp"], "type": "time", "config": {"interval": interval}}],
                    "column_pivots": [], "series": [{"config": {"name": None}, "function": "count()"}], "rollup": True,
                    "visualization_config": None, "formatting_settings": None, "sort": []}},
        {"id": w_msgs, "type": "messages", **none,
         "config": {"fields": cols, "show_message_row": True, "show_summary": True, "decorators": [],
                    "sort": [{"type": "pivot", "field": "timestamp", "direction": "Descending"}]}}]
    state = {qid: {"selected_fields": cols, "static_message_list_id": None,
                   "titles": {"widget": {w_hist: "Message Count", w_msgs: "All Messages"}},
                   "widgets": widgets, "widget_mapping": {w_hist: [s_hist], w_msgs: [s_msgs]},
                   "positions": {w_hist: {"col": 1, "row": 1, "height": 2, "width": "Infinity"},
                                 w_msgs: {"col": 1, "row": 3, "height": 6, "width": "Infinity"}},
                   "formatting": {"highlighting": []}, "display_mode_settings": {"positions": {}}}}
    view = {"type": "SEARCH", "title": title, "summary": "", "description": clean_title(description),
            "properties": [], "requires": {}, "state": state, "favorite": False}
    return search, view
