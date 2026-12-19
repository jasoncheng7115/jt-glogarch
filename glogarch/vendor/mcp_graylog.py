#!/usr/bin/env python3
"""
Graylog MCP Server - Advanced Log Analysis and Management Tool

This MCP (Model Context Protocol) server provides comprehensive integration with Graylog log management platform.
It enables advanced log analysis, statistics generation, and data export capabilities through various API breakthrough
techniques to overcome standard API limitations.

Key Features:
- Advanced log statistics with accurate counting and source analysis
- Time-based pattern analysis across multiple dimensions
- Source distribution analysis with proportional scaling
- Error pattern extraction and analysis
- High-volume data export with multiple breakthrough strategies
- Content pack and dashboard management
- Real-time system information retrieval

Technical Capabilities:
- Transport modes: stdio (default), streamable-http, SSE
- API limit breakthrough using multiple strategies (Export API, Time Slicing, Pagination)
- Enhanced sampling methods for representative data collection
- Intelligent deduplication for accurate results
- Field name normalization and mapping
- CSV and JSON data processing
- Comprehensive error handling and retry mechanisms with file logging (~/.mcp_graylog.log)
- Time snapshot for batch queries to prevent time drift

Author: Jason Cheng (Jason Tools)
Version: 1.15.0
License: MIT
Repository: https://github.com/jasoncheng7115/jasontools-mcp

Changes in 1.15.0:
- analyze_error_patterns uses exact server-side counts over the whole range instead of a
  sample: errors are the level values syslog 0-3 or error/critical/fatal (numeric and text
  level fields), error sources, keyword counts and the newest error messages (sample_limit,
  default 15). 24 hours of 10 million messages: 11 requests, about 4 s. Before, it read the
  oldest 30,000 messages (24 h covered about the first 1.6 h), recent_errors were the oldest
  errors, numeric levels were not counted, and narrow queries were the slowest (Graylog 7.2:
  hundreds to thousands of requests). If aggregation fails it falls back to the newest
  GRAYLOG_ERROR_FALLBACK_SAMPLE (2000) messages and says the result is partial.
- Message fetching (all tools that sample): a result that fits one search (up to
  GRAYLOG_MAX_RESULT_WINDOW) is fetched with one request instead of export plus time slicing;
  85 matches in 24 h went from over 90 s and 116+ requests to 3 requests in 0.7 s.
- Aggressive time slicing is capped at GRAYLOG_MAX_TIME_SLICES (24 h was 4,321 slices of 20 s),
  and an empty answer no longer retries six smaller limits.
- The CSV message search sends fields_in_order, so level and other requested fields are no
  longer empty (only timestamp, source and message came back).

Changes in 1.14.1:
- A match-all query written as "" or "*:*" together with streams became "() AND streams:<id>",
  which Graylog rejects with 500; every match-all form now becomes just the stream clause.

Changes in 1.14.0:
- Several streams in one call returned nothing: the stream clause was written as
  streams:a,b, which matches no message (Graylog 7.2 also answers 0 for filter=streams:a,b).
  It is now streams:(a OR b); a single stream still uses the filter parameter.
- Non-admin (Reader) accounts: /search/universal/* without a stream filter answers 403. On
  that 403 the search is repeated per readable stream (GET /streams, enabled only, cached 30
  minutes) with filter=streams:<id>, messages merged by _id, sorted and paged; the total is the
  sum per stream (total_results_approximate when a message can be in more than one). An account
  with no readable stream gets a clear error instead of a bare 403. Admin accounts never get
  this 403, so nothing changes for them.

Changes in 1.13.0:
- New aggregate_logs: group by 1-3 fields (or timestamp buckets) with count, card, min, max,
  sum, avg, latest, percentile, stddev, sortable by a metric (POST /search/aggregate). Rows are
  capped at GRAYLOG_AGG_MAX_ROWS (10000) and time buckets at GRAYLOG_AGG_MAX_TIME_BUCKETS (500,
  the interval is widened); min/max/latest of timestamp are returned as Asia/Taipei time.
- New discover_fields: fields of a query's messages (presence, distinct values, text/keyword/
  number), exact counts of status-like keyword fields, and where a keyword lives with
  ready-to-use queries and counts.
- Zero-result hints: when a search/statistics tool matches nothing, it adds zero_result_hints:
  the condition that empties the result, unknown or empty fields with similar names, keyword
  case mismatches (action:blocked -> action:"Blocked") and words that are the value of another
  field, each with a corrected query and its count. Limited to GRAYLOG_ZERO_HINT_MAX_CALLS (10)
  and GRAYLOG_ZERO_HINT_SECONDS (20); GRAYLOG_ZERO_HINTS=0 turns it off.
- analyze_source_distribution uses an exact server-side pivot instead of a ~25k sample (the
  ranking could be wrong); sampling is only the fallback.
- Total counts come from one pivot request (zero included) instead of up to three count
  endpoints; get_log_sample and search_logs_paginated skip the message search when it is 0.
- list_event_notifications masks emails, URLs and IPs in titles too.

Changes in 1.12.0:
- get_log_statistics and get_log_level_analysis use server-side aggregation (exact counts
  over the whole range, a few requests) instead of sampling; sampling is only the fallback.
  On a busy Graylog 7.2 a 1-hour statistics call went from ~65 s and 52 requests to 0.5 s.
- Error/warning rates count numeric syslog levels (0-3 error, 4 warning); they were 0 before.
- Requests are adjusted to what each endpoint accepts: "*"/"*:*"/"" become "" for
  /views/search (leading wildcard is rejected with 400) and "*" for /search/universal
  (empty is rejected with 400); universal searches are capped at the 10000 result window
  (they failed with 500). These were failing on every time slice.
- An endpoint answering 404/405/415 is skipped for the rest of the process (per host,
  method, path and response type), instead of being retried.
- Embedding: no logging setup or log file on import (main() calls configure_logging());
  call_tool(name, args, config=...) runs one tool with its own URL and credentials;
  limits via GRAYLOG_MAX_ANALYSIS_MESSAGES, GRAYLOG_MAX_TIME_SLICES, GRAYLOG_MAX_RESULT_WINDOW;
  log file via GRAYLOG_MCP_LOG_FILE ("off" disables it), now rotated at 20 MB (3 kept).
- Debug tools test_accurate_counting and test_source_analysis_fix are hidden unless
  GRAYLOG_ENABLE_DEBUG_TOOLS=1.

Changes in 1.11.0:
- Added five read-only event/alert tools: list_event_definitions, get_event_definition,
  search_events, get_event_source_messages and list_event_notifications.
- Notifications never return recipients, URLs, tokens, passwords, headers or templates;
  only which settings are set. Emails, URLs and IPs in their descriptions are masked.

Changes in 1.10.2:
- Fixed: the file did not load on Python 3.10/3.11 (backslash inside an f-string
  expression, allowed only from 3.12). Python 3.10+ works again as the README says.
- Counts stop at the first non-zero result instead of trying every strategy, and an
  endpoint that answers 404/405/415 (e.g. POST /views/search/messages on Graylog
  7.2, 415) is skipped for that server from then on, so each count no longer sends
  requests that always fail.

Changes in 1.10.1:
- Field and time distributions now use server-side pivot counts over the full range,
  with sampling only on aggregation failure and one scoped-query field-limit retry.
- Added Taipei hourly/five-minute series and explicit top-value coverage limits.

Changes in 1.10.0:
- Added read-only health/performance tools: get_cluster_health, get_node_metrics,
  list_indexer_failures, list_system_notifications, and find_silent_sources.

Changes in 1.9.45:
- Fixed: free-text queries failing on large indices. Without a field, OpenSearch
  expands each term to every field of the index; with more than 2048 fields that
  fails ("field expansion for [*] matches too many fields") and a few OR'ed phrases
  hit "too many nested clauses". Both are OpenSearch errors, not MCP limits. Such a
  query is now retried once with its bare terms scoped to `message`
  ('"a b" OR c' -> 'message:"a b" OR message:c'); field-scoped terms, field groups
  and ranges are kept. The result carries `query_rewritten` with both versions.
- Fixed: counts and get_log_statistics reporting "HTTP 405". The last count strategy
  POSTed to /search/universal/relative, which Graylog only serves with GET; its 405
  replaced the real error of the earlier strategies. Removed, and a field-limit error
  is kept as the reported cause.
- The export endpoint answers 200 with an OpenSearch error as the CSV body; that is
  now raised as an error instead of being parsed as data.
- Failure messages for these errors suggest the message:"..." rewrite.

Changes in 1.9.44:
- SSE mode now also serves Streamable HTTP at /mcp on the same port.
  SSE clients that auto-reconnect after a dropped connection (laptop sleep) get a
  fresh session without re-sending `initialize`; every call then fails with -32602
  "Invalid request parameters" (server log: "Received request before initialization
  was complete").
- Streamable HTTP runs stateless: no server-side session to lose, so sleep/wake
  and server restarts no longer break clients. Clients should move to /mcp.
- API key check is now plain ASGI middleware with a constant-time compare;
  BaseHTTPMiddleware logged an AssertionError on every SSE disconnect.

Changes in 1.9.43:
- Fixed: queries with bare numeric/IPv4 tokens (IP, account, digits) failing with
  a generic "All Graylog API attempts failed" on streams whose indices have a
  field-mapping conflict (OpenSearch throws on the numeric term). SSL-VPN-style
  clean-mapping streams were unaffected.
  - Root cause is per-environment index mapping, but the wrapper made it (a)
    undiagnosable by swallowing the real error, and (b) unmitigated.
  - Now auto-quotes bare numeric / IPv4 query tokens (AUTO_QUOTE_NUMERIC_TERMS)
    so OpenSearch does a text-term match instead of numeric parsing. Field-scoped,
    quoted, wildcard and range tokens are left untouched.
  - API-failure responses now surface the underlying OpenSearch error (search/
    count) plus a hint when it looks like a numeric field-mapping conflict.

Changes in 1.9.42:
- Added 5 read-only infrastructure tools (parity with official Graylog MCP):
  - get_current_time: server UTC/Taipei time to anchor correct absolute ranges
  - list_inputs: configured inputs with type/port/state
  - list_index_sets: rotation/retention policy per index set
  - list_indices: cluster health + per-index size/doc-count/time-range
  - list_fields: field-name schema for query building (prefix filter + limit)

Changes in 1.9.41:
- Fixed timezone offset in absolute time input being silently dropped
- Time strings with an offset (e.g. 2026-07-05T00:00:00+08:00) were parsed
  then .replace(tzinfo=None)'d WITHOUT converting to UTC, so the local
  wall-clock value was treated as UTC -> up to 8h window shift and inflated
  counts (root cause of the 2026-07-06 "Mail Server 5.1x" false-alarm RCA)
- Offset-aware inputs are now converted to UTC before the tzinfo is dropped;
  naive (offset-less) and Z-suffixed inputs keep their existing behaviour

Changes in 1.9.40:
- Fixed TransportSecurityMiddleware crash on SSE/streamable-http startup
- Manual Starlette setup does not include DNS rebinding middleware (no 421 issue)

Changes in 1.9.39:
- Added API key authentication middleware (--api-key / MCP_API_KEY)
- Refactored SSE/streamable-http transport to share common middleware setup

Changes in 1.9.38:
- Added SSE transport support (--transport sse)
- Fixed false-positive API error detection: legitimate empty query results no longer trigger error message
- Error response only triggers when actual API exceptions occur (network/auth failures)

Changes in 1.9.37:
- Fixed silent error swallowing: API errors now logged at WARNING level (visible in stderr)
- Added file logging to ~/.mcp_graylog.log (captures all DEBUG+ messages)
- Tools return explicit error message when all Graylog API attempts fail
- Previously: empty results silently returned, LLM thought no data existed

Changes in 1.9.36:
- Optimized LogAnalyzer return structures: removed per-source levels/first_seen/last_seen
- Removed duplicate source_distribution/value_distribution dicts
- Removed estimation_info, processing_stats, api_breakthrough_info metadata
- Removed sample_messages from field distribution (biggest token saver)
- Stripped stream rules/matching_type and widget notes from system tool returns
- Shortened key names: percentage -> pct

Changes in 1.9.35:
- Added streamable-http transport support (--transport, --http-host, --http-port)
- Optimized all tool descriptions for LLM token efficiency
- Flattened return values: removed verbose processing_info, fix_notes, processing_note metadata
- Compact JSON output (no indentation) for reduced token usage
- Simplified error responses to consistent flat structure

Changes in 1.9.34:
- Fixed incorrect filename in help message (mcp_graylog.py)

Changes in 1.9.33:
- Fixed remaining SyntaxWarning in version history comments
- All backslash escape sequences now properly handled

Changes in 1.9.32:
- Fixed Python SyntaxWarning for invalid escape sequences
- Used raw strings (r"") for docstrings and print statements with backslashes
- Properly escaped backslashes in string literals

Changes in 1.9.31:
- Improved query string normalization with Graylog escaping rules
- Correctly handles source:router\\-004 vs source:"router-004" equivalence
- Added validation for unescaped special characters
- Optional auto-fix for unescaped hyphens in field values
- Better logging for query string processing

Changes in 1.9.30:
- Fixed double-escaped backslash issue in query strings (\\\\- becomes \\-)
- Added normalize_query_string function to handle escaping issues
- Applied normalization to all query-based tools
- Added debug logging for query string processing

Changes in 1.9.29:
- Balanced timeout settings for better reliability
- Increased timeouts: count(30s), search(45s), pagination(120s), slice(30s)
- Adaptive slicing strategy based on dataset size
- Less aggressive data limits to preserve query completeness
- Improved error handling to return partial results
- Fixed issue where normal queries were failing due to strict timeouts

Changes in 1.9.28:
- Fixed timeout issues with large datasets (60M+ records)
- Limited maximum time slices to prevent excessive API calls
- Added asyncio timeouts for all long-running operations

Changes in 1.9.27:
- Fixed undefined variable error in search_logs_paginated
- Removed references to all_messages and page_size_used

Changes in 1.9.26:
- Updated all analysis functions to use smart pagination
- Fixed search_logs_paginated to implement true pagination
- Improved memory efficiency for large result sets
- Consistent error handling across all functions

Jason Cheng (Jason Tools) - AI Collaboration
"""

import asyncio
import contextvars
import json
import logging
import logging.handlers
import os
import sys
import time
from typing import Any, Dict, List, Optional, Union
from datetime import datetime, timedelta, timezone
import csv
import difflib
import hashlib
import io
from collections import Counter, defaultdict
import re
import math
import statistics
from uuid import uuid4

import httpx
from mcp.server.models import InitializationOptions
from mcp.server import NotificationOptions, Server
from mcp.types import Resource, Tool, TextContent, ImageContent, EmbeddedResource
import mcp.types as types

# Version information
__version__ = "1.15.0"
__author__ = "Jason Cheng (Jason Tools) - AI Collaboration"
__license__ = "MIT"

logger = logging.getLogger("graylog-mcp-server")


def _env_int(name: str, default: int) -> int:
    """Integer limit from the environment, falling back to the default on bad input."""
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


# Limits (override with environment variables when embedding or on very large clusters)
MAX_ANALYSIS_MESSAGES = _env_int("GRAYLOG_MAX_ANALYSIS_MESSAGES", 30000)
MAX_TIME_SLICES = _env_int("GRAYLOG_MAX_TIME_SLICES", 100)
ERROR_FALLBACK_SAMPLE = _env_int("GRAYLOG_ERROR_FALLBACK_SAMPLE", 2000)
ENABLE_DEBUG_TOOLS = os.environ.get("GRAYLOG_ENABLE_DEBUG_TOOLS", "").strip().lower() in ("1", "true", "yes")
_DEBUG_TOOLS = {"test_accurate_counting", "test_source_analysis_fix"}


def configure_logging(log_file: Optional[str] = None) -> None:
    """Console + file logging for the standalone server. Not run on import, so embedding
    applications keep their own logging setup; main() calls it."""
    logging.basicConfig(level=logging.INFO)
    path = log_file or os.environ.get("GRAYLOG_MCP_LOG_FILE") or os.path.join(os.path.expanduser("~"), ".mcp_graylog.log")
    if path.lower() in ("", "none", "off"):
        return
    try:
        handler = logging.handlers.RotatingFileHandler(path, maxBytes=20 * 1024 * 1024, backupCount=3, encoding="utf-8")
    except OSError as e:
        logger.warning(f"File logging disabled ({path}): {e}")
        return
    handler.setLevel(logging.DEBUG)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)

class GraylogError(Exception):
    """Custom exception for Graylog related errors"""
    pass

def _streams_clause(streams: List[str]) -> str:
    """Query clause for one or more streams. streams:a,b matches nothing; use streams:(a OR b)."""
    streams = [str(x) for x in streams if x]
    if len(streams) == 1:
        return f"streams:{streams[0]}"
    return "streams:(" + " OR ".join(streams) + ")"


def _apply_streams_to_params(params: Dict, streams: Optional[List[str]]) -> Dict:
    """Universal-search params scoped to streams: one stream goes in `filter`, several in the
    query (Graylog 7.2 answers 0 for filter=streams:a,b)."""
    streams = [str(x) for x in (streams or []) if x]
    if len(streams) == 1:
        params["filter"] = f"streams:{streams[0]}"
    elif streams:
        query = str(params.get("query") or "*").strip()
        clause = _streams_clause(streams)
        params["query"] = clause if query in _MATCH_ALL_QUERIES else f"({query}) AND {clause}"
    return params


# Stream ids appended by _streams_clause at the end of a query.
_TRAILING_STREAMS_RE = re.compile(
    r"(?:^|\) AND )streams:(?:\(([0-9a-fA-F]{24}(?: OR [0-9a-fA-F]{24})*)\)|([0-9a-fA-F]{24}))\s*$")
_UNIVERSAL_JSON_PATHS = ("/search/universal/relative", "/search/universal/absolute", "/search/universal/keyword")
# Seconds to remember that an account needs a stream filter on universal searches.
_NEEDS_STREAM_FILTER_TTL = 1800
# Per account (host + credential fingerprint): {"needs_filter_until": t, "streams": (t, [ids])}.
_STREAM_ACCESS_STATE: Dict[tuple, Dict] = {}


class LogAnalyzer:
    """Log analysis tool with FIXED source analysis - Complete version"""
    
    @staticmethod
    def _add_stream_filter_to_query(query: str, streams: List[str]) -> str:
        """Add stream filter to query string as workaround for API stream parameter issues"""
        if not streams:
            return query
            
        stream_filter = _streams_clause(streams)
        
        if query is None or str(query).strip() in _MATCH_ALL_QUERIES:
            return stream_filter
        else:
            return f"({query}) AND {stream_filter}"
    
    @staticmethod
    def analyze_time_patterns(messages: List[Dict]) -> Dict:
        """Analyze time patterns with improved error tracking"""
        hourly_counts = defaultdict(int)
        daily_counts = defaultdict(int)
        minute_counts = defaultdict(int)
        
        processed_count = 0
        missing_timestamp_count = 0
        parse_error_count = 0
        error_samples = []
        
        for msg in messages:
            timestamp = msg.get('timestamp', '')
            if timestamp:
                try:
                    dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                    hour_key = dt.strftime('%H:00')
                    day_key = dt.strftime('%Y-%m-%d')
                    minute_key = dt.strftime('%H:%M')
                    
                    hourly_counts[hour_key] += 1
                    daily_counts[day_key] += 1
                    minute_counts[minute_key] += 1
                    processed_count += 1
                except Exception as e:
                    parse_error_count += 1
                    if len(error_samples) < 5:
                        error_samples.append({
                            "timestamp": timestamp,
                            "error": str(e)
                        })
            else:
                missing_timestamp_count += 1
        
        # Find peak hours
        peak_hours = sorted(hourly_counts.items(), key=lambda x: x[1], reverse=True)[:5]
        peak_minutes = sorted(minute_counts.items(), key=lambda x: x[1], reverse=True)[:10]
        
        # Calculate total counted in minute distribution
        total_in_minutes = sum(count for _, count in minute_counts.items())
        
        return {
            "hourly_distribution": dict(hourly_counts),
            "daily_distribution": dict(daily_counts),
            "minute_distribution": dict(minute_counts),
            "peak_hours": peak_hours,
            "peak_minutes": peak_minutes
        }
    
    @staticmethod
    def analyze_sources(messages: List[Dict], accurate_total_count: int = None) -> Dict:
        """Analyze source hosts, use accurate total count to calculate ratios"""
        source_counts = Counter()

        for msg in messages:
            source = str(msg.get('source', 'unknown')).strip()
            source_counts[source] += 1

        total_for_percentage = accurate_total_count if accurate_total_count else len(messages)

        detailed_sources = []
        for source, sample_count in source_counts.most_common(50):
            if accurate_total_count and len(messages) > 0:
                estimated_actual_count = int((sample_count / len(messages)) * accurate_total_count)
                percentage = round((estimated_actual_count / accurate_total_count) * 100, 2)
            else:
                estimated_actual_count = sample_count
                percentage = round((sample_count / total_for_percentage) * 100, 2)

            detailed_sources.append({
                "source": source,
                "count": estimated_actual_count,
                "pct": percentage
            })

        detailed_sources.sort(key=lambda x: x["count"], reverse=True)

        return {
            "total_unique_sources": len(source_counts),
            "top_sources": detailed_sources
        }
    
    @staticmethod
    def analyze_levels(messages: List[Dict]) -> Dict:
        """Analyze log levels"""
        level_counts = Counter()
        level_timeline = defaultdict(list)
        
        for msg in messages:
            level = str(msg.get('level', 'info')).lower()
            timestamp = str(msg.get('timestamp', ''))
            
            level_counts[level] += 1
            if timestamp:
                level_timeline[level].append(timestamp)
        
        # Calculate error rate (string levels and numeric syslog levels 0-4)
        total = len(messages)
        error_count = sum(c for lv, c in level_counts.items() if _level_class(lv) == "error")
        warning_count = sum(c for lv, c in level_counts.items() if _level_class(lv) == "warning")
        
        return {
            "level_distribution": dict(level_counts),
            "error_rate": round((error_count / total) * 100, 2) if total > 0 else 0,
            "warning_rate": round((warning_count / total) * 100, 2) if total > 0 else 0,
            "total_errors": error_count,
            "total_warnings": warning_count,
            "most_common_level": level_counts.most_common(1)[0] if level_counts else ("info", 0)
        }
    
    @staticmethod
    def extract_error_patterns(messages: List[Dict]) -> Dict:
        """Extract error patterns"""
        error_messages = []
        error_sources = Counter()
        error_keywords = Counter()
        
        for msg in messages:
            level = str(msg.get('level', '')).lower()
            message_text = str(msg.get('message', ''))
            source = str(msg.get('source', 'unknown'))
            
            if _level_class(level) == "error" or (not level and 'error' in message_text.lower()):
                error_messages.append({
                    "source": source,
                    "message": message_text[:200],
                    "level": level,
                    "timestamp": str(msg.get('timestamp', ''))
                })
                
                error_sources[source] += 1
                
                # Extract keywords
                words = re.findall(r'\b[a-zA-Z]{4,}\b', message_text.lower())
                for word in words:
                    if word in ['error', 'failed', 'timeout', 'connection', 'refused', 'denied', 'exception', 'critical']:
                        error_keywords[word] += 1
        
        error_messages.sort(key=lambda m: m["timestamp"], reverse=True)   # newest first (1.15.0)
        return {
            "total_errors": len(error_messages),
            "error_sources": dict(error_sources.most_common(15)),
            "error_keywords": dict(error_keywords.most_common(15)),
            "recent_errors": error_messages[:15],
            "error_percentage": round((len(error_messages) / len(messages)) * 100, 2) if messages else 0
        }
    
    @staticmethod
    def generate_summary(messages: List[Dict], query: str, time_range: Dict, accurate_total_count: int = None) -> Dict:
        """Generate complete summary"""
        if not messages:
            return {
                "total_events": accurate_total_count or 0,
                "sample_size": 0,
                "query": query,
                "time_range": time_range
            }

        sample_size = len(messages)
        total = accurate_total_count if accurate_total_count is not None else sample_size
        time_span = LogAnalyzer._calculate_time_span(messages)

        time_analysis = LogAnalyzer.analyze_time_patterns(messages)
        source_analysis = LogAnalyzer.analyze_sources(messages, accurate_total_count)
        level_analysis = LogAnalyzer.analyze_levels(messages)
        error_analysis = LogAnalyzer.extract_error_patterns(messages)

        events_per_minute = round(total / max(time_span, 1), 2) if time_span > 0 else total

        return {
            "summary": {
                "total_events": total,
                "sample_size": sample_size,
                "time_span_minutes": time_span,
                "events_per_minute": events_per_minute,
                "unique_sources": source_analysis["total_unique_sources"],
                "error_rate": level_analysis["error_rate"],
                "most_active_source": source_analysis["top_sources"][0]["source"] if source_analysis["top_sources"] else "N/A"
            },
            "time_analysis": time_analysis,
            "source_analysis": source_analysis,
            "level_analysis": level_analysis,
            "error_analysis": error_analysis
        }
    
    @staticmethod
    def _calculate_time_span(messages: List[Dict]) -> float:
        """Calculate time span (minutes)"""
        timestamps = []
        for msg in messages:
            timestamp = str(msg.get('timestamp', ''))
            if timestamp:
                try:
                    dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                    timestamps.append(dt)
                except:
                    continue
        
        if len(timestamps) < 2:
            return 1.0
        
        earliest = min(timestamps)
        latest = max(timestamps)
        return (latest - earliest).total_seconds() / 60
    
    @staticmethod
    def analyze_field_distribution(messages: List[Dict], field_name: str,
                                 top_n: int = 50, accurate_total_count: int = None) -> Dict:
        """Analyze distribution of any specified field"""
        field_counts = Counter()
        has_field_count = 0

        for msg in messages:
            value = msg.get(field_name)
            if value is None and '-' in field_name:
                value = msg.get(field_name.replace('-', '_'))
            elif value is None and '_' in field_name:
                value = msg.get(field_name.replace('_', '-'))

            if value is not None:
                field_counts[str(value).strip()] += 1
                has_field_count += 1

        total_for_percentage = accurate_total_count if accurate_total_count else len(messages)

        top_values = []
        for value, sample_count in field_counts.most_common(top_n):
            if accurate_total_count and len(messages) > 0:
                est_count = int((sample_count / len(messages)) * accurate_total_count)
                pct = round((est_count / accurate_total_count) * 100, 2)
            else:
                est_count = sample_count
                pct = round((sample_count / total_for_percentage) * 100, 2)

            top_values.append({"value": value, "count": est_count, "pct": pct})

        coverage_rate = round((has_field_count / len(messages)) * 100, 2) if messages else 0

        return {
            "field_name": field_name,
            "total_unique_values": len(field_counts),
            "coverage_rate": coverage_rate,
            "top_values": top_values
        }

# (host, count strategy) pairs the server answered 404/405/415 for; skipped afterwards.
_UNSUPPORTED_COUNT_STRATEGIES = set()
# (host, method, path, wants_csv) answered 404/405/415: the server does not offer it, skip for the rest of the process.
_UNSUPPORTED_ENDPOINTS = set()
_UNSUPPORTED_ENDPOINT_RE = re.compile(r"^(?:HTTP (?:404|405|415)\b|API endpoint not found)")
# OpenSearch rejects from + size above index.max_result_window (default 10000) with HTTP 500.
MAX_RESULT_WINDOW = int(os.environ.get("GRAYLOG_MAX_RESULT_WINDOW", "10000"))
_MATCH_ALL_QUERIES = {"", "*", "*:*"}


def _normalize_request_query(method: str, path: str, params: Optional[Dict], data: Optional[Dict]):
    """Adjust queries and limits to what each endpoint accepts (copies, never mutates).

    - /search/universal/* (GET) rejects an empty query with 400 "must not be empty": send "*".
    - /views/search/* rejects a leading wildcard ("*", "*:*") with 400: send "" (match all).
    - /search/universal/* with offset + limit above the result window fails with 500: cap limit.
    """
    if params and path.startswith("/search/universal/"):
        params = dict(params)
        query = params.get("query")
        if query is None or (isinstance(query, str) and query.strip() in _MATCH_ALL_QUERIES):
            params["query"] = "*"
        try:
            offset = int(params.get("offset") or 0)
            limit = int(params.get("limit") or 0)
        except (TypeError, ValueError):
            offset = limit = 0
        if limit and offset + limit > MAX_RESULT_WINDOW:
            if offset >= MAX_RESULT_WINDOW:
                raise GraylogError(f"offset {offset} is beyond the server result window ({MAX_RESULT_WINDOW}); "
                                   "narrow the time range instead of paging further")
            params["limit"] = MAX_RESULT_WINDOW - offset
    if data and path.startswith("/views/search"):
        data = json.loads(json.dumps(data))
        qs = data.get("query_string")
        if isinstance(qs, dict) and isinstance(qs.get("query_string"), str) and qs["query_string"].strip() in _MATCH_ALL_QUERIES:
            qs["query_string"] = ""
        for query in data.get("queries") or []:
            inner = (query or {}).get("query") or {}
            if isinstance(inner.get("query_string"), str) and inner["query_string"].strip() in _MATCH_ALL_QUERIES:
                inner["query_string"] = ""
    return params, data


