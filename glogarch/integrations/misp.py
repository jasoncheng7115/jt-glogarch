# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""A MISP server as a threat-intelligence source (added 1.61). OFF by default (`misp.enabled`).

Once a day the indicators of the published events are read and kept as the feed `misp`, next to the
public lists: addresses, networks, domains and file hashes. Only three requests exist, all reads
(checked against the MISP 2.5 source):

  * GET  /servers/getVersion        the version, and that the key is accepted;
  * GET  /events/add                answers 403 when the key may not add events. A read-only key must
                                    be used, and this tells without changing anything (MISP adds an
                                    event only on a POST);
  * POST /attributes/restSearch     the indicators, one page at a time.

Nothing about this site is sent: whole pages are downloaded and compared here. No redirects, so the
key goes to the configured address only.

A MISP usually has a certificate of its own. Either its CA is trusted by the system, or the SHA-256
fingerprint of the certificate is entered: then that one certificate is accepted and nothing else,
and it is checked before the key is sent.
"""
from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import re
import socket
import ssl
import threading
import time
from urllib.parse import urlsplit

import httpx

from glogarch.archive.ioc_index import _HEX, host_of
from glogarch.utils.logging import get_logger

log = get_logger(__name__)

FEED = "misp"
NOT_READ_ONLY = "This API key can change data in MISP; use a read-only key"
CHANGED = "The MISP settings were changed during the sync; this download was not kept"
PAGE = 5000
MAX_PAGES = 200
MAX_PAGE_BYTES = 30 * 1024 * 1024
MAX_SMALL_BYTES = 1024 * 1024
MAX_ENTRIES = 100_000
MAX_EVENTS_PER_VALUE = 5         # the newest events kept with one indicator
SYNC_DEADLINE_SEC = 1800
PAUSE_SEC = 0.5                  # between two pages: other people use this MISP too
STATE_KEY = "misp_status"
_transport = None                # tests put an httpx.MockTransport here

TYPES = ("ip-src", "ip-dst", "ip-src|port", "ip-dst|port", "domain", "hostname", "domain|ip", "hostname|port",
         "md5", "sha1", "sha256", "filename|md5", "filename|sha1", "filename|sha256")
# a listed "com.tw" would match every company in the country
_SUFFIX = re.compile(r"(?:com|net|org|edu|gov|mil|co|ac|or|ne|go|ltd|plc|idv|game|ebiz|club|gob|nom)\.[a-z]{2}")
_FINGERPRINT = re.compile(r"[0-9a-f]{64}")

_lock = threading.Lock()
_state: dict = {"running": False, "page": 0, "rows": 0, "entries": 0}


class MispError(Exception):
    """MISP could not answer: unreachable, refused, or something unusable came back."""


# ---- settings ---------------------------------------------------------------------------------

def check_url(url: str) -> str:
    """'' when usable, else why not."""
    u = str(url or "").strip()
    if not u:
        return "Enter the MISP address"
    if not re.match(r"^https?://[^\s/?#@]+(/[^\s?#]*)?$", u, re.I):
        return "The MISP address must start with http:// or https://"
    return ""


def fingerprint(text: str) -> str:
    """Hex digits of a SHA-256 fingerprint in any usual spelling ('' stays ''); ValueError otherwise."""
    s = re.sub(r"^(?:sha-?256)?(?:\s*fingerprint)?\s*[=:]?\s*", "", str(text or "").strip(), flags=re.I)
    s = re.sub(r"[\s:]", "", s).lower()
    if s and not _FINGERPRINT.fullmatch(s):
        raise ValueError("The certificate fingerprint must be a SHA-256 value of 64 hex digits")
    return s


def pretty(fp: str) -> str:
    return ":".join(fp[i:i + 2] for i in range(0, len(fp), 2)).upper()


def ready(cfg) -> bool:
    return bool(getattr(cfg, "enabled", False) and getattr(cfg, "url", "") and getattr(cfg, "api_key", ""))


def filter_id(cfg) -> str:
    """What was asked for: a list read with other settings may be far smaller without being broken."""
    d = {k: getattr(cfg, k) for k in ("url", "days", "to_ids_only", "published_only", "skip_events")}
    return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()[:16]


# ---- connection -------------------------------------------------------------------------------

def _served_certificate(host: str, port: int, timeout: float) -> bytes:
    """The certificate the server shows (DER). Nothing is sent to it but the TLS greeting."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE      # only looked at here, and compared with the entered fingerprint
    with socket.create_connection((host, port), timeout=timeout) as s, \
            ctx.wrap_socket(s, server_hostname=host) as tls:
        return tls.getpeercert(binary_form=True) or b""


