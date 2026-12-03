# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""One name -> every name of that person the directory knows, and a query on one of them expanded
to all of them. The expansion is OR'ed onto the clause the query already had (nothing it asked for
is dropped); a NOT clause is expanded the same way, so excluding a person excludes all their names."""
from __future__ import annotations

import re

from glogarch.identity import names as N

MAX_ADDED = 30
MAX_QUERY = 6000


def resolve(d: dict | None, term: str, ov: dict | None = None, domain: str = "") -> list[dict]:
    """[{field, value, count, role, via}] for `term`, most used first; [] for an unknown or short term.
    Values with an e-mail domain keep only `domain` (or, when none is given, the domain this name is
    most often seen with): jason@other.example is someone else."""
    t = str(term or "").strip().lower()
    ov = ov or {}
    found = _resolve(d, t, ov)
    # a saved person: every alias of them counts (Security -> Identities -> People)
    for p in person_of(t, ov):
        for a in p.get("aliases") or []:
            at = N.parts(a)[0]
            if at and at != t:
                have = {(x["field"], x["value"]) for x in found}
                found += [x for x in _resolve(d, at, ov) if (x["field"], x["value"]) not in have]
    rej = {(str(a).lower(), str(b).lower()) for a, b in (ov.get("rejected") or []) if a and b}
    if rej:
        found = [x for x in found if (t, str(x["value"]).lower()) not in rej]
    doms: dict[str, int] = {}
    for x in found:
        md = N.mail_domain(x["value"])
        if md:
            doms[md] = doms.get(md, 0) + x["count"]
    home = (domain or "").lower() or (max(doms, key=doms.get) if doms else "")
    return [x for x in found if not N.mail_domain(x["value"]) or N.mail_domain(x["value"]) == home]


def person_of(term: str, ov: dict | None) -> list[dict]:
    """The saved people one of whose aliases is this name."""
    t = str(term or "").strip().lower()
    out = []
    for p in (ov or {}).get("people") or []:
        names = [N.parts(a)[0] for a in p.get("aliases") or []] + [str(p.get("label") or "").strip().lower()]
        if t and t in names:
            out.append(p)
    return out


_SYSTEM_WORDS = {"nt", "authority", "system", "service", "services", "network", "local", "anonymous", "logon",
                 "window", "manager", "dwm", "umfd", "font", "driver", "host", "daemon", "admin", "administrator",
                 "root", "guest", "default", "test", "unknown", "none", "null", "noauthor", "enforced"}


def suggestions(d: dict | None, limit: int = 100) -> list[dict]:
    """Display names that look like a login's person ("Jason Cheng" and jason): one word of the name
    is a login seen here, and only one such login. Suggested, never applied without a confirmation."""
    logins: dict[str, int] = {}
    shown: dict[str, int] = {}
    for vals in ((d or {}).get("values") or {}).values():
        for v, n in vals:
            acc = N.parts(v)[0]
            if " " in acc:
                shown[v] = shown.get(v, 0) + int(n or 0)
            elif acc and "+" not in acc:
                logins[acc] = logins.get(acc, 0) + int(n or 0)
    out = []
    for name, n in sorted(shown.items(), key=lambda kv: -kv[1]):
        if "\\" in name or "+" in name or "@" in name:
            continue                       # CORP\\x, NT AUTHORITY\\SYSTEM: an account, not a person's name
        words = [w for w in re.split(r"[\s,]+", name.lower()) if len(w) >= 2]
        if set(words) & _SYSTEM_WORDS:
            continue                       # NETWORK SERVICE, LOCAL SERVICE, ANONYMOUS LOGON ...
        cands = sorted({w for w in words if w in logins})
        if len(cands) == 1:
            out.append({"name": name, "login": cands[0], "count": n})
        if len(out) >= limit:
            break
    return out


def _resolve(d: dict | None, term: str, ov: dict | None = None) -> list[dict]:
    t = str(term or "").strip().lower()
    if not d or len(t) < 2:
        return []
    ov = ov or {}
    off = set(ov.get("disabled_fields") or [])
    roles = {f: e.get("role", "actor") for f, e in (d.get("fields") or {}).items()}
    out: dict[tuple, dict] = {}

    def add(f, v, n, via):
        if f in off:
            return
        k = (f, v)
        if k not in out:
            out[k] = {"field": f, "value": v, "count": int(n or 0), "role": roles.get(f, N.role(f)), "via": via}
    for f, vals in (d.get("values") or {}).items():
        for v, n in vals:
            if N.matches(t, v):
                add(f, v, n, "name")
    for lk in d.get("links") or []:
        via = f"lookup {lk.get('table') or ''}".strip()
        for to_val, from_val, n in lk.get("pairs") or []:
            hit_to = (lk["to"], to_val) in out or N.matches(t, to_val)
            hit_from = (lk["from"], from_val) in out or N.matches(t, from_val)
            if hit_to and not hit_from:
                add(lk["to"], to_val, n, "name")
                add(lk["from"], from_val, n, via)
            elif hit_from and not hit_to:
                add(lk["to"], to_val, n, via)
    return sorted(out.values(), key=lambda x: -x["count"])


def _quote(v: str) -> str:
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _clause_rx(d: dict | None):
    fields = sorted(((d or {}).get("fields") or {}).keys(), key=len, reverse=True)
    if not fields:
        return None
    alt = "|".join(re.escape(f) for f in fields)
    return re.compile(r'(?<![\w.@])(?P<f>' + alt + r')\s*:\s*(?P<v>"(?:[^"\\]|\\.)*"|/(?:[^/\\]|\\.)*/|[^\s()"]+)')


def clause_terms(query: str, d: dict | None) -> list[tuple[str, str]]:
    """[(term, mail domain)] of the identity clauses of a query (regexes and bare wildcards left out)."""
    rx = _clause_rx(d)
    if rx is None or not isinstance(query, str):
        return []
    out = []
    for m in rx.finditer(query):
        v = m.group("v")
        if v.startswith("/") or v.strip("*?") == "":
            continue
        k = (N.term_of(v), N.mail_domain(v.strip('"').replace("\\", "")))
        if k[0] and k not in out:
            out.append(k)
    return out


def with_values(d: dict | None, extra: list[dict]) -> dict:
    """A copy of the directory with more seen names (a live lookup's) merged in."""
    base = dict(d or {})
    vals = {f: list(v) for f, v in (base.get("values") or {}).items()}
    for x in extra:
        lst = vals.setdefault(x["field"], [])
        if not any(v == x["value"] for v, _ in lst):
            lst.append([x["value"], x["count"]])
    base["values"] = vals
    return base


_OR_GAP = re.compile(r"\s+OR\s+")


def _or_runs(query: str, rx) -> dict[int, int]:
    """{clause start: run id} for identity clauses joined only by OR into a list that is the whole query
    or a whole bracket: `(a:x OR b:x OR c:x)`. Such a list matches what any one of them matches, so a
    name added to one clause need not be added to the others (it was added to each: the same three
    fields eight times, and eight identical notes). A list next to AND / NOT is left alone."""
    ms = list(rx.finditer(query))
    runs, cur = [], []
    for m in ms:
        if cur and _OR_GAP.fullmatch(query[cur[-1].end():m.start()]):
            cur.append(m)
            continue
        if cur:
            runs.append(cur)
        cur = [m]
    if cur:
        runs.append(cur)
    out = {}
    for n, r in enumerate(runs):
        if len(r) < 2:
            continue
        left, right = query[:r[0].start()].rstrip(), query[r[-1].end():].lstrip()
        if (left == "" or left.endswith("(")) and (right == "" or right.startswith(")")):
            out.update({m.start(): n for m in r})
    return out


def expand(query: str, d: dict | None, ov: dict | None = None) -> tuple[str, list[dict]]:
    """(query with every identity clause OR'ed with that person's other names, notes)."""
    if not d or not isinstance(query, str) or not query.strip():
        return query, []
    rx = _clause_rx(d)
    if rx is None:
        return query, []
    notes: list[dict] = []
    used = 0
    run_of = _or_runs(query, rx)
    run_added: dict[int, set] = {}
    run_terms: dict[int, list] = {}         # the (field, value) pairs a list already has
    for m in rx.finditer(query):
        if m.start() in run_of:
            run_terms.setdefault(run_of[m.start()], []).append((m.group("f"), m.group("v").strip('"').replace("\\\\", "\\")))

    def repl(m):
        nonlocal used
        f, v = m.group("f"), m.group("v")
        if v.startswith("/") or v.strip("*?") == "":
            return m.group(0)
        term = N.term_of(v)
        run = run_of.get(m.start())
        seen = run_added.setdefault(run, set(run_terms.get(run, ()))) if run is not None else set()
        extra = []
        for i in resolve(d, term, ov, domain=N.mail_domain(v.strip('"').replace("\\", ""))):
            clause = f"{i['field']}:{_quote(i['value'])}"
            # already in the query, or already added to another clause of the same OR list
            if (i["field"] == f and v.strip('"') == i["value"]) or clause in query or (i["field"], i["value"]) in seen:
                continue
            extra.append((i, clause))
        extra = extra[:max(0, MAX_ADDED - used)]
        if not extra:
            return m.group(0)
        used += len(extra)
        seen.update((i["field"], i["value"]) for i, _ in extra)
        notes.append({"term": term, "clause": m.group(0)[:200],
                      "added": [{"field": i["field"], "value": i["value"], "role": i["role"], "via": i["via"]}
                                for i, _ in extra]})
        return "(" + " OR ".join([m.group(0)] + [c for _, c in extra]) + ")"
    out = rx.sub(repl, query)
    if len(out) > MAX_QUERY:
        return query, []
    return out, notes


MAX_PREFIX_VALUES = 50          # a prefix matching more distinct values than this is too broad to sort out
MAX_EXCLUDED = 30
_NEGATED = re.compile(r"(?:\bNOT\s+|(?<![\w:])-\s*)\(?\s*$")


def prefix_clauses(query: str, d: dict | None, ov: dict | None = None) -> list[dict]:
    """[{field, value, term, start, end}] for each person-name prefix clause of a query (user_name:jason*):
    a trailing wildcard only, not negated (NOT / -), not a regex, on a known identity field, and the term
    is someone the directory knows (or a saved person)."""
    rx = _clause_rx(d)
    if rx is None or not isinstance(query, str):
        return []
    out = []
    for m in rx.finditer(query):
        v = m.group("v")
        if v.startswith(("/", '"')) or not v.endswith("*") or v[:-1].strip("*?") == "" or "*" in v[:-1] or "?" in v:
            continue
        if _NEGATED.search(query[:m.start()]):
            continue
        term = N.term_of(v)
        if len(term) < 2 or not (resolve(d, term, ov) or person_of(term, ov)):
            continue
        out.append({"field": m.group("f"), "value": v, "term": term, "start": m.start(), "end": m.end()})
    return out


def namesakes(term: str, values: list, d: dict | None, ov: dict | None = None) -> list[str]:
    """Of the values a prefix really matched, the ones that are someone else (the identity rules: a longer
    word such as jason2, another mail domain, a bounce address, a pair marked "not the same"). The person's
    own values and every alias of a saved person stay."""
    ov = ov or {}
    own = resolve(d, term, ov)
    doms = {N.mail_domain(x["value"]) for x in own if N.mail_domain(x["value"])}
    aliases = {str(a).lower() for p in person_of(term, ov) for a in p.get("aliases") or []}
    alias_terms = {N.parts(a)[0] for a in aliases}
    rej = {str(b).lower() for a, b in (ov.get("rejected") or []) if str(a).lower() == term}
    out = []
    for v in values:
        s = str(v)
        low = s.lower()
        if low in aliases:
            continue
        mine = (N.matches(term, s) or any(N.matches(a, s) for a in alias_terms if a)) and low not in rej
        md = N.mail_domain(s)
        if mine and (not md or not doms or md in doms):
            continue
        out.append(s)
    return out


def exclude_namesakes(query: str, clauses: list[dict], found: dict) -> tuple[str, list[dict]]:
    """Each clause rewritten as (field:jason* AND NOT field:("jason2@x" OR ...)) with the others its
    prefix matched (found: {(field, value): [others]}); the wildcard stays, so unseen values still match."""
    notes, out, last = [], [], 0
    for c in sorted(clauses, key=lambda c: c["start"]):
        others = (found.get((c["field"], c["value"])) or [])[:MAX_EXCLUDED]
        if not others:
            continue
        clause = query[c["start"]:c["end"]]
        rep = f"({clause} AND NOT {c['field']}:(" + " OR ".join(_quote(o) for o in others) + "))"
        out.append(query[last:c["start"]] + rep)
        last = c["end"]
        notes.append({"term": c["term"], "clause": clause[:200], "field": c["field"], "excluded": others})
    if not notes:
        return query, []
    q = "".join(out) + query[last:]
    return (q, notes) if len(q) <= MAX_QUERY else (query, [])


_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@+\\-]{1,80}")


def names_in(text: str, d: dict | None, ov: dict | None = None, limit: int = 5) -> list[dict]:
    """The people a question names, as the directory knows them: [{term, identities}] (no Graylog call)."""
    if not d or not text:
        return []
    out, seen = [], set()
    for w in _WORD.findall(text):
        t = N.parts(w)[0]
        if len(t) < 3 or t in seen or t.isdigit():
            continue
        seen.add(t)
        ids = resolve(d, t, ov)
        if ids:
            out.append({"term": t, "identities": ids[:15]})
        if len(out) >= limit:
            break
    return out