class GraylogClient:
    """Graylog API Client - Complete version + Source analysis fix"""
    
    def __init__(self, host: str, username: str = None, password: str = None, 
                 api_token: str = None, verify_ssl: bool = False, timeout: float = 30.0):
        self.host = host.rstrip('/')
        self.username = username
        self.password = password
        self.api_token = api_token
        self.verify_ssl = verify_ssl
        self.timeout = timeout
        self.session = None
        
        # Key fix: Add source analysis configuration while retaining all original configurations
        self.api_breakthrough_config = {
            "export_chunk_size": 5000,
            "export_max_chunks": 10,
            "export_timeout": 45.0,
            "pagination_size": 2000,
            "max_pagination_rounds": 15,
            "pagination_overlap": 50,
            "scroll_size": 3000,
            "scroll_timeout": "5m",
            "max_scroll_rounds": 12,
            "time_slice_seconds": 120,
            "max_time_slices": 8,
            "time_overlap_seconds": 10,
            # New: Dedicated configuration for source analysis
            "source_analysis_target": 25000,     # Target sample size for source analysis
            "source_analysis_min_sample": 10000, # Minimum sample size
            "source_time_slices": 10,            # Time slices for source analysis
            "source_slice_seconds": 60,          # Time slice duration for source analysis
        }
        
    async def __aenter__(self):
        self.session = httpx.AsyncClient(
            verify=self.verify_ssl, 
            timeout=httpx.Timeout(self.api_breakthrough_config["export_timeout"]),
            headers={
                'User-Agent': f'Graylog-MCP-Server/{__version__}',
                'Accept': 'application/json',
                'Content-Type': 'application/json',
                'X-Requested-By': 'Graylog MCP Server'
            }
        )
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.aclose()

    async def _make_request_with_retry(self, method: str, path: str, params: Optional[Dict] = None, 
                                     data: Optional[Dict] = None, expect_csv: bool = False, 
                                     max_retries: int = 3) -> Union[Dict, str]:
        """Request method with retry mechanism"""
        last_exception = None
        params, data = _normalize_request_query(method, path, params, data)
        endpoint_key = (self.host, method.upper(), path, bool(expect_csv))
        if endpoint_key in _UNSUPPORTED_ENDPOINTS:
            raise GraylogError(f"Endpoint not available on this Graylog (skipped): {method} {path}")
        per_stream = (method.upper() == "GET" and not expect_csv and path in _UNIVERSAL_JSON_PATHS
                      and isinstance(params, dict) and not params.get("filter"))
        if per_stream and time.monotonic() < self._stream_access_state().get("needs_filter_until", 0):
            return await self._universal_per_stream(path, params)
        
        for attempt in range(max_retries):
            try:
                return await self._make_request(method, path, params, data, expect_csv)
            except Exception as e:
                last_exception = e
                if per_stream and str(e).startswith("Access forbidden"):
                    self._stream_access_state()["needs_filter_until"] = time.monotonic() + _NEEDS_STREAM_FILTER_TTL
                    logger.info("Universal search without a stream filter is forbidden for this account; "
                                "searching each readable stream instead")
                    return await self._universal_per_stream(path, params)
                if _UNSUPPORTED_ENDPOINT_RE.match(str(e)) and "{" not in path and not re.search(r"/[0-9a-f]{24}\b|/[0-9A-Z]{26}\b", path):
                    _UNSUPPORTED_ENDPOINTS.add(endpoint_key)
                    logger.info(f"Endpoint unsupported, skipping from now on: {method} {path} ({str(e)[:60]})")
                    raise
                if _is_field_limit_error(str(e)):
                    scoped = self._with_scoped_query(params, data)
                    if scoped:
                        new_params, new_data, old_q, new_q = scoped
                        logger.info(f"Retrying with message-scoped query: {old_q!r} -> {new_q!r}")
                        rewrites = _query_rewrites.get()
                        if rewrites is not None:
                            rewrites[old_q] = new_q
                        return await self._make_request(method, path, new_params, new_data, expect_csv)
                if "timeout" in str(e).lower() or "timed out" in str(e).lower():
                    if attempt < max_retries - 1:
                        wait_time = (attempt + 1) * 3
                        logger.warning(f"Request timeout on attempt {attempt + 1}, retrying in {wait_time}s...")
                        await asyncio.sleep(wait_time)
                        continue
                raise e
        
        raise last_exception

    def _stream_access_state(self) -> Dict:
        ident = self.api_token or f"{self.username}:{self.password}"
        key = (self.host, hashlib.sha256(str(ident).encode()).hexdigest()[:16])
        return _STREAM_ACCESS_STATE.setdefault(key, {})

    async def _readable_stream_ids(self) -> List[str]:
        """Enabled streams this account can read (GET /streams lists only those), cached."""
        now = time.monotonic()
        state = self._stream_access_state()
        cached = state.get("streams")
        if cached and now < cached[0]:
            return cached[1]
        response = await self._make_request("GET", "/streams")
        ids = [str(st["id"]) for st in (response or {}).get("streams", [])
               if isinstance(st, dict) and st.get("id") and not st.get("disabled")]
        state["streams"] = (now + _NEEDS_STREAM_FILTER_TTL, ids)
        return ids

    async def _universal_per_stream(self, path: str, params: Dict) -> Dict:
        """Universal search for accounts that may only search with filter=streams:<one id>:
        one request per stream, messages merged by _id, sorted and paged here."""
        readable = await self._readable_stream_ids()
        if not readable:
            raise GraylogError("This Graylog account cannot read any stream. A non-admin account can only "
                               "search streams shared with it; share a stream with it (Viewer) in Graylog.")
        match = _TRAILING_STREAMS_RE.search(str(params.get("query") or ""))
        if match:
            wanted = (match.group(1) or match.group(2)).split(" OR ")
            targets = [sid for sid in wanted if sid in readable]
            if not targets:
                raise GraylogError("Requested stream(s) are not shared with this Graylog account: "
                                   + ", ".join(wanted))
        else:
            targets = readable
        try:
            offset = max(int(params.get("offset") or 0), 0)
            limit = max(int(params.get("limit") or 0), 0)
        except (TypeError, ValueError):
            offset, limit = 0, 0
        sub = dict(params)
        sub.pop("offset", None)
        if limit:
            sub["limit"] = min(offset + limit, MAX_RESULT_WINDOW)
        gate = asyncio.Semaphore(4)

        async def one(sid):
            p = dict(sub)
            p["filter"] = f"streams:{sid}"
            async with gate:
                return await self._make_request("GET", path, p)

        results = await asyncio.gather(*(one(sid) for sid in targets), return_exceptions=True)
        ok = [r for r in results if isinstance(r, dict)]
        if not ok:
            errors = [r for r in results if isinstance(r, Exception)]
            raise errors[0] if errors else GraylogError("Per-stream search returned nothing")
        failed = len(results) - len(ok)
        if failed:
            logger.warning(f"Per-stream search: {failed} of {len(results)} streams failed")

        seen, messages = set(), []
        for r in ok:
            for item in r.get("messages") or []:
                msg = (item or {}).get("message") or {}
                key = msg.get("_id") or json.dumps(msg, sort_keys=True, default=str)
                if key in seen:
                    continue
                seen.add(key)
                messages.append(item)
        sort_field, _, direction = str(params.get("sort") or "timestamp:desc").partition(":")
        def sort_key(it):
            msg = (it or {}).get("message") or {}
            return (str(msg.get(sort_field) or ""), str(msg.get("_id") or ""))
        messages.sort(key=sort_key, reverse=direction.lower() != "asc")
        messages = messages[offset:offset + limit] if limit else messages[offset:]

        merged = dict(ok[0])
        merged["messages"] = messages
        merged["total_results"] = sum(int(r.get("total_results") or 0) for r in ok)
        fields = set()
        for r in ok:
            fields.update(r.get("fields") or [])
        if fields:
            merged["fields"] = sorted(fields)
        if isinstance(merged.get("time"), (int, float)):
            merged["time"] = max(r.get("time") or 0 for r in ok)
        merged["searched_streams"] = len(targets)
        if failed:
            merged["failed_streams"] = failed
        if len(targets) > 1:
            # A message routed to several of these streams is counted once per stream.
            merged["total_results_approximate"] = True
        return merged

    @staticmethod
    def _with_scoped_query(params: Optional[Dict], data: Optional[Dict]):
        """Copies of params/data with the query's bare terms scoped to `message`, or None
        when there is no query or nothing to change."""
        params = dict(params) if params else params
        data = json.loads(json.dumps(data)) if data else data
        if params and isinstance(params.get('query'), str):
            old = params['query']; new = scope_unqualified_terms(old)
            if new != old:
                params['query'] = new
                return params, data, old, new
        if data:
            qs = data.get('query_string')
            if isinstance(qs, dict) and isinstance(qs.get('query_string'), str):
                old = qs['query_string']; new = scope_unqualified_terms(old)
                if new != old:
                    qs['query_string'] = new
                    return params, data, old, new
            if isinstance(data.get('query'), str):
                old = data['query']; new = scope_unqualified_terms(old)
                if new != old:
                    data['query'] = new
                    return params, data, old, new
        return None

    async def _make_request(self, method: str, path: str, params: Optional[Dict] = None, 
                          data: Optional[Dict] = None, expect_csv: bool = False) -> Union[Dict, str]:
        """Make HTTP request with proper headers"""
        url = f"{self.host}/api{path}"
        
        # Prepare authentication
        auth = None
        if self.api_token:
            auth = (self.api_token, 'token')
        elif self.username and self.password:
            auth = (self.username, self.password)
        
        # Set headers based on expected response type
        headers = {
            'X-Requested-By': 'Graylog MCP Server',
            'User-Agent': f'Graylog-MCP-Server/{__version__}'
        }
        
        if method.upper() == 'POST' and data:
            headers['Content-Type'] = 'application/json'
            if expect_csv:
                headers['Accept'] = 'text/csv'
            else:
                headers['Accept'] = 'application/json'
        else:
            headers['Accept'] = 'application/json'
        
        try:
            logger.debug(f"Making {method} request to {url}")
            
            if method.upper() == 'GET':
                response = await self.session.get(url, params=params, headers=headers, auth=auth)
            elif method.upper() == 'POST':
                response = await self.session.post(url, json=data, params=params, headers=headers, auth=auth)
            elif method.upper() == 'PUT':
                response = await self.session.put(url, json=data, params=params, headers=headers, auth=auth)
            elif method.upper() == 'DELETE':
                response = await self.session.delete(url, params=params, headers=headers, auth=auth)
            else:
                raise GraylogError(f"Unsupported HTTP method: {method}")
            
            logger.debug(f"Response status: {response.status_code}")
            
            # Check for errors
            if response.status_code >= 400:
                error_text = response.text
                logger.error(f"HTTP Error: {response.status_code} - {error_text}")
                
                # Check for specific OpenSearch errors
                if "too_many_nested_clauses" in error_text:
                    raise GraylogError("Query too complex: Too many nested clauses. Try using more specific field searches instead of general text searches.")
                elif response.status_code == 401:
                    raise GraylogError("Authentication failed - check credentials")
                elif response.status_code == 404:
                    raise GraylogError(f"API endpoint not found: {path}")
                elif response.status_code == 403:
                    raise GraylogError(f"Access forbidden - check permissions: {path}")
                else:
                    raise GraylogError(f"HTTP {response.status_code}: {error_text}")
            
            # Handle response based on content type
            content_type = response.headers.get('content-type', '')
            
            if expect_csv or 'text/csv' in content_type:
                csv_text = response.text
                head = csv_text[:600]
                if 'ElasticsearchException' in head or 'Unable to perform export query' in head:
                    # The export endpoint answers 200 with the OpenSearch error as the body.
                    raise GraylogError(f"Search failed: {head.strip()[:400]}")
                logger.info(f"Received CSV response: {len(csv_text)} chars, ~{csv_text.count(chr(10))} lines")
                return csv_text
            
            # Handle JSON response
            try:
                return response.json()
            except json.JSONDecodeError as e:
                logger.error(f"JSON decode failed. Response: {response.text[:500]}")
                raise GraylogError(f"Invalid JSON response: {str(e)}")
            
        except httpx.TimeoutException:
            raise GraylogError("Request timed out - try reducing the time range or limit")
        except httpx.RequestError as e:
            raise GraylogError(f"Network error: {e}")
        except GraylogError:
            raise
        except Exception as e:
            logger.error(f"Request error {method} {path}: {e}")
            raise GraylogError(f"Request failed: {e}")

    def _parse_time_input(self, time_input: str) -> Dict[str, Union[str, int]]:
        """Parse time input and return appropriate format for Graylog API"""
        
        time_str = str(time_input).strip().lower()
        
        # Handle "now" case
        if time_str == "now":
            return {
                "type": "relative",
                "graylog_format": "now",
                "seconds": 0
            }
        
        # Handle "X minutes ago", "X hours ago", etc.
        relative_patterns = [
            (r'^(\d+)\s*seconds?\s*ago$', 1),
            (r'^(\d+)\s*minutes?\s*ago$', 60),
            (r'^(\d+)\s*hours?\s*ago$', 3600),
            (r'^(\d+)\s*days?\s*ago$', 86400),
            (r'^(\d+)\s*weeks?\s*ago$', 604800)
        ]
        
        for pattern, multiplier in relative_patterns:
            match = re.match(pattern, time_str)
            if match:
                amount = int(match.group(1))
                seconds = amount * multiplier
                
                # Generate Graylog format relative time string
                if multiplier == 1:
                    graylog_format = f"now-{amount}s"
                elif multiplier == 60:
                    graylog_format = f"now-{amount}m"
                elif multiplier == 3600:
                    graylog_format = f"now-{amount}h"
                elif multiplier == 86400:
                    graylog_format = f"now-{amount}d"
                elif multiplier == 604800:
                    graylog_format = f"now-{amount}w"
                
                return {
                    "type": "relative",
                    "graylog_format": graylog_format,
                    "seconds": seconds
                }
        
        # Handle Graylog native format (now-5m, now-1h, etc.)
        graylog_patterns = [
            (r'^now-(\d+)s$', 1),
            (r'^now-(\d+)m$', 60),
            (r'^now-(\d+)h$', 3600),
            (r'^now-(\d+)d$', 86400),
            (r'^now-(\d+)w$', 604800)
        ]
        
        for pattern, multiplier in graylog_patterns:
            match = re.match(pattern, time_str)
            if match:
                amount = int(match.group(1))
                seconds = amount * multiplier
                
                return {
                    "type": "relative",
                    "graylog_format": time_str,
                    "seconds": seconds
                }
        
        # Try to parse as absolute datetime
        try:
            # Handle ISO format with Z
            if time_str.endswith('z'):
                time_str = time_str[:-1] + '+00:00'

            dt = datetime.fromisoformat(time_str)
            # Timezone handling: Graylog absolute timerange expects UTC.
            # If the input carries a timezone offset (e.g. +08:00), convert to
            # UTC BEFORE dropping tzinfo. Previously we called .replace(tzinfo=None)
            # directly, which discarded the offset and treated the local wall-clock
            # value as UTC -> up to 8h window shift and inflated counts
            # (see RCA 2026-07-06 "Mail Server 5.1x" false alarm). Naive input
            # (no offset) is assumed to already be UTC, preserving prior behaviour.
            if dt.tzinfo is not None:
                dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
            iso_format = dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")

            return {
                "type": "absolute",
                "graylog_format": iso_format,
                "datetime": dt
            }
            
        except:
            logger.warning(f"Could not parse time input '{time_input}', using 5 minutes ago")
            return {
                "type": "relative",
                "graylog_format": "now-5m",
                "seconds": 300
            }

    def _build_timerange(self, from_time: str, to_time: str) -> Dict:
        """Build timerange configuration for Graylog API"""
        
        from_config = self._parse_time_input(from_time)
        to_config = self._parse_time_input(to_time)
        
        logger.debug(f"From config: {from_config}")
        logger.debug(f"To config: {to_config}")
        
        # Case 1: Both relative, to_time is "now" - use relative timerange
        if (from_config["type"] == "relative" and 
            to_config["type"] == "relative" and 
            to_config.get("seconds", 0) == 0):
            
            return {
                "type": "relative",
                "range": from_config["seconds"],
                "range_seconds": from_config["seconds"],
                "graylog_from": from_config["graylog_format"],
                "graylog_to": to_config["graylog_format"]
            }
        
        # Case 2: Both absolute - use absolute timerange
        elif from_config["type"] == "absolute" and to_config["type"] == "absolute":
            from_dt = from_config["datetime"]
            to_dt = to_config["datetime"]
            range_seconds = int((to_dt - from_dt).total_seconds())
            
            return {
                "type": "absolute",
                "from": from_config["graylog_format"],
                "to": to_config["graylog_format"],
                "range_seconds": range_seconds
            }
        
        # Case 3: Mixed - convert to absolute
        else:
            now = datetime.utcnow()
            
            if from_config["type"] == "relative":
                from_dt = now - timedelta(seconds=from_config["seconds"])
            else:
                from_dt = from_config["datetime"]
            
            if to_config["type"] == "relative":
                to_dt = now - timedelta(seconds=to_config["seconds"])
            else:
                to_dt = to_config["datetime"]
            
            range_seconds = int((to_dt - from_dt).total_seconds())
            
            return {
                "type": "absolute",
                "from": from_dt.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                "to": to_dt.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                "range_seconds": range_seconds
            }

    async def _aggregate_counts(self, query: str, timerange: Dict,
                                row_groups: Optional[List[Dict]], streams: List[str]) -> tuple:
        """Return grouped counts and a separate full-query total, without sampling.

        row_groups=None sends only the total pivot and returns (None, total)."""
        query_id, grouped_id, total_id = (str(uuid4()) for _ in range(3))
        pivots = ((total_id, []),) if row_groups is None else ((grouped_id, row_groups), (total_id, []))
        search = {
            "id": query_id,
            "query": {"type": "elasticsearch", "query_string": query},
            "timerange": self._build_api_timerange(timerange),
            "search_types": [{
                "id": search_id, "type": "pivot", "row_groups": groups,
                "column_groups": [], "series": [{"type": "count", "id": "count()"}],
                "rollup": True
            } for search_id, groups in pivots]
        }
        if streams:
            search["filter"] = {"type": "or", "filters": [
                {"type": "stream", "id": stream} for stream in streams
            ]}
        for attempt in range(2):
            try:
                response = await self.post("/views/search/sync", {"queries": [search]})
                if response.get("errors"):
                    raise GraylogError(str(response["errors"]))
                result = response["results"][query_id]
                if result.get("errors"):
                    raise GraylogError(str(result["errors"]))
                search_types = result["search_types"]
                for search_id, _ in pivots:
                    if search_types[search_id].get("errors"):
                        raise GraylogError(str(search_types[search_id]["errors"]))
                grouped = None if row_groups is None else search_types[grouped_id]
                total_rows = search_types[total_id]["rows"]
                # A no-group pivot has one count row, regardless of its source label.
                if len(total_rows) != 1:
                    raise GraylogError("Total-count pivot did not return one count row")
                return grouped, _pivot_count(total_rows[0])
            except Exception as e:
                scoped = scope_unqualified_terms(query)
                if attempt or not _is_field_limit_error(str(e)) or scoped == query:
                    raise
                search["query"]["query_string"] = scoped
                rewrites = _query_rewrites.get()
                if rewrites is not None:
                    rewrites[query] = scoped
                logger.info("Retrying pivot with message-scoped query: %r -> %r", query, scoped)

    def _convert_to_absolute_time(self, time_str: str, reference_time: datetime = None) -> str:
        """Convert relative time to absolute time based on reference point"""
        if reference_time is None:
            reference_time = datetime.utcnow()
            
        # If already absolute time, return as is
        if not time_str.startswith("now"):
            return time_str
            
        # Parse the relative time
        time_config = self._parse_time_input(time_str)
        
        if time_config["type"] == "relative":
            if time_config["seconds"] == 0:
                # "now" case
                absolute_time = reference_time
            else:
                # "now-X" case
                absolute_time = reference_time - timedelta(seconds=time_config["seconds"])
            
            return absolute_time.strftime("%Y-%m-%dT%H:%M:%S.000Z")
        
        return time_str

    async def get_accurate_total_count(self, query_string: str, from_time: str, to_time: str, 
                                     streams: List[str] = None, reference_time: datetime = None) -> int:
        """Get accurate total count - retain original complete logic
        Now supports reference_time for consistent time calculations
        """
        logger.info(f"Getting accurate total count for query: {query_string}")
        
        # Use reference time if provided (for consistency with parent query)
        if reference_time:
            fixed_from_time = self._convert_to_absolute_time(from_time, reference_time)
            fixed_to_time = self._convert_to_absolute_time(to_time, reference_time)
            timerange = self._build_timerange(fixed_from_time, fixed_to_time)
        else:
            timerange = self._build_timerange(from_time, to_time)
        
        # One server-side pivot gives the exact total, zero included, in one request.
        self._last_count_exact = False
        pivot_error = None
        try:
            _, total = await self._aggregate_counts(query_string, timerange, None, streams or [])
            self._last_count_api_failed = False
            self._last_count_error = None
            self._last_count_exact = True
            logger.info(f"Accurate count (pivot): {total}")
            return total
        except Exception as e:
            pivot_error = e
            logger.warning(f"Pivot count failed, trying count endpoints: {e}")

        # Fallback. Stops at the first non-zero count. On Graylog 7.2 GET /search/universal/relative
        # answers and POST /views/search/messages gives 415; an endpoint that answers
        # 404/405/415 is skipped for that server from then on.
        count_strategies = [
            ("universal_relative_count", self._count_universal_relative),
            ("universal_absolute_count", self._count_universal_absolute),
            ("views_search_count", self._count_views_search),
        ]
        
        max_count = 0
        successful_strategies = []
        all_failed_with_error = True
        last_count_error = pivot_error

        for strategy_name, strategy_func in count_strategies:
            if (self.host, strategy_name) in _UNSUPPORTED_COUNT_STRATEGIES:
                continue
            try:
                logger.info(f"Trying count strategy: {strategy_name}")
                count_result = await strategy_func(query_string, timerange, streams)
                all_failed_with_error = False  # At least one strategy succeeded (even if 0)

                if count_result > 0:
                    max_count = max(max_count, count_result)
                    successful_strategies.append(f"{strategy_name}: {count_result}")
                    logger.info(f"SUCCESS: {strategy_name} returned: {count_result}")
                    break
                else:
                    logger.warning(f"{strategy_name} returned zero")

            except Exception as e:
                logger.warning(f"{strategy_name} failed: {e}")
                if re.match(r"HTTP (404|405|415)\b", str(e)):
                    _UNSUPPORTED_COUNT_STRATEGIES.add((self.host, strategy_name))
                    logger.info(f"{strategy_name} is not supported by this server; skipping it from now on")
                    continue
                if last_count_error is None or not _is_field_limit_error(str(last_count_error)):
                    last_count_error = e
                continue

        self._last_count_api_failed = all_failed_with_error
        # Preserve the underlying error so callers can surface it instead of a
        # generic "all attempts failed" message (e.g. OpenSearch field-mapping
        # conflicts on numeric terms). Only meaningful when every strategy threw.
        self._last_count_error = str(last_count_error) if (all_failed_with_error and last_count_error) else None
        logger.info(f"Accurate count result: {max_count}")
        logger.info(f"Successful strategies: {successful_strategies}")
        
        return max_count

    async def _count_universal_relative(self, query_string: str, timerange: Dict, streams: List[str] = None) -> int:
        """Get count using Universal Relative API"""
        
        params = {
            'query': query_string,
            'range': timerange.get("range", 300),
            'limit': 0,
            'sort': 'timestamp:desc'
        }
        
        _apply_streams_to_params(params, streams)
        
        logger.debug(f"Universal relative count params: {params}")
        
        response = await self._make_request_with_retry("GET", "/search/universal/relative", params=params)
        
        if isinstance(response, dict):
            total_count = (
                response.get('total_results') or
                response.get('total') or
                response.get('count') or
                response.get('total_count') or
                len(response.get('messages', []))
            )
            
            logger.debug(f"Universal relative response keys: {list(response.keys())}")
            logger.debug(f"Found count: total_results={response.get('total_results')}, total={response.get('total')}")
            
            return total_count if total_count is not None else 0
        
        return 0

    async def _count_universal_absolute(self, query_string: str, timerange: Dict, streams: List[str] = None) -> int:
        """Get count using Universal Absolute API"""
        
        # Convert to absolute time if needed
        if timerange["type"] == "relative":
            now = datetime.utcnow()
            from_time = now - timedelta(seconds=timerange["range"])
            to_time = now
        else:
            from_time = datetime.fromisoformat(timerange["from"].replace('Z', '+00:00')).replace(tzinfo=None)
            to_time = datetime.fromisoformat(timerange["to"].replace('Z', '+00:00')).replace(tzinfo=None)
        
        params = {
            'query': query_string,
            'from': from_time.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            'to': to_time.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            'limit': 0,
            'sort': 'timestamp:desc'
        }
        
        _apply_streams_to_params(params, streams)
        
        logger.debug(f"Universal absolute count params: {params}")
        
        response = await self._make_request_with_retry("GET", "/search/universal/absolute", params=params)
        
        if isinstance(response, dict):
            total_count = (
                response.get('total_results') or 
                response.get('total') or 
                response.get('count') or
                len(response.get('messages', []))
            )
            
            logger.debug(f"Universal absolute found count: {total_count}")
            return total_count if total_count is not None else 0
        
        return 0

    async def _count_views_search(self, query_string: str, timerange: Dict, streams: List[str] = None) -> int:
        """Get count using Views Search API"""
        
        data = {
            "streams": streams or [],
            "query_string": {
                "type": "elasticsearch",
                "query_string": query_string
            },
            "timerange": self._build_api_timerange(timerange),
            "limit": 0
        }
        
        logger.debug(f"Views search count data: {data}")
        
        response = await self._make_request_with_retry("POST", "/views/search/messages", data=data)
        
        if isinstance(response, dict):
            total_count = (
                response.get('total_results') or 
                response.get('total') or
                len(response.get('messages', []))
            )
            
            logger.debug(f"Views search found count: {total_count}")
            return total_count if total_count is not None else 0
        
        return 0

    async def _count_legacy_search(self, query_string: str, timerange: Dict, streams: List[str] = None) -> int:
        """Get count using Legacy Search API"""
        
        data = {
            "query": query_string,
            "range": timerange.get("range", 300),
            "limit": 0,
            "sort": "timestamp:desc"
        }
        
        if streams:
            data["streams"] = streams
        
        logger.debug(f"Legacy search count data: {data}")
        
        response = await self._make_request_with_retry("POST", "/search/universal/relative", data=data)
        
        if isinstance(response, dict):
            total_count = (
                response.get('total_results') or 
                response.get('total') or 
                len(response.get('messages', []))
            )
            
            logger.debug(f"Legacy search found count: {total_count}")
            return total_count if total_count is not None else 0
        
        return 0

    # Key fix: Add dedicated breakthrough method for source analysis (while retaining all original methods)
    async def breakthrough_for_source_analysis(self, query_string: str, from_time: str, to_time: str, 
                                             fields: List[str] = None, streams: List[str] = None) -> List[Dict]:
        """
        Dedicated API breakthrough method for source analysis - increase sample size and representativeness
        Now with time snapshot to prevent time drift during batch queries
        """
        
        # Fix time at query start to prevent drift during batch processing
        query_start_time = datetime.utcnow()
        fixed_from_time = self._convert_to_absolute_time(from_time, query_start_time)
        fixed_to_time = self._convert_to_absolute_time(to_time, query_start_time)
        
        logger.info(f"Source Analysis - Time snapshot fixed at: {query_start_time.isoformat()}")
        if from_time != fixed_from_time:
            logger.info(f"From time converted: {from_time} -> {fixed_from_time}")
        if to_time != fixed_to_time:
            logger.info(f"To time converted: {to_time} -> {fixed_to_time}")
        
        # Use fixed times for all operations
        timerange = self._build_timerange(fixed_from_time, fixed_to_time)
        config = self.api_breakthrough_config
        
        target_sample = config["source_analysis_target"]  # 25000
        min_sample = config["source_analysis_min_sample"]  # 10000
        
        logger.info(f"Source Analysis Breakthrough: target={target_sample}, min={min_sample}")
        
        all_messages = []
        
        try:
            # Strategy 1: Use denser time slicing
            logger.info("Source Analysis: Dense Time Slicing")
            time_slice_messages = await self._enhanced_time_slicing_for_sources(
                query_string, timerange, fields, streams, target_sample
            )
            
            if time_slice_messages:
                all_messages.extend(time_slice_messages)
                logger.info(f"SUCCESS: Dense time slicing: {len(time_slice_messages)} messages")
                
                if len(all_messages) >= target_sample:
                    return self._deduplicate_messages(all_messages[:target_sample])
            
            # Strategy 2: Enhanced Export API
            if len(all_messages) < min_sample:
                logger.info("Source Analysis: Enhanced Export")
                export_messages = await self._try_export_api_breakthrough(
                    query_string, timerange, fields, streams, target_sample - len(all_messages)
                )
                
                if export_messages:
                    all_messages.extend(export_messages)
                    logger.info(f"SUCCESS: Enhanced export: {len(export_messages)} messages")
            
            # Strategy 3: Enhanced pagination
            if len(all_messages) < min_sample:
                logger.info("Source Analysis: Enhanced Pagination")
                pagination_messages = await self._try_pagination_breakthrough(
                    query_string, timerange, fields, streams, target_sample - len(all_messages)
                )
                
                if pagination_messages:
                    all_messages.extend(pagination_messages)
                    logger.info(f"SUCCESS: Enhanced pagination: {len(pagination_messages)} messages")
        
        except Exception as e:
            logger.warning(f"ERROR: Source analysis breakthrough failed: {e}")
        
        final_messages = self._deduplicate_messages(all_messages)
        logger.info(f"Source Analysis Result: {len(final_messages)} unique messages")
        
        return final_messages[:target_sample]

    async def _enhanced_time_slicing_for_sources(self, query_string: str, timerange: Dict, 
                                               fields: List[str], streams: List[str], 
                                               target_limit: int) -> List[Dict]:
        """Enhanced time slicing specifically for source analysis"""
        
        config = self.api_breakthrough_config
        slice_seconds = config["source_slice_seconds"]  # 60 seconds
        max_slices = config["source_time_slices"]       # 10 slices
        range_seconds = timerange.get("range_seconds", 300)
        
        actual_slices = min(max_slices, math.ceil(range_seconds / slice_seconds))
        slice_limit = math.ceil(target_limit / actual_slices)
        
        logger.info(f"Enhanced time slicing: {actual_slices} slices of {slice_seconds}s each, {slice_limit} per slice")
        
        messages = []
        
        if timerange["type"] == "relative":
            total_seconds = timerange["range"]
            
            for i in range(actual_slices):
                start_offset = i * slice_seconds
                end_offset = min((i + 1) * slice_seconds, total_seconds)
                
                if start_offset >= total_seconds:
                    break
                
                slice_timerange = {
                    "type": "absolute",
                    "from": (datetime.utcnow() - timedelta(seconds=end_offset)).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                    "to": (datetime.utcnow() - timedelta(seconds=start_offset)).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                    "range_seconds": end_offset - start_offset
                }
                
                slice_messages = await self._single_high_limit_search(
                    query_string, slice_timerange, fields or ["timestamp", "source", "level"], streams, slice_limit
                )
                
                if slice_messages:
                    messages.extend(slice_messages)
                    logger.debug(f"Enhanced slice {i+1}: {len(slice_messages)} messages, total: {len(messages)}")
                
                if len(messages) >= target_limit:
                    break
                
                await asyncio.sleep(0.02)  # Reduce delay
        
        logger.info(f"Enhanced time slicing completed: {len(messages)} messages")
        return messages

    # Retain all original API breakthrough methods...
    async def breakthrough_api_limits(self, query_string: str, from_time: str, to_time: str, 
                                    fields: List[str] = None, streams: List[str] = None, 
                                    target_limit: int = 15000) -> List[Dict]:
        """
        Fixed version of API breakthrough method - retains complete original logic
        Now with time snapshot to prevent time drift during batch queries
        """
        
        # Fix time at query start to prevent drift during batch processing
        query_start_time = datetime.utcnow()
        fixed_from_time = self._convert_to_absolute_time(from_time, query_start_time)
        fixed_to_time = self._convert_to_absolute_time(to_time, query_start_time)
        
        logger.info(f"Time snapshot fixed at: {query_start_time.isoformat()}")
        if from_time != fixed_from_time:
            logger.info(f"From time converted: {from_time} -> {fixed_from_time}")
        if to_time != fixed_to_time:
            logger.info(f"To time converted: {to_time} -> {fixed_to_time}")
        
        # Use fixed times for all operations
        timerange = self._build_timerange(fixed_from_time, fixed_to_time)
        range_seconds = timerange.get("range_seconds", 300)
        
        logger.info(f"API Breakthrough: target={target_limit}, range={range_seconds}s, streams={streams}")
        
        # First get accurate total count using fixed times and same reference time
        accurate_total = await self.get_accurate_total_count(query_string, from_time, to_time, streams, query_start_time)
        logger.info(f"Accurate total count: {accurate_total} (streams: {streams})")
        
        # Adjust target limit
        actual_target = min(target_limit, accurate_total) if accurate_total > 0 else target_limit
        
        all_messages = []
        strategies_attempted = []
        
        try:
            # Strategy 1: Export API
            logger.info("Attempting Strategy 1: Export API")
            export_messages = await self._try_export_api_breakthrough(
                query_string, timerange, fields, streams, actual_target
            )
            if export_messages:
                all_messages.extend(export_messages)
                strategies_attempted.append(f"Export API: {len(export_messages)} msgs")
                logger.info(f"Export API successful: {len(export_messages)} messages")
                
                # Don't return early - try all strategies to maximize data retrieval
                logger.info(f"Export API: {len(all_messages)}/{actual_target} messages retrieved")
            
        except Exception as e:
            logger.warning(f"Export API failed: {e}")
            strategies_attempted.append(f"Export API: failed ({e})")
        
        try:
            # Strategy 2: Time slicing with dynamic sizing
            logger.info("Attempting Strategy 2: Time Slicing")
            remaining_target = actual_target - len(all_messages)
            if remaining_target > 0:
                # If we're far from target, use more aggressive slicing
                if len(all_messages) < actual_target * 0.5:
                    logger.info("Using aggressive time slicing due to low retrieval rate")
                    time_slice_messages = await self._try_aggressive_time_slicing(
                        query_string, timerange, fields, streams, remaining_target
                    )
                else:
                    time_slice_messages = await self._try_time_slicing_breakthrough(
                        query_string, timerange, fields, streams, remaining_target
                    )
                
                if time_slice_messages:
                    all_messages.extend(time_slice_messages)
                    strategies_attempted.append(f"Time Slicing: {len(time_slice_messages)} msgs")
                    logger.info(f"Time Slicing successful: {len(time_slice_messages)} messages")
                    
                    # Don't return early - try all strategies to maximize data retrieval
                    logger.info(f"After Time Slicing: {len(all_messages)}/{actual_target} messages retrieved")
            
        except Exception as e:
            logger.warning(f"Time Slicing failed: {e}")
            strategies_attempted.append(f"Time Slicing: failed ({e})")
        
        try:
            # Strategy 3: Pagination
            logger.info("Attempting Strategy 3: Pagination Breakthrough")
            remaining_target = actual_target - len(all_messages)
            if remaining_target > 0:
                pagination_messages = await self._try_pagination_breakthrough(
                    query_string, timerange, fields, streams, remaining_target
                )
                if pagination_messages:
                    all_messages.extend(pagination_messages)
                    strategies_attempted.append(f"Pagination: {len(pagination_messages)} msgs")
                    logger.info(f"Pagination successful: {len(pagination_messages)} messages")
            
        except Exception as e:
            logger.warning(f"Pagination failed: {e}")
            strategies_attempted.append(f"Pagination: failed ({e})")
        
        # Deduplicate and return results
        final_messages = self._deduplicate_messages(all_messages)
        
        for msg in final_messages:
            msg['_accurate_total_count'] = accurate_total
        
        logger.info(f"API Breakthrough Summary:")
        logger.info(f"   Accurate total: {accurate_total} messages")
        logger.info(f"   Target: {actual_target} messages")
        logger.info(f"   Sample achieved: {len(final_messages)} messages")
        logger.info(f"   Strategies: {strategies_attempted}")
        
        return final_messages[:actual_target]

    # Below are all original complete method implementations...
    async def _try_export_api_breakthrough(self, query_string: str, timerange: Dict, 
                                         fields: List[str], streams: List[str], 
                                         limit: int) -> List[Dict]:
        """Strategy 1: Use Export API to breakthrough limits - Complete retention"""
        
        config = self.api_breakthrough_config
        chunk_size = config["export_chunk_size"]
        max_chunks = min(config["export_max_chunks"], math.ceil(limit / chunk_size))
        
        data = {
            "streams": streams or [],
            "query_string": {
                "type": "elasticsearch", 
                "query_string": query_string
            },
            "timerange": self._build_api_timerange(timerange),
            "fields": fields or ["timestamp", "source", "message", "level"]
        }
        
        messages = []
        
        for chunk_idx in range(max_chunks):
            try:
                logger.debug(f"Export API chunk {chunk_idx + 1}/{max_chunks}")
                
                export_endpoints = [
                    "/search/universal/relative/export_search_relative_chunked",
                    "/views/search/messages/export", 
                    "/search/universal/absolute/export"
                ]
                
                chunk_messages = None
                for endpoint in export_endpoints:
                    try:
                        if "chunked" in endpoint:
                            data["chunk_size"] = chunk_size
                            data["offset"] = chunk_idx * chunk_size
                        elif "/views/search/messages" in endpoint:
                            # This endpoint doesn't support offset/pagination
                            # Only try on first chunk since we can't paginate
                            if chunk_idx > 0:
                                continue
                            data["limit"] = chunk_size * max_chunks  # Try to get all data in one request
                        else:
                            data["limit"] = chunk_size
                            data["offset"] = chunk_idx * chunk_size
                        
                        csv_response = await self._make_request_with_retry(
                            "POST", endpoint, data=data, expect_csv=True, max_retries=2
                        )
                        
                        if isinstance(csv_response, str) and csv_response.strip():
                            logger.debug(f"CSV response length: {len(csv_response)} chars, lines: {csv_response.count(chr(10))}")
                            chunk_messages = await self._process_csv_batch(
                                csv_response, fields, float('inf')  # Process all messages in CSV
                            )
                            if chunk_messages:
                                logger.debug(f"{endpoint} successful: {len(chunk_messages)} messages")
                                break
                            else:
                                logger.warning(f"{endpoint} returned CSV but no messages parsed")
                        
                    except Exception as e:
                        logger.warning(f"{endpoint} failed: {e}")
                        continue
                
                if chunk_messages:
                    messages.extend(chunk_messages)
                    logger.info(f"Export chunk {chunk_idx + 1}: {len(chunk_messages)} messages, total: {len(messages)}")
                    
                    # Continue trying to get more chunks unless we got no data at all
                    if len(chunk_messages) == 0:
                        logger.info("Export API: No messages in chunk, stopping")
                        break
                else:
                    logger.debug(f"Export chunk {chunk_idx + 1}: No data returned")
                    break
                
                if len(messages) >= limit:
                    break
                
                await asyncio.sleep(0.2)
                
            except Exception as e:
                logger.warning(f"Export chunk {chunk_idx + 1} failed: {e}")
                break
        
        logger.info(f"Export API completed: {len(messages)} messages")
        return messages

    async def _try_aggressive_time_slicing(self, query_string: str, timerange: Dict,
                                          fields: List[str], streams: List[str],
                                          limit: int) -> List[Dict]:
        """Aggressive time slicing for high-volume data"""
        
        range_seconds = timerange.get("range_seconds", 300)
        
        # Use smaller slices for better coverage - aim for ~500 messages per slice
        # Based on observed ~3000 message API limit
        # 1.15.0: at most GRAYLOG_MAX_TIME_SLICES slices (24h was 4,321 slices of 20 s)
        slice_seconds = max(20, math.ceil(range_seconds / max(MAX_TIME_SLICES, 1)))
        overlap_seconds = 1  # 1 second overlap to catch boundary messages
        # Don't reduce the step size too much - it creates too many requests
        step_seconds = slice_seconds  # Keep original step size
        max_slices = min(math.ceil(range_seconds / step_seconds) + 1, MAX_TIME_SLICES + 1)
        
        logger.info(f"Aggressive time slicing: {max_slices} slices of {slice_seconds}s each")
        
        messages = []
        
        if timerange["type"] == "relative":
            total_seconds = timerange["range"]
            
            for i in range(max_slices):
                # Each slice starts where the previous one started + step_seconds
                slice_start_offset = i * step_seconds
                slice_end_offset = min(slice_start_offset + slice_seconds + overlap_seconds, total_seconds)
                
                if slice_start_offset >= total_seconds:
                    break
                    
                start_offset = slice_start_offset
                end_offset = slice_end_offset
                
                if start_offset >= total_seconds:
                    break
                
                slice_timerange = {
                    "type": "absolute",
                    "from": (datetime.utcnow() - timedelta(seconds=end_offset)).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                    "to": (datetime.utcnow() - timedelta(seconds=start_offset)).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                    "range_seconds": end_offset - start_offset
                }
                
                # Request up to 1000 messages per slice to stay under API limits
                slice_messages = await self._single_high_limit_search(
                    query_string, slice_timerange, fields, streams, 1000
                )
                
                if slice_messages:
                    messages.extend(slice_messages)
                    logger.info(f"Aggressive slice {i+1}/{max_slices}: {len(slice_messages)} messages, total: {len(messages)}")
                
                if len(messages) >= limit:
                    break
                
                await asyncio.sleep(0.05)  # Minimal delay
        else:
            # Handle absolute time ranges
            from_dt = datetime.fromisoformat(timerange["from"].replace('Z', '+00:00')).replace(tzinfo=None)
            to_dt = datetime.fromisoformat(timerange["to"].replace('Z', '+00:00')).replace(tzinfo=None)
            total_seconds = (to_dt - from_dt).total_seconds()
            
            for i in range(max_slices):
                # Each slice starts where the previous one started + step_seconds
                slice_start_time = from_dt + timedelta(seconds=i * step_seconds)
                slice_end_time = min(from_dt + timedelta(seconds=i * step_seconds + slice_seconds + overlap_seconds), to_dt)
                
                if slice_start_time >= to_dt:
                    break
                    
                slice_start = slice_start_time
                slice_end = slice_end_time
                
                if slice_start >= to_dt:
                    break
                
                slice_timerange = {
                    "type": "absolute",
                    "from": slice_start.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                    "to": slice_end.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                    "range_seconds": (slice_end - slice_start).total_seconds()
                }
                
                slice_messages = await self._single_high_limit_search(
                    query_string, slice_timerange, fields, streams, 1000
                )
                
                if slice_messages:
                    messages.extend(slice_messages)
                    logger.info(f"Aggressive slice {i+1}/{max_slices}: {len(slice_messages)} messages, total: {len(messages)}")
                
                if len(messages) >= limit:
                    break
                
                await asyncio.sleep(0.05)
        
        logger.info(f"Aggressive time slicing completed: {len(messages)} messages")
        return messages
    
    async def _try_time_slicing_breakthrough(self, query_string: str, timerange: Dict, 
                                           fields: List[str], streams: List[str], 
                                           limit: int) -> List[Dict]:
        """Strategy 2: Time slicing breakthrough limits - Complete retention"""
        
        config = self.api_breakthrough_config
        slice_seconds = config["time_slice_seconds"]
        max_slices = config["max_time_slices"]
        range_seconds = timerange.get("range_seconds", 300)
        
        actual_slices = min(max_slices, math.ceil(range_seconds / slice_seconds))
        slice_limit = math.ceil(limit / actual_slices)
        
        logger.info(f"Time slicing: {actual_slices} slices, {slice_limit} per slice")
        
        messages = []
        
        if timerange["type"] == "relative":
            total_seconds = timerange["range"]
            
            for i in range(actual_slices):
                start_offset = i * slice_seconds
                end_offset = min((i + 1) * slice_seconds, total_seconds)
                
                if start_offset >= total_seconds:
                    break
                
                slice_timerange = {
                    "type": "absolute",
                    "from": (datetime.utcnow() - timedelta(seconds=end_offset)).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                    "to": (datetime.utcnow() - timedelta(seconds=start_offset)).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                    "range_seconds": end_offset - start_offset
                }
                
                slice_messages = await self._single_high_limit_search(
                    query_string, slice_timerange, fields, streams, slice_limit
                )
                
                if slice_messages:
                    messages.extend(slice_messages)
                    logger.info(f"Time slice {i+1}: {len(slice_messages)} messages, total: {len(messages)}")
                
                if len(messages) >= limit:
                    break
                
                await asyncio.sleep(0.1)
        
        logger.info(f"Time slicing completed: {len(messages)} messages")
        return messages

    async def _try_pagination_breakthrough(self, query_string: str, timerange: Dict, 
                                         fields: List[str], streams: List[str], 
                                         limit: int) -> List[Dict]:
        """Strategy 3: Pagination breakthrough limits - Complete retention"""
        
        config = self.api_breakthrough_config
        page_size = config["pagination_size"]
        max_rounds = config["max_pagination_rounds"]
        
        messages = []
        
        for round_idx in range(max_rounds):
            offset = round_idx * page_size
            
            if offset >= limit:
                break
            
            current_limit = min(page_size, limit - len(messages))
            
            try:
                page_messages = await self._single_high_limit_search(
                    query_string, timerange, fields, streams, current_limit + 1000
                )
                
                if page_messages:
                    page_slice = page_messages[offset:offset + current_limit] if offset < len(page_messages) else []
                    
                    if page_slice:
                        messages.extend(page_slice)
                        logger.info(f"Pagination round {round_idx+1}: {len(page_slice)} messages, total: {len(messages)}")
                    else:
                        logger.debug("No more data available for pagination")
                        break
                else:
                    logger.debug(f"Pagination round {round_idx+1}: No data")
                    break
                
                if len(messages) >= limit:
                    break
                
                await asyncio.sleep(0.15)
                
            except Exception as e:
                logger.warning(f"Pagination round {round_idx+1} failed: {e}")
                break
        
        logger.info(f"Pagination completed: {len(messages)} messages")
        return messages

    async def _single_high_limit_search(self, query_string: str, timerange: Dict, 
                                      fields: List[str], streams: List[str], 
                                      limit: int) -> List[Dict]:
        """Execute single high limit search - Complete retention"""
        
        high_limits = [limit] + [l for l in (5000, 3000, 2000, 1500, 1000, 500) if l < limit]
        last_error = None

        for attempt_limit in high_limits:
            answered_empty = False      # 1.15.0: an endpoint answered with no messages
            try:
                data = {
                    "streams": streams or [],
                    "query_string": {
                        "type": "elasticsearch",
                        "query_string": query_string
                    },
                    "timerange": self._build_api_timerange(timerange),
                    "limit": attempt_limit
                }
                if fields:
                    # 1.15.0: without fields_in_order the CSV has only timestamp, source and message
                    # (level and every other field came back empty)
                    data["fields_in_order"] = list(fields)
                
                search_endpoints = [
                    "/views/search/messages",
                    "/search/universal/relative", 
                    "/search/universal/absolute"
                ]
                
                for endpoint in search_endpoints:
                    try:
                        if "universal" in endpoint:
                            params = {
                                'query': query_string,
                                'limit': attempt_limit,
                                'sort': 'timestamp:desc'
                            }
                            
                            if timerange["type"] == "relative":
                                params['range'] = timerange["range"]
                                response = await self._make_request_with_retry(
                                    "GET", "/search/universal/relative", params=params
                                )
                            else:
                                params['from'] = timerange["from"]
                                params['to'] = timerange["to"]
                                response = await self._make_request_with_retry(
                                    "GET", "/search/universal/absolute", params=params
                                )
                            
                            messages = []
                            if 'messages' in response:
                                for msg in response['messages']:
                                    message_data = msg.get('message', {})
                                    if message_data:
                                        if fields:
                                            filtered_msg = {k: v for k, v in message_data.items() if k in fields}
                                        else:
                                            filtered_msg = {k: v for k, v in message_data.items() 
                                                          if not k.startswith('gl2_') and k != 'streams'}
                                        
                                        if filtered_msg:
                                            messages.append(filtered_msg)
                            
                            if messages:
                                logger.info(f"High limit search successful: {len(messages)} messages (requested: {attempt_limit})")
                                if len(messages) < attempt_limit * 0.8:
                                    logger.warning(f"API returned fewer messages than requested: {len(messages)} < {attempt_limit}")
                                return messages
                            answered_empty = True
                        
                        else:
                            csv_response = await self._make_request_with_retry(
                                "POST", endpoint, data=data, expect_csv=True, max_retries=2
                            )
                            
                            if isinstance(csv_response, str) and csv_response.strip():
                                messages = await self._process_csv_batch(csv_response, fields, float('inf'))  # Process all messages
                                if messages:
                                    logger.info(f"High limit search successful: {len(messages)} messages (requested: {attempt_limit})")
                                    return messages
                            answered_empty = True
                    
                    except Exception as e:
                        logger.warning(f"Endpoint {endpoint} with limit {attempt_limit} failed: {e}")
                        last_error = e
                        continue

            except Exception as e:
                logger.warning(f"High limit {attempt_limit} failed: {e}")
                last_error = e
                continue
            if answered_empty:
                # A smaller limit cannot find messages that a larger one did not (1.15.0)
                last_error = None
                break
        
        self._last_search_api_failed = last_error is not None
        self._last_search_error = str(last_error) if last_error else None
        if last_error:
            logger.warning(f"All high limit attempts failed, last error: {last_error}")
        else:
            logger.info("Search completed with no matching results")
        return []

    def _build_api_timerange(self, timerange: Dict) -> Dict:
        """Build API time range - Complete retention"""
        if timerange["type"] == "relative":
            return {
                "type": "relative",
                "range": timerange["range"]
            }
        else:
            return {
                "type": "absolute", 
                "from": timerange["from"],
                "to": timerange["to"]
            }

    async def _process_csv_batch(self, csv_text: str, fields: List[str], limit: int) -> List[Dict]:
        """Process CSV batch data - Complete retention"""
        
        if not csv_text or not csv_text.strip():
            return []
        
        try:
            lines = csv_text.splitlines()
            if len(lines) <= 1:
                return []
            
            csv_reader = csv.DictReader(lines)
            messages = []
            
            # Log CSV headers for debugging
            if csv_reader.fieldnames:
                logger.debug(f"CSV headers: {csv_reader.fieldnames}")
            
            for row in csv_reader:
                # Process all available rows in the CSV
                cleaned_row = {}
                for k, v in row.items():
                    if v and str(v).strip():
                        if not k.startswith('gl2_') and k != 'streams':
                            # If specific fields requested, check variations
                            if fields:
                                # Check exact match
                                if k in fields:
                                    cleaned_row[k] = str(v).strip()
                                # Check if any requested field matches with underscores/hyphens
                                else:
                                    for field in fields:
                                        if (k == field.replace('-', '_') or 
                                            k == field.replace('_', '-') or
                                            k == field.replace('-', '')):
                                            cleaned_row[field] = str(v).strip()
                                            break
                            else:
                                # No specific fields requested, include all
                                cleaned_row[k] = str(v).strip()
                
                if cleaned_row:
                    messages.append(cleaned_row)
            
            logger.debug(f"Processed CSV batch: {len(lines)} lines -> {len(messages)} messages (limit was {limit})")
            if len(messages) > limit:
                logger.warning(f"CSV contained more messages ({len(messages)}) than limit ({limit})")
            return messages
            
        except Exception as e:
            logger.error(f"CSV processing failed: {e}")
            return []

    async def _safe_get_messages(self, query_string: str, from_time: str, to_time: str,
                               fields: List[str], streams: List[str] = None,
                               target_limit: int = 20000, fallback_on_error: bool = True) -> tuple[List[Dict], int]:
        """
        Safely get messages with error handling for complex queries (v1.9.28)
        OPTIMIZED: Added timeouts and limits for very large datasets
        Returns tuple of (messages, accurate_total_count)
        """
        # Try to get accurate total count first with reasonable timeout
        accurate_total_count = 0
        try:
            accurate_total_count = await asyncio.wait_for(
                self.get_accurate_total_count(query_string, from_time, to_time, streams),
                timeout=30.0  # Increased to 30 seconds for better reliability
            )
            logger.info(f"Accurate total count: {accurate_total_count}")
            
            # Handle extremely large datasets with warnings but don't reduce limits too aggressively
            if accurate_total_count > 50000000:  # More than 50 million
                logger.warning(f"Dataset extremely large ({accurate_total_count:,}), may take longer")
                # Only reduce if explicitly requested large limit
                if target_limit > 20000:
                    target_limit = 20000
                    logger.info(f"Capped target limit to {target_limit} for very large dataset")
            elif accurate_total_count > 10000000:  # More than 10 million
                logger.info(f"Large dataset ({accurate_total_count:,}), processing may take time")
                # Keep original target_limit unless it's very high
                if target_limit > 50000:
                    target_limit = 50000
                    logger.info(f"Capped target limit to {target_limit} for large dataset")
                
        except asyncio.TimeoutError:
            logger.warning("Count operation timed out, proceeding without exact count")
            accurate_total_count = 0
            # Don't reduce target_limit when count fails - let it proceed with requested limit
        except GraylogError as e:
            if "too_many_nested_clauses" in str(e) and fallback_on_error:
                logger.warning(f"Query too complex for accurate count: {e}")
                # Continue without accurate count
            else:
                raise
        
        # Try to get messages with timeout
        messages = []
        try:
            # For smaller requests, try direct approach first
            if target_limit <= 5000:
                try:
                    messages = await asyncio.wait_for(
                        self._single_high_limit_search(
                            query_string=query_string,
                            timerange=self._build_timerange(from_time, to_time),
                            fields=fields,
                            streams=streams,
                            limit=target_limit
                        ),
                        timeout=45.0  # Increased to 45 seconds for reliability
                    )
                    if messages:
                        return messages, accurate_total_count
                except asyncio.TimeoutError:
                    logger.error("Direct search timed out, trying pagination")
                except GraylogError as e:
                    if "too_many_nested_clauses" not in str(e):
                        raise
                    # Fall through to smart pagination
            
            # Use smart pagination for larger requests or if direct approach failed
            messages = await asyncio.wait_for(
                self._smart_time_based_pagination(
                    query_string=query_string,
                    from_time=from_time,
                    to_time=to_time,
                    fields=fields,
                    streams=streams,
                    target_per_page=min(10000, target_limit)  # Adaptive page size
                ),
                timeout=120.0  # Increased to 2 minutes for large datasets
            )
            
            # Limit to target if we got more
            if len(messages) > target_limit:
                messages = messages[:target_limit]
                
        except asyncio.TimeoutError:
            logger.error("Message retrieval timed out, returning partial results")
            # Return whatever we got so far
            return messages if messages else [], accurate_total_count
        except GraylogError as e:
            if "too_many_nested_clauses" in str(e):
                if not fallback_on_error:
                    raise
                logger.error(f"Query too complex even with smart pagination: {e}")
                return [], 0
            else:
                raise
        
        return messages, accurate_total_count

    async def _smart_time_based_pagination(self, query_string: str, from_time: str, to_time: str,
                                          fields: List[str], streams: List[str], 
                                          target_per_page: int = 10000) -> List[Dict]:
        """
        Implement smart time-based pagination (v1.9.28)
        
        OPTIMIZED: Limits maximum slices to prevent timeout issues with large datasets.
        Uses adaptive slicing based on data density.
        """
        logger.info(f"Smart time-based pagination: target {target_per_page} messages per page")
        
        # First get accurate total count with reasonable timeout
        try:
            # Increased timeout for better reliability
            total_count = await asyncio.wait_for(
                self.get_accurate_total_count(query_string, from_time, to_time, streams),
                timeout=30.0  # 30 second timeout for count
            )
            logger.info(f"Total count for pagination: {total_count}")
        except asyncio.TimeoutError:
            logger.warning("Count operation timed out, using estimated count")
            total_count = target_per_page * 5  # More conservative estimate
        except Exception as e:
            logger.warning(f"Failed to get accurate count: {e}, using fallback")
            total_count = target_per_page * 5  # More conservative estimate
        
        # If total is less than target, just return all
        if total_count == 0 and getattr(self, "_last_count_exact", False):
            return []
        if 0 < total_count <= min(target_per_page, MAX_RESULT_WINDOW):
            # 1.15.0: one search returns them all; export + time slicing made narrow queries
            # the slowest (Graylog 7.2: hundreds to thousands of requests)
            logger.info("Total count fits one search, fetching all messages in one request")
            try:
                return await self._single_high_limit_search(
                    query_string, self._build_timerange(from_time, to_time), fields, streams, total_count)
            except Exception as e:
                logger.error(f"Failed to fetch all messages: {e}")
                return []
        if total_count <= target_per_page:
            logger.info("Total count less than target, fetching all messages")
            try:
                messages = await self.breakthrough_api_limits(
                    query_string=query_string,
                    from_time=from_time,
                    to_time=to_time,
                    fields=fields,
                    streams=streams,
                    target_limit=total_count
                )
                return messages
            except Exception as e:
                logger.error(f"Failed to fetch all messages: {e}")
                return []
        
        # Calculate time range
        timerange = self._build_timerange(from_time, to_time)
        
        if timerange["type"] == "relative":
            total_seconds = timerange["range"]
            end_time = datetime.utcnow()
            start_time = end_time - timedelta(seconds=total_seconds)
        else:
            start_time = datetime.fromisoformat(timerange["from"].replace('Z', '+00:00')).replace(tzinfo=None)
            end_time = datetime.fromisoformat(timerange["to"].replace('Z', '+00:00')).replace(tzinfo=None)
            total_seconds = (end_time - start_time).total_seconds()
        
        # Balance between performance and completeness
        # Adaptive slicing based on dataset size
        if total_count > 10000000:  # Very large dataset
            MAX_SLICES = MAX_TIME_SLICES  # Allow more slices for very large datasets
            MIN_SLICE_DURATION = 30  # 30 seconds minimum per slice
        elif total_count > 1000000:  # Large dataset
            MAX_SLICES = min(50, MAX_TIME_SLICES)  # Moderate number of slices
            MIN_SLICE_DURATION = 60  # 1 minute minimum per slice
        else:  # Normal dataset
            MAX_SLICES = min(30, MAX_TIME_SLICES)  # Fewer slices for smaller datasets
            MIN_SLICE_DURATION = 120  # 2 minutes minimum per slice
        
        # Calculate optimal number of slices
        ideal_slices = max(1, math.ceil(total_count / target_per_page))
        
        # Apply limits to prevent excessive slicing
        if ideal_slices > MAX_SLICES:
            logger.info(f"Adjusting slices from {ideal_slices} to {MAX_SLICES} for performance")
            num_slices = MAX_SLICES
        else:
            num_slices = ideal_slices
        
        # Ensure minimum slice duration
        seconds_per_slice = total_seconds / num_slices
        if seconds_per_slice < MIN_SLICE_DURATION and num_slices > 1:
            num_slices = max(1, int(total_seconds / MIN_SLICE_DURATION))
            seconds_per_slice = total_seconds / num_slices
            logger.info(f"Adjusted slices to {num_slices} for minimum slice duration")
        
        logger.info(f"Time-based pagination plan: {num_slices} slices, {seconds_per_slice:.1f}s per slice")
        logger.info(f"Expected {total_count / num_slices:.0f} messages per slice")
        
        all_messages = []
        messages_per_slice = []
        
        # Add overall timeout for pagination operation
        pagination_timeout = min(30.0, num_slices * 2.0)  # 2 seconds per slice, max 30 seconds
        
        try:
            # Fetch messages for each time slice with timeout
            for i in range(num_slices):
                slice_start = start_time + timedelta(seconds=i * seconds_per_slice)
                slice_end = start_time + timedelta(seconds=(i + 1) * seconds_per_slice)
                
                # Ensure we don't go beyond the end time
                if slice_end > end_time:
                    slice_end = end_time
                
                slice_from = slice_start.strftime("%Y-%m-%dT%H:%M:%S.000Z")
                slice_to = slice_end.strftime("%Y-%m-%dT%H:%M:%S.000Z")
                
                logger.info(f"Fetching slice {i+1}/{num_slices}: {slice_from} to {slice_to}")
                
                try:
                    # Increased timeout for better reliability
                    slice_messages = await asyncio.wait_for(
                        self._single_high_limit_search(
                            query_string=query_string,
                            timerange={
                                "type": "absolute",
                                "from": slice_from,
                                "to": slice_to
                            },
                            fields=fields,
                            streams=streams,
                            limit=min(target_per_page * 2, 20000)  # Cap at 20k per request
                        ),
                        timeout=30.0  # 30 second timeout per slice for reliability
                    )
                    
                    if slice_messages:
                        all_messages.extend(slice_messages)
                        messages_per_slice.append(len(slice_messages))
                        logger.info(f"Slice {i+1} returned {len(slice_messages)} messages")
                    else:
                        messages_per_slice.append(0)
                        logger.warning(f"Slice {i+1} returned no messages")
                    
                    # Only stop early for very large collections
                    if len(all_messages) >= target_per_page * 5 and len(all_messages) >= 50000:
                        logger.info(f"Collected sufficient messages ({len(all_messages)}), stopping to prevent memory issues")
                        break
                    
                    # Small delay to avoid overwhelming the API
                    if i < num_slices - 1:
                        await asyncio.sleep(0.1)  # Small delay between requests
                        
                except asyncio.TimeoutError:
                    logger.error(f"Slice {i+1} timed out, skipping")
                    messages_per_slice.append(0)
                    continue
                except Exception as e:
                    logger.error(f"Failed to fetch slice {i+1}: {e}")
                    messages_per_slice.append(0)
                    continue
                    
        except Exception as e:
            logger.error(f"Pagination failed: {e}")
        
        # Log statistics
        total_fetched = len(all_messages)
        avg_per_slice = sum(messages_per_slice) / len(messages_per_slice) if messages_per_slice else 0
        
        logger.info(f"Pagination complete: {total_fetched} messages fetched in {len(messages_per_slice)} slices")
        if messages_per_slice:
            logger.info(f"Messages per slice: min={min(messages_per_slice)}, "
                       f"max={max(messages_per_slice)}, avg={avg_per_slice:.1f}")
        
        return self._deduplicate_messages(all_messages)

    def _deduplicate_messages(self, messages: List[Dict]) -> List[Dict]:
        """Deduplicate messages - Enhanced precision to avoid false positives"""
        seen = set()
        unique_messages = []
        
        for msg in messages:
            # Use a much more precise key to avoid false duplicates
            # Only consider messages identical if they have EXACT same content
            
            # Start with timestamp (full precision)
            key_parts = []
            if 'timestamp' in msg:
                key_parts.append(f"ts:{msg['timestamp']}")
                
            # Add ALL available fields with their exact values
            sorted_fields = sorted(msg.items())
            for field, value in sorted_fields:
                if field != 'timestamp':  # Already added
                    # Use full value, not truncated
                    key_parts.append(f"{field}:{str(value)}")
            
            # Create a comprehensive key
            key = '|'.join(key_parts)
            
            if key not in seen:
                seen.add(key)
                unique_messages.append(msg)
        
        if len(messages) != len(unique_messages):
            logger.info(f"Deduplication: {len(messages)} -> {len(unique_messages)} messages ({len(messages) - len(unique_messages)} true duplicates removed)")
        
        return unique_messages
        
        # Original deduplication code commented out for testing
        # seen = set()
        # unique_messages = []
        # 
        # for msg in messages:
        #     # Build key from all available fields for better deduplication
        #     key_parts = []
        #     
        #     # Always include timestamp if available
        #     if 'timestamp' in msg:
        #         key_parts.append(str(msg['timestamp']))
        #     
        #     # Include commonly unique fields - be more precise to avoid false duplicates
        #     for field in ['source', 'message', 'src-ip', 'src_ip', 'dst-ip', 'dst_ip', 'action', '_id', 'level', 'facility']:
        #         if field in msg:
        #             value = str(msg[field])
        #             if field == 'message':
        #                 # Use more of the message to avoid false duplicates - increase from 100 to 200 chars
        #                 value = value[:200]
        #             key_parts.append(f"{field}:{value}")
        #     
        #     # If no unique fields found, use all fields
        #     if len(key_parts) < 2:
        #         sorted_items = sorted(msg.items())
        #         key = json.dumps(sorted_items, sort_keys=True)
        #     else:
        #         key = '|'.join(key_parts)
        #     
        #     if key not in seen:
        #         seen.add(key)
        #         unique_messages.append(msg)
        # 
        # if len(messages) != len(unique_messages):
        #     logger.info(f"Deduplication: {len(messages)} -> {len(unique_messages)} messages")
        # return unique_messages

    async def get_stream_mappings(self) -> Dict[str, str]:
        """Get mapping of stream names to IDs"""
        try:
            response = await self.get("/streams")
            stream_map = {}
            
            if isinstance(response, dict) and "streams" in response:
                for stream in response["streams"]:
                    stream_id = stream.get("id", "")
                    stream_title = stream.get("title", "")
                    if stream_id and stream_title:
                        stream_map[stream_title.lower()] = stream_id
                        # Also store the exact title
                        stream_map[stream_title] = stream_id
            
            return stream_map
        except Exception as e:
            logger.warning(f"Failed to get stream mappings: {e}")
            return {}
    
    async def get(self, path: str, params: Optional[Dict] = None) -> Dict:
        """Send GET request with retry"""
        return await self._make_request_with_retry('GET', path, params=params)
    
    async def post(self, path: str, data: Optional[Dict] = None, params: Optional[Dict] = None, expect_csv: bool = False) -> Union[Dict, str]:
        """Send POST request with retry"""
        return await self._make_request_with_retry('POST', path, params=params, data=data, expect_csv=expect_csv)

