# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""What this site has said is its own or known and accepted (1.41), told to the AI.

Two sources, both kept by the administrators:
* `security.own_addresses`: the site's own public addresses or networks;
* the suppression list (sec_suppressions): a detection on an entity, optionally only the
  events matching a condition, with the reason it is accepted.

The detectors use them before an incident exists (runner + suppress.py). The AI reads logs
on its own (chat, scheduled questions) or judges an incident: without this list it calls the
site's own WireGuard an infection. Here the list becomes a note for the chat's system prompt,
evidence for an incident analysis, and a check for a scheduled question's notification.
"""
from __future__ import annotations

import ipaddress
import re
from datetime import datetime

from glogarch.security.netset import NetSet, merged
from glogarch.utils.logging import get_logger

log = get_logger("security.known_benign")

MAX_OWN = 10_000                # after adjacent entries were merged
MAX_OWN_INPUT = 100_000         # entries read from one save
MAX_OWN_NOTE = 50               # named in a chat's system prompt; the rest are marked in each result
MAX_RULES_NOTE = 40
MAX_NOTE_CHARS = 6000
MAX_REASON_NOTE = 200


_own: tuple = ((), NetSet())     # the last list read and its networks (one per process: one configuration)


def own_networks(settings) -> NetSet:
    """security.own_addresses as networks; an unreadable entry is skipped (validated on save).
    Kept until the setting changes: thousands of entries take longer to read than to compare."""
    global _own
    key = tuple((getattr(getattr(settings, "security", None), "own_addresses", None) or []))
    if not key:
        return NetSet()
    have = _own
    if have[0] == key:
        return have[1]
    out = NetSet()
    for v in key:
        try:
            out.append(ipaddress.ip_network(str(v).strip(), strict=False))
        except ValueError:
            log.warning("Own address ignored", value=str(v)[:80])
    _own = (key, out)
    return out


def normalize_own(values) -> list[str]:
    """The stored form of security.own_addresses: canonical, de-duplicated, adjacent and
    contained entries merged into networks, at most MAX_OWN of them. Raises ValueError naming the first bad entry; a network wider than a suppression may be
    (/16 IPv4, /32 IPv6) is refused for the same reason."""
    from glogarch.security.suppress import MIN_PREFIX
    nets: dict = {}
    for v in values or []:
        v = str(v).strip()
        if not v:
            continue
        try:
            net = ipaddress.ip_network(v, strict=False)
        except ValueError:
            raise ValueError(f"Not an address or network: {v[:80]}")
        if net.prefixlen < MIN_PREFIX[net.version]:
            raise ValueError(f"The network {net} is too wide (at most /{MIN_PREFIX[net.version]} for IPv{net.version})")
        nets.setdefault(net)
        if len(nets) > MAX_OWN_INPUT:
            raise ValueError(f"At most {MAX_OWN} own addresses")
    out = merged(nets, MIN_PREFIX)
    if len(out) > MAX_OWN:
        raise ValueError(f"At most {MAX_OWN} own addresses")
    return [_text(n) for n in out]


def _text(net) -> str:
    return str(net.network_address) if net.num_addresses == 1 else str(net)


_ADDR = re.compile(r"(?<![\w.:])(?:\d{1,3}(?:\.\d{1,3}){3}|[0-9A-Fa-f]{0,4}(?::[0-9A-Fa-f]{0,4}){2,7})(?![\w:])")


def own_in_result(settings, text: str) -> str:
    """One line naming the site's own addresses found in a lookup's result; "" when there are none, or
    when the list is short enough to be in the system prompt already (chat_note)."""
    nets = own_networks(settings)
    if len(nets) <= MAX_OWN_NOTE:
        return ""
    seen: dict[str, None] = {}
    for m in _ADDR.finditer(text or ""):
        ip = _as_address(m.group(0))
        if ip and ip not in seen and nets.has(ipaddress.ip_address(ip)):
            seen[ip] = None
    if not seen:
        return ""
    more = f" and {len(seen) - MAX_OWN_NOTE} more" if len(seen) > MAX_OWN_NOTE else ""
    return ("Of the addresses in this result, these are this site's own public addresses: "
            + ", ".join(list(seen)[:MAX_OWN_NOTE]) + more)


def active_rules(db, server: str | None = None, now: datetime | None = None) -> list[dict]:
    """Suppressions in force (not expired), for `server` (and those for every server)."""
    from glogarch.core.database import _dt_to_str
    now_s = _dt_to_str(now or datetime.utcnow())
    out = []
    for r in db.list_suppressions():
        exp = r.get("expires_at")
        if exp and exp <= now_s:
            continue
        if server is not None and r.get("server") not in ("", server):
            continue
        out.append(r)
    return out


def _rule_line(r: dict) -> str:
    det = "every detection" if r["detector"] == "*" else r["detector"]
    ent = "any entity" if r["entity"] == "*" else r["entity"]
    line = f"- {det}; {ent}"
    if (r.get("condition") or "").strip():
        line += f"; only events matching: {r['condition'].strip()}"
    reason = " ".join(str(r.get("reason") or "").split())[:MAX_REASON_NOTE]
    if reason:
        line += f"; reason: {reason}"
    return line


def chat_note(settings, db, server_name: str) -> str:
    """The system-prompt note for a chat or scheduled question; "" when the site has none."""
    try:
        own = [str(n) for n in own_networks(settings)]
        rules = active_rules(db, server_name) if db is not None else []
    except Exception as e:      # the answer goes on without it
        log.warning("Known-benign note skipped", error=str(e)[:200])
        return ""
    if not own and not rules:
        return ""
    lines = ["Known and accepted at this site (kept by its administrators). When results show activity that "
             "matches an entry below, say that it is known and accepted, with the reason, instead of reporting "
             "it as an attack, an infection or a finding to act on. Still report everything else, including other "
             "activity of the same addresses that the entry does not describe. Never invent an entry."]
    if own:
        lines.append("This site's own public addresses (traffic from or to them is the site's own, not an outside "
                     "attacker's): " + ", ".join(own[:MAX_OWN_NOTE]))
        if len(own) > MAX_OWN_NOTE:
            lines.append(f"Only {MAX_OWN_NOTE} of {len(own)} entries are named here. An address that is not named may "
                         "still be the site's own: each lookup result says which of its addresses are.")
    if rules:
        lines.append("Accepted detections (detection; entity; condition; reason):")
        for r in rules[:MAX_RULES_NOTE]:
            lines.append(_rule_line(r))
        if len(rules) > MAX_RULES_NOTE:
            lines.append(f"- ... {len(rules) - MAX_RULES_NOTE} more not listed")
    note = "\n".join(lines)
    return note if len(note) <= MAX_NOTE_CHARS else note[:MAX_NOTE_CHARS].rsplit("\n", 1)[0] + "\n- ..."


def for_incident(settings, db, inc: dict) -> dict | None:
    """Evidence for an incident analysis: the rules that apply to this incident (its server,
    detection and entity, or any entity with a condition), whether the entity is one of the
    site's own addresses, and what the conditions already took out (metrics.known_benign)."""
    from glogarch.security.suppress import _entity_covers
    out: dict = {}
    ent = str(inc.get("entity") or "")
    try:
        nets = own_networks(settings)
        ip = ipaddress.ip_address(ent) if ent else None
    except ValueError:
        ip = None
    if ip is not None and nets.has(ip):
        out["entity_is_own_address"] = True
    if nets:
        out["own_addresses"] = [str(n) for n in nets[:20]]
        if len(nets) > 20:
            out["own_addresses_total"] = len(nets)       # only the first 20 are named
    try:
        rules = [r for r in active_rules(db, inc.get("server", ""))
                 if r["detector"] in (inc.get("detector"), "*")
                 and (r["entity"] == "*" and (r.get("condition") or "").strip() or _entity_covers(r["entity"], ent))]
    except Exception as e:
        log.warning("Known-benign rules not read", error=str(e)[:200])
        rules = []
    if rules:
        out["accepted"] = [{"entity": r["entity"], "condition": (r.get("condition") or "").strip(),
                            "reason": " ".join(str(r.get("reason") or "").split())[:MAX_REASON_NOTE]}
                           for r in rules[:10]]
    kb = (inc.get("metrics") or {}).get("known_benign")
    if kb:
        out["events_already_excluded"] = kb.get("excluded")
    return out or None


