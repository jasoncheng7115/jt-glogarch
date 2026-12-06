# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Graylog query syntax for the AI: the rules it is told, and the mistakes
refused before a query reaches Graylog.

The model wrote queries such as `source:/.*mail.*/i`; the system prompt teaches it
Graylog's syntax precisely, including what Graylog Open does not support that
Enterprise does.

Everything here was MEASURED on Graylog Open 7.2.2 + OpenSearch 2.19 with 3.9M
real messages from .36's archives (2026-11-24), through the same REST search
the tools use. Where Graylog's own documentation says otherwise, the
measurement wins and the difference is noted:
  * docs: "Use regex with case-insensitive flag" -> `source:/mail.*/i` returned
    599,559 = `source:/mail.*/ OR i` (582,711 + the word "i"): the flag is read
    as another search term, the count is silently wrong.
  * docs: lowercase operators "cause this error" -> that is the search page's
    validator; the REST search runs them as words:
    `source:mg1 and source:mail2` = 151,622 (the right answer is 0).
  * docs: "case-sensitive by default" -> only for keyword fields
    (user_name:root 21,218, user_name:ROOT 0); `message` (standard analyzer)
    and `source` (Graylog's analyzer_keyword: whole value, lower-cased) match
    any case.
  * a space inside `field:( )` means OR on `message` (71,278 = OR) but makes
    ONE token on `source` / keyword fields (`source:(mail mg1)` = 0).
  * `a OR NOT b` is read as `a AND NOT b` (17,038 = root AND NOT mail).
  * `$name$` (Enterprise search parameters) on Open: searched as text, 0 hits,
    no error.
  * an unquoted CIDR is a parse error (HTTP 500); quoted on a keyword field it
    matches nothing; addresses here are keyword fields.
  * leading wildcard: HTTP 500 (allow_leading_wildcard_searches is off).
  * where Graylog's syntax page (7.2) differs from what log4 does (2026-12-02, 24 h): it says searches are
    case-sensitive, but message:failed / Failed / FAILED = 124,492 / 124,494 / 124,495 and source:mail = MAIL;
    it says regex does not work on analysed fields, but message:/fail.*/ 126,156 = message:fail* 126,159 (per word)
    and source:/mail/ 1,580,974 (whole value); its case-insensitive regex flag and *error* are refused here
    (flag read as a word, leading wildcard off). Fuzzy: message:faild~ 124,509; source:mail~ 1,768,373 against
    source:mail 1,580,858 (other hosts); username:jason@jason.tool~ 63,426. Proximity message:"password failed"~3
    1,366, the phrase 0, (failed AND password) 1,366.
  * ranges (log4 2026-12-02, 24 h): http_status [400 TO 499] 5,711, [400 TO 500} / {399 TO 500} / >=400 AND <500 /
    (>=400 AND <500) 5,712, http_status:4* 0; timestamp:["2026-12-01 23:42:41.000" TO "2026-12-02 00:12:41.000"]
    231,092 (UTC, a space) and with a T 0; timestamp:[now-1h TO now-30m] 230,773; + / - = AND / NOT (same counts).
  * a regex is anchored to the WHOLE value; ^ and $ are not anchors (log4 2026-12-02, keyword field
    holding jason@jason.tools: /jason.*/ 63,386, /^jason.*/ 0, /jason/ 0). Graylog warns that a regex can
    load the cluster, so the exact value and a prefix wildcard (jason* = the same 63,386) come first;
    timed on log4 over 7 days the three took the same ~2 s (the aggregation dominates).
"""
from __future__ import annotations

import re

# What the model is told (English: the system prompt is English, answers follow
# the page language). Kept short: the model may be a small quantised one.
GUIDE = """Graylog query rules (Graylog Open; measured, follow them exactly):
- AND, OR, NOT must be UPPER CASE. Lower-case and/or/not are searched as words and silently change the count.
- Inside field:( ) always write the operator: user_name:(root OR admin). A space there is NOT OR on most fields (it returned 0).
- "a OR NOT b" is read as "a AND NOT b"; write a OR (*:* AND NOT b).
- Keyword fields (user_name, event_outcome, source_ip, alert_signature, most fields) are case-sensitive and match the whole value: user_name:root, not ROOT; prefix with field:roo*; one character with ?.
- message and full_message match words in any case; quote a phrase: message:"session opened". Regex on message matches single words only.
- source (the sending host) matches the WHOLE host name in any case, never part of it: source:mail matches "mail" but not "mail.example.com"; use source:mail* for both. When unsure of host names, run top_values on source first.
- A query must not start a term with * or ? (Graylog refuses it): no source:*mail, no *error*. To find a part inside a keyword value use a regex on the whole value: source:/.*mail.*/ (the tools turn source:*mail* into that themselves). On full text (message) a word prefix is enough: message:mail*.
- Regex is /pattern/ on one field and takes no flags: /x/i searches /x/ OR the word i. For case use [Mm]ail. A regex must match the WHOLE value and ^ $ are not anchors: user_name:/jason.*/ finds jason@corp, /^jason.*/ and /jason/ find nothing. Graylog warns a regex can load the cluster: try the exact value, then a prefix wildcard (user_name:jason*), and use a regex only when those cannot express it (other case, a word in the middle). Wildcards and regex work only on text fields; on number and date fields (EventID, http_response_code) use the exact value or a range.
- Number ranges (number fields: http_status, EventID, bytes...): field:[400 TO 499] inclusive, {399 TO 500} exclusive, [400 TO 500} mixed, field:>=400, field:<500, field:(>=400 AND <500). A wildcard or regex on a number field finds nothing (http_status:4* = 0): use a range. Addresses are text, so a range of IPs compares as text and is wrong.
- Date ranges: the search window is the tool's range_from / range_to; use those first. A date range in the query only narrows inside that window. timestamp is UTC written with a space: timestamp:["2026-12-02 01:00:00.000" TO "2026-12-02 01:30:00.000"] (with a T it finds nothing); relative works too: timestamp:[now-1h TO now-30m]. Other date fields: created:[now-1d TO now] or ISO with a T.
- + and - are short forms: +a +b = a AND b; a -b = a AND NOT b; -source:x = NOT source:x.
- Fuzzy ~ (edit distance, ~1 = one character): on message per word (message:faild~ finds failed); on source and keyword fields against the WHOLE value, so it also takes in other hosts and accounts (source:mail~ added mail1, mail2 ...). Never use ~ on hosts, accounts or addresses.
- Words near each other: message:"password failed"~3 finds both words within 3 positions in any order (1,366 where the exact phrase found 0). Without quotes words are OR: failed password = failed OR password.
- A query may hold at most 32,768 clauses: list at most a few hundred values with OR, aggregate instead of listing more.
- Addresses: quote them: source_ip:"203.0.113.9". CIDR (x.x.x.x/nn) works only on fields of type ip; on this kind of site addresses are keyword fields, so for a /24 use source_ip:203.0.113.* instead.
- Field exists: _exists_:user_name ; missing: NOT _exists_:user_name.
- Escape these characters in an unquoted value with a backslash: & | + - ! ( ) { } [ ] ^ " ~ * ? : \\ / (a path: uri:\\/posts\\/45326).
- A value with a hyphen in full text (message, or a bare word): quote it, message:"pve-01". Unquoted or escaped (pve\\-01) it is split into pve OR 01 and finds unrelated messages (32 where the phrase found 1). On keyword fields (source, user_name) source:pve-01 and source:"pve-01" are the same. The tools quote such words themselves and say so.
- Everything: * (never an empty query).
- Graylog Enterprise only, NOT on this Graylog Open: search parameters $name$ (searched as plain text, no hits), search filters, Data Lake / archive search, Illuminate content. jt-glogarch's own archives are searched in its Archives page, not through these tools.
- Investigating (Graylog's own method): start from the category or the alert's terms over a window with a margin before and after; top_values on a field shows the outlier (a spike of POST, one source); add one AND condition at a time; take out the normal part with AND NOT (AND NOT http_response_code:[200 TO 299]); follow a person as actor AND target (target_user_name, source_user_name, user_name together); read the result in time order.
- Before the first query on a field, know its kind: find_fields gives each field's "search" (text / keyword / number); write that form the first time.
- A count of 0 is a real answer only if the query is right: check the field name with list_fields and the values with top_values before saying "none"."""

_QUOTED = re.compile(r'"(?:\\.|[^"\\])*"')
# a regex term: /.../ not preceded by a word character (a path like a/b is not one)
_REGEX = re.compile(r'(?<![\w\\])/(?:\\.|[^/\\])+/([A-Za-z]*)')
_LOWER_OP = re.compile(r'(?:^|[\s(])(and|or|not)(?=[\s(])')
_PARAM = re.compile(r'\$[A-Za-z_][A-Za-z0-9_]*\$')
_LEADING = re.compile(r'(?:^|[\s(:])[*?](?![\s)]|$)')
_CIDR = re.compile(r'(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}\\?/\d{1,2}\b')
_GROUP = re.compile(r'([A-Za-z0-9_.@-]+):\(([^()]*)\)')
_OR_NOT = re.compile(r'\bOR\s+NOT\b')
_EVERYTHING = re.compile(r'\s*(\*|\*:\*)?\s*')
_TS_ISO_T = re.compile(r'(?<![\w.])timestamp\s*:\s*[\[{][^\]}]*\d{4}-\d\d-\d\dT\d')


LEADING_WILDCARD_MSG = "query: Graylog does not allow a term that starts with * or ?"


def query_problem(q: str, allow_leading: bool = False) -> str | None:
    """Why this query would return a wrong count (or fail), or None.

    Only forms MEASURED to go wrong are refused; the message says how to write
    it, so the model can retry. Nothing here rewrites a query: a rewritten
    query would not be the one shown to the user."""
    if not isinstance(q, str) or _EVERYTHING.fullmatch(q):
        return None
    if _PARAM.search(q):
        return ("query: $name$ is a Graylog Enterprise search parameter; Graylog Open searches it as plain text "
                "and finds nothing. Put the value itself in the query.")
    if _TS_ISO_T.search(q):
        return ('query: timestamp takes "YYYY-MM-DD HH:MM:SS.sss" in UTC with a space, not a T (with a T it found '
                'nothing): timestamp:["2026-12-02 01:00:00.000" TO "2026-12-02 01:30:00.000"], or a relative range '
                'timestamp:[now-1h TO now-30m]. Better: set the window with range_from / range_to.')
    bare = _QUOTED.sub('""', q)
    for m in _REGEX.finditer(bare):
        body = m.group(0)[1:m.group(0).rindex("/")]
        if body.startswith("^") or (body.endswith("$") and not body.endswith("\\$")):
            return ("query: a Graylog regex always matches the whole value, and ^ or $ are searched as characters "
                    "(/^jason.*/ found 0 where /jason.*/ found every jason@... value). Drop ^ and $: write "
                    "/jason.*/, or the prefix wildcard jason* first.")
        if m.group(1):
            return (f"query: Graylog regex takes no flags: /…/{m.group(1)} searches the regex OR the word "
                    f"\"{m.group(1)}\". Remove the flag; keyword fields are case-sensitive, so write the case "
                    "as stored or use a class like [Mm]ail.")
    bare = _REGEX.sub("R", bare)
    bare = re.sub(r"(?<![\w])\*:\*", "ALL", bare)        # "everything" is not a leading wildcard
    m = _LOWER_OP.search(bare)
    if m:
        return (f"query: \"{m.group(1)}\" in lower case is searched as a word, not an operator. Write "
                f"{m.group(1).upper()} in upper case (to search the word itself, quote it: \"{m.group(1)}\").")
    if _LEADING.search(bare) and not allow_leading:       # allow_leading: this Graylog's validation said OK
        return (LEADING_WILDCARD_MSG + "; search a prefix instead, "
                "e.g. source:web* or user_name:admin*, or a regex for a part inside a keyword value "
                "(source:/.*web.*/), or find the values with top_values first.")
    if _CIDR.search(bare):
        return ("query: an unquoted address/prefix like 10.0.0.0/8 is a syntax error. CIDR works only on fields "
                "of type ip; for an address field stored as text use a prefix wildcard such as "
                "source_ip:10.0.0.* (one /24), or list the addresses with OR.")
    for g in _GROUP.finditer(bare):
        inner = g.group(2).strip()
        terms = inner.split()
        if len(terms) > 1 and not any(t in ("AND", "OR", "NOT") for t in terms) and not inner.startswith('"'):
            return (f"query: write the operator inside {g.group(1)}:( ): {g.group(1)}:({' OR '.join(terms)}) "
                    "or with AND. Without it the result depends on the field type (it returned 0 on host "
                    "and account fields).")
    if _OR_NOT.search(bare):
        return ("query: \"a OR NOT b\" is read as \"a AND NOT b\". Write a OR (*:* AND NOT b).")
    return None


# --- query terms the tools correct themselves (measured on Graylog 7.2.3, demo data) ---------------
# * a value with a hyphen on a FULL-TEXT field (message, full_message, any field Graylog does not
#   mark enumerable) or as a bare word is split by the analyzer: message:pve-01 = pve OR 01 found 32
#   messages, message:"pve-01" found 1; escaping (pve\-01) changes nothing (32). On keyword fields
#   (source) every form gives the same 51, so those are left alone.
# * a leading wildcard on a full-text field or a bare word (message:*ixgbe*) is refused by Graylog;
#   full text is matched word by word, so message:ixgbe* finds the same messages (43 = 43).
_SPLIT_WORD = re.compile(r'[A-Za-z0-9_.]+(?:\\?-[A-Za-z0-9_.]+)+')
_SPECIAL_VALUE = re.compile(r'[*?~^]')
_OPS = ("AND", "OR", "NOT", "&&", "||", "TO")


# * timestamp ranges: only "YYYY-MM-DD HH:MM:SS.sss" in quotes works. Unquoted with a space = HTTP 400/500,
#   quoted without the milliseconds or a bare date = 0 found, silently (measured: 28 vs 0).
_TS_END = re.compile(r'^\s*"?(\d{4}-\d\d-\d\d)(?:[ T](\d\d:\d\d)(:\d\d)?(\.\d{1,3})?)?Z?"?\s*$')


def _fix_ts_end(v: str, upper: bool) -> str:
    m = _TS_END.match(v)
    if not m:
        return v
    day, hm, sec, ms = m.groups()
    if not hm:
        hm, sec, ms = ("23:59", ":59", ".999") if upper else ("00:00", ":00", ".000")
    ms = (ms or ".000").ljust(4, "0")
    sec = sec or ":00"
    return f'"{day} {hm}{sec}{ms}"'


def _fix_ts_range(rng: str) -> str:
    """timestamp:[a TO b] written the one way Graylog reads; relative ends (now-1h) are left alone."""
    m = re.fullmatch(r'([\[{])(.*?)\s+TO\s+(.*?)([\]}])', rng, re.S)
    if not m:
        return rng
    lo, hi = _fix_ts_end(m.group(2), False), _fix_ts_end(m.group(3), m.group(4) == "]")
    return f"{m.group(1)}{lo} TO {hi}{m.group(4)}"


def _split_field(tok: str) -> tuple[str | None, str]:
    """`field:value` -> (field, value); a bare term -> (None, term). Escaped colons stay in the value."""
    i = 0
    while i < len(tok):
        if tok[i] == "\\":
            i += 2
            continue
        if tok[i] == ":":
            return tok[:i], tok[i + 1:]
        i += 1
    return None, tok


# * a leading wildcard on a KEYWORD field (source:*web*) has only one form Graylog takes: a regex on the
#   whole value, source:/.*web.*/ (application_name:zimbra* = /.*imbra.*/ = 80, measured). Keyword values
#   are matched whole and as stored in both forms, so the regex finds what the wildcard meant.
_RE_SPECIAL = set('.?+*|{}[]()"\\#@&<>~/^$')


def wildcard_to_regex(v: str) -> str:
    """A wildcard value (backslash escapes allowed) as a Lucene regex body: * -> .*, ? -> ., every
    character the regex syntax reserves escaped (@ & < > ~ # are operators there)."""
    out, i = [], 0
    while i < len(v):
        ch = v[i]
        if ch == "\\" and i + 1 < len(v):
            nxt = v[i + 1]
            out.append("\\" + nxt if nxt in _RE_SPECIAL else nxt)
            i += 2
            continue
        out.append(".*" if ch == "*" else "." if ch == "?" else ("\\" + ch if ch in _RE_SPECIAL else ch))
        i += 1
    return "".join(out)


def fix_terms(q: str, full_text, allow_leading: bool = False, keyword=()) -> tuple[str, dict]:
    """The query with hyphenated full-text words quoted and leading wildcards on full text dropped,
    and {"phrase": [...], "leading": [...]} naming what changed. Quoted text, regex, ranges and keyword
    fields are never touched; anything the lexer does not understand is copied as it is."""
    if not isinstance(q, str) or not q.strip():
        return q, {}
    full_text = set(full_text or ())
    keyword = set(keyword or ()) - full_text
    out, why = [], {"phrase": [], "leading": [], "timestamp": [], "regex": []}
    stack: list[str | None] = []          # field of each open group
    pending: str | None = None            # `field:` waiting for its ( or "..." or [...]
    i, n = 0, len(q)

    def ctx_field():
        return stack[-1] if stack else None

    while i < n:
        c = q[i]
        if c.isspace():
            out.append(c)
            i += 1
            continue
        if c == '"':
            m = _QUOTED.match(q, i)
            end = m.end() if m else n
            out.append(q[i:end])
            i, pending = end, None
            continue
        if c == "/" and (i == 0 or not (q[i - 1].isalnum() or q[i - 1] == "\\")):
            m = _REGEX.match(q, i)
            end = m.end() if m else n
            out.append(q[i:end])
            i, pending = end, None
            continue
        if c in "[{":
            close = "]" if c == "[" else "}"
            j = q.find(close, i)
            j = n if j < 0 else j + 1
            j2 = q.find("]" if close == "}" else "}", i)      # mixed [a TO b}
            if 0 <= j2 < j - 1:
                j = j2 + 1
            rng = q[i:j]
            if pending == "timestamp":
                rng2 = _fix_ts_range(rng)
                if rng2 != rng:
                    why["timestamp"].append(rng)
                    rng = rng2
            out.append(rng)
            i, pending = j, None
            continue
        if c == "(":
            stack.append(pending if pending is not None else ctx_field())
            out.append(c)
            i, pending = i + 1, None
            continue
        if c == ")":
            if stack:
                stack.pop()
            out.append(c)
            i += 1
            continue
        # a term: up to whitespace or a structural character (escapes kept)
        j = i
        while j < n and not q[j].isspace() and q[j] not in '()"[]{}':
            j += 2 if q[j] == "\\" else 1
        j = min(j, n)
        tok = q[i:j]
        i = j
        prefix = ""
        while tok[:1] in ("+", "-", "!") and len(tok) > 1:
            prefix, tok = prefix + tok[0], tok[1:]
        field, val = _split_field(tok)
        if field is not None and val == "":
            pending = field
            out.append(prefix + tok)
            continue
        pending = None
        if tok in _OPS or field == "_exists_":
            out.append(prefix + tok)
            continue
        eff = field if field is not None else ctx_field()
        free = eff is None or eff in full_text
        new = val
        if free and not allow_leading and new[:1] in ("*", "?"):
            stripped = new.lstrip("*?")
            if stripped and not _SPECIAL_VALUE.fullmatch(stripped):
                new = stripped if stripped.endswith(("*", "?")) else stripped + "*"
                why["leading"].append(val)
        if (not free and eff in keyword and not allow_leading and new[:1] in ("*", "?")
                and new.strip("*?") and "~" not in new and "^" not in new):
            new = "/" + wildcard_to_regex(new) + "/"
            why["regex"].append(f"{eff}:{val}")
        if free and not _SPECIAL_VALUE.search(new) and _SPLIT_WORD.fullmatch(new):
            new = '"' + new.replace("\\-", "-") + '"'
            why["phrase"].append(val)
        out.append(prefix + (f"{field}:" if field is not None else "") + new)
    return "".join(out), {k: v for k, v in why.items() if v}
