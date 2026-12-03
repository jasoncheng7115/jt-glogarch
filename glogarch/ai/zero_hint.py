# SPDX-License-Identifier: AGPL-3.0-or-later
"""When a query finds nothing, find out WHY before the model concludes "there are none".

Example: the model searched `source:dns-01 AND message:blocked` (0) and said AdGuard
had no blocked records; `action:Blocked` held 35,544 that day. Fields and keywords
therefore need handling that knows the context.

Measured on log4 (Graylog 7.2.2, 2026-11-28, one hour of source:dns-01):
- `message`, `full_message` and `source` are analysed text: `message:query` = `message:Query`,
  `source:DNS-01` = `source:dns-01`.
- Every other string field is a keyword and matches exactly, case included:
  `action:blocked` 0 / `action:Blocked` 1,721; `app:adguardhome` 0 / `app:AdGuardHome` 46,816.
- A bare word is looked up in every field, case-sensitively for keywords:
  `Blocked` 1,720, `blocked` 0, `AdGuardHome` 46,811, `adguardhome` 0.
- A leading wildcard (`QH:*microsoft.com`) is refused by OpenSearch.

So a case guess cannot find `AdGuardHome` from `adguardhome`. Instead we ask Graylog for the
values the field really holds (one terms aggregation) and compare them without case; for a word
in the message text we look for it as a value in the other fields of matching messages. Each
finding comes back with a query to use and its exact count, so the model has facts, not advice.

Cost: only after an empty result, at most PROBE_LIMIT Graylog requests (aggregations and one
small message read), within DEADLINE_SEC. Nothing here changes Graylog.
"""
from __future__ import annotations

import asyncio
import difflib
import re
import time
from typing import Any, Awaitable, Callable

from glogarch.utils.logging import get_logger

log = get_logger("ai.zero_hint")

TEXT_FIELDS = {"message", "full_message", "short_message", "source"}
PROBE_LIMIT = 10
DEADLINE_SEC = 20
VALUES_LIMIT = 500           # distinct values read from a field to compare without case
SAMPLE_SIZE = 5
FIELDS_TTL_SEC = 600
MAX_CLAUSES = 3

_FIELD = r"[A-Za-z_@][\w.@-]{0,99}"
_CLAUSE = re.compile(rf'(?<![\w.@:-])(?P<f>{_FIELD}):(?P<v>"(?:[^"\\]|\\.)*"|[^\s()"\[\]{{}}]+)')
_OPS = {"AND", "OR", "NOT", "TO"}
_BARE = re.compile(r'(?<![\w.@:"-])([A-Za-z][\w.-]{1,60})(?![\w.@:-])')

_fields_cache: dict[str, tuple[float, set[str]]] = {}


def _unquote(v: str) -> str:
    if len(v) >= 2 and v[0] == v[-1] == '"':
        return re.sub(r'\\(.)', r'\1', v[1:-1])
    return v


def _quote(v: str) -> str:
    if re.fullmatch(r"[\w.@-]+", v):
        return v
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _phrase(v: str) -> str:
    """A word searched without a field. Quoted when it holds anything but letters and digits: unquoted,
    message/source split pc-108 into pc OR 108 (measured on log4: Pc-108 matched 1,228,044 messages,
    "pc-108" none); a keyword field matches the quoted form exactly as before."""
    if re.fullmatch(r"\w+", v):
        return v
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'


def clauses(query: str) -> list[dict]:
    """`field:value` terms we can reason about: no wildcard, regex, range or fuzzy value, no _exists_."""
    out = []
    for m in _CLAUSE.finditer(query or ""):
        f, raw = m.group("f"), m.group("v")
        if f.startswith("_") or raw.startswith(("/", "[", "{")) or re.search(r"[*?~]", raw.strip('"')):
            continue
        out.append({"field": f, "raw": raw, "value": _unquote(raw), "span": m.span()})
    return out[:MAX_CLAUSES]


