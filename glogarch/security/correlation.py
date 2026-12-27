# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Correlation rules (added 1.49): several kinds of events about ONE entity (an account, an address, a
host) inside one time window, in order or in any order, become one finding.

A rule has 1-8 steps. A step is a Graylog query and how much of it is needed: a number of events, a
number of different values of a field, or none at all (an absent step). `by` names the field that holds
the entity; a step may name its own, so a VPN log's `user` and Windows' `TargetUserName` meet.

How a rule is evaluated (each part bounded):
1. one aggregation per step gives the entities with enough events; an entity missing from one required
   step cannot match, and a step nobody has ends the rule at once (usually one or two queries);
2. for what is left (at most MAX_CANDIDATES) the events themselves are read: timestamp and id only;
3. `match()` finds the completions in memory. It is exact for the events it is given.

`match()` in a sequence: for every event j of a step, s(j) is the latest first event for which s(j)..j
holds enough events (and enough different values). The step can complete at j after the latest completion
p of the step before with p <= s(j). Taking the LATEST p is right for every limit at once: the gap, the
events an absent step forbids and the whole span all get smaller with a later p, and the start carried
with p never gets earlier. So no combination has to be tried.

Events used by a completion are not used again, so one attack is one finding, not one per event.

Pure with respect to I/O: the caller passes `fetch` (one aggregation) and `fetch_events` (one entity's
events of one step).
"""
from __future__ import annotations

import asyncio
import bisect
import ipaddress
import re
from dataclasses import dataclass, field as dfield
from datetime import datetime, timedelta, timezone

import yaml

from glogarch.identity.names import is_identity_field, parts
from glogarch.security.detectors import SEVERITIES
from glogarch.security.engine import EMPTY, build_query, lucene_quote
from glogarch.security.sigma import SigmaError, YAML_LOADER, refuse_aliases

MAX_STEPS = 8
MAX_QUERY = 4000
MAX_WINDOW = 1440            # minutes: a rule reads its window again in every run
MAX_COUNT = 5000
MAX_DISTINCT = 1000
MAX_RULE_BYTES = 64 * 1024
MAX_CANDIDATES = 20          # entities whose events are read, per rule and run
GROUP_LIMIT = 5000           # entities per step
MAX_EVENTS = 5000            # events read per entity and step (the newest)
MAX_RAW = 20                 # spellings of one entity (alice, CORP\alice, alice@corp.example)
RUN_BUDGET = 300             # queries all correlation rules may use in one run
MODES = ("active", "observe")
ORDERS = ("sequence", "any")
FIELD_RE = re.compile(r"[A-Za-z0-9_@][A-Za-z0-9_.@-]{0,99}")


class CorrelationError(ValueError):
    pass


class BudgetReached(Exception):
    pass


# --- the rule -------------------------------------------------------------------

_F = r"[A-Za-z_@][\w.@-]*"


def bare_words(q: str) -> list[str]:
    """Words of a Lucene query without a field. Graylog looks for them in every field, which
    OpenSearch refuses on an index with more fields than its clause limit (2,048 by default)."""
    s = str(q or "")
    if s.strip() in ("", "*", "*:*"):
        return []
    for _ in range(4):
        s = re.sub(_F + r"\s*:\s*\((?:[^()\"]|\"(?:[^\"\\]|\\.)*\"|\([^()]*\))*\)", " ", s)
    s = re.sub(_F + r'\s*:\s*"(?:[^"\\]|\\.)*"(~\d+)?', " ", s)
    s = re.sub(_F + r"\s*:\s*/(?:[^/\\]|\\.)*/", " ", s)
    s = re.sub(_F + r"\s*:\s*[\[{][^\]}]*[\]}]", " ", s)
    s = re.sub(_F + r'\s*:\s*(?:\\.|[^\s()"])+', " ", s)
    s = re.sub(r"\*:\*", " ", s)
    s = re.sub(r"\b(AND|OR|NOT|TO)\b", " ", s)
    left = re.findall(r'"(?:[^"\\]|\\.)*"|/(?:[^/\\]|\\.)+/|[^\s()+\-!&|]+', s)
    return [t for t in left if t not in ("*", "&&", "||")]


def _text(v, limit: int) -> str:
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()[:limit]


def _int(v, name: str, lo: int, hi: int) -> int:
    try:
        if isinstance(v, bool):
            raise ValueError
        n = int(v)
    except (TypeError, ValueError):
        raise CorrelationError(f"{name}: a whole number from {lo} to {hi}")
    if not lo <= n <= hi:
        raise CorrelationError(f"{name}: a whole number from {lo} to {hi}")
    return n


def minutes(v, name: str, hi: int = MAX_WINDOW) -> int:
    """30, "30", "30m", "2h", "1d" -> minutes."""
    m = re.fullmatch(r"\s*(\d{1,6})\s*([mhd]?)\s*", str(v if v is not None else ""))
    n = int(m.group(1)) * {"": 1, "m": 1, "h": 60, "d": 1440}[m.group(2)] if m else 0
    if not 1 <= n <= hi:
        raise CorrelationError(f"{name}: from 1 to {hi} minutes")
    return n


def _field(v, name: str) -> str:
    f = str(v or "").strip()
    if not FIELD_RE.fullmatch(f):
        raise CorrelationError(f"{name}: a Graylog field name")
    return f


def _step(raw, i: int) -> dict:
    if not isinstance(raw, dict):
        raise CorrelationError(f"Step {i}: not a step")
    q = str(raw.get("query") or "").strip()
    if not q or q in ("*", "*:*"):
        raise CorrelationError(f"Step {i}: a query is required, and it cannot be every message")
    if len(q) > MAX_QUERY:
        raise CorrelationError(f"Step {i}: the query is longer than {MAX_QUERY} characters")
    bare = bare_words(q)
    if bare:
        raise CorrelationError(f"Step {i}: every word needs a field, for example message:\"word\" (without one: {bare[0][:60]})")
    out = {"name": _text(raw.get("name"), 80) or f"Step {i}", "query": q, "count": 1, "distinct": None,
           "absent": raw.get("absent") is True, "within": None, "by": ""}
    if raw.get("count") not in (None, ""):
        out["count"] = _int(raw["count"], f"Step {i}, count", 1, MAX_COUNT)
    d = raw.get("distinct")
    if d not in (None, "", {}):
        if not isinstance(d, dict):
            raise CorrelationError(f"Step {i}, different values: a field and a count")
        out["distinct"] = {"field": _field(d.get("field"), f"Step {i}, different values"),
                           "count": _int(d.get("count"), f"Step {i}, different values", 2, MAX_DISTINCT)}
        if out["absent"]:
            raise CorrelationError(f"Step {i}: an absent step cannot ask for different values")
    if raw.get("within") not in (None, "", 0):
        out["within"] = minutes(raw["within"], f"Step {i}, within")
    if raw.get("by"):
        out["by"] = _field(raw["by"], f"Step {i}, entity field")
    return out


def normalize(raw) -> dict:
    """The stored form of a rule from what the form or a YAML file sent."""
    if not isinstance(raw, dict):
        raise CorrelationError("Not a correlation rule: no steps")
    steps = raw.get("steps")
    if not isinstance(steps, list) or not steps:
        raise CorrelationError("Not a correlation rule: no steps")
    if len(steps) > MAX_STEPS:
        raise CorrelationError(f"At most {MAX_STEPS} steps")
    title = _text(raw.get("title"), 200)
    if not title:
        raise CorrelationError("The rule has no title")
    sev = str(raw.get("severity") or "medium").strip().lower()
    if sev not in SEVERITIES:
        raise CorrelationError("Severity: low, medium or high")
    order = str(raw.get("order") or "sequence").strip().lower()
    if order not in ORDERS:
        raise CorrelationError("Order: sequence or any")
    tags = raw.get("tags") if isinstance(raw.get("tags"), list) else []
    out = {"title": title, "description": str(raw.get("description") or "").strip()[:2000], "severity": sev,
           "by": _field(raw.get("by"), "Entity field"), "window": minutes(raw.get("window") or 60, "Time window"),
           "order": order, "tags": list(dict.fromkeys(_text(t, 60).lower() for t in tags if str(t).strip()))[:20],
           "steps": [_step(s, i) for i, s in enumerate(steps, 1)]}
    st = out["steps"]
    if all(s["absent"] for s in st):
        raise CorrelationError("At least one step must be events that do happen")
    if order == "sequence":
        if st[0]["absent"]:
            raise CorrelationError("The first step cannot be an absent one")
        if sum(1 for a, b in zip(st, st[1:]) if a["absent"] and b["absent"]):
            raise CorrelationError("Two absent steps in a row: join them into one with OR")
        if st[-1]["absent"] and not st[-1]["within"]:
            raise CorrelationError("The last step is an absent one: it needs a time to wait (within)")
        for s in st[1:-1]:
            if s["absent"]:
                s["within"] = None      # between two steps the next one ends the wait
        st[0]["within"] = None
    else:
        for s in st:
            s["within"] = None
    return out


def from_yaml(text: str) -> dict:
    """{**rule, "mode": ...} of a YAML document."""
    if len(text.encode("utf-8", "replace")) > MAX_RULE_BYTES:
        raise CorrelationError(f"Rule is larger than {MAX_RULE_BYTES // 1024} KiB")
    try:
        refuse_aliases(text)
        docs = [d for d in yaml.load_all(text, Loader=YAML_LOADER) if d is not None]  # nosec B506 - a safe loader
    except SigmaError as e:
        raise CorrelationError(str(e).replace("a Sigma rule", "a rule"))
    except yaml.YAMLError as e:
        raise CorrelationError(f"Not valid YAML: {str(e).splitlines()[0][:200]}")
    if len(docs) != 1:
        raise CorrelationError("Give one rule at a time")
    out = normalize(docs[0])
    out["mode"] = "active" if str(docs[0].get("mode") or "").lower() == "active" else "observe"
    return out


def to_yaml(rule: dict, mode: str = "") -> str:
    doc: dict = {"title": rule["title"]}
    if rule.get("description"):
        doc["description"] = rule["description"]
    doc["severity"] = rule["severity"]
    if mode:
        doc["mode"] = mode
    doc.update(by=rule["by"], window=f"{rule['window']}m", order=rule["order"])
    if rule.get("tags"):
        doc["tags"] = list(rule["tags"])
    doc["steps"] = []
    for s in rule["steps"]:
        d: dict = {"name": s["name"], "query": s["query"]}
        if s.get("by"):
            d["by"] = s["by"]
        if s["absent"]:
            d["absent"] = True
        if s["count"] != 1:
            d["count"] = s["count"]
        if s["distinct"]:
            d["distinct"] = dict(s["distinct"])
        if s["within"]:
            d["within"] = f"{s['within']}m"
        doc["steps"].append(d)
    return yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, width=100)


def rule_fields(rule: dict) -> list[str]:
    """The entity and counted fields a rule needs (queries not read)."""
    out = [rule["by"]]
    for s in rule["steps"]:
        out += [s["by"]] if s["by"] else []
        out += [s["distinct"]["field"]] if s["distinct"] else []
    return list(dict.fromkeys(out))


# --- matching -------------------------------------------------------------------

def entity_of(value, field: str) -> str:
    """How an entity is compared across steps: an account by its account part, an address in canonical
    form, anything else in lower case. '' = not an entity."""
    v = str(value if value is not None else "").strip()
    if v in ("", "-", "--", EMPTY):
        return ""
    try:
        ip = ipaddress.ip_address(v)
    except ValueError:
        ip = None
    if ip is not None:
        return str(getattr(ip, "ipv4_mapped", None) or ip)
    return (parts(v)[0] if is_identity_field(field) else v.lower()) or v.lower()


@dataclass
class Event:
    t: int                   # epoch milliseconds
    id: str = ""
    value: str = ""          # of the step's `distinct` field


@dataclass
class Completion:
    at: int                  # when the rule was complete
    start: int               # its first event
    used: int                # events up to here belong to this completion
    steps: list = dfield(default_factory=list)   # [{"i", "t", "from", "n"}]


def _starts(step: dict, ev: list[Event]) -> list[int]:
    """s(j) per event j: the index of the latest first event for which s..j is enough; -1 = never."""
    need, dist = step["count"], step["distinct"]
    out, s, seen = [], 0, {}
    for j, e in enumerate(ev):
        if not dist:
            out.append(j - need + 1 if j + 1 >= need else -1)
            continue
        if e.value:
            seen[e.value] = seen.get(e.value, 0) + 1
        # drop from the left while what remains is still enough
        while s < j:
            v = ev[s].value
            if j - s < need or (v and seen[v] == 1 and len(seen) <= dist["count"]):
                break
            if v:
                seen[v] -= 1
                if not seen[v]:
                    del seen[v]
            s += 1
        out.append(s if len(seen) >= dist["count"] and j - s + 1 >= need else -1)
    return out


def _count_between(times: list[int], a: int, b: int) -> int:
    """Events with a <= t <= b."""
    return max(0, bisect.bisect_right(times, b) - bisect.bisect_left(times, a))


def _first_sequence(rule: dict, evs: list[list[Event]], now: int) -> Completion | None:
    win = rule["window"] * 60000
    prev: list[tuple] | None = None        # (time, start, last id, path) ascending in time
    veto = None                             # an absent step waiting for the next one
    for i, step in enumerate(rule["steps"]):
        if step["absent"]:
            veto = (step, [e.t for e in evs[i]])
            continue
        ev, done = evs[i], []
        starts = _starts(step, ev)
        times = [p[0] for p in prev] if prev is not None else []
        for j, s in enumerate(starts):
            if s < 0:
                continue
            t, first = ev[j].t, ev[s].t
            if prev is None:
                if t - first <= win:
                    done.append((t, first, ev[j].id, [{"i": i, "from": first, "t": t, "n": j - s + 1}]))
                continue
            k = bisect.bisect_right(times, first) - 1
            # one event is not two steps
            while k >= 0 and prev[k][2] and prev[k][2] in (ev[s].id, ev[j].id):
                k -= 1
            if k < 0:
                continue
            p = prev[k]
            if t - p[1] > win or (step["within"] and t - p[0] > step["within"] * 60000):
                continue
            if veto and _count_between(veto[1], p[0], t) >= veto[0]["count"]:
                continue
            done.append((t, p[1], ev[j].id, p[3] + [{"i": i, "from": first, "t": t, "n": j - s + 1}]))
        if not done:
            return None
        prev, veto = done, None
    if not prev:
        return None
    if not veto:
        t, start, _, path = prev[0]
        return Completion(at=t, start=start, used=t, steps=path)
    wait = veto[0]["within"] * 60000
    for t, start, _, path in prev:
        if t + wait > now:
            return None                     # still waiting: a later run decides
        if _count_between(veto[1], t, t + wait) < veto[0]["count"]:
            return Completion(at=t + wait, start=start, used=t, steps=path)
    return None


def _first_any(rule: dict, evs: list[list[Event]]) -> Completion | None:
    win = rule["window"] * 60000
    pos = [i for i, s in enumerate(rule["steps"]) if not s["absent"]]
    neg = [(s["count"], [e.t for e in evs[i]]) for i, s in enumerate(rule["steps"]) if s["absent"]]
    ready: dict[int, tuple] = {}
    marks = []
    for i in pos:
        for j, s in enumerate(_starts(rule["steps"][i], evs[i])):
            if s >= 0:
                marks.append((evs[i][j].t, i, evs[i][s].t, j - s + 1))
    for t, i, first, n in sorted(marks):
        ready[i] = (first, t, n)
        if len(ready) < len(pos):
            continue
        start = min(r[0] for r in ready.values())
        if t - start > win or any(_count_between(ts, t - win, t) >= c for c, ts in neg):
            continue
        return Completion(at=t, start=start, used=t,
                          steps=[{"i": k, "from": ready[k][0], "t": ready[k][1], "n": ready[k][2]}
                                 for k in sorted(ready, key=lambda x: ready[x][1])])
    return None


def match(rule: dict, evs: list[list[Event]], now: int, used_until: int | None = None,
          limit: int = 50) -> list[Completion]:
    """Every completion of the rule in one entity's events (one ascending list per step)."""
    out: list[Completion] = []
    times = [[e.t for e in ev] for ev in evs]
    cur = used_until
    while len(out) < limit:
        # an absent step's events are never "used": they veto whatever comes after them
        left = [ev if cur is None or rule["steps"][i]["absent"] else ev[bisect.bisect_right(times[i], cur):]
                for i, ev in enumerate(evs)]
        c = _first_sequence(rule, left, now) if rule["order"] == "sequence" else _first_any(rule, left)
        if c is None:
            break
        out.append(c)
        cur = c.used
    return out


