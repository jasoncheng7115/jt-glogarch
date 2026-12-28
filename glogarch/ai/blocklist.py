# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Addresses and domains an AI answer names -> a file a firewall imports.

Only a file: nothing is sent to a device. The site's own addresses, private ones and very wide networks
are never offered; the user picks from the rest, each with what is known about it (on a threat-intel
list, on an accepted suppression, a public service). The server builds the file from the same list
again, so a value the answer does not name cannot get into it.
"""
from __future__ import annotations

import csv
import hashlib
import io
import ipaddress
import re

from glogarch.ai.false_positive import addresses, answer_text

FORMATS = ("fortigate", "pfsense", "plain", "csv")
MAX_ITEMS = 60
MAX_DOMAINS = 40
MIN_PREFIX = {4: 16, 6: 32}         # a wider network is not offered
_GROUP = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,59}")

# resolvers and similar that many hosts use: blocking one cuts off more than an attacker
SHARED = {"1.1.1.1": "Cloudflare DNS", "1.0.0.1": "Cloudflare DNS", "8.8.8.8": "Google DNS", "8.8.4.4": "Google DNS",
          "9.9.9.9": "Quad9 DNS", "149.112.112.112": "Quad9 DNS", "208.67.222.222": "OpenDNS",
          "208.67.220.220": "OpenDNS", "168.95.1.1": "HiNet DNS", "168.95.192.1": "HiNet DNS",
          "101.101.101.101": "TWNIC Quad101", "101.102.103.104": "TWNIC Quad101",
          "2606:4700:4700::1111": "Cloudflare DNS", "2001:4860:4860::8888": "Google DNS"}

_DOMAIN = re.compile(r"(?<![\w.@/\\-])((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.){1,8}([a-z]{2,24}|xn--[a-z0-9-]{2,59}))"
                     r"(?![\w-])(?!\.\w)", re.I)
# generic top-level domains seen in practice; every two-letter one is a country's. File names and field
# names (auth.log, event.action, app.py) end in something that is neither, or in _NOT_TLD
_GTLD = {"com", "net", "org", "info", "biz", "edu", "gov", "mil", "int", "name", "pro", "mobi", "asia", "xyz", "top",
         "site", "online", "store", "shop", "club", "icu", "live", "vip", "work", "life", "world", "today", "space",
         "website", "fun", "tech", "cloud", "app", "dev", "page", "blog", "link", "click", "buzz", "rest", "bar",
         "cyou", "monster", "quest", "sbs", "cfd", "lol", "win", "bid", "loan", "date", "download", "stream", "review",
         "trade", "party", "science", "racing", "cricket", "accountant", "faith", "men", "gdn", "zip", "mov", "host",
         "press", "email", "support", "digital", "network", "systems", "services", "solutions", "agency", "media",
         "news", "ltd", "group", "company", "center", "help", "wiki", "ink", "red", "pink", "blue", "ooo", "kim"}
_NOT_TLD = {"py", "js", "so", "md", "db", "gz", "ps", "rs", "id", "ip", "os"}


class BlocklistError(ValueError):
    """Why no file can be made."""


def refang(text: str) -> str:
    """1.2.3[.]4, evil[.]com, hxxp://… as they are meant."""
    text = re.sub(r"\[\.\]|\(\.\)|\[dot\]", ".", text, flags=re.I)
    return re.sub(r"\bhxxp", "http", text, flags=re.I)


def domains(text: str) -> list[str]:
    out: list[str] = []
    for m in _DOMAIN.finditer(re.sub(r"\bhttps?://", " ", text, flags=re.I)):
        name, tld = m.group(1).lower(), m.group(2).lower()
        if tld in _NOT_TLD or not (len(tld) == 2 or tld in _GTLD or tld.startswith("xn--")):
            continue
        if name not in out:
            out.append(name)
    return out[:MAX_DOMAINS]