def bare_words(query: str) -> list[str]:
    """Words searched in every field (no field name): candidates for a case or field mix-up."""
    q = _CLAUSE.sub(" ", query or "")
    q = re.sub(r'"(?:[^"\\]|\\.)*"', " ", q)
    return [w for w in _BARE.findall(q) if w.upper() not in _OPS][:MAX_CLAUSES]


def rest_of(query: str, span: tuple[int, int]) -> str | None:
    """The query without one clause, when the query is a plain AND of terms; else None."""
    q = query or ""
    if re.search(r"\b(OR|NOT)\b|[()]", q) or q.lstrip().startswith("-"):
        return None
    left, right = q[:span[0]], q[span[1]:]
    rest = (left + " " + right).strip()
    rest = re.sub(r"^\s*AND\b|\bAND\s*$", "", rest).strip()
    rest = re.sub(r"\bAND\s+AND\b", "AND", rest)
    return rest or "*"


def and_(rest: str | None, term: str) -> str:
    """rest AND term. A rest with more than one term is bracketed: Lucene reads `a OR b AND c` as
    `a OR (b AND c)`, which would drop the new condition from `a`."""
    rest = (rest or "").strip()
    if not rest or rest == "*":
        return term
    if term.strip() == rest or term.strip() == f"({rest})":
        return rest            # the same condition twice (`message:order AND message:order`) reads as a slip
    return f"{rest} AND {term}" if not re.search(r"\s", rest) else f"({rest}) AND {term}"


def similar_fields(name: str, known: set[str], n: int = 6) -> list[str]:
    """Fields that look like `name`: close spelling, or sharing a word (src_ip ~ source_ip, client_ip)."""
    low = {k.lower(): k for k in known}
    close = [low[x] for x in difflib.get_close_matches(name.lower(), list(low), n=n, cutoff=0.6)]
    parts = [p for p in re.split(r"[_.@-]+", name.lower()) if len(p) >= 2]
    share = sorted(k for k in known if any(p in re.split(r"[_.@-]+", k.lower()) for p in parts))
    out = list(dict.fromkeys(close + share))
    return [x for x in out if x != name][:n]


def match_values(want: str, values: list[tuple[str, int]]) -> tuple[list, list]:
    """(same text ignoring case, values containing it ignoring case), each [(value, count)]."""
    w = want.lower()
    same = [(v, n) for v, n in values if isinstance(v, str) and v.lower() == w and v != want]
    part = [(v, n) for v, n in values if isinstance(v, str) and w in v.lower() and v.lower() != w]
    return same, sorted(part, key=lambda x: -x[1])[:5]


def fields_holding(word: str, messages: list[dict]) -> list[tuple[str, str]]:
    """(field, exact value) of the messages whose value IS the word, ignoring case (message text left out)."""
    w = word.lower()
    seen: dict[tuple[str, str], int] = {}
    for m in messages:
        for f, v in (m or {}).items():
            if f in TEXT_FIELDS or f.startswith("gl2_") or f in ("_id", "streams"):
                continue
            if isinstance(v, str) and v.lower() == w:
                seen[(f, v)] = seen.get((f, v), 0) + 1
    return sorted(seen, key=lambda k: -seen[k])


class Prober:
    """The Graylog calls a diagnosis needs, counted against PROBE_LIMIT."""

    def __init__(self, count: Callable[[str], Awaitable[int]],
                 values: Callable[[str, str], Awaitable[list[tuple[str, int]]]],
                 sample: Callable[[str], Awaitable[list[dict]]],
                 fields: Callable[[], Awaitable[set[str]]], limit: int = PROBE_LIMIT):
        self._count, self._values, self._sample, self._fields = count, values, sample, fields
        self.used, self.limit = 0, limit

    def _take(self) -> bool:
        if self.used >= self.limit:
            return False
        self.used += 1
        return True

    async def count(self, q: str) -> int | None:
        return await self._count(q) if self._take() else None

    async def values(self, field: str, q: str) -> list[tuple[str, int]] | None:
        return await self._values(field, q) if self._take() else None

    async def sample(self, q: str, n: int = SAMPLE_SIZE) -> list[dict] | None:
        return await self._sample(q, n) if self._take() else None

    async def fields(self) -> set[str]:
        return await self._fields()