# --- evaluation -----------------------------------------------------------------

def ms(dt: datetime) -> int:
    return int((dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).timestamp() * 1000)


def from_ms(v: int) -> datetime:
    return datetime.fromtimestamp(v / 1000, tz=timezone.utc)


def lookback_minutes(rule: dict) -> int:
    """How far before a completion its events can lie."""
    last = rule["steps"][-1]
    return rule["window"] + (last["within"] if rule["order"] == "sequence" and last["absent"] else 0)


class Budget:
    def __init__(self, limit: int):
        self.limit, self.used = limit, 0

    def take(self) -> None:
        if self.used >= self.limit:
            raise BudgetReached()
        self.used += 1


@dataclass
class Hit:
    entity: str              # as the events spell it (the most frequent spelling)
    key: str                 # normalised
    completions: list[Completion]
    raws: list = dfield(default_factory=list)            # spellings per step


@dataclass
class Evaluation:
    hits: list[Hit] = dfield(default_factory=list)
    notes: list[str] = dfield(default_factory=list)      # what was cut short
    reached: dict = dfield(default_factory=dict)         # step index -> entities with enough events


def step_field(rule: dict, step: dict) -> str:
    return step["by"] or rule["by"]


async def evaluate(rule: dict, fetch, fetch_events, since: datetime, until: datetime, *, exclude: str = "",
                   used: dict[str, int] | None = None, budget: Budget | None = None,
                   max_candidates: int = MAX_CANDIDATES, all_steps: bool = False) -> Evaluation:
    """Completions between `since` and `until`. `used` = {entity key: events up to here are spent}.
    `all_steps`: count every step even when one has nobody (the test button shows where a rule stops)."""
    budget = budget or Budget(10**9)
    out = Evaluation()
    t0 = since - timedelta(minutes=lookback_minutes(rule))
    steps = rule["steps"]
    # the step that asks for most is the one nobody is likeliest to have
    need = sorted((i for i, s in enumerate(steps) if not s["absent"]),
                  key=lambda i: -(steps[i]["count"] + 10 * (steps[i]["distinct"] or {"count": 0})["count"]))
    seen: list[dict[str, dict[str, int]] | None] = [None] * len(steps)    # step -> key -> {spelling: count}
    left: set[str] | None = None
    for i in need:
        s, fld = steps[i], step_field(rule, steps[i])
        metrics: tuple = (("count", None),)
        if s["distinct"]:
            metrics += (("card", s["distinct"]["field"]),)
        budget.take()
        rows = await fetch(build_query(s["query"], exclude), fld, metrics, t0, until, GROUP_LIMIT)
        if len(rows) >= GROUP_LIMIT:
            out.notes.append(f"{s['name']}: more than {GROUP_LIMIT} entities, the ones with fewest events were not read")
        by_key: dict[str, dict[str, int]] = {}
        for r in rows:
            k = entity_of(r.get("entity"), fld)
            if k:
                by_key.setdefault(k, {})[str(r["entity"])] = int(r.get("count") or 0)
        enough = {k for k, sp in by_key.items() if sum(sp.values()) >= s["count"]}
        if s["distinct"]:
            card: dict[str, int] = {}
            for r in rows:
                k = entity_of(r.get("entity"), fld)
                if k:
                    card[k] = card.get(k, 0) + int(r.get(f"card:{s['distinct']['field']}") or 0)
            # `card` is an estimate in OpenSearch: leave room before ruling an entity out
            enough = {k for k in enough if card.get(k, 0) >= s["distinct"]["count"] * 0.9}
        seen[i] = by_key
        out.reached[i] = len(enough)
        left = enough if left is None else left & enough
        if not left and not all_steps:
            return out
    if not left:
        return out
    first = steps[need[0]]
    ranked = sorted(left, key=lambda k: (-sum((seen[need[0]] or {}).get(k, {}).values()), k))
    if len(ranked) > max_candidates:
        out.notes.append(f"{len(ranked)} entities could match, the {max_candidates} with most events of "
                         f"\"{first['name']}\" were read")
        ranked = ranked[:max_candidates]
    lo, hi = ms(since), ms(until)
    for key in ranked:
        evs: list[list[Event]] = []
        spell: dict[str, int] = {}
        raws_of: list[list[str]] = []
        known_from = 0
        for i, s in enumerate(steps):
            fld = step_field(rule, s)
            known = (seen[i] or {}).get(key) if seen[i] is not None else None
            if known is None:               # an absent step: any spelling seen in the others
                known = {v: n for m in seen if m for v, n in m.get(key, {}).items()}
            for v, n in known.items():
                spell[v] = spell.get(v, 0) + n
            raws = [v for v, _ in sorted(known.items(), key=lambda x: -x[1])[:MAX_RAW]]
            q = f"{build_query(s['query'], exclude)} AND {fld}:({' OR '.join(lucene_quote(v) for v in raws)})"
            raws_of.append(raws)
            dfld = s["distinct"]["field"] if s["distinct"] else ""
            budget.take()
            rows, cut = await fetch_events(q, dfld, t0, until, MAX_EVENTS)
            if cut:
                out.notes.append(f"{s['name']}: the newest {MAX_EVENTS} events of an entity were read")
                if s["absent"] and rows:
                    # nothing is known before the oldest one read: "no such event" cannot be said there
                    known_from = max(known_from, rows[0].t + (rule["window"] * 60000 if rule["order"] == "any" else 0))
            evs.append(rows)
        if known_from:
            evs = [ev if steps[i]["absent"] else [e for e in ev if e.t >= known_from] for i, ev in enumerate(evs)]
        # up to MAX_EVENTS per step: off the event loop, the web pages run on it too
        found = await asyncio.to_thread(match, rule, evs, hi, (used or {}).get(key))
        found = [c for c in found if lo < c.at <= hi]
        if found:
            out.hits.append(Hit(entity=max(spell, key=lambda v: (spell[v], v)), key=key, completions=found,
                                raws=raws_of))
    return out