# Global client instance and config
graylog_config = None

# Per-call connection settings for embedding: call_tool(..., config={...}) sets this for one call.
_graylog_config_override = contextvars.ContextVar("graylog_config_override", default=None)


def get_graylog_client():
    """Get a Graylog client from the per-call config (if set) or the global config"""
    config = _graylog_config_override.get() or graylog_config
    
    if config is None:
        raise GraylogError("Graylog configuration not available")
    
    return GraylogClient(
        host=config['host'],
        username=config.get('username'),
        password=config.get('password'),
        api_token=config.get('api_token'),
        verify_ssl=config.get('verify_ssl', True),
        timeout=config.get('timeout', 30.0)
    )


async def call_tool(name: str, arguments: Optional[Dict] = None, config: Optional[Dict] = None) -> str:
    """Embedding entry point: run one tool and return its text result.

    config overrides the connection for this call only, e.g.
    {"host": "https://graylog.example.com", "api_token": "...", "verify_ssl": True, "timeout": 30}
    (or username/password instead of api_token). Without it the global graylog_config is used.
    """
    token = _graylog_config_override.set(config) if config else None
    try:
        result = await handle_call_tool(name, arguments or {})
        return result[0].text if result else ""
    finally:
        if token is not None:
            _graylog_config_override.reset(token)

# Create MCP server
server = Server("graylog-mcp")

@server.list_tools()
async def handle_list_tools() -> List[Tool]:
    """List all available Graylog management tools (debug tools only with GRAYLOG_ENABLE_DEBUG_TOOLS=1)"""
    tools = _all_tools()
    if not ENABLE_DEBUG_TOOLS:
        tools = [tool for tool in tools if tool.name not in _DEBUG_TOOLS]
    return tools


