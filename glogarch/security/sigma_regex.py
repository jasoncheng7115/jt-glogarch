# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""A Sigma `|re` (PCRE, unanchored) -> a Lucene regular expression (anchored, smaller) (added 1.45).

The pattern is parsed and written again, because copying it is wrong in ways that make no error:
  * `"` `&` `<` `>` `#` `@` `~` are operators in Lucene and plain characters in PCRE; copied as they
    are, the query runs and matches nothing (measured on OpenSearch 2.19);
  * a lazy `+?` reads as "one or more, optional" in Lucene, so it also matches nothing at all;
  * `^a|b$` anchors one side of each alternative, not both sides of the whole;
  * an empty alternative `(x|)` is a different expression in Lucene;
  * an expression too large to turn into an automaton is no error in a query string: OpenSearch puts
    "matches nothing" in its place (`cpi .{2,128} -Destination`, measured). The same work is counted
    here first (`check_size`) and such an expression is refused, or searched wider when the caller
    allows it (`wider`): `.{2,128}` without its upper limit finds everything the rule finds, and more.
Written out: \\d \\w \\s (and \\D \\W \\S outside a class), \\t \\n \\r \\f \\v \\xHH, (?i) and (?s) at the start,
(?:...). Refused with the reason: look-arounds, back-references, \\b, possessive quantifiers, POSIX
classes, named groups, anchors anywhere but the ends of an alternative.
"""
from __future__ import annotations

from functools import lru_cache

_OUT_SPECIAL = set('.?+*|{}[]()"\\#@&<>~/^$-')
_SPACE = " \t\n\x0b\x0c\r"
_CLASSES = {"d": [("0", "9")], "w": [("A", "Z"), ("a", "z"), ("0", "9"), ("_", "_")],
            "s": [(c, c) for c in _SPACE]}
_CTRL = {"t": "\t", "n": "\n", "r": "\r", "f": "\x0c", "v": "\x0b", "a": "\x07", "e": "\x1b"}
MAX_ALTERNATIVES = 64
NO_LUCENE = "this regular expression uses PCRE syntax Lucene does not have"
UNBALANCED = "unbalanced parentheses or brackets"
TOO_LARGE = "the expression is too large for OpenSearch, which would then find nothing"
ANCHORS = "anchors are only supported at the start and end"


class RegexError(ValueError):
    pass


def _lit(c: str) -> str:
    return "\\" + c if c in _OUT_SPECIAL else c


def _letter(c: str) -> bool:
    return "a" <= c <= "z" or "A" <= c <= "Z"


def _both_cases(ranges: list[tuple[str, str]]) -> list[tuple[str, str]]:
    out = list(ranges)
    for a, b in ranges:
        for lo, hi, shift in (("a", "z", -32), ("A", "Z", 32)):
            x, y = max(a, lo), min(b, hi)
            if x <= y:
                r = (chr(ord(x) + shift), chr(ord(y) + shift))
                if r not in out:
                    out.append(r)
    return out


def _class_text(ranges: list[tuple[str, str]], negated: bool) -> str:
    return "[" + ("^" if negated else "") + "".join(
        _lit(a) if a == b else f"{_lit(a)}-{_lit(b)}" for a, b in ranges) + "]"


def _class(ranges: list[tuple[str, str]], negated: bool = False) -> tuple:
    return "t", _class_text(ranges, negated), ranges, negated


class _Parser:
    """-> alternatives; an alternative = [(atom, quantifier)], atom = ('g', alternatives) | ('^',) |
    ('$',) | ('t', text, ranges, negated): one character."""

    def __init__(self, rx: str, icase: bool, lucene: bool = False):
        self.s, self.i, self.icase, self.lucene = rx, 0, icase, lucene

    def alternatives(self, inside: bool) -> list:
        alts, cur = [], []
        while True:
            if self.i >= len(self.s):
                if inside:
                    raise RegexError(UNBALANCED)
                return alts + [cur]
            c = self.s[self.i]
            if c == ")":
                if not inside:
                    raise RegexError(UNBALANCED)
                return alts + [cur]
            self.i += 1
            if c == "|":
                alts.append(cur)
                cur = []
                continue
            atom = self.atom(c)
            q = self.quantifier()
            if q and atom[0] in "^$":
                raise RegexError(NO_LUCENE)
            cur.append((atom, q))

    def atom(self, c: str):
        if c in "^$" and not self.lucene:
            return (c,)
        if c == "(":
            keep = self.icase
            if self.s.startswith("?:", self.i):
                self.i += 2
            elif self.s.startswith("?i:", self.i):
                self.i += 3
                self.icase = True
            elif self.s.startswith(("?", "*"), self.i):
                raise RegexError(NO_LUCENE)
            alts = self.alternatives(True)
            self.i += 1
            self.icase = keep
            return ("g", alts)
        if c == "[":
            return self.char_class()
        if c == ".":
            return "t", ".", [], True
        if c == "\\":
            kind, v = self.escape()
            if kind == "class":
                return _class(_CLASSES[v])
            if kind == "not":
                return _class(_CLASSES[v], True)
            c = v
        elif c in "*+?":
            raise RegexError("a quantifier with nothing before it")
        elif c == "{" and self.braces(self.i - 1):
            raise RegexError("a quantifier with nothing before it")
        if self.icase and _letter(c):
            return _class([(c.lower(), c.lower()), (c.upper(), c.upper())])
        return "t", _lit(c), [(c, c)], False

    def escape(self) -> tuple[str, str]:
        if self.i >= len(self.s):
            raise RegexError("it ends with a lone backslash")
        c = self.s[self.i]
        self.i += 1
        if c in "dws":
            return "class", c
        if c in "DWS":
            return "not", c.lower()
        if c in _CTRL:
            return "lit", _CTRL[c]
        if c == "x":
            h = self.s[self.i:self.i + 2]
            if len(h) == 2 and all(x in "0123456789abcdefABCDEF" for x in h):
                self.i += 2
                return "lit", chr(int(h, 16))
            raise RegexError(NO_LUCENE)
        if c.isalnum():
            raise RegexError(NO_LUCENE)
        return "lit", c

    def char_class(self) -> tuple:
        negated = self.s.startswith("^", self.i)
        if negated:
            self.i += 1
        ranges, first = [], True
        while True:
            if self.i >= len(self.s):
                raise RegexError(UNBALANCED)
            c = self.s[self.i]
            if c == "]" and not first:            # a ] right after [ or [^ is a member
                self.i += 1
                break
            first = False
            if self.s.startswith(("[:", "[.", "[="), self.i):
                raise RegexError(NO_LUCENE)
            self.i += 1
            if c == "\\":
                kind, c = self.member_escape()
                if kind == "class":
                    ranges += _CLASSES[c]
                    if self.s.startswith("-", self.i) and not self.s.startswith("-]", self.i):
                        raise RegexError(NO_LUCENE)
                    continue
            hi = c
            if self.s.startswith("-", self.i) and self.i + 1 < len(self.s) and self.s[self.i + 1] != "]":
                self.i += 1
                hi = self.s[self.i]
                self.i += 1
                if hi == "\\":
                    kind, hi = self.member_escape()
                    if kind == "class":
                        raise RegexError(NO_LUCENE)
                if hi < c:
                    raise RegexError("a character range is the wrong way round")
            ranges.append((c, hi))
        return _class(_both_cases(ranges) if self.icase else ranges, negated)

    def member_escape(self) -> tuple[str, str]:
        if self.s.startswith("b", self.i):       # \b inside a class is a backspace
            self.i += 1
            return "lit", "\x08"
        kind, v = self.escape()
        if kind == "not":
            raise RegexError(NO_LUCENE)
        return kind, v

    def braces(self, at: int) -> str:
        """`{n}`, `{n,}` or `{n,m}` starting at `at`, else '' (then { is a plain character)."""
        end = self.s.find("}", at)
        body = self.s[at + 1:end] if end > 0 else ""
        a, comma, b = body.partition(",")
        if not (a.isascii() and a.isdigit()) or (b and not (b.isascii() and b.isdigit())):
            if comma and not a and b.isdigit():
                raise RegexError(NO_LUCENE)       # {,n}: PCRE versions disagree about it
            return ""
        if b and int(b) < int(a) or max(int(a), int(b or 0)) > 1000:
            raise RegexError("a repeat count is not usable")
        return self.s[at:end + 1]

    def quantifier(self) -> str:
        c = self.s[self.i:self.i + 1]
        if c and c in "*+?":
            q = c
        elif c == "{":
            q = self.braces(self.i)
        else:
            q = ""
        if not q:
            return ""
        self.i += len(q)
        nxt = self.s[self.i:self.i + 1]
        if nxt == "?":                            # lazy: which text is taken differs, what matches does not
            self.i += 1
        elif nxt == "+":
            raise RegexError(NO_LUCENE)           # possessive
        if self.s[self.i:self.i + 1] in ("*", "+", "?") and self.s[self.i:self.i + 1]:
            raise RegexError("two quantifiers in a row")
        return q


def _has_anchor(alts: list) -> bool:
    return any(a[0] in "^$" or (a[0] == "g" and _has_anchor(a[1])) for alt in alts for a, _ in alt)


def _write(alts: list) -> str:
    out = []
    for alt in alts:
        out.append("".join((f"({_write(a[1])})" if a[0] == "g" else a[1]) + q for a, q in alt) or "()")
    return "|".join(out)


def _sides(alts: list) -> list[tuple[bool, bool, list]]:
    """Each alternative as (anchored at the start, at the end, the rest without anchors)."""
    out, todo = [], list(alts)
    while todo:
        alt = todo.pop(0)
        if len(out) + len(todo) >= MAX_ALTERNATIVES:
            raise RegexError(ANCHORS)
        # a group at either end that holds an anchor is written out: (^|x)y -> ^y|xy
        for at in (0, -1):
            if alt and alt[at][0][0] == "g" and not alt[at][1] and _has_anchor(alt[at][0][1]):
                inner = alt[at][0][1]
                todo = ([x + alt[1:] for x in inner] if at == 0 else [alt[:-1] + x for x in inner]) + todo
                break
        else:
            head = tail = False
            while alt and alt[0][0][0] == "^":
                head, alt = True, alt[1:]
            while alt and alt[-1][0][0] == "$":
                tail, alt = True, alt[:-1]
            if _has_anchor([alt]):
                raise RegexError(ANCHORS)
            out.append((head, tail, alt))
    return out


# Lucene stops at 100,000 (max_determinized_states 10,000, times ten). Its automaton is built in steps
# and does not count exactly the same: the smallest count that failed on OpenSearch 2.19 was 79,883
MAX_EFFORT = 60_000
MAX_POSITIONS = 4_000
MAX_LENGTH = 1000           # index.max_regex_length; past it OpenSearch also answers "matches nothing"


class _Size:
    """The positions of an expression (Glushkov): enough to count what making it deterministic costs."""

    def __init__(self):
        self.chars: list[tuple] = []
        self.follow: list[int] = []

    def seq(self, a, b):
        """(can be empty, first positions, last positions) of a then b."""
        for p in _bits(a[2]):
            self.follow[p] |= b[1]
        return a[0] and b[0], a[1] | (b[1] if a[0] else 0), b[2] | (a[2] if b[0] else 0)

    def alts(self, alts: list):
        parts = []
        for alt in alts:
            cur = (True, 0, 0)
            for atom, q in alt:
                cur = self.seq(cur, self.repeat(atom, q))
            parts.append(cur)
        first = last = 0
        for _, f, x in parts:
            first, last = first | f, last | x
        return any(p[0] for p in parts), first, last

    def one(self, atom):
        if atom[0] == "g":
            return self.alts(atom[1])
        if len(self.chars) >= MAX_POSITIONS:
            raise RegexError(TOO_LARGE)
        self.chars.append((atom[2], atom[3]))
        self.follow.append(0)
        bit = 1 << (len(self.chars) - 1)
        return False, bit, bit

    def repeat(self, atom, q: str):
        if not q:
            return self.one(atom)
        if q[0] == "{":
            a, comma, b = q[1:-1].partition(",")
            lo, hi = int(a), (int(b) if b else None) if comma else int(a)
        else:
            lo, hi = {"*": (0, None), "+": (1, None), "?": (0, 1)}[q]
        tail = (True, 0, 0)
        if hi is None:
            tail = self.one(atom)
            for p in _bits(tail[2]):
                self.follow[p] |= tail[1]
            tail = (tail[0] or lo == 0, tail[1], tail[2])
            lo = max(lo - 1, 0)
        else:
            for _ in range(hi - lo):              # x{0,3} = (x(x(x)?)?)?
                tail = (True, *self.seq(self.one(atom), tail)[1:])
        for _ in range(lo):
            tail = self.seq(self.one(atom), tail)
        return tail


def _bits(mask: int):
    while mask:
        low = mask & -mask
        yield low.bit_length() - 1
        mask ^= low


@lru_cache(maxsize=4096)
def check_size(rx: str) -> str:
    """`rx`, or RegexError when OpenSearch would answer "matches nothing" instead of running it."""
    if len(rx) > MAX_LENGTH or effort(rx, MAX_EFFORT) > MAX_EFFORT:
        raise RegexError(TOO_LARGE)
    return rx


def effort(rx: str, limit: int) -> int:
    """What making the automaton of `rx` deterministic costs, counted as Lucene counts it (the sizes
    of all state sets added up); stops soon after `limit`."""
    size = _Size()
    start = size.repeat(("g", _Parser(rx, False, lucene=True).alternatives(False)), "")[1]
    cuts = sorted({0} | {x for ranges, _ in size.chars for a, b in ranges for x in (ord(a), ord(b) + 1)})
    by_char = {sum(1 << i for i, (ranges, neg) in enumerate(size.chars)
                   if any(ord(a) <= c <= ord(b) for a, b in ranges) != neg) for c in cuts}
    seen, todo, spent = {start}, [start], 0
    while todo:
        cur = todo.pop()
        spent += bin(cur).count("1") + 1
        if spent > limit:
            break
        # a position set stands for "one of these is read next"
        for c in by_char:
            nxt = 0
            for p in _bits(cur & c):
                nxt |= size.follow[p]
            if nxt not in seen:
                seen.add(nxt)
                todo.append(nxt)
    return spent


def _open_gaps(alts: list, least: bool) -> list:
    """The same tree with every counted "any character" gap (`.{2,128}`) open at the top: `.{2,}`, or
    `.*` when `least` is False. What it matches contains what the original matches."""
    def gap(atom, q):
        if atom[0] == "g":
            return ("g", _open_gaps(atom[1], least)), q
        if atom[0] == "t" and atom[1] == "." and q[:1] == "{":
            return atom, "{" + q[1:-1].partition(",")[0] + ",}" if least else "*"
        return atom, q
    return [[gap(a, q) for a, q in alt] for alt in alts]


def to_lucene(rx: str, icase: bool = False, wider: list | None = None) -> str:
    """The Lucene regular expression (without the slashes) that matches what `rx` finds.

    `wider`: a list = when the expression is too large, search it with its counted gaps open at the
    top instead of refusing it, and add an entry to the list. Only for a place where matching more is
    acceptable, never under a NOT (there it would hide matches)."""
    if rx.startswith("(?"):
        end = rx.find(")")
        flags = rx[2:end] if end > 0 else ""
        if flags and set(flags) <= set("is"):     # Lucene's . already matches a line end, as (?s) asks
            icase, rx = icase or "i" in flags, rx[end + 1:]
    alts = _Parser(rx, icase).alternatives(False)
    for tree in (alts, _open_gaps(alts, True), _open_gaps(alts, False)):
        try:
            out = _assemble(tree)
        except RegexError as e:
            if wider is None or str(e) != TOO_LARGE:
                raise
            continue
        if tree is not alts:
            wider.append(out)
        return out
    raise RegexError(TOO_LARGE)


def _assemble(alts: list) -> str:
    groups: dict[tuple[bool, bool], list] = {}
    for head, tail, alt in _sides(alts):
        groups.setdefault((head, tail), []).append(alt)
    out = [("" if head else ".*") + f"({_write(alts)})" + ("" if tail else ".*")
           for (head, tail), alts in groups.items()]
    return check_size("|".join(out))