async def diagnose(query: str, p: Prober) -> list[dict]:
    """Hints for an empty result: [{kind, text, try?, count?}] in the order they were found."""
    hints: list[dict] = []
    try:
        known = await p.fields()
    except Exception as e:  # the field list is a help, not a requirement
        log.info("Field list unavailable for the zero-result check", error=str(e)[:200])
        known = set()
    cs = clauses(query)
    # Which condition empties the result? Drop each in turn: the one whose removal brings back the most
    # messages is the likeliest mistake (source:dns-01 AND message:blocked -> without the message term,
    # 46,000 come back; without source, only other hosts' "blocked" lines). A condition whose removal still
    # leaves nothing is not the one to blame.
    order = []
    for c in cs:
        rest = rest_of(query, c["span"])
        if rest is None or rest == "*" or (known and c["field"] not in known):
            order.append((float("inf"), c))
            continue
        n = await p.count(rest)
        if n is None:
            break
        if n:
            order.append((n, c))
    if not order and cs:
        # every condition is needed to empty it (several are wrong): look at each keyword value on its own
        for c in cs:
            if c["field"] not in TEXT_FIELDS and (not known or c["field"] in known):
                order.append((0, {**c, "alone": True}))
    order.sort(key=lambda x: -x[0])
    for _, c in order:
        if hints and not c.get("alone"):  # the first condition that explains the empty result is enough
            break
        f, v = c["field"], c["value"]
        rest = "*" if c.get("alone") else rest_of(query, c["span"])
        if known and f not in known:
            sim = similar_fields(f, known)
            hints.append({"kind": "unknown_field", "field": f, "similar": sim,
                          "text": f"Graylog has no field named {f}." + (f" Fields with a similar name: {', '.join(sim)}." if sim else "")})
            continue
        if f in TEXT_FIELDS:
            await _word_elsewhere(v, rest, p, hints, where=f)
            continue
        vals = await p.values(f, rest or "*")
        if vals is None:
            break
        if any(x == v for x, _ in vals):  # the value exists as typed: another condition empties the result
            continue
        real = [(x, n) for x, n in vals if x != "(Empty Value)"]
        if not real:
            hints.append({"kind": "field_empty", "field": f,
                          "text": f"No message matching the rest of the query has a value in {f}."})
            await _fields_of(rest, p, hints)
            continue
        same, part = match_values(v, real)
        if same:
            x, n = same[0]
            hints.append({"kind": "case", "field": f, "try": and_(rest, f"{f}:{_quote(x)}"), "count": n,
                          "text": f"{f} is matched exactly, case included: the value is {x!r}, not {v!r}."})
            continue
        if part:
            hints.append({"kind": "contains", "field": f, "values": part,
                          "text": f"{f} holds whole values only; values that contain {v!r}: "
                                  + ", ".join(f"{x!r} ({n})" for x, n in part)})
            continue
        top = real[:8]
        hints.append({"kind": "values", "field": f, "values": top,
                      "text": f"{v!r} is not a value of {f} here; its most common values: "
                              + ", ".join(f"{x!r} ({n})" for x, n in top)})
    if not hints:
        for w in bare_words(query):
            await _word_elsewhere(w, None, p, hints, where=None, query=query)
    return hints