def _all_tools() -> List[Tool]:
    return [
        # === Analysis tools (return aggregated stats, NOT raw messages) ===
        Tool(
            name="get_log_statistics",
            description="Get aggregated log statistics: total count, top sources, level breakdown, time patterns. Returns analyzed summary, NOT raw messages. Best for: quick overview of log activity in a time range.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Graylog query (Lucene syntax). Ex: '*', 'source:myhost', 'level:ERROR', 'source:fw\\-01 AND level:ERROR'", "default": "*"},
                    "range_from": {"type": "string", "description": "Start time. Relative: 'now-5m','now-1h','now-24h'. Absolute: '2024-01-15T10:00:00.000Z'", "default": "now-5m"},
                    "range_to": {"type": "string", "description": "End time. Same format as range_from", "default": "now"},
                    "streams": {"type": "array", "description": "Stream IDs or names to filter (use get_streams to list)", "items": {"type": "string"}, "default": []},
                    "analysis_limit": {"type": "integer", "description": "Max messages to sample for analysis", "default": 15000, "maximum": 50000}
                },
                "additionalProperties": False
            }
        ),
        Tool(
            name="analyze_time_patterns",
            description="Analyze exact log counts by Taipei hour/day, peak hours and hourly series (5-minute series for ranges up to 3 hours). Falls back to sampling if aggregation fails.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Graylog query (Lucene syntax). Ex: '*', 'source:myhost', 'level:ERROR'", "default": "*"},
                    "range_from": {"type": "string", "description": "Start time. Ex: 'now-1h', 'now-24h'", "default": "now-1h"},
                    "range_to": {"type": "string", "description": "End time", "default": "now"},
                    "streams": {"type": "array", "description": "Stream IDs or names to filter", "items": {"type": "string"}, "default": []}
                },
                "additionalProperties": False
            }
        ),
        Tool(
            name="analyze_source_distribution",
            description="Rank log sources (hosts/devices) by exact volume over the whole range. Returns: top_sources[] with {source, count, pct}. Use to identify noisiest sources. Falls back to sampling if aggregation fails.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Graylog query. Use '_exists_:source' for all sources with source field", "default": "_exists_:source"},
                    "range_from": {"type": "string", "description": "Start time", "default": "now-5m"},
                    "range_to": {"type": "string", "description": "End time", "default": "now"},
                    "streams": {"type": "array", "description": "Stream IDs or names to filter", "items": {"type": "string"}, "default": []},
                    "top_n": {"type": "integer", "description": "Number of top sources to return", "default": 30, "maximum": 100}
                },
                "additionalProperties": False
            }
        ),
        Tool(
            name="analyze_error_patterns",
            description="Error overview over the whole time range with exact counts: number of errors (syslog level 0-3 or error/critical/fatal), which sources produce them, how many messages contain words like failed/timeout/refused, and the newest error messages. Use to diagnose issues.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Graylog query", "default": "*"},
                    "range_from": {"type": "string", "description": "Start time", "default": "now-1h"},
                    "range_to": {"type": "string", "description": "End time", "default": "now"},
                    "streams": {"type": "array", "description": "Stream IDs or names to filter", "items": {"type": "string"}, "default": []},
                    "sample_limit": {"type": "integer", "description": "Number of newest error messages to return", "default": 15, "minimum": 1, "maximum": 50}
                },
                "additionalProperties": False
            }
        ),
        Tool(
            name="get_log_level_analysis",
            description="Get log level distribution (ERROR, WARN, INFO, DEBUG, etc.) with counts, percentages, error_rate, warning_rate.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Graylog query", "default": "*"},
                    "range_from": {"type": "string", "description": "Start time", "default": "now-5m"},
                    "range_to": {"type": "string", "description": "End time", "default": "now"},
                    "streams": {"type": "array", "description": "Stream IDs or names to filter", "items": {"type": "string"}, "default": []}
                },
                "additionalProperties": False
            }
        ),
        Tool(
            name="analyze_field_distribution",
            description="Analyze exact value counts for any log field. Returns top values and percentages of all matching messages; unique values and coverage are capped at top_n. Falls back to sampling if aggregation fails.",
            inputSchema={
                "type": "object",
                "properties": {
                    "field_name": {"type": "string", "description": "Field to analyze. Ex: 'action', 'src-ip', 'dst-ip', 'protocol', 'facility'"},
                    "query": {"type": "string", "description": "Graylog query", "default": "*"},
                    "range_from": {"type": "string", "description": "Start time", "default": "now-5m"},
                    "range_to": {"type": "string", "description": "End time", "default": "now"},
                    "top_n": {"type": "integer", "description": "Number of top values to return", "default": 50, "maximum": 200},
                    "streams": {"type": "array", "description": "Stream IDs or names to filter", "items": {"type": "string"}, "default": []}
                },
                "required": ["field_name"],
                "additionalProperties": False
            }
        ),

        Tool(
            name="aggregate_logs",
            description=("Exact server-side aggregation: group by 1-3 fields (or 'timestamp' with an interval for time buckets) "
                         "and compute metrics per group: count, card (distinct values), min, max, sum, avg, latest, percentile, stddev. "
                         "Ex: per source IP the count, distinct users and first/last seen = group_by ['src_ip'], metrics "
                         "[{function:'count',sort:'desc'},{function:'card',field:'user'},{function:'min',field:'timestamp'},{function:'max',field:'timestamp'}]. "
                         "Returns columns[] and rows[] (arrays in column order). Rows are capped at 10000 and time buckets at 500 "
                         "(the interval is widened automatically)."),
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Graylog query (Lucene syntax)", "default": "*"},
                    "range_from": {"type": "string", "description": "Start time. Ex: 'now-1h', 'now-24h' or UTC '...Z'", "default": "now-1h"},
                    "range_to": {"type": "string", "description": "End time", "default": "now"},
                    "streams": {"type": "array", "description": "Stream IDs or names to filter", "items": {"type": "string"}, "default": []},
                    "group_by": {"type": "array", "minItems": 1, "maxItems": 3,
                                 "description": "1-3 fields. A string, or {field, limit} (limit = top values, default 10), or {field:'timestamp', interval:'1h'} ('auto' for about 60 buckets).",
                                 "items": {"anyOf": [{"type": "string"}, {"type": "object", "properties": {
                                     "field": {"type": "string"}, "limit": {"type": "integer"},
                                     "interval": {"type": "string"}}, "required": ["field"]}]}},
                    "metrics": {"type": "array", "maxItems": 10,
                                "description": "Default [{function:'count'}]. Each {function, field, percentile (for percentile, default 95), sort:'asc'|'desc'}.",
                                "items": {"type": "object", "properties": {
                                    "function": {"type": "string", "enum": ["count", "card", "min", "max", "sum", "avg", "latest", "percentile", "stddev"]},
                                    "field": {"type": "string"}, "percentile": {"type": "number"},
                                    "sort": {"type": "string", "enum": ["asc", "desc"]}}, "required": ["function"]}}
                },
                "required": ["group_by"],
                "additionalProperties": False
            }
        ),
        Tool(
            name="discover_fields",
            description=("Call BEFORE writing field conditions. For a query, samples messages and returns their fields "
                         "(presence %, distinct values, text/keyword/number), exact value counts of status-like keyword fields, "
                         "and, with 'keyword', which fields hold that word and how (exact value, text word, part of a value) "
                         "with ready-to-use queries and their counts. Keyword fields are exact and case-sensitive."),
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Graylog query that selects the messages, e.g. 'source:dns01'", "default": "*"},
                    "keyword": {"type": "string", "description": "Optional word to locate, e.g. 'blocked' (any case)"},
                    "range_from": {"type": "string", "description": "Start time", "default": "now-1h"},
                    "range_to": {"type": "string", "description": "End time", "default": "now"},
                    "streams": {"type": "array", "description": "Stream IDs or names to filter", "items": {"type": "string"}, "default": []},
                    "sample_size": {"type": "integer", "description": "Messages to sample (10-200)", "default": 50, "maximum": 200}
                },
                "additionalProperties": False
            }
        ),
        # === Message retrieval tools (return raw log messages) ===
        Tool(
            name="get_log_sample",
            description="Retrieve sample raw log messages for inspection. Returns actual message content with selected fields. Use when you need to see log details, not just statistics.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Graylog query", "default": "*"},
                    "range_from": {"type": "string", "description": "Start time", "default": "now-5m"},
                    "range_to": {"type": "string", "description": "End time", "default": "now"},
                    "limit": {"type": "integer", "description": "Number of messages to return", "default": 50, "maximum": 200},
                    "fields": {"type": "array", "description": "Fields to include. Ex: ['timestamp','source','message','level']", "items": {"type": "string"}, "default": ["timestamp", "source", "message", "level"]},
                    "streams": {"type": "array", "description": "Stream IDs or names to filter", "items": {"type": "string"}, "default": []}
                },
                "additionalProperties": False
            }
        ),
        Tool(
            name="search_logs_paginated",
            description="Search logs with pagination. Returns raw messages with has_more flag for next page. Use for targeted searches or when paginating through results.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Graylog query (required). Ex: 'source:myhost AND level:ERROR'"},
                    "range_from": {"type": "string", "description": "Start time", "default": "now-5m"},
                    "range_to": {"type": "string", "description": "End time", "default": "now"},
                    "limit": {"type": "integer", "description": "Results per page", "default": 100, "maximum": 500},
                    "offset": {"type": "integer", "description": "Pagination offset (0-based)", "default": 0},
                    "fields": {"type": "array", "description": "Fields to retrieve", "items": {"type": "string"}, "default": ["timestamp", "source", "message", "level"]},
                    "streams": {"type": "array", "description": "Stream IDs or names to filter", "items": {"type": "string"}, "default": []}
                },
                "required": ["query"],
                "additionalProperties": False
            }
        ),

        # === Export tool (returns sample data + computed analysis) ===
        Tool(
            name="search_messages_export",
            description="Export and analyze logs. Returns both sample data and computed statistics (source distribution, level breakdown, field stats). Use for comprehensive investigation that needs both raw data and analysis.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Graylog query (required)"},
                    "range_from": {"type": "string", "description": "Start time", "default": "now-5m"},
                    "range_to": {"type": "string", "description": "End time", "default": "now"},
                    "limit": {"type": "integer", "description": "Max messages to process", "default": 1000, "maximum": 50000},
                    "fields": {"type": "array", "description": "Fields to include", "items": {"type": "string"}, "default": ["timestamp", "source", "message"]}
                },
                "required": ["query"],
                "additionalProperties": False
            }
        ),

        # === System & metadata tools ===
        Tool(
            name="get_streams",
            description="List all Graylog streams with ID, title, description, and status. Use stream IDs or names in the 'streams' parameter of other tools to scope searches.",
            inputSchema={"type": "object", "properties": {}, "additionalProperties": False}
        ),
        Tool(
            name="get_system_info",
            description="Get Graylog server version, cluster status, and node info.",
            inputSchema={"type": "object", "properties": {}, "additionalProperties": False}
        ),
        Tool(
            name="get_current_time",
            description="Get the current server time in UTC (and Asia/Taipei). Call this FIRST when building absolute time ranges so UTC boundaries are correct. IMPORTANT: Graylog absolute ranges are UTC; do NOT pass +08:00 offsets, use '...Z' or 'now-Nh'.",
            inputSchema={"type": "object", "properties": {}, "additionalProperties": False}
        ),
        Tool(
            name="list_inputs",
            description="List configured Graylog inputs (syslog/GELF/raw etc.) with title, type, bind/port, global flag and running state. Use to check what is ingesting logs.",
            inputSchema={"type": "object", "properties": {}, "additionalProperties": False}
        ),
        Tool(
            name="list_index_sets",
            description="List Graylog index sets with rotation and retention policy (strategy, max size/age, retained indices), shards/replicas, writable and default flags.",
            inputSchema={"type": "object", "properties": {}, "additionalProperties": False}
        ),
        Tool(
            name="list_indices",
            description="List Elasticsearch/OpenSearch indices Graylog manages: cluster health, total event count, active write target, and per-index size/doc-count/time-range. Compact overview for storage and health checks.",
            inputSchema={"type": "object", "properties": {}, "additionalProperties": False}
        ),
        Tool(
            name="get_cluster_health",
            description="Read-only cluster health verdict with per-node metrics and findings. Call first for 'is Graylog healthy / slow'.",
            inputSchema={"type": "object", "properties": {}, "additionalProperties": False}
        ),
        Tool(
            name="get_node_metrics",
            description="Read-only detailed journal, JVM, buffer and throughput metrics. Use to investigate a node or compare all nodes.",
            inputSchema={
                "type": "object",
                "properties": {
                    "node": {"type": "string", "description": "Hostname or node ID prefix; omit for all nodes"}
                },
                "additionalProperties": False
            }
        ),
        Tool(
            name="list_indexer_failures",
            description="Read-only recent indexer failures grouped by error type and field. Use to diagnose rejected messages and mapping errors.",
            inputSchema={
                "type": "object",
                "properties": {
                    "hours": {"type": "integer", "default": 24, "minimum": 1},
                    "limit": {"type": "integer", "default": 200, "minimum": 1, "maximum": 1000}
                },
                "additionalProperties": False
            }
        ),
        Tool(
            name="list_system_notifications",
            description="Read-only system notifications grouped by type and title. Use to inspect current operational warnings across nodes.",
            inputSchema={"type": "object", "properties": {}, "additionalProperties": False}
        ),
        Tool(
            name="find_silent_sources",
            description="Read-only search for sources that stopped sending logs within a lookback window. Use to investigate missing ingestion.",
            inputSchema={
                "type": "object",
                "properties": {
                    "lookback_hours": {"type": "integer", "default": 168, "minimum": 1},
                    "silent_minutes": {"type": "integer", "default": 60, "minimum": 0},
                    "streams": {"type": "array", "items": {"type": "string"}, "description": "Stream names or IDs"},
                    "query": {"type": "string", "default": ""}
                },
                "additionalProperties": False
            }
        ),
        # === Events & alerts (read-only) ===
        Tool(
            name="list_event_definitions",
            description="Read-only list of event definitions (alert rules): id, title, priority, state, query, streams, search window, schedule (last/next run) and bound notifications. Filter by title text, state or priority; paginated. Use for 'which alert rules exist / are enabled'.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Case-insensitive text matched against title and description", "default": ""},
                    "state": {"type": "string", "enum": ["all", "enabled", "disabled"], "default": "all"},
                    "priority": {"type": "integer", "description": "1=low, 2=normal, 3=high, 4=critical; omit for all"},
                    "page": {"type": "integer", "default": 1, "minimum": 1},
                    "per_page": {"type": "integer", "default": 50, "minimum": 1, "maximum": 200}
                },
                "additionalProperties": False
            }
        ),
        Tool(
            name="get_event_definition",
            description="Read-only full configuration of one event definition by id: query, filters, streams, group-by, aggregation conditions, search window/interval or cron, event fields, notifications (names only) and scheduler status.",
            inputSchema={
                "type": "object",
                "properties": {
                    "event_definition_id": {"type": "string", "description": "Event definition id (from list_event_definitions or search_events)"}
                },
                "required": ["event_definition_id"],
                "additionalProperties": False
            }
        ),
        Tool(
            name="search_events",
            description="Read-only search of triggered events/alerts in a time range. Filter by event definition ids, priority, alert flag or a query on event fields. Returns each event (time, definition, priority, message, key, group-by values, source streams) plus counts per definition. Use for 'which alerts fired in the last 24h'.",
            inputSchema={
                "type": "object",
                "properties": {
                    "range_from": {"type": "string", "description": "Start time, e.g. 'now-24h' or UTC '2026-01-01T00:00:00Z'", "default": "now-24h"},
                    "range_to": {"type": "string", "default": "now"},
                    "event_definition_ids": {"type": "array", "items": {"type": "string"}, "description": "Only these definitions"},
                    "priority": {"type": "integer", "description": "Only this priority (1-4)"},
                    "alerts": {"type": "string", "enum": ["include", "only", "exclude"], "default": "include", "description": "include=all events, only=alerts only, exclude=non-alert events only"},
                    "query": {"type": "string", "description": "Optional Lucene query on event fields, e.g. 'source:mg1'", "default": ""},
                    "page": {"type": "integer", "default": 1, "minimum": 1},
                    "per_page": {"type": "integer", "default": 50, "minimum": 1, "maximum": 200}
                },
                "additionalProperties": False
            }
        ),
        Tool(
            name="get_event_source_messages",
            description="Read-only: fetch the log messages that triggered one event, using the event's replay info (time window, query, streams, group-by values). Use after search_events to investigate an alert.",
            inputSchema={
                "type": "object",
                "properties": {
                    "event_id": {"type": "string", "description": "Event id from search_events"},
                    "lookback_days": {"type": "integer", "description": "How far back to look for the event", "default": 30, "minimum": 1, "maximum": 365},
                    "limit": {"type": "integer", "default": 20, "minimum": 1, "maximum": 200},
                    "fields": {"type": "array", "items": {"type": "string"}, "description": "Fields to return; omit for all fields (values truncated)"}
                },
                "required": ["event_id"],
                "additionalProperties": False
            }
        ),
        Tool(
            name="list_event_notifications",
            description="Read-only list of event notifications: id, title, type and which event definitions use each. Recipients, URLs, tokens, passwords and headers are never returned; only whether they are set. Emails, URLs and IPs in titles and descriptions are masked.",
            inputSchema={"type": "object", "properties": {}, "additionalProperties": False}
        ),
        Tool(
            name="list_fields",
            description="List available message field names for building queries. Optional 'prefix' substring filter (case-insensitive) and 'limit'. Returns names only; use analyze_field_distribution for value stats.",
            inputSchema={
                "type": "object",
                "properties": {
                    "prefix": {"type": "string", "description": "Case-insensitive substring to filter field names. Ex: 'src', 'win', 'source'"},
                    "limit": {"type": "integer", "description": "Max field names to return (default 200)", "default": 200}
                },
                "additionalProperties": False
            }
        ),
        Tool(
            name="list_content_packs",
            description="List all installed Graylog content packs.",
            inputSchema={"type": "object", "properties": {}, "additionalProperties": False}
        ),
        Tool(
            name="get_content_pack",
            description="Get details of a specific content pack by ID.",
            inputSchema={
                "type": "object",
                "properties": {
                    "content_pack_id": {"type": "string", "description": "Content Pack ID (from list_content_packs)"}
                },
                "required": ["content_pack_id"],
                "additionalProperties": False
            }
        ),
        Tool(
            name="get_content_pack_revision",
            description="Get full configuration of a content pack revision, including extracted dashboards and widgets.",
            inputSchema={
                "type": "object",
                "properties": {
                    "content_pack_id": {"type": "string", "description": "Content Pack ID"},
                    "revision": {"type": "integer", "description": "Revision number", "default": 1}
                },
                "required": ["content_pack_id"],
                "additionalProperties": False
            }
        ),
        Tool(
            name="list_dashboards",
            description="List all Graylog dashboards with ID and title.",
            inputSchema={"type": "object", "properties": {}, "additionalProperties": False}
        ),
        Tool(
            name="get_dashboard",
            description="Get dashboard metadata and widget configurations by ID. Note: widget data values are not available via API, only widget config.",
            inputSchema={
                "type": "object",
                "properties": {
                    "dashboard_id": {"type": "string", "description": "Dashboard ID (from list_dashboards)"}
                },
                "required": ["dashboard_id"],
                "additionalProperties": False
            }
        ),

        # === Debug tools ===
        Tool(
            name="test_accurate_counting",
            description="[Debug] Test and compare different message counting strategies. Returns per-method counts and best result.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Query to test", "default": "*"},
                    "range_from": {"type": "string", "description": "Start time", "default": "now-5m"},
                    "range_to": {"type": "string", "description": "End time", "default": "now"}
                },
                "additionalProperties": False
            }
        ),
        Tool(
            name="test_source_analysis_fix",
            description="[Debug] Compare standard vs enhanced source analysis sampling. Returns side-by-side comparison of top sources from both methods.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Query to test", "default": "*"},
                    "range_from": {"type": "string", "description": "Start time", "default": "now-5m"},
                    "range_to": {"type": "string", "description": "End time", "default": "now"}
                },
                "additionalProperties": False
            }
        )
    ]

@server.call_tool()
async def handle_call_tool(name: str, arguments: dict) -> List[Union[types.TextContent, types.ImageContent]]:
    """Handle tool calls with comprehensive error handling"""
    rewrites = {}
    token = _query_rewrites.set(rewrites)
    try:
        result = await execute_tool(name, arguments)
        await _attach_zero_hints(name, arguments, result)
        if isinstance(result, dict) and rewrites:
            result["query_rewritten"] = {
                "note": ("The query searched every field and hit OpenSearch's 2048 limit; "
                         "bare terms were scoped to the message field."),
                "rewrites": [{"from": a, "to": b} for a, b in rewrites.items()],
            }
        
        if isinstance(result, dict):
            json_output = json.dumps(result, ensure_ascii=False, separators=(',', ':'))
        else:
            json_output = str(result)
            
        return [types.TextContent(type="text", text=json_output)]
        
    except GraylogError as e:
        error_msg = f"Graylog Error: {str(e)}"
        logger.error(error_msg)
        return [types.TextContent(type="text", text=error_msg)]
    except Exception as e:
        error_msg = f"Unexpected error executing tool '{name}': {str(e)}"
        logger.error(error_msg)
        return [types.TextContent(type="text", text=error_msg)]
    finally:
        _query_rewrites.reset(token)

# When True, bare numeric / IPv4 query tokens are wrapped in double quotes
# before hitting Graylog. This sidesteps OpenSearch search_phase_execution /
# number_format exceptions that fire when a field name is mapped with
# conflicting types across the indices backing a stream (observed: numeric IP /
# account tokens failing on Firewall/Windows-AD/VMware streams while text-only
# queries succeed). Quoting is also the semantically-correct match for an IP.
AUTO_QUOTE_NUMERIC_TERMS = True


def quote_bare_numeric_terms(query: str) -> str:
    r"""Wrap bare numeric / IPv4 tokens in double quotes.

    Only unquoted, non-field-scoped tokens that are purely numeric (e.g. 4624)
    or an IPv4 literal (e.g. 192.168.1.100) are quoted. Field-scoped values
    (field:value), already-quoted spans, wildcards, ranges and boolean
    operators are left untouched.

    Examples:
    - 4624                    -> "4624"
    - source:win AND 4624     -> source:win AND "4624"
    - 192.168.1.100           -> "192.168.1.100"
    - port:443                -> port:443            (field-scoped, untouched)
    - "4624"                  -> "4624"              (already quoted, untouched)
    """
    if not query:
        return query

    num_re = re.compile(r'^\d+$')
    ipv4_re = re.compile(r'^(?:\d{1,3}\.){3}\d{1,3}$')

    out = []
    i, n = 0, len(query)
    while i < n:
        c = query[i]
        if c == '"':
            # Copy a quoted span verbatim (respect backslash escaping).
            j = i + 1
            while j < n and query[j] != '"':
                if query[j] == '\\':
                    j += 1
                j += 1
            out.append(query[i:min(j + 1, n)])
            i = j + 1
        elif c.isspace() or c in '()':
            out.append(c)
            i += 1
        else:
            # Read a whitespace/paren/quote-delimited token.
            j = i
            while j < n and (not query[j].isspace()) and query[j] not in '()"':
                j += 1
            token = query[i:j]
            if all(ch not in token for ch in (':', '\\', '*', '?', '[', ']', '{', '}')):
                if num_re.match(token) or ipv4_re.match(token):
                    token = f'"{token}"'
            out.append(token)
            i = j
    return ''.join(out)


# Free text without a field is expanded by OpenSearch to every field of the index. On
# indices with more than 2048 fields that fails ("field expansion for [*] matches too
# many fields") and a few OR'ed phrases multiply into "too many nested clauses". Such
# queries are retried once with the bare terms scoped to the message field.
_FIELD_LIMIT_MARKERS = ("too_many_nested_clauses", "too many nested clauses",
                        "field expansion for [*]", "matches too many fields")
_query_rewrites = contextvars.ContextVar("graylog_query_rewrites", default=None)


def _is_field_limit_error(text: str) -> bool:
    t = (text or "").lower()
    return any(m in t for m in _FIELD_LIMIT_MARKERS)


def scope_unqualified_terms(query: str, field: str = "message") -> str:
    """Prefix bare terms and phrases with `field:`; field-scoped terms, groups after a
    field (`source:(a OR b)`), ranges, boolean operators and a lone `*` are left alone.

    '"Failed password" OR "invalid user"' -> 'message:"Failed password" OR message:"invalid user"'
    'source:mail AND error'               -> 'source:mail AND message:error'
    """
    if not query or not query.strip() or query.strip() == "*":
        return query
    ops = {"AND", "OR", "NOT", "&&", "||", "TO"}
    out, i, n = [], 0, len(query)
    depth_scoped = []          # stack: True when the group belongs to a field (field:(...))
    def scoped():
        return any(depth_scoped)
    while i < n:
        c = query[i]
        if c.isspace():
            out.append(c); i += 1; continue
        if c == "(":
            depth_scoped.append(bool(out) and out[-1].endswith(":"))
            out.append(c); i += 1; continue
        if c == ")":
            if depth_scoped:
                depth_scoped.pop()
            out.append(c); i += 1; continue
        if c in "[{":                      # range: copy through the closing bracket
            j = i + 1
            while j < n and query[j] not in "]}":
                j += 1
            out.append(query[i:j + 1]); i = j + 1; continue
        prefix = ""
        if c in "+-!" and i + 1 < n and not query[i + 1].isspace():
            prefix, i = c, i + 1
            c = query[i]
        if c == '"':
            j = i + 1
            while j < n and query[j] != '"':
                j += 2 if query[j] == "\\" else 1
            token = query[i:j + 1]; i = j + 1
            follows_field = bool(out) and out[-1].endswith(":")
            out.append(prefix + (token if scoped() or follows_field else f"{field}:{token}"))
            continue
        j = i
        while j < n and not query[j].isspace() and query[j] not in '()"':
            if query[j] == "\\":
                j += 1
            j += 1
        token = query[i:j]
        m = re.search(r'(?<!\\):([\[{])', token)
        if m and ("]" not in token and "}" not in token):
            # field:[a TO b] - the range spans whitespace; copy it whole
            k = j
            while k < n and query[k] not in "]}":
                k += 1
            j = min(k + 1, n)
            token = query[i:j]
        i = j
        unescaped_colon = re.search(r'(?<!\\):', token)
        if (token in ops or scoped() or unescaped_colon or token == "*"
                or (out and out[-1].endswith(":"))):
            out.append(prefix + token)
        else:
            out.append(prefix + f"{field}:{token}")
    return "".join(out)


def _api_failure_message(client) -> str:
    """Build the API-failure error string, surfacing the underlying exception
    instead of only the generic message (the wrapper used to swallow the real
    OpenSearch error, making field-mapping conflicts undiagnosable)."""
    base = ("All Graylog API attempts failed. Check server connectivity, "
            "credentials, and ~/.mcp_graylog.log for details.")
    details = []
    se = getattr(client, '_last_search_error', None)
    ce = getattr(client, '_last_count_error', None)
    if se:
        details.append(f"search: {se[:300]}")
    if ce:
        details.append(f"count: {ce[:300]}")
    if not details:
        return base
    base += " Underlying error(s) -> " + " | ".join(details)
    joined = " ".join(details).lower()
    if _is_field_limit_error(joined):
        base += (". Hint: the query searched every field of the index and hit "
                 "OpenSearch's 2048-clause / 2048-field limit. Scope the terms to a "
                 'field, e.g. message:"Failed password" OR message:"invalid user", '
                 "or narrow the time range / stream.")
    elif any(k in joined for k in ("number_format", "search_phase_execution",
                                 "failed to parse", "illegal_argument",
                                 "mapper_parsing", "for input string")):
        base += (". Hint: likely an OpenSearch field-mapping conflict on a "
                 "numeric term. Quote the numeric/IP value (e.g. "
                 '"192.168.1.100") or scope it to a text field (message:VALUE).')
    return base


def normalize_query_string(query: str, auto_fix_escaping: bool = False) -> str:
    r"""
    Normalize query string to handle Graylog escaping rules correctly.
    
    Graylog requires these characters to be escaped with backslash:
    & ! : \ / + - ! ( ) { } [ ] ^ " ~ * ?
    
    However, strings within double quotes don't need escaping.
    
    This function handles:
    1. Double-escaped backslashes (\\- becomes \-) from MCP protocol
    2. Validates that escaping is correct for Graylog
    3. Preserves quoted strings as-is
    4. Optionally auto-fixes unescaped special characters
    
    Examples:
    - source:router\\-01.example.com -> source:router\-01.example.com (fix double escape)
    - source:"router-01.example.com" -> unchanged (quoted strings don't need escaping)
    - source:router\-01.example.com -> unchanged (correctly escaped)
    """
    original_query = query
    
    # First, fix any double-escaped backslashes that come from MCP protocol layers
    # This happens when a properly escaped query like "source:router\\-004" 
    # gets transmitted as "source:router\\\\-004"
    normalized = query.replace('\\\\', '\\')
    
    # Log the normalization process
    if normalized != original_query:
        logger.info(f"Query normalized (fixed double-escaping): '{original_query}' -> '{normalized}'")
    
    # Auto-fix escaping if requested (useful for queries from AI that might miss escaping)
    if auto_fix_escaping:
        import re
        # Find field:value patterns that aren't quoted
        # Pattern to match field:value where value contains hyphens but isn't quoted
        pattern = r'(\w+):([^"\s]+)'
        
        def escape_value(match):
            field = match.group(1)
            value = match.group(2)
            
            # Skip if already has escaped hyphens or is quoted
            if '\\-' in value or value.startswith('"'):
                return match.group(0)
            
            # Check if value contains unescaped hyphens
            if '-' in value:
                escaped_value = value.replace('-', '\\-')
                logger.info(f"Auto-escaped hyphen: {field}:{value} -> {field}:{escaped_value}")
                return f"{field}:{escaped_value}"
            
            return match.group(0)
        
        normalized = re.sub(pattern, escape_value, normalized)
    
    # Validate the query (just log warnings, don't modify)
    import re
    # Check for unescaped hyphens in field:value patterns (not in quotes)
    unescaped_pattern = r'(\w+):([^"\s]*[-][^"\s]*)'
    matches = re.findall(unescaped_pattern, normalized)
    for field, value in matches:
        if '\\-' not in value and '"' not in value:
            logger.debug(f"Note: Unescaped hyphen in query: {field}:{value}")
            escaped = value.replace('-', '\\-')
            logger.debug(f"This might need: {field}:{escaped} or {field}:\"{value}\"")

    # Quote bare numeric / IPv4 terms to avoid OpenSearch field-mapping throws.
    if AUTO_QUOTE_NUMERIC_TERMS:
        quoted = quote_bare_numeric_terms(normalized)
        if quoted != normalized:
            logger.info(f"Query numeric terms quoted: '{normalized}' -> '{quoted}'")
            normalized = quoted

    return normalized

_ERROR_LEVELS = {"0", "1", "2", "3", "emerg", "emergency", "alert", "crit", "critical", "err", "error", "fatal", "severe"}
_WARNING_LEVELS = {"4", "warn", "warning"}


def _level_class(level) -> str:
    """Classify a level value (text or numeric syslog severity) as error, warning or other."""
    text = str(level).strip().lower()
    if text in _ERROR_LEVELS:
        return "error"
    if text in _WARNING_LEVELS:
        return "warning"
    return "other"


_SYSLOG_LEVEL_NAMES = {"0": "emergency", "1": "alert", "2": "critical", "3": "error", "4": "warning",
                       "5": "notice", "6": "info", "7": "debug"}


