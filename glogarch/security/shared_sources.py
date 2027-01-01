# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Addresses that stand for many people, not for one attacker (1.66).

A web request that came through a content delivery network carries the network's address unless the
server writes down the real client. Judging that address, or blocking it, is about everybody behind it.
The ranges are the ones Cloudflare publishes (https://www.cloudflare.com/ips/, read 2026-12-31).
"""
from __future__ import annotations

import ipaddress

from glogarch.security.netset import as_netset

CDN_RANGES = tuple(ipaddress.ip_network(n) for n in (
    "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "104.16.0.0/13", "104.24.0.0/14", "108.162.192.0/18",
    "131.0.72.0/22", "141.101.64.0/18", "162.158.0.0/15", "172.64.0.0/13", "173.245.48.0/20", "188.114.96.0/20",
    "190.93.240.0/20", "197.234.240.0/22", "198.41.128.0/17",
    "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32", "2405:b500::/32", "2405:8100::/32", "2a06:98c0::/29",
    "2c0f:f248::/32"))
_CDN = as_netset(list(CDN_RANGES))
_DNS = None


def _dns():
    global _DNS
    if _DNS is None:
        from glogarch.security.blocking import PUBLIC_DNS
        _DNS = frozenset(ipaddress.ip_address(a) for a in PUBLIC_DNS)
    return _DNS


def shared_kind(value) -> str:
    """'dns' | 'cdn' | '' for an address."""
    try:
        ip = ipaddress.ip_address(str(value or "").strip())
    except ValueError:
        return ""
    if ip in _dns():
        return "dns"
    return "cdn" if _CDN.has(ip) else ""
