# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""The networks an account usually signs in from (added 1.68).

A phone or a home line gets another address every few days, so "a source this account has not used" is
true again and again for the same person in the same place. The addresses of one provider's region
share their first 16 bits (IPv6: 32). A new address in a network the account was already signing in
from a week earlier, from another address, is still reported, as low and with the network named; a
network that is new as well stays medium. An attacker on the same provider looks the same, which is
why it is reported at all.
"""
from __future__ import annotations

import ipaddress
from datetime import datetime, timedelta

from glogarch.security.engine import is_external

BEFORE_DAYS = 7         # an attacker's own first login must not make the next one usual
WITHIN_DAYS = 90        # not used for longer: no longer where the account usually is


def network_of(source: str) -> str | None:
    """The provider region of a public address, None for anything else."""
    if is_external(str(source)) is not True:
        return None
    ip = ipaddress.ip_address(str(source).strip())
    return str(ipaddress.ip_network(f"{ip}/{16 if ip.version == 4 else 32}", strict=False))


def usual_networks(db, server: str, account: str, sources: list[str], when: datetime) -> list[str]:
    """The networks of `sources` when the account was using every one of them from another address before
    `when`; [] when one of them is new to it, or when there is no public address among them."""
    from glogarch.core.database import _dt_to_str
    want = {n for n in map(network_of, sources) if n}
    if not want:
        return []
    known = {network_of(s) for s, first, last in db.account_sources(server, account)
             if s not in sources and first <= _dt_to_str(when - timedelta(days=BEFORE_DAYS))
             and last >= _dt_to_str(when - timedelta(days=WITHIN_DAYS))}
    return sorted(want) if want <= known else []
