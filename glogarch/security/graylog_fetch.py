# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Graylog scripting-API aggregation for the security detectors.

`POST /api/search/aggregate` (measured on 7.2.2, 2026-11-19): needs at
least one grouping, returns `schema` (one column per grouping and metric, in
request order) and `datarows`. Events without the grouping field come back as
one "(Empty Value)" row, which the engine reads as coverage. A metric with no value in a
group (`min` of a field those events do not have) comes back as the text "-" (7.2.3,
2026-12-23), and "-" is also what Windows, Sophos and others write for "no address": neither
is a value.
"""
from __future__ import annotations

from datetime import datetime, timezone

from glogarch.graylog.client import GraylogClient
from glogarch.security.engine import EMPTY

NO_VALUE = "-"


def _iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def aggregate_body(query: str, group_field: str, metrics: tuple, time_from: datetime,
                   time_to: datetime, limit: int) -> dict:
    return {
        "query": query,
        "timerange": {"type": "absolute", "from": _iso(time_from), "to": _iso(time_to)},
        "group_by": [{"field": group_field, "limit": int(limit)}],
        "metrics": [{"function": fn, **({"field": fld} if fld else {})} for fn, fld in metrics],
    }


def _number(v):
    """A metric as a number; None when it has none."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return int(v) if isinstance(v, float) and v.is_integer() else v


def parse_rows(resp: dict, metrics: tuple) -> list[dict]:
    keys = ["entity"] + [fn if fld is None else f"{fn}:{fld}" for fn, fld in metrics]
    rows = []
    for raw in resp.get("datarows") or []:
        if not isinstance(raw, list) or len(raw) != len(keys):
            continue
        row = dict(zip(keys, raw))
        if row["entity"] == NO_VALUE:
            row["entity"] = EMPTY
        for k in keys[1:]:
            row[k] = _number(row[k])
        rows.append(row)
    return rows


def make_pair_fetch(client: GraylogClient):
    """Counts per (field_a, field_b) combination (added 1.29, new login sources):
    two groupings in one aggregation; each datarow is [a, b, count]."""
    async def fetch_pairs(query, fields, time_from, time_to, limit):
        body = aggregate_body(query, fields[0], (("count", None),), time_from, time_to, limit)
        body["group_by"] = [{"field": f, "limit": int(limit)} for f in fields]
        resp = await client.post_once("/api/search/aggregate", json=body,
                                      headers={"X-Requested-By": "jt-glogarch"})
        out = []
        for raw in (resp or {}).get("datarows") or []:
            if isinstance(raw, list) and len(raw) == 3:
                n = raw[2]
                a, b = (EMPTY if x == NO_VALUE else x for x in raw[:2])
                out.append({"a": a, "b": b, "count": int(n) if isinstance(n, (int, float)) else 0})
        return out
    return fetch_pairs


def make_group_fetch(client: GraylogClient):
    """[((value, ...), count)] per combination of any number of fields (1.52, behaviour
    baselines); `limits` = how many values per field."""
    async def fetch_groups(query, fields, time_from, time_to, limits):
        body = aggregate_body(query, fields[0], (("count", None),), time_from, time_to, limits[0])
        body["group_by"] = [{"field": f, "limit": int(n)} for f, n in zip(fields, limits)]
        resp = await client.post_once("/api/search/aggregate", json=body,
                                      headers={"X-Requested-By": "jt-glogarch"})
        out = []
        for raw in (resp or {}).get("datarows") or []:
            if isinstance(raw, list) and len(raw) == len(fields) + 1:
                n = raw[-1]
                out.append((tuple(EMPTY if x == NO_VALUE else x for x in raw[:-1]),
                            int(n) if isinstance(n, (int, float)) else 0))
        return out
    return fetch_groups


def make_sum_fetch(client: GraylogClient):
    """[((value, ...), sum of `metric`, events)] per combination of fields, largest sum first (1.58).
    Measured on 7.2.3 (2026-12-29): the sort also decides which values each grouping keeps; events
    without the field sum to 0; a text field is refused."""
    async def fetch_sums(query, fields, metric, time_from, time_to, limits):
        body = aggregate_body(query, fields[0], (("sum", metric), ("count", None)), time_from, time_to, limits[0])
        body["group_by"] = [{"field": f, "limit": int(n)} for f, n in zip(fields, limits)]
        body["metrics"][0]["sort"] = "desc"
        resp = await client.post_once("/api/search/aggregate", json=body,
                                      headers={"X-Requested-By": "jt-glogarch"})
        out = []
        for raw in (resp or {}).get("datarows") or []:
            if isinstance(raw, list) and len(raw) == len(fields) + 2:
                out.append((tuple(EMPTY if x == NO_VALUE else x for x in raw[:-2]),
                            _number(raw[-2]) or 0, int(_number(raw[-1]) or 0)))
        return out
    return fetch_sums