def _where(cfg) -> tuple[str, int]:
    u = urlsplit(cfg.url)
    return u.hostname or "", u.port or 443


async def _served(cfg) -> bytes:
    host, port = _where(cfg)
    try:
        return await asyncio.to_thread(_served_certificate, host, port, 15)
    except (OSError, ValueError) as e:
        raise MispError(f"MISP could not be reached: {type(e).__name__}") from e


async def _verify(cfg):
    """What httpx checks the server against: this one certificate, the system's CAs, or nothing."""
    if not cfg.url.lower().startswith("https://") or _transport is not None:
        return True
    pin = cfg.cert_sha256
    if not pin:
        return bool(cfg.verify_ssl)
    der = await _served(cfg)
    got = hashlib.sha256(der).hexdigest()
    if got != pin:
        raise MispError(f"The MISP certificate is not the entered one. Its SHA-256 fingerprint is {pretty(got)}")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False           # exactly this certificate is trusted, whatever name it carries
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    ctx.load_verify_locations(cadata=ssl.DER_cert_to_PEM_cert(der))
    return ctx


async def _client(cfg) -> httpx.AsyncClient:
    timeout = max(10, min(int(cfg.timeout_seconds or 120), 600))
    return httpx.AsyncClient(
        verify=await _verify(cfg), transport=_transport, follow_redirects=False,
        timeout=httpx.Timeout(timeout, connect=15),
        headers={"Authorization": cfg.api_key, "Accept": "application/json", "User-Agent": "jt-glogarch"})


async def _ask(c: httpx.AsyncClient, cfg, method: str, path: str, body: dict | None = None,
               cap: int = MAX_SMALL_BYTES) -> tuple[int, bytes, httpx.Headers]:
    try:
        async with c.stream(method, cfg.url.rstrip("/") + path, json=body) as r:
            buf = bytearray()
            async for chunk in r.aiter_bytes():
                buf += chunk
                if len(buf) > cap:
                    raise MispError("The MISP answer is too large")
            return r.status_code, bytes(buf), r.headers
    except httpx.TimeoutException as e:
        raise MispError("MISP did not answer in time") from e
    except httpx.HTTPError as e:
        if "CERTIFICATE_VERIFY_FAILED" in str(e):
            fp = pretty(hashlib.sha256(await _served(cfg)).hexdigest())
            raise MispError("This host does not trust the MISP certificate. Compare its SHA-256 fingerprint with the "
                            f"one on the MISP host, then enter it: {fp}") from e
        raise MispError(f"MISP could not be reached: {type(e).__name__}") from e


def _json(status: int, body: bytes):
    if status in (401, 403):
        raise MispError("MISP refused the API key (check the key, its allowed addresses and its expiry date)")
    if status != 200:
        raise MispError(f"MISP answered HTTP {status}")
    try:
        return json.loads(body)
    except ValueError as e:
        raise MispError("The MISP answer is not JSON") from e


async def probe(cfg) -> dict:
    """Version, whether the key is read-only, and whether indicators can be read (one row asked for)."""
    async with await _client(cfg) as c:
        st, body, _ = await _ask(c, cfg, "GET", "/servers/getVersion")
        info = _json(st, body)
        if not isinstance(info, dict) or not info.get("version"):
            raise MispError("This address does not answer like MISP")
        st, _, _ = await _ask(c, cfg, "GET", "/events/add")
        writes = [k for k in ("perm_sync", "perm_sighting", "perm_galaxy_editor", "perm_analyst_data") if info.get(k)]
        if st not in (200, 403) and not writes:
            raise MispError(f"Whether the key is read-only could not be checked (HTTP {st})")
        if st == 403 and not writes:
            rows, _ = await _page(c, cfg, 1, 1)
        else:
            rows = []
    return {"version": str(info["version"])[:30], "readonly": st == 403 and not writes, "sample": len(rows)}