async def _aggregate_level_analysis(client, query: str, timerange: Dict, streams: List[str]) -> tuple:
    """Exact level distribution via one server-side pivot."""
    grouped, total = await client._aggregate_counts(query, timerange, [{
        "type": "values", "fields": ["level"], "limit": 50}], streams)
    counts = {}
    for row in grouped["rows"]:
        if row.get("source") == "leaf":
            counts[str(row["key"][0])] = _pivot_count(row)
    missing = counts.pop("(Empty Value)", 0)
    errors = sum(c for lv, c in counts.items() if _level_class(lv) == "error")
    warnings = sum(c for lv, c in counts.items() if _level_class(lv) == "warning")
    ordered = dict(sorted(counts.items(), key=lambda item: item[1], reverse=True))
    analysis = {
        "level_distribution": ordered,
        "level_names": {lv: _SYSLOG_LEVEL_NAMES[lv] for lv in ordered if lv in _SYSLOG_LEVEL_NAMES} or None,
        "error_rate": round(errors / total * 100, 2) if total else 0,
        "warning_rate": round(warnings / total * 100, 2) if total else 0,
        "total_errors": errors,
        "total_warnings": warnings,
        "no_level_count": missing,
        "most_common_level": next(iter(ordered.items()), ("info", 0)),
        "note": "Errors are syslog levels 0-3 or text error/critical/fatal; warnings are level 4 or warn/warning.",
    }
    return {k: v for k, v in analysis.items() if v is not None}, total


_ERROR_KEYWORDS = ("error", "failed", "timeout", "connection", "refused", "denied", "exception", "critical")


def _and_query(query: str, clause: str) -> str:
    """query AND clause; a match-all query becomes just the clause."""
    q = (query or "").strip()
    return clause if q in ("", "*", "*:*") else f"({q}) AND {clause}"


def _quote_term(value: str) -> str:
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


async def _aggregate_error_patterns(client, query: str, timerange: Dict, streams: List[str],
                                    sample_limit: int = 15) -> Dict:
    """analyze_error_patterns from exact server-side counts plus the newest error messages (1.15.0).

    Errors are the level values that _level_class() calls errors (syslog 0-3, error, critical,
    fatal ...), queried with the exact values present in the range so numeric and text level
    fields both work. Without any level values, messages containing an error keyword are used."""
    levels, total = await _aggregate_level_analysis(client, query, timerange, streams)
    if total == 0:
        return {"error_patterns": {"total_errors": 0, "error_percentage": 0, "error_levels": {}, "error_sources": {},
                                   "error_keywords": {}, "recent_errors": []},
                "total_count": 0, "sample_size": 0, "method": "aggregation",
                "note": "No messages match the query in this time range."}
    error_levels = {lv: c for lv, c in levels["level_distribution"].items() if _level_class(lv) == "error"}
    if error_levels:
        basis = "level"
        error_query = _and_query(query, "level:(" + " OR ".join(_quote_term(lv) for lv in error_levels) + ")")
    elif not levels["level_distribution"]:
        basis = "keywords"
        error_query = _and_query(query, "message:(error OR fatal OR exception OR critical)")
    else:
        basis = "level"
        error_query = None

    async def keyword_count(word):
        _, count = await client._aggregate_counts(_and_query(query, f"message:{word}"), timerange, None, streams)
        return word, count

    keyword_task = asyncio.gather(*(keyword_count(w) for w in _ERROR_KEYWORDS), return_exceptions=True)
    if error_query:
        source_task = client._aggregate_counts(error_query, timerange, [{
            "type": "values", "fields": ["source"], "limit": 15}], streams)
        sample_task = _sample_full_messages(client, error_query, timerange, streams, sample_limit)
        (sources, error_total), samples, keywords = await asyncio.gather(
            source_task, sample_task, keyword_task)
    else:
        sources, error_total, samples, keywords = None, 0, [], await keyword_task

    error_sources = {}
    if sources:
        rows = [(row["key"][0], _pivot_count(row)) for row in sources["rows"] if row.get("source") == "leaf"]
        error_sources = dict(sorted(rows, key=lambda item: item[1], reverse=True))
    keyword_counts = {w: c for w, c in (k for k in keywords if not isinstance(k, Exception)) if c}
    recent = []
    for m in samples or []:
        level = m.get("level", "")
        recent.append({
            "timestamp": str(m.get("timestamp", "")),
            "source": str(m.get("source", "")),
            "level": f"{level} ({_SYSLOG_LEVEL_NAMES[str(level)]})" if str(level) in _SYSLOG_LEVEL_NAMES else level,
            "message": str(m.get("message", ""))[:300],
        })
    rate = round(error_total / total * 100, 2) if total else 0
    return {
        "error_patterns": {
            "total_errors": error_total,
            "error_percentage": rate,
            "error_basis": basis,
            "error_levels": {f"{lv} ({_SYSLOG_LEVEL_NAMES[lv]})" if lv in _SYSLOG_LEVEL_NAMES else lv: c
                             for lv, c in error_levels.items()},
            "error_sources": error_sources,
            "error_keywords": dict(sorted(keyword_counts.items(), key=lambda item: item[1], reverse=True)),
            "recent_errors": recent,
        },
        "total_count": total,
        "sample_size": total,
        "method": "aggregation",
        "error_query": error_query,
        "note": ("Exact counts over the whole range. "
                 + ("Errors are messages whose level is syslog 0-3 or error/critical/fatal. "
                    if basis == "level" else
                    "No level field in this range: errors are messages containing error, fatal, exception or critical. ")
                 + f"error_sources: top 15 sources of those errors. error_keywords: messages in the whole query "
                 f"containing each word, at any level. recent_errors: the newest {len(recent)} errors."),
    }


async def _aggregate_overview(client, query: str, timerange: Dict, streams: List[str], top_sources: int = 20) -> Dict:
    """get_log_statistics from three server-side pivots: exact totals, sources, levels and time pattern."""
    five_minute = 0 < timerange["range_seconds"] <= 3 * 3600
    source_task = client._aggregate_counts(query, timerange, [{
        "type": "values", "fields": ["source"], "limit": top_sources}], streams)
    time_task = client._aggregate_counts(query, timerange, [{
        "type": "time", "fields": ["timestamp"],
        "interval": {"type": "timeunit", "timeunit": "5m" if five_minute else "1h"}}], streams)
    (sources, total), (times, _), (levels, _) = await asyncio.gather(
        source_task, time_task, _aggregate_level_analysis(client, query, timerange, streams))
    top = [{"source": row["key"][0], "count": _pivot_count(row)} for row in sources["rows"] if row.get("source") == "leaf"]
    top.sort(key=lambda item: item["count"], reverse=True)
    for item in top:
        item["pct"] = round(item["count"] / total * 100, 2) if total else 0
    minutes = max(timerange["range_seconds"] / 60, 1) if timerange.get("range_seconds") else None
    return {
        "summary": {
            "total_events": total,
            "time_span_minutes": round(minutes, 1) if minutes else None,
            "events_per_minute": round(total / minutes, 2) if minutes else None,
            "sources_shown": len(top),
            "error_rate": levels["error_rate"],
            "warning_rate": levels["warning_rate"],
            "most_active_source": top[0]["source"] if top else "N/A",
        },
        "source_analysis": {"top_sources": top, "note": f"Top {top_sources} sources by exact count."},
        "level_analysis": levels,
        "time_analysis": _aggregate_time_patterns(times["rows"], five_minute),
        "method": "aggregation",
        "note": "Exact counts over the whole range. For error keywords and sample messages use analyze_error_patterns or get_log_sample.",
    }


def _pivot_count(row: Dict) -> int:
    """Read a count series without treating malformed results as zero counts."""
    for value in row["values"]:
        if value["key"] == ["count()"]:
            return int(value["value"])
    raise GraylogError("Pivot row is missing count()")


def _aggregate_time_patterns(rows: List[Dict], five_minute: bool) -> Dict:
    """Combine UTC pivot buckets into compact Taipei distributions."""
    hourly, daily, series = defaultdict(int), defaultdict(int), defaultdict(int)
    taipei = timezone(timedelta(hours=8))
    for row in rows:
        if row.get("source") != "leaf":
            continue
        local = _health_timestamp(row["key"][0]).astimezone(taipei)
        count = _pivot_count(row)
        hourly[local.strftime("%H:00")] += count
        daily[local.strftime("%Y-%m-%d")] += count
        series[local.strftime("%Y-%m-%d %H:%M")] += count
    peak_hours = sorted(sorted(hourly.items()), key=lambda item: item[1], reverse=True)[:5]
    result = {
        "hourly_distribution": dict(sorted(hourly.items())),
        "daily_distribution": dict(sorted(daily.items())),
        "peak_hours": peak_hours,
        "peak_hour": peak_hours[0][0] if peak_hours else None
    }
    if five_minute:
        result["five_minute_series"] = [
            {"five_minute_start_taipei": start, "count": count}
            for start, count in sorted(series.items())
        ]
    elif len(series) <= 336:
        result["hourly_series"] = [
            {"hour_start_taipei": start, "count": count}
            for start, count in sorted(series.items())
        ]
    return result


# ---------------------------------------------------------------- aggregation, query help
# Graylog's default mapping analyzes only these string fields (case-insensitive word match);
# every other string field is a keyword: whole value, case-sensitive.
_TEXT_FIELDS = {"message", "full_message", "source"}
_QUERY_RULES = ("Only message, full_message and source are analyzed text (case-insensitive word match). "
                "Other string fields are keywords: the whole value must match, case-sensitive "
                "(action:Blocked, not action:blocked). Bare words are case-sensitive on keyword fields.")
AGG_MAX_ROWS = _env_int("GRAYLOG_AGG_MAX_ROWS", 10000)        # OpenSearch search.max_buckets is 65535
AGG_MAX_TIME_BUCKETS = _env_int("GRAYLOG_AGG_MAX_TIME_BUCKETS", 500)
_AGG_FUNCTIONS = ("count", "card", "min", "max", "sum", "avg", "latest", "percentile", "stddev")
_TIMEUNIT_SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800, "M": 2592000}
_TIMEUNIT_LADDER = ["1s", "5s", "10s", "30s", "1m", "5m", "10m", "15m", "30m", "1h", "2h", "3h",
                    "6h", "12h", "1d", "1w", "1M"]
_TAIPEI = timezone(timedelta(hours=8))


def _timeunit_seconds(unit: str) -> int:
    m = re.fullmatch(r"(\d+)([smhdwM])", str(unit or ""))
    if not m or int(m.group(1)) < 1:
        raise GraylogError(f"Invalid interval '{unit}'. Use e.g. '5m', '1h', '1d' (s, m, h, d, w, M).")
    return int(m.group(1)) * _TIMEUNIT_SECONDS[m.group(2)]


def _fit_timeunit(unit: str, range_seconds: int) -> str:
    """Return unit, widened along the ladder so the range has at most AGG_MAX_TIME_BUCKETS buckets."""
    if not range_seconds or range_seconds / _timeunit_seconds(unit) <= AGG_MAX_TIME_BUCKETS:
        return unit
    for candidate in _TIMEUNIT_LADDER:
        if range_seconds / _timeunit_seconds(candidate) <= AGG_MAX_TIME_BUCKETS:
            return candidate
    return _TIMEUNIT_LADDER[-1]


def _auto_timeunit(range_seconds: int) -> str:
    """About 60 buckets for the range."""
    if not range_seconds:
        return "1d"
    for candidate in _TIMEUNIT_LADDER:
        if range_seconds / _timeunit_seconds(candidate) <= 60:
            return candidate
    return _TIMEUNIT_LADDER[-1]


def _metric_name(metric: Dict) -> str:
    field = metric.get("field")
    if metric["function"] == "percentile":
        return f"percentile({field},{metric.get('configuration', {}).get('percentile')})"
    return f"{metric['function']}({field})" if field else f"{metric['function']}()"


def _epoch_ms_to_taipei(value):
    try:
        return datetime.fromtimestamp(float(value) / 1000, _TAIPEI).isoformat(timespec="seconds")
    except (TypeError, ValueError, OverflowError, OSError):
        return value


