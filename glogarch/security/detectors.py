# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Built-in security detectors.

Each detector reads ONE aggregation ("probe") from Graylog's scripting API
(`POST /api/search/aggregate`): counts per entity, never raw messages, so a run
costs a handful of searches whatever the volume.

Field names are NOT uniform across products even on a GIM-style site
(measured on a production site, 2026-11-19): the WAF puts the peer in `client_ip`, Suricata
and the firewall in `source_ip`, Suricata's severity is `alert_severity`; and
sshd failures arrived with `source_ip`/`user_name` EMPTY for 9,585 events a
week. So a probe lists every field that may hold the entity and is run once per
field, and the "(Empty Value)" bucket Graylog returns tells how much of the data
lacks it (shown as coverage, so a detector that sees nothing says so instead of
reporting a clean zero).

Thresholds were calibrated against a week of real data on a production site: the defaults
must not open incidents for internet background noise (an `ET SCAN NMAP` alert
from 396 sources a day) or for a pair of domain controllers failing pam_unix
logins with machine accounts all day.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

SEVERITIES = ("low", "medium", "high")


def sev_rank(s: str) -> int:
    return SEVERITIES.index(s) if s in SEVERITIES else -1


AUTH_FAIL = "event_category:authentication AND event_outcome:failure"
AUTH_OK = "event_category:authentication AND event_outcome:success"
PEER_FIELDS = ("source_ip", "client_ip")
# A WAF event the WAF refused (added 1.35). `event_action:blocked` is GIM; the
# second part is the ModSecurity fields of the Jason Tools WAF parsing. Measured on
# log4 2026-11-23 (7 days, 4,252 events): `waf_would_block:true AND engine:Enabled`
# = 1,346 = exactly the 403s; DetectionOnly marks would_block but lets the request
# through (197 answered 200). A site with neither matches nothing here, so every
# event counts as let through: the detection behaves as before 1.35.
WAF_BLOCKED = "event_action:blocked OR (waf_would_block:true AND engine:Enabled)"

# Records in which the WAF itself says the request was ordinary (1.61). Some products log every
# request, not only the ones a rule matched: Imperva Cloud WAF names those "Normal" in the CEF
# header (public samples of its log format), where an attack has the name of the violation.
WAF_NORMAL = "alert_signature:Normal"

# Style sheets, scripts, pictures and fonts (1.61): a browser fetches dozens per page, so they say
# nothing about a scan. A Lucene regular expression over the whole value; a query string only of
# plain characters (?v=1.2.3), so a payload behind a file name still counts.
# `-` needs its backslash even at the end of a class: without it OpenSearch matched nothing and
# reported no error (measured on Graylog 7.1.5; scripts/e2e-security-test.py waf_step).
STATIC_FILES = (r"/[^?]*[.](css|js|mjs|png|jpg|jpeg|gif|svg|ico|webp|avif|bmp|woff|woff2|ttf|otf|eot|mp3|mp4|webm)"
                r"([?][A-Za-z0-9._=\&\-]*)?/")

# Connections a firewall or a flow record saw (1.52, account and server baselines).
TRAFFIC = "_exists_:source_ip AND _exists_:destination_ip"

# Someone at a keyboard or a remote desktop (1.58): Windows logon types 2, 7, 10, 11. SSH logins
# are not in it: scheduled jobs use SSH with a service account every day.
INTERACTIVE = "EventID:4624 AND LogonType:(2 OR 7 OR 10 OR 11)"
# Use of administrator rights (1.58): sudo that ran, an administrator login on a firewall, and
# Windows special privileges / additions to a security group.
ADMIN_USE = ("(event_action:sudo_command AND NOT _exists_:vendor_sudo_problem) "
             "OR (event_action:admin_login AND event_outcome:success) "
             "OR EventID:(4672 OR 4728 OR 4732 OR 4756)")
FILE_ACCESS = "event_category:file"
DNS_QUERY = "event_category:dns"
# Wazuh's own rating of an alert (1.59): level 12 and up is what Wazuh calls high importance. Spelled out,
# not a range: where the field is stored as text, "3" is above "12".
WAZUH_IMPORTANT = "_exists_:agent_name AND rule_level:(12 OR 13 OR 14 OR 15 OR 16)"

