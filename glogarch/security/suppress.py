# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Suppressions (added 1.31): "this detection on this entity is known and accepted".

Unlike a detector's exclusion query, a suppression does not change what Graylog
counts; the detection still runs, and the finding is dropped just before it
would become (or update) an incident. Each drop is counted on the suppression
(hits, last hit), so a suppressed source that keeps going is still visible. A
suppression has a reason, an author and usually an expiry.

Matching: the detection id exactly, or `*` for every detection; the entity
exactly, or a network (CIDR) that contains an address entity; the server
exactly, or blank for every server. Networks wider than MIN_PREFIX are refused:
one entry must not be able to silence half the internet.

Conditions (1.41): a suppression may carry a Graylog query fragment (`condition`). It then
covers only the events of the finding that match it: one more count of the finding's own
query with `AND NOT (condition)` tells what is left. Nothing left (below the detection's
minimum) = the finding is dropped as before; something left = the finding stays with that
count, its query narrowed to what is left, and `metrics.known_benign` saying how many events
the site's known-benign list took out. A conditional suppression may name every entity
(`*`): "this port and this address, whatever the signature". A failed count keeps the finding
as it was: an error never hides an incident.
"""
from __future__ import annotations

import ipaddress
import re
from datetime import datetime

from glogarch.security.detectors import BASELINE_DETECTORS, USAGE_DETECTORS
from glogarch.utils.logging import get_logger

log = get_logger("security.suppress")

MIN_PREFIX = {4: 16, 6: 32}
MAX_ENTITY = 512
MAX_REASON = 500
MAX_CONDITION = 1000
DAYS_MAX = 3650
MAX_CONDITION_CHECKS = 50       # extra counts per run (one per finding a condition applies to)
# detections whose finding is not a count of events matching its query (silence, a new
# login source, a volume compared with its history): a condition cannot be applied to them
NO_CONDITION = ("source_silent", "account_new_source", "volume_anomaly", "archive_lookback", "multi_attack", *BASELINE_DETECTORS,
                *USAGE_DETECTORS)


def takes_condition(detector: str) -> bool:
    """Can a conditional suppression apply? A correlation rule (`corr:<id>`, 1.49) is several steps,
    not one count: excluding events belongs in the rule's own queries."""
    return detector not in NO_CONDITION and not str(detector).startswith("corr:")


class SuppressionError(ValueError):
    pass


_MAPPED = ipaddress.ip_network("::ffff:0:0/96")


def entity_key(value) -> str:
    """How an entity is compared: stripped; an address in canonical form, an
    IPv4-mapped IPv6 address (::ffff:a.b.c.d) as the IPv4 address. Found by a
    review: `2001:DB8::1` did not match `2001:db8::1`, and a padded entity missed."""
    v = str(value or "").strip()
    try:
        ip = ipaddress.ip_address(v)
    except ValueError:
        return v
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return str(ip)


def _network(v: str):
    """An IP network if `v` is one (an address before the "/"), else None."""
    if "/" not in v:
        return None
    try:
        ipaddress.ip_address(v.split("/", 1)[0])
    except ValueError:
        return None          # a URL path, a group-by value with a slash: an exact entity
    try:
        return ipaddress.ip_network(v, strict=False)
    except ValueError:
        return False         # looks like a network but is not one


def normalize_entity(value: str) -> str:
    """The stored form: stripped; an address or a network in canonical form.
    Raises SuppressionError."""
    v = (value or "").strip()
    if not v:
        raise SuppressionError("The entity is empty")
    if len(v) > MAX_ENTITY:
        raise SuppressionError(f"The entity is longer than {MAX_ENTITY} characters")
    net = _network(v)
    if net is False:
        raise SuppressionError(f"Not a network: {v}")
    if net is None:
        return entity_key(v)
    if net.version == 6 and net.overlaps(_MAPPED):
        if not net.subnet_of(_MAPPED):
            # e.g. ::/32 or ::ffff:0:0/96 would silence every IPv4 address written as IPv6
            raise SuppressionError(f"The network {net} contains IPv4-mapped addresses; give the IPv4 network instead")
        net = ipaddress.ip_network(f"{net.network_address.ipv4_mapped}/{net.prefixlen - 96}")
    if net.prefixlen < MIN_PREFIX[net.version]:
        raise SuppressionError(f"The network {net} is too wide (at most /{MIN_PREFIX[net.version]} "
                               f"for IPv{net.version})")
    return str(net)