async def _word_elsewhere(word: str, rest: str | None, p: Prober, hints: list, where: str | None,
                          query: str | None = None) -> None:
    """A word that is not in the message text (or matched no field as typed) may be a field VALUE
    with another case: try the bare word as Capitalised / UPPER / lower, then read a few messages
    to see which field holds it."""
    variants = [x for x in dict.fromkeys([word.capitalize(), word.upper(), word.lower(), word]) if x]
    if where is None and query is not None:
        variants = [x for x in variants if x != word]
    base = rest if where is not None else None
    for x in variants:
        q = and_(base, _phrase(x)) if where is not None else re.sub(
            rf'(?<![\w.@:"-]){re.escape(word)}(?![\w.@:-])', lambda _m: _phrase(x), query or "", count=1)
        n = await p.count(q)
        if n is None:
            return
        if not n:
            continue
        msgs = await p.sample(q) or []
        found = fields_holding(x, msgs)
        if found:
            f, val = found[0]
            exact = and_(base, f"{f}:{_quote(val)}") if where is not None else q.replace(_phrase(x), f"{f}:{_quote(val)}", 1)
            m = await p.count(exact)
            hints.append({"kind": "value_in_field", "field": f, "try": exact, "count": m if m is not None else n,
                          "text": (f"{word!r} is not in the {where} text; it is the value {val!r} of the field {f}."
                                   if where else f"{word!r} as typed matches nothing; the field {f} holds {val!r}.")})
        else:
            hints.append({"kind": "word_other_case", "try": q, "count": n,
                          "text": f"Written as {x!r} the word matches {n:,} message(s)."})
        return
    if where is None and query:
        # a mixed-case value (AdGuardHome) cannot be guessed: read messages matching the rest of the
        # query and look for the word as a field value, ignoring case
        m = re.search(rf'(?<![\w.@:"-]){re.escape(word)}(?![\w.@:-])', query)
        rest = rest_of(query, m.span()) if m else None
        if rest and rest != "*":
            found = fields_holding(word, await p.sample(rest) or [])
            if found:
                f, val = found[0]
                exact = and_(rest, f"{f}:{_quote(val)}")
                n = await p.count(exact)
                hints.append({"kind": "value_in_field", "field": f, "try": exact, "count": n,
                              "text": f"{word!r} as typed matches nothing (values are matched case included); "
                                      f"the field {f} holds {val!r}."})
        return
    if where:
        hints.append({"kind": "not_in_text", "field": where,
                      "text": f"No matching message has {word!r} in {where}, in any case. If it is a state "
                              "(blocked, denied, ...), it is usually a value of another field: read the fields of a "
                              "sample message, then top_values on the field that looks right."})
        await _fields_of(rest, p, hints)


async def _fields_of(rest: str | None, p: Prober, hints: list) -> None:
    """The fields that messages matching the rest of the query DO have (names only)."""
    if not rest or rest == "*":
        return
    msgs = await p.sample(rest)
    if not msgs:
        return
    names = sorted({f for m in msgs for f, v in m.items()
                    if v not in (None, "") and not f.startswith("gl2_") and f not in ("_id", "streams")})
    if names:
        hints.append({"kind": "fields_present", "query": rest, "fields": names[:40],
                      "text": f"Messages matching {rest} have these fields: {', '.join(names[:40])}."})