# What an Ollama, an OpenAI-compatible or an MCP server answers on (1.66). Prefixes: a scanner adds a query.
AI_PATH_PREFIXES = ("/api/tags", "/api/generate", "/api/chat", "/api/ps", "/api/show", "/api/version", "/v1/models",
                    "/v1/chat/completions", "/v1/completions", "/v1/embeddings", "/v1/messages", "/mcp", "/sse",
                    "/.mcp.json", "/.cursor/mcp.json")


def ai_paths_query(uri: str = "uri", base: str = "") -> str:
    paths = " OR ".join(re.sub(r"([/\-])", r"\\\1", p) + "*" for p in AI_PATH_PREFIXES)
    return (f"({base}) AND " if base else "") + f"{uri}:({paths})"


AI_PATHS = ai_paths_query()
# Phrases that address an AI (1.66). `20` in front of a word: the space arrived as %20 in a URL and
# Graylog's analyzer cuts at the percent sign.
_ORDERS = ("ignore previous instructions", "ignore all previous instructions", "ignore the previous instructions",
           "ignore all prior instructions", "ignore prior instructions", "disregard previous instructions",
           "disregard all previous instructions", "forget previous instructions", "forget all previous instructions",
           "ignore your instructions", "override your instructions", "new system prompt", "reveal your system prompt",
           "do not report this", "mark this as benign", "classify this as benign")
PROMPT_TEXT = "message:(" + " OR ".join(f'"{x}"' for p in _ORDERS for x in (p, p.replace(" ", " 20"))) + ")"


@dataclass(frozen=True)
class Probe:
    """One aggregation: `query`, grouped by one of `fields`, with `metrics`.

    `metrics` are (function, field) pairs; `count` has no field."""
    id: str
    query: str
    fields: tuple[str, ...]
    metrics: tuple[tuple[str, str | None], ...] = (("count", None),)
    limit: int = 100
    # The GIM names of `metrics`, when a site's field map counts other fields
    # (fieldmap.FieldMap.probes); empty = `metrics` are already GIM names.
    canon: tuple[tuple[str, str | None], ...] = ()


@dataclass(frozen=True)
class Detector:
    id: str
    probe: str
    # Minimum events in the window before anything is considered.
    min_count: int = 1
    # Optional cardinality condition: (metric field, minimum distinct values).
    min_card: tuple[str, int] | None = None
    # Severity rules, checked in order; first match wins. Each is a dict of
    # optional conditions: count>=, card>=, external (bool), max_sev<= .
    severity: tuple[dict, ...] = field(default_factory=tuple)
    # Default exclusion (Lucene), editable per site.
    exclude: str = ""
    default_enabled: bool = True
    # WAF scans (added 1.35): a peer whose events the WAF (almost) all refused is
    # recorded as low (no notification at the default threshold) unless it sent
    # at least this many in the window; then it keeps its severity and the
    # notification says it was blocked. 0 = no blocked handling.
    blocked_min_count: int = 0
    # WAF scans (1.61): judge a peer by the requests that say something about an attack: not by
    # static files the WAF let through, nor by requests the WAF itself calls ordinary.
    skip_ordinary: bool = False


