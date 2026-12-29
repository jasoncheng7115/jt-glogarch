# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""A name the directory does not know (seen rarely, or not in the last day): looked up in Graylog at
once over the directory's identity fields, with the asker's own connection, and cached for an hour.
A prefix wildcard first (jason*, Jason*, JASON*), then, only when no field holds the name, a
case-insensitive word regex per field (measured on log4: 2-3 s per field over 7 days; Lucene
regexes are anchored, so `/(.*[ ._\\-\\\\+])?[Jj][Aa]...([\\@ ._\\-].*)?/`); what comes back is
checked with names.matches like everything else (a service mailbox such as sync@mail.example.com is dropped)."""
from __future__ import annotations

import asyncio
import time

from glogarch.identity import names as N
from glogarch.utils.logging import get_logger

log = get_logger(__name__)

TTL_SEC = 3600
MAX_FIELDS = 20
RANGE_SEC = 7 * 86400
_cache: dict[tuple, tuple[float, list]] = {}


def word_prefix(term: str) -> str:
    """(jason* OR Jason* OR JASON*): the forms a prefix wildcard can find; special characters escaped."""
    esc = lambda s: "".join(ch if ch.isalnum() else "\\" + ch for ch in s)
    forms = []
    for f in (term.lower(), term[:1].upper() + term[1:].lower(), term.upper()):
        if f not in forms:
            forms.append(f)
    return "(" + " OR ".join(esc(f) + "*" for f in forms) + ")"


def word_regex(term: str) -> str:
    out = []
    for ch in term:
        if ch.isalpha():
            out.append(f"[{ch.lower()}{ch.upper()}]")
        elif ch.isalnum():
            out.append(ch)
        else:
            out.append("\\" + ch)
    return "/(.*[ ._\\-\\\\+])?" + "".join(out) + "([\\@ ._\\-].*)?/"


async def lookup(ctx, d: dict | None, term: str, range_sec: int = RANGE_SEC) -> list[dict]:
    """[{field, value, count, role, via: 'live'}] for `term` over the directory's top identity fields."""
    from glogarch.identity.directory import _post
    t = str(term or "").strip().lower()
    fields = sorted((d or {}).get("fields") or {}, key=lambda f: -int(((d or {}).get("fields") or {})[f].get("count") or 0))[:MAX_FIELDS]
    if len(t) < 3 or not fields:
        return []
    key = (getattr(ctx.server, "name", ""), str(getattr(ctx, "username", "")), t)
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < TTL_SEC:
        return hit[1]
    roles = {f: ((d or {}).get("fields") or {}).get(f, {}).get("role") or N.role(f) for f in fields}
    found: list[dict] = []
    sem = asyncio.Semaphore(4)

    async def one(f, q):
        body = {"query": f"{f}:{q}", "timerange": {"type": "relative", "range": range_sec},
                "group_by": [{"field": f, "limit": 50}], "metrics": [{"function": "count"}]}
        async with sem:
            try:
                rows = (await _post(ctx, "/api/search/aggregate", body)).get("datarows") or []
            except Exception as e:
                log.info("Live identity lookup failed for a field", field=f, error=str(e)[:150])
                return
        for r in rows:
            v = str(r[0]) if r else ""
            if N.is_person_value(v) and N.matches(t, v):
                found.append({"field": f, "value": v, "count": int(r[-1] or 0), "role": roles[f], "via": "live"})
    # a prefix wildcard first (Graylog warns a regex can load the cluster): jason*, Jason*, JASON* cover jason, jason@corp,
    # "Jason Cheng"; only when no field has the name, the word regex (CORP\jason, "Cheng Jason")
    await asyncio.gather(*(one(f, word_prefix(t)) for f in fields))
    if not found:
        await asyncio.gather(*(one(f, word_regex(t)) for f in fields))
    found.sort(key=lambda x: -x["count"])
    _cache[key] = (time.monotonic(), found)
    if len(_cache) > 2000:
        for k in sorted(_cache, key=lambda k: _cache[k][0])[:1000]:
            _cache.pop(k, None)
    return found
