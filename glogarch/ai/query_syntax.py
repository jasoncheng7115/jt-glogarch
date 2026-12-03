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
- A query must not start a term with * or ? (Graylog refuses it): no source:*mail, no *error*.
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
                "e.g. source:web* or user_name:admin*, or find the values with top_values first.")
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