async def for_result(name: str, args: dict, result: Any, ctx: Any) -> list[dict] | None:
    """Hints for an own-tool result that found nothing; None when the result is not empty."""
    if not isinstance(result, dict):
        return None
    q = str(result.get("query") or args.get("query") or "").strip()
    if not q or q in ("*", "*:*"):
        return None
    empty = False
    if name == "count_messages":
        empty = result.get("count") == 0
    elif name == "aggregate":
        empty = result.get("rows_total") == 0
    elif name == "sample_messages":
        empty = result.get("total_matching") == 0
    elif name == "top_values":
        rows = result.get("rows") or []
        if not rows:
            empty = True
        elif all(r.get("value") == "(Empty Value)" for r in rows):
            # the query matches, the field is empty: which fields DO these messages have?
            p = _prober(ctx, args)
            hints: list[dict] = [{"kind": "field_empty", "field": result.get("field"),
                                  "text": f"Every matching message lacks the field {result.get('field')}."}]
            try:
                known = await p.fields()
                f = str(result.get("field") or "")
                if known and f not in known:
                    sim = similar_fields(f, known)
                    hints[0]["text"] = f"Graylog has no field named {f}." + (f" Similar: {', '.join(sim)}." if sim else "")
                await asyncio.wait_for(_fields_of(q, p, hints), DEADLINE_SEC)
            except Exception as e:  # hints are optional; the result stands without them
                log.info("Empty-field check stopped", tool=name, error=str(e)[:200])
            return hints
    if not empty:
        return None
    try:
        return await asyncio.wait_for(diagnose(q, _prober(ctx, args)), DEADLINE_SEC)
    except Exception as e:  # a probe failing must never turn a good (empty) answer into an error
        log.info("Zero-result check stopped", tool=name, error=str(e)[:200])
        return None


def _prober(ctx: Any, args: dict, limit: int = PROBE_LIMIT) -> Prober:
    from glogarch.ai import graylog_tools as G
    tr = G._timerange(args)

    async def scoped(q: str) -> str:
        # the same rule as call_tool: on a Graylog over the field limit a bare word is searched in message
        if q.strip() in ("", "*", "*:*"):
            return q
        lim = await G.server_limits(ctx)
        return G.scope_bare_words(q) if lim.get("bare_words") == "message" else q

    async def count(q: str) -> int:
        q = await scoped(q)
        res = await G._graylog_post(ctx, "/api/search/aggregate", {
            "query": q, "timerange": tr, "group_by": [{"field": "gl2_source_input", "limit": 1000}],
            "metrics": [{"function": "count"}]})
        return sum(int(r[1]) for r in res.get("datarows") or [])

    async def values(field: str, q: str) -> list[tuple[str, int]]:
        q = await scoped(q)
        res = await G._graylog_post(ctx, "/api/search/aggregate", {
            "query": q, "timerange": tr, "group_by": [{"field": field, "limit": VALUES_LIMIT}],
            "metrics": [{"function": "count"}]})
        return [(r[0], int(r[1])) for r in res.get("datarows") or []]

    async def sample(q: str, n: int = SAMPLE_SIZE) -> list[dict]:
        q = await scoped(q)
        res = await G._graylog_get(ctx, "/api/search/universal/absolute", {
            "query": q, "from": tr["from"], "to": tr["to"], "limit": max(1, min(int(n), FIND_SAMPLE)),
            "sort": "timestamp:desc", "decorate": "false"})
        return [m.get("message") or {} for m in res.get("messages") or []]

    async def fields() -> set[str]:
        key = getattr(getattr(ctx, "server", None), "name", "")
        hit = _fields_cache.get(key)
        if hit and time.time() - hit[0] < FIELDS_TTL_SEC:
            return hit[1]
        res = await G._graylog_get(ctx, "/api/system/fields", {})
        got = set(res.get("fields") or [])
        _fields_cache[key] = (time.time(), got)
        return got

    return Prober(count, values, sample, fields, limit)


# --- the field-finding stage: first find the fields that may hold it ------------------------
# Before filtering, learn where THIS site keeps a product, a state, a user or an address: the fields the
# matching messages really have, the real values of the ones that look like a state, and where a word
# appears. One read of FIND_SAMPLE messages, then at most FIND_AGGS aggregations and FIND_COUNTS counts.
FIND_SAMPLE = 50
FIND_AGGS = 4
FIND_COUNTS = 3
FIND_FIELDS_OUT = 60
_STATE_NAME = re.compile(r"(action|status|outcome|result|disposition|verdict|decision|level|severity|priority|"
                         r"type|category|reason|state|policy|rule|filter|blocked|allow|deny)", re.I)