def make_fetch(client: GraylogClient):
    async def fetch(query, group_field, metrics, time_from, time_to, limit):
        body = aggregate_body(query, group_field, metrics, time_from, time_to, limit)
        resp = await client.post_once("/api/search/aggregate", json=body,
                                 headers={"X-Requested-By": "jt-glogarch"})
        return parse_rows(resp or {}, metrics)
    return fetch


EVENT_PAGE = 2000           # messages per read; Graylog refuses from + size past 10,000


def _epoch_ms(v) -> int | None:
    try:
        return int(datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def make_events_fetch(client: GraylogClient):
    """The newest `limit` events of a query, oldest first: time, message id and one field's value
    (correlation rules, 1.49). Returns (events, cut short). Two or three small fields per message,
    read page by page; measured on 7.2.3 (2026-12-27): sort and `from` are exact, a missing field is "-"."""
    from glogarch.security.correlation import Event

    async def fetch_events(query, field, time_from, time_to, limit):
        fields = ["timestamp", "_id"] + ([field] if field and field not in ("timestamp", "_id") else [])
        out, seen, cut = [], set(), False
        while True:
            n = min(EVENT_PAGE, limit - len(seen))
            resp = await client.post_once("/api/search/messages", json={
                "query": query, "fields": fields, "from": len(seen), "size": n, "sort": "timestamp", "sort_order": "desc",
                "timerange": {"type": "absolute", "from": _iso(time_from), "to": _iso(time_to)},
            }, headers={"X-Requested-By": "jt-glogarch"})
            rows = [r for r in (resp or {}).get("datarows") or [] if isinstance(r, list) and len(r) == len(fields)]
            new = 0
            for r in rows:
                if r[1] in seen:
                    continue
                seen.add(r[1])
                new += 1
                t = _epoch_ms(r[0])
                if t is not None:
                    v = r[2] if len(r) > 2 and r[2] not in (None, NO_VALUE, EMPTY) else ""
                    out.append(Event(t=t, id=str(r[1]), value=str(v)))
            if len(rows) < n or not new:
                break
            if len(seen) >= limit:
                cut = True
                break
        out.sort(key=lambda e: e.t)
        return out, cut
    return fetch_events


def make_rows_fetch(client: GraylogClient):
    """The oldest `limit` messages of a query with several fields, oldest first (security/vulns.py):
    (rows as {field: text}, more were waiting, queries sent)."""
    async def fetch_rows(query, fields, time_from, time_to, limit):
        cols, out, sent = [*fields, "_id"], {}, 0
        read = 0
        while True:
            n = min(EVENT_PAGE, limit - read)
            resp = await client.post_once("/api/search/messages", json={
                "query": query, "fields": cols, "from": read, "size": n, "sort": "timestamp", "sort_order": "asc",
                "timerange": {"type": "absolute", "from": _iso(time_from), "to": _iso(time_to)},
            }, headers={"X-Requested-By": "jt-glogarch"})
            sent += 1
            rows = [r for r in (resp or {}).get("datarows") or [] if isinstance(r, list) and len(r) == len(cols)]
            read += len(rows)
            for r in rows:
                out[str(r[-1])] = {f: ("" if v in (None, NO_VALUE, EMPTY) else str(v)) for f, v in zip(fields, r)}
            if len(rows) < n:
                return list(out.values()), False, sent
            if read >= limit:
                return list(out.values()), True, sent
    return fetch_rows


def make_bucket_fetch(client: GraylogClient):
    """Counts per (time bucket, value of a field): [(bucket start ISO, entity, count)] (rule backtest,
    1.49). The bucket's text carries the time zone Graylog answers in."""
    async def fetch_buckets(query, field, unit, time_from, time_to, limit):
        body = aggregate_body(query, field, (("count", None),), time_from, time_to, limit)
        body["group_by"] = [{"field": "timestamp", "timeunit": unit}, {"field": field, "limit": int(limit)}]
        resp = await client.post_once("/api/search/aggregate", json=body, headers={"X-Requested-By": "jt-glogarch"})
        out = []
        for r in (resp or {}).get("datarows") or []:
            if isinstance(r, list) and len(r) == 3 and isinstance(r[2], (int, float)) and r[1] not in (NO_VALUE, EMPTY):
                out.append((str(r[0]), str(r[1]), int(r[2])))
        return out
    return fetch_buckets