def _query(cfg, page: int, limit: int) -> dict:
    q = {"returnFormat": "json", "type": list(TYPES), "deleted": 0, "enforceWarninglist": 1,
         "page": page, "limit": limit, "order": "Attribute.id desc"}
    if cfg.to_ids_only:
        q["to_ids"] = 1
    if cfg.published_only:
        q["published"] = 1
    if cfg.days:
        q["attribute_timestamp"] = f"{int(cfg.days)}d"
    if cfg.skip_events:
        q["eventinfo"] = [f"!%{s}%" for s in cfg.skip_events]
    return q


async def _page(c, cfg, page: int, limit: int) -> tuple[list[dict], int]:
    """The rows of one page, and how many MISP looked at (its warning lists take rows out after paging)."""
    st, body, head = await _ask(c, cfg, "POST", "/attributes/restSearch", _query(cfg, page, limit), MAX_PAGE_BYTES)
    data = _json(st, body)
    if isinstance(data, dict):
        data = data.get("response", data)
    rows = data.get("Attribute") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise MispError("The MISP answer has no list of attributes")
    try:
        skipped = max(0, int(head.get("X-Skipped-Elements-Count") or 0))
    except ValueError:
        skipped = 0
    return [r for r in rows if isinstance(r, dict)], len(rows) + skipped


# ---- indicators -------------------------------------------------------------------------------

def _address(text: str) -> str:
    from glogarch.security.threat_intel import MIN_PREFIX
    try:
        net = ipaddress.ip_network(text.strip(), strict=False)
    except ValueError:
        return ""
    if not net.is_global or net.prefixlen < MIN_PREFIX[net.version]:
        return ""
    return str(net.network_address) if net.num_addresses == 1 else str(net)


def _name(text: str) -> str:
    h = host_of(text.replace("[.]", "."))
    return h if "." in h and not _SUFFIX.fullmatch(h) else ""


def _hash(text: str) -> str:
    s = text.strip().lower()
    return s if len(s) in (32, 40, 64) and _HEX.fullmatch(s) else ""


def values_of(kind: str, value) -> list[str]:
    """The indicators in one attribute, in the form they are compared in. [] when it holds none that is
    usable here: a private address, a network that is too wide, a name without a domain."""
    if not isinstance(value, str):
        return []
    left, _, right = value.partition("|")
    if kind.startswith("ip-"):
        out = [_address(left)]
    elif kind == "domain|ip":
        out = [_name(left), _address(right)]
    elif kind.startswith(("domain", "hostname")):
        out = [_name(left)]
    elif kind.startswith("filename|"):
        out = [_hash(value.rpartition("|")[2])]
    else:
        out = [_hash(value)]
    return [v for v in out if v]


class _Collected:
    def __init__(self, skip_events):
        self.values: dict[str, list[str]] = {}          # value -> its newest events
        self.events: dict[str, tuple[str, str]] = {}    # event id -> (title, date)
        self.skip = [s.lower() for s in skip_events]
        self.unusable = 0

    def add(self, row: dict) -> None:
        ev = row.get("Event") if isinstance(row.get("Event"), dict) else {}
        title = " ".join(str(ev.get("info") or "").split())[:200]
        if any(s in title.lower() for s in self.skip):
            return
        got = values_of(str(row.get("type") or ""), row.get("value"))
        if not got:
            self.unusable += 1
            return
        eid = str(row.get("event_id") or ev.get("id") or "")
        eid = eid if eid.isdigit() else ""
        for v in got:
            if v not in self.values and len(self.values) >= MAX_ENTRIES:
                continue
            of = self.values.setdefault(v, [])
            if eid and eid not in of and len(of) < MAX_EVENTS_PER_VALUE:
                of.append(eid)
                self.events.setdefault(eid, (title, str(ev.get("date") or "")[:10]))