_LEADING_WILDCARD = re.compile(r"(?:^|[\s(:])[*?][^\s)]")
_MATCH_ALL = re.compile(r"^[\s()]*(?:\*|\*:\*)?[\s()]*$")


def normalize_condition(value) -> str:
    """The stored form of a condition: stripped; "" = none. Raises SuppressionError for what
    Graylog would refuse or what would take out every event (an empty or match-all query)."""
    v = str(value or "").strip()
    if not v:
        return ""
    if len(v) > MAX_CONDITION:
        raise SuppressionError(f"The condition is longer than {MAX_CONDITION} characters")
    if any(ord(c) < 32 for c in v):
        raise SuppressionError("The condition contains a control character")
    if _MATCH_ALL.match(v):
        raise SuppressionError("The condition matches every event; remove it or name the events")
    depth, quoted, esc = 0, False, False
    for c in v:
        if esc:
            esc = False
        elif c == "\\":
            esc = True
        elif c == '"':
            quoted = not quoted
        elif not quoted and c == "(":
            depth += 1
        elif not quoted and c == ")":
            depth -= 1
            if depth < 0:
                break
    if quoted or depth != 0 or esc:
        raise SuppressionError("The condition has unbalanced quotes or parentheses")
    if _LEADING_WILDCARD.search(re.sub(r'"(?:[^"\\]|\\.)*"', '""', v)):
        raise SuppressionError("Graylog refuses a term that starts with * or ? in the condition")
    return v


def _active(rule: dict, now_s: str) -> bool:
    exp = rule.get("expires_at")
    return not exp or exp > now_s


class Suppressor:
    """`match` = the unconditional rule that drops a finding; `conditions` = the conditional
    rules that apply to it, as [(id, condition)]."""
    def __init__(self, rules: list[dict], now_s: str):
        self.exact: dict[tuple[str, str, str], int] = {}
        self.nets: list[tuple[str, str, ipaddress._BaseNetwork, int]] = []
        self.cond: list[dict] = []
        for r in rules:
            if not _active(r, now_s):
                continue
            ent = r["entity"]
            if (r.get("condition") or "").strip():
                self.cond.append(r)
                continue
            net = _network(ent)
            if net is False or (net is not None and net.version == 6 and net.overlaps(_MAPPED)
                                and not net.subnet_of(_MAPPED)):
                # never stored through the API (any more); ignored, never matches everything
                log.warning("Unusable suppression network ignored", id=r["id"], entity=ent)
                continue
            if net is not None:
                if net.version == 6 and net.subnet_of(_MAPPED):
                    net = ipaddress.ip_network(f"{net.network_address.ipv4_mapped}/{net.prefixlen - 96}")
                if net.prefixlen < MIN_PREFIX[net.version]:   # the same limit as on save, for stored rows
                    log.warning("Too wide suppression network ignored", id=r["id"], entity=ent)
                    continue
                self.nets.append((r["server"], r["detector"], net, r["id"]))
            else:
                self.exact.setdefault((r["server"], r["detector"], entity_key(ent)), r["id"])

    def match(self, server: str, detector: str, entity: str) -> int | None:
        key = entity_key(entity)
        for srv in (server, ""):
            for det in (detector, "*"):
                rid = self.exact.get((srv, det, key))
                if rid is not None:
                    return rid
        if self.nets:
            try:
                ip = ipaddress.ip_address(key)
            except ValueError:
                return None
            for srv, det, net, rid in self.nets:
                if srv in (server, "") and det in (detector, "*") and ip.version == net.version and ip in net:
                    return rid
        return None

    def conditions(self, server: str, detector: str, entity: str) -> list[tuple[int, str]]:
        out = []
        for r in self.cond:
            if r["server"] not in (server, "") or r["detector"] not in (detector, "*"):
                continue
            if r["entity"] == "*" or _entity_covers(r["entity"], entity):
                out.append((r["id"], r["condition"].strip()))
        return out