def candidates(message: dict, own: list, rules: list[dict], matcher=None) -> dict:
    """{items: [{value, kind: ip|network|domain, feeds, known, shared}], left_out: [{value, why}]}."""
    from glogarch.security.netset import as_netset
    from glogarch.security.suppress import _entity_covers
    text = refang(answer_text(message))
    items, left = [], []
    own = as_netset(own)
    for v in addresses(text):
        net = ipaddress.ip_network(v, strict=False)
        why = ""
        if own.overlapping(net) is not None:
            why = "own"
        elif not (net.network_address.is_global and net.broadcast_address.is_global):
            why = "internal"
        elif net.prefixlen < MIN_PREFIX[net.version]:
            why = "wide"
        if why:
            left.append({"value": v, "why": why})
            continue
        single = "/" not in v
        items.append({"value": v, "kind": "ip" if single else "network",
                      "feeds": matcher.match(v) if matcher and single else [],
                      "known": any(_entity_covers(r.get("entity") or "", v) for r in rules),
                      "shared": SHARED.get(v, "")})
    items += [{"value": d, "kind": "domain", "feeds": [], "known": any(str(r.get("entity") or "").lower() == d for r in rules),
               "shared": ""} for d in domains(text)]
    # on a list first, then as the answer names them; accepted ones and public services last
    items.sort(key=lambda x: (bool(x["known"] or x["shared"]), not x["feeds"]))
    return {"items": items[:MAX_ITEMS], "left_out": left[:MAX_ITEMS]}


def _fg_name(value: str) -> str:
    name = "jt-" + value.replace("/", "_")
    return name if len(name) <= 79 else name[:68] + "-" + hashlib.sha256(value.encode()).hexdigest()[:10]


def _fortigate(items: list[dict], group: str, note: str) -> str:
    v4 = [x for x in items if x["kind"] != "domain" and ":" not in x["value"]]
    v6 = [x for x in items if x["kind"] != "domain" and ":" in x["value"]]
    fq = [x for x in items if x["kind"] == "domain"]
    out = [f"# {note}", "# FortiGate CLI script: address objects and a group. The group is not used by any policy yet."]

    def objects(table: str, rows: list[dict], line):
        out.append(f"config firewall {table}")
        for x in rows:
            out.extend([f'    edit "{_fg_name(x["value"])}"', *["        " + s for s in line(x["value"])],
                        f'        set comment "{note}"', "    next"])
        out.append("end")

    def group_of(table: str, name: str, rows: list[dict]):
        out.extend([f"config firewall {table}", f'    edit "{name}"',
                    "        set member " + " ".join(f'"{_fg_name(x["value"])}"' for x in rows),
                    f'        set comment "{note}"', "    next", "end"])

    def subnet(v):
        n = ipaddress.ip_network(v, strict=False)
        return [f"set subnet {n.network_address} {n.netmask}"]
    if v4 or fq:
        objects("address", v4 + fq, lambda v: subnet(v) if not re.search(r"[a-z]", v)
                else ["set type fqdn", f'set fqdn "{v}"'])
        group_of("addrgrp", group, v4 + fq)
    if v6:
        objects("address6", v6, lambda v: [f"set ip6 {ipaddress.ip_network(v, strict=False)}"])
        group_of("addrgrp6", group + "-v6", v6)
    return "\n".join(out) + "\n"


def render(items: list[dict], fmt: str, group: str, note: str) -> tuple[str, str, int]:
    """(file name, content, items the format cannot hold)."""
    group = str(group or "").strip()
    if not _GROUP.fullmatch(group):
        raise BlocklistError("The name may hold letters, digits, dot, underscore and hyphen (at most 60)")
    if fmt not in FORMATS:
        raise BlocklistError("Unknown file format")
    if not items:
        raise BlocklistError("Pick at least one address or domain")
    note = re.sub(r"[^A-Za-z0-9 .:_/-]", "", note)[:200]
    if fmt == "fortigate":
        return f"{group}.conf", _fortigate(items, group, note), 0
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\r\n")
        w.writerow(["type", "value", "threat_lists", "source"])
        for x in items:
            w.writerow([x["kind"], x["value"], " ".join(x["feeds"]), note])
        return f"{group}.csv", buf.getvalue(), 0
    if fmt == "pfsense":
        # Firewall > Aliases > Import: one address or network per line, then its description
        keep = [x for x in items if x["kind"] != "domain"]
        if not keep:
            raise BlocklistError("This format holds addresses only; pick at least one address")
        return f"{group}-pfsense.txt", "".join(f"{x['value']} {note}\n" for x in keep), len(items) - len(keep)
    return f"{group}.txt", "".join(x["value"] + "\n" for x in items), 0
