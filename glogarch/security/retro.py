# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Look back in the archives for addresses, domains, accounts and file hashes (added 1.53).

A list learns about a server weeks after a machine first talked to it, and Graylog may have dropped those
messages by then. The archives still have them. Two questions, one procedure:

* `values`: does anything in the archives mention these?
* `feeds`: did an address of this site contact one that is on the enabled threat-intelligence lists now?
  Only destinations count here: listed addresses knocking from outside are ordinary Internet noise. The
  domains and file hashes a MISP lists (1.61) are looked for in the fields that hold a queried or visited
  name and a file hash.

The index (`archive/ioc_index.py`) names the archives; those are then read, within a time and file limit,
for what the index does not keep: when, how often, which internal addresses and accounts, allowed or
blocked. What was not read is said, never estimated.
"""
from __future__ import annotations

import ipaddress
import re
import threading
import time
from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass, field as dfield
from pathlib import Path

from glogarch.archive import ioc_index as X
from glogarch.archive.storage import ArchiveIterator
from glogarch.utils.logging import get_logger

log = get_logger("security.retro")

MAX_INPUT = 500              # values of one question
MAX_VALUES = 200             # found values described in the answer
MAX_NETWORK = {4: 16, 6: 48}
READ_ARCHIVES = 200
READ_SECONDS = 600
TOP = 10
MAX_SOURCES = 50             # internal addresses listed per value
SAMPLES = 2
KEEP_COUNTERS = 2000         # distinct sources counted per value

_SRC = ("source_ip", "src_ip", "srcip", "sourceip", "src", "client_ip", "clientip", "source_address")
_ACCOUNT = ("user_name", "username", "user", "account", "srcuser")
_ACTION = ("event_action", "action", "vendor_event_action", "event_outcome", "event_status", "flow_status")
_OURS = re.compile(r"(?:^|_)(?:src|source|client|sender|local)(?:_|$|host|name)", re.I)    # a name of the asking side
_BLOCKED = re.compile(r"\b(?:den(?:y|ied)|block(?:ed)?|drop(?:ped)?|reject(?:ed)?|refused?|prevent(?:ed)?|quarantined?)\b", re.I)
_ALLOWED = re.compile(r"\b(?:allow(?:ed)?|accept(?:ed)?|pass(?:ed)?|permit(?:ted)?|success(?:ful)?|close|start|built)\b", re.I)


class InputError(ValueError):
    pass


@dataclass
class Wanted:
    """What is looked for, in the forms the index stores."""
    v4: set[int] = dfield(default_factory=set)
    v6: set[bytes] = dfield(default_factory=set)
    nets: list = dfield(default_factory=list)
    names: dict[str, str] = dfield(default_factory=dict)       # lower-case text -> domain | hash | account
    matcher: object = None                                     # threat-intelligence lists: destinations only
    asked: str = ""                                            # as typed, one per line


def parse_values(text: str) -> Wanted:
    """One value per line (or separated by spaces and commas): an address, a network, a domain or URL, a
    file hash, or `user:name` for an account. Text with no dot is taken as an account or host name."""
    out = Wanted()
    bad, kept, n = [], [], 0
    for tok in re.split(r"[\s,;]+", text.replace("[.]", ".").replace("hxxp", "http")):
        if not tok:
            continue
        n += 1
        if n > MAX_INPUT:
            raise InputError(f"At most {MAX_INPUT} values can be looked up at once")
        kept.append(tok[:255])
        low = tok.lower()
        if low.startswith("user:") and len(tok) > 5:
            out.names[low[5:]] = "account"
            continue
        try:
            net = ipaddress.ip_network(tok, strict=False)
        except ValueError:
            net = None
        if net is not None:
            if net.num_addresses == 1:
                a = net.network_address
                out.v4.add(int(a)) if a.version == 4 else out.v6.add(a.packed)
            elif net.prefixlen < MAX_NETWORK[net.version]:
                bad.append(tok)
            else:
                out.nets.append(net)
        elif X._HEX.fullmatch(tok):
            out.names[low] = "hash"
        elif "." in tok and X.host_of(tok):
            out.names[X.host_of(tok)] = "domain"
        elif len(tok) <= 255 and "/" not in tok:
            out.names[low] = "account"
        else:
            bad.append(tok)
    if bad:
        raise InputError(f"These values could not be read: {', '.join(bad[:5])[:200]}")
    out.asked = "\n".join(kept)
    if not n:
        raise InputError("Enter at least one address, domain, account or file hash")
    return out


def _text4(n: int) -> str:
    return f"{n >> 24}.{n >> 16 & 255}.{n >> 8 & 255}.{n & 255}"


class _Finder:
    """Which wanted values one archive's index mentions."""

    def __init__(self, w: Wanted):
        self.w = w
        self.tokens = {X.token(k): k for k in (w.matcher.names if w.matcher else w.names)}
        self.nets4 = [(int(n.network_address), int(n.broadcast_address)) for n in w.nets if n.version == 4]
        self.nets6 = [n for n in w.nets if n.version == 6]
        self.kinds = ("4d", "6", "t") if w.matcher else ("4", "6", "t")
        if w.matcher:
            m = w.matcher
            self.listed4 = {int(ipaddress.ip_address(a)) for a in m.ips if ":" not in a}
            self.listed6 = {ipaddress.ip_address(a).packed for a in m.ips if ":" in a}
            self.tables = [(ver, (32 if ver == 4 else 128) - plen, t) for (ver, plen), t in m.nets.items()]

    def find(self, blobs: dict[str, bytes]) -> set[str]:
        w, out = self.w, set()
        b4 = blobs.get("4d" if w.matcher else "4")
        if b4:
            ints = X.unpack_ints(b4)
            hits = (self.listed4 if w.matcher else w.v4).intersection(ints)
            if w.matcher:
                for ver, shift, table in self.tables:
                    if ver == 4:
                        hits.update(n for n in ints if (n >> shift) << shift in table)
            for lo, hi in self.nets4:
                i = bisect_left(ints, lo)
                while i < len(ints) and ints[i] <= hi:
                    hits.add(ints[i])
                    i += 1
            out.update(map(_text4, hits))
        if blobs.get("6") and (w.matcher or w.v6 or self.nets6):
            for b in X.unpack_v6(blobs["6"]):
                a = ipaddress.IPv6Address(b)
                if (w.matcher and (b in self.listed6 or any((int(a) >> s) << s in t for v, s, t in self.tables if v == 6))) \
                        or b in w.v6 or any(a in n for n in self.nets6):
                    out.add(str(a))
        if self.tokens and blobs.get("t"):
            arr = X.unpack_tokens(blobs["t"])
            if len(self.tokens) * 16 > len(arr):        # a list of many names: one pass over the archive's
                out.update(self.tokens[h] for h in arr if h in self.tokens)
                return out
            for h, name in self.tokens.items():
                i = bisect_left(arr, h)
                if i < len(arr) and arr[i] == h:
                    out.add(name)
        return out


