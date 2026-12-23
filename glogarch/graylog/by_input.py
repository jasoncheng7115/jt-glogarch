# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""An aggregation grouped by `gl2_source_input`, also when some of its messages have no such field.

Messages restored by Bulk import carry no `gl2_*` fields (they are left out of an archive), and Graylog
looks up the name of every input in the result: with one message without the field in the period it
refuses the whole aggregation (HTTP 400 "state should be: hexString has 24 characters", measured on
7.2.3). Asked again in a way that works:

  * a total: grouped by `source` instead, so every message is still counted;
  * figures per input: only the messages that have an input, since the others belong to none.
"""
from __future__ import annotations

FIELD = "gl2_source_input"


LEFT_OUT = "Messages without an input (restored by Bulk import) are not in these figures: Graylog cannot group them by input"


def refused(e: Exception, body: dict) -> bool:
    return "hexString" in str(e) and any(g.get("field") == FIELD for g in body.get("group_by") or [])


def total_body(body: dict) -> dict:
    return {**body, "group_by": [{**g, "field": "source"} if g.get("field") == FIELD else g for g in body["group_by"]]}


def with_input_body(body: dict) -> dict:
    q = str(body.get("query") or "*").strip()
    has = f"_exists_:{FIELD}"
    return {**body, "query": has if q in ("", "*", "*:*") else f"({q}) AND {has}"}


async def ask(post, body: dict, *, total: bool):
    """`await post(body)`, asked once more when Graylog refused it for messages without an input."""
    try:
        return await post(body)
    except Exception as e:
        if not refused(e, body):
            raise
        res = await post(total_body(body) if total else with_input_body(body))
        if not total and isinstance(res, dict):
            res["left_out"] = LEFT_OUT
        return res