_SKIP_FIELDS = {"_id", "streams", "gl2_message_id", "gl2_source_input", "gl2_source_node", "gl2_accounted_message_size",
                "gl2_remote_ip", "gl2_remote_port", "gl2_processing_timestamp", "gl2_receive_timestamp",
                "gl2_processing_duration_ms", "gl2_source_collector", "timestamp"}


def _short(v: Any, n: int = 80) -> Any:
    if isinstance(v, (int, float, bool)):
        return v
    v = str(v)
    return v if len(v) <= n else v[:n] + "..."


def profile(messages: list[dict]) -> list[dict]:
    """Per field of the sampled messages: how many have it, a few distinct examples, number-or-text."""
    total = len(messages) or 1
    seen: dict[str, dict] = {}
    for m in messages:
        for f, v in (m or {}).items():
            if f in _SKIP_FIELDS or v in (None, ""):
                continue
            d = seen.setdefault(f, {"field": f, "present": 0, "_vals": {}, "numeric": True})
            d["present"] += 1
            key = v if isinstance(v, (int, float, bool)) else str(v)
            d["_vals"][key] = d["_vals"].get(key, 0) + 1
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                d["numeric"] = False
    out = []
    for d in seen.values():
        vals = sorted(d.pop("_vals").items(), key=lambda x: -x[1])
        d["in_sample"] = f"{d.pop('present')}/{total}"
        d["distinct_in_sample"] = len(vals)
        d["examples"] = [_short(v) for v, _ in vals[:3]]
        d["kind"] = "number" if d.pop("numeric") else ("text" if d["field"] in TEXT_FIELDS else "keyword")
        out.append(d)
    out.sort(key=lambda d: (-int(d["in_sample"].split("/")[0]), d["field"]))
    return out


