# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Block list for firewalls (added 1.56): addresses a person approved, each with an end.

jt-glogarch never signs in to a firewall and stores no firewall password. It offers a plain text
list under a secret address; the firewall reads it (FortiGate threat feed, Palo Alto external
dynamic list, OPNsense / pfSense URL table alias) and a rule there does the blocking. OFF by default.

* Only a signed-in person puts an address on the list. The AI analysis may PROPOSE one, and the
  address comes from the incident the code opened, never from text the model wrote: log text that
  talks the model into naming an address cannot get that address proposed.
* Every entry ends (at most MAX_HOURS). The end is judged when the list is read, so it needs no
  job, but a firewall that cannot reach jt-glogarch keeps the list it read last.
* What must not be blocked is refused when an entry is made and left out again when the list is
  read, so an address protected later leaves the list by itself.
* The list is never empty: PAN-OS keeps its old entries when a list comes back empty, which would
  hold the last block after its end. PLACEHOLDER (documentation addresses, RFC 5737 / 3849) stays on.
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import re
import secrets
from datetime import datetime, timedelta

from glogarch.security.netset import NetSet, as_netset
from glogarch.utils.logging import get_logger

log = get_logger("security.blocking")

HOURS = (1, 24, 72, 168, 720, 2160)
MAX_HOURS = 2160
MAX_ACTIVE = 2000
MAX_LIST = 100                       # protected addresses, firewalls
MIN_PREFIX = {4: 24, 6: 48}
PROPOSAL_DAYS = 7                    # an unanswered proposal is no longer offered
QUIET_DAYS = 30                      # a rejected or released address is not proposed again this long
PLACEHOLDER = {4: "192.0.2.1", 6: "2001:db8::1"}
PUBLIC_DNS = ("1.1.1.1", "1.0.0.1", "8.8.8.8", "8.8.4.4", "9.9.9.9", "149.112.112.112", "208.67.222.222",
              "208.67.220.220", "168.95.1.1", "168.95.192.1", "101.101.101.101", "101.102.103.104",
              "2606:4700:4700::1111", "2606:4700:4700::1001", "2001:4860:4860::8888", "2001:4860:4860::8844",
              "2620:fe::fe", "2001:b000:168::1", "2001:de4::101", "2001:de4::102")
# an IPv4 address written inside IPv6: blocking it means blocking the translator
_EMBEDDED = tuple(ipaddress.ip_network(n) for n in ("2002::/16", "2001::/32", "64:ff9b::/96", "64:ff9b:1::/48"))
_SHARED4 = ipaddress.ip_network("100.64.0.0/10")
PATH = "/blocklist/"
_TOKEN = re.compile(r"[A-Za-z0-9_\-]{43}")


def parse_net(value) -> ipaddress.IPv4Network | ipaddress.IPv6Network:
    """An address or network as a network; ValueError says what is wrong with it."""
    v = str(value or "").strip()
    try:
        net = ipaddress.ip_network(v, strict=False)
    except ValueError:
        raise ValueError(f"Not an address or network: {v[:80]}")
    if net.version == 6 and net.prefixlen >= 96 and net.network_address.ipv4_mapped:
        net = ipaddress.ip_network(f"{net.network_address.ipv4_mapped}/{net.prefixlen - 96}", strict=False)
    return net


def text_of(net) -> str:
    return str(net.network_address) if net.num_addresses == 1 else str(net)


def normalize_list(values, too_many: str) -> list[str]:
    out: list[str] = []
    for v in values or []:
        if str(v).strip():
            s = text_of(parse_net(v))
            if s not in out:
                out.append(s)
    if len(out) > MAX_LIST:
        raise ValueError(too_many)
    return out


def _public(net) -> bool:
    for ip in (net.network_address, net.broadcast_address):
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved \
                or ip.is_unspecified or not ip.is_global:
            return False
    return not (net.version == 4 and net.overlaps(_SHARED4))