async def _download(cfg, progress, current) -> tuple[_Collected, bool]:
    got, rows, limit = _Collected(cfg.skip_events), 0, time.monotonic() + SYNC_DEADLINE_SEC
    asked = filter_id(cfg)
    async with await _client(cfg) as c:
        for page in range(1, MAX_PAGES + 1):
            if filter_id(current()) != asked:
                raise MispError(CHANGED)
            if time.monotonic() > limit:
                raise MispError(f"The MISP sync took longer than {SYNC_DEADLINE_SEC // 60} minutes; "
                                "choose fewer days in the settings")
            part, looked_at = await _page(c, cfg, page, PAGE)
            # not "fewer than asked for": a role in MISP may have a lower limit of its own
            if not looked_at:
                return got, False
            for r in part:
                got.add(r)
            rows += len(part)
            progress(page=page, rows=rows, entries=len(got.values))
            if len(got.values) >= MAX_ENTRIES:
                return got, True         # newest first: what is missing is the oldest
            await asyncio.sleep(PAUSE_SEC)
    return got, True


# ---- sync -------------------------------------------------------------------------------------

def status(db) -> dict:
    """What the settings page shows: the last sync, and the one running now."""
    kept, _ = db.ipam_get(STATE_KEY)
    feed = db.ti_status().get(FEED) or {}
    return {**{k: (kept or {}).get(k) for k in ("rows", "unusable", "events", "truncated", "seconds")},
            **{k: feed.get(k) for k in ("refreshed_at", "count", "error", "tried_at")},
            "running": _state["running"], "progress": {k: _state[k] for k in ("page", "rows", "entries")}}


async def sync(settings, db) -> dict:
    """Downloads the indicators; when anything goes wrong the previous list stays and the error is kept."""
    from glogarch.security.threat_intel import SHRINK_KEEP, SHRINK_MIN_PREVIOUS
    cfg = settings.misp
    if not ready(cfg):
        return {"skipped": True}
    if not _lock.acquire(blocking=False):
        return {"skipped": True, "busy": True}
    t0, asked = time.monotonic(), filter_id(cfg)
    _state.update(running=True, page=0, rows=0, entries=0)
    try:
        got, truncated = await _download(cfg, _state.update, lambda: settings.misp)
        if filter_id(settings.misp) != asked:
            raise MispError(CHANGED)
        kept, _ = db.ipam_get(STATE_KEY)
        prev = int((db.ti_status().get(FEED) or {}).get("count") or 0)
        if (kept or {}).get("filter") == asked and prev >= SHRINK_MIN_PREVIOUS and len(got.values) < prev * SHRINK_KEEP:
            raise MispError(f"MISP returned {len(got.values)} indicators where {prev} were kept; the previous list stays")
        db.replace_ti_feed(FEED, list(got.values), refs=got.values, events=got.events)
        res = {"filter": asked, "count": len(got.values), "rows": _state["rows"], "unusable": got.unusable,
               "events": len(got.events), "truncated": truncated, "seconds": round(time.monotonic() - t0, 1)}
        db.ipam_set(STATE_KEY, res)
        return {**res, "error": ""}
    except Exception as e:
        err = str(e)[:400] or type(e).__name__
        db.record_ti_error(FEED, err)
        log.warning("MISP sync failed", error=err)
        return {"count": None, "error": err}
    finally:
        _state["running"] = False
        _lock.release()


def start_sync(settings, db) -> bool:
    """A sync in its own thread (the page asks for its progress). False when one is already running."""
    if _state["running"] or not ready(settings.misp):
        return False
    _state["running"] = True             # the page's next question already sees it running

    def run():
        try:
            asyncio.run(sync(settings, db))
        finally:
            if not _lock.locked():       # skipped (switched off a moment ago): nobody else clears it
                _state["running"] = False
    threading.Thread(target=run, name="misp-sync", daemon=True).start()
    return True