_FIELD_PREFIX = re.compile(r"^[A-Za-z_@][\w.@-]*:")


def condition_addresses(cond: str) -> set[str]:
    """The addresses a condition names (`source_ip:1.2.3.4`, `"2001:db8::1"`), canonical."""
    out = set()
    for tok in re.split(r'[\s()"\[\]{}]+', cond or ""):
        tok = _FIELD_PREFIX.sub("", tok.replace("\\:", ":"), count=1)
        ip = _as_address(tok) or _as_address(tok.rstrip(",;"))
        if ip:
            out.add(ip)
    return out


def _as_address(tok: str) -> str | None:
    """`tok` as a canonical address, or None (most tokens of a query are not addresses)."""
    try:
        return str(ipaddress.ip_address(tok))
    except ValueError:
        return None


def answer_is_known(settings, db, server_name: str, addresses: set[str]) -> bool:
    """Every address the answer names is the site's own, inside a suppression's entity, or named
    in a suppression's condition. False when the answer names no address."""
    from glogarch.security.suppress import _entity_covers
    if not addresses:
        return False
    nets = own_networks(settings)
    rules = active_rules(db, server_name) if db is not None else []
    named: set[str] = set()
    for r in rules:
        named |= condition_addresses(str(r.get("condition") or ""))
    for a in addresses:
        try:
            ip = ipaddress.ip_address(a)
        except ValueError:
            return False
        if nets.has(ip):
            continue
        if str(ip) in named or any(_entity_covers(r["entity"], str(ip)) for r in rules):
            continue
        return False
    return True
