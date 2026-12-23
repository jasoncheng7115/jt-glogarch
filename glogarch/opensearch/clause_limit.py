# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""How many fields OpenSearch expands a word without a field name to before it refuses the search.

A bare word (`swap`, `"pc-108"`) is searched in `index.query.default_field`, which is `*`: every
field of every index the search reaches. OpenSearch refuses that once an index has more fields than
`indices.query.bool.max_clause_count`:

    field expansion for [*] matches too many fields, limit: 1024, got: 1100

That limit belongs to the cluster, so it is READ, never assumed (an earlier release showed 2,048 everywhere,
which was one site's own opensearch.yml):

* OpenSearch itself, when this Graylog server has an OpenSearch connection:
  `GET _cluster/settings?include_defaults=true` (transient > persistent > the node's value under
  `defaults`, which carries opensearch.yml). The setting is dynamic on 2.19 (measured: a persistent
  PUT is accepted), hence the cluster levels first.
* OpenSearch's own refusal: the message names the limit, and is remembered (`learn`).
* Otherwise the default of what is running: 1024 for OpenSearch (measured 2.19.1, plain install),
  32768 for a Graylog Data Node (its `Configuration` field default, read from the 7.2.3 jar; the
  Data Node passes it to the OpenSearch it runs).

It is not how many fields an index may HOLD. That is `index.mapping.total_fields.limit`, a setting of
each index (a site raises it with an index template; 1000 when nothing sets it), and a message that
would add a field past it is refused: `index_field_limits` reads it per index set.
"""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any, Awaitable, Callable

from glogarch.utils.logging import get_logger

log = get_logger(__name__)

SETTING = "indices.query.bool.max_clause_count"
OPENSEARCH_DEFAULT = 1024
DATANODE_DEFAULT = 32768
TTL_SEC = 3600          # a value read from OpenSearch (or learnt from its refusal)
RETRY_SEC = 300         # a default because nothing could be read: try again sooner
READ_TIMEOUT_SEC = 15

# source of a limit, in the order of trust
SOURCES = ("opensearch", "refused", "datanode_default", "default")

_LIMIT_RE = re.compile(r"matches too many fields,\s*limit:\s*(\d+)", re.I)
_CACHE: dict[str, tuple[float, dict]] = {}


def key_for(server) -> str:
    return str(getattr(server, "url", "") or "").rstrip("/")


def parse_limit(text: Any) -> int | None:
    """The limit OpenSearch named in a field-expansion refusal, else None."""
    m = _LIMIT_RE.search(str(text or ""))
    if not m:
        return None
    n = int(m.group(1))
    return n if n > 0 else None


def learn(key: str, text: Any) -> int | None:
    """Remember the limit a refusal named for this Graylog; returns it (None when it names none)."""
    n = parse_limit(text)
    if n and key:
        _CACHE[key] = (time.monotonic(), {"limit": n, "source": "refused"})
    return n


def from_cluster_settings(doc: Any) -> int | None:
    """The effective value in a `_cluster/settings?include_defaults=true` answer (nested or flat)."""
    if not isinstance(doc, dict):
        return None
    for level in ("transient", "persistent", "defaults"):
        sect = doc.get(level)
        if not isinstance(sect, dict):
            continue
        v = sect.get(SETTING)
        if v is None:
            v = (((sect.get("indices") or {}).get("query") or {}).get("bool") or {}).get("max_clause_count") \
                if isinstance(sect.get("indices"), dict) else None
        try:
            n = int(v) if v is not None else None
        except (TypeError, ValueError):
            n = None
        if n and n > 0:
            return n
    return None


def peek(key: str) -> dict | None:
    """The last known limit for this Graylog (no I/O), or None."""
    hit = _CACHE.get(key)
    return dict(hit[1]) if hit else None


async def _read_opensearch(cfg) -> int | None:
    from glogarch.opensearch.client import OpenSearchClient
    async with OpenSearchClient(cfg) as os_client:
        doc = await asyncio.wait_for(
            os_client.get("/_cluster/settings?include_defaults=true&flat_settings=true"),
            READ_TIMEOUT_SEC)
    return from_cluster_settings(doc)


async def _has_datanode(gl_get: Callable[[str], Awaitable[Any]] | None) -> bool:
    if gl_get is None:
        return False
    try:
        d = await asyncio.wait_for(gl_get("/api/system/cluster/datanodes"), READ_TIMEOUT_SEC)
    except Exception as e:
        log.info("Data Node list not readable", error=str(e)[:200])
        return False
    return bool(isinstance(d, dict) and d.get("elements"))


async def get_limit(settings, server, gl_get: Callable[[str], Awaitable[Any]] | None = None,
                    force: bool = False) -> dict:
    """{"limit": int, "source": one of SOURCES} for this Graylog server. Never raises.

    `gl_get(path)` reads the Graylog API (used only to tell a Data Node apart when OpenSearch
    cannot be read)."""
    key = key_for(server)
    now = time.monotonic()
    hit = _CACHE.get(key)
    if hit and not force:
        good = hit[1].get("source") in ("opensearch", "refused")
        if now - hit[0] < (TTL_SEC if good else RETRY_SEC):
            return dict(hit[1])
    cfg = None
    try:
        cfg = settings.get_opensearch(getattr(server, "name", None))
    except Exception as e:
        log.info("No OpenSearch connection for this server", server=getattr(server, "name", ""), error=str(e)[:200])
    if cfg is not None and getattr(cfg, "hosts", None):
        try:
            n = await _read_opensearch(cfg)
            if n:
                res = {"limit": n, "source": "opensearch"}
                _CACHE[key] = (now, res)
                return dict(res)
        except Exception as e:
            log.info("OpenSearch setting not readable", setting=SETTING,
                     server=getattr(server, "name", ""), error=str(e)[:200])
    if hit and hit[1].get("source") == "refused":
        # what OpenSearch itself said is still the best we have
        return dict(hit[1])
    res = ({"limit": DATANODE_DEFAULT, "source": "datanode_default"} if await _has_datanode(gl_get)
           else {"limit": OPENSEARCH_DEFAULT, "source": "default"})
    _CACHE[key] = (now, res)
    return dict(res)


INDEX_SETTING = "index.mapping.total_fields.limit"
_PREFIX_RE = re.compile(r"^[a-z0-9][a-z0-9_+-]*$")


def from_index_settings(doc: Any) -> dict[str, int]:
    """{index prefix: limit} from a flat `_settings` answer; the index's own value, else its default."""
    out: dict[str, int] = {}
    for index, d in (doc if isinstance(doc, dict) else {}).items():
        m = re.match(r"^(.+)_\d+$", str(index))
        if not m or not isinstance(d, dict):
            continue
        for part in ("settings", "defaults"):
            try:
                n = int((d.get(part) or {}).get(INDEX_SETTING) or 0)
            except (TypeError, ValueError):
                n = 0
            if n > 0:
                out[m.group(1)] = n
                break
    return out


async def index_field_limits(settings, server, prefixes: list[str]) -> dict[str, int]:
    """{index prefix: how many fields its current index may hold}, read from OpenSearch through each
    set's write alias. Sets that could not be read are left out. Never raises."""
    names = [p for p in prefixes if _PREFIX_RE.match(str(p or ""))]
    if not names:
        return {}
    try:
        cfg = settings.get_opensearch(getattr(server, "name", None))
        if cfg is None or not getattr(cfg, "hosts", None):
            return {}
        from glogarch.opensearch.client import OpenSearchClient
        out: dict[str, int] = {}
        async with OpenSearchClient(cfg) as os_client:
            for i in range(0, len(names), 50):          # the request line has a length limit
                path = ",".join(f"{p}_deflector" for p in names[i:i + 50])
                doc = await asyncio.wait_for(os_client.get(
                    f"/{path}/_settings/{INDEX_SETTING}?include_defaults=true&flat_settings=true"
                    "&ignore_unavailable=true"), READ_TIMEOUT_SEC)
                out.update(from_index_settings(doc))
        return out
    except Exception as e:
        log.info("OpenSearch setting not readable", setting=INDEX_SETTING,
                 server=getattr(server, "name", ""), error=str(e)[:200])
        return {}


def level(count: int, limit: int) -> str:
    """ok / near (90 %) / over for one index set's field count."""
    if count > limit:
        return "over"
    if count >= limit * 0.9:
        return "near"
    return "ok"