class _Detail:
    def __init__(self, value: str, kind: str):
        self.value, self.kind = value, kind
        self.count = self.allowed = self.blocked = 0
        self.first = self.last = ""
        self.sources: dict[str, list] = {}         # address -> [messages, allowed, last contact]
        self.accounts: Counter = Counter()
        self.hosts: Counter = Counter()
        self.samples: list[str] = []

    @staticmethod
    def _bump(c: Counter, v) -> None:
        if v and (v in c or len(c) < KEEP_COUNTERS):
            c[str(v)[:200]] += 1

    def add(self, msg: dict, src: str, account: str) -> None:
        self.count += 1
        ts = str(msg.get("timestamp") or "").replace("T", " ")[:19]
        if ts:
            self.first = min(self.first or ts, ts)
            self.last = max(self.last, ts)
        if account.lower() != self.value:
            self._bump(self.accounts, account)
        self._bump(self.hosts, msg.get("source"))
        ok = False
        act = " ".join(str(msg[f]) for f in _ACTION if msg.get(f))
        if act:
            if _BLOCKED.search(act):
                self.blocked += 1
            elif _ALLOWED.search(act):
                self.allowed += 1
                ok = True
        if src and src != self.value and (src[:200] in self.sources or len(self.sources) < KEEP_COUNTERS):
            s = self.sources.setdefault(src[:200], [0, 0, ""])
            s[0] += 1
            s[1] += ok
            s[2] = max(s[2], ts)
        if len(self.samples) < SAMPLES:
            s = str(msg.get("message") or "")[:400]
            if s and s not in self.samples:
                self.samples.append(s)