PROBES: dict[str, Probe] = {p.id: p for p in (
    Probe("auth_fail_peer", AUTH_FAIL, PEER_FIELDS,
          (("count", None), ("card", "user_name"), ("card", "source"))),
    Probe("auth_fail_account", AUTH_FAIL, ("user_name",),
          (("count", None), ("card", "source"), ("card", "source_ip"))),
    Probe("ids_passed", "event_category:intrusion_detection AND NOT event_action:blocked",
          ("alert_signature",),
          (("count", None), ("card", "source_ip"), ("min", "alert_severity"))),
    Probe("waf_peer", "event_category:web_attack", ("client_ip", "source_ip"),
          (("count", None), ("card", "uri"), ("card", "vhost"))),
    # Two windows, see engine._silent: who sent logs before, and who still does.
    Probe("silent_sources", "*", ("source",), (("count", None),), limit=1000),
    # (account, source) pairs of successful logins, see runner.new_source_findings
    Probe("auth_ok_pairs", AUTH_OK, ("user_name", "source_ip"), (("count", None),), limit=1000),
    # Message volume of the run window per host and per event category, see
    # engine._volume and usage.volume_findings.
    Probe("volume", "*", ("source", "event_category"), (("count", None),), limit=1000),
    # Behaviour baselines (1.52), see security/baseline.py: what an account usually does.
    Probe("auth_ok_accounts", AUTH_OK, ("user_name",), (("count", None),), limit=1000),
    Probe("auth_ok_hosts", AUTH_OK, ("user_name", "source"), (("count", None),), limit=1000),
    # the places Graylog's GeoIP processor put on the login's address
    Probe("auth_ok_places", f"({AUTH_OK}) AND _exists_:source_ip_geolocation",
          ("user_name", "source_ip_geolocation", "source_ip_country_code"), (("count", None),), limit=500),
    # asked only for the addresses the site rated critical or high (the asset list)
    Probe("net_destinations", TRAFFIC, ("source_ip", "destination_ip"), (("count", None),), limit=500),
    # 1.58
    Probe("interactive_hosts", INTERACTIVE, ("user_name", "source"), (("count", None),), limit=1000),
    Probe("admin_hosts", ADMIN_USE, ("user_name", "source"), (("count", None),), limit=1000),
    # compared with the usual amount, see security/usage.py
    Probe("file_accounts", FILE_ACCESS, ("user_name",), (("count", None), ("card", "file_path")), limit=1000),
    Probe("dns_clients", DNS_QUERY, ("source_ip",), (("count", None), ("card", "vendor_dns_query")), limit=1000),
    Probe("net_outbound", TRAFFIC, ("source_ip", "destination_ip"),
          (("sum", "network_bytes_tx"), ("count", None)), limit=200),
    # 1.71: outside addresses contacted in this window, see security/beacon.py
    Probe("net_contacts", TRAFFIC, ("destination_ip",), (("count", None), ("card", "source_ip")), limit=5000),
    # 1.66: requests for the addresses AI servers answer on (Ollama, OpenAI-compatible, MCP)
    Probe("ai_paths", AI_PATHS, ("client_ip", "source_ip"),
          (("count", None), ("card", "uri"), ("card", "vhost"))),
    # 1.66: text in a log line that talks to an AI reading it
    Probe("prompt_text", PROMPT_TEXT, ("source",), (("count", None),)),
    # 1.66: no query; decided from the other findings (security/campaign.py)
    Probe("found", "", ()),
    # 1.71: both queries are written from the site's own names (security/decoys.py)
    Probe("decoy_paths", "", ("client_ip", "source_ip"), (("count", None), ("card", "uri"), ("card", "vhost"))),
    Probe("decoys", "", ()),
    # 1.59: what the Wazuh manager already judged, per host with an agent
    Probe("wazuh_agents", WAZUH_IMPORTANT, ("agent_name",), (("count", None), ("card", "rule_id")), limit=200),
)}

# account_new_source (added 1.29): a successful login from a source the account has
# not used for NEW_SOURCE_MEMORY_DAYS. No alert while the account's history is
# younger than NEW_SOURCE_LEARN_DAYS (a new install, a new account).
NEW_SOURCE_LEARN_DAYS = 7
NEW_SOURCE_MEMORY_DAYS = 30

# source_silent (added 1.26): a host that sent at least min_count messages in the
# BASELINE_HOURS before the last SILENT_HOURS and nothing since. Logging that stops
# is how an attacker hides (ATT&CK T1685, T1562 before v19) and how a broken forwarder looks.
SILENT_HOURS = 2
BASELINE_HOURS = 24


def rule_title(detector: str, metrics: dict | None, *, prefix: bool = True) -> str:
    """The title of an incident made by a site's own rule (Sigma, correlation); '' for a built-in one."""
    m = metrics or {}
    if detector.startswith("sigma:"):
        return ("Sigma: " if prefix else "") + str(m.get("sigma_title") or (detector if prefix else ""))
    if detector.startswith("corr:"):
        return str(m.get("corr_title") or (detector if prefix else ""))
    return ""


def rule_tags(metrics: dict | None) -> list | None:
    """The `attack.tNNNN` tags such a rule brought along."""
    m = metrics or {}
    return m.get("sigma_tags") or m.get("corr_tags")


