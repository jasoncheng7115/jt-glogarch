# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""A list of networks that answers "is this address inside one of them" without reading all of them.

A site may name thousands of its own addresses, and the question is asked for every row of an
analysis and every entry of the block list. The index holds one table per prefix length, so a
lookup costs one probe per distinct length."""
from __future__ import annotations

import ipaddress
from bisect import bisect_left


class NetSet(list):
    """ip_network objects (still a list, in the order given). Not to be changed once it was asked."""

    _index = None

    def _built(self) -> tuple[dict, dict]:
        idx = self._index
        if idx is None:
            by_len: dict[int, dict[int, dict[int, object]]] = {4: {}, 6: {}}
            starts: dict[int, list] = {4: [], 6: []}
            for n in self:
                first = int(n.network_address)
                by_len[n.version].setdefault(n.prefixlen, {}).setdefault(first, n)
                starts[n.version].append((first, n))
            for v in starts:
                starts[v].sort(key=lambda x: x[0])
            idx = self._index = (by_len, {v: ([a for a, _ in s], [n for _, n in s]) for v, s in starts.items()})
        return idx

    def holding(self, version: int, value: int, longest: int | None = None):
        """The network holding this address (as a number), or None; `longest` = widest-to-this length only."""
        if not self:
            return None
        bits = 32 if version == 4 else 128
        for plen, table in self._built()[0][version].items():
            if longest is not None and plen > longest:
                continue
            hit = table.get((value >> (bits - plen)) << (bits - plen))
            if hit is not None:
                return hit
        return None

    def has(self, ip) -> bool:
        """Whether an ip_address is inside one of the networks."""
        return self.holding(ip.version, int(ip)) is not None

    def overlapping(self, net):
        """A network of the list that shares addresses with `net` (holds it, or lies inside it), or None."""
        first = int(net.network_address)
        hit = self.holding(net.version, first, net.prefixlen)
        if hit is not None or not self:
            return hit
        at, nets = self._built()[1][net.version]
        i = bisect_left(at, first)
        return nets[i] if i < len(at) and at[i] <= int(net.broadcast_address) else None


def as_netset(nets) -> NetSet:
    return nets if isinstance(nets, NetSet) else NetSet(nets or [])


def merged(nets, widest: dict[int, int]) -> list:
    """The same addresses in as few networks as possible, none wider than `widest[version]`, in the
    order the first entry of each was given."""
    nets = list(nets)
    small = NetSet()
    for v in (4, 6):
        for n in ipaddress.collapse_addresses(x for x in nets if x.version == v):
            small.extend(n.subnets(new_prefix=widest[v]) if n.prefixlen < widest[v] else [n])
    out: dict = {}
    for n in nets:
        out.setdefault(small.holding(n.version, int(n.network_address)))
    return list(out)