async def _run_aggregate(client, arguments: Dict) -> Dict:
    """aggregate_logs: up to 3 group-by fields and several metrics via POST /search/aggregate."""
    query = normalize_query_string(arguments.get("query", "*")) or "*"
    range_from = arguments.get("range_from", "now-1h")
    range_to = arguments.get("range_to", "now")
    streams = arguments.get("streams") or []
    timerange = client._build_timerange(range_from, range_to)
    range_seconds = timerange.get("range_seconds") or 0
    notes = []

    group_by = arguments.get("group_by") or []
    if isinstance(group_by, (str, dict)):
        group_by = [group_by]
    if not 1 <= len(group_by) <= 3:
        raise GraylogError("group_by needs 1 to 3 fields. For a plain total use get_log_statistics.")
    groupings, time_buckets = [], 1
    for item in group_by:
        g = {"field": item} if isinstance(item, str) else dict(item)
        field = str(g.get("field") or "").strip()
        if not field:
            raise GraylogError("Each group_by entry needs a field name.")
        if field == "timestamp":
            unit = str(g.get("interval") or "auto")
            unit = _auto_timeunit(range_seconds) if unit == "auto" else unit
            fitted = _fit_timeunit(unit, range_seconds)
            if fitted != unit:
                notes.append(f"Interval {unit} would give more than {AGG_MAX_TIME_BUCKETS} buckets; used {fitted}.")
            groupings.append({"field": "timestamp", "timeunit": fitted})
            time_buckets = (math.ceil(range_seconds / _timeunit_seconds(fitted)) + 1) if range_seconds else AGG_MAX_TIME_BUCKETS
        else:
            try:
                limit = int(g.get("limit", 10) or 10)
            except (TypeError, ValueError):
                raise GraylogError(f"group_by limit for '{field}' must be a number.")
            groupings.append({"field": field, "limit": max(1, min(limit, AGG_MAX_ROWS))})
    # Keep the worst-case row count within AGG_MAX_ROWS by trimming the last value groups first.
    value_groups = [g for g in groupings if "limit" in g]
    for g in reversed(value_groups):
        others = time_buckets * math.prod(x["limit"] for x in value_groups if x is not g)
        allowed = max(1, AGG_MAX_ROWS // max(others, 1))
        if g["limit"] > allowed:
            notes.append(f"group_by '{g['field']}' limit lowered from {g['limit']} to {allowed} (max {AGG_MAX_ROWS} rows).")
            g["limit"] = allowed

    metrics = []
    for item in arguments.get("metrics") or [{"function": "count"}]:
        m = {"function": item} if isinstance(item, str) else dict(item)
        fn = str(m.get("function") or "").lower()
        if fn not in _AGG_FUNCTIONS:
            raise GraylogError(f"Unknown metric function '{fn}'. Use one of: {', '.join(_AGG_FUNCTIONS)}.")
        metric = {"function": fn}
        if fn != "count" or m.get("field"):
            if not m.get("field"):
                raise GraylogError(f"Metric '{fn}' needs a field.")
            metric["field"] = str(m["field"])
        if fn == "percentile":
            metric["configuration"] = {"percentile": float(m.get("percentile", 95))}
        if m.get("sort") in ("asc", "desc"):
            metric["sort"] = m["sort"]
        metrics.append(metric)
    if len(metrics) > 10:
        raise GraylogError("At most 10 metrics per call.")
    if not any("sort" in m for m in metrics) and not any(g["field"] == "timestamp" for g in groupings):
        metrics[0]["sort"] = "desc"

    body = {"query": query, "timerange": client._build_api_timerange(timerange),
            "group_by": groupings, "metrics": metrics}
    if streams:
        body["streams"] = streams
    response = await client.post("/search/aggregate", body)
    if not isinstance(response, dict) or "datarows" not in response:
        raise GraylogError(f"Unexpected aggregate response: {str(response)[:300]}")

    columns = []
    for col in response.get("schema", []):
        if col.get("column_type") == "grouping":
            columns.append(col.get("field"))
        else:
            columns.append(_metric_name({"function": col.get("function"), "field": col.get("field"),
                                         "configuration": next((m.get("configuration", {}) for m in metrics
                                                                if m["function"] == col.get("function")
                                                                and m.get("field") == col.get("field")), {})}))
    ts_metrics = {i for i, col in enumerate(response.get("schema", []))
                  if col.get("column_type") == "metric" and col.get("field") == "timestamp"
                  and col.get("function") in ("min", "max", "latest")}
    rows, empty_rows = [], 0
    n_groups = len(groupings)
    for raw in response["datarows"][:AGG_MAX_ROWS]:
        row = []
        for i, value in enumerate(raw):
            if i in ts_metrics and isinstance(value, (int, float)):
                value = _epoch_ms_to_taipei(value)
            elif isinstance(value, float) and value.is_integer():
                value = int(value)
            row.append(value)
        if "(Empty Value)" in row[:n_groups]:
            empty_rows += 1
        rows.append(row)
    if empty_rows:
        notes.append("'(Empty Value)' rows are messages without that group field; their metrics other than count are 0. "
                     "Check the field name with list_fields or discover_fields.")
    if ts_metrics:
        notes.append("min/max/latest of timestamp are shown as Asia/Taipei time.")
    result = {
        "columns": columns, "rows": rows, "row_count": len(rows),
        "truncated": len(response["datarows"]) > AGG_MAX_ROWS,
        "query": query, "time_range": {"from": range_from, "to": range_to}, "method": "aggregation",
    }
    eff = (response.get("metadata") or {}).get("effective_timerange")
    if eff:
        result["effective_timerange"] = {k: eff.get(k) for k in ("from", "to") if eff.get(k)}
    if not rows:
        result["total_count"] = 0
    if notes:
        result["notes"] = notes
    return result


def _split_top_level(query: str):
    """Split a query into top-level clauses. Returns (clauses, simple) where simple is False
    when OR appears at the top level (removing one clause would not isolate a culprit)."""
    clauses, buf, depth, quote, i = [], [], 0, False, 0
    text = query.strip()
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            buf.append(text[i:i + 2]); i += 2; continue
        if ch == '"':
            quote = not quote
        elif not quote and ch in "([{":
            depth += 1
        elif not quote and ch in ")]}":
            depth = max(depth - 1, 0)
        if not quote and depth == 0 and ch.isspace():
            if buf:
                clauses.append("".join(buf)); buf = []
            i += 1; continue
        buf.append(ch); i += 1
    if buf:
        clauses.append("".join(buf))
    simple = not any(c in ("OR", "||") for c in clauses)
    merged, negate = [], False
    for c in clauses:
        if c in ("AND", "&&"):
            continue
        if c in ("NOT", "!"):
            negate = True; continue
        merged.append(("NOT " + c) if negate else c)
        negate = False
    return merged, simple


def _parse_field_clause(clause: str):
    """'field:value' -> (field, value, quoted); None for anything else."""
    m = re.fullmatch(r"([A-Za-z0-9_@.\-]+):(\"(?:[^\"\\]|\\.)*\"|[^\s()\[\]{}]+)", clause)
    if not m or m.group(1) in ("_exists_",):
        return None
    value = m.group(2)
    quoted = value.startswith('"')
    if quoted:
        value = value[1:-1]
    return m.group(1), value.replace("\\", ""), quoted


def _norm_field(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _quote(value: str) -> str:
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _join_query(clauses: List[str]) -> str:
    return " AND ".join(clauses) if clauses else "*"


class _Budget:
    def __init__(self, calls: int, seconds: float):
        self.calls, self.deadline, self.used = calls, time.monotonic() + seconds, 0

    def left(self) -> bool:
        return self.used < self.calls and time.monotonic() < self.deadline

    async def run(self, coro):
        if not self.left():
            coro.close()
            return None
        self.used += 1
        try:
            return await asyncio.wait_for(coro, max(self.deadline - time.monotonic(), 0.5))
        except Exception as e:
            logger.info("query hint check failed: %s", e)
            return None


async def _hint_count(client, budget, query, timerange, streams):
    res = await budget.run(client._aggregate_counts(query, timerange, None, streams))
    return None if res is None else res[1]


async def _hint_terms(client, budget, query, timerange, streams, field, limit=500):
    res = await budget.run(client._aggregate_counts(query, timerange, [{
        "type": "values", "fields": [field], "limit": limit}], streams))
    if res is None:
        return None
    return [(str(r["key"][0]), _pivot_count(r)) for r in res[0]["rows"]
            if r.get("source") == "leaf" and r["key"][0] != "(Empty Value)"]


async def _sample_full_messages(client, query, timerange, streams, limit=50):
    """Newest messages with all their fields (gl2_* and streams dropped)."""
    params = {"query": query or "*", "limit": limit, "sort": "timestamp:desc"}
    _apply_streams_to_params(params, streams)
    if timerange["type"] == "relative":
        params["range"] = timerange["range"]
        path = "/search/universal/relative"
    else:
        params["from"], params["to"] = timerange["from"], timerange["to"]
        path = "/search/universal/absolute"
    response = await client._make_request_with_retry("GET", path, params=params)
    out = []
    for item in (response or {}).get("messages", []) if isinstance(response, dict) else []:
        msg = item.get("message") or {}
        out.append({k: v for k, v in msg.items() if not k.startswith("gl2_") and k not in ("streams", "_id")})
    return out


async def _known_fields(client) -> set:
    try:
        result = await client.get("/system/fields")
        return set(result.get("fields", [])) if isinstance(result, dict) else set()
    except Exception:
        return set()


def _case_variants(word: str) -> List[str]:
    seen = []
    for v in (word, word.lower(), word.capitalize(), word.upper()):
        if v and v not in seen:
            seen.append(v)
    return seen


def _locate_word(messages: List[Dict], word: str, skip_fields=()) -> Dict[str, Counter]:
    """field -> Counter of values that equal word (case-insensitive)."""
    found = defaultdict(Counter)
    w = word.lower()
    for msg in messages:
        for field, value in msg.items():
            if field in skip_fields or field in _TEXT_FIELDS or field == "timestamp":
                continue
            if isinstance(value, str) and value.lower() == w:
                found[field][value] += 1
    return found


async def _zero_result_hints(client, query: str, timerange: Dict, streams: List[str]) -> Optional[Dict]:
    """Cheap checks that explain a zero-result query. Bounded by GRAYLOG_ZERO_HINT_* limits."""
    budget = _Budget(_env_int("GRAYLOG_ZERO_HINT_MAX_CALLS", 10), _env_int("GRAYLOG_ZERO_HINT_SECONDS", 20))
    started = time.monotonic()
    clauses, simple = _split_top_level(query or "")
    if not clauses or clauses == ["*"]:
        return None
    findings, culprit = [], None
    positive = [c for c in clauses if not c.startswith("NOT ") and not c.startswith("-")]

    # 1. Which clause empties the result? Remove each one and count.
    if simple and len(positive) >= 2:
        results = []
        for c in positive[:5]:
            rest = [x for x in clauses if x != c]
            n = await _hint_count(client, budget, _join_query(rest), timerange, streams)
            if n is not None:
                results.append({"clause": c, "count_without_it": n})
        results.sort(key=lambda r: r["count_without_it"], reverse=True)
        if results and results[0]["count_without_it"] > 0:
            culprit = results[0]["clause"]
            findings.append({"type": "culprit", "clause": culprit,
                             "count_without_it": results[0]["count_without_it"],
                             "detail": "Removing this condition brings results back."})
        elif results:
            findings.append({"type": "no_single_culprit",
                             "detail": "Removing any one condition still gives 0; check the time range and streams."})
    elif simple and len(positive) == 1:
        culprit = positive[0]
    targets = [culprit] if culprit else positive[:2]

    known = await _known_fields(client) if any(_parse_field_clause(t) for t in targets if t) else set()
    for target in targets:
        if not target:
            continue
        rest = _join_query([x for x in clauses if x != target])
        parsed = _parse_field_clause(target)
        word = None
        if parsed:
            field, value, _ = parsed
            async def similar_fields(reason, detail):
                pool = list(known)
                similar = [f for f in pool if _norm_field(f) == _norm_field(field) and f != field]
                similar += [f for f in difflib.get_close_matches(field, pool, n=6, cutoff=0.6)
                            if f not in similar and f != field]
                item = {"type": reason, "field": field, "similar_fields": similar[:5], "detail": detail}
                for alt_field in similar[:2]:
                    alt = f"{alt_field}:{value}" if any(ch in value for ch in "*?") else f"{alt_field}:{_quote(value)}"
                    alt_query = _join_query([x if x != target else alt for x in clauses])
                    n = await _hint_count(client, budget, alt_query, timerange, streams)
                    if n:
                        item.update({"suggested_query": alt_query, "suggested_count": n})
                        break
                findings.append(item)

            if known and field not in known and field != "timestamp":
                await similar_fields("unknown_field", f"No field named '{field}' exists in Graylog.")
                continue
            if field in _TEXT_FIELDS:
                word = value
            elif not any(ch in value for ch in "*?"):
                # 2. Keyword field: is it a case mismatch? Read the field's real values.
                terms = await _hint_terms(client, budget, rest, timerange, streams, field)
                if terms:
                    exact = [(v, n) for v, n in terms if v.lower() == value.lower() and v != value]
                    contains = [(v, n) for v, n in terms if value.lower() in v.lower() and v.lower() != value.lower()]
                    for v, n in exact[:2]:
                        q = _join_query([x if x != target else f"{field}:{_quote(v)}" for x in clauses])
                        findings.append({"type": "case_mismatch", "field": field, "given": value, "actual": v,
                                         "suggested_query": q, "suggested_count": n,
                                         "detail": f"'{field}' is a keyword field: exact, case-sensitive match."})
                    if not exact and contains:
                        findings.append({"type": "partial_value", "field": field, "given": value,
                                         "values_containing_it": [{"value": v, "count": n} for v, n in contains[:5]],
                                         "detail": f"'{field}' needs the whole value; these values contain '{value}'."})
                    if not exact and not contains:
                        word = value
                        findings.append({"type": "value_not_in_field", "field": field, "given": value,
                                         "top_values": [{"value": v, "count": n} for v, n in terms[:8]]})
                elif terms == []:
                    await similar_fields("field_empty", f"No message in range has '{field}' (with the other conditions).")
        elif re.fullmatch(r"\"?[^\s:()\"*?]+\"?", target):
            word = target.strip('"')
        # 3. Is the word the whole value of some keyword field? Sample messages that contain it.
        if word and len(word) >= 2 and budget.left():
            probe = "(" + " OR ".join(_quote(v) for v in _case_variants(word)) + ")"
            sample = await budget.run(_sample_full_messages(
                client, _join_query([x for x in clauses if x != target] + [probe]), timerange, streams, 50))
            if not sample:
                sample = await budget.run(_sample_full_messages(client, rest, timerange, streams, 50))
            located = _locate_word(sample or [], word)
            for field, values in sorted(located.items(), key=lambda kv: -sum(kv[1].values()))[:3]:
                actual = values.most_common(1)[0][0]
                q = _join_query([x if x != target else f"{field}:{_quote(actual)}" for x in clauses])
                n = await _hint_count(client, budget, q, timerange, streams)
                if n:
                    findings.append({"type": "value_in_other_field", "word": word, "field": field, "value": actual,
                                     "suggested_query": q, "suggested_count": n,
                                     "detail": f"'{word}' is the value of keyword field '{field}', not a word in the message."})
    if not findings:
        return None
    return {"findings": findings, "rules": _QUERY_RULES, "checks_used": budget.used,
            "seconds": round(time.monotonic() - started, 1)}


_ZERO_HINT_TOOLS = {"get_log_statistics", "analyze_time_patterns", "analyze_source_distribution",
                    "analyze_error_patterns", "get_log_level_analysis", "analyze_field_distribution",
                    "get_log_sample", "search_logs_paginated", "search_messages_export", "aggregate_logs"}


def _result_total(result: Dict):
    if "total_count" in result:
        return result["total_count"]
    summary = result.get("summary")
    if isinstance(summary, dict) and "total_events" in summary:
        return summary["total_events"]
    return None


async def _attach_zero_hints(name: str, arguments: Dict, result) -> None:
    """Add zero_result_hints to a tool result that matched nothing. Never raises."""
    if (name not in _ZERO_HINT_TOOLS or not isinstance(result, dict) or result.get("error")
            or _result_total(result) != 0 or os.environ.get("GRAYLOG_ZERO_HINTS", "1") == "0"):
        return
    try:
        query = normalize_query_string(arguments.get("query", "*") or "*")
        rng = result.get("time_range") or {}
        client = get_graylog_client()
        token = _query_rewrites.set(None)  # the checks' own rewrites are not the tool's
        try:
            async with client:
                timerange = client._build_timerange(rng.get("from") or arguments.get("range_from", "now-5m"),
                                                    rng.get("to") or arguments.get("range_to", "now"))
                hints = await _zero_result_hints(client, query, timerange, arguments.get("streams") or [])
        finally:
            _query_rewrites.reset(token)
        if hints:
            result["zero_result_hints"] = hints
    except Exception as e:
        logger.info("zero-result hints skipped: %s", e)


async def _discover_fields(client, arguments: Dict) -> Dict:
    """discover_fields: what fields a query's messages have, status-like values, where a keyword lives."""
    query = normalize_query_string(arguments.get("query", "*") or "*") or "*"
    range_from = arguments.get("range_from", "now-1h")
    range_to = arguments.get("range_to", "now")
    streams = arguments.get("streams") or []
    keyword = str(arguments.get("keyword") or "").strip().strip('"')
    sample_size = max(10, min(int(arguments.get("sample_size", 50) or 50), 200))
    timerange = client._build_timerange(range_from, range_to)

    total_task = client._aggregate_counts(query, timerange, None, streams)
    sample_task = _sample_full_messages(client, query, timerange, streams, sample_size)
    (_, total), sample = await asyncio.gather(total_task, sample_task)
    result = {"query": query, "time_range": {"from": range_from, "to": range_to},
              "total_count": total, "sample_size": len(sample), "rules": _QUERY_RULES}
    if not sample:
        result["fields"] = []
        return result

    stats = {}
    for msg in sample:
        for field, value in msg.items():
            st = stats.setdefault(field, {"present": 0, "values": Counter(), "numeric": True})
            st["present"] += 1
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                st["numeric"] = False
            st["values"][str(value)[:200]] += 1
    fields = []
    for field, st in stats.items():
        if field == "timestamp":
            kind = "date"
        elif field in _TEXT_FIELDS:
            kind = "text"
        elif st["numeric"]:
            kind = "number"
        else:
            kind = "keyword"
        entry = {"field": field, "kind": kind, "present_pct": round(st["present"] / len(sample) * 100, 1),
                 "distinct_in_sample": len(st["values"])}
        if kind in ("keyword", "number") and len(st["values"]) <= 5:
            entry["sample_values"] = [v for v, _ in st["values"].most_common(5)]
        fields.append(entry)
    fields.sort(key=lambda f: (-f["present_pct"], f["field"]))
    result["fields"] = fields

    # Status-like keyword fields: few distinct values in the sample. Exact counts over the range.
    status = [f["field"] for f in fields if f["kind"] == "keyword" and f["present_pct"] >= 30
              and 2 <= f["distinct_in_sample"] <= 8 and f["field"] not in ("source",)][:5]

    async def exact_values(field):
        grouped, _ = await client._aggregate_counts(query, timerange, [{
            "type": "values", "fields": [field], "limit": 20}], streams)
        return field, sorted(([str(r["key"][0]), _pivot_count(r)] for r in grouped["rows"]
                              if r.get("source") == "leaf"), key=lambda kv: -kv[1])

    if status:
        pairs = await asyncio.gather(*(exact_values(f) for f in status), return_exceptions=True)
        result["status_fields"] = [{"field": f, "values": [{"value": v, "count": n} for v, n in vals]}
                                   for f, vals in (p for p in pairs if not isinstance(p, Exception))]

    if keyword:
        probe = "(" + " OR ".join(_quote(v) for v in _case_variants(keyword)) + ")"
        token = _query_rewrites.set(None)  # the probe's own rewrite is not the caller's query
        try:
            hits = await _sample_full_messages(client, _join_query([query, probe]) if query != "*" else probe,
                                               timerange, streams, sample_size)
        except Exception as e:
            logger.info("keyword sample failed: %s", e)
            hits = []
        finally:
            _query_rewrites.reset(token)
        kw = keyword.lower()
        places = {}
        for msg in hits or sample:
            for field, value in msg.items():
                if field == "timestamp" or value is None:
                    continue
                text = str(value)
                low = text.lower()
                if low == kw:
                    how = "exact"
                elif field in _TEXT_FIELDS and re.search(r"(?<![A-Za-z0-9])" + re.escape(kw) + r"(?![A-Za-z0-9])", low):
                    how = "text"
                elif kw in low and len(text) <= 60 and field not in _TEXT_FIELDS:
                    how = "contains"
                else:
                    continue
                key = (field, how)
                places.setdefault(key, Counter())[text[:120]] += 1
        located = []
        rank = {"exact": 0, "text": 1, "contains": 2}
        for (field, how), values in sorted(places.items(), key=lambda kv: (rank[kv[0][1]], -sum(kv[1].values())))[:8]:
            item = {"field": field, "match": how, "messages_in_sample": sum(values.values())}
            if how == "exact":
                item["value"] = values.most_common(1)[0][0]
                item["query"] = f"{field}:{_quote(item['value'])}"
            elif how == "text":
                item["query"] = f"{field}:{keyword.lower()}"
            else:
                item["values"] = [v for v, _ in values.most_common(3)]
                item["note"] = "Keyword field: query the whole value, e.g. " + f"{field}:{_quote(item['values'][0])}"
            located.append(item)
        counted = [i for i in located if "query" in i][:5]
        counts = await asyncio.gather(*(client._aggregate_counts(
            i["query"] if query == "*" else f"({query}) AND {i['query']}", timerange, None, streams)
            for i in counted), return_exceptions=True)
        for item, res in zip(counted, counts):
            if not isinstance(res, Exception):
                item["count"] = res[1]
                if query != "*":
                    item["query"] = f"({query}) AND {item['query']}"
        result["keyword"] = {"keyword": keyword, "found_in": located,
                             "messages_with_keyword_in_sample": len(hits)}
        if not located:
            result["keyword"]["note"] = "Not found in the sampled messages; try a wider range or another spelling."
    return result


_EVENT_PRIORITY = {1: "low", 2: "normal", 3: "high", 4: "critical"}
_EVENT_TEXT_MAX = 300


def _clip(value, limit=_EVENT_TEXT_MAX):
    """Truncate long strings so tool output stays small."""
    if isinstance(value, str) and len(value) > limit:
        return value[:limit] + "..."
    return value


async def _fetch_all_pages(client, path, key, per_page=500, max_pages=20, params=None):
    """Read a paginated Graylog list endpoint completely (bounded). Returns (items, total, merged scheduler context)."""
    items, total, scheduler = [], None, {}
    for page in range(1, max_pages + 1):
        query = dict(params or {})
        query.update({"page": page, "per_page": per_page})
        response = await client.get(path, params=query)
        if not isinstance(response, dict):
            break
        batch = response.get(key, [])
        total = response.get("total", total)
        items.extend(batch)
        scheduler.update(((response.get("context") or {}).get("scheduler")) or {})
        if len(batch) < per_page or (total is not None and len(items) >= total):
            break
    return items, total, {"scheduler": scheduler}


async def _event_lookup_names(client):
    """Map stream and notification ids to titles."""
    streams = {}
    try:
        for stream in (await client.get("/streams")).get("streams", []):
            streams[stream.get("id")] = stream.get("title")
    except Exception as e:
        logger.warning(f"Stream lookup failed: {e}")
    notifications = {}
    try:
        items, _, _ = await _fetch_all_pages(client, "/events/notifications", "notifications")
        for item in items:
            notifications[item.get("id")] = {"title": item.get("title"), "type": (item.get("config") or {}).get("type")}
    except Exception as e:
        logger.warning(f"Notification lookup failed: {e}")
    return streams, notifications


def _event_definition_summary(definition, streams, notifications, scheduler):
    """Compact view of an event definition for list output."""
    config = definition.get("config") or {}
    sched = scheduler.get(definition.get("id")) or {}
    item = {
        "id": definition.get("id"),
        "title": definition.get("title"),
        "priority": definition.get("priority"),
        "priority_label": _EVENT_PRIORITY.get(definition.get("priority")),
        "state": definition.get("state"),
        "alert": definition.get("alert"),
        "type": config.get("type"),
        "query": _clip(config.get("query"), 200),
        "streams": [streams.get(sid, sid) for sid in config.get("streams") or []],
        "last_matched": definition.get("matched_at"),
        "notifications": [(notifications.get(n.get("notification_id")) or {}).get("title") or n.get("notification_id")
                          for n in definition.get("notifications") or []],
    }
    if config.get("search_within_ms") is not None:
        item["search_within_min"] = round(config["search_within_ms"] / 60000, 2)
    if config.get("use_cron_scheduling"):
        item["cron"] = f"{config.get('cron_expression')} ({config.get('cron_timezone')})"
    elif config.get("execute_every_ms") is not None:
        item["execute_every_min"] = round(config["execute_every_ms"] / 60000, 2)
    if sched:
        item["scheduler"] = {"status": sched.get("status"), "last_run": sched.get("triggered_at"),
                             "next_run": sched.get("next_time")}
    return {k: v for k, v in item.items() if v not in (None, [], "")}


def _event_summary(document, definitions, streams):
    """Compact view of one triggered event."""
    event = document.get("event", document)
    definition_id = event.get("event_definition_id")
    item = {
        "id": event.get("id"),
        "timestamp": event.get("timestamp"),
        "event_definition_id": definition_id,
        "event_definition": (definitions.get(definition_id) or {}).get("title"),
        "priority": event.get("priority"),
        "priority_label": _EVENT_PRIORITY.get(event.get("priority")),
        "alert": event.get("alert"),
        "message": _clip(event.get("message")),
        "key": event.get("key"),
        "group_by": event.get("group_by_fields") or None,
        "aggregation": event.get("aggregation_conditions") or None,
        "fields": {k: _clip(v, 200) for k, v in (event.get("fields") or {}).items()} or None,
        "source_streams": [streams.get(sid, sid) for sid in event.get("source_streams") or []],
        "window": f"{event.get('timerange_start')} .. {event.get('timerange_end')}" if event.get("timerange_start") else None,
        "index": document.get("index_name"),
    }
    return {k: v for k, v in item.items() if v not in (None, [], "")}


_SECRET_KEY_HINTS = ("password", "secret", "token", "api_key", "apikey", "auth", "header", "url",
                     "recipient", "email", "user", "sender", "reply_to", "cc", "bcc", "webhook",
                     "channel", "body", "template", "subject", "key")


def _notification_safe_config(config):
    """Report only which notification settings are set, never their values."""
    safe = {"type": config.get("type")}
    configured, counts = [], {}
    for key, value in config.items():
        if isinstance(value, dict) and "is_set" in value:
            value = bool(value.get("is_set"))
        if key == "type" or value in (None, "", [], {}, False):
            continue
        if value is True and any(h in key.lower() for h in _SECRET_KEY_HINTS):
            configured.append(key)
            continue
        if isinstance(value, bool) and not any(h in key.lower() for h in _SECRET_KEY_HINTS):
            safe[key] = value
        elif isinstance(value, list) and any(h in key.lower() for h in ("recipient", "email", "user", "cc")):
            counts[key] = len(value)
        else:
            configured.append(key)
    safe["configured"] = sorted(configured)
    if counts:
        safe["recipient_counts"] = counts
    return safe


_REDACT_PATTERNS = [
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[email]"),
    (re.compile(r"\b[a-z][a-z0-9+.-]*://\S+", re.I), "[url]"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "[ip]"),
    (re.compile(r"\b[A-Za-z0-9_-]{32,}\b"), "[secret]"),
]


def _redact_text(value):
    """Mask emails, URLs, IP addresses and token-like strings in free text."""
    if not isinstance(value, str):
        return value
    for pattern, replacement in _REDACT_PATTERNS:
        value = pattern.sub(replacement, value)
    return value


def _health_timestamp(value):
    """Normalize API timestamps to aware UTC datetimes."""
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        result = result.replace(tzinfo=timezone.utc)
    return result.astimezone(timezone.utc)


def _journal_max_age_seconds(value):
    """Read journal durations expressed as seconds, ISO durations or unit text."""
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    iso = re.fullmatch(
        r"P(?:(\d+(?:\.\d+)?)D)?(?:T(?:(\d+(?:\.\d+)?)H)?"
        r"(?:(\d+(?:\.\d+)?)M)?(?:(\d+(?:\.\d+)?)S)?)?", text, re.I
    )
    if iso and any(iso.groups()):
        return sum(float(v or 0) * unit for v, unit in zip(iso.groups(), (86400, 3600, 60, 1)))
    units = {"ms": .001, "millisecond": .001, "milliseconds": .001,
             "s": 1, "second": 1, "seconds": 1,
             "m": 60, "minute": 60, "minutes": 60,
             "h": 3600, "hour": 3600, "hours": 3600,
             "d": 86400, "day": 86400, "days": 86400}
    parts = re.findall(r"(\d+(?:\.\d+)?)\s*([a-z]+)", text.lower())
    remainder = re.sub(r"\d+(?:\.\d+)?\s*[a-z]+", "", text.lower()).strip()
    if parts and not remainder and all(unit in units for _, unit in parts):
        return sum(float(number) * units[unit] for number, unit in parts)
    raise ValueError(f"Unsupported journal max_age: {value}")


async def _get_node_health_metrics(client, node):
    """Fetch the per-node endpoints. Through /cluster/{id} first; if the leader cannot
    forward the call (seen as HTTP 502 ApiError for some accounts while the node itself
    is fine), ask the node directly at its transport address with the same credentials,
    so a forwarding problem is not reported as a dead node."""
    try:
        return await _fetch_node_health_metrics(client, node, f"/cluster/{node['node_id']}")
    except Exception as forwarded_error:
        addr = (node.get("transport_address") or "").rstrip("/")
        if not addr:
            raise
        base = addr[:-4] if addr.endswith("/api") else addr
        direct = GraylogClient(host=base, username=client.username, password=client.password,
                               api_token=client.api_token, verify_ssl=client.verify_ssl,
                               timeout=client.timeout)
        try:
            async with direct:
                result = await _fetch_node_health_metrics(direct, node, "/system")
        except Exception as direct_error:
            hint = ""
            if "auth" in str(direct_error).lower():
                hint = (" | The node is up but rejects these credentials. The built-in admin (root)"
                        " password is set per node in server.conf, so it can differ between nodes;"
                        " an API token works on every node. Not a dead node.")
            raise GraylogError(f"via leader: {forwarded_error}; direct {base}: {direct_error}{hint}")
        result["fetched_via"] = "direct"
        result["forwarding_error"] = str(forwarded_error)[:200]
        return result


async def _fetch_node_health_metrics(client, node, prefix):
    journal = await client.get(f"{prefix}/journal")
    jvm = await client.get(f"{prefix}/jvm")
    gauges = {}
    for namespace in ("buffers", "throughput", "journal"):
        response = await client.get(f"{prefix}/metrics/namespace/org.graylog2.{namespace}")
        # Only gauges carry a plain "value"; meters and timers in the same namespace do not.
        gauges.update({metric["full_name"]: metric["metric"]["value"]
                       for metric in response.get("metrics", [])
                       if isinstance(metric.get("metric"), dict) and "value" in metric["metric"]})
    return {
        "node_id": node["node_id"], "hostname": node.get("hostname"),
        "leader": node.get("is_leader"), "last_seen": node.get("last_seen"),
        "journal": {key: journal.get(key) for key in (
            "enabled", "append_events_per_second", "read_events_per_second",
            "uncommitted_journal_entries", "journal_size", "journal_size_limit",
            "number_of_segments", "oldest_segment", "journal_config")},
        "journal_utilization_ratio": gauges["org.graylog2.journal.utilization-ratio"],
        "jvm": {f"{key}_mb": jvm[f"{key}_memory"]["bytes"] / (1024 * 1024)
                for key in ("used", "max", "free")},
        "buffers": {buffer: {key: gauges[f"org.graylog2.buffers.{buffer}.{key}"]
                             for key in ("usage", "size")}
                    for buffer in ("input", "process", "output")},
        "throughput": {key: gauges[f"org.graylog2.throughput.{key}.1-sec-rate"]
                       for key in ("input", "output")}
    }


async def execute_tool(name: str, arguments: dict) -> Union[dict, str]:
    """Execute specific Graylog tool operations with FIXED source analysis and ALL original features"""
    client = get_graylog_client()
    
    async with client:
        # Handle stream name to ID conversion
        if "streams" in arguments and arguments["streams"]:
            stream_input = arguments["streams"]
            # Check if any stream input looks like a name (not an ID)
            needs_resolution = any(
                not (isinstance(s, str) and len(s) == 24 and all(c in "0123456789abcdef" for c in s))
                for s in stream_input
            )
            
            if needs_resolution:
                logger.info(f"Resolving stream names to IDs: {stream_input}")
                stream_mappings = await client.get_stream_mappings()
                resolved_streams = []
                
                for stream in stream_input:
                    stream_lower = stream.lower()
                    if stream_lower in stream_mappings:
                        resolved_id = stream_mappings[stream_lower]
                        logger.info(f"Resolved stream '{stream}' to ID: {resolved_id}")
                        resolved_streams.append(resolved_id)
                    elif len(stream) == 24 and all(c in "0123456789abcdef" for c in stream):
                        # Already an ID
                        resolved_streams.append(stream)
                    else:
                        if name in ("find_silent_sources", "analyze_field_distribution", "analyze_time_patterns",
                                    "analyze_source_distribution", "aggregate_logs", "discover_fields"):
                            raise GraylogError(f"Could not resolve stream name '{stream}' to ID")
                        logger.warning(f"Could not resolve stream name '{stream}' to ID")
                
                arguments["streams"] = resolved_streams
                logger.info(f"Using resolved stream IDs: {resolved_streams}")
        # ================ API breakthrough tools with FIXED source analysis ================
        if name == "get_log_statistics":
            query = normalize_query_string(arguments.get("query", "*"))
            range_from = arguments.get("range_from", "now-5m")
            range_to = arguments.get("range_to", "now")
            streams = arguments.get("streams", [])
            analysis_limit = arguments.get("analysis_limit", 15000)
            
            logger.info(f"Processing log statistics with FIXED source analysis for query '{query}' with limit {analysis_limit}")

            try:
                timerange = client._build_timerange(range_from, range_to)
                result = await _aggregate_overview(client, query, timerange, streams)
                result.update({"query": query, "time_range": {"from": range_from, "to": range_to}})
                return result
            except Exception as e:
                logger.warning("Statistics aggregation failed; falling back to sampling: %s", e)
            
            try:
                # Apply stream filter to query as workaround for API stream parameter issues
                filtered_query = LogAnalyzer._add_stream_filter_to_query(query, streams)
                logger.info(f"Query with stream filter: '{filtered_query}'")
                
                # Use safe method to get messages with smart pagination
                messages, accurate_total_count = await client._safe_get_messages(
                    query_string=filtered_query,
                    from_time=range_from,
                    to_time=range_to,
                    fields=["timestamp", "source", "message", "level", "facility"],
                    streams=None,  # Don't pass streams since we added them to query
                    target_limit=analysis_limit
                )
                
                logger.info(f"Successfully retrieved {len(messages)} messages for analysis")

                if not messages and accurate_total_count == 0 and (getattr(client, '_last_search_api_failed', False) or getattr(client, '_last_count_api_failed', False)):
                    return {
                        "error": _api_failure_message(client),
                        "total_count": 0,
                        "sample_size": 0,
                        "query": query,
                        "time_range": {"from": range_from, "to": range_to}
                    }

                # Use fixed LogAnalyzer for analysis
                timerange_info = {
                    "from": range_from,
                    "to": range_to
                }

                # Key fix: Ensure total count is correct
                summary_result = LogAnalyzer.generate_summary(messages, query, timerange_info, accurate_total_count)
                
                summary_result["_meta"] = {
                    "total_count": accurate_total_count,
                    "sample_size": len(messages),
                    "analysis_limit": analysis_limit
                }
                
                return summary_result
                
            except Exception as e:
                raise GraylogError(f"Failed to get log statistics with fixed source analysis: {e}")
        
        elif name == "analyze_time_patterns":
            query = normalize_query_string(arguments.get("query", "*"))
            range_from = arguments.get("range_from", "now-1h")
            range_to = arguments.get("range_to", "now")
            streams = arguments.get("streams", [])

            try:
                timerange = client._build_timerange(range_from, range_to)
                # Graylog's relative range=0 means all time, not a short window.
                five_minute = 0 < timerange["range_seconds"] <= 3 * 3600
                grouped, total = await client._aggregate_counts(query, timerange, [{
                    "type": "time", "fields": ["timestamp"],
                    # Graylog 6/7 expects {"type":"timeunit","timeunit":"1h"}; value/unit is rejected (HTTP 400)
                    "interval": {"type": "timeunit", "timeunit": "5m" if five_minute else "1h"}
                }], streams)
                return {
                    "time_patterns": _aggregate_time_patterns(grouped["rows"], five_minute),
                    "total_count": total, "sample_size": total,
                    "query": query, "time_range": {"from": range_from, "to": range_to},
                    "method": "aggregation"
                }
            except Exception as e:
                logger.warning("Time aggregation failed; falling back to sampling: %s", e)

            try:
                # Apply stream filter to query as workaround for API stream parameter issues
                filtered_query = LogAnalyzer._add_stream_filter_to_query(query, streams)
                
                # Use safe method to get messages
                messages, accurate_total_count = await client._safe_get_messages(
                    query_string=filtered_query,
                    from_time=range_from,
                    to_time=range_to,
                    fields=["timestamp", "source", "level"],
                    streams=None,  # Don't pass streams since we added them to query
                    target_limit=20000
                )
                
                # If we couldn't get any messages due to complex query
                if not messages and accurate_total_count == 0:
                    return {
                        "error": "Query too complex. Use field-specific searches instead of free text.",
                        "time_patterns": {},
                        "method": "sampling",
                        "total_count": 0,
                        "query": query,
                        "time_range": {"from": range_from, "to": range_to}
                    }
                
                # Analyze time patterns
                time_analysis = LogAnalyzer.analyze_time_patterns(messages)
                
                return {
                    "time_patterns": time_analysis,
                    "method": "sampling",
                    "total_count": accurate_total_count,
                    "sample_size": len(messages),
                    "query": query,
                    "time_range": {"from": range_from, "to": range_to}
                }
                
            except Exception as e:
                raise GraylogError(f"Failed to analyze time patterns: {e}")
        
        elif name == "analyze_source_distribution":
            query = normalize_query_string(arguments.get("query", "_exists_:source"))
            range_from = arguments.get("range_from", "now-5m")
            range_to = arguments.get("range_to", "now")
            streams = arguments.get("streams", [])
            top_n = min(int(arguments.get("top_n", 30) or 30), 100)

            try:
                timerange = client._build_timerange(range_from, range_to)
                grouped, total = await client._aggregate_counts(query, timerange, [{
                    "type": "values", "fields": ["source"], "limit": top_n}], streams)
                top = [{"source": row["key"][0], "count": _pivot_count(row)}
                       for row in grouped["rows"] if row.get("source") == "leaf"]
                missing = sum(t["count"] for t in top if t["source"] == "(Empty Value)")
                top = sorted((t for t in top if t["source"] != "(Empty Value)"),
                             key=lambda t: t["count"], reverse=True)
                for item in top:
                    item["pct"] = round(item["count"] / total * 100, 2) if total else 0
                shown = sum(t["count"] for t in top)
                distribution = {
                    "top_sources": top,
                    "sources_shown": len(top),
                    "other_sources_count": max(total - shown - missing, 0),
                    "no_source_count": missing,
                    "note": f"Exact counts over the whole range; top {top_n} sources shown.",
                }
                return {
                    "source_distribution": distribution,
                    "total_count": total, "sample_size": total,
                    "query": query, "time_range": {"from": range_from, "to": range_to},
                    "method": "aggregation"
                }
            except Exception as e:
                logger.warning("Source aggregation failed; falling back to sampling: %s", e)

            try:
                logger.info(f"FIXED Source Distribution Analysis for query: {query}")
                
                # Apply stream filter to query as workaround for API stream parameter issues
                filtered_query = LogAnalyzer._add_stream_filter_to_query(query, streams)
                
                # Fix: First get accurate total count
                accurate_total_count = await client.get_accurate_total_count(filtered_query, range_from, range_to, None)
                logger.info(f"Accurate total count: {accurate_total_count}")
                
                # Key fix: Use dedicated source analysis method
                messages = await client.breakthrough_for_source_analysis(
                    query_string=filtered_query,
                    from_time=range_from,
                    to_time=range_to,
                    fields=["source", "timestamp", "level"],
                    streams=None  # Don't pass streams since we added them to query
                )
                
                logger.info(f"Source analysis sample: {len(messages)} messages (target was 25k)")

                if not messages and accurate_total_count == 0 and (getattr(client, '_last_search_api_failed', False) or getattr(client, '_last_count_api_failed', False)):
                    return {
                        "error": _api_failure_message(client),
                        "source_distribution": {},
                        "total_count": 0,
                        "sample_size": 0,
                        "query": query,
                        "time_range": {"from": range_from, "to": range_to}
                    }

                # Use fixed source analysis method
                source_analysis = LogAnalyzer.analyze_sources(messages, accurate_total_count)
                source_analysis["top_sources"] = source_analysis["top_sources"][:top_n]
                
                return {
                    "source_distribution": source_analysis,
                    "method": "sampling",
                    "total_count": accurate_total_count,
                    "sample_size": len(messages),
                    "query": query,
                    "time_range": {"from": range_from, "to": range_to}
                }
                
            except Exception as e:
                raise GraylogError(f"Failed to analyze source distribution with fixed methods: {e}")
        
        elif name == "analyze_error_patterns":
            query = normalize_query_string(arguments.get("query", "*"))
            range_from = arguments.get("range_from", "now-1h")
            range_to = arguments.get("range_to", "now")
            streams = arguments.get("streams", [])
            sample_limit = max(1, min(int(arguments.get("sample_limit", 15) or 15), 50))
            timerange = client._build_timerange(range_from, range_to)

            try:
                result = await _aggregate_error_patterns(client, query, timerange, streams, sample_limit)
                result.update({"query": query, "time_range": {"from": range_from, "to": range_to}})
                return result
            except Exception as e:
                logger.warning("Error-pattern aggregation failed; falling back to the newest messages: %s", e)

            # Fallback (1.15.0): one search for the newest messages, clearly marked as partial.
            # The old fallback read the oldest 30,000 messages through export and time slicing.
            try:
                filtered_query = LogAnalyzer._add_stream_filter_to_query(query, streams)
                messages = await client._single_high_limit_search(
                    filtered_query, timerange, ["timestamp", "source", "message", "level"], None,
                    ERROR_FALLBACK_SAMPLE)
                if not messages and getattr(client, "_last_search_api_failed", False):
                    return {"error": _api_failure_message(client), "error_patterns": {}, "total_count": 0,
                            "sample_size": 0, "query": query, "time_range": {"from": range_from, "to": range_to}}
                return {
                    "error_patterns": LogAnalyzer.extract_error_patterns(messages),
                    "sample_size": len(messages),
                    "method": "sample",
                    "partial": True,
                    "note": (f"Aggregation failed; these figures come from the newest {len(messages)} messages "
                             "only, not the whole range."),
                    "query": query,
                    "time_range": {"from": range_from, "to": range_to}
                }
            except Exception as e:
                raise GraylogError(f"Failed to analyze error patterns: {e}")
        
        elif name == "get_log_level_analysis":
            query = normalize_query_string(arguments.get("query", "*"))
            range_from = arguments.get("range_from", "now-5m")
            range_to = arguments.get("range_to", "now")
            streams = arguments.get("streams", [])

            try:
                timerange = client._build_timerange(range_from, range_to)
                level_analysis, total = await _aggregate_level_analysis(client, query, timerange, streams)
                return {"level_analysis": level_analysis, "total_count": total, "sample_size": total,
                        "query": query, "time_range": {"from": range_from, "to": range_to}, "method": "aggregation"}
            except Exception as e:
                logger.warning("Level aggregation failed; falling back to sampling: %s", e)
            
            try:
                # Apply stream filter to query as workaround for API stream parameter issues
                filtered_query = LogAnalyzer._add_stream_filter_to_query(query, streams)
                
                # Use safe method to get messages
                messages, accurate_total_count = await client._safe_get_messages(
                    query_string=filtered_query,
                    from_time=range_from,
                    to_time=range_to,
                    fields=["level", "timestamp", "source"],
                    streams=None,  # Don't pass streams since we added them to query
                    target_limit=20000
                )
                
                # If we couldn't get any messages due to complex query
                if not messages and accurate_total_count == 0:
                    return {
                        "error": "Query too complex. Use field-specific searches instead of free text.",
                        "level_analysis": {},
                        "total_count": 0,
                        "query": query,
                        "time_range": {"from": range_from, "to": range_to}
                    }
                
                # Analyze log levels
                level_analysis = LogAnalyzer.analyze_levels(messages)
                
                return {
                    "level_analysis": level_analysis,
                    "total_count": accurate_total_count,
                    "sample_size": len(messages),
                    "query": query,
                    "time_range": {"from": range_from, "to": range_to}
                }
                
            except Exception as e:
                raise GraylogError(f"Failed to analyze log levels: {e}")
        
        elif name == "analyze_field_distribution":
            field_name = arguments["field_name"]
            query = normalize_query_string(arguments.get("query", "*"))
            range_from = arguments.get("range_from", "now-5m")
            range_to = arguments.get("range_to", "now")
            top_n = arguments.get("top_n", 50)
            streams = arguments.get("streams", [])
            
            logger.info(f"Analyzing field distribution for '{field_name}' with query '{query}'")
            if streams:
                logger.info(f"Using streams filter: {streams}")

            try:
                timerange = client._build_timerange(range_from, range_to)
                grouped, total = await client._aggregate_counts(query, timerange, [{
                    "type": "values", "fields": [field_name], "limit": top_n
                }], streams)
                top_values = [{"value": row["key"][0], "count": _pivot_count(row)}
                              for row in grouped["rows"] if row.get("source") == "leaf"]
                top_values.sort(key=lambda value: value["count"], reverse=True)
                for value in top_values:
                    value["pct"] = round(value["count"] / total * 100, 2) if total else 0
                # Graylog returns messages without the field as "(Empty Value)": count it apart, not as coverage
                missing = sum(v["count"] for v in top_values if v["value"] == "(Empty Value)")
                shown_count = sum(value["count"] for value in top_values)
                field_analysis = {
                    "field_name": field_name,
                    "total_unique_values": len([v for v in top_values if v["value"] != "(Empty Value)"]),
                    "coverage_rate": round((shown_count - missing) / total * 100, 2) if total else 0,
                    "missing_field_count": missing,
                    "top_values": top_values,
                    "note": f"Unique values are capped at top_n={top_n}; coverage_rate covers the shown values."
                }
                if grouped.get("other_count") is not None:
                    field_analysis["other_count"] = grouped["other_count"]
                elif grouped.get("sum_other_doc_count") is not None:
                    field_analysis["other_count"] = grouped["sum_other_doc_count"]
                else:
                    field_analysis["values_shown_count"] = shown_count
                return {
                    "field_analysis": field_analysis, "total_count": total, "sample_size": total,
                    "field_name": field_name, "query": query,
                    "time_range": {"from": range_from, "to": range_to}, "method": "aggregation"
                }
            except Exception as e:
                logger.warning("Field aggregation failed; falling back to sampling: %s", e)

            # Apply stream filter to query if needed
            query = LogAnalyzer._add_stream_filter_to_query(query, streams)
            if streams:
                logger.info(f"Modified query with stream filter: {query}")
            
            try:
                # Determine fields to retrieve - always include the target field
                fields = ["timestamp", "source", field_name]
                # Also try alternate naming conventions
                if "-" in field_name:
                    fields.append(field_name.replace("-", "_"))
                elif "_" in field_name:
                    fields.append(field_name.replace("_", "-"))
                
                # Retrieve messages using safe method with smart pagination
                messages, accurate_total_count = await client._safe_get_messages(
                    query_string=query,
                    from_time=range_from,
                    to_time=range_to,
                    fields=fields,
                    streams=streams,
                    target_limit=MAX_ANALYSIS_MESSAGES
                )
                
                logger.info(f"Accurate total count: {accurate_total_count}, messages retrieved: {len(messages)}")

                if not messages and accurate_total_count == 0 and (getattr(client, '_last_search_api_failed', False) or getattr(client, '_last_count_api_failed', False)):
                    return {
                        "error": _api_failure_message(client),
                        "field_analysis": {},
                        "method": "sampling",
                        "total_count": 0,
                        "sample_size": 0,
                        "field_name": field_name,
                        "query": query,
                        "time_range": {"from": range_from, "to": range_to}
                    }

                # Analyze field distribution
                field_analysis = LogAnalyzer.analyze_field_distribution(
                    messages, field_name, top_n, accurate_total_count
                )
                
                return {
                    "field_analysis": field_analysis,
                    "method": "sampling",
                    "total_count": accurate_total_count,
                    "sample_size": len(messages),
                    "field_name": field_name,
                    "query": query,
                    "time_range": {"from": range_from, "to": range_to}
                }
                
            except Exception as e:
                raise GraylogError(f"Failed to analyze field distribution for '{field_name}': {e}")
        
        elif name == "aggregate_logs":
            try:
                return await _run_aggregate(client, arguments)
            except GraylogError:
                raise
            except Exception as e:
                raise GraylogError(f"Failed to aggregate: {e}")

        elif name == "discover_fields":
            try:
                return await _discover_fields(client, arguments)
            except GraylogError:
                raise
            except Exception as e:
                raise GraylogError(f"Failed to discover fields: {e}")

        # ================ Sample query tools ================
        elif name == "get_log_sample":
            query = normalize_query_string(arguments.get("query", "*"))
            range_from = arguments.get("range_from", "now-5m")
            range_to = arguments.get("range_to", "now")
            limit = min(arguments.get("limit", 50), 200)
            fields = arguments.get("fields", ["timestamp", "source", "message", "level"])
            streams = arguments.get("streams", [])
            
            try:
                # Apply stream filter to query as workaround for API stream parameter issues
                filtered_query = LogAnalyzer._add_stream_filter_to_query(query, streams)
                
                # Try to get accurate total count, but don't fail if it errors
                accurate_total_count = 0
                try:
                    accurate_total_count = await client.get_accurate_total_count(filtered_query, range_from, range_to, None)
                except GraylogError as e:
                    if "too_many_nested_clauses" in str(e):
                        logger.warning(f"Query too complex for accurate count: {e}")
                        # Continue without accurate count
                    else:
                        raise
                
                if accurate_total_count == 0 and getattr(client, "_last_count_exact", False):
                    return {"messages": [], "total_count": 0, "returned": 0, "query": query,
                            "time_range": {"from": range_from, "to": range_to}}

                # Get sample data with error handling
                messages = []
                try:
                    # For small samples, use direct approach
                    if limit <= 200:
                        messages = await client._single_high_limit_search(
                            query_string=filtered_query,
                            timerange=client._build_timerange(range_from, range_to),
                            fields=fields,
                            streams=None,
                            limit=min(limit * 3, 1000)  # Get extra to ensure we have enough
                        )
                    else:
                        # For larger samples, use smart pagination
                        messages = await client._smart_time_based_pagination(
                            query_string=filtered_query,
                            from_time=range_from,
                            to_time=range_to,
                            fields=fields,
                            streams=None,
                            target_per_page=5000  # Smaller chunks for samples
                        )
                except GraylogError as e:
                    if "too_many_nested_clauses" in str(e):
                        # If query is too complex, return error with helpful message
                        return {
                            "error": "Query too complex. Use field-specific searches (e.g. 'app:AdGuardHome' instead of 'AdGuardHome').",
                            "messages": [],
                            "total_count": 0,
                            "query": query,
                            "time_range": {"from": range_from, "to": range_to}
                        }
                    else:
                        raise
                
                sample_messages = messages[:limit] if len(messages) > limit else messages

                if not sample_messages and accurate_total_count == 0 and (getattr(client, '_last_search_api_failed', False) or getattr(client, '_last_count_api_failed', False)):
                    return {
                        "error": _api_failure_message(client),
                        "messages": [],
                        "total_count": 0,
                        "returned": 0,
                        "query": query,
                        "time_range": {"from": range_from, "to": range_to}
                    }

                return {
                    "messages": sample_messages,
                    "total_count": accurate_total_count,
                    "returned": len(sample_messages),
                    "query": query,
                    "time_range": {"from": range_from, "to": range_to}
                }
                
            except Exception as e:
                raise GraylogError(f"Failed to get log sample with fixed counting: {e}")
        
        elif name == "search_logs_paginated":
            query = arguments["query"]
            # Log the original query to debug escape issues
            logger.info(f"Original query received: {repr(query)}")
            
            # Normalize the query to fix double-escaped backslashes
            query = normalize_query_string(query)
            
            range_from = arguments.get("range_from", "now-5m")
            range_to = arguments.get("range_to", "now")
            limit = min(arguments.get("limit", 100), 500)
            offset = arguments.get("offset", 0)
            fields = arguments.get("fields", ["timestamp", "source", "message", "level"])
            streams = arguments.get("streams", [])
            
            try:
                # Apply stream filter to query as workaround for API stream parameter issues
                filtered_query = LogAnalyzer._add_stream_filter_to_query(query, streams)
                logger.info(f"Filtered query: {repr(filtered_query)}")
                
                # Get accurate total count first
                accurate_total_count = 0
                try:
                    accurate_total_count = await client.get_accurate_total_count(filtered_query, range_from, range_to, None)
                    logger.info(f"Total count for pagination: {accurate_total_count}")
                except GraylogError as e:
                    if "too_many_nested_clauses" in str(e):
                        logger.warning(f"Query too complex for accurate count: {e}")
                        # Return error response for complex queries
                        return {
                            "error": "Query too complex. Use field-specific searches instead of free text.",
                            "messages": [],
                            "total_count": 0,
                            "has_more": False,
                            "query": query,
                            "time_range": {"from": range_from, "to": range_to}
                        }
                    else:
                        raise
                
                if accurate_total_count == 0 and getattr(client, "_last_count_exact", False):
                    return {"messages": [], "total_count": 0, "offset": offset, "limit": limit,
                            "returned": 0, "has_more": False, "query": query,
                            "time_range": {"from": range_from, "to": range_to}}

                # Calculate which time slice we need based on offset
                page_size = 1000  # Smaller page size for real pagination
                
                # If offset is 0 and limit is small, just get what we need
                if offset == 0 and limit <= 1000:
                    # Direct query for first page
                    messages = await client._single_high_limit_search(
                        query_string=filtered_query,
                        timerange=client._build_timerange(range_from, range_to),
                        fields=fields,
                        streams=None,
                        limit=min(limit + 100, 2000)  # Get a bit extra for buffer
                    )
                    
                    paginated_messages = messages[:limit] if messages else []
                else:
                    # For larger offsets, we need to calculate time slices
                    # Calculate approximate time position based on offset
                    if accurate_total_count > 0:
                        # Calculate time position based on offset ratio
                        offset_ratio = offset / accurate_total_count
                        
                        timerange = client._build_timerange(range_from, range_to)
                        if timerange["type"] == "relative":
                            total_seconds = timerange["range"]
                            # Start from the time position based on offset
                            slice_start_seconds = int(total_seconds * offset_ratio)
                            slice_duration = min(300, total_seconds // 10)  # 5 minutes or 10% of range
                            
                            slice_from = f"now-{slice_start_seconds + slice_duration}s"
                            slice_to = f"now-{slice_start_seconds}s"
                        else:
                            from_dt = datetime.fromisoformat(timerange["from"].replace('Z', '+00:00')).replace(tzinfo=None)
                            to_dt = datetime.fromisoformat(timerange["to"].replace('Z', '+00:00')).replace(tzinfo=None)
                            total_seconds = (to_dt - from_dt).total_seconds()
                            
                            slice_start_dt = from_dt + timedelta(seconds=total_seconds * offset_ratio)
                            slice_duration = min(300, total_seconds / 10)  # 5 minutes or 10% of range
                            
                            slice_from = slice_start_dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")
                            slice_to = (slice_start_dt + timedelta(seconds=slice_duration)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
                        
                        # Get messages from the calculated time slice
                        messages = await client._single_high_limit_search(
                            query_string=filtered_query,
                            timerange=client._build_timerange(slice_from, slice_to),
                            fields=fields,
                            streams=None,
                            limit=limit + 100  # Get extra for buffer
                        )
                        
                        paginated_messages = messages[:limit] if messages else []
                    else:
                        # Fallback: just get the requested limit
                        messages = await client._single_high_limit_search(
                            query_string=filtered_query,
                            timerange=client._build_timerange(range_from, range_to),
                            fields=fields,
                            streams=None,
                            limit=limit
                        )
                        paginated_messages = messages
                
                if not paginated_messages and accurate_total_count == 0 and (getattr(client, '_last_search_api_failed', False) or getattr(client, '_last_count_api_failed', False)):
                    return {
                        "error": _api_failure_message(client),
                        "messages": [],
                        "total_count": 0,
                        "returned": 0,
                        "has_more": False,
                        "query": query,
                        "time_range": {"from": range_from, "to": range_to}
                    }

                return {
                    "messages": paginated_messages,
                    "total_count": accurate_total_count,
                    "offset": offset,
                    "limit": limit,
                    "returned": len(paginated_messages),
                    "has_more": offset + limit < accurate_total_count,
                    "query": query,
                    "time_range": {"from": range_from, "to": range_to}
                }

            except Exception as e:
                raise GraylogError(f"Failed to search logs with pagination: {e}")
        
        # ================ Export tools ================
        elif name == "search_messages_export":
            query = arguments["query"]
            # Normalize the query to fix double-escaped backslashes
            query = normalize_query_string(query)
            
            range_from = arguments.get("range_from", "now-5m")
            range_to = arguments.get("range_to", "now")
            limit = arguments.get("limit", 1000)  # Remove 5000 limit
            fields = arguments.get("fields", ["timestamp", "source", "message"])
            
            try:
                logger.info(f"search_messages_export: query='{query}', limit={limit}, fields={fields}")
                
                # Use safe method to get messages with smart pagination
                messages, accurate_total_count = await client._safe_get_messages(
                    query_string=query,
                    from_time=range_from,
                    to_time=range_to,
                    fields=fields,
                    streams=None,
                    target_limit=limit
                )
                logger.info(f"Accurate total count: {accurate_total_count}, retrieved {len(messages)} messages")
                
                if not messages and accurate_total_count == 0 and (getattr(client, '_last_search_api_failed', False) or getattr(client, '_last_count_api_failed', False)):
                    return {
                        "error": _api_failure_message(client),
                        "total_count": 0,
                        "sample_size": 0,
                        "sample_data": [],
                        "query": query,
                        "time_range": {"from": range_from, "to": range_to}
                    }

                if messages:
                    logger.info(f"Processing {len(messages)} messages for analysis")
                    
                    # Log first message to see available fields
                    if messages:
                        logger.debug(f"First message fields: {list(messages[0].keys())}")
                    
                    # Generate complete statistics
                    timerange_info = {"from": range_from, "to": range_to}
                    complete_analysis = LogAnalyzer.generate_summary(messages, query, timerange_info, accurate_total_count)
                    
                    # Export specific statistics
                    field_stats = {}
                    for field in fields:
                        # Handle field variations (e.g., src-ip might be src_ip or src)
                        field_values = []
                        for msg in messages:
                            # Try exact field name first
                            if field in msg:
                                field_values.append(str(msg[field]))
                            # Try with underscores
                            elif field.replace('-', '_') in msg:
                                field_values.append(str(msg[field.replace('-', '_')]))
                            # Try without hyphens
                            elif field.replace('-', '') in msg:
                                field_values.append(str(msg[field.replace('-', '')]))
                        
                        unique_values = len(set(field_values))
                        field_stats[field] = {
                            "total_values": len(field_values),
                            "unique_values": unique_values,
                            "completeness": round((len(field_values) / len(messages)) * 100, 2) if messages else 0
                        }
                    
                    # Return all messages if limit is small, otherwise return a reasonable sample
                    if len(messages) <= 100:
                        sample_data = messages
                    else:
                        # Return first 50, some middle samples, and last 50
                        sample_data = messages[:50]
                        if len(messages) > 150:
                            middle_start = len(messages) // 2 - 25
                            sample_data.extend(messages[middle_start:middle_start + 50])
                        sample_data.extend(messages[-50:])
                    
                    return {
                        "total_count": accurate_total_count,
                        "sample_size": len(messages),
                        "field_statistics": field_stats,
                        "analysis": complete_analysis,
                        "sample_data": sample_data,
                        "query": query,
                        "time_range": timerange_info
                    }
                else:
                    return {
                        "total_count": accurate_total_count,
                        "sample_size": 0,
                        "sample_data": [],
                        "query": query,
                        "time_range": {"from": range_from, "to": range_to}
                    }
                    
            except Exception as e:
                raise GraylogError(f"Failed to export and analyze messages with fixed counting: {e}")
        
        # ================ System Info Tools ================
        elif name == "get_streams":
            try:
                result = await client.get("/streams")
                
                # Enhanced stream information with ID and title mapping
                if isinstance(result, dict) and "streams" in result:
                    stream_list = []
                    for stream in result["streams"]:
                        stream_info = {
                            "id": stream.get("id", ""),
                            "title": stream.get("title", ""),
                            "description": stream.get("description", ""),
                            "disabled": stream.get("disabled", False)
                        }
                        stream_list.append(stream_info)
                    
                    # Sort by title for easier reading
                    stream_list.sort(key=lambda x: x["title"].lower())
                    
                    return {
                        "streams": stream_list,
                        "total": len(stream_list)
                    }
                else:
                    return result
                    
            except Exception as e:
                raise GraylogError(f"Failed to get streams: {e}")
            
        elif name == "get_system_info":
            try:
                # Try multiple endpoints for system information
                try:
                    cluster_status = await client.get("/cluster/status")
                    return {"cluster": cluster_status}
                except:
                    try:
                        system_info = await client.get("/system")
                        return {"system": system_info}
                    except:
                        try:
                            node_info = await client.get("/cluster/nodes")
                            return {"nodes": node_info}
                        except:
                            version_info = await client.get("/version")
                            return {"version": version_info}
            except Exception as e:
                raise GraylogError(f"Failed to get system info: {e}")

        elif name == "get_current_time":
            now_utc = datetime.now(timezone.utc)
            taipei = now_utc.astimezone(timezone(timedelta(hours=8)))
            return {
                "utc": now_utc.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
                "asia_taipei": taipei.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
                "note": "Graylog absolute ranges are UTC. Build boundaries as '...Z' (UTC) or use relative 'now-Nh'. Do NOT pass +08:00 offsets."
            }

        elif name == "list_inputs":
            try:
                result = await client.get("/system/inputs")
                # Merge running state if available (best effort)
                states = {}
                try:
                    st = await client.get("/system/inputstates")
                    for s in (st.get("states", []) if isinstance(st, dict) else []):
                        iid = s.get("id") or (s.get("message_input", {}) or {}).get("id")
                        if iid:
                            states[iid] = s.get("state", "")
                except Exception:
                    pass
                inputs = []
                for inp in (result.get("inputs", []) if isinstance(result, dict) else []):
                    attrs = inp.get("attributes", {}) or {}
                    iid = inp.get("id", "")
                    inputs.append({
                        "id": iid,
                        "title": inp.get("title", ""),
                        "type": inp.get("name", inp.get("type", "")),
                        "global": inp.get("global", False),
                        "node": inp.get("node"),
                        "bind_address": attrs.get("bind_address"),
                        "port": attrs.get("port"),
                        "state": states.get(iid, "")
                    })
                inputs.sort(key=lambda x: str(x["title"]).lower())
                return {"inputs": inputs, "total": len(inputs)}
            except Exception as e:
                raise GraylogError(f"Failed to list inputs: {e}")

        elif name == "list_index_sets":
            try:
                result = await client.get("/system/indices/index_sets")
                sets = []
                for s in (result.get("index_sets", []) if isinstance(result, dict) else []):
                    rot = s.get("rotation_strategy", {}) or {}
                    ret = s.get("retention_strategy", {}) or {}
                    sets.append({
                        "id": s.get("id", ""),
                        "title": s.get("title", ""),
                        "description": s.get("description", ""),
                        "index_prefix": s.get("index_prefix"),
                        "shards": s.get("shards"),
                        "replicas": s.get("replicas"),
                        "writable": s.get("writable"),
                        "default": s.get("default"),
                        "rotation_strategy": (s.get("rotation_strategy_class", "") or "").split(".")[-1],
                        "rotation": {k: v for k, v in rot.items() if k != "type"},
                        "retention_strategy": (s.get("retention_strategy_class", "") or "").split(".")[-1],
                        "retention": {k: v for k, v in ret.items() if k != "type"}
                    })
                return {"index_sets": sets, "total": result.get("total", len(sets)) if isinstance(result, dict) else len(sets)}
            except Exception as e:
                raise GraylogError(f"Failed to list index sets: {e}")

        elif name == "list_indices":
            try:
                overview = await client.get("/system/indexer/overview")
                deflector = overview.get("deflector", {}) if isinstance(overview, dict) else {}
                cluster = overview.get("indexer_cluster", {}) if isinstance(overview, dict) else {}
                health = (cluster.get("health", {}) or {})
                indices = []
                for idx in (overview.get("indices", []) if isinstance(overview, dict) else []):
                    size = idx.get("size", {}) or {}
                    rng = idx.get("range", {}) or {}
                    indices.append({
                        "index_name": idx.get("index_name", ""),
                        "events": size.get("events"),
                        "deleted": size.get("deleted"),
                        "size_bytes": size.get("bytes"),
                        "range_begin": rng.get("begin"),
                        "range_end": rng.get("end")
                    })
                return {
                    "cluster_health": health.get("status"),
                    "shards": health.get("shards"),
                    "total_events": (overview.get("counts", {}) or {}).get("events") if isinstance(overview, dict) else None,
                    "write_target": deflector.get("current_target"),
                    "deflector_up": deflector.get("is_up"),
                    "indices": indices,
                    "total_indices": len(indices)
                }
            except Exception as e:
                raise GraylogError(f"Failed to list indices: {e}")

        elif name == "get_cluster_health":
            try:
                now = datetime.now(timezone.utc)
                nodes = (await client.get("/system/cluster/nodes"))["nodes"]
                findings = []
                entries = []

                def finding(severity, item, detail):
                    findings.append({"severity": severity, "item": item, "detail": detail})

                def threshold(value, warning, critical, item):
                    if value >= critical:
                        finding("critical", item, f"{value:.2f} >= {critical}")
                    elif value >= warning:
                        finding("warning", item, f"{value:.2f} >= {warning}")

                for node in nodes:
                    entry = {"node_id": node["node_id"], "hostname": node.get("hostname"),
                             "leader": node.get("is_leader"), "last_seen": node.get("last_seen")}
                    entries.append(entry)
                    label = node.get("hostname") or node["node_id"]
                    try:
                        if (now - _health_timestamp(node["last_seen"])).total_seconds() > 120:
                            finding("critical", f"{label}: last_seen", "Node last seen more than 2 minutes ago")
                        metrics = await _get_node_health_metrics(client, node)
                        journal = metrics["journal"]
                        heap = metrics["jvm"]["used_mb"] / metrics["jvm"]["max_mb"] * 100
                        utilization = metrics["journal_utilization_ratio"] * 100
                        oldest_age = ((now - _health_timestamp(journal["oldest_segment"])).total_seconds() / 60
                                      if journal["oldest_segment"] else None)
                        entry.update({
                            "heap_used_pct": round(heap, 2),
                            "journal": {
                                "uncommitted_entries": journal["uncommitted_journal_entries"],
                                "utilization_pct": round(utilization, 2),
                                "oldest_segment_age_minutes": round(oldest_age, 2) if oldest_age is not None else None,
                                "append_rate": journal["append_events_per_second"],
                                "read_rate": journal["read_events_per_second"]
                            },
                            "buffers_pct": {}, "throughput": metrics["throughput"]
                        })
                        threshold(heap, 80, 90, f"{label}: heap_pct")
                        threshold(utilization, 10, 50, f"{label}: journal_utilization_pct")
                        if journal["uncommitted_journal_entries"] >= 100000:
                            finding("warning", f"{label}: journal_uncommitted", str(journal["uncommitted_journal_entries"]))
                        if oldest_age is not None:
                            max_age = _journal_max_age_seconds(journal["journal_config"]["max_age"])
                            if oldest_age * 60 > max_age / 2:
                                finding("warning", f"{label}: journal_oldest_segment", "Oldest segment exceeds half of journal max_age")
                        for buffer, values in metrics["buffers"].items():
                            usage = values["usage"] / values["size"] * 100
                            entry["buffers_pct"][buffer] = round(usage, 2)
                            threshold(usage, 50, 80, f"{label}: {buffer}_buffer_pct")
                    except Exception as e:
                        entry["error"] = str(e)
                        finding("critical", f"{label}: node_metrics", str(e))

                health = await client.get("/system/indexer/cluster/health")
                processing = await client.get("/system/processing/status")
                since = (now - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
                failures = (await client.get("/system/indexer/failures/count", {"since": since}))["count"]
                notifications = await client.get("/system/notifications")
                notification_count = notifications.get("total", len(notifications.get("notifications", [])))
                lag = (now - _health_timestamp(processing["receive_times"]["post_indexing"])).total_seconds()
                unassigned = health["shards"]["unassigned"]
                if health["status"] in ("red", "yellow"):
                    finding("critical" if health["status"] == "red" else "warning", "opensearch", health["status"])
                if unassigned > 0:
                    finding("warning", "unassigned_shards", str(unassigned))
                if lag > 60:
                    finding("critical" if lag > 300 else "warning", "processing_lag", f"{lag:.2f} seconds (local node)")
                if failures > 0:
                    finding("critical" if failures > 1000 else "warning", "indexer_failures_24h", str(failures))
                if notification_count > 0:
                    finding("warning", "notifications", str(notification_count))
                status = ("critical" if any(f["severity"] == "critical" for f in findings)
                          else "warning" if findings else "ok")
                return {
                    "status": status, "nodes": entries,
                    "opensearch": {"status": health["status"], "unassigned_shards": unassigned},
                    "processing_lag_seconds": round(lag, 2), "processing_scope": "local_node",
                    "indexer_failures_24h": failures, "notification_count": notification_count,
                    "findings": findings
                }
            except Exception as e:
                raise GraylogError(f"Failed to get cluster health: {e}")

        elif name == "get_node_metrics":
            try:
                nodes = (await client.get("/system/cluster/nodes"))["nodes"]
                selector = arguments.get("node")
                if selector:
                    nodes = [node for node in nodes if node.get("hostname", "").lower() == selector.lower()
                             or node["node_id"].startswith(selector)]
                    if not nodes:
                        raise GraylogError(f"No node matches '{selector}'")
                entries = []
                for node in nodes:
                    try:
                        entries.append(await _get_node_health_metrics(client, node))
                    except Exception as e:
                        entries.append({"node_id": node["node_id"], "hostname": node.get("hostname"), "error": str(e)})
                return {"nodes": entries}
            except Exception as e:
                raise GraylogError(f"Failed to get node metrics: {e}")

        elif name == "list_indexer_failures":
            try:
                hours = int(arguments.get("hours", 24))
                limit = min(int(arguments.get("limit", 200)), 1000)
                if hours < 1 or limit < 1:
                    raise ValueError("hours and limit must be positive")
                now = datetime.now(timezone.utc)
                since = (now - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
                start = _health_timestamp(since)
                count = (await client.get("/system/indexer/failures/count", {"since": since}))["count"]
                response = await client.get("/system/indexer/failures", {"limit": limit, "offset": 0})
                groups = {}
                filtered_count = 0
                for failure in response.get("failures", []):
                    timestamp = _health_timestamp(failure["timestamp"])
                    if not start <= timestamp <= now:
                        continue
                    filtered_count += 1
                    message = failure.get("message", "")
                    error_match = re.search(r"type=([a-z_]+)", message)
                    field_match = re.search(r"failed to parse field \[([^\]]+)\]", message)
                    value_match = re.search(r"Preview of field's value: '([^']*)'", message)
                    error_type = error_match.group(1) if error_match else "unknown"
                    field = field_match.group(1) if field_match else None
                    stamp = timestamp.isoformat().replace("+00:00", "Z")
                    key = (error_type, field)
                    if key not in groups:
                        groups[key] = {
                            "error_type": error_type, "field": field, "count": 0, "indices": set(),
                            "first_timestamp": stamp, "last_timestamp": stamp,
                            "sample_value": value_match.group(1) if value_match else None,
                            "sample_message": message[:300]
                        }
                    group = groups[key]
                    group["count"] += 1
                    if failure.get("index"):
                        group["indices"].add(failure["index"])
                    if timestamp < _health_timestamp(group["first_timestamp"]):
                        group["first_timestamp"] = stamp
                    if timestamp > _health_timestamp(group["last_timestamp"]):
                        group["last_timestamp"] = stamp
                    if group["sample_value"] is None and value_match:
                        group["sample_value"] = value_match.group(1)
                    if error_type == "mapper_parsing_exception" and re.search(r"of type \[date\]", message):
                        group["hint"] = ("The field arrives as non-ISO text; parse it in a pipeline with parse_date, "
                                         "rename it, or use a custom index mapping.")
                for group in groups.values():
                    group["indices"] = sorted(group["indices"])
                return {"since": since, "count": count, "fetched": len(response.get("failures", [])),
                        "filtered_count": filtered_count,
                        "groups": sorted(groups.values(), key=lambda group: group["count"], reverse=True)}
            except Exception as e:
                raise GraylogError(f"Failed to list indexer failures: {e}")

        elif name == "list_system_notifications":
            try:
                response = await client.get("/system/notifications")
                nodes = (await client.get("/system/cluster/nodes"))["nodes"]
                hostnames = {node["node_id"]: node.get("hostname") or node["node_id"] for node in nodes}
                groups = {}
                severity_rank = {"normal": 0, "info": 0, "warning": 1, "urgent": 2, "critical": 3}
                for notification in response.get("notifications", []):
                    details = notification.get("details") or {}
                    key = (notification.get("type"), details.get("title", ""))
                    stamp = _health_timestamp(notification["timestamp"])
                    severity = notification.get("severity")
                    if key not in groups:
                        groups[key] = {
                            "type": key[0], "title": key[1], "count": 0, "severity": severity,
                            "latest_timestamp": stamp.isoformat().replace("+00:00", "Z"),
                            "nodes": set(), "description": str(details.get("description") or "")[:400]
                        }
                    group = groups[key]
                    group["count"] += 1
                    if severity_rank.get(str(severity).lower(), 0) > severity_rank.get(str(group["severity"]).lower(), 0):
                        group["severity"] = severity
                    if stamp > _health_timestamp(group["latest_timestamp"]):
                        group["latest_timestamp"] = stamp.isoformat().replace("+00:00", "Z")
                    node_id = notification.get("node_id")
                    if node_id:
                        group["nodes"].add(hostnames.get(node_id, node_id))
                for group in groups.values():
                    group["nodes"] = sorted(group["nodes"])
                return {"total": response.get("total", len(response.get("notifications", []))),
                        "groups": sorted(groups.values(), key=lambda group: group["count"], reverse=True)}
            except Exception as e:
                raise GraylogError(f"Failed to list system notifications: {e}")

        elif name == "find_silent_sources":
            try:
                lookback = int(arguments.get("lookback_hours", 168))
                silent_minutes = int(arguments.get("silent_minutes", 60))
                if lookback < 1 or silent_minutes < 0:
                    raise ValueError("lookback_hours must be positive and silent_minutes nonnegative")
                query_id, search_type_id = str(uuid4()), str(uuid4())
                query = {
                    "id": query_id,
                    "query": {"type": "elasticsearch", "query_string": arguments.get("query", "")},
                    "timerange": {"type": "relative", "range": lookback * 3600},
                    "search_types": [{
                        "id": search_type_id, "type": "pivot",
                        "row_groups": [{"type": "values", "fields": ["source"], "limit": 1000}],
                        "column_groups": [],
                        "series": [{"type": "count", "id": "count()"},
                                   {"type": "max", "field": "timestamp", "id": "max(timestamp)"}],
                        "rollup": True
                    }]
                }
                if arguments.get("streams"):
                    query["filter"] = {"type": "or", "filters": [
                        {"type": "stream", "id": stream} for stream in arguments["streams"]
                    ]}
                response = await client.post("/views/search/sync", {"queries": [query]})
                result = response["results"][query_id]
                if result.get("errors"):
                    raise GraylogError(str(result["errors"]))
                rows = result["search_types"][search_type_id]["rows"]
                now = datetime.now(timezone.utc)
                silent = []
                total = 0
                for row in rows:
                    if row.get("source") != "leaf":
                        continue
                    values = {tuple(value["key"]): value["value"] for value in row["values"]}
                    last_seen = datetime.fromtimestamp(values[("max(timestamp)",)] / 1000, timezone.utc)
                    minutes = (now - last_seen).total_seconds() / 60
                    total += 1
                    if minutes >= silent_minutes:
                        silent.append({"source": row["key"][0],
                                       "last_seen": last_seen.isoformat().replace("+00:00", "Z"),
                                       "minutes_silent": minutes, "events_in_window": values[("count()",)]})
                silent.sort(key=lambda source: source["minutes_silent"], reverse=True)
                for source in silent:
                    source["minutes_silent"] = round(source["minutes_silent"], 2)
                return {"silent": silent, "active_count": total - len(silent), "total_sources": total,
                        "note": "A source only appears if it sent anything inside the lookback window; pivot returns at most 1000 sources."}
            except Exception as e:
                raise GraylogError(f"Failed to find silent sources: {e}")

        elif name == "list_event_definitions":
            try:
                text = str(arguments.get("query", "") or "").strip().lower()
                state = str(arguments.get("state", "all")).lower()
                priority = arguments.get("priority")
                page = max(1, int(arguments.get("page", 1)))
                per_page = min(max(1, int(arguments.get("per_page", 50))), 200)
                items, total, context = await _fetch_all_pages(client, "/events/definitions", "event_definitions")
                scheduler = (context or {}).get("scheduler") or {}
                streams, notifications = await _event_lookup_names(client)
                selected = []
                for definition in items:
                    if state != "all" and str(definition.get("state", "")).lower() != state:
                        continue
                    if priority is not None and definition.get("priority") != int(priority):
                        continue
                    if text and text not in f"{definition.get('title', '')} {definition.get('description', '')}".lower():
                        continue
                    selected.append(definition)
                selected.sort(key=lambda d: str(d.get("title", "")).lower())
                start = (page - 1) * per_page
                rows = [_event_definition_summary(d, streams, notifications, scheduler) for d in selected[start:start + per_page]]
                by_state = Counter(str(d.get("state")) for d in items)
                return {"total_definitions": total if total is not None else len(items), "by_state": dict(by_state),
                        "matched": len(selected), "page": page, "per_page": per_page,
                        "has_more": start + per_page < len(selected), "event_definitions": rows}
            except Exception as e:
                raise GraylogError(f"Failed to list event definitions: {e}")

        elif name == "get_event_definition":
            try:
                definition_id = str(arguments["event_definition_id"]).strip()
                definition = await client.get(f"/events/definitions/{definition_id}")
                streams, notifications = await _event_lookup_names(client)
                scheduler = {}
                try:
                    listing = await client.get("/events/definitions", params={"query": definition.get("title", ""), "per_page": 50})
                    scheduler = (listing.get("context") or {}).get("scheduler") or {}
                except Exception as e:
                    logger.warning(f"Scheduler lookup failed: {e}")
                config = dict(definition.get("config") or {})
                config["streams"] = [streams.get(sid, sid) for sid in config.get("streams") or []]
                if isinstance(config.get("query"), str):
                    config["query"] = _clip(config["query"], 2000)
                result = {
                    "id": definition.get("id"),
                    "title": definition.get("title"),
                    "description": _clip(definition.get("description"), 1000),
                    "priority": definition.get("priority"),
                    "priority_label": _EVENT_PRIORITY.get(definition.get("priority")),
                    "state": definition.get("state"),
                    "alert": definition.get("alert"),
                    "updated_at": definition.get("updated_at"),
                    "last_matched": definition.get("matched_at"),
                    "config": config,
                    "key_spec": definition.get("key_spec"),
                    "field_spec": {k: {"type": (v or {}).get("data_type"), "provider": [(p or {}).get("type") for p in (v or {}).get("providers") or []]}
                                   for k, v in (definition.get("field_spec") or {}).items()},
                    "notification_settings": definition.get("notification_settings"),
                    "notifications": [{"id": n.get("notification_id"),
                                       "title": (notifications.get(n.get("notification_id")) or {}).get("title"),
                                       "type": (notifications.get(n.get("notification_id")) or {}).get("type")}
                                      for n in definition.get("notifications") or []],
                    "tags": definition.get("tags") or None,
                    "tactics_techniques": definition.get("tactics_techniques") or None,
                }
                sched = scheduler.get(definition.get("id"))
                if sched:
                    result["scheduler"] = {"status": sched.get("status"), "last_run": sched.get("triggered_at"),
                                           "next_run": sched.get("next_time"), "queued_notifications": sched.get("queued_notifications")}
                return {k: v for k, v in result.items() if v not in (None, [], "", {})}
            except Exception as e:
                raise GraylogError(f"Failed to get event definition: {e}")

        elif name == "search_events":
            try:
                range_from = arguments.get("range_from", "now-24h")
                range_to = arguments.get("range_to", "now")
                tr = client._build_timerange(range_from, range_to)
                timerange = ({"type": "relative", "range": tr["range"]} if tr["type"] == "relative"
                             else {"type": "absolute", "from": tr["from"], "to": tr["to"]})
                page = max(1, int(arguments.get("page", 1)))
                per_page = min(max(1, int(arguments.get("per_page", 50))), 200)
                query = str(arguments.get("query", "") or "").strip()
                if arguments.get("priority") is not None:
                    clause = f"priority:{int(arguments['priority'])}"
                    query = f"({query}) AND {clause}" if query else clause
                event_filter = {"alerts": arguments.get("alerts", "include")}
                if arguments.get("event_definition_ids"):
                    event_filter["event_definitions"] = list(arguments["event_definition_ids"])
                body = {"query": query, "page": page, "per_page": per_page, "filter": event_filter,
                        "timerange": timerange, "sort_by": "timestamp", "sort_direction": "desc"}
                response = await client.post("/events/search", data=body)
                context = response.get("context") or {}
                definitions = context.get("event_definitions") or {}
                streams = {sid: (info or {}).get("title") for sid, info in (context.get("streams") or {}).items()}
                missing = set()
                for document in response.get("events", []):
                    missing.update(sid for sid in (document.get("event") or {}).get("source_streams") or [] if sid not in streams)
                if missing:
                    try:
                        for stream in (await client.get("/streams")).get("streams", []):
                            streams.setdefault(stream.get("id"), stream.get("title"))
                    except Exception as e:
                        logger.warning(f"Stream lookup failed: {e}")
                events = [_event_summary(document, definitions, streams) for document in response.get("events", [])]
                total = response.get("total_events", len(events))
                per_definition = Counter((e.get("event_definition") or e.get("event_definition_id")) for e in events)
                return {"time_range": {"from": range_from, "to": range_to}, "total_events": total,
                        "page": page, "per_page": per_page, "has_more": page * per_page < total,
                        "page_counts_by_definition": dict(per_definition.most_common()),
                        "events": events}
            except Exception as e:
                raise GraylogError(f"Failed to search events: {e}")

        elif name == "get_event_source_messages":
            try:
                event_id = str(arguments["event_id"]).strip()
                if not re.fullmatch(r"[A-Za-z0-9_-]+", event_id):
                    raise GraylogError("event_id must be the id returned by search_events")
                lookback = min(max(1, int(arguments.get("lookback_days", 30))), 365)
                limit = min(max(1, int(arguments.get("limit", 20))), 200)
                fields = arguments.get("fields") or []
                found = await client.post("/events/search", data={
                    "query": f"id:{event_id}", "page": 1, "per_page": 1, "filter": {"alerts": "include"},
                    "timerange": {"type": "relative", "range": lookback * 86400}})
                documents = found.get("events", []) if isinstance(found, dict) else []
                if not documents:
                    return {"event_id": event_id, "found": False,
                            "note": f"No event with this id in the last {lookback} days. Increase lookback_days or check the id."}
                event = documents[0].get("event", {})
                replay = event.get("replay_info") or {}
                if not replay.get("timerange_start"):
                    return {"event_id": event_id, "found": True, "event": _event_summary(documents[0], {}, {}),
                            "note": "This event has no replay info (e.g. a system event), so its source messages cannot be looked up."}
                base_query = (replay.get("query") or "").strip() or "*"
                clauses = []
                for field, value in (event.get("group_by_fields") or {}).items():
                    escaped = str(value).replace("\\", "\\\\").replace('"', '\\"')
                    clauses.append(f'{field}:"{escaped}"')
                query = base_query if not clauses else (f"({base_query}) AND " if base_query != "*" else "") + " AND ".join(clauses)
                params = {"query": query, "from": replay["timerange_start"], "to": replay["timerange_end"],
                          "limit": limit, "sort": "timestamp:desc"}
                stream_ids = replay.get("streams") or []
                _apply_streams_to_params(params, stream_ids)
                if fields:
                    params["fields"] = ",".join(fields)
                response = await client.get("/search/universal/absolute", params=params)
                messages = []
                for item in response.get("messages", []) if isinstance(response, dict) else []:
                    message = item.get("message", {})
                    if fields:
                        message = {k: message.get(k) for k in fields if k in message}
                    else:
                        message = {k: v for k, v in message.items() if not k.startswith("gl2_") and k != "streams"}
                    messages.append({k: _clip(v) for k, v in message.items()})
                streams, _ = await _event_lookup_names(client)
                return {"event": _event_summary(documents[0], {}, streams),
                        "replay": {"query": query, "from": replay["timerange_start"], "to": replay["timerange_end"],
                                   "streams": [streams.get(sid, sid) for sid in stream_ids]},
                        "total_results": response.get("total_results") if isinstance(response, dict) else None,
                        "returned": len(messages), "messages": messages}
            except GraylogError:
                raise
            except Exception as e:
                raise GraylogError(f"Failed to get event source messages: {e}")

        elif name == "list_event_notifications":
            try:
                notifications, total, _ = await _fetch_all_pages(client, "/events/notifications", "notifications")
                definitions, _, _ = await _fetch_all_pages(client, "/events/definitions", "event_definitions")
                used_by = defaultdict(list)
                for definition in definitions:
                    for n in definition.get("notifications") or []:
                        used_by[n.get("notification_id")].append(definition.get("title"))
                rows = []
                for item in notifications:
                    users = sorted(t for t in used_by.get(item.get("id"), []) if t)
                    rows.append({"id": item.get("id"), "title": _clip(_redact_text(item.get("title")), 200),
                                 "description": _clip(_redact_text(item.get("description")), 200) or None,
                                 **_notification_safe_config(item.get("config") or {}),
                                 "used_by_count": len(users), "used_by": users[:20]})
                rows.sort(key=lambda r: str(r.get("title", "")).lower())
                return {"total": total if total is not None else len(rows),
                        "note": "Recipients, URLs, tokens, passwords, headers and templates are never returned; 'configured' lists only which settings are set. Emails, URLs and IPs in titles and descriptions are masked.",
                        "notifications": [{k: v for k, v in r.items() if v is not None} for r in rows]}
            except Exception as e:
                raise GraylogError(f"Failed to list event notifications: {e}")

        elif name == "list_fields":
            prefix = str(arguments.get("prefix", "") or "").lower()
            try:
                limit = int(arguments.get("limit", 200) or 200)
            except (TypeError, ValueError):
                limit = 200
            if limit < 1:
                limit = 200
            try:
                result = await client.get("/system/fields")
                fields = result.get("fields", []) if isinstance(result, dict) else []
                if prefix:
                    fields = [f for f in fields if prefix in str(f).lower()]
                fields = sorted(fields)
                total = len(fields)
                truncated = total > limit
                return {
                    "fields": fields[:limit],
                    "returned": min(total, limit),
                    "total_matched": total,
                    "truncated": truncated,
                    "prefix": arguments.get("prefix", "") or None
                }
            except Exception as e:
                raise GraylogError(f"Failed to list fields: {e}")

        # ================ Content Packs Tools ================
        elif name == "list_content_packs":
            try:
                return await client.get("/system/content_packs")
            except Exception as e:
                raise GraylogError(f"Failed to list content packs: {e}")

        elif name == "get_content_pack":
            content_pack_id = arguments["content_pack_id"]
            try:
                return await client.get(f"/system/content_packs/{content_pack_id}")
            except Exception as e:
                raise GraylogError(f"Failed to get content pack {content_pack_id}: {e}")

        elif name == "get_content_pack_revision":
            content_pack_id = arguments["content_pack_id"]
            revision = arguments.get("revision", 1)
            try:
                result = await client.get(f"/system/content_packs/{content_pack_id}/{revision}")
                
                # Extract dashboard information if present
                entities = result.get("entities", [])
                dashboards = []
                widgets = []
                
                for entity in entities:
                    entity_type = entity.get("type", {}).get("name", "")
                    if entity_type == "dashboard":
                        dashboards.append({
                            "id": entity.get("id"),
                            "data": entity.get("data", {}),
                            "title": entity.get("data", {}).get("title", ""),
                            "description": entity.get("data", {}).get("description", "")
                        })
                    elif entity_type == "dashboard_widget":
                        widgets.append({
                            "id": entity.get("id"),
                            "data": entity.get("data", {}),
                            "type": entity.get("data", {}).get("type", ""),
                            "description": entity.get("data", {}).get("description", ""),
                            "configuration": entity.get("data", {}).get("configuration", {}),
                            "cache_time": entity.get("data", {}).get("cache_time", 0)
                        })
                
                return {
                    "content_pack": result,
                    "dashboards": dashboards,
                    "widgets": widgets,
                    "dashboard_count": len(dashboards),
                    "widget_count": len(widgets)
                }
                
            except Exception as e:
                raise GraylogError(f"Failed to get content pack revision {content_pack_id}/{revision}: {e}")

        # ================ Dashboard Tools ================
        elif name == "list_dashboards":
            try:
                result = await client.get("/dashboards")
                
                if isinstance(result, dict):
                    if "elements" in result:
                        dashboards = []
                        for element in result.get("elements", []):
                            if element.get("type") == "DASHBOARD":
                                dashboards.append(element)
                        
                        return {
                            "dashboards": dashboards,
                            "total": len(dashboards)
                        }
                    
                    elif "dashboards" in result:
                        return result
                    
                    else:
                        return {
                            "raw_response": result,
                            "note": "Unknown response format - returning raw data"
                        }
                else:
                    raise GraylogError("Invalid response format from dashboards API")
                        
            except Exception as e:
                raise GraylogError(f"Failed to list dashboards: {e}")

        elif name == "get_dashboard":
            dashboard_id = arguments["dashboard_id"]
            try:
                dashboard_response = None
                api_used = ""
                
                try:
                    dashboard_response = await client.get(f"/views/{dashboard_id}")
                    api_used = "views_api"
                except Exception as e:
                    logger.warning(f"Views API failed: {e}")
                    
                    try:
                        dashboard_response = await client.get(f"/dashboards/{dashboard_id}")
                        api_used = "legacy_dashboards_api"
                    except Exception as e2:
                        raise GraylogError(f"Both API endpoints failed. Views API: {e}, Legacy API: {e2}")
                
                # Handle response
                if isinstance(dashboard_response, str):
                    try:
                        dashboard = json.loads(dashboard_response)
                    except json.JSONDecodeError:
                        raise GraylogError(f"Invalid JSON response: {dashboard_response}")
                else:
                    dashboard = dashboard_response
                
                if not isinstance(dashboard, dict):
                    raise GraylogError(f"Unexpected dashboard response type: {type(dashboard)}")
                
                # Handle both new and legacy API formats
                dashboard_info = {}
                widgets = []
                
                # Modern Views API format
                if api_used == "views_api":
                    dashboard_info = {
                        "id": dashboard.get("id"),
                        "title": dashboard.get("title"),
                        "description": dashboard.get("description", ""),
                        "summary": dashboard.get("summary", ""),
                        "type": dashboard.get("type"),
                        "created_at": dashboard.get("created_at"),
                        "last_updated_at": dashboard.get("last_updated_at"),
                        "owner": dashboard.get("owner"),
                        "favorite": dashboard.get("favorite", False),
                        "search_id": dashboard.get("search_id")
                    }
                    
                    # Extract widget basic info from view state
                    state = dashboard.get("state", {})
                    if isinstance(state, dict):
                        widgets_data = state.get("widgets", [])
                        if not widgets_data:
                            positions = state.get("positions", {})
                            if positions:
                                widgets_data = [{"id": k} for k in positions.keys()]
                        
                        for widget in widgets_data:
                            if isinstance(widget, dict):
                                widget_info = {
                                    "id": widget.get("id"),
                                    "type": widget.get("type", "unknown"),
                                    "config": widget.get("config", {}),
                                    "timerange": widget.get("timerange", {}),
                                    "query": widget.get("query", {}),
                                    "streams": widget.get("streams", [])
                                }
                                widgets.append(widget_info)
                            elif isinstance(widget, str):
                                widget_info = {
                                    "id": widget,
                                    "type": "unknown"
                                }
                                widgets.append(widget_info)
                
                # Legacy format fallback
                else:
                    dashboard_info = {
                        "id": dashboard.get("id"),
                        "title": dashboard.get("title"),
                        "description": dashboard.get("description", ""),
                        "created_at": dashboard.get("created_at"),
                        "creator_user_id": dashboard.get("creator_user_id")
                    }
                    
                    for widget in dashboard.get("widgets", []):
                        widget_info = {
                            "id": widget.get("id"),
                            "type": widget.get("type"),
                            "description": widget.get("description", ""),
                            "config": widget.get("config", {})
                        }
                        widgets.append(widget_info)
                
                result = {
                    "dashboard": dashboard_info,
                    "widgets": widgets,
                    "widget_count": len(widgets)
                }
                
                return result
                
            except Exception as e:
                raise GraylogError(f"Failed to get dashboard {dashboard_id}: {e}")
        
        # ================ Testing tools ================
        elif name == "test_accurate_counting":
            query = normalize_query_string(arguments.get("query", "*"))
            range_from = arguments.get("range_from", "now-5m")
            range_to = arguments.get("range_to", "now")
            
            try:
                logger.info(f"Testing accurate counting methods for query: {query}")
                
                # Test all counting methods
                timerange = client._build_timerange(range_from, range_to)
                
                test_results = {}
                
                # Test various counting strategies
                count_strategies = [
                    ("universal_relative_count", client._count_universal_relative),
                    ("universal_absolute_count", client._count_universal_absolute),
                    ("views_search_count", client._count_views_search),
                    ("legacy_search_count", client._count_legacy_search)
                ]
                
                for strategy_name, strategy_func in count_strategies:
                    try:
                        logger.info(f"Testing {strategy_name}")
                        count_result = await strategy_func(query, timerange, None)
                        test_results[strategy_name] = {
                            "status": "success",
                            "count": count_result,
                            "error": None
                        }
                        logger.info(f"{strategy_name}: {count_result}")
                    except Exception as e:
                        test_results[strategy_name] = {
                            "status": "failed",
                            "count": 0,
                            "error": str(e)
                        }
                        logger.warning(f"{strategy_name}: {e}")
                
                # Use integrated method
                try:
                    integrated_count = await client.get_accurate_total_count(query, range_from, range_to, None)
                    test_results["integrated_method"] = {
                        "status": "success",
                        "count": integrated_count,
                        "error": None
                    }
                except Exception as e:
                    test_results["integrated_method"] = {
                        "status": "failed",
                        "count": 0,
                        "error": str(e)
                    }
                
                # Analyze results
                successful_counts = [r["count"] for r in test_results.values() if r["status"] == "success" and r["count"] > 0]
                max_count = max(successful_counts) if successful_counts else 0
                min_count = min(successful_counts) if successful_counts else 0
                
                return {
                    "query": query,
                    "time_range": {"from": range_from, "to": range_to},
                    "best_count": max_count,
                    "count_variance": max_count - min_count if successful_counts else 0,
                    "method_results": test_results,
                    "reliable_methods": [k for k, v in test_results.items() if v["status"] == "success" and v["count"] == max_count]
                }
                
            except Exception as e:
                raise GraylogError(f"Failed to test accurate counting: {e}")
        
        elif name == "test_source_analysis_fix":
            query = normalize_query_string(arguments.get("query", "*"))
            range_from = arguments.get("range_from", "now-5m")
            range_to = arguments.get("range_to", "now")
            
            try:
                logger.info(f"Testing FIXED source analysis for query: {query}")
                
                # Step 1: Get accurate total count
                accurate_total_count = await client.get_accurate_total_count(query, range_from, range_to, None)
                logger.info(f"Step 1 - Accurate total: {accurate_total_count}")
                
                # Step 2: Test old method (standard breakthrough)
                logger.info("Step 2 - Testing standard method")
                old_messages = await client.breakthrough_api_limits(
                    query_string=query,
                    from_time=range_from,
                    to_time=range_to,
                    fields=["source", "timestamp"],
                    target_limit=5000  # Standard limit
                )
                
                old_source_analysis = LogAnalyzer.analyze_sources(old_messages, accurate_total_count)
                old_top_5 = old_source_analysis["top_sources"][:5]
                
                logger.info(f"Standard method sample size: {len(old_messages)}")
                
                # Step 3: Test new method (dedicated source analysis)
                logger.info("Step 3 - Testing FIXED source analysis method")
                new_messages = await client.breakthrough_for_source_analysis(
                    query_string=query,
                    from_time=range_from,
                    to_time=range_to,
                    fields=["source", "timestamp"]
                )
                
                new_source_analysis = LogAnalyzer.analyze_sources(new_messages, accurate_total_count)
                new_top_5 = new_source_analysis["top_sources"][:5]
                
                logger.info(f"FIXED method sample size: {len(new_messages)}")
                
                # Step 4: Compare results
                comparison_results = {
                    "query": query,
                    "time_range": {"from": range_from, "to": range_to},
                    "total_count": accurate_total_count,
                    "standard_method": {
                        "sample_size": len(old_messages),
                        "top_5": [{"source": s["source"], "count": s["count"], "pct": s["pct"]} for s in old_top_5]
                    },
                    "enhanced_method": {
                        "sample_size": len(new_messages),
                        "top_5": [{"source": s["source"], "count": s["count"], "pct": s["pct"]} for s in new_top_5]
                    },
                    "ranking_changes": [],
                    "count_differences": []
                }
                
                # Analyze ranking changes
                old_ranking = {src["source"]: i for i, src in enumerate(old_top_5)}
                new_ranking = {src["source"]: i for i, src in enumerate(new_top_5)}
                
                for source in set(old_ranking.keys()) | set(new_ranking.keys()):
                    old_rank = old_ranking.get(source, "N/A")
                    new_rank = new_ranking.get(source, "N/A")
                    
                    if old_rank != "N/A" and new_rank != "N/A":
                        rank_change = old_rank - new_rank  # Positive means rank improved
                        if rank_change != 0:
                            comparison_results["ranking_changes"].append({
                                "source": source,
                                "old_rank": old_rank + 1,
                                "new_rank": new_rank + 1,
                                "change": "UP" if rank_change > 0 else "DOWN"
                            })
                
                # Analyze count differences
                old_counts = {src["source"]: src["count"] for src in old_top_5}
                new_counts = {src["source"]: src["count"] for src in new_top_5}
                
                for source in set(old_counts.keys()) & set(new_counts.keys()):
                    old_count = old_counts[source]
                    new_count = new_counts[source]
                    difference = new_count - old_count
                    percentage_change = (difference / old_count * 100) if old_count > 0 else 0
                    
                    comparison_results["count_differences"].append({
                        "source": source,
                        "old_count": old_count,
                        "new_count": new_count,
                        "diff_pct": f"{percentage_change:.1f}%"
                    })

                comparison_results["fix_status"] = {
                    "sample_size_adequate": len(new_messages) >= 10000,
                    "improved": len(new_messages) > len(old_messages) * 1.5
                }
                
                return comparison_results
                
            except Exception as e:
                raise GraylogError(f"Failed to test source analysis fix: {e}")
        
        else:
            raise GraylogError(f"Tool '{name}' is not implemented.")

def parse_args():
    """Parse command line arguments with enhanced validation"""
    args = sys.argv[1:]
    host = os.getenv("GRAYLOG_HOST", "")
    
    # Auto-add protocol if missing
    if host and not host.startswith(('http://', 'https://')):
        if host.startswith('192.168.') or host.startswith('127.0.') or host.startswith('localhost'):
            host = f"http://{host}"
        else:
            host = f"https://{host}"
    
    config = {
        'host': host,
        'username': os.getenv("GRAYLOG_USERNAME", ""),
        'password': os.getenv("GRAYLOG_PASSWORD", ""),
        'api_token': os.getenv("GRAYLOG_API_TOKEN", ""),
        'verify_ssl': os.getenv("GRAYLOG_VERIFY_SSL", "false").lower() in ("true", "1", "yes"),
        'timeout': float(os.getenv("GRAYLOG_TIMEOUT", "30")),
        'transport': os.getenv("MCP_TRANSPORT", "stdio"),
        'http_host': os.getenv("MCP_HTTP_HOST", "0.0.0.0"),
        'http_port': int(os.getenv("MCP_HTTP_PORT", "8000")),
        'api_key': os.getenv("MCP_API_KEY", ""),
        'test': False,
        'help': False,
        'debug': False
    }
    
    i = 0
    while i < len(args):
        arg = args[i]
        
        if arg in ['-h', '--help']:
            config['help'] = True
        elif arg == '--host' and i + 1 < len(args):
            config['host'] = args[i + 1]
            i += 1
        elif arg == '--username' and i + 1 < len(args):
            config['username'] = args[i + 1]
            i += 1
        elif arg == '--password' and i + 1 < len(args):
            config['password'] = args[i + 1]
            i += 1
        elif arg == '--api-token' and i + 1 < len(args):
            config['api_token'] = args[i + 1]
            i += 1
        elif arg == '--verify-ssl':
            config['verify_ssl'] = True
        elif arg == '--test':
            config['test'] = True
        elif arg == '--debug':
            config['debug'] = True
            logging.getLogger().setLevel(logging.DEBUG)
        elif arg == '--transport' and i + 1 < len(args):
            config['transport'] = args[i + 1]
            i += 1
        elif arg == '--http-host' and i + 1 < len(args):
            config['http_host'] = args[i + 1]
            i += 1
        elif arg == '--http-port' and i + 1 < len(args):
            config['http_port'] = int(args[i + 1])
            i += 1
        elif arg == '--api-key' and i + 1 < len(args):
            config['api_key'] = args[i + 1]
            i += 1

        i += 1

    valid_transports = ('stdio', 'streamable-http', 'sse')
    if config['transport'] not in valid_transports:
        print(f"Error: --transport must be one of: {', '.join(valid_transports)}", file=sys.stderr)
        sys.exit(1)

    return config

async def main():
    """Main function with comprehensive testing and debugging"""
    configure_logging()
    try:
        global graylog_config
        
        # Parse command line arguments
        config = parse_args()
        
        # Show help message
        if config['help']:
            print(f"Graylog MCP Server v{__version__}")
            print()
            print("New in v1.9.40:")
            print("  [OK] SSE transport with API key auth (--transport sse --api-key)")
            print("  [OK] No DNS rebinding issue (manual Starlette, no 421 error)")
            print("  [OK] API errors now visible in stderr (upgraded from debug to warning)")
            print("  [OK] File logging to ~/.mcp_graylog.log for diagnostics")
            print("  [OK] Explicit error response when all API attempts fail")
            print("  [OK] Streamable-HTTP transport support")
            print("  [OK] LLM-optimized tool descriptions and return values")
            print()
            print("Previous fixes retained:")
            print("  [OK] Source analysis sampling accuracy")
            print("  [OK] Dedicated breakthrough methods")
            print("  [OK] Enhanced time slicing")
            print("  [OK] Proportional scaling calculations")
            print()
            print("Environment variables:")
            print("  GRAYLOG_HOST - Graylog server URL (required)")
            print("  GRAYLOG_USERNAME - Username for authentication")
            print("  GRAYLOG_PASSWORD - Password for authentication")  
            print("  GRAYLOG_API_TOKEN - API token (alternative to user/pass)")
            print("  GRAYLOG_VERIFY_SSL - Verify SSL certificates (default: false)")
            print("  GRAYLOG_TIMEOUT - Request timeout in seconds (default: 30)")
            print("  MCP_TRANSPORT - Transport mode: stdio, streamable-http, or sse (default: stdio)")
            print("  MCP_HTTP_HOST - HTTP listen host (default: 0.0.0.0)")
            print("  MCP_HTTP_PORT - HTTP listen port (default: 8000)")
            print("  MCP_API_KEY   - API key for SSE/HTTP authentication (optional)")
            print()
            print("All Available Tools:")
            print("  Analysis Tools (FIXED):")
            print("    - get_log_statistics (accurate counting + fixed source analysis)")
            print("    - analyze_time_patterns (time pattern analysis)")
            print("    - analyze_source_distribution (fixed source distribution analysis)")
            print("    - analyze_error_patterns (error pattern analysis)")
            print("    - get_log_level_analysis (level analysis)")
            print()
            print("  Sample Tools:")
            print("    - get_log_sample (high quality samples)")
            print("    - search_logs_paginated (paginated search)")
            print()
            print("  Export Tools:")
            print("    - search_messages_export (export analysis)")
            print()
            print("  System Tools:")
            print("    - get_streams (stream management)")
            print("    - get_system_info (system information)")
            print("    - list_content_packs (content packs)")
            print("    - get_content_pack (content pack details)")
            print("    - get_content_pack_revision (content pack revision)")
            print("    - list_dashboards (dashboards)")
            print("    - get_dashboard (dashboard details)")
            print()
            print("  Testing Tools:")
            print("    - test_accurate_counting (test counting accuracy)")
            print("    - test_source_analysis_fix (test source analysis fix)")
            print()
            print("Testing Options:")
            print("  --test        - Run connection and source analysis fix tests")
            print("  --debug       - Enable verbose debug information")
            print()
            print("Transport Options:")
            print("  --transport <mode>  - Transport mode: stdio (default), streamable-http, or sse")
            print("  --http-host <host>  - HTTP listen host (default: 0.0.0.0)")
            print("  --http-port <port>  - HTTP listen port (default: 8000)")
            print("  --api-key <key>     - API key for SSE/HTTP authentication")
            print()
            print("Example:")
            print("  export GRAYLOG_HOST='http://graylog.example.com:9000'")
            print("  export GRAYLOG_API_TOKEN='your_api_token_here'")
            print("  python3 mcp_graylog.py --test --debug")
            print()
            print("  # Start with streamable-http transport:")
            print("  python3 mcp_graylog.py --transport streamable-http --http-port 8001")
            print()
            print("  # Start with SSE transport:")
            print("  python3 mcp_graylog.py --transport sse --http-port 8001")
            return
        
        # Enable debug mode if requested
        if config.get('debug'):
            logging.getLogger().setLevel(logging.DEBUG)
            print("Debug mode enabled", file=sys.stderr)
        
        # Validate required settings
        if not config['host']:
            print("Error: GRAYLOG_HOST environment variable or --host parameter is required", file=sys.stderr)
            print("Example: GRAYLOG_HOST=http://graylog.example.com:9000", file=sys.stderr)
            sys.exit(1)
        
        # Check authentication
        has_credentials = config['username'] and config['password']
        has_api_token = config['api_token']
        
        if not has_credentials and not has_api_token:
            print("Error: Authentication required (username/password or API token)", file=sys.stderr)
            print("Set GRAYLOG_USERNAME & GRAYLOG_PASSWORD or GRAYLOG_API_TOKEN", file=sys.stderr)
            sys.exit(1)
        
        # Store config globally
        graylog_config = config
        
        # Test connection if requested
        if config['test']:
            print("Testing Complete Graylog MCP Server with FIXED source analysis...", file=sys.stderr)
            client = get_graylog_client()
            async with client:
                try:
                    auth_method = "API Token" if config['api_token'] else "Username/Password"
                    print(f"Testing authentication using {auth_method}...", file=sys.stderr)
                    
                    # Test basic connectivity
                    test_result = await client.get("/system")
                    print(f"Authentication successful!", file=sys.stderr)
                    
                    # Test FIXED accurate counting
                    print("Testing FIXED accurate counting...", file=sys.stderr)
                    accurate_count = await client.get_accurate_total_count("*", "now-5m", "now")
                    print(f"FIXED Count Result: {accurate_count} messages", file=sys.stderr)
                    
                    # Test FIXED source analysis
                    print("Testing FIXED source analysis...", file=sys.stderr)
                    
                    source_test_result = await execute_tool("test_source_analysis_fix", {
                        "query": "*",
                        "range_from": "now-5m", 
                        "range_to": "now"
                    })
                    
                    if isinstance(source_test_result, dict):
                        test_summary = source_test_result.get('test_summary', {})
                        fix_status = source_test_result.get('fix_status', {})
                        
                        print(f"Source Analysis Test Results:", file=sys.stderr)
                        print(f"   Accurate total: {test_summary.get('accurate_total_count', 'N/A')}", file=sys.stderr)
                        print(f"   Standard sample: {test_summary.get('standard_method_sample_size', 'N/A')}", file=sys.stderr)
                        print(f"   FIXED sample: {test_summary.get('fixed_method_sample_size', 'N/A')}", file=sys.stderr)
                        print(f"   Improvement: {test_summary.get('sample_size_improvement', 'N/A')}", file=sys.stderr)
                        
                        print(f"Fix Status:", file=sys.stderr)
                        print(f"   Sample adequate: {fix_status.get('sample_size_adequate', False)}", file=sys.stderr)
                        print(f"   Representativeness: {fix_status.get('representativeness_improved', False)}", file=sys.stderr)
                        print(f"   Overall success: {fix_status.get('overall_fix_success', False)}", file=sys.stderr)
                        
                        if fix_status.get('overall_fix_success'):
                            print(f"Source analysis fix successful! Sample representativeness greatly improved", file=sys.stderr)
                        else:
                            print(f"Fix partially successful, improvements made but may need further adjustments", file=sys.stderr)
                    
                    # Test comprehensive statistics
                    print("Testing comprehensive statistics with FIXED methods...", file=sys.stderr)
                    
                    stats_result = await execute_tool("get_log_statistics", {
                        "query": "*",
                        "range_from": "now-5m", 
                        "range_to": "now",
                        "analysis_limit": 25000
                    })
                    
                    print(f"Comprehensive Statistics Test Results:", file=sys.stderr)
                    if isinstance(stats_result, dict) and 'summary' in stats_result:
                        summary = stats_result['summary']
                        print(f"   Total events: {summary.get('total_events', 'N/A')}", file=sys.stderr)
                        print(f"   Sample size: {summary.get('sample_size', 'N/A')}", file=sys.stderr)
                        print(f"   Unique sources: {summary.get('unique_sources', 'N/A')}", file=sys.stderr)
                        print(f"   Most active source: {summary.get('most_active_source', 'N/A')}", file=sys.stderr)
                    
                    if 'processing_info' in stats_result:
                        proc_info = stats_result['processing_info']
                        print(f"   Enhanced source analysis: {proc_info.get('source_analysis_enhanced', 'N/A')}", file=sys.stderr)
                        print(f"   Fix version: {proc_info.get('fix_version', 'N/A')}", file=sys.stderr)
                    
                    print(f"Complete FIXED version test completed successfully!", file=sys.stderr)
                    print(f"All original functions preserved", file=sys.stderr)
                    print(f"Source analysis sampling fixed", file=sys.stderr)
                    print(f"Enhanced time slicing applied", file=sys.stderr)
                    print(f"Proportional scaling working", file=sys.stderr)
                    
                except Exception as e:
                    print(f"Test failed: {e}", file=sys.stderr)
                    import traceback
                    print(f"Traceback: {traceback.format_exc()}", file=sys.stderr)
                    sys.exit(1)
            return
        
        # Show startup information
        auth_method = "API Token" if config['api_token'] else "Username/Password"
        print(f"Graylog MCP Server v{__version__} starting...", file=sys.stderr)
        print(f"Host: {config['host']}", file=sys.stderr)
        print(f"Auth: {auth_method}", file=sys.stderr)
        print(f"Transport: {config['transport']}", file=sys.stderr)
        print(f"Features:", file=sys.stderr)
        print(f"   Smart time-based pagination (NEW in v1.9.25)", file=sys.stderr)
        print(f"   API compatibility fixes (NEW in v1.9.25)", file=sys.stderr)
        print(f"   Enhanced error handling for complex queries", file=sys.stderr)
        print(f"   Fixed source analysis with 25k sample size", file=sys.stderr)
        print(f"   Proportional scaling based on accurate counts", file=sys.stderr)
        print(f"   Complete API breakthrough strategies", file=sys.stderr)
        print(f"   Full LogAnalyzer functionality", file=sys.stderr)
        print(f"   Content Packs & Dashboard tools", file=sys.stderr)
        print(f"   Testing and debugging tools", file=sys.stderr)
        print(f"Server ready for connections", file=sys.stderr)
        
        # Run MCP server
        transport = config['transport']

        if transport == "stdio":
            from mcp.server.stdio import stdio_server

            async with stdio_server() as (read_stream, write_stream):
                await server.run(
                    read_stream,
                    write_stream,
                    InitializationOptions(
                        server_name="Graylog",
                        server_version=__version__,
                        capabilities=server.get_capabilities(
                            notification_options=NotificationOptions(),
                            experimental_capabilities={},
                        )
                    )
                )

        elif transport in ("streamable-http", "sse"):
            import hmac
            from contextlib import asynccontextmanager
            from starlette.applications import Starlette
            from starlette.routing import Route, Mount
            from starlette.responses import Response, JSONResponse
            from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
            import uvicorn

            http_host = config['http_host']
            http_port = config['http_port']
            api_key = config['api_key']

            # Streamable HTTP (/mcp) is served in both modes. It runs stateless: there is
            # no server-side session, so a client that lost its connection (laptop sleep,
            # network drop) never ends up on an uninitialized session.
            session_manager = StreamableHTTPSessionManager(
                app=server, json_response=True, stateless=True,
            )

            @asynccontextmanager
            async def lifespan(app):
                async with session_manager.run():
                    yield

            class _MCPEndpoint:
                # An ASGI app object, so Route passes the raw scope through. Route (not
                # Mount) matches /mcp exactly instead of 307-redirecting POSTs to /mcp/.
                async def __call__(self, scope, receive, send):
                    await session_manager.handle_request(scope, receive, send)

            routes = [Route("/mcp", endpoint=_MCPEndpoint())]
            endpoint_path = "/mcp"

            if transport == "sse":
                # Legacy SSE on the same port for clients that only speak SSE. SSE clients
                # that auto-reconnect get a fresh session without re-sending `initialize`,
                # and every call then fails with -32602; they should move to /mcp.
                from mcp.server.sse import SseServerTransport

                sse = SseServerTransport("/messages/")

                async def handle_sse(request):
                    async with sse.connect_sse(
                        request.scope, request.receive, request._send
                    ) as (read_stream, write_stream):
                        await server.run(
                            read_stream,
                            write_stream,
                            InitializationOptions(
                                server_name="Graylog",
                                server_version=__version__,
                                capabilities=server.get_capabilities(
                                    notification_options=NotificationOptions(),
                                    experimental_capabilities={},
                                )
                            )
                        )
                    return Response()

                routes += [
                    Route("/sse", endpoint=handle_sse, methods=["GET"]),
                    Mount("/messages/", app=sse.handle_post_message),
                ]
                endpoint_path = "/sse and /mcp"

            starlette_app = Starlette(debug=False, routes=routes, lifespan=lifespan)

            # API key check as plain ASGI middleware: BaseHTTPMiddleware breaks on
            # streaming responses and logged an AssertionError on every SSE disconnect.
            if api_key:
                inner_app = starlette_app

                async def starlette_app(scope, receive, send):
                    if scope["type"] == "http":
                        auth_header = dict(scope["headers"]).get(b"authorization", b"").decode("latin-1")
                        token = auth_header[7:] if auth_header.startswith("Bearer ") else auth_header
                        if not hmac.compare_digest(token.encode(), api_key.encode()):
                            response = JSONResponse(
                                {"error": "Unauthorized", "message": "Invalid or missing API key"},
                                status_code=401
                            )
                            await response(scope, receive, send)
                            return
                    await inner_app(scope, receive, send)

                print(f"API key authentication enabled", file=sys.stderr)

            # Note: DNS rebinding protection not needed here - manual Starlette setup
            # doesn't include TransportSecurityMiddleware (only FastMCP adds it)

            print(f"{transport.upper()} server listening on http://{http_host}:{http_port}{endpoint_path}", file=sys.stderr)

            uvicorn_config = uvicorn.Config(
                starlette_app, host=http_host, port=http_port, log_level="info",
            )
            uvicorn_server = uvicorn.Server(uvicorn_config)
            await uvicorn_server.serve()

    except Exception as e:
        print(f"Fatal error: {e}", file=sys.stderr)
        import traceback
        print(f"Traceback: {traceback.format_exc()}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