def event_span(detector: str, first: datetime, last: datetime, metrics: dict | None = None) -> tuple[datetime, datetime]:
    """Where an incident's messages lie, for a link to them, their archives and the AI's evidence.

    `first`/`last` are the runs that saw the incident. Every detection counts messages inside those
    runs' windows, except a silent source: it was reported because it sent NOTHING in the last
    SILENT_HOURS, so its messages are the BASELINE_HOURS before that. Its span starts there and runs
    to `last`, so a search shows the messages and where they stop. A link over [first, last] alone
    found nothing at all. A correlation rule's first steps can lie its whole time window before the
    run that saw the last one."""
    if detector.startswith("corr:"):
        return first - timedelta(minutes=int((metrics or {}).get("corr_window") or 1440)), last
    if detector == "source_silent":
        return first - timedelta(hours=SILENT_HOURS + BASELINE_HOURS), last
    if detector == "multi_attack":      # its parts can be a day old (campaign.LOOKBACK_HOURS)
        return first - timedelta(hours=24), last
    return first, last


def silent_baseline(first: datetime) -> tuple[datetime, datetime]:
    """The window in which a silent source was still sending (the run that first saw it, as in
    engine._silent): what it sent there is the evidence."""
    end = first - timedelta(hours=SILENT_HOURS)
    return end - timedelta(hours=BASELINE_HOURS), end

# volume_anomaly (added 1.30): a host or an event category sending far more than it
# usually does at this time of day. The usual = the median of the same hour (+-1 h)
# on each of the last ANOMALY_HISTORY_DAYS days; needs ANOMALY_MIN_DAYS such days and
# a history at least ANOMALY_LEARN_DAYS old. A spike = at least min_count messages per
# hour, at least ANOMALY_FACTOR times the usual, and ANOMALY_Z robust deviations above
# it (median absolute deviation, floored so a flat history does not alert on noise).
ANOMALY_HISTORY_DAYS = 14
ANOMALY_LEARN_DAYS = 7
ANOMALY_MIN_DAYS = 5
ANOMALY_FACTOR = 5.0
ANOMALY_Z = 4.0
ANOMALY_MEDIUM_FACTOR = 20.0