def _entity_covers(rule_entity: str, entity: str) -> bool:
    """A rule's entity (a value, or a network) covers a finding's entity."""
    key = entity_key(entity)
    net = _network(rule_entity)
    if net is None:
        return entity_key(rule_entity) == key
    if net is False:
        return False
    if net.version == 6 and net.subnet_of(_MAPPED):
        net = ipaddress.ip_network(f"{net.network_address.ipv4_mapped}/{net.prefixlen - 96}")
    if net.prefixlen < MIN_PREFIX[net.version]:
        return False
    try:
        ip = ipaddress.ip_address(key)
    except ValueError:
        return False
    return ip.version == net.version and ip in net


def split_suppressions(findings: list[dict], server: str, rules: list[dict], now: datetime
                       ) -> tuple[list[dict], dict[int, int], list[tuple[int, list[tuple[int, str]]]]]:
    """(findings that stay, {suppression id: findings dropped}, [(index in the kept list,
    [(id, condition)])] for the kept findings that conditional suppressions apply to)."""
    from glogarch.core.database import _dt_to_str
    if not rules:
        return findings, {}, []
    sup = Suppressor(rules, _dt_to_str(now))
    kept, hits, pending = [], {}, []
    for f in findings:
        rid = sup.match(server, f["detector"], str(f["entity"]))
        if rid is not None:
            hits[rid] = hits.get(rid, 0) + 1
            continue
        kept.append(f)
        if takes_condition(f["detector"]):
            conds = sup.conditions(server, f["detector"], str(f["entity"]))
            if conds:
                pending.append((len(kept) - 1, conds))
    return kept, hits, pending


def apply_suppressions(findings: list[dict], server: str, rules: list[dict],
                       now: datetime) -> tuple[list[dict], dict[int, int]]:
    """(findings that stay, {suppression id: findings dropped}); conditional suppressions are
    left to apply_conditions (they need a Graylog count)."""
    kept, hits, _ = split_suppressions(findings, server, rules, now)
    return kept, hits


async def apply_conditions(fetch, kept: list[dict], pending, time_from, time_to, min_count,
                           errors: list[str]) -> tuple[list[dict], dict[int, int], int]:
    """Counts what is left of each finding once its conditional suppressions take their events out
    (`fetch` as in engine.run_detectors; `min_count(detector)` = the detection's minimum).
    Returns (findings that stay, {suppression id: findings it acted on}, Graylog queries made)."""
    from glogarch.security.engine import build_query
    drop: set[int] = set()
    hits: dict[int, int] = {}
    queries = 0
    for n, (i, conds) in enumerate(pending):
        if n >= MAX_CONDITION_CHECKS:
            errors.append(f"known-benign conditions: only the first {MAX_CONDITION_CHECKS} findings were checked")
            break
        f = kept[i]
        m = f.get("metrics") or {}
        if "count" not in m:
            continue
        narrowed = build_query(f["query"], *[c for _, c in conds])
        try:
            queries += 1
            rows = await fetch(narrowed, f["entity_field"], (("count", None),), time_from, time_to, 10)
        except Exception as e:      # the finding stays as it was
            errors.append(f"known-benign condition {f['detector']}/{f['entity']}: {str(e)[:200]}")
            continue
        left = sum(int(r.get("count") or 0) for r in rows)
        total = int(m.get("count") or 0)
        if left >= total:
            continue                 # the conditions took nothing out
        for rid, _ in conds:
            hits[rid] = hits.get(rid, 0) + 1
        if left < max(1, int(min_count(f["detector"]) or 1)):
            drop.add(i)
            continue
        f["metrics"] = {**m, "count": left,
                        "known_benign": {"excluded": total - left, "rules": [rid for rid, _ in conds]}}
        f["query"] = narrowed
    return [f for i, f in enumerate(kept) if i not in drop], hits, queries