def _first_of(msg: dict, fields) -> str:
    for f in fields:
        v = msg.get(f)
        if isinstance(v, str) and v:
            return v
    return ""


def _mentions(msg: dict, roles: dict[str, str], values: set[str], names: dict[str, str], dst_only: bool) -> set[str]:
    out: set[str] = set()
    for k, v in msg.items():
        role = roles.get(k)
        if role is None:
            role = roles[k] = X.role_of(k)
        if role == "skip":
            continue
        if dst_only and role != "dst" and not (names and (role == "hash" or role == "host" and not _OURS.search(k))):
            continue
        for s in v if isinstance(v, list) else (v,):
            if not isinstance(s, str) or not s:
                continue
            if s in values:
                if dst_only and role != "dst" and s not in names:
                    continue                # a listed address counts as a destination only
                if s not in names or names[s] == "domain" or role != "text":
                    out.add(s)
                continue
            if role == "text":
                out.update(x for x in X._V4_TEXT.findall(s) if x in values)
            elif ":" in s and len(s) <= 45 and (b := X.v6(s)):
                a = str(ipaddress.IPv6Address(b))
                if a in values and (role == "dst" or not dst_only):
                    out.add(a)
            elif names:
                if role in ("host", "dst"):
                    out.update(x for x in X.names_of(s[:2048]) if names.get(x) == "domain" or (x in names and "." not in x))
                elif role == "hash":
                    out.update(h for x in X._HEX.findall(s) if names.get(h := x.lower()) == "hash")
                elif role == "account" and s.strip().lower() in names:
                    out.add(s.strip().lower())
    return out


def _reading_order(found: dict[str, list[int]], when: dict[int, str]) -> list[int]:
    """The first and the last archive of each value (they give its first and last time), then the newest."""
    ends: dict[int, None] = {}
    for ids in found.values():
        s = sorted(ids, key=lambda i: when[i])
        ends[s[-1]] = None
        ends[s[0]] = None
    rest = sorted({i for ids in found.values() for i in ids} - set(ends), key=lambda i: when[i], reverse=True)
    return list(ends) + rest


@dataclass
class LookBack:
    """One question over the archives; runs in its own thread."""
    mode: str                        # values | feeds
    wanted: Wanted
    by: str = ""
    server: str = ""
    status: str = "running"          # running | done | cancelled | error
    phase: str = "index"             # index | read
    done: int = 0
    total: int = 0
    error: str = ""
    result: dict | None = None
    started: float = dfield(default_factory=time.time)
    cancel: threading.Event = dfield(default_factory=threading.Event)

    def view(self) -> dict:
        return {k: getattr(self, k) for k in ("mode", "status", "phase", "done", "total", "error")}


