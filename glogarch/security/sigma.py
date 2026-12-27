# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Sigma rules -> Graylog (Lucene) queries (added 1.27).

A deliberately small, honest subset of the Sigma specification: what does not
convert is REFUSED with the reason, never approximated silently, because a rule
that quietly matches nothing looks exactly like a quiet network.

Supported
  * detection: named selections, each a map (AND of its fields), a list of maps
    (OR), or a list of keywords (searched in `message`);
  * values: a scalar or a list (OR; AND with `|all`), null = field absent;
  * modifiers: contains, startswith, endswith, all, exists, cased, gt, gte, lt, lte, windash, cidr,
    base64, base64offset (after wide / utf16le / utf16be), re (with i, s; see sigma_regex.py);
  * `'|all': [...]`: keywords that must all be there;
  * condition: and / or / not / parentheses, `1 of x*`, `any of x*`, `all of x*`,
    `1 of them`, `all of them`;
  * a per-site field map (Sigma field -> Graylog field).
Refused: aggregations (`| count() ...`), `near`, utf16 (with a byte order mark), expand, fieldref,
keywords with inner wildcards, empty values, and the PCRE syntax sigma_regex.py lists.

Graylog refuses a LEADING wildcard by default, so `contains`, `endswith` and a
value starting with `*` become a regular expression (`field:/.*x.*/`) on the
field, which Lucene evaluates against the indexed term: right for keyword
fields (GIM fields are keywords), NOT for the analyzed `message` field, where
values (and keywords) are searched as phrases instead, and a regex is refused. Matching on keyword fields is
case-sensitive (Sigma's default is case-insensitive): the page says so.
"""
from __future__ import annotations

import base64
import fnmatch
import ipaddress
import re

import yaml

from glogarch.security.sigma_regex import TOO_LARGE, RegexError, check_size, to_lucene

MAX_RULE_BYTES = 64 * 1024
# libyaml's loader when present (PyYAML wheels ship it): the same safe subset, ~10x
# faster, which matters for a library of thousands of rules (added 1.33)
YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
# Analyzed (tokenized) text in Graylog: searched as phrases, never by regex.
# GELF's short_message is stored as `message` (measured on 7.2.2: a query on
# short_message matched nothing).
TEXT_FIELDS = {"message", "full_message"}
_GELF_FIELDS = {"short_message": "message"}
# raised when the same rule gives another query than before: stored rules are converted again once
# (sigma_library.reconvert_after_upgrade)
CONVERTER = "3"
LEVELS = {"informational": "low", "low": "low", "medium": "medium", "high": "high", "critical": "high"}
_FIELD = re.compile(r"^[A-Za-z0-9_@][A-Za-z0-9_.@-]{0,99}$")   # never a leading '-' (a negation)
_MODIFIERS = {"contains", "startswith", "endswith", "all", "re", "i", "s", "exists", "cased", "gt", "gte", "lt",
              "lte", "windash", "cidr", "base64", "base64offset", "wide", "utf16le", "utf16be"}
_LUCENE_SPECIAL = set('+-&|!(){}[]^"~:\\/ *?<>=')   # *? here are LITERAL ones (escaped in Sigma)
_REGEX_SPECIAL = set('.?+*|{}[]()"\\#@&<>~/')


WIDER = ("{}: the expression is too large for OpenSearch, so its gaps are searched without a length "
         "limit; the query can match more than the rule")


class SigmaError(ValueError):
    pass


def neg(q: str) -> str:
    """A negation that also holds inside an OR: Lucene reads `a OR NOT b` as
    `a AND NOT b` (a pure negative clause adds nothing to an OR), so every NOT is
    written as `(*:* AND NOT x)` (found by review 2026-11-20, verified on 7.2.2)."""
    return f"(*:* AND NOT {q})"


def refuse_aliases(text: str) -> None:
    """YAML anchors and aliases are refused: a few nested aliases expand into a
    billion strings the moment a value is turned into text (measured: six levels
    in 368 bytes already took 0.3 s, each level multiplies by ten). Sigma rules do
    not use them. Read as a stream of parser events, so nothing is expanded."""
    try:
        for ev in yaml.parse(text, Loader=YAML_LOADER):  # nosec B506 - events only, nothing constructed
            if isinstance(ev, yaml.AliasEvent) or getattr(ev, "anchor", None):
                raise SigmaError("YAML anchors and aliases (& and *) are not supported in a Sigma rule")
    except yaml.YAMLError as e:
        raise SigmaError(f"Not valid YAML: {str(e).splitlines()[0][:200]}")


def parse_rule(text: str) -> dict:
    if len(text.encode("utf-8", "replace")) > MAX_RULE_BYTES:
        raise SigmaError(f"Rule is larger than {MAX_RULE_BYTES // 1024} KiB")
    refuse_aliases(text)
    try:
        docs = [d for d in yaml.load_all(text, Loader=YAML_LOADER) if d is not None]  # nosec B506 - a safe loader
    except yaml.YAMLError as e:
        raise SigmaError(f"Not valid YAML: {str(e).splitlines()[0][:200]}")
    if len(docs) != 1:
        raise SigmaError("Give one Sigma rule at a time")
    return rule_from_doc(docs[0])


def rule_from_doc(r) -> dict:
    """A loaded YAML document -> the parsed rule (what parse_rule returns)."""
    if not isinstance(r, dict) or not isinstance(r.get("detection"), dict):
        raise SigmaError("Not a Sigma rule: no detection section")
    if not str(r.get("title") or "").strip():
        raise SigmaError("The rule has no title")
    det = r["detection"]
    if "condition" not in det:
        raise SigmaError("The detection section has no condition")
    tags = r.get("tags") if isinstance(r.get("tags"), list) else []
    tags = [str(t).lower() for t in tags if isinstance(t, (str, int))]
    level = str(r.get("level") or "medium").lower()
    return {"sigma_id": str(r.get("id") or "")[:64], "title": str(r["title"]).strip()[:200],
            "level": level if level in LEVELS else "medium", "status": str(r.get("status") or "")[:30],
            "description": str(r.get("description") or "")[:2000], "tags": tags[:50],
            "logsource": r.get("logsource") if isinstance(r.get("logsource"), dict) else {},
            "detection": det}


def attack_ids(tags: list[str]) -> list[str]:
    """`attack.t1110.003` -> T1110.003 (technique tags only)."""
    out = []
    for t in tags:
        m = re.fullmatch(r"attack\.(t\d{4}(?:\.\d{3})?)", t.strip().lower())
        if m and m.group(1).upper() not in out:
            out.append(m.group(1).upper())
    return out


# --- values ---------------------------------------------------------------------

def _glob_parts(value: str) -> list[tuple[str, str]]:
    """Sigma value -> [(kind, text)], kind 'lit' | 'star' | 'one'. `\\*` is a literal *."""
    out, buf, i = [], "", 0
    while i < len(value):
        c = value[i]
        if c == "\\" and i + 1 < len(value) and value[i + 1] in "*?\\":
            buf += value[i + 1]
            i += 2
            continue
        if c in "*?":
            if buf:
                out.append(("lit", buf))
                buf = ""
            out.append(("star" if c == "*" else "one", c))
        else:
            buf += c
        i += 1
    if buf:
        out.append(("lit", buf))
    return out


def _regex_lit(s: str) -> str:
    return "".join("\\" + c if c in _REGEX_SPECIAL else c for c in s)


def _lucene_lit(s: str) -> str:
    return "".join("\\" + c if c in _LUCENE_SPECIAL else c for c in s)


def _phrase(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _glob_to_query(field: str, parts: list[tuple[str, str]]) -> str:
    if not any(k != "lit" for k, _ in parts):
        return f"{field}:{_phrase(''.join(t for _, t in parts))}"
    rx = "".join(_regex_lit(t) if k == "lit" else {"star": ".*", "one": ".", "dash": _DASHES}[k]
                 for k, t in parts)
    as_regex = parts[0][0] != "lit" or any(k == "dash" for k, _ in parts)
    # plain text between `*` costs at most the square of its length, so only the rest is measured
    if any(k in ("one", "dash") for k, _ in parts) or len(rx) > 300:
        try:
            check_size(rx)
        except RegexError as e:
            raise SigmaError(f"{field}: the expression is too large for OpenSearch, which would then find nothing") from e
    if as_regex:      # a leading wildcard: Graylog refuses it as a wildcard query
        return f"{field}:/{rx}/"
    return f"{field}:" + "".join(_lucene_lit(t) if k == "lit" else t for k, t in parts)


def _lucene_regex(rx: str, field: str, icase: bool = False, wide: list | None = None) -> str:
    got: list[str] = []
    try:
        out = to_lucene(rx, icase, None if wide is None else got)
        if got and field not in wide:
            wide.append(field)
        return out
    except RegexError as e:
        raise SigmaError(f"{field}|re: {e}")


# `windash` (Sigma specification): the command-line dash or slash in front of an option is written
# with any of these. pySigma's rule: a - or / with no word character before it and one after it.
_DASHES = "[\\-\\/\u2013\u2014\u2015]"
_WINDASH = re.compile(r"\B[-/]\b")


def _dash_parts(parts: list[tuple[str, str]]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for kind, text in parts:
        if kind != "lit":
            out.append((kind, text))
            continue
        pos = 0
        for m in _WINDASH.finditer(text):
            if m.start() > pos:
                out.append(("lit", text[pos:m.start()]))
            out.append(("dash", text[m.start()]))
            pos = m.end()
        if pos < len(text):
            out.append(("lit", text[pos:]))
    return out


def _octets(lo: int, hi: int) -> str:
    return "[0-9]{1,3}" if (lo, hi) == (0, 255) else "(" + "|".join(str(n) for n in range(lo, hi + 1)) + ")"


def _hex(c: str) -> str:
    return f"[{c}{c.upper()}]" if c in "abcdef" else c


def _ipv6_prefix(net) -> str:
    """The start of every way to write an address of this network, or '' when that is not certain:
    a group of zeros may be left out (::), a leading zero may be dropped."""
    lo, hi = net.network_address.packed, net.broadcast_address.packed
    full, rest = divmod(net.prefixlen, 16)
    if not net.prefixlen:
        return ""
    out = ""
    for g in range(full):
        v = int.from_bytes(lo[g * 2:g * 2 + 2], "big")
        if not v:
            return ""
        h = f"{v:x}"
        out += ("0{0,%d}" % (4 - len(h)) if len(h) < 4 else "") + "".join(_hex(c) for c in h) + ":"
    if rest:
        a, b = (int.from_bytes(x[full * 2:full * 2 + 2], "big") for x in (lo, hi))
        if a < 0x1000:                       # it could be written shorter
            return ""
        for sh in (12, 8, 4, 0):
            digits = [f"{v:x}" for v in range((a >> sh) & 15, ((b >> sh) & 15) + 1)]
            out += "[" + "".join(dict.fromkeys(c for d in digits for c in (d, d.upper()))) + "]"
        out += ":"
    return out + ".*"


def _cidr_query(field: str, value) -> str:
    """A network, on a field of either type: an ip field is compared as a network, a keyword field by
    the text of the address (a regular expression on an ip field matches nothing and is no error;
    a network on a keyword field is only that literal text). Both measured on OpenSearch 2.19."""
    try:
        net = ipaddress.ip_network(str(value).strip(), strict=False)
    except ValueError:
        raise SigmaError(f"{field}|cidr takes a network such as 192.0.2.0/24")
    if field in TEXT_FIELDS:
        raise SigmaError(f"{field}|cidr: a network cannot be matched in the analyzed {field} field")
    lo, hi = net.network_address, net.broadcast_address
    if net.version == 4:
        a, b = lo.packed, hi.packed
        n = net.prefixlen
        rx = r"\.".join(_octets(a[i], b[i]) if i * 8 < n else "[0-9]{1,3}" for i in range(4))
        rx = "(::[fF]{4}:)?" + rx                # the same address as Windows may write it
    elif net.prefixlen == 128:
        full = lo.exploded
        forms = dict.fromkeys([lo.compressed, ":".join(f"{int(x, 16):x}" for x in full.split(":")), full])
        rx = "|".join("".join(_hex(c) for c in f) for f in forms)
    else:
        rx = _ipv6_prefix(net)
        if not rx:
            raise SigmaError(f"{field}|cidr: this IPv6 network cannot be told from the text of an address")
    return f'({field}:"{net.with_prefixlen}" OR {field}:/{rx}/)'


_WIDE = {"wide": "utf-16-le", "utf16le": "utf-16-le", "utf16be": "utf-16-be"}


def _base64_values(field: str, value, mods: list[str]) -> list[str]:
    """The text a value has inside base64: one form, or with `base64offset` the three it can have
    depending on where in the encoded data it starts (the characters shared with what stands before
    and after it are cut off, as the Sigma specification says)."""
    if field in TEXT_FIELDS:
        raise SigmaError(f"{field}: part of a base64 text cannot be matched in the analyzed {field} field")
    parts = _glob_parts(str(value)) if isinstance(value, (str, int, float)) and not isinstance(value, bool) else []
    if not parts or any(k != "lit" for k, _ in parts):
        raise SigmaError(f"{field}: base64 takes a text without wildcards")
    enc = next((_WIDE[m] for m in mods if m in _WIDE), "utf-8")
    raw = "".join(t for _, t in parts).encode(enc)
    if "base64" in mods:
        return [base64.b64encode(raw).decode()]
    if "contains" not in mods:
        raise SigmaError(f"{field}|base64offset needs |contains")
    out = []
    for i in range(3):
        cut = (0, 2, 3)[i], (None, -3, -2)[(len(raw) + i) % 3]
        part = base64.b64encode(b" " * i + raw).decode()[cut[0]:cut[1]]
        if len(part) < 4:
            raise SigmaError(f"{field}|base64offset: the text is too short")
        out.append(part)
    return out


def _value_query(field: str, value, mods: list[str], wide: list | None = None) -> str:
    if value is None:
        return neg(f"_exists_:{field}")
    if "exists" in mods:
        if not isinstance(value, bool):
            raise SigmaError(f"{field}|exists takes true or false")
        return f"_exists_:{field}" if value else neg(f"_exists_:{field}")
    for op, sym in (("gte", ">="), ("gt", ">"), ("lte", "<="), ("lt", "<")):
        if op in mods:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise SigmaError(f"{field}|{op} takes a number")
            return f"{field}:{sym}{value}"
    if "cidr" in mods:
        return _cidr_query(field, value)
    if "base64" in mods or "base64offset" in mods:
        qs = [_glob_to_query(field, [("star", "*"), ("lit", v), ("star", "*")] if "contains" in mods
                             else [("lit", v)]) for v in _base64_values(field, value, mods)]
        return qs[0] if len(qs) == 1 else "(" + " OR ".join(qs) + ")"
    if isinstance(value, bool):
        value = "true" if value else "false"
    if isinstance(value, (int, float)):
        return f"{field}:{value}"
    if not isinstance(value, str):
        raise SigmaError(f"{field}: unsupported value type {type(value).__name__}")
    if value == "":
        raise SigmaError(f"{field}: an empty value is not supported (Graylog cannot tell empty from missing)")
    if "re" in mods:
        if field in TEXT_FIELDS:
            raise SigmaError(f"{field}|re: a regular expression cannot match the analyzed {field} field")
        return f"{field}:/{_lucene_regex(value, field, 'i' in mods, wide)}/"
    if field in TEXT_FIELDS:
        if "startswith" in mods or "endswith" in mods or "contains" not in mods:
            raise SigmaError(f"{field}: on analyzed text only |contains (or keywords) can be matched exactly")
        # analyzed text: a regex sees single tokens only, so match the words as a phrase
        inner = "".join(t if k == "lit" else "\x00" for k, t in _glob_parts(value.strip("*")))
        if not inner or "\x00" in inner:
            raise SigmaError(f"{field}: wildcards inside a text value are not supported")
        return f"{field}:{_phrase(inner)}"
    parts = _glob_parts(value)
    if "windash" in mods:
        parts = _dash_parts(parts)
    if "contains" in mods:
        parts = [("star", "*")] + parts + [("star", "*")]
    elif "startswith" in mods:
        parts = parts + [("star", "*")]
    elif "endswith" in mods:
        parts = [("star", "*")] + parts
    return _glob_to_query(field, parts)


def _check_together(key: str, mods: list[str]) -> None:
    """Modifiers that change nothing or mean something else together are refused, not ignored."""
    have = set(mods)
    enc = have & {"base64", "base64offset"}
    wide = have & set(_WIDE)
    alone = have & {"cidr", "re", "exists", "gt", "gte", "lt", "lte"}
    bad = (have & {"i", "s"} and "re" not in have
           or wide and not enc or len(wide) > 1 or len(enc) > 1
           or enc and have & {"windash", "startswith", "endswith"}
           or alone and have & ({"windash", "contains", "startswith", "endswith"} | enc)
           or wide and mods.index(next(iter(wide))) > mods.index(next(iter(enc))))
    if bad:
        raise SigmaError(f"{key}: these modifiers are not supported together")


def _field_item(key: str, value, field_map: dict, wide: list | None = None) -> str:
    name, *mods = key.split("|")
    mods = [m.lower() for m in mods]
    bad = [m for m in mods if m not in _MODIFIERS]
    if bad:
        raise SigmaError(f"{key}: modifier {bad[0]!r} is not supported")
    _check_together(key, mods)
    if not name:
        # `'|all': [a, b]`: keywords that must all be there (a list of keywords alone is an OR)
        if set(mods) - {"all", "contains", "cased"}:
            raise SigmaError(f"{key}: keywords only take |all")
        qs = [_keyword(v) for v in (value if isinstance(value, list) else [value])]
        if not qs:
            raise SigmaError(f"{key}: empty value list")
        return qs[0] if len(qs) == 1 else "(" + (" AND " if "all" in mods else " OR ").join(qs) + ")"
    field = field_map.get(name, _GELF_FIELDS.get(name, name))
    if not _FIELD.match(field):
        raise SigmaError(f"{key}: {field!r} is not a usable Graylog field name (map it)")
    values = value if isinstance(value, list) else [value]
    if not values:
        raise SigmaError(f"{key}: empty value list")
    qs = [_value_query(field, v, mods, wide) for v in values]
    if len(qs) == 1:
        return qs[0]
    return "(" + (" AND " if "all" in mods else " OR ").join(qs) + ")"


def _keyword(v) -> str:
    if not isinstance(v, (str, int, float)) or isinstance(v, bool):
        raise SigmaError("keywords must be text")
    s = str(v)
    inner = s.strip("*")
    if not inner or any(k != "lit" for k, _ in _glob_parts(inner)):
        raise SigmaError(f"keyword {s!r}: wildcards inside a keyword are not supported")
    return "message:" + _phrase(inner)


def selection_query(sel, field_map: dict, wide: list | None = None) -> str:
    """`wide`: a list = an expression too large for OpenSearch is searched wider (sigma_regex.to_lucene)
    and its field is added to the list; None = it is refused."""
    if isinstance(sel, dict):
        if not sel:
            raise SigmaError("empty selection")
        parts = [_field_item(str(k), v, field_map, wide) for k, v in sel.items()]
        return parts[0] if len(parts) == 1 else "(" + " AND ".join(parts) + ")"
    if isinstance(sel, list):
        if not sel:
            raise SigmaError("empty selection")
        if all(isinstance(x, dict) for x in sel):
            parts = [selection_query(x, field_map, wide) for x in sel]
        elif all(not isinstance(x, (dict, list)) for x in sel):
            parts = [_keyword(x) for x in sel]
        else:
            raise SigmaError("a selection mixes keywords and field maps")
        return parts[0] if len(parts) == 1 else "(" + " OR ".join(parts) + ")"
    if isinstance(sel, (str, int, float)) and not isinstance(sel, bool):
        return _keyword(sel)
    raise SigmaError("unsupported selection")


# --- condition ------------------------------------------------------------------

_TOKEN = re.compile(r"\s*(\(|\)|[A-Za-z0-9_*.\-]+)")


def _tokens(cond: str) -> list[str]:
    if "|" in cond:
        raise SigmaError("aggregation conditions (| count() ...) are not supported; use the rule's threshold")
    out, pos = [], 0
    cond = cond.strip()
    while pos < len(cond):
        m = _TOKEN.match(cond, pos)
        if not m:
            raise SigmaError(f"cannot read the condition near {cond[pos:pos + 20]!r}")
        out.append(m.group(1))
        pos = m.end()
    return out


class _Cond:
    def __init__(self, tokens: list[str], sels: dict[str, str], wide: dict[str, list] | None = None):
        self.t, self.i, self.sels = tokens, 0, sels
        self.wide, self.nots = wide or {}, 0      # selections that match more than the rule asks

    def use(self, name: str) -> str:
        if self.nots and self.wide.get(name):     # NOT (more than asked) would hide matches
            raise SigmaError(f"{self.wide[name][0]}|re: {TOO_LARGE}")
        return self.sels[name]

    def peek(self):
        return self.t[self.i].lower() if self.i < len(self.t) else None

    def take(self):
        if self.i >= len(self.t):
            raise SigmaError("the condition ends too early")
        tok = self.t[self.i]
        self.i += 1
        return tok

    def expr(self) -> str:
        parts = [self.term()]
        while self.peek() == "or":
            self.take()
            parts.append(self.term())
        return parts[0] if len(parts) == 1 else "(" + " OR ".join(parts) + ")"

    def term(self) -> str:
        parts = [self.factor()]
        while self.peek() == "and":
            self.take()
            parts.append(self.factor())
        return parts[0] if len(parts) == 1 else "(" + " AND ".join(parts) + ")"

    def factor(self) -> str:
        tok = self.peek()
        if tok is None:
            raise SigmaError("the condition ends too early")
        if tok == "not":
            self.take()
            self.nots += 1
            inner = self.factor()
            self.nots -= 1
            return neg(inner)
        if tok == "(":
            self.take()
            e = self.expr()
            if self.peek() != ")":
                raise SigmaError("a parenthesis is not closed in the condition")
            self.take()
            return f"({e})" if not e.startswith("(") else e
        if tok in ("1", "any", "all"):
            self.take()
            if self.peek() != "of":
                raise SigmaError(f"expected 'of' after {tok!r}")
            self.take()
            pat = self.take()
            names = ([n for n in self.sels if not n.startswith("_")] if pat.lower() == "them"
                     else [n for n in self.sels if fnmatch.fnmatchcase(n, pat)])
            if not names:
                raise SigmaError(f"no selection matches {pat!r}")
            qs = [self.use(n) for n in names]
            if len(qs) == 1:
                return qs[0]
            return "(" + (" AND " if tok == "all" else " OR ").join(qs) + ")"
        if tok in ("and", "or", ")", "of", "near"):
            raise SigmaError(f"unexpected {tok!r} in the condition")
        name = self.take()
        if name not in self.sels:
            raise SigmaError(f"the condition names {name!r}, which is not a selection")
        return self.use(name)


def convert(rule: dict, field_map: dict | None = None) -> str:
    """A parsed rule -> one Graylog query. Raises SigmaError with the reason."""
    return convert_noted(rule, field_map)[0]


def convert_noted(rule: dict, field_map: dict | None = None) -> tuple[str, str]:
    """(query, note). The note says when the query matches more than the rule, '' = it does not."""
    try:
        return _convert(rule, field_map)
    except RecursionError:
        raise SigmaError("The condition or a selection is nested too deeply")


def _convert(rule: dict, field_map: dict | None = None) -> tuple[str, str]:
    field_map = field_map or {}
    det = rule["detection"]
    sels, wide = {}, {}
    for name, sel in det.items():
        if name in ("condition", "timeframe"):
            continue
        sels[str(name)] = selection_query(sel, field_map, wide.setdefault(str(name), []))
    conds = det["condition"]
    conds = conds if isinstance(conds, list) else [conds]
    out = []
    for c in conds:
        if not isinstance(c, str):
            raise SigmaError("the condition must be text")
        p = _Cond(_tokens(c), sels, wide)
        q = p.expr()
        if p.i != len(p.t):
            raise SigmaError(f"cannot read the condition after {' '.join(p.t[:p.i])!r}")
        out.append(q)
    q = out[0] if len(out) == 1 else "(" + " OR ".join(out) + ")"
    scope = logsource_scope(rule, field_map)
    fields = list(dict.fromkeys(f for w in wide.values() for f in w))
    note = WIDER.format(", ".join(fields)) if fields else ""
    return " AND ".join([f"({x})" for x in scope] + [q]) if scope else q, note


_LOGSOURCE_KEY = re.compile(r"logsource:(product|service|category):[A-Za-z0-9_.\-]{1,80}")


def logsource_scope(rule: dict, field_map: dict | None) -> list[str]:
    """The site's Graylog queries for a rule's logsource (product / service / category), from
    field-map lines `logsource:product:windows = <query>`. None set = the rule runs on everything,
    as before 1.39."""
    ls = rule.get("logsource") if isinstance(rule.get("logsource"), dict) else {}
    out = []
    for k in ("product", "service", "category"):
        v = ls.get(k)
        q = (field_map or {}).get(f"logsource:{k}:{str(v).lower()}") if v else None
        if q:
            out.append(q)
    return out


def parse_field_map(text: str) -> tuple[dict, list[str]]:
    """Lines `SigmaField=graylog_field` and `logsource:product:windows = <Graylog query>` (# comments)
    -> (map, errors)."""
    out, errors = {}, []
    for n, ln in enumerate(str(text or "").splitlines(), 1):
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        if "=" not in ln:
            errors.append(f"line {n}: expected SigmaField=graylog_field")
            continue
        a, b = (x.strip() for x in ln.split("=", 1))
        if a.lower().startswith("logsource:"):
            a = a.lower()
            if not _LOGSOURCE_KEY.fullmatch(a) or not b or len(b) > 1000:
                errors.append(f"line {n}: write logsource:product|service|category:<name> = <Graylog query>")
                continue
            out[a] = b
            continue
        if not _FIELD.match(a) or not _FIELD.match(b):
            errors.append(f"line {n}: field names may use letters, digits and _ . @ -")
            continue
        out[a] = b
    return out, errors