def _server_addresses(settings) -> list[str]:
    """Servers configured by address (a name is not looked up)."""
    from urllib.parse import urlsplit
    out = []
    for url in [*(x.url for x in settings.servers), *settings.opensearch.hosts]:
        try:
            host = urlsplit(url if "//" in url else "//" + url).hostname or ""
            out.append(str(ipaddress.ip_address(host)))
        except ValueError:
            log.debug("Server configured by name, not by address", url=url[:80])
    return out


class Guard:
    """What must stay reachable. Built once per request or read of the list."""

    def __init__(self, settings, db, requester: str = ""):
        from glogarch.security.known_benign import own_networks
        from glogarch.integrations.ipam import internal_networks
        sec = settings.security
        own = " is one of this site's own addresses"
        self.groups: list[tuple[str, NetSet]] = [
            (own, own_networks(settings)),
            (own, as_netset(internal_networks(settings, db))),
            (" is on the list of protected addresses", self._nets(sec.block_protected)),
            (" is a registered asset", self._nets(a["value"] for a in db.list_security_assets() if a["kind"] in ("ip", "cidr"))),
            (" is a public DNS server", self._nets(PUBLIC_DNS)),
            (" is a configured server", self._nets(_server_addresses(settings))),
            (" is a firewall that reads this list", self._nets(sec.block_readers)),
        ]
        if requester:
            self.groups.append((" is the address you are signed in from", self._nets([requester])))

    @staticmethod
    def _nets(values) -> NetSet:
        out = NetSet()
        for v in values:
            try:
                out.append(parse_net(v))
            except ValueError:
                log.debug("Protected entry not read", value=str(v)[:80])
        return out

    def why(self, net) -> str:
        """Why `net` must not be blocked; "" when it may."""
        if not _public(net):
            return f"{text_of(net)} is not a public address"
        if net.version == 6 and any(net.overlaps(n) for n in _EMBEDDED):
            return f"{text_of(net)} stands for an IPv4 address: block the IPv4 address instead"
        for what, nets in self.groups:
            n = nets.overlapping(net)
            if n is not None:
                if net.num_addresses > 1 and n != net:
                    return f"The network {net} contains {text_of(n)}. {text_of(n)}{what}"
                return f"{text_of(net)}{what}"
        return ""


def check(guard: Guard, value):
    """The network to block; ValueError when it must not be."""
    net = parse_net(value)
    if net.prefixlen < MIN_PREFIX[net.version]:
        raise ValueError(f"The network {net} is too wide (at most /{MIN_PREFIX[net.version]} for IPv{net.version})")
    why = guard.why(net)
    if why:
        raise ValueError(why)
    return net


def hours_of(value) -> int:
    try:
        h = int(value)
    except (TypeError, ValueError):
        h = 0
    if not 1 <= h <= MAX_HOURS:
        raise ValueError(f"The time must be 1 to {MAX_HOURS} hours")
    return h


def state(row: dict, now: datetime | None = None) -> str:
    """proposed | lapsed | active | expired | rejected | released | merged (a person blocked the address
    without answering the proposal). `lapsed` and `expired` are not stored."""
    from glogarch.security.runner import parse_db_ts
    now, s = now or datetime.utcnow(), row["status"]
    if s == "active" and (parse_db_ts(row["expires_at"]) or now) <= now:
        return "expired"
    if s == "proposed" and (parse_db_ts(row["created_at"]) or now) <= now - timedelta(days=PROPOSAL_DAYS):
        return "lapsed"
    return s


def waiting(db, now: datetime | None = None) -> list[dict]:
    return [r for r in db.list_blocks(status="proposed") if state(r, now) == "proposed"]


def held_back(guard: Guard, value: str) -> str:
    """Why an entry on the list is not given to the firewalls (protected after it was approved)."""
    try:
        return guard.why(parse_net(value))
    except ValueError as e:
        return str(e)


def published(settings, db, now: datetime | None = None) -> list:
    """The networks a firewall gets now; nothing while the feature is off."""
    if not settings.security.block_enabled:
        return []
    guard, nets = Guard(settings, db), []
    for r in db.active_blocks(now or datetime.utcnow()):
        if not held_back(guard, r["value"]):
            nets.append(parse_net(r["value"]))
    return sorted(nets, key=lambda n: (n.version, n))


