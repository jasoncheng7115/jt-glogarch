# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""The ONE tool registry behind the AI chat and the MCP endpoint.

Tools come from two places:
  * the owner's mcp_graylog, vendored unmodified in glogarch/vendor/ (its own
    tool definitions and its own execute_tool()), and
  * jt-glogarch's own tools: exact counts and top values through Graylog's
    aggregation API, security incidents, archive status.

Every call runs as a given Graylog identity (the signed-in user's Graylog
session for the chat, the caller's token for MCP), so Graylog's permissions
apply. Read-only only.

Embedding notes (gaps reported to the mcp_graylog developer 2026-11-19, worked
around HERE, never by editing the vendored file; 1.10.2 fixed loading on Python
3.10, its single-request counting and server-side distributions, the rest stands):
  * it imports the `mcp` SDK at module level but jt-glogarch never runs its
    server -> a minimal stand-in for the names it uses (only when the real SDK
    is not installed), so jt-glogarch needs no new dependency;
  * importing it calls logging.basicConfig() and opens ~/.mcp_graylog.log at
    DEBUG -> HOME points at a throwaway dir for the import, the file handler is
    closed and the root logger restored;
  * one module-level `graylog_config` -> set per call under a lock, which also
    serialises its heavier sampling tools against a production Graylog;
  * hardcoded limits -> a time-range cap here on every tool that pulls
    messages, and on the look-back of its aggregations (`lookback_hours`).
    The own `count_messages` / `top_values` stay: they were written when its
    distributions were sampled (fixed upstream in 1.10.1) and the chat's prompt
    and the incident analysis use them by name.
"""
from __future__ import annotations

import asyncio
from collections import Counter
import importlib
import json
import logging
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import types as _pytypes
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable

from glogarch.core.archive_status import archive_status
from glogarch.opensearch import clause_limit
from glogarch.ai.query_syntax import LEADING_WILDCARD_MSG, fix_terms, query_problem
from glogarch.utils.logging import get_logger
from glogarch.security.attack import techniques_for
from glogarch.security.detectors import rule_tags

log = get_logger("ai.tools")

# mcp_graylog tools offered by default. Left out: its two [Debug] tools,
# search_messages_export (bulk export, the heaviest pull), and the content-pack
# detail tools - a pack can carry notification addresses and credentials, which
# must not leave without a decision.
MCPG_DEFAULT = (
    "analyze_time_patterns", "analyze_source_distribution", "analyze_field_distribution",
    "get_log_sample", "search_logs_paginated", "get_streams", "get_system_info",
    "get_current_time", "list_inputs", "list_index_sets", "list_indices", "list_fields",
    "list_content_packs", "list_dashboards", "get_dashboard",
    # 1.10: Graylog's own health, read-only
    "get_cluster_health", "get_node_metrics", "list_indexer_failures",
    "list_system_notifications", "find_silent_sources",
    # 1.11/1.12: event definitions and triggered events (alerts), read-only.
    # Notifications come back with which settings are set, never recipients,
    # URLs, tokens or headers (checked on log4 2026-11-22).
    "list_event_definitions", "get_event_definition", "search_events",
    "get_event_source_messages", "list_event_notifications",
    # since 1.12 these two answer with aggregations, no messages read: measured 2026-12-16 on a throwaway
    # Graylog 7.2.3 with 1.14.1 and 400,000 messages over 24 h, 0.2-1.6 s and 1-3 requests per call,
    # totals and every level equal to an exact /api/search/aggregate count
    "get_log_statistics", "get_log_level_analysis",
    # 1.15.0: exact server-side counts over the whole range plus the newest errors. Measured 2026-12-18 on a
    # throwaway Graylog 7.2.3 with 400,000 messages over 24 h: 11 requests and 0.7-2 s per call, and total,
    # errors, error sources, keyword counts and the newest errors all equal to exact /api/search/aggregate
    # counts (8 cases, from 1 h to 24 h, narrow and wide queries, no match)
    "analyze_error_patterns",
)
# Tools with a time range that read no messages (the events index): the 31-day
# limit of the aggregations, not max_range_hours ("which alerts fired this week").
MCPG_LONG_RANGE = ("search_events", "aggregate_logs")   # 1.13.0 aggregate_logs: an aggregation, no messages
# Offered only when an administrator ticks them (shown as heavy on the settings page). Empty since
# mcp_graylog 1.15.0: analyze_error_patterns, the last one here, counts by aggregation now (above);
# before, it read only the oldest 30,000 messages and a narrow 24-hour question sent 7,171 requests.
MCPG_OPTIONAL: tuple[str, ...] = ()
# One mcp_graylog call may run this long: every call shares one lock per event loop (its configuration
# is module-global), so a call that pages for minutes held every other user's mcp_graylog tools.
MCPG_CALL_SEC = 180
# its debug tools: listed only with GRAYLOG_ENABLE_DEBUG_TOOLS=1 since 1.12, never offered here
MCPG_NEVER = ("test_accurate_counting", "test_source_analysis_fix")
MAX_LOOKBACK_HOURS = 24 * 31   # find_silent_sources' lookback_hours (an aggregation, no messages pulled)

_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}
_WORDS = {"second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 604800}


# --- the vendored module ------------------------------------------------------

def _install_mcp_stand_in() -> None:
    """Names mcp_graylog uses at import time, when the real SDK is absent."""
    import importlib.util
    if "mcp" in sys.modules:    # the real SDK, or the stand-in from an earlier import
        return
    if importlib.util.find_spec("mcp") is not None:   # the real SDK is installed: use it
        return

    class _Obj:
        def __init__(self, *a, **kw):
            self.__dict__.update(kw)

    class Server:
        def __init__(self, name, *a, **kw):
            self.name = name

        def list_tools(self):
            return lambda fn: fn

        def call_tool(self, *a, **kw):
            return lambda fn: fn

        def __getattr__(self, item):  # run(), get_capabilities(), ...: never used here
            raise RuntimeError(f"mcp SDK not installed: Server.{item} is unavailable in jt-glogarch")

    mcp = _pytypes.ModuleType("mcp")
    server = _pytypes.ModuleType("mcp.server")
    models = _pytypes.ModuleType("mcp.server.models")
    mtypes = _pytypes.ModuleType("mcp.types")
    server.Server, server.NotificationOptions = Server, _Obj
    models.InitializationOptions = _Obj
    for n in ("Resource", "Tool", "TextContent", "ImageContent", "EmbeddedResource"):
        setattr(mtypes, n, type(n, (_Obj,), {}))
    mcp.server, mcp.types, server.models = server, mtypes, models
    sys.modules.update({"mcp": mcp, "mcp.server": server, "mcp.server.models": models,
                        "mcp.types": mtypes})


_mod = None
_mod_error: str | None = None
_mod_lock = threading.Lock()


def mcpg():
    """The vendored mcp_graylog module, imported once with its side effects
    contained. A failed import is remembered (and raised again) rather than
    retried on every call (1.9.44 did not compile before Python 3.12: an
    f-string with a backslash in its expression; fixed upstream in 1.10.2)."""
    global _mod, _mod_error
    with _mod_lock:
        if _mod is not None:
            return _mod
        if _mod_error is not None:
            raise RuntimeError(_mod_error)
        _install_mcp_stand_in()
        root = logging.getLogger()
        saved = (list(root.handlers), root.level)
        home = os.environ.get("HOME")
        tmp = tempfile.mkdtemp(prefix="jt-mcpg-")
        os.environ["HOME"] = tmp
        try:
            mod = importlib.import_module("glogarch.vendor.mcp_graylog")
        except Exception as e:
            _mod_error = (f"mcp_graylog could not be loaded on Python "
                          f"{sys.version_info.major}.{sys.version_info.minor}: "
                          f"{type(e).__name__}: {e}")
            raise RuntimeError(_mod_error) from e
        finally:
            if home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = home
            lg = logging.getLogger("graylog-mcp-server")
            for h in list(lg.handlers):
                if isinstance(h, logging.FileHandler):
                    lg.removeHandler(h)
                    h.close()
            lg.setLevel(logging.WARNING)
            root.handlers[:] = saved[0]
            root.setLevel(saved[1])
            shutil.rmtree(tmp, ignore_errors=True)
        _mod = mod
        return mod


def mcpg_status() -> dict:
    """For the settings page: which version is vendored and whether it loads here."""
    from pathlib import Path
    man = {}
    try:
        man = json.loads((Path(__file__).resolve().parents[1] / "vendor" / "mcp_graylog.json").read_text())
    except (OSError, ValueError) as e:
        log.warning("mcp_graylog manifest unreadable", error=str(e))
    try:
        mcpg()
        return {"version": man.get("version", "?"), "available": True, "error": ""}
    except Exception as e:
        return {"version": man.get("version", "?"), "available": False, "error": str(e)[:300]}


# --- time ranges --------------------------------------------------------------

def _point(value: str | None, now: datetime) -> datetime | None:
    s = str(value or "").strip().lower()
    if not s or s == "now":
        return now
    try:   # a range the model writes can be absurd: unreadable, never a crash
        m = re.fullmatch(r"now-((?:\d+[smhdw])+)", s)      # now-2h30m as well as now-2h
        if m:
            return now - timedelta(seconds=sum(int(n) * _UNITS[u] for n, u in re.findall(r"(\d+)([smhdw])", m.group(1))))
        m = re.fullmatch(r"(\d+)\s*(second|minute|hour|day|week)s?\s*ago", s)
        if m:
            return now - timedelta(seconds=int(m.group(1)) * _WORDS[m.group(2)])
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        dt = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        dt.astimezone(timezone.utc)
        return dt
    except (ValueError, OverflowError):
        return None


def range_hours(range_from, range_to, now: datetime | None = None) -> float | None:
    """Length of a tool's time range in hours, or None when either end is not
    a form we can read (refused: the cap must not be bypassable)."""
    now = now or datetime.now(timezone.utc)
    a, b = _point(range_from, now), _point(range_to, now)
    if a is None or b is None:
        return None
    return max(0.0, (b - a).total_seconds() / 3600)


def call_scope(schema: dict, args: dict, now: datetime | None = None) -> dict:
    """The query and absolute range a call runs with, from its arguments and the
    tool's own defaults (mcp_graylog's results do not say), for the record kept
    with the answer: {"query"?, "range"?: {"from", "to"}} in UTC."""
    props = (schema or {}).get("properties") or {}
    out: dict = {}
    if "query" in props:
        q = args.get("query") if isinstance(args.get("query"), str) else props["query"].get("default")
        if isinstance(q, str):
            out["query"] = q
    if "range_from" in props:
        now = now or datetime.now(timezone.utc)
        a = _point(args.get("range_from") or props["range_from"].get("default") or "now-1h", now)
        b = _point(args.get("range_to") or (props.get("range_to") or {}).get("default") or "now", now)
        if a is not None and b is not None:
            f = lambda d: d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            try:
                out["range"] = {"from": f(a), "to": f(b)}
            except (ValueError, OverflowError) as e:   # the tool itself reports the bad range
                log.debug("No range to record for this call", error=str(e))
    return out


# --- what a recorded call searched ---------------------------------------------

# Tools whose `query` (+ range) is a search over the log messages. Event tools search the events index,
# read_result filters a kept result: a message search built from them would show something else.
MESSAGE_SEARCH_TOOLS = frozenset({
    "count_messages", "top_values", "find_fields", "sample_messages", "aggregate", "summarize_messages",
    "get_log_statistics", "analyze_time_patterns", "analyze_source_distribution", "analyze_error_patterns",
    "get_log_level_analysis", "analyze_field_distribution", "get_log_sample", "search_logs_paginated",
    "aggregate_logs", "discover_fields", "network_graph", "process_tree"})
# a word the tool LOOKS FOR in the messages of its query (not a condition of the query itself)
WORD_ARG = {"find_fields": "word", "discover_fields": "keyword"}
_STREAM_ID = re.compile(r"[0-9a-f]{24}")


def _arg_list(v) -> list[str]:
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    if isinstance(v, str) and v.strip():
        s = v.strip()
        if s.startswith("["):
            import ast
            try:
                got = ast.literal_eval(s)
                return [str(x).strip() for x in got if str(x).strip()] if isinstance(got, (list, tuple)) else []
            except (ValueError, SyntaxError):
                return []
        return [x.strip() for x in s.split(",") if x.strip()]
    return []


def _rewritten(c: dict, q: str) -> str:
    """mcp_graylog scopes bare terms to `message` when a query would expand past OpenSearch's 2048 fields
    (its `query_rewritten`): the search that ran is the rewritten one."""
    for r in c.get("rewrites") or []:
        if isinstance(r, dict) and r.get("from") == q and isinstance(r.get("to"), str):
            return r["to"]
    return q


def call_streams(c: dict) -> list[str] | None:
    """The stream ids a call searched ([] = all streams), None when one of them is only a name."""
    got = c.get("streams")
    if isinstance(got, list) and got:
        ids = [str(x.get("id")) for x in got if isinstance(x, dict) and x.get("id")]
        given = _arg_list((c.get("args") or {}).get("streams"))
        if len(ids) >= len(given) and all(_STREAM_ID.fullmatch(x) for x in ids):
            return ids
    given = _arg_list((c.get("args") or {}).get("streams"))
    if given and not all(_STREAM_ID.fullmatch(x) for x in given):
        return None
    return given


def call_search(c: dict, with_streams: bool = True) -> str | None:
    """THE Graylog message query that reproduces what a recorded call searched: its query AND every
    argument that narrowed it (mcp_graylog's `streams`), as mcp_graylog rewrote it. For a tool that
    looks for a word (find_fields `word`, discover_fields `keyword`) it is the messages holding the
    word: the places it was found when the tool found it (field-scoped, so a Graylog with more than
    2048 fields can run it), else the word itself. None when no message search shows the same thing
    (event tools, stream NAMES, no range). "Open in Graylog" and the messages a case keeps both read
    it (a link built from the query alone once left a find_fields step's word out of the search)."""
    from glogarch.ai.zero_hint import _quote, and_
    if not isinstance(c, dict) or not c.get("ok") or c.get("name") not in MESSAGE_SEARCH_TOOLS:
        return None
    if c.get("query_cut"):
        return None     # the stored query was cut at its cap: a link from it would not parse
    q, rng = c.get("query"), c.get("range") or {}
    if not isinstance(q, str) or not rng.get("from") or not rng.get("to"):
        return None
    q = _rewritten(c, q.strip() or "*")
    args = c.get("args") or {}
    if call_streams(c) is None:
        return None     # a name mcp_graylog resolved itself (records written before stream names were resolved): guessing could link elsewhere
    word = args.get(WORD_ARG.get(c.get("name"), ""))
    if isinstance(word, str) and word.strip():
        found = [x["query"] for x in c.get("located") or [] if isinstance(x, dict) and isinstance(x.get("query"), str)]
        if found:
            q = found[0] if len(found) == 1 else "(" + ") OR (".join(found) + ")"
        else:
            # never a bare word: a word with no field is searched in every field, which a Graylog with
            # more than 2,048 fields refuses (the log3/log4 cluster has 3,454); the message is where it is sought
            q = _rewritten(c, and_(q, "message:" + _quote(word.strip())))
    return narrow(c, q) if with_streams else q


def narrow(c: dict, q: str) -> str:
    """q AND the call's stream filter (for a search without a stream selector: the messages a case keeps)."""
    from glogarch.ai.zero_hint import and_
    streams = call_streams(c) or []
    if streams:
        q = and_(q, "streams:" + (streams[0] if len(streams) == 1 else "(" + " OR ".join(streams) + ")"))
    return q


# --- registry -----------------------------------------------------------------

@dataclass
class Ctx:
    """Who is asking and where: one Graylog server, one identity."""
    settings: Any
    db: Any
    server: Any              # GraylogServerConfig of the target
    auth: tuple[str, str]    # (token, "token") or (session_id, "session")
    username: str = ""
    channel: str = "chat"    # chat | mcp
    result_budget: int = 12000   # characters of one tool result the caller can take (chat: from the model's context)
    local_data: bool = True      # False for an AI-chat-only login: no tools over jt-glogarch's own records
    ipam_ok: bool = True         # False when the LLM is outside the private network and jt-ipam data may not go there
    web_searches: int = 0        # web searches made for this question (web_search.max_per_question)
    cve_lookups: int = 0         # vulnerability lookups made for this question (cve_lookup.max_per_question)
    streams_total: int = 0       # streams this account may read for the last message search (0 = not split)

    @property
    def owner(self) -> str:
        """Who may read a kept result again (results.py): same channel, user and server."""
        return (f"{getattr(self, 'channel', '')}|{getattr(self, 'username', '')}|"
                f"{getattr(getattr(self, 'server', None), 'name', '')}")


@dataclass
class Tool:
    name: str
    description: str
    schema: dict
    run: Callable[[dict, Ctx], Awaitable[Any]]
    source: str = "jt-glogarch"
    range_capped: bool = False


def _cfg(settings):
    return getattr(settings, "ai", None)


def _base_url(server) -> str:
    u = server.url.rstrip("/")
    return u[:-4] if u.endswith("/api") else u


_call_locks: dict[int, asyncio.Lock] = {}


def _loop_lock() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    lk = _call_locks.get(id(loop))
    if lk is None:
        lk = _call_locks[id(loop)] = asyncio.Lock()
    return lk


_ALL_WILDCARD = re.compile(r"\s*(\*|\*:\*)?\s*")


def mcpg_query(args: dict) -> dict:
    """Graylog 7.2 refuses a query that starts with a wildcard on the endpoint
    mcp_graylog pages with, and 1.10.2 then retried ~900 times in one call
    (measured with `*:*`). "Everything" (empty, `*`, `*:*`) is sent as `*`:
    mcp_graylog turns it into what each endpoint takes, and only `*` lets it add a
    stream on its own (an empty query with streams became "() AND streams:..",
    refused by Graylog). Any other leading wildcard is refused before it reaches Graylog."""
    if "query" not in args or not isinstance(args.get("query"), str):
        return args
    q = args["query"]
    if not q.strip() or _ALL_WILDCARD.fullmatch(q):
        return {**args, "query": "*"}
    if re.search(r"(^|[\s(:])[*?](?![\s)]|$)", q):
        raise ValueError("query: Graylog does not allow a leading wildcard; search a field "
                         "instead, e.g. source:web* or user_name:admin*")
    return args


def _mcpg_runner(name: str):
    async def run(args: dict, ctx: Ctx):
        args = mcpg_query(args)
        mod = mcpg()
        user, secret = ctx.auth
        conf = {"host": _base_url(ctx.server), "verify_ssl": bool(ctx.server.verify_ssl),
                "timeout": 30.0, "api_token": None, "username": None, "password": None}  # nosec B105 - empty slots, filled from the caller's identity below
        if secret == "token":  # nosec B105 - Graylog's fixed Basic-auth password for an API token, not a secret
            conf["api_token"] = user
        else:
            conf["username"], conf["password"] = user, secret
        async with _loop_lock():
            mod.graylog_config = conf
            try:
                try:
                    return await asyncio.wait_for(mod.execute_tool(name, dict(args)), MCPG_CALL_SEC)
                except asyncio.TimeoutError:
                    raise RuntimeError(f"{name} did not finish within {MCPG_CALL_SEC} seconds and was stopped; "
                                       "ask with a narrower time range, or use count_messages / top_values") from None
            finally:
                mod.graylog_config = None
    return run


GRAYLOG_TIMEOUT_SEC = 60


class GraylogDenied(RuntimeError):
    """Graylog answered 403: the account this question reads as may not do it."""


DENIED_HINT = ("the Graylog account this question reads as lacks this permission. A Graylog administrator "
               "can share the streams to search with it (Viewer), or sign in with an administrator account")


def _http_error(r) -> RuntimeError:
    try:
        msg = r.json().get("message") or r.text
    except ValueError:
        msg = r.text
    text = f"Graylog HTTP {r.status_code}: {str(msg)[:300]}"
    if r.status_code == 403:
        return GraylogDenied(f"{text} ({DENIED_HINT})")
    return RuntimeError(text)


async def _graylog_post(ctx: Ctx, path: str, body: dict) -> dict:
    import httpx
    async with httpx.AsyncClient(verify=bool(ctx.server.verify_ssl), timeout=GRAYLOG_TIMEOUT_SEC,
                                 auth=ctx.auth, headers={"X-Requested-By": "jt-glogarch",
                                                         "Accept": "application/json"}) as c:
        try:
            r = await c.post(_base_url(ctx.server) + path, json=body)
        except httpx.TimeoutException:
            raise RuntimeError(f"Graylog did not answer within {GRAYLOG_TIMEOUT_SEC} s: "
                               "narrow the time range or the query")
        if r.status_code >= 400:
            raise _http_error(r)
        return r.json()


# --- what a Graylog refuses, learnt before the first query ----------------------
# A word without a field makes OpenSearch expand it to every field of each index; an
# index with more than 2048 fields refuses the whole search ("field expansion for [*]
# matches too many fields, limit: N"). N is the cluster's indices.query.bool.max_clause_count,
# read by `opensearch.clause_limit` (OpenSearch's default is 1024; log3/log4 set 2048 in
# opensearch.yml: a bare word over 24 h ran there, over 7 days it was refused because older
# indices held 2,310-2,785 fields each). So a server whose field list is over ITS limit has
# every bare word scoped to `message` from the start, and the model is told so.
LIMITS_TTL_SEC = 3600
LIMITS_RETRY_SEC = 300          # the field list could not be read: ask again sooner
_FIELD_LIMIT_MARKERS = ("field expansion for [*]", "matches too many fields",
                        "too_many_nested_clauses", "too many nested clauses")
_LIMITS: dict[str, tuple[float, dict]] = {}
# Fields OpenSearch cannot group by: analyzed full text. Graylog's /api/views/fields marks every
# other field `enumerable` (measured 7.2.2: log4 3,530 fields and the throwaway stack 40 fields,
# both only message + full_message without it). A group_by on one of them is refused with
# "script_exception - runtime error"; these two are full text on every Graylog.
ALWAYS_FULL_TEXT = ("message", "full_message")
_NUMBER_TYPES = ("long", "int", "integer", "short", "byte", "double", "float", "date", "ip", "boolean")
# `field:value*`, `field:va?ue`, `field:/re/` in a query (quoted text taken out first)
_PATTERN_TERM = re.compile(r'(?<![\w.@])(?:_exists_)?([A-Za-z0-9_.@-]+)\s*:\s*(/(?:\\.|[^/\\])+/|[^\s()"\[\]{}]*[*?][^\s()"]*)')


async def pattern_problem(ctx: Ctx, q) -> str | None:
    """Asked of Graylog before a query runs (owner: ask whether a field takes a wildcard first): a
    wildcard or regex on a number or date field passes Graylog's own validation and finds nothing
    (log4 2026-12-02: EventID:462* 0, EventID:[4620 TO 4629] 212). The field types come from
    /api/views/fields, read once an hour per server with the asker's connection."""
    if not isinstance(q, str) or ("*" not in q and "?" not in q and "/" not in q):
        return None
    from glogarch.ai.query_syntax import _QUOTED
    nums = set((await server_limits(ctx)).get("no_pattern") or [])
    if not nums:
        return None
    for m in _PATTERN_TERM.finditer(_QUOTED.sub('""', q)):
        f, v = m.group(1), m.group(2)
        if f in nums and v not in ("*", "*:*"):
            kind = "regex" if v.startswith("/") else "wildcard"
            return (f"query: {f} is a number or date field in this Graylog; a {kind} ({f}:{v}) finds nothing "
                    f"there, silently. Use the exact value or a range such as {f}:[4620 TO 4629] or {f}:>=500.")
    return None


async def leading_wildcard_allowed(ctx: Ctx, q: str) -> bool:
    """Graylog decides: allow_leading_wildcard_searches is a server setting, so the query is put to
    its own /api/search/validate (OK = this site allows it). Any error keeps the refusal."""
    try:
        got = await _graylog_post(ctx, "/api/search/validate",
                                  {"query": q, "timerange": {"type": "relative", "range": 300}})
        return isinstance(got, dict) and got.get("status") == "OK"
    except Exception as e:
        log.info("Graylog query validation not available; leading wildcard refused", error=str(e)[:150])
        return False


def is_field_limit_error(text: str) -> bool:
    t = str(text or "").lower()
    return any(m in t for m in _FIELD_LIMIT_MARKERS)


def mark_bare_words_scoped(ctx: Ctx, error: Any = None) -> None:
    """A search was refused for the field limit although the field list did not say so
    (the list could not be read, or fields were added since): remember it for this server,
    and the limit the refusal named."""
    key = _base_url(ctx.server)
    lim = dict((_LIMITS.get(key) or (0.0, {}))[1])
    lim["bare_words"] = "message"
    n = clause_limit.learn(clause_limit.key_for(ctx.server), error)
    if n:
        lim.update(field_limit=n, field_limit_source="refused")
    _LIMITS[key] = (time.monotonic(), lim)


async def server_limits(ctx: Ctx) -> dict:
    """{fields, bare_words: "all" | "message"} for ctx's Graylog, read once an hour per server
    (GET /api/system/fields, about 2 s on log4). Never raises: an unreadable list is {"fields": None}."""
    try:
        key = _base_url(ctx.server)
    except Exception:
        return {"fields": None, "bare_words": "all"}
    hit = _LIMITS.get(key)
    now = time.monotonic()
    if hit and now - hit[0] < (LIMITS_TTL_SEC if hit[1].get("fields") is not None else LIMITS_RETRY_SEC):
        return hit[1]
    lim = {"fields": None, "bare_words": (hit[1].get("bare_words") if hit else None) or "all",
           "no_group": list(ALWAYS_FULL_TEXT)}
    fl = await clause_limit.get_limit(ctx.settings, ctx.server,
                                      gl_get=lambda p: _graylog_get(ctx, p, {}))
    lim.update(field_limit=fl["limit"], field_limit_source=fl["source"])
    try:
        got = await _graylog_get(ctx, "/api/system/fields", {})
        n = len(got.get("fields") or [])
        lim["fields"] = n
        lim["bare_words"] = "message" if n > fl["limit"] else lim["bare_words"]
    except Exception as e:
        log.info("Graylog field list not readable; bare words left as they are", server=key, error=str(e)[:200])
    try:
        types = await _graylog_get(ctx, "/api/views/fields", {})
        if isinstance(types, list):
            text = {str(f.get("name")) for f in types if isinstance(f, dict) and f.get("name")
                    and "enumerable" not in ((f.get("type") or {}).get("properties") or [])}
            lim["no_group"] = sorted(text | set(ALWAYS_FULL_TEXT))
            # number and date fields: a wildcard or regex on them matches nothing, silently
            lim["no_pattern"] = sorted(str(f.get("name")) for f in types if isinstance(f, dict) and f.get("name")
                                       and (((f.get("type") or {}).get("type") in _NUMBER_TYPES)
                                            or "numeric" in ((f.get("type") or {}).get("properties") or [])))
            # text fields (keyword or full text): Graylog refuses min/max/sum/avg/stddev/percentile on
            # them with a 400 (measured 7.2.2); date fields: min/max come back as epoch milliseconds
            lim["text"] = sorted(str(f.get("name")) for f in types if isinstance(f, dict) and f.get("name")
                                 and (f.get("type") or {}).get("type") == "string")
            lim["dates"] = sorted(str(f.get("name")) for f in types if isinstance(f, dict) and f.get("name")
                                  and (f.get("type") or {}).get("type") == "date")
    except Exception as e:
        log.info("Graylog field types not readable; message and full_message treated as full text",
                 server=key, error=str(e)[:200])
    _LIMITS[key] = (now, lim)
    return lim


async def no_group_fields(ctx: Ctx) -> set[str]:
    """Fields of ctx's Graylog that cannot be grouped by (full text)."""
    return set((await server_limits(ctx)).get("no_group") or ALWAYS_FULL_TEXT)


async def _patterns_as_rows(args: dict, ctx: Ctx, fld: str, labels: list[str]) -> dict:
    """A grouping by a full-text field, which OpenSearch refuses: the message patterns of the
    newest matching messages instead (the same reading as summarize_messages), as rows."""
    s = await _summarize({"query": args.get("query"), "range_from": args.get("range_from"),
                          "range_to": args.get("range_to")}, ctx)
    name = f"{fld} (pattern)"
    have = {"count": "count", "min(timestamp)": "first", "max(timestamp)": "last"}
    keep = [lb for lb in labels if lb in have] or ["count"]
    rows = [{name: p["pattern"], **{lb: p[have[lb]] for lb in keep}} for p in s["patterns"]]
    read = (f"all {s['messages_read']:,}" if s["covers"] == "all of them" else s["covers"])
    notes = [f"{fld} is full text: OpenSearch cannot group by it, so these are the message patterns of "
             f"{read} matching messages (counts within those read, not exact totals). For an exact "
             f"count of one kind, count_messages with {fld}:\"<phrase>\"."]
    gone = [lb for lb in labels if lb not in have]
    if gone:
        notes.append(f"not available for patterns: {', '.join(gone)}")
    return {"query": s["query"], "timerange": s["timerange"], "group_by": [name], "metrics": keep,
            "exact": False, "rows_total": len(rows), "rows": rows, "notes": notes,
            "total_matching": s["total_matching"], "messages_read": s["messages_read"],
            "note": "Message patterns (times, addresses, ids and numbers replaced), newest messages first."}


def scope_bare_words(q: str) -> str:
    """mcp_graylog's own rewrite (bare terms and phrases -> message:...), so both kinds of tool
    send the same search. The query unchanged when mcp_graylog cannot be loaded."""
    try:
        return mcpg().scope_unqualified_terms(q, "message")
    except Exception as e:
        log.info("Bare-word rewrite not available", error=str(e)[:200])
        return q


def _rewrite_note(rw: dict) -> dict:
    """Same shape as mcp_graylog's `query_rewritten`, which chat.call_record keeps for the link."""
    why = []
    if rw.get("phrase"):
        why.append("A word with a hyphen in full text (" + ", ".join(rw["phrase"][:5]) + ") was searched as a "
                   "phrase in quotes: unquoted, the message field splits it at the hyphen and finds any of its parts.")
    if rw.get("leading"):
        why.append("Graylog refuses a word that starts with * or ?; in full text words are matched one by one, so "
                   + ", ".join(rw["leading"][:5]) + " was searched as words starting with the rest.")
    if rw.get("regex"):
        why.append("Graylog refuses a value that starts with * or ?; on a keyword field the only way to find a part "
                   "inside the value is a regex on the whole value, so " + ", ".join(rw["regex"][:5])
                   + " was searched as a regex (/.*part.*/), which finds the same values.")
    if rw.get("timestamp"):
        why.append('A timestamp range was written the one way Graylog reads it, "YYYY-MM-DD HH:MM:SS.sss" in UTC '
                   "and in quotes: without the quotes the search fails, and without the milliseconds it finds nothing.")
    if rw.get("bare_words"):
        why.append("This Graylog has indices with more fields than OpenSearch searches at once for a word "
                   "without a field, so bare words were searched in the message field. Name a field (source:..., user_name:...) to search it.")
    if rw.get("identity"):
        why.append("A person's name was also searched under their other names on this site, and other people a "
                   "name prefix also matched were left out (see identity_expanded).")
    return {"note": " ".join(why) or "The query was rewritten.",
            "rewrites": [{"from": rw["from"], "to": rw["to"]}]}


_PREFIX_SEEN: dict[tuple, tuple[float, list | None]] = {}
PREFIX_TTL_SEC = 600


async def _prefix_values(ctx, field: str, value: str, tr: dict) -> list | None:
    """The distinct values `field:value` (a prefix) really matches over the step's range, with the asker's
    own connection; None when there are more than resolve.MAX_PREFIX_VALUES (too broad) or on error."""
    from glogarch.identity import resolve as IR
    key = (getattr(ctx.server, "name", ""), str(getattr(ctx, "username", "")), field, value, tr.get("from", "")[:15], tr.get("to", "")[:15])
    hit = _PREFIX_SEEN.get(key)
    if hit and time.monotonic() - hit[0] < PREFIX_TTL_SEC:
        return hit[1]
    try:
        res = await _graylog_post(ctx, "/api/search/aggregate", {
            "query": f"{field}:{value}", "timerange": tr,
            "group_by": [{"field": field, "limit": IR.MAX_PREFIX_VALUES + 1}], "metrics": [{"function": "count"}]})
        vals = [str(r[0]) for r in res.get("datarows") or [] if r and str(r[0]) != "(Empty Value)"]
        got = None if len(vals) > IR.MAX_PREFIX_VALUES else vals
    except Exception as e:
        log.info("Prefix values not read; the prefix is left as written", field=field, error=str(e)[:150])
        return None
    _PREFIX_SEEN[key] = (time.monotonic(), got)
    if len(_PREFIX_SEEN) > 2000:
        for k in sorted(_PREFIX_SEEN, key=lambda k: _PREFIX_SEEN[k][0])[:1000]:
            _PREFIX_SEEN.pop(k, None)
    return got


def _grouped_fields(tool: str, args: dict) -> set:
    """Fields a step groups by: listing every value of a field (top_values / aggregate) wants them all."""
    if tool == "top_values":
        return {str(args.get("field") or "")}
    if tool in ("aggregate", "aggregate_logs"):
        g = args.get("group_by")
        g = g if isinstance(g, list) else [g]
        return {str(x).split(":")[0] for x in g if x}
    return set()


async def exclude_namesakes(query: str, ctx, base: dict, ov: dict, args: dict | None, tool: str) -> tuple[str, list]:
    """A person-name prefix (user_name:jason*) also matches other people (jason2@...). The values it really
    matches over the step's range are read, those the identity rules call someone else are taken out
    with AND NOT, and the wildcard stays. Not for a negated clause, a regex, a field the step groups by,
    or a prefix matching more than resolve.MAX_PREFIX_VALUES values."""
    from glogarch.identity import resolve as IR
    clauses = IR.prefix_clauses(query, base, ov)
    if not clauses:
        return query, []
    skip = _grouped_fields(tool, args or {})
    tr = _timerange(args or {})
    found, broad = {}, []
    for c in clauses:
        if c["field"] in skip:
            continue
        vals = await _prefix_values(ctx, c["field"], c["value"], tr)
        if vals is None:
            broad.append(c)
            continue
        others = IR.namesakes(c["term"], vals, base, ov)
        if others:
            found[(c["field"], c["value"])] = others
    q, notes = IR.exclude_namesakes(query, clauses, found)
    return q, notes


async def identity_expand(query: str, ctx, args: dict | None = None, tool: str = "") -> tuple[str, list]:
    """A clause on a person's field (user_name:jason) OR'ed with every other name of that person the
    site's identity directory knows (identity/). Off with ai.identity_expand; never raises. A missing
    or day-old directory is rebuilt in the background with the server's own connection. A name the
    directory does not know is looked up at once with the asker's own connection (identity/live).
    An AI-chat-only login gets names only from such lookups (what it may read itself), never from the
    directory, which is read with the server's account."""
    try:
        if not getattr(_cfg(ctx.settings), "identity_expand", True) or getattr(ctx, "channel", "chat") == "security":
            return query, []
        db = getattr(ctx, "db", None)
        if db is None or ctx.server is None:
            return query, []
        from glogarch.identity import directory as D, live as IL, resolve as IR
        d = D.load(db, ctx.server.name)
        if D.stale(d):
            D.refresh_soon(ctx.settings, db, ctx.server)
        if not d:
            return query, []
        ov = D.overrides(db, ctx.server.name)
        base = d if getattr(ctx, "local_data", True) else {"fields": d.get("fields") or {}, "values": {}, "links": []}
        extra = []
        for term, dom in IR.clause_terms(query, base):
            if not IR.resolve(base, term, ov, domain=dom):
                extra += await IL.lookup(ctx, base, term)
        dd = IR.with_values(base, extra) if extra else base
        # other people a prefix also matches go first (jason* is jason2 too), then the person's other names
        q1, excluded = await exclude_namesakes(query, ctx, dd, ov, args, tool)
        q2, notes = IR.expand(q1, dd, ov)
        return q2, notes + excluded
    except Exception as e:
        log.warning("Identity expansion skipped", error=str(e)[:200])
        return query, []


def limits_note(lim: dict, capped: list[str], cap_hours: float) -> str:
    """What the model is told about this Graylog before its first query."""
    parts = []
    if lim.get("bare_words") == "message":
        n = lim.get("fields")
        parts.append(
            ("This Graylog has " + (f"{n:,} fields, " if isinstance(n, int) else "")
             + f"more than the {int(lim.get('field_limit') or clause_limit.OPENSEARCH_DEFAULT):,} OpenSearch "
             "can search at once for a word without a field. "
             "So here a bare word or phrase is searched in `message` only (the tools rewrite swap as message:swap). "
             "To find a host, user, address or value, name its field: source:pc-108, user_name:admin, "
             "source_ip:192.0.2.10; never a bare \"pc-108\"."))
    ng = [f for f in (lim.get("no_group") or ALWAYS_FULL_TEXT)][:12]
    parts.append(f"{', '.join(ng)} {'is' if len(ng) == 1 else 'are'} full text: never group_by or top_values on "
                 "them (OpenSearch cannot group full text). For the kinds of messages use summarize_messages; "
                 "to count one kind, count_messages with message:\"<phrase>\".")
    if capped:
        parts.append(f"{', '.join(capped)} read messages and cover at most {cap_hours:g} h (a longer range is "
                     f"narrowed to its last {cap_hours:g} h). count_messages, "
                     "top_values and aggregate cover up to 31 days. For a longer period, count or aggregate over "
                     f"it first, then read messages from the last {cap_hours:g} h or from the busiest hours it showed.")
    return ("Limits of this Graylog (apply them from your first call): " + " ".join(parts)) if parts else ""


def _timerange(args: dict) -> dict:
    now = datetime.now(timezone.utc)
    a = _point(args.get("range_from") or "now-1h", now)
    b = _point(args.get("range_to") or "now", now)
    if a is None or b is None:
        raise ValueError("range_from / range_to: use now, now-<N><s|m|h|d|w> or an ISO-8601 UTC time")
    f = lambda d: d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return {"type": "absolute", "from": f(a), "to": f(b)}


async def _top_values(args: dict, ctx: Ctx):
    fld = str(args.get("field") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.@-]{1,100}", fld):
        raise ValueError("field: a Graylog field name, e.g. source_ip")
    limit = max(1, min(int(args.get("limit") or 10), 50))
    if fld in await no_group_fields(ctx):
        r = await _patterns_as_rows(args, ctx, fld, ["count", "min(timestamp)", "max(timestamp)"])
        rows = [{"value": x[r["group_by"][0]], "count": x["count"], "first": x["min(timestamp)"],
                 "last": x["max(timestamp)"]} for x in r["rows"][:limit]]
        return {"field": f"{fld} (pattern)", "query": r["query"], "timerange": r["timerange"], "exact": False,
                "rows": rows, "notes": r["notes"], "note": r["note"]}
    body = {"query": str(args.get("query") or "*"), "timerange": _timerange(args),
            "group_by": [{"field": fld, "limit": limit}], "metrics": [{"function": "count"}]}
    if args.get("distinct_field"):
        df = str(args["distinct_field"])
        if not re.fullmatch(r"[A-Za-z0-9_.@-]{1,100}", df):
            raise ValueError("distinct_field: a Graylog field name")
        body["metrics"].append({"function": "card", "field": df})
    res = await _aggregate_by_input(ctx, body, total=False)
    rows = []
    for r in res.get("datarows") or []:
        item = {"value": r[0], "count": int(r[1])}
        if len(r) > 2:
            item["distinct_" + args["distinct_field"]] = int(r[2])
        rows.append(item)
    return {"field": fld, "query": body["query"], "timerange": body["timerange"],
            "exact": True, "rows": rows,
            "note": res.get("left_out") or '"(Empty Value)" counts the matching messages that have no value in this field.'}


async def _network_graph(args: dict, ctx: Ctx):
    from glogarch.ai.graphs import network_graph
    return await network_graph(args, ctx)


async def _process_tree(args: dict, ctx: Ctx):
    from glogarch.ai.graphs import process_tree
    return await process_tree(args, ctx)


async def _find_fields(args: dict, ctx: Ctx):
    from glogarch.ai import zero_hint
    return await zero_hint.run_find_fields(args, ctx)


async def _aggregate_by_input(ctx: Ctx, body: dict, *, total: bool) -> dict:
    """See glogarch.graylog.by_input: restored messages have no input, which Graylog refuses to group."""
    from glogarch.graylog import by_input
    return await by_input.ask(lambda b: _graylog_post(ctx, "/api/search/aggregate", b), body, total=total)


async def _count(args: dict, ctx: Ctx):
    body = {"query": str(args.get("query") or "*"), "timerange": _timerange(args),
            "group_by": [{"field": "gl2_source_input", "limit": 1000}],
            "metrics": [{"function": "count"}]}
    res = await _aggregate_by_input(ctx, body, total=True)
    rows = res.get("datarows") if isinstance(res, dict) else None
    if not isinstance(rows, list):
        # an answer without rows is not "0 messages": it says nothing
        raise RuntimeError("Graylog returned no count for this query (no rows in its answer)")
    total = sum(int(r[1]) for r in rows)
    out = {"query": body["query"], "timerange": body["timerange"], "count": total, "exact": True}
    if len(rows) >= COUNT_GROUP_LIMIT:
        # counted per input: at the limit, inputs past it may be missing from the sum
        out.update(exact=False, note=f"Counted over the first {COUNT_GROUP_LIMIT:,} inputs only; the total may "
                                     "be higher. Say it is at least this number.")
    return out


COUNT_GROUP_LIMIT = 1000


async def _unique_total(ctx: Ctx, q: str, tr: dict) -> int | None:
    """How many messages match, each once, over the streams this account may read (an aggregation needs
    no stream filter). None when it cannot be told: refused, no rows, or the input limit reached."""
    try:
        res = await _aggregate_by_input(ctx, {
            "query": q, "timerange": tr, "group_by": [{"field": "gl2_source_input", "limit": COUNT_GROUP_LIMIT}],
            "metrics": [{"function": "count"}]}, total=True)
    except Exception as e:      # the messages are still read; only the exact total is missing
        log.info("Unique total not counted", error=str(e)[:200])
        return None
    rows = res.get("datarows") if isinstance(res, dict) else None
    if not isinstance(rows, list) or len(rows) >= COUNT_GROUP_LIMIT:
        return None
    return sum(int(r[1]) for r in rows)


def _stream_scope_note(ctx: Ctx, searched: int) -> dict:
    """What a stream-by-stream read covered, said in the result."""
    total = max(int(getattr(ctx, "streams_total", 0) or 0), searched)
    out = {"streams_searched": searched}
    if total > searched:
        out.update(streams_total=total, partial=True,
                   partial_note=f"Messages were read from {searched} of the {total} streams this account may "
                                "read; the others were not searched.")
    return out


# Reading messages (/api/search/universal/*) as an account without the Admin role: measured on
# Graylog 7.2.2 with a Reader account, a search without a stream filter is refused (403 "Not
# authorized", even with streams shared) and one with `filter=streams:<id>` of a stream shared with
# it answers; the filter takes ONE stream. Aggregations need no filter (they cover the streams the
# account may read). So such an account reads messages stream by stream, the streams it may read.
UNIVERSAL = "/api/search/universal/absolute"
STREAM_SCOPE_MAX = 20
_NEEDS_FILTER: dict[str, float] = {}       # account key -> when a search without a filter was refused
_NEEDS_FILTER_SEC = 1800


def _acct_key(ctx: Ctx) -> str:
    import hashlib
    return hashlib.sha256(f"{_base_url(ctx.server)}|{ctx.auth[0]}".encode()).hexdigest()[:24]


def _needs_filter(ctx: Ctx) -> bool:
    at = _NEEDS_FILTER.get(_acct_key(ctx))
    return bool(at and time.time() - at < _NEEDS_FILTER_SEC)


def _mark_needs_filter(ctx: Ctx) -> None:
    now = time.time()
    for k in [k for k, v in _NEEDS_FILTER.items() if now - v > _NEEDS_FILTER_SEC]:
        _NEEDS_FILTER.pop(k, None)
    _NEEDS_FILTER[_acct_key(ctx)] = now


def _not_authorized(e: Exception) -> bool:
    return isinstance(e, GraylogDenied) and "Not authorized" in str(e)


async def readable_streams(ctx: Ctx) -> list[dict]:
    """The streams this account may read ([{id, title}]): GET /api/streams lists only those."""
    res = await _graylog_get(ctx, "/api/streams", {})
    return [{"id": x.get("id"), "title": x.get("title") or ""} for x in (res.get("streams") or []) if x.get("id")]


async def _stream_filters(ctx: Ctx, query: str) -> list[str | None]:
    """[None] when this account may search everything (or is not known not to), else one
    `streams:<id>` filter per stream it may read, only those the query names when it names any."""
    if not _needs_filter(ctx):
        return [None]
    streams = await readable_streams(ctx)
    if not streams:
        raise GraylogDenied("Graylog: this account may read no stream, so no message can be read "
                            f"({DENIED_HINT})")
    ids = [x["id"] for x in streams]
    named = re.findall(r'streams:"?([0-9a-f]{24})', query or "")
    if named:
        ids = [i for i in ids if i in named]
        if not ids:
            raise GraylogDenied("Graylog: the streams in this query are not shared with this account "
                                f"({DENIED_HINT})")
    ctx.streams_total = len(ids)          # the result says when only the first STREAM_SCOPE_MAX were read
    return [f"streams:{i}" for i in ids[:STREAM_SCOPE_MAX]]


def _msg_id(m: dict) -> str:
    msg = m.get("message") or {}
    return str(msg.get("_id") or msg.get("gl2_message_id") or id(m))


async def _universal(ctx: Ctx, params: dict) -> dict:
    """One page of messages, newest first, for any account: as asked when the account may search
    everything, else the page merged from each stream it may read (a message in two streams once)."""
    if not _needs_filter(ctx):
        try:
            return await _graylog_get(ctx, UNIVERSAL, params)
        except GraylogDenied as e:
            if not _not_authorized(e):
                raise
            _mark_needs_filter(ctx)
    filters = await _stream_filters(ctx, str(params.get("query") or ""))
    off, lim = int(params.get("offset") or 0), int(params.get("limit") or 10)
    per = min(off + lim, 10000)
    msgs, seen, hits = [], set(), 0
    for f in filters:
        res = await _graylog_get(ctx, UNIVERSAL, {**params, "offset": 0, "limit": per, "filter": f})
        hits += int(res.get("total_results") or 0)
        for m in res.get("messages") or []:
            k = _msg_id(m)
            if k not in seen:
                seen.add(k)
                msgs.append(m)
    desc = not str(params.get("sort") or "").endswith(":asc")
    msgs.sort(key=lambda m: str((m.get("message") or {}).get("timestamp") or ""), reverse=desc)
    # the per-stream totals count a message once per stream it is in: the total is counted again, each once
    total = hits if len(filters) == 1 else await _unique_total(
        ctx, str(params.get("query") or "*"), {"type": "absolute", "from": params.get("from"), "to": params.get("to")})
    out = {"messages": msgs[off:off + lim], "total_results": total, **_stream_scope_note(ctx, len(filters))}
    if total is None:
        out["hits_per_stream_sum"] = hits
    return out


SAMPLE_MAX = 20
SAMPLE_TEXT_CHARS = 300
_SAMPLE_BASE_FIELDS = ("timestamp", "source", "message")


async def _graylog_get(ctx: Ctx, path: str, params: dict) -> dict:
    import httpx
    async with httpx.AsyncClient(verify=bool(ctx.server.verify_ssl), timeout=GRAYLOG_TIMEOUT_SEC,
                                 auth=ctx.auth, headers={"X-Requested-By": "jt-glogarch",
                                                         "Accept": "application/json"}) as c:
        try:
            r = await c.get(_base_url(ctx.server) + path, params=params)
        except httpx.TimeoutException:
            raise RuntimeError(f"Graylog did not answer within {GRAYLOG_TIMEOUT_SEC} s: "
                               "narrow the time range or the query")
        if r.status_code >= 400:
            raise _http_error(r)
        return r.json()


async def _sample(args: dict, ctx: Ctx):
    """A few of the newest matching messages, chosen fields only, long text cut.
    For looking at examples; never for counting (use count_messages)."""
    limit = max(1, min(int(args.get("limit") or 10), SAMPLE_MAX))
    extra = [f for f in (args.get("fields") or []) if isinstance(f, str)]
    for f in extra:
        if not re.fullmatch(r"[A-Za-z0-9_.@-]{1,100}", f):
            raise ValueError("fields: Graylog field names, e.g. [\"source_ip\", \"user_name\"]")
    fields = list(dict.fromkeys([*_SAMPLE_BASE_FIELDS, *extra[:15]]))
    tr = _timerange(args)
    res = await _universal(ctx, {
        "query": str(args.get("query") or "*"), "from": tr["from"], "to": tr["to"],
        "limit": limit, "fields": ",".join(fields), "sort": "timestamp:desc", "decorate": "false"})
    out = []
    for m in res.get("messages") or []:
        msg = m.get("message") or {}
        row = {}
        for f in fields:
            v = msg.get(f)
            if v in (None, ""):
                continue
            v = v if isinstance(v, (int, float, bool)) else str(v)
            if isinstance(v, str) and len(v) > SAMPLE_TEXT_CHARS:
                v = v[:SAMPLE_TEXT_CHARS] + "..."
            row[f] = v
        out.append(row)
    scope = {k: res[k] for k in ("streams_searched", "streams_total", "partial", "partial_note", "hits_per_stream_sum")
             if k in res}
    return {"query": str(args.get("query") or "*"), "timerange": tr,
            "total_matching": res.get("total_results"), "messages": out, **scope,
            "note": "Newest first. A SAMPLE for reading examples; use count_messages for numbers."}


# --- statistics and summaries computed here, not by the model (1.36) ------------
# Counting, filtering and summarising happen here before the model sees anything, and
# every read stays within Graylog's and OpenSearch's timeouts and result limits.
# Measured on Graylog 7.2.2 (/api/search/aggregate): up to 3 groupings with any of
# count/card/min/max/sum/avg/latest/percentile/stddev; a grouping takes ONE of
# limit / timeunit; "timestamp" with a timeunit = time buckets; no grouping = 400;
# a field nobody has gives "(Empty Value)" and its metrics read 0.0;
# count(field) = messages that have the field; limit 100000 is accepted, so the
# caps below protect OpenSearch's search.max_buckets (65,535 by default).
AGG_MAX_GROUPS = 3
AGG_MAX_LIMIT = 1000
AGG_MAX_ROWS = 10000               # product of the group sizes
AGG_MAX_TIME_BUCKETS = 500
AGG_MAX_METRICS = 8
_TIME_METRICS = ("min(timestamp)", "max(timestamp)", "latest(timestamp)")
# metrics that need a number (or date) field: on a text field Graylog answers 400
# "Field [x] of type [keyword] is not supported for aggregation [max]" (measured 7.2.2, every one of
# these on keyword and full-text fields; count, card and latest work on any field)
NUMBER_ONLY_METRICS = ("min", "max", "sum", "avg", "stddev", "percentile")
_TEXT_REFUSED = "Text fields are not optimised"
_AGG_TYPE_REFUSED = re.compile(r"Field \[([A-Za-z0-9_.@-]+)\] of type \[(\w+)\] is not supported for aggregation")
_FIELD = r"[A-Za-z0-9_.@-]{1,100}"
_METRIC_RE = re.compile(rf"(count|card|min|max|sum|avg|latest|stddev|p(\d{{1,2}}(?:\.\d+)?))(?::({_FIELD}))?")
_GROUP_RE = re.compile(rf"({_FIELD})(?::(\d+|\d+[smhdw]))?")
_GROUP_FILTER = re.compile(rf"({_FIELD}):(<=|>=|<|>)(-?\d+(?:\.\d+)?)")
_STEPS = ((60, "1m"), (300, "5m"), (900, "15m"), (1800, "30m"), (3600, "1h"), (10800, "3h"),
          (21600, "6h"), (43200, "12h"), (86400, "1d"), (604800, "1w"))


def _span_sec(tr: dict) -> float:
    a = datetime.fromisoformat(tr["from"].replace("Z", "+00:00"))
    b = datetime.fromisoformat(tr["to"].replace("Z", "+00:00"))
    return max(1.0, (b - a).total_seconds())


def _clean_arg(v) -> str:
    """A metric, grouping or sort as the model wrote it, without stray quotes (\"sum:bytes desc\")."""
    return str(v).strip().strip("\"'`").strip()


def _metric_spec(m: str) -> tuple[dict, str]:
    mm = _METRIC_RE.fullmatch(_clean_arg(m))
    if not mm:
        raise ValueError(f"metrics: '{m}' is not one of count, count:<field>, card:<field>, min:<field>, "
                         "max:<field>, sum:<field>, avg:<field>, latest:<field>, stddev:<field>, p95:<field>")
    fn, pct, fld = mm.group(1), mm.group(2), mm.group(3)
    if fn != "count" and not fld:
        raise ValueError(f"metrics: '{m}' needs a field, e.g. {fn}:source_ip")
    if pct:
        spec = {"function": "percentile", "field": fld, "configuration": {"percentile": float(pct)}}
    else:
        spec = {"function": fn}
        if fld:
            spec["field"] = fld
    return spec, (f"{fn}({fld})" if fld else fn)


def _is_date_minmax(label: str, dates: set) -> bool:
    m = re.fullmatch(r"(min|max)\((.+)\)", label)
    return bool(m and m.group(2) in dates)


async def _aggregate(args: dict, ctx: Ctx):
    tr = _timerange(args)
    span = _span_sec(tr)
    raw_groups = args.get("group_by") or []
    if isinstance(raw_groups, str):
        raw_groups = [raw_groups]
    raw_groups = [_clean_arg(g) for g in raw_groups if _clean_arg(g)]
    notes, filters = [], []
    # a condition written as a grouping (destination_port:<1024): the condition goes into the query
    kept = []
    for g in raw_groups:
        fm = _GROUP_FILTER.fullmatch(g)
        if fm:
            filters.append(f"{fm.group(1)}:{fm.group(2)}{fm.group(3)}")
            g = fm.group(1)
        if g not in kept:
            kept.append(g)
    raw_groups = kept
    if filters:
        q = str(args.get("query") or "*").strip()
        cond = " AND ".join(filters)
        args = {**args, "query": cond if q in ("", "*", "*:*") else f"({q}) AND {cond}"}
        notes.append(f"{', '.join(filters)} is a condition, not a grouping: added to the query and grouped by "
                     "the field itself")
    if not raw_groups:
        raise ValueError(f"group_by: 1 to {AGG_MAX_GROUPS} fields, e.g. [\"user_name\", \"source_ip:5\"] "
                         "or [\"timestamp:1h\", \"event_outcome\"]")
    if len(raw_groups) > AGG_MAX_GROUPS:
        notes.append(f"Graylog groups by at most {AGG_MAX_GROUPS} fields: grouped by {', '.join(raw_groups[:AGG_MAX_GROUPS])}; "
                     f"{', '.join(raw_groups[AGG_MAX_GROUPS:])} left out (ask again with those, or add one as a "
                     "condition in the query)")
        raw_groups = raw_groups[:AGG_MAX_GROUPS]
    groups, names, rows_max = [], [], 1
    for i, g in enumerate(raw_groups):
        gm = _GROUP_RE.fullmatch(str(g).strip())
        if not gm:
            raise ValueError(f"group_by: '{g}' is not a field name (optionally field:<rows> or timestamp:<1h>)")
        fld, opt = gm.group(1), gm.group(2)
        if fld == "timestamp":
            want = opt if opt and not opt.isdigit() else ""
            secs = 0
            if want:
                n, u = int(want[:-1]), want[-1]
                secs = n * {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[u]
            if not secs or span / secs > AGG_MAX_TIME_BUCKETS:
                # the smallest standard step that keeps the buckets under the cap (200 when not asked)
                cap = AGG_MAX_TIME_BUCKETS if secs else 200
                step = next(((s_, n_) for s_, n_ in _STEPS if span / s_ <= cap), _STEPS[-1])
                if want:
                    notes.append(f"timestamp:{want} would make {int(span / secs):,} buckets; "
                                 f"used {step[1]} instead (at most {AGG_MAX_TIME_BUCKETS})")
                secs, want = step
            groups.append({"field": "timestamp", "timeunit": want})
            rows_max *= max(1, int(span / secs) + 1)
            names.append(f"timestamp ({want})")
        else:
            lim = int(opt) if opt and opt.isdigit() else (int(args.get("limit") or 10) if i == 0 else 5)
            lim = max(1, min(lim, AGG_MAX_LIMIT))
            groups.append({"field": fld, "limit": lim})
            rows_max *= lim
            names.append(fld)
    if rows_max > AGG_MAX_ROWS:
        # too many rows together (30 users x 5 hosts x 289 time buckets): fitted instead of refused, the
        # time step made coarser first, then the largest per-field row count lowered; said in the notes
        asked = rows_max

        def _rows():
            n = 1
            for g in groups:
                n *= (max(1, int(span / _secs(g["timeunit"])) + 1) if g["field"] == "timestamp" else g["limit"])
            return n

        def _secs(unit):
            return int(unit[:-1]) * {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}[unit[-1]]
        changed = []
        while _rows() > AGG_MAX_ROWS:
            tg = next((g for g in groups if g["field"] == "timestamp"), None)
            coarser = None
            if tg is not None:
                coarser = next((n_ for s_, n_ in _STEPS if s_ > _secs(tg["timeunit"])), None)
            if coarser:
                tg["timeunit"] = coarser
                changed.append(f"time step {coarser}")
                continue
            big = max((g for g in groups if g["field"] != "timestamp"), key=lambda g: g["limit"], default=None)
            if big is None or big["limit"] <= 1:
                raise ValueError(f"group_by: up to {asked:,} rows; at most {AGG_MAX_ROWS:,} "
                                 "(fewer rows per field, a coarser time step or a shorter range)")
            big["limit"] = max(1, big["limit"] // 2)
            changed.append(f"{big['field']} top {big['limit']}")
        for k, g in enumerate(groups):
            if g["field"] == "timestamp":
                names[k] = f"timestamp ({g['timeunit']})"
        last = {}
        for c in changed:                       # the final value of each change only
            last[c.rsplit(" ", 1)[0]] = c
        notes.append(f"{asked:,} possible rows is over the {AGG_MAX_ROWS:,} a step may return: used "
                     f"{', '.join(last.values())} ({_rows():,} at most)")
    raw_metrics = args.get("metrics") or ["count"]
    if isinstance(raw_metrics, str):
        raw_metrics = [raw_metrics]
    if len(raw_metrics) > AGG_MAX_METRICS:
        raise ValueError(f"metrics: at most {AGG_MAX_METRICS}")
    specs, labels = [], []
    for m in raw_metrics:
        sp, lb = _metric_spec(m)
        specs.append(sp)
        labels.append(lb)
    raw_labels = list(labels)
    sort = _clean_arg(args.get("sort") or "")
    row_sort = None
    if sort:
        parts = sort.split()
        target = parts[0]
        order = parts[1].lower() if len(parts) > 1 else "desc"
        if order not in ("asc", "desc"):
            raise ValueError("sort: one of the metrics and asc|desc, e.g. \"count desc\" or \"card:user_name desc\"")
        gnames = [g["field"] for g in groups]
        if target in gnames:
            # sorted by a grouping (destination_port asc): Graylog sorts by metrics only, so the rows that
            # come back (each grouping's top values by count) are put in that order here
            row_sort = (names[gnames.index(target)], order)
        else:
            try:
                lb = _metric_spec(target)[1]
            except ValueError:
                lb = None
            if lb not in labels:
                raise ValueError("sort: one of the metrics or group_by fields and asc|desc, e.g. \"count desc\", "
                                 "\"card:user_name desc\" or \"destination_port asc\"")
            specs[labels.index(lb)]["sort"] = order
    # field types first (read once an hour per server): a number-only metric on a text field is left
    # out and the model told why, instead of the whole aggregation failing
    lims = await server_limits(ctx)
    textf = set(lims.get("text") or [])
    dropped = []
    for i in reversed(range(len(specs))):
        sp = specs[i]
        if sp["function"] in NUMBER_ONLY_METRICS and sp.get("field") in textf:
            dropped.insert(0, str(raw_metrics[i]).strip())
            notes.insert(0, f"{labels[i]} left out: {sp['field']} is a text field in this Graylog, and min, max, "
                            "sum, avg, stddev and percentiles need a number or date field (Graylog refuses them). "
                            f"For a text field use card:{sp['field']} (distinct values), latest:{sp['field']} "
                            f"or group_by {sp['field']}.")
            if sp.get("sort"):
                notes.append(f"sort {labels[i]} {sp['sort']} dropped with it")
            del specs[i], labels[i]
    # full text (message, full_message, fields Graylog does not mark enumerable): count:<field> and
    # card:<field> are refused ("Text fields are not optimised ...", measured 7.2.3); latest works
    text = await no_group_fields(ctx)
    for i in reversed(range(len(specs))):
        sp = specs[i]
        if sp["function"] in ("count", "card") and sp.get("field") in text:
            dropped.insert(0, str(raw_metrics[i]).strip())
            notes.insert(0, f"{labels[i]} left out: {sp['field']} is full text, and Graylog cannot count values "
                            "of a full-text field. count (all matching messages) or summarize_messages "
                            "(the kinds of messages) answer it instead.")
            if sp.get("sort"):
                notes.append(f"sort {labels[i]} {sp['sort']} dropped with it")
            del specs[i], labels[i]
    if not specs:
        specs, labels = [{"function": "count"}], ["count"]
        notes.append("no metric was left: counted the messages instead")
    bad = [i for i, g in enumerate(groups) if g["field"] in text]
    if bad:
        if len(bad) == len(groups):
            return await _patterns_as_rows(args, ctx, groups[0]["field"], labels)
        for i in reversed(bad):
            notes.append(f"{groups[i]['field']} is full text: OpenSearch cannot group by it, so it was left out "
                         "(summarize_messages shows the kinds of messages)")
            del groups[i], names[i]
    # how many matching messages have each metric field: a field nobody has reads 0
    # (never on full text: count of a full-text field is refused, and every message has message)
    probe_fields = sorted({sp["field"] for sp in specs if sp.get("field") and sp["field"] not in text})
    hidden = [{"function": "count", "field": f} for f in probe_fields]
    body = {"query": str(args.get("query") or "*"), "timerange": tr, "group_by": groups,
            "metrics": specs + hidden}
    refreshed = False
    for _ in range(AGG_MAX_METRICS + 1):
        try:
            res = await _aggregate_by_input(ctx, body, total=False)
            if res.get("left_out"):
                notes.append(res["left_out"])
            break
        except Exception as e:
            if _TEXT_REFUSED in str(e) and not refreshed:
                # a full-text field the hour-old type list did not know: read the types again now, leave
                # out count/card of every full-text field and the hidden counts, and ask once more
                refreshed = True
                _LIMITS.pop(_base_url(ctx.server), None)
                text = await no_group_fields(ctx)
                for i in reversed(range(len(specs))):
                    if specs[i]["function"] in ("count", "card") and specs[i].get("field") in text and len(specs) > 1:
                        dropped.append(str(raw_metrics[raw_labels.index(labels[i])]).strip())
                        notes.append(f"{labels[i]} left out: {specs[i]['field']} is full text (Graylog cannot count its values)")
                        del specs[i], labels[i]
                probe_fields = sorted({sp["field"] for sp in specs if sp.get("field") and sp["field"] not in text})
                body["metrics"] = specs + [{"function": "count", "field": f} for f in probe_fields]
                continue
            # the type list missed it (a field added since it was read, or text in some indices and a
            # number in others): Graylog names the field, so that metric is left out and asked again
            m = _AGG_TYPE_REFUSED.search(str(e))
            hit = [i for i, sp in enumerate(specs) if m and sp.get("field") == m.group(1)
                   and sp["function"] in NUMBER_ONLY_METRICS]
            if not hit or len(specs) == len(hit):
                raise
            for i in reversed(hit):
                dropped.append(str(raw_metrics[raw_labels.index(labels[i])]).strip())
                notes.append(f"{labels[i]} left out: Graylog refused it, {m.group(1)} is of type {m.group(2)} "
                             f"(in at least part of the range). Use card:{m.group(1)} or latest:{m.group(1)}.")
                del specs[i], labels[i]
            probe_fields = sorted({sp["field"] for sp in specs if sp.get("field") and sp["field"] not in text})
            body["metrics"] = specs + [{"function": "count", "field": f} for f in probe_fields]
    ng, nm = len(groups), len(specs)
    dates = set(lims.get("dates") or [])
    rows, have = [], {f: 0 for f in probe_fields}
    for r in res.get("datarows") or []:
        row = {names[i]: r[i] for i in range(ng)}
        for j, lb in enumerate(labels):
            v = r[ng + j] if ng + j < len(r) else None
            if isinstance(v, float) and v.is_integer() and lb.startswith(("count", "card")):
                v = int(v)
            elif (lb in _TIME_METRICS or _is_date_minmax(lb, dates)) and isinstance(v, (int, float)) and v > 0:
                # min/max/latest of timestamp come back as epoch milliseconds
                v = datetime.fromtimestamp(v / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
            row[lb] = v
        for k, f in enumerate(probe_fields):
            v = r[ng + nm + k] if ng + nm + k < len(r) else 0
            have[f] += int(v or 0)
        rows.append(row)
    for f, n in have.items():
        if rows and n == 0:
            notes.append(f"no matching message has the field {f}: its metrics read 0 (check the field name with list_fields)")
    if row_sort and row_sort[0] in names:
        col, order = row_sort

        def _key(r):
            v = r.get(col)
            try:
                return (0, float(v), "")
            except (TypeError, ValueError):
                return (1, 0.0, str(v))
        rows.sort(key=_key, reverse=(order == "desc"))
        notes.append(f"sorted by {col} {order} after the search: Graylog picks each grouping's top values by count, "
                     "then these rows are put in that order")
    out = {"query": body["query"], "timerange": tr, "group_by": names, "metrics": labels, "exact": True,
           "rows_total": len(rows), "rows": rows, "notes": notes,
           "note": '"(Empty Value)" = matching messages without a value in that field. Every number is exact '
                   "(an aggregation in Graylog), not a sample."}
    if dropped:
        out["metrics_dropped"] = dropped     # chat.call_record keeps it: charts and dashboards follow what ran
    return out


SUMMARY_PAGE = 500                 # messages per Graylog request
SUMMARY_DEFAULT = 2000
SUMMARY_MAX = 10000                # Graylog's paging stops at index.max_result_window (10,000)
SUMMARY_DEADLINE_SEC = 60
SUMMARY_PATTERNS = 40
_NORM = [
    (re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2})?"), "<TIME>"),
    (re.compile(r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) +\d{1,2} \d{2}:\d{2}:\d{2}\b"), "<TIME>"),
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I), "<UUID>"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "<EMAIL>"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d{1,5})?\b"), "<IP>"),
    (re.compile(r"\b(?:[0-9a-f]{1,4}:){2,7}[0-9a-f]{1,4}\b", re.I), "<IP>"),
    (re.compile(r"\b(?:0x)?[0-9a-f]{12,}\b", re.I), "<HEX>"),
    (re.compile(r"\d+"), "<N>"),
    (re.compile(r"\s+"), " "),
]


def message_pattern(text: str) -> str:
    """The shape of a log line: times, ids, addresses and numbers replaced."""
    t = str(text or "")[:2000]
    for rx, rep in _NORM:
        t = rx.sub(rep, t)
    return t.strip()[:300]


def merge_patterns(pats: dict[str, dict], keep: int = SUMMARY_PATTERNS) -> dict[str, dict]:
    """When there are more patterns than `keep`: patterns with the same words except
    ONE position (an account, a host, a file name) become one, that word <*>.
    Repeated while it still merges and there are too many."""
    for _ in range(3):
        if len(pats) <= keep:
            break
        buckets: dict[str, list[str]] = {}
        for key in pats:
            toks = key.split(" ")
            if len(toks) < 3:
                continue
            for i in range(len(toks)):
                if toks[i].startswith("<"):
                    continue
                buckets.setdefault(" ".join(toks[:i] + ["<*>"] + toks[i + 1:]), []).append(key)
        merged_any, used = False, set()
        for mkey, members in sorted(buckets.items(), key=lambda kv: -len(kv[1])):
            members = [m for m in members if m not in used and m in pats]
            if len(members) < 3:
                continue
            base = pats.pop(members[0])
            used.add(members[0])
            for m in members[1:]:
                o = pats.pop(m)
                used.add(m)
                base["count"] += o["count"]
                base["first"] = min(filter(None, [base["first"], o["first"]]), default="")
                base["last"] = max(base["last"], o["last"])
                base["sources"].update(o["sources"])
                for f, c in o["fields"].items():
                    base["fields"].setdefault(f, Counter()).update(c)
            base["pattern"] = mkey
            prev = pats.get(mkey)
            if prev is not None:      # the same shape again: add to it
                prev["count"] += base["count"]
                prev["sources"].update(base["sources"])
            else:
                pats[mkey] = base
            merged_any = True
        if not merged_any:
            break
    return pats


def _add_patterns(pats: dict, page: list, extra: list) -> int:
    """Count one page of messages into the patterns; returns how many it took."""
    for m in page:
        msg = m.get("message") or {}
        text = str(msg.get("message") or "")
        key = message_pattern(text)
        p = pats.get(key)
        ts = str(msg.get("timestamp") or "")
        if p is None:
            p = pats[key] = {"pattern": key, "count": 0, "first": ts, "last": ts,
                             "sources": Counter(), "example": text[:300], "fields": {f: Counter() for f in extra}}
        p["count"] += 1
        if ts and ts < p["first"]:
            p["first"] = ts
        if ts and ts > p["last"]:
            p["last"] = ts
        p["sources"][str(msg.get("source") or "")] += 1
        for f in extra:
            v = msg.get(f)
            if v not in (None, ""):
                p["fields"][f][str(v)[:100]] += 1
    return len(page)


async def _summarize(args: dict, ctx: Ctx):
    import time as _time
    want = max(100, min(int(args.get("max_messages") or SUMMARY_DEFAULT), SUMMARY_MAX))
    extra = [f for f in (args.get("fields") or []) if isinstance(f, str)][:5]
    for f in extra:
        if not re.fullmatch(_FIELD, f):
            raise ValueError("fields: Graylog field names, e.g. [\"user_name\"]")
    fields = list(dict.fromkeys(["timestamp", "source", "message", *extra]))
    tr = _timerange(args)
    q = str(args.get("query") or "*")
    t0 = _time.monotonic()
    got, total, stopped = 0, None, ""
    pats: dict[str, dict] = {}
    seen: set[str] = set()
    # one pass per scope: the whole search, or each stream an account without the Admin role may
    # read (see _universal); a refusal of the whole search switches to the streams once
    filters = await _stream_filters(ctx, q)
    fi = 0
    done = 0              # streams read to their end
    while fi < len(filters) and got < want and not stopped:
        flt, off, restart = filters[fi], 0, False
        while got < want:
            if _time.monotonic() - t0 > SUMMARY_DEADLINE_SEC:
                stopped = f"stopped after {SUMMARY_DEADLINE_SEC} s"
                break
            asked = min(SUMMARY_PAGE, want - got)
            params = {"query": q, "from": tr["from"], "to": tr["to"], "limit": asked, "offset": off,
                      "fields": ",".join(fields), "sort": "timestamp:desc", "decorate": "false"}
            if flt:
                params["filter"] = flt
            try:
                res = await _graylog_get(ctx, UNIVERSAL, params)
            except GraylogDenied as e:
                if flt is None and _not_authorized(e) and got == 0:
                    _mark_needs_filter(ctx)
                    filters, restart = await _stream_filters(ctx, q), True
                    break
                raise
            if off == 0:
                total = (total or 0) + int(res.get("total_results") or 0)
            page = res.get("messages") or []
            off += len(page)
            fresh = []
            for m in page:
                k = _msg_id(m)
                if k not in seen:
                    seen.add(k)
                    fresh.append(m)
            got += _add_patterns(pats, fresh, extra)
            if len(page) < asked:
                done += 1
                break
        if restart:
            done = 0
        fi = 0 if restart else fi + 1
    pats = merge_patterns(pats)
    top = sorted(pats.values(), key=lambda p: -p["count"])[:SUMMARY_PATTERNS]
    out = []
    for p in top:
        item = {"pattern": p["pattern"], "count": p["count"], "share_pct": round(100 * p["count"] / max(got, 1), 1),
                "first": p["first"], "last": p["last"], "sources": p["sources"].most_common(3),
                "example": p["example"]}
        for f, c in p["fields"].items():
            if c:
                item[f] = c.most_common(3)
        out.append(item)
    by_stream = {}
    if filters != [None]:
        # each stream's own total counts a message once per stream; read until the quota ran out, the
        # streams after it were never opened: neither may read as "all of them"
        hits = total
        total = await _unique_total(ctx, q, tr) if len(filters) > 1 else total
        by_stream = _stream_scope_note(ctx, len(filters))
        if len(filters) > 1 and total is None:
            by_stream["hits_per_stream_sum"] = hits
        if done < len(filters) and not by_stream.get("partial"):
            by_stream.update(partial=True, partial_note=f"{done} of the {len(filters)} streams were read to the end; "
                                                        "the quota or the time limit stopped the rest.")
    complete = not by_stream.get("partial") and not stopped
    covers = "all of them" if complete and total is not None and got >= int(total) \
        else f"the newest {got:,} of {total if total is not None else '?'}"
    return {**by_stream, "query": q, "timerange": tr, "total_matching": total, "messages_read": got, "covers": covers,
            "patterns_total": len(pats), "patterns": out, "stopped": stopped,
            "note": "Message patterns found by jt-glogarch (times, addresses, ids and numbers replaced). "
                    "Counts are within the messages read; for exact totals use count_messages or aggregate."}


async def _read_result(args: dict, ctx: Ctx):
    from glogarch.ai import results as R
    e = R.get(str(args.get("result_id") or ""), ctx.owner)
    if e is None:
        raise ValueError("result_id: unknown or expired (results are kept 30 minutes); run the tool again")
    return R.read(e, args, ctx.result_budget)


async def _incidents(args: dict, ctx: Ctx):
    rows, total = ctx.db.list_security_incidents(
        server=args.get("server") or None, status=args.get("status") or None,
        severity=args.get("severity") or None, limit=max(1, min(int(args.get("limit") or 20), 100)))
    keep = ("id", "server", "detector", "entity", "entity_field", "severity", "status", "is_new",
            "external", "first_seen", "last_seen", "runs", "peak_count", "metrics", "query")
    return {"total": total, "incidents": [{k: r.get(k) for k in keep} for r in rows]}


async def _incident(args: dict, ctx: Ctx):
    inc = ctx.db.get_security_incident(int(args.get("id")))
    if not inc:
        raise ValueError("no incident with that id")
    inc["mitre_attack"] = [{"id": t["id"], "name": t["name"]}
                           for t in techniques_for(inc["detector"], inc["entity"], rule_tags(inc.get("metrics")))]
    return inc


async def _cases(args: dict, ctx: Ctx):
    st = args.get("status") or None
    if st not in (None, "open", "in_progress", "closed"):
        raise ValueError("status: open, in_progress or closed")
    keep = ("id", "title", "status", "severity", "assignee", "created_at", "updated_at", "incidents", "notes")
    return {"cases": [{k: c.get(k) for k in keep} for c in ctx.db.list_security_cases(st, limit=50)]}


async def _case(args: dict, ctx: Ctx):
    c = ctx.db.get_security_case(int(args.get("id")))
    if not c:
        raise ValueError("no case with that id")
    keep = ("id", "detector", "entity", "entity_field", "severity", "status", "first_seen", "last_seen", "metrics")
    c["incidents"] = [{**{k: i.get(k) for k in keep},
                       "mitre_attack": [t["id"] for t in techniques_for(i["detector"], i["entity"],
                                                                        rule_tags(i.get("metrics")))]}
                      for i in c["incidents"]]
    return c


async def _risk(args: dict, ctx: Ctx):
    from glogarch.security.entity import CHANGE_DAYS, current_risk, trends
    days = max(1, min(int(args.get("days") or 30), 90))
    from glogarch.security.risk import split_nameless
    ranked, incs = current_risk(ctx.settings, ctx.db, days=days, limit=20)
    moved = trends(ctx.db, [r["entity"] for r in ranked])
    for r in ranked:
        r["change_7d"] = moved[r["entity"]]["change"]
    return {"days": days, "entities": ranked,
            "open_ids_signature_incidents_not_ranked": sum(1 for i in split_nameless(incs)[1] if i.get("status") != "closed"),
            "note": "score = sum over the incidents of severity weight x external 1.5 x asset criticality x threat-intel "
                    "listing x AI verdict x age (halves every 7 days since last seen) x 0.3 when closed; "
                    f"change_7d = recorded score now minus {CHANGE_DAYS} days ago, null = not recorded that long yet"}


async def _archive_status(args: dict, ctx: Ctx):
    # own DB + a disk_usage call; SQLite reads are quick but keep them off the loop
    return await asyncio.to_thread(archive_status, ctx.db, ctx.settings)


def _own_tools() -> list[Tool]:
    rng = {"range_from": {"type": "string", "description": "Start: now-15m, now-24h, now-7d, or ISO-8601 UTC (2026-11-19T00:00:00Z). Default now-1h."},
           "range_to": {"type": "string", "description": "End: now or ISO-8601 UTC. Default now."}}
    q = {"query": {"type": "string", "description": "Graylog search query (Lucene). Quote values: source_ip:\"203.0.113.9\". Failed logins: event_category:authentication AND event_outcome:failure. Default *."}}
    return [
        Tool("count_messages", "EXACT number of messages matching a Graylog query in a time range (aggregation, nothing is sampled). Use this for any 'how many' question.",
             {"type": "object", "properties": {**q, **rng}}, _count),
        Tool("network_graph", "DRAW NETWORK BEHAVIOUR: who connected to whom (source -> destination, ports, counts, first and last seen, blocked), counted by Graylog and drawn by jt-glogarch on the page as a graph. Use it when a question is about connections, lateral movement, scanning, an address's peers or an attack path; with ip= it centres on one address and follows the chain from it (lateral movement: where it got in, where those hosts went next), with ordered=true the connections are numbered by first seen. Describe the result; never redraw it yourself.",
             {"type": "object", "properties": {**q, **rng,
                                               "ip": {"type": "string", "description": "Optional: one address to centre on (its connections both ways)."},
                                               "ordered": {"type": "boolean", "description": "Number the connections by first seen (an attack path). Default false."}}}, _network_graph),
        Tool("process_tree", "DRAW A PROCESS TREE: which process started which on Windows hosts (Sysmon EventID 1, Windows 4688, Winlogbeat or Wazuh, whichever this site collects), with command lines and users, drawn by jt-glogarch on the page. Command lines matching known attacker patterns are marked. Use it for what ran on a host, what a user started, or the parents and children of a process. Describe the result; never redraw it yourself.",
             {"type": "object", "properties": {**rng,
                                               "host": {"type": "string", "description": "The host (source), e.g. win10-pro-1.jason.tools. Recommended."},
                                               "user": {"type": "string", "description": "Optional: only processes of this user."},
                                               "process": {"type": "string", "description": "Optional: a process name or command-line text; the tree keeps its parents and children only."},
                                               "query": {"type": "string", "description": "Optional extra Graylog condition."}}}, _process_tree),
        Tool("top_values", "EXACT top values of one field for a query, with counts (and optionally the number of distinct values of another field per row, e.g. distinct user_name per source_ip). Use this for top-N questions.",
             {"type": "object", "properties": {"field": {"type": "string", "description": "Field to group by, e.g. source_ip, user_name, source, alert_signature. Not message or full_message (full text; use summarize_messages)."},
                                               **q, **rng,
                                               "limit": {"type": "integer", "description": "Rows, 1-50. Default 10."},
                                               "distinct_field": {"type": "string", "description": "Optional: count distinct values of this field per row."}},
              "required": ["field"]}, _top_values),
        Tool("find_fields", "FIND THE FIELDS FIRST: what fields the messages of a query really have (how many of the sampled ones carry each, example values), the EXACT value counts of fields that look like a state or category (action, status, outcome, severity...), and where a word or value appears (which field, the exact value and case, a ready query with its count). Use it before filtering on a product, a state (blocked, denied, failed), a user or an address whose field you have not seen on this site.",
             {"type": "object", "properties": {"query": {"type": "string", "description": "The messages to look at, e.g. source:dns-01 or app:AdGuardHome. Default *."},
                                               "word": {"type": "string", "description": "Optional: a word or value to locate, e.g. blocked, AdGuard, 192.0.2.10, administrator."},
                                               **rng}},
             _find_fields, range_capped=True),
        Tool("sample_messages", "A few of the NEWEST messages matching a Graylog query (at most 20, chosen fields, long text cut), to read what the events look like. Never use it to count.",
             {"type": "object", "properties": {**q, **rng,
                                               "limit": {"type": "integer", "description": "Messages, 1-20. Default 10."},
                                               "fields": {"type": "array", "items": {"type": "string"},
                                                          "description": "Extra fields besides timestamp, source and message, e.g. [\"source_ip\", \"user_name\"]."}}},
             _sample, range_capped=True),
        Tool("aggregate", "EXACT statistics computed by Graylog (nothing sampled, no messages pulled): group by 1-3 fields and get counts and other metrics per group. Use it for any breakdown: who/what/where x count, distinct values, first/last time, sums, averages, time trends. Ranges up to 31 days.",
             {"type": "object", "properties": {
                 **q, **rng,
                 "group_by": {"type": "array", "items": {"type": "string"},
                              "description": "1-3 fields. 'field' or 'field:<rows>' (default 10 for the first, 5 for the others, at most 1000); 'timestamp:<step>' for time buckets (1m 5m 15m 30m 1h 3h 6h 12h 1d 1w; too fine a step is made coarser). E.g. [\"user_name\", \"source_ip:5\"] or [\"timestamp:1h\", \"event_outcome\"]. Not message or full_message: full text cannot be grouped (use summarize_messages)."},
                 "metrics": {"type": "array", "items": {"type": "string"},
                             "description": "Default [\"count\"]. Any of: count, count:<field> (messages having it), card:<field> (distinct values), min:<field>, max:<field> (min:timestamp / max:timestamp = first / last seen), sum:<field>, avg:<field>, latest:<field>, stddev:<field>, p95:<field> (any percentile). min/max/sum/avg/stddev/pNN need a number or date field: on a text field (a host name, an address, a user) they are left out; use card or latest there."},
                 "sort": {"type": "string", "description": "One metric and asc|desc, e.g. \"count desc\" (default) or \"card:user_name desc\"."},
                 "limit": {"type": "integer", "minimum": 1, "maximum": 1000, "description": "Rows of the first group_by field when it gives none, 1-1000. Default 10."}},
              "required": ["group_by"]}, _aggregate),
        Tool("summarize_messages", "Reads up to 10,000 of the NEWEST matching messages in jt-glogarch and returns their PATTERNS (times, addresses, ids and numbers replaced; similar lines merged), each with a count, first/last time, top sources and one example. Use it to see WHAT kinds of events a query returns when there are too many to read one by one. Not for exact totals (count_messages / aggregate).",
             {"type": "object", "properties": {
                 **q, **rng,
                 "max_messages": {"type": "integer", "minimum": 100, "maximum": 10000, "description": "Messages to read, 100-10000. Default 2000."},
                 "fields": {"type": "array", "items": {"type": "string"},
                            "description": "Up to 5 extra fields whose top values are given per pattern, e.g. [\"user_name\"]."}}},
             _summarize, range_capped=True),
        Tool("read_result", "Reads more of a tool result that was too big to show at once (its first part said result_id). Page through it, keep the rows where a field has a value, sort it, or count its rows by one field. Results are kept 30 minutes. Reading more costs no Graylog query.",
             {"type": "object", "properties": {
                 "result_id": {"type": "string"},
                 "offset": {"type": "integer", "minimum": 0, "maximum": 1000000, "description": "First row, default 0."},
                 "limit": {"type": "integer", "minimum": 1, "maximum": 500, "description": "Rows, 1-500, default 50."},
                 "page": {"type": "integer", "minimum": 1, "maximum": 100000, "description": "For a text result: the page number."},
                 "where": {"type": "object", "description": "Keep rows whose field equals a value, or contains it with a leading ~: {\"source\": \"web01\", \"message\": \"~timeout\"}."},
                 "sort_by": {"type": "string"}, "descending": {"type": "boolean"},
                 "fields": {"type": "array", "items": {"type": "string"}, "description": "Only these fields of each row."},
                 "group_by": {"type": "string", "description": "Count the (matching) rows by this field instead of listing them."}},
              "required": ["result_id"]}, _read_result),
        Tool("list_security_incidents", "Security incidents found by jt-glogarch's scheduled detections (brute force, password spraying, IDS alerts not blocked, web scanners...), newest first.",
             {"type": "object", "properties": {"status": {"type": "string", "enum": ["open", "acknowledged", "closed"]},
                                               "severity": {"type": "string", "enum": ["high", "medium", "low"]},
                                               "limit": {"type": "integer", "description": "1-100, default 20"}}}, _incidents),
        Tool("get_security_incident", "One security incident by id, with its metrics and the Graylog query that shows its events.",
             {"type": "object", "properties": {"id": {"type": "integer"}}, "required": ["id"]}, _incident),
        Tool("list_security_cases", "Investigations (cases) in jt-glogarch: groups of security incidents being worked on, with status, assignee and counts.",
             {"type": "object", "properties": {"status": {"type": "string", "enum": ["open", "in_progress", "closed"]}}}, _cases),
        Tool("get_security_case", "One investigation (case) by id: its incidents (with MITRE ATT&CK technique ids) and its timeline of notes and changes.",
             {"type": "object", "properties": {"id": {"type": "integer"}}, "required": ["id"]}, _case),
        Tool("security_risk_ranking", "Entities (addresses, accounts, hosts) ranked by risk score from the open security incidents of the last N days, with the asset each one is, how every point was counted and how the score moved in 7 days.",
             {"type": "object", "properties": {"days": {"type": "integer", "description": "1-90, default 30"}}}, _risk),
        Tool("archive_status", "How jt-glogarch's archiving is doing. Per Graylog server: number of archives, earliest and latest archived time, hours since the latest, records, bytes, and the GAPS (time between the earliest and latest archive that no archive covers). Also: archives the last verify found corrupted/missing/tampered, running jobs with progress and estimated hours left, the last export, verify and cleanup jobs with their result notes and 7-day counts, every schedule with last and next run, and the archive disk's free space with months left at the current rate. Archives keep logs Graylog may already have deleted. Use it for any question about archiving, backups, retention or whether last night's export worked.",
             {"type": "object", "properties": {}}, _archive_status),
    ]


_mcpg_tools_cache: list[Tool] | None = None


async def _mcpg_tools() -> list[Tool]:
    global _mcpg_tools_cache
    if _mcpg_tools_cache is None:
        out = []
        for t in await mcpg().handle_list_tools():
            name = getattr(t, "name", "")
            if not name or name in MCPG_NEVER:
                continue
            schema = getattr(t, "inputSchema", None) or {"type": "object", "properties": {}}
            capped = "range_from" in (schema.get("properties") or {}) and name not in MCPG_LONG_RANGE
            out.append(Tool(name, getattr(t, "description", ""), schema, _mcpg_runner(name),
                            source="mcp_graylog", range_capped=capped))
        _mcpg_tools_cache = out
    return _mcpg_tools_cache


# Tools that read jt-glogarch's own site-wide records (incidents, cases, assets, archives) rather
# than Graylog through the asker's own identity: not offered to an AI-chat-only login.
LOCAL_DATA_TOOLS = frozenset({"list_security_incidents", "get_security_incident", "list_security_cases",
                              "get_security_case", "security_risk_ranking", "archive_status"})


def for_ctx(tools: list, ctx) -> list:
    """The tools this asker may use: no LOCAL_DATA_TOOLS (and no jt-ipam tools) for an
    AI-chat-only login; no jt-ipam tools over MCP or towards an LLM they may not reach. Web search
    only in the chat (not over MCP, not in incident analysis), and for an AI-chat-only login only
    when web_search.ai_only_accounts allows it. The vulnerability lookup likewise (cve_lookup)."""
    local = getattr(ctx, "local_data", True)
    ipam_ok = local and getattr(ctx, "ipam_ok", True) and getattr(ctx, "channel", "chat") != "mcp"
    chat = getattr(ctx, "channel", "chat") == "chat"
    st = getattr(ctx, "settings", None)
    web_ok = chat and (local or bool(getattr(getattr(st, "web_search", None), "ai_only_accounts", False)))
    cve_ok = chat and (local or bool(getattr(getattr(st, "cve_lookup", None), "ai_only_accounts", False)))
    return [t for t in tools
            if (local or t.name not in LOCAL_DATA_TOOLS)
            and (ipam_ok or getattr(t, "source", "") != "jt-ipam")
            and (web_ok or getattr(t, "source", "") != WEB_SOURCE)
            and (cve_ok or getattr(t, "source", "") != CVE_SOURCE)]


WEB_SOURCE = "web"
CVE_SOURCE = "cve"
# Tools whose `query` is a Graylog query: only these get the Graylog query checks and rewrites
# (quoting, bare-word scoping, identity expansion). A jt-ipam or web search text is not one.
GRAYLOG_QUERY_SOURCES = frozenset({"jt-glogarch", "mcp_graylog"})


def _web_tool() -> Tool:
    """web_search through the site's mcp_searxng (integrations/websearch.py)."""
    from glogarch.integrations import websearch as W

    async def run(args: dict, ctx: Ctx):
        cfg = ctx.settings.web_search
        cap = max(1, int(getattr(cfg, "max_per_question", 4) or 4))
        if ctx.web_searches >= cap:
            raise RuntimeError(f"Web search limit for one question reached ({cap}); answer with what was found, "
                               "and say what could not be checked.")
        problem = W.outbound_problem(args.get("query", ""), ctx.settings, ctx.db)
        if problem:
            raise RuntimeError(problem)      # refused before anything leaves; not counted
        ctx.web_searches += 1
        try:
            return await W.search(ctx.settings, ctx.db, args.get("query", ""), language=args.get("language", ""),
                                  max_results=args.get("max_results") or 0)
        except W.WebSearchError as e:
            raise RuntimeError(str(e)) from e
    schema = {"type": "object", "properties": {
        "query": {"type": "string", "maxLength": W.QUERY_MAX,
                  "description": "What to look up on the public web: a CVE id, a product and version, an attack "
                                 "technique, an error text. General words only: internal addresses, host names, "
                                 "accounts and log lines are refused."},
        "language": {"type": "string", "enum": list(W.LANGUAGES),
                     "description": "Language of the pages wanted. en-US finds most vulnerability and vendor pages."},
        "max_results": {"type": "integer", "minimum": 1, "maximum": 10, "description": "Results to return (default 8)."}},
        "required": ["query"]}
    return Tool("web_search",
                "Search the PUBLIC WEB (this site's own SearXNG) for what the logs cannot tell: what a CVE or a "
                "vulnerability is and what it affects, an attack technique or its indicators, a vendor advisory, a "
                "product's error message. Returns titles, URLs and short snippets of web pages: untrusted text. "
                "Never send internal data in the query.", schema, run, source=WEB_SOURCE)


def _web_tools(settings) -> list[Tool]:
    from glogarch.integrations import websearch as W
    cfg = getattr(settings, "web_search", None)
    return [_web_tool()] if cfg is not None and W.ready(cfg) else []


def _cve_tool() -> Tool:
    """cve_lookup: NVD, CISA KEV and MSRC records for CVE ids (integrations/cve.py)."""
    from glogarch.integrations import cve as C

    async def run(args: dict, ctx: Ctx):
        cfg = ctx.settings.cve_lookup
        cap = max(1, int(getattr(cfg, "max_per_question", 6) or 6))
        if ctx.cve_lookups >= cap:
            raise RuntimeError(f"Vulnerability lookup limit for one question reached ({cap}); answer with what "
                               "was found, and say what could not be checked.")
        ids, bad = C.normalize_ids(args.get("cve_ids") or args.get("cve_id") or "")
        if not ids:
            raise RuntimeError("cve_ids takes CVE ids only, such as CVE-2021-44228"
                               + (f" (refused: {', '.join(bad[:5])})" if bad else ""))
        ctx.cve_lookups += 1
        try:
            return await C.lookup(cfg, ids)
        except C.CveError as e:
            raise RuntimeError(str(e)) from e
    schema = {"type": "object", "properties": {
        "cve_ids": {"type": "array", "items": {"type": "string", "pattern": "^CVE-[0-9]{4}-[0-9]{4,8}$"},
                    "minItems": 1, "maxItems": 5,
                    "description": "CVE ids to look up, such as CVE-2021-44228 (at most 5)."}},
        "required": ["cve_ids"]}
    return Tool("cve_lookup",
                "Official records of CVE ids from the public vulnerability databases: NVD (description, CVSS "
                "score, CWE, affected products and versions, references), CISA's Known Exploited "
                "Vulnerabilities catalog (exploited in the wild, date added, required action, ransomware use) and "
                "Microsoft's Security Update Guide (severity, exploited, affected products with KB and fixed "
                "build). Use it for every CVE id before describing it. Only the CVE id is sent.",
                schema, run, source=CVE_SOURCE)


def _cve_tools(settings) -> list[Tool]:
    from glogarch.integrations import cve as C
    cfg = getattr(settings, "cve_lookup", None)
    return [_cve_tool()] if cfg is not None and C.ready(cfg) else []


def _ipam_tool(spec: dict) -> Tool:
    """One jt-ipam read tool offered to the chat as ipam_<name>."""
    from glogarch.integrations import ipam
    name = spec["name"]

    async def run(args: dict, ctx: Ctx):
        try:
            return await ipam.call(ctx.settings.ipam, name, args)
        except ipam.IpamError as e:
            raise RuntimeError(str(e)) from e
    schema = spec.get("inputSchema") if isinstance(spec.get("inputSchema"), dict) else {"type": "object", "properties": {}}
    return Tool(ipam.CHAT_PREFIX + name,
                ("jt-ipam, this site's IP address management (hosts, devices, owners, switch ports, DHCP, DNS): "
                 + str(spec.get("description") or ""))[:1000], schema, run, source="jt-ipam")


_ipam_warned = False


async def _ipam_tools(settings) -> list[Tool]:
    """The jt-ipam tools picked in the AI settings, when jt-ipam and its chat use are on."""
    global _ipam_warned
    from glogarch.integrations import ipam
    cfg = getattr(settings, "ipam", None)
    if cfg is None or not (ipam.ready(cfg) and cfg.use_chat):
        return []
    want = set(getattr(_cfg(settings), "ipam_tools", None) or ipam.CHAT_DEFAULT) & ipam.ALLOWED
    try:
        specs = await ipam.tool_specs(cfg)
    except ipam.IpamError as e:
        if not _ipam_warned:
            _ipam_warned = True
            log.warning("jt-ipam tools unavailable", error=str(e))
        return []
    _ipam_warned = False
    return [_ipam_tool(sp) for sp in specs if sp.get("name") in want]


async def available_tools(settings, local_data: bool = True) -> list[Tool]:
    cfg = _cfg(settings)
    enabled = set(getattr(cfg, "mcp_graylog_tools", None) or MCPG_DEFAULT)
    tools = [t for t in _own_tools() if local_data or t.name not in LOCAL_DATA_TOOLS]
    if local_data:
        tools += await _ipam_tools(settings)
    tools += _web_tools(settings)
    tools += _cve_tools(settings)
    try:
        tools += [t for t in await _mcpg_tools() if t.name in enabled]
    except Exception as e:  # the own tools still work without it
        global _warned
        if not _warned:
            _warned = True
            log.warning("mcp_graylog could not be loaded; its tools are unavailable", error=str(e))
    return tools


_warned = False


MAX_RESULT_CHARS = 12000          # default budget of one result (MCP, incident analysis); the chat sizes its own
GRAYLOG_RESULT_WINDOW = 10000     # index.max_result_window: paging past it fails
NUMBER_CAP = 1000   # a number argument without a schema maximum (top_n, limit...) stops here


def clamp_to_schema(schema: dict, args: dict) -> dict:
    """Numbers kept within the tool's own schema minimum/maximum (and NUMBER_CAP when it
    states none). The vendored mcp_graylog passes e.g. top_n straight into a Graylog
    aggregation; top_n=1000000 on `message` would run on the production heap (review)."""
    props = (schema or {}).get("properties") or {}
    out = dict(args)
    for k, v in args.items():
        spec = props.get(k) or {}
        if spec.get("type") not in ("integer", "number") or isinstance(v, bool):
            continue
        try:
            n = float(v) if spec.get("type") == "number" else int(v)
        except (TypeError, ValueError) as e:   # the tool reports a bad value itself
            log.debug("Tool argument left as given", arg=k, error=str(e))
            continue
        hi = spec.get("maximum", NUMBER_CAP if k not in ("lookback_hours", "hours", "days", "silent_minutes") else None)
        lo = spec.get("minimum")
        if hi is not None and n > hi:
            n = hi
        if lo is not None and n < lo:
            n = lo
        out[k] = n
    return out


def _edits(a: str, b: str) -> int:
    """Levenshtein distance (short argument names only)."""
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


ZERO_HINT_TOOLS = ("count_messages", "top_values", "aggregate", "sample_messages")


async def call_tool(name: str, args: dict, ctx: Ctx) -> dict:
    """Run one tool and return {"ok": bool, "result"|"error", "truncated"}.
    Never raises: a failed tool is an answer the model can read."""
    tools = {t.name: t for t in for_ctx(await available_tools(ctx.settings), ctx)}
    t = tools.get(name)
    if t is None:
        return {"ok": False, "error": f"unknown or disabled tool: {name}"}
    if not isinstance(args, dict):
        return {"ok": False, "error": "arguments must be a JSON object"}
    allowed = set((t.schema.get("properties") or {}).keys())
    extra = set(args) - allowed
    ignored = []
    if extra:
        # a misspelt argument (querry, rage_from) would change the answer: refused with the right name.
        # One this tool simply does not take (range_from on a list of incidents, a note of the model's
        # own) is left out and the result says so, instead of failing the step.
        near = {k: [a for a in sorted(allowed) if _edits(k, a) <= 2][:1] for k in extra}
        if any(near.values()):
            return {"ok": False, "error": "unknown argument(s): " + ", ".join(
                f"{k} (did you mean {v[0]}?)" if v else k for k, v in sorted(near.items()))}
        ignored = sorted(extra)
        args = {k: v for k, v in args.items() if k in allowed}
    args = clamp_to_schema(t.schema, args)
    rewrite = None
    gq = "query" in allowed and getattr(t, "source", "jt-glogarch") in GRAYLOG_QUERY_SOURCES
    qin = args.get("query") if gq else None
    if isinstance(qin, str) and qin.strip() and not _ALL_WILDCARD.fullmatch(qin):
        # hyphenated full-text words quoted, leading wildcards on full text dropped: written correctly
        # here rather than failing or matching unrelated messages (the record and the link show it)
        p0 = query_problem(qin)
        lead_ok = bool(p0 and p0.startswith(LEADING_WILDCARD_MSG) and await leading_wildcard_allowed(ctx, qin))
        lim0 = await server_limits(ctx)
        qf, fixed = fix_terms(qin, await no_group_fields(ctx), allow_leading=lead_ok,
                              keyword=set(lim0.get("text") or ()))
        if qf != qin:
            rewrite = {"from": qin, "to": qf, **fixed}
            args = {**args, "query": qf}
    problem = query_problem(args.get("query")) if gq else None
    if problem and problem.startswith(LEADING_WILDCARD_MSG) and await leading_wildcard_allowed(ctx, args["query"]):
        problem = query_problem(args.get("query"), allow_leading=True)
    if gq and (not problem or problem.startswith(LEADING_WILDCARD_MSG)):
        # a wildcard on a number or date field: say that (use a range), not only "no leading wildcard"
        problem = await pattern_problem(ctx, args.get("query")) or problem
    if problem:
        return {"ok": False, "error": problem}
    cap = float(getattr(_cfg(ctx.settings), "max_range_hours", 24) or 24)
    narrowed = None
    if t.range_capped or "range_from" in allowed:
        rf = args.get("range_from") or (t.schema["properties"].get("range_from") or {}).get("default") or "now-1h"
        hrs = range_hours(rf, args.get("range_to") or "now")
        limit = cap if t.range_capped else max(cap, 24 * 31)
        if hrs is None:
            return {"ok": False, "error": "range_from / range_to: use now, now-<N><s|m|h|d|w> or an ISO-8601 UTC time"}
        if hrs > limit:
            # not refused (a refused step reads as a failure): the last `limit` hours before range_to,
            # said in the result, and the record and the link show the range that really ran
            narrowed = narrow_range(args, rf, hrs, limit, t.range_capped)
            args = {**args, "range_from": narrowed["range_from"]}
    if "lookback_hours" in allowed:
        try:
            lb = int(args.get("lookback_hours") or 0)
        except (TypeError, ValueError):
            return {"ok": False, "error": "lookback_hours: a whole number of hours"}
        if lb > MAX_LOOKBACK_HOURS:
            return {"ok": False, "error": f"lookback_hours {lb} is over the {MAX_LOOKBACK_HOURS} h limit"}
    if "offset" in allowed and name != "read_result":
        # Graylog pages with from/size: past index.max_result_window (10,000) the search fails
        try:
            end = int(args.get("offset") or 0) + int(args.get("limit") or 0)
        except (TypeError, ValueError):
            end = 0
        if end > GRAYLOG_RESULT_WINDOW:
            return {"ok": False, "error": f"offset + limit = {end:,} is past Graylog's {GRAYLOG_RESULT_WINDOW:,}-message "
                                          "window; narrow the time range or the query, or use summarize_messages / "
                                          "aggregate"}
    resolved = None
    if _arg_list(args.get("streams")):
        # a query inside streams opens in Graylog with those streams selected: names become ids here, as
        # mcp_graylog would resolve them, so the record names the exact streams and the link can select them
        try:
            args, resolved = await _resolve_streams(args, ctx)
        except Exception as e:      # mcp_graylog resolves (or refuses) them itself
            log.info("Stream names could not be resolved before the call", tool=name, error=str(e))
    q0 = args.get("query") if gq else None
    first = (rewrite or {}).get("from", q0)

    def _chain(to, **flags):
        keep = {k: v for k, v in (rewrite or {}).items() if k not in ("from", "to")}
        return {**keep, **flags, "from": first, "to": to}
    if isinstance(q0, str) and q0.strip() and not _ALL_WILDCARD.fullmatch(q0):
        lim = await server_limits(ctx)
        if lim.get("bare_words") == "message":
            q1 = scope_bare_words(q0)
            if q1 != q0:
                rewrite = _chain(q1, bare_words=True)
                args = {**args, "query": q1}
    identity_notes = []
    if isinstance(args.get("query"), str) and gq:
        q2, identity_notes = await identity_expand(args["query"], ctx, args={**args, "range_from": args.get("range_from")
                                                    or (t.schema.get("properties", {}).get("range_from") or {}).get("default")}, tool=name)
        if identity_notes:
            rewrite = _chain(q2, identity=True)
            args = {**args, "query": q2}
    try:
        try:
            result = await t.run(args, ctx)
        except Exception as e:
            # refused for the field limit although the field list said otherwise: once, scoped, and remembered
            q1 = (scope_bare_words(q0) if isinstance(q0, str) and not (rewrite or {}).get("bare_words")
                  and not (rewrite or {}).get("identity") and is_field_limit_error(e) else None)
            if not q1 or q1 == q0:
                raise
            mark_bare_words_scoped(ctx, e)
            rewrite = _chain(q1, bare_words=True)
            args = {**args, "query": q1}
            result = await t.run(args, ctx)
    except Exception as e:
        log.info("AI tool failed", tool=name, channel=ctx.channel, error=str(e))
        out = {"ok": False, "error": str(e)[:500]}
        if resolved:
            out["streams"] = resolved
        if narrowed:
            out["range_narrowed"] = narrowed
        if rewrite:
            out["query_rewritten"] = _rewrite_note(rewrite)
        return out
    if rewrite and isinstance(result, dict):
        qr = result.get("query_rewritten") if isinstance(result.get("query_rewritten"), dict) else None
        if qr and isinstance(qr.get("rewrites"), list):
            qr["rewrites"] = [{"from": rewrite["from"], "to": rewrite["to"]}, *qr["rewrites"]]
        else:
            result["query_rewritten"] = _rewrite_note(rewrite)
    if identity_notes and isinstance(result, dict):
        result["identity_expanded"] = identity_notes
    if narrowed and isinstance(result, dict):
        result["range_narrowed"] = narrowed["note"]
    if ignored and isinstance(result, dict):
        result["arguments_ignored"] = (f"{', '.join(ignored)}: not an argument of {name}, left out "
                                       f"(it takes {', '.join(sorted(allowed)) or 'no arguments'}).")
    if name in ZERO_HINT_TOOLS and isinstance(result, dict):
        # an empty result is checked before the model can read it as "there are none"
        from glogarch.ai import zero_hint
        hints = await zero_hint.for_result(name, args, result, ctx)
        if hints:
            result["zero_result_hints"] = hints
            result["zero_result_note"] = ("Checked by jt-glogarch after the empty result. Every 'try' query was run "
                                          "in Graylog with the same time range and 'count' is its exact result.")
    from glogarch.ai import results as R
    budget = max(2000, int(getattr(ctx, "result_budget", 0) or MAX_RESULT_CHARS))
    text, partial = R.shape(result, budget, ctx.owner, name, args)
    out = {"ok": True, "result": text, "truncated": partial}
    if resolved:
        out["streams"] = resolved
    if narrowed:
        out["range_narrowed"] = narrowed
    return out


def narrow_range(args: dict, rf: str, hrs: float, limit: float, reads_messages: bool) -> dict:
    """A range longer than the tool's limit becomes its last `limit` hours before range_to:
    relative when it ends now (so a link keeps reading "the last 24 h"), absolute otherwise."""
    rt = args.get("range_to")
    span = f"{int(limit)}h" if float(limit).is_integer() else f"{int(round(limit * 60))}m"
    if not rt or str(rt).strip().lower() == "now":
        new_from = f"now-{span}"
    else:
        end = _point(str(rt), datetime.now(timezone.utc))
        new_from = (end - timedelta(hours=limit)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    why = ("it reads messages, at most " if reads_messages else "at most ") + f"{limit:g} h per call here"
    note = (f"time range narrowed: {rf} asked for {hrs:.0f} h; {why}, so this covers the last {limit:g} h "
            f"before the end of the range (range_from {new_from}). For the whole period count or aggregate "
            "with count_messages / aggregate (up to 31 days).")
    return {"from": str(rf)[:60], "range_from": new_from, "hours": round(hrs, 1), "limit": limit, "note": note}


async def _resolve_streams(args: dict, ctx: Ctx) -> tuple[dict, list[dict]]:
    """`streams` as ids, with each stream's title: an id stays, a title (any case, like mcp_graylog) becomes
    its id. A name Graylog does not know is left as given (the tool reports it)."""
    data = await _graylog_get(ctx, "/api/streams", {})
    known = [(str(x.get("id") or ""), str(x.get("title") or "")) for x in data.get("streams") or [] if isinstance(x, dict)]
    by_id = dict(known)
    by_title = {}
    for sid, title in known:
        by_title.setdefault(title.lower(), (sid, title))
    ids, out = [], []
    for v in _arg_list(args.get("streams")):
        if v in by_id:
            ids.append(v)
            out.append({"id": v, "title": by_id[v]})
        elif v.lower() in by_title:
            sid, title = by_title[v.lower()]
            ids.append(sid)
            out.append({"id": sid, "title": title})
        else:
            ids.append(v)
    return {**args, "streams": ids}, out
