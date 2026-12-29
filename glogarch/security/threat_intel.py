# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Threat-intelligence lists (added 1.28): known-bad addresses from public feeds.

OFF by default. When on, a few well-known public lists are DOWNLOADED (nothing
about this site is sent anywhere) about once a day and kept in the DB. An
incident whose source address is on a list is marked with it, scores higher
in the risk ranking, and the AI analysis is told. Enrichment only: being on a
list is a reason to look, not proof (Tor exits carry ordinary users too).

The feeds are a fixed list in this file (no URL comes from the page, so the
download cannot be pointed at an internal service). Each feed's own terms of
use apply.

A site's own MISP is one more list since 1.61 (`integrations/misp.py`), with its own switch and
its own schedule. It also names domains and file hashes, which the public lists here do not.
"""
from __future__ import annotations

import asyncio
import ipaddress
import json

import httpx

from glogarch.archive.ioc_index import names_of
from glogarch.utils.logging import get_logger

log = get_logger("security.ti")

FEEDS: dict[str, dict] = {
    # One feed, two files since 1.41: Spamhaus publishes DROP as JSON lines per address family and
    # says the old text file will be retired; a site that had DROP selected gets the IPv6 list too.
    "spamhaus_drop": {
        "name": "Spamhaus DROP", "url": "https://www.spamhaus.org/drop/drop_v4.json", "kind": "drop_json",
        "more_urls": ("https://www.spamhaus.org/drop/drop_v6.json",),
        "about": "networks hijacked or leased by spammers and cyber-criminals ('do not route or peer')"},
    "tor_exit": {
        "name": "Tor exit nodes", "url": "https://check.torproject.org/torbulkexitlist", "kind": "ip",
        "about": "Tor exit relays: the real origin of the traffic is hidden (also used by ordinary users)"},
    "feodo": {
        "name": "abuse.ch Feodo Tracker", "url": "https://feodotracker.abuse.ch/downloads/ipblocklist.txt", "kind": "ip",
        "about": "botnet command-and-control servers (Dridex, Emotet, QakBot and similar)"},
    # 1.41, measured 2026-12-14 (direct 200, no key, terms allow this use): not selected by default
    "cins": {
        "name": "CINS Army", "url": "https://cinsscore.com/list/ci-badguys.txt", "kind": "ip",
        "about": "addresses CINS sensors saw attacking (scans, brute force, exploits) with a poor score"},
    "blocklist_de": {
        "name": "blocklist.de", "url": "https://lists.blocklist.de/lists/all.txt", "kind": "ip",
        "about": "addresses reported for attacks (SSH, mail, web, FTP) in the last 48 hours"},
    "et_compromised": {
        "name": "Emerging Threats compromised hosts", "kind": "ip",
        "url": "https://rules.emergingthreats.net/blockrules/compromised-ips.txt",
        "about": "hosts known to be compromised and seen attacking (mostly SSH brute force)"},
    # 1.41, measured 2026-12-14, not selected by default. IPsum level 4 = listed by at least 4 of
    # the 30+ public lists it combines (its own repository: Unlicense; some sources carry their
    # own terms). C2IntelFeeds = possible Cobalt Strike servers of the last 30 days, a CSV
    # (`ip,ioc`); its repository states no licence.
    "ipsum": {
        "name": "IPsum (level 4)", "kind": "ip",
        "url": "https://raw.githubusercontent.com/stamparm/ipsum/master/levels/4.txt",
        "about": "addresses listed by at least 4 of the 30+ public blocklists IPsum combines (those lists have their own terms)"},
    "c2intel": {
        "name": "C2IntelFeeds", "kind": "ip",
        "url": "https://raw.githubusercontent.com/drb-ra/C2IntelFeeds/master/feeds/IPC2s-30day.csv",
        "about": "possible Cobalt Strike command-and-control servers seen in the last 30 days (its author states no licence)"},
}
# not in FEEDS: it is not downloaded by `refresh`, and not one of the boxes to tick
MISP = {"name": "MISP", "about": "indicators from the MISP server of this organisation"}
_ORDER = (*FEEDS, "misp")
DEFAULT_FEEDS = ("spamhaus_drop", "tor_exit", "feodo")
MAX_BYTES = 5 * 1024 * 1024
MAX_ENTRIES = 200_000
TI_MULT = 2.0
# the widest network a feed line may name: one broken or hostile line such as 0.0.0.0/0
# must not mark every address as listed (Spamhaus DROP's widest entries are far narrower)
MIN_PREFIX = {4: 8, 6: 16}
# a list that shrinks to under this share of a sizable previous list is taken for a broken
# download: the previous list is kept and the feed shows the error
SHRINK_KEEP = 0.1
SHRINK_MIN_PREVIOUS = 100
DOWNLOAD_DEADLINE_SEC = 120


def _json_cidr(line: str) -> str | None:
    """`cidr` of one JSON line of a Spamhaus DROP file; None for its metadata line or anything else."""
    line = line.strip()
    if not line.startswith("{"):
        return None
    try:
        obj = json.loads(line)
    except ValueError:
        return None
    v = obj.get("cidr") if isinstance(obj, dict) else None
    return v if isinstance(v, str) else None


def parse_feed(text: str, kind: str) -> list[str]:
    """One entry per line; `#` and `;` start comments; the first token (up to a comma) is the
    address or network (kind `ip` / `cidr`), or the `cidr` of a JSON line (`drop_json`).
    Anything that does not parse is skipped (counted by the caller)."""
    out, skipped = [], 0
    for ln in text.splitlines():
        if kind == "drop_json":
            tok = _json_cidr(ln)
            if tok is None:
                continue                # the metadata line, or not an entry
        else:
            ln = ln.split("#", 1)[0].split(";", 1)[0].strip()
            if not ln:
                continue
            tok = ln.split()[0].split(",", 1)[0]     # a CSV feed: the address is the first column
        try:
            v = (ipaddress.ip_network(tok, strict=False) if kind in ("cidr", "drop_json")
                 else ipaddress.ip_address(tok))
        except ValueError:
            skipped += 1
            continue
        # public addresses only, and no network wider than MIN_PREFIX (0.0.0.0/0, ::/0, 10.0.0.0/8 ...)
        if (not v.is_global) or (kind != "ip" and v.prefixlen < MIN_PREFIX[v.version]):
            skipped += 1
            continue
        out.append(str(v))
        if len(out) >= MAX_ENTRIES:
            break
    if skipped:
        log.debug("Threat-intel feed lines skipped", kind=kind, skipped=skipped)
    return out


async def download(feed_id: str, client: httpx.AsyncClient | None = None) -> list[str]:
    feed = FEEDS[feed_id]
    own = client is None
    # no redirects: a feed host that started redirecting could point the download at an
    # internal address (all three answer 200 directly, measured 2026-11-20)
    client = client or httpx.AsyncClient(timeout=30, follow_redirects=False,
                                         headers={"User-Agent": "jt-glogarch threat-intel"})
    async def fetch(url: str) -> bytes:
        # streamed with the cap applied per chunk (r.content held the whole, possibly
        # decompressed, body before the size was checked)
        async with client.stream("GET", url) as r:
            r.raise_for_status()
            buf = bytearray()
            async for chunk in r.aiter_bytes():
                buf += chunk
                if len(buf) > MAX_BYTES:
                    raise ValueError(f"feed larger than {MAX_BYTES // (1024 * 1024)} MB")
            return bytes(buf)
    try:
        entries: list[str] = []
        # every file of the feed must arrive: a half list would replace the whole one
        for url in (feed["url"], *feed.get("more_urls", ())):
            try:   # httpx's timeout is per read: a host trickling bytes must not hold the refresh forever
                body = await asyncio.wait_for(fetch(url), DOWNLOAD_DEADLINE_SEC)
            except asyncio.TimeoutError:
                raise ValueError(f"feed download took longer than {DOWNLOAD_DEADLINE_SEC} s")
            got = parse_feed(body.decode("utf-8", "replace"), feed["kind"])
            if not got:
                raise ValueError("feed held no usable entries")
            entries += got
        return entries[:MAX_ENTRIES]
    finally:
        if own:
            await client.aclose()


async def refresh(db, feeds: list[str] | tuple[str, ...]) -> dict:
    """Downloads the given feeds; a feed that fails keeps its previous entries."""
    out = {}
    for fid in feeds:
        if fid not in FEEDS:
            continue
        try:
            entries = await download(fid)
            prev = int((db.ti_status().get(fid) or {}).get("count") or 0)
            if prev >= SHRINK_MIN_PREVIOUS and len(entries) < prev * SHRINK_KEEP:
                raise ValueError(f"the feed shrank from {prev} to {len(entries)} entries; "
                                 "the previous list is kept")
            db.replace_ti_feed(fid, entries)
            out[fid] = {"count": len(entries), "error": ""}
        except Exception as e:
            err = str(e)[:300]
            db.record_ti_error(fid, err)
            out[fid] = {"count": None, "error": err}
            log.warning("Threat-intel feed refresh failed", feed=fid, error=err)
    return out


def info(feed_id: str) -> dict:
    """Name and description of a list; one that is no longer known keeps its id as its name."""
    return MISP if feed_id == "misp" else FEEDS.get(feed_id) or {"name": feed_id, "about": ""}


def active_feeds(settings) -> list[str]:
    """The lists compared with right now: the ticked public ones, and MISP when it is connected."""
    from glogarch.integrations.misp import ready
    cfg = settings.security
    out = [f for f in cfg.ti_feeds if f in FEEDS] if getattr(cfg, "ti_enabled", False) else []
    return out + ["misp"] if ready(getattr(settings, "misp", None)) else out


class Matcher:
    """Address, domain or file hash -> the feeds listing it. Built from the DB entries of the active feeds."""

    _CACHE_MAX = 20_000

    def __init__(self, entries: dict[str, list[str]], events_of=None, event_url: str = ""):
        self.ips: dict[str, set[str]] = {}
        self.names: dict[str, str] = {}         # lower-case text -> domain | hash (MISP only)
        self._events_of, self._event_url = events_of, event_url
        # networks indexed by (version, prefix length) -> {network address as int: feeds}:
        # a lookup is one dict probe per distinct prefix length, not a scan of every
        # network (2.4 ms a match with 1,500 networks, measured by a review)
        self.nets: dict[tuple[int, int], dict[int, set[str]]] = {}
        self._cache: dict[str, list[str]] = {}
        for fid, vals in entries.items():
            if FEEDS.get(fid, {}).get("kind") in ("cidr", "drop_json"):
                for v in vals:
                    net = ipaddress.ip_network(v)
                    self.nets.setdefault((net.version, net.prefixlen), {}).setdefault(
                        int(net.network_address), set()).add(fid)
            elif fid == "misp":
                for v in vals:
                    self._add_any(fid, v)
            else:
                for v in vals:
                    self.ips.setdefault(v, set()).add(fid)

    def _add_any(self, fid: str, v: str) -> None:
        """One MISP value; its form says what it is."""
        if "/" in v:
            net = ipaddress.ip_network(v)
            self.nets.setdefault((net.version, net.prefixlen), {}).setdefault(int(net.network_address), set()).add(fid)
        elif ":" in v or v.replace(".", "").isdigit() and v.count(".") == 3:
            self.ips.setdefault(v, set()).add(fid)
        else:
            self.names[v] = "domain" if "." in v else "hash"

    def __bool__(self) -> bool:
        return bool(self.ips or self.nets or self.names)

    def _listed_forms(self, text: str) -> list[str]:
        """The listed names a domain, URL or file hash falls under (a listed domain covers what is below it)."""
        low = text.lower()
        if not self.names or len(low) > 2048:
            return []
        if low in self.names:
            return [low]
        return [n for n in names_of(low) if self.names.get(n) == "domain"]

    def _listed_nets(self, ip) -> list[str]:
        n, bits = int(ip), ip.max_prefixlen
        out = [str(ip)]
        for (ver, plen), table in self.nets.items():
            if ver == ip.version and "misp" in table.get(base := (n >> (bits - plen)) << (bits - plen), ()):
                out.append(str(ipaddress.ip_network((base, plen))))
        return out

    def describe(self, entity: str) -> list[dict]:
        """`describe()` of the lists naming this value, with the MISP events that do."""
        out = describe(self.match(entity))
        for d in out:
            if d["id"] == "misp" and self._events_of:
                try:
                    values = self._listed_nets(ipaddress.ip_address(str(entity).strip()))
                except ValueError:
                    values = self._listed_forms(str(entity).strip())
                d["events"] = [{**e, "url": f"{self._event_url}/events/view/{e['id']}"} for e in self._events_of(values)[:5]]
        return out

    def match(self, entity: str) -> list[str]:
        key = str(entity).strip()
        hit = self._cache.get(key)
        if hit is not None:
            return list(hit)
        try:
            ip = ipaddress.ip_address(key)
        except ValueError:
            return ["misp"] if self._listed_forms(key) else []
        hits = set(self.ips.get(str(ip), ()))
        n, bits = int(ip), ip.max_prefixlen
        for (ver, plen), table in self.nets.items():
            if ver != ip.version:
                continue
            fids = table.get((n >> (bits - plen)) << (bits - plen) if plen else 0)
            if fids:
                hits |= fids
        out = sorted(hits, key=_ORDER.index)
        if len(self._cache) < self._CACHE_MAX:
            self._cache[key] = out
        return list(out)


_cache: dict = {"key": None, "matcher": None}


def matcher_for(settings, db) -> Matcher | None:
    """The matcher for the active feeds, or None when there is none.
    Rebuilt only when a feed was refreshed since (cached on the refresh times)."""
    feeds = active_feeds(settings)
    if not feeds:
        return None
    status = db.ti_status()
    url = settings.misp.url.rstrip("/") if "misp" in feeds else ""
    key = (id(db), url, tuple(feeds), tuple((f, (status.get(f) or {}).get("refreshed_at")) for f in feeds))
    if _cache["key"] != key:
        _cache["matcher"] = Matcher(db.ti_entries(feeds), lambda values: db.ti_events("misp", values), url)
        _cache["key"] = key
    return _cache["matcher"]


def describe(feed_ids: list[str]) -> list[dict]:
    return [{"id": f, "name": info(f)["name"], "about": info(f)["about"]} for f in feed_ids if f in _ORDER]