def events_query(rule: dict, hit: Hit, exclude: str = "") -> str:
    """A Graylog search that shows the events of every step for this entity."""
    parts = []
    for i, s in enumerate(rule["steps"]):
        if not s["absent"]:
            vals = " OR ".join(lucene_quote(v) for v in (hit.raws[i][:5] if i < len(hit.raws) else [hit.entity]))
            parts.append(f"(({s['query']}) AND {step_field(rule, s)}:({vals}))")
    return build_query(" OR ".join(parts), exclude)


def metrics_of(rule: dict, hit: Hit) -> dict:
    """What the incident keeps: the last completion, step by step."""
    c = hit.completions[-1]
    iso = lambda v: from_ms(v).strftime("%Y-%m-%dT%H:%M:%SZ")      # noqa: E731
    steps = [{"name": rule["steps"][s["i"]]["name"], "count": s["n"], "from": iso(s["from"]), "at": iso(s["t"])}
             for s in c.steps]
    if rule["steps"][-1]["absent"] and rule["order"] == "sequence":
        steps.append({"name": rule["steps"][-1]["name"], "count": 0, "from": iso(c.used), "at": iso(c.at),
                      "absent": True})
    return {"count": sum(s["n"] for x in hit.completions for s in x.steps), "corr_title": rule["title"],
            "corr_tags": rule["tags"], "corr_window": lookback_minutes(rule),
            "corr_times": len(hit.completions), "corr_steps": steps, "corr_from": iso(min(x.start for x in hit.completions)), "corr_to": iso(c.at)}