def render(nets: list, version: int | None = None) -> str:
    """One address or network per line, no comments: the form every firewall reads."""
    want = (version,) if version else (4, 6)
    return "".join(f"{x}\n" for x in [PLACEHOLDER[v] for v in want] + [text_of(n) for n in nets if n.version in want])


# --- the secret address ---------------------------------------------------------------

def new_token() -> tuple[str, str]:
    """(token, what is stored)."""
    t = secrets.token_urlsafe(32)
    return t, token_hash(t)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def token_ok(settings, token: str) -> bool:
    want = settings.security.block_token_hash
    return bool(want and _TOKEN.fullmatch(token)) and hmac.compare_digest(token_hash(token), want)


def reader_ok(settings, addr: str) -> bool:
    """Whether this address may read the list (every address when none is named)."""
    nets = settings.security.block_readers
    if not nets:
        return True
    try:
        ip = parse_net(addr)
    except ValueError:
        return False
    return any(n.version == ip.version and ip.subnet_of(n) for n in Guard._nets(nets))


# --- proposals ------------------------------------------------------------------------

def propose(settings, db, inc: dict, row: dict) -> int | None:
    """After an AI analysis: a malicious verdict with high confidence proposes the incident's own external
    address. A person decides. Returns the proposal's id, None when there is nothing to propose."""
    sec = settings.security
    if not (sec.block_enabled and sec.block_ai_propose) or row.get("verdict") != "malicious" \
            or row.get("confidence") != "high" or inc.get("status") == "closed":
        return None
    now = datetime.utcnow()
    try:
        net = check(Guard(settings, db), inc["entity"])
    except ValueError as e:
        log.debug("Nothing to propose for the block list", incident=inc["id"], why=str(e))
        return None
    for s in db.list_suppressions():        # accepted here: not proposed, whatever the detection
        if s["entity"] != "*" and _in_force(s, now) and _covers(s["entity"], net):
            return None
    if db.block_known(text_of(net), now, now - timedelta(days=PROPOSAL_DAYS), now - timedelta(days=QUIET_DAYS)):
        return None
    reason = " ".join(str((row.get("result") or {}).get("summary") or "").split())[:500]
    bid = db.add_block({"value": text_of(net), "status": "proposed", "origin": "ai", "reason": reason,
                        "incident_id": inc["id"], "created_at": now, "created_by": row.get("model") or ""})
    db.audit("security_block_proposed", f"address={text_of(net)} incident={inc['id']} block={bid}", "AI analysis", "")
    return bid


def _in_force(suppression: dict, now: datetime) -> bool:
    from glogarch.core.database import _dt_to_str
    return not suppression.get("expires_at") or suppression["expires_at"] > _dt_to_str(now)


def _covers(entity: str, net) -> bool:
    """Whether a suppression's entity (an address, a network, a name) takes in part of `net`."""
    try:
        n = parse_net(entity)
    except ValueError:
        return False
    return n.version == net.version and n.overlaps(net)


def facts(settings, db, net) -> dict:
    """What is known here about an address, for the person who decides."""
    from glogarch.security.threat_intel import describe, matcher_for
    now, v = datetime.utcnow(), text_of(net)
    incs = db.entity_incidents(v, now - timedelta(days=90)) if net.num_addresses == 1 else []
    verdicts = db.latest_security_verdicts([i["id"] for i in incs])
    logins = db.entity_logins(v)[1] if net.num_addresses == 1 else []
    ti = matcher_for(settings, db)
    return {
        "incidents": len(incs), "open": sum(1 for i in incs if i["status"] != "closed"),
        "verdicts": sorted({str(x.get("verdict") if isinstance(x, dict) else x) for x in verdicts.values() if x}),
        "threat_intel": [t["name"] for t in describe(ti.match(v))] if ti and net.num_addresses == 1 else [],
        # someone signed in from there: an employee at home or on the road, or a stolen account
        "logins": [{"account": p["account"], "last_seen": p.get("last_seen")} for p in logins[:5]], "logins_total": len(logins),
        "accepted": [s["entity"] for s in db.list_suppressions()
                     if s["entity"] != "*" and _in_force(s, now) and _covers(s["entity"], net)][:5],
    }