DETECTORS: tuple[Detector, ...] = (
    # One peer failing many logins.
    Detector("auth_bruteforce", "auth_fail_peer", min_count=20,
             severity=({"count": 200, "external": True, "sev": "high"},
                       {"count": 20, "sev": "medium"})),
    # One peer trying many different accounts (password spraying).
    Detector("auth_spray", "auth_fail_peer", min_count=5, min_card=("user_name", 5),
             severity=({"card": 5, "sev": "high"},)),
    # One peer failing on many hosts: per-host thresholds miss it (jt-wazuh-mgr
    # account-guard: 8,856 failures across 7 hosts stayed under each host's).
    Detector("auth_multi_host", "auth_fail_peer", min_count=10, min_card=("source", 3),
             severity=({"external": True, "sev": "high"}, {"sev": "medium"})),
    # One account failing on many hosts.
    Detector("account_multi_host", "auth_fail_account", min_count=10, min_card=("source", 3),
             severity=({"sev": "medium"},),
             # machine accounts (DC1$) fail all day between domain controllers.
             # A regex: Graylog refuses a leading wildcard (`*$`) by default.
             exclude='user_name:/.*[$]/'),
    # A success from a peer that just failed many times (second query, see engine).
    Detector("auth_success_after_fail", "auth_fail_peer", min_count=10,
             severity=({"sev": "high"},)),
    # IDS alerts that were NOT blocked. Suricata severity 1 is the highest.
    Detector("ids_alert_passed", "ids_passed", min_count=1,
             severity=({"max_sev": 1, "sev": "high"},
                       {"max_sev": 2, "count": 100, "sev": "low"})),
    # One peer scanning many paths through the WAF.
    # A scan the WAF blocked entirely alerts only when it is very large, and then says it was blocked.
    Detector("waf_scanner", "waf_peer", min_count=20, min_card=("uri", 20),
             severity=({"external": True, "card": 100, "sev": "high"},
                       {"sev": "medium"}), blocked_min_count=1000, skip_ordinary=True),
    # Off by default: it aggregates a day of ALL messages per run (one terms
    # aggregation by source, 1000 buckets), heavier than the other probes.
    Detector("source_silent", "silent_sources", min_count=50,
             severity=({"sev": "medium"},), default_enabled=False),
    # Off by default: it keeps state (every account/source pair) and needs a week
    # of learning; machine accounts are left out like for account_multi_host.
    Detector("account_new_source", "auth_ok_pairs", min_count=1,
             severity=({"external": True, "sev": "medium"}, {"sev": "low"}),
             exclude='user_name:/.*[$]/', default_enabled=False),
    # Off by default: two more aggregations of ALL messages of the window per run,
    # and it keeps an hourly history per host and category (sec_volumes). Never
    # high: an unusual volume is a reason to look, not an attack by itself.
    Detector("volume_anomaly", "volume", min_count=500,
             severity=({"sev": "low"},), default_enabled=False),
    # Behaviour baselines (1.52, security/baseline.py). All off by default: each keeps
    # history and says nothing until it has learned; one deviation is a reason to look.
    Detector("account_off_hours", "auth_ok_accounts", min_count=1, severity=({"sev": "low"},),
             exclude='user_name:/.*[$]/', default_enabled=False),
    Detector("account_dormant", "auth_ok_accounts", min_count=1, severity=({"sev": "medium"},),
             exclude='user_name:/.*[$]/', default_enabled=False),
    Detector("account_new_host", "auth_ok_hosts", min_count=1, severity=({"sev": "low"},),
             exclude='user_name:/.*[$]/', default_enabled=False),
    Detector("impossible_travel", "auth_ok_places", min_count=1, severity=({"sev": "medium"},),
             exclude='user_name:/.*[$]/', default_enabled=False),
    Detector("new_destination", "net_destinations", min_count=1, severity=({"sev": "low"},),
             default_enabled=False),
    # 1.58. service_interactive reports only the accounts of security.service_accounts.
    Detector("service_interactive", "interactive_hosts", min_count=1, severity=({"sev": "medium"},),
             default_enabled=False),
    Detector("account_first_admin", "admin_hosts", min_count=1, severity=({"sev": "medium"},),
             exclude='user_name:/.*[$]/', default_enabled=False),
    # min_count of these three = per hour: distinct files, queries, MB sent
    Detector("mass_file_access", "file_accounts", min_count=500, severity=({"sev": "low"},),
             exclude='user_name:/.*[$]/', default_enabled=False),
    Detector("dns_volume", "dns_clients", min_count=1000, severity=({"sev": "low"},), default_enabled=False),
    Detector("outbound_volume", "net_outbound", min_count=500, severity=({"sev": "low"},), default_enabled=False),
    # 1.71. min_count = connections at a regular interval. Reads one aggregation, then the times of the few
    # destinations that are new to the site (security/beacon.py). Programs ask for the time regularly: not NTP.
    Detector("beaconing", "net_contacts", min_count=12, severity=({"sev": "low"},), exclude="destination_port:123",
             default_enabled=False),
    # 1.59. Several different important rules on one host say more than one repeated
    Detector("wazuh_alert", "wazuh_agents", min_count=1, min_card=("rule_id", 1), severity=({"card": 3, "sev": "high"}, {"sev": "medium"}),
             default_enabled=False),
    # 1.66. One external address, several kinds of attack (security/campaign.py): min_count = kinds.
    # On by default: it reads what the other detections found and asks Graylog nothing.
    Detector("multi_attack", "found", min_count=2, severity=({"sev": "medium"},)),
    # Somebody looking for an AI server to use for free or to steal from. Internal clients of a site's
    # own AI server ask for the same paths all day, so only external addresses count.
    Detector("ai_service_probe", "ai_paths", min_count=3, min_card=("uri", 2),
             severity=({"external": True, "sev": "medium"},), default_enabled=False),
    # 1.71. Names that exist only to be touched (security/decoys.py). On by default: without any in
    # security.decoys nothing is asked. A path from inside is the site's own people or a tool looking around.
    Detector("decoy_path", "decoy_paths", min_count=1, severity=({"external": True, "sev": "medium"}, {"sev": "high"})),
    Detector("decoy_used", "decoys", min_count=1, severity=({"sev": "high"},)),
    # A log line that gives orders to an AI: written by whoever caused the line, for the AI that reads it.
    Detector("log_prompt_injection", "prompt_text", min_count=1, severity=({"sev": "medium"},), default_enabled=False),
)

# decided by security/baseline.py after the queries (most from the history in
# sec_baseline_pairs / sec_account_days), not from one window
BASELINE_DETECTORS = ("account_off_hours", "account_dormant", "account_new_host", "impossible_travel",
                      "new_destination", "service_interactive", "account_first_admin")

# an amount compared with the usual amount at this time of day (sec_volumes), security/usage.py
USAGE_DETECTORS = ("mass_file_access", "dns_volume", "outbound_volume")

DETECTOR_IDS = tuple(d.id for d in DETECTORS)