def state_like(fields: list[dict], total: int) -> list[str]:
    """Keyword fields that look like a state or category: few values in the sample, present in most
    messages, or named like one (action, status, outcome, ...)."""
    cand = []
    for d in fields:
        if d["kind"] != "keyword":
            continue
        have = int(d["in_sample"].split("/")[0])
        few = d["distinct_in_sample"] <= max(3, total // 5)
        named = bool(_STATE_NAME.search(d["field"]))
        if (few and have >= total * 0.5) or (named and d["distinct_in_sample"] <= total // 2):
            cand.append((0 if named else 1, -have, d["field"]))
    return [f for _, _, f in sorted(cand)][:FIND_AGGS]


async def find_fields(query: str, word: str, p: Prober) -> dict:
    """The fields of messages matching `query`, the real values of state-like ones, and where `word` is."""
    msgs = await p.sample(query, FIND_SAMPLE) or []
    fields = profile(msgs)
    out: dict = {"query": query, "sampled": len(msgs), "fields": fields[:FIND_FIELDS_OUT]}
    if not msgs:
        out["note"] = "No message matches this query in the time range: widen the range or loosen the query."
        return out
    states = {}
    for f in state_like(fields, len(msgs)):
        vals = await p.values(f, query)
        if vals is None:
            break
        states[f] = [{"value": v, "count": n} for v, n in vals[:15]]
    if states:
        out["value_counts"] = states
    if word:
        out["word"] = word
        out["word_found"] = await _locate(query, word, msgs, states, p)
    out["note"] = ("fields: from the newest messages (a sample); value_counts: EXACT counts of every value "
                   "over the whole time range. Keyword values match whole and case included: copy them as shown.")
    return out


async def _locate(query: str, word: str, msgs: list[dict], states: dict, p: Prober) -> list[dict]:
    """Where `word` appears: a value equal to it (any case), a value containing it, or a field named like it."""
    w = word.lower()
    found: dict[tuple[str, str], str] = {}
    for f, rows in states.items():                  # exact counts first: rare values are here even if unsampled
        for r in rows:
            v = r["value"]
            if isinstance(v, str) and v != "(Empty Value)" and (v.lower() == w or w in v.lower()):
                found[(f, v)] = "equal" if v.lower() == w else "contains"
    for m in msgs:
        for f, v in m.items():
            if f in _SKIP_FIELDS or not isinstance(v, str):
                continue
            if f in TEXT_FIELDS:
                if re.search(rf"\b{re.escape(w)}\b", v.lower()):
                    found.setdefault((f, ""), "text")
            elif v.lower() == w or (w in v.lower() and len(v) <= 200):
                found.setdefault((f, v), "equal" if v.lower() == w else "contains")
    if not any(k == "equal" for k in found.values()):
        # not in the sample: look for the word as a value in the whole range (case variants), then read it
        for x in dict.fromkeys([word, word.capitalize(), word.upper(), word.lower()]):
            q = and_(query, _quote(x))
            n = await p.count(q)
            if n is None:
                break
            if n:
                for f, v in fields_holding(x, await p.sample(q) or []):
                    found.setdefault((f, v), "equal")
                break
    names = [f for f in {f for m in msgs for f in m} if w in f.lower() and f not in _SKIP_FIELDS]
    res = []
    counts_left = FIND_COUNTS
    for (f, v), how in sorted(found.items(), key=lambda x: (x[1] != "equal", x[1] != "contains")):
        item = {"field": f, "how": how}
        if how == "text":
            item["query"] = and_(query, f"{f}:{_quote(word)}")
            item["note"] = "the word is in the analysed text (matched without case)"
        else:
            item["value"] = v
            item["query"] = and_(query, f"{f}:{_quote(v)}")
        if counts_left > 0:
            n = await p.count(item["query"])
            if n is not None:
                item["count"] = n
                counts_left -= 1
        res.append(item)
        if len(res) >= 8:
            break
    for f in sorted(names)[:5]:
        res.append({"field": f, "how": "field name contains the word"})
    return res


FIND_PROBES = 1 + FIND_AGGS + 4 + 1 + FIND_COUNTS


async def run_find_fields(args: dict, ctx: Any) -> dict:
    """The find_fields tool."""
    from glogarch.ai import graylog_tools as G
    word = str(args.get("word") or "").strip()[:100]
    if word and not re.fullmatch(r"[^\s\"*?]{1,100}", word):
        raise ValueError("word: one word or value without spaces, quotes or wildcards, e.g. blocked, AdGuard, 192.0.2.10")
    q = str(args.get("query") or "*").strip() or "*"
    out = await asyncio.wait_for(find_fields(q, word, _prober(ctx, args, FIND_PROBES)), DEADLINE_SEC * 2)
    out["timerange"] = G._timerange(args)
    # how each field can be searched, from this Graylog's own field types: the model writes the right
    # form the first time instead of finding out from an empty result
    try:
        lim = await G.server_limits(ctx)
        text, nums = set(lim.get("no_group") or G.ALWAYS_FULL_TEXT), set(lim.get("no_pattern") or [])
        for f in out.get("fields") or []:
            if isinstance(f, dict) and f.get("field"):
                f["search"] = search_kind(f["field"], text, nums)
    except Exception as e:
        log.info("Field types not added to find_fields", error=str(e)[:150])
    return out


SEARCH_KINDS = {
    "text": "words, any case; word*, fuzzy~ and \"phrase\"~N work",
    "keyword": "whole value, case as stored; value* prefix or /regex/ on the whole value; no leading * or ?",
    "number": "exact or range [a TO b], >=, <; no wildcard or regex",
}


def search_kind(field: str, text: set, nums: set) -> str:
    if field in nums:
        return SEARCH_KINDS["number"] if field != "timestamp" else \
            'date range: timestamp:["YYYY-MM-DD HH:MM:SS.sss" TO ...] (UTC, a space) or [now-1h TO now]'
    if field in text or field == "source":
        return SEARCH_KINDS["text"] if field != "source" else "whole host name, any case; mail* for mail.example.com"
    return SEARCH_KINDS["keyword"]