def run(lb: LookBack, index: X.ArchiveIndex, archives: list, *, src_fields=(), account_fields=(), yield_cb=None,
        read_archives: int = READ_ARCHIVES, read_seconds: float = READ_SECONDS) -> dict:
    """`archives` = completed archive rows (id, file_path, time_from, time_to, message_count). Returns the result."""
    rows = {a.id: a for a in archives}
    have = index.files()
    covered = [i for i in rows if i in have and not have[i]["error"]]
    lb.total = len(covered)
    usable, finder = set(covered), _Finder(lb.wanted)
    found: dict[str, list[int]] = {}
    for n, (aid, blobs) in enumerate(index.each(finder.kinds)):
        if lb.cancel.is_set():
            break
        if aid in usable:
            lb.done += 1
            for v in finder.find(blobs):
                found.setdefault(v, []).append(aid)
        if n % 20 == 0:
            time.sleep(0.001)
    seen_values = len(found)
    if seen_values > MAX_VALUES:
        keep = sorted(found, key=lambda v: (-len(found[v]), v))[:MAX_VALUES]
        found = {v: found[v] for v in keep}
    when = {i: str(rows[i].time_from) for ids in found.values() for i in ids}
    order = _reading_order(found, when)
    lb.phase, lb.done, lb.total = "read", 0, min(len(order), read_archives)
    of: dict[int, set[str]] = {}
    for v, ids in found.items():
        for i in ids:
            of.setdefault(i, set()).add(v)
    dst_only = lb.wanted.matcher is not None
    names = {v: k for v in found if (k := lb.wanted.matcher.names.get(v))} if dst_only else lb.wanted.names
    detail = {v: _Detail(v, names.get(v, "ip")) for v in found}
    srcs = tuple(dict.fromkeys((*src_fields, *_SRC)))
    accs = tuple(dict.fromkeys((*account_fields, *_ACCOUNT)))
    read, failed, roles, limit = set(), 0, {}, time.monotonic() + read_seconds
    for aid in order[:read_archives]:
        if lb.cancel.is_set() or time.monotonic() > limit:
            break
        if yield_cb:
            yield_cb()
        try:
            for batch in ArchiveIterator(Path(rows[aid].file_path), batch_size=500):
                for m in batch:
                    if isinstance(m, dict):
                        for v in _mentions(m, roles, of[aid], names, dst_only):
                            detail[v].add(m, _first_of(m, srcs), _first_of(m, accs))
                if lb.cancel.is_set() or time.monotonic() > limit:
                    break
                time.sleep(0.002)
            else:
                read.add(aid)
        except Exception as e:
            failed += 1
            log.warning("An archive could not be read while looking back", archive=aid, error=str(e))
        lb.done += 1
    out = []
    for v, ids in found.items():
        d = detail[v]
        ids = sorted(ids, key=lambda i: when[i])
        complete = all(i in read for i in ids)
        if complete and not d.count:
            continue                    # the index said "probably"; reading said no
        out.append({"value": v, "kind": d.kind, "feeds": lb.wanted.matcher.match(v) if dst_only else [],
                    "archives": len(ids), "read": sum(i in read for i in ids), "count": d.count, "complete": complete,
                    "ends_read": ids[0] in read and ids[-1] in read,
                    "first": d.first or str(rows[ids[0]].time_from)[:19], "last": d.last or str(rows[ids[-1]].time_to)[:19],
                    "sources": sorted(([k, *s] for k, s in d.sources.items()), key=lambda s: (-(s[2] > 0), -s[1], s[0]))[:MAX_SOURCES],
                    "source_count": len(d.sources),
                    "accounts": d.accounts.most_common(TOP), "hosts": d.hosts.most_common(5),
                    "allowed": d.allowed, "blocked": d.blocked, "samples": d.samples})
    out.sort(key=lambda r: (-(r["allowed"] > 0), -r["count"], r["value"]))
    hit = {r["value"] for r in out}
    absent = [] if dst_only else sorted((set(names) | {str(ipaddress.IPv4Address(n)) for n in lb.wanted.v4}
                                         | {str(ipaddress.IPv6Address(b)) for b in lb.wanted.v6}) - hit)
    spans = [rows[i] for i in covered]
    return {"mode": lb.mode, "values": out, "absent": absent, "found": seen_values, "asked": len(lb.wanted.names) + len(lb.wanted.v4) + len(lb.wanted.v6)
            + len(lb.wanted.nets), "archives": len(rows), "covered": len(covered),
            "incomplete": sum(bool(have[i]["incomplete"]) for i in covered),
            "to_read": len(order), "read": len(read), "failed": failed,
            "from": min((str(a.time_from)[:19] for a in spans), default=""),
            "to": max((str(a.time_to)[:19] for a in spans), default=""),
            "seconds": round(time.time() - lb.started, 1), "cancelled": lb.cancel.is_set()}
