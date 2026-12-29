# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""jt-ipam over its MCP endpoint (added 1.39). OFF by default (`ipam.enabled`).

jt-ipam serves MCP as stateless streamable HTTP: one JSON-RPC POST per call, the API key in
`X-Auth-Token` (measured on jt-ipam 1.0.25: initialize -> serverInfo, tools/list -> 100 tools
with a read-only key, tools/call -> one text content holding JSON, 0.2-1 s per call).

Four uses, each with its own switch:
  * internal networks: jt-ipam's subnets (list_subnets, synced daily) count as internal, so an
    address in a company's own public range is not "external";
  * incident enrichment: get_ip_detail for the addresses of a run's findings (host, device,
    owner, customer, switch port...), cached, capped per run, never fatal;
  * assets (1.59): devices and Wazuh agents beside the asset list, see ipam_assets.py;
  * AI chat tools: the read tools picked in the AI settings.

Only tools in ALLOWED are ever called, whatever the key permits; a key whose tool list shows a
tool that changes data is refused at test and save (jt-ipam hides those for a read-only key).
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import re
import time
from datetime import datetime

import httpx

from glogarch.utils.logging import get_logger

log = get_logger(__name__)


class IpamError(Exception):
    """jt-ipam could not answer: unreachable, refused, or an error from the tool."""


ENRICH_TOOLS = ("list_subnets", "get_ip_detail", "check_ip_exposure")
ASSET_TOOLS = ("list_devices", "list_wazuh_agents")      # 1.59, integrations/ipam_assets.py
# The recommended set for incident work (default): who an address is now and at the time, how
# exposed it is, names and MACs to addresses, the internet-facing services, ARP/IP anomalies.
# The optional ones overlap these (search_ip, switch_port_for_ip, get_subnet_detail, list_nat,
# recent_ip_changes), return large tables (list_subnets ~15k characters, list_arp, list_fdb) or
# serve inventory work; each extra tool also costs prompt tokens on every question.
CHAT_DEFAULT = ("get_ip_detail", "investigate_ip", "get_ip_history", "check_ip_exposure", "dns_lookup",
                "global_search", "trace_mac", "list_attack_surface", "list_anomalies")
CHAT_OPTIONAL = ("wazuh_missing_agents", "mac_history", "search_ip", "switch_port_for_ip", "list_subnets",
                 "get_subnet_detail", "list_nat", "recent_ip_changes", "list_arp", "list_fdb",
                 "list_dhcp_ranges", "list_devices", "get_device", "list_vms", "dns_resolve")
ALLOWED = frozenset(ENRICH_TOOLS + ASSET_TOOLS + CHAT_DEFAULT + CHAT_OPTIONAL)
# Tools that change data. jt-ipam hides them for a read-only key; their annotations carry no
# readOnlyHint (measured 1.0.25), so: jt-ipam's own MUTATING_TOOLS plus any name starting with a
# change verb. impact_prepare_scenario only validates ("nothing saved") and is not one.
_MUTATING = frozenset({"allocate_ip", "update_ip", "create_subnet", "create_device",
                       "approve_ip_request", "reject_ip_request"})
_WRITE_RE = re.compile(r"^(allocate|create|update|delete|set|add|remove|approve|reject|assign|release|reserve|"
                       r"import|sync|execute|apply|edit|rename|move|restore|send)_|^impact_(create|run|execute|apply|approve)", re.I)


def changes_data(name: str) -> bool:
    return name in _MUTATING or bool(_WRITE_RE.match(name))
MAX_BYTES = 2_000_000
CHAT_PREFIX = "ipam_"
_transport = None          # tests put an httpx.MockTransport here


def _network(value):
    """An ip_network from a CIDR string, None when it is not one."""
    try:
        return ipaddress.ip_network(str(value or ""), strict=False)
    except ValueError:
        return None


def _address(value) -> str | None:
    """The canonical text of an IP address, None when the value is not one."""
    try:
        return str(ipaddress.ip_address(str(value or "").strip()))
    except ValueError:
        return None


def check_url(url: str) -> str:
    """'' when usable, else why not (http/https with a host only)."""
    u = str(url or "").strip()
    if not u:
        return "Enter the jt-ipam MCP endpoint URL"
    if not re.match(r"^https?://[^\s/?#]+(/[^\s]*)?$", u, re.I):
        return "The jt-ipam URL must start with http:// or https://"
    return ""


def ready(cfg) -> bool:
    return bool(getattr(cfg, "enabled", False) and getattr(cfg, "url", "") and getattr(cfg, "api_key", ""))


async def _rpc(cfg, method: str, params: dict | None = None, *, url: str = "", key: str | None = None) -> dict:
    url = (url or cfg.url).strip()
    key = cfg.api_key if key is None else key
    timeout = max(3, min(int(getattr(cfg, "timeout_seconds", 15) or 15), 120))
    try:
        async with httpx.AsyncClient(verify=bool(cfg.verify_ssl), timeout=timeout, transport=_transport) as c:
            r = await c.post(url, headers={"X-Auth-Token": key, "Content-Type": "application/json",
                                           "Accept": "application/json"},
                             json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}})
    except httpx.HTTPError as e:
        raise IpamError(f"jt-ipam could not be reached: {type(e).__name__}") from e
    if r.status_code in (401, 403):
        raise IpamError("jt-ipam refused the API key")
    if r.status_code != 200:
        raise IpamError(f"jt-ipam answered HTTP {r.status_code}")
    if len(r.content) > MAX_BYTES:
        raise IpamError("The jt-ipam answer is too large")
    try:
        d = r.json()
    except ValueError as e:
        raise IpamError("The jt-ipam answer is not JSON") from e
    if isinstance(d, dict) and d.get("error"):
        msg = str((d["error"] or {}).get("message") or "")[:200]
        raise IpamError(f"jt-ipam: {msg}")
    return (d or {}).get("result") or {}


async def call(cfg, name: str, args: dict) -> dict | list:
    """One jt-ipam tool; its JSON answer. Only ALLOWED tools."""
    if name not in ALLOWED:
        raise IpamError(f"jt-ipam tool not allowed: {name}")
    res = await _rpc(cfg, "tools/call", {"name": name, "arguments": args or {}})
    text = "".join(c.get("text", "") for c in res.get("content") or [] if isinstance(c, dict) and c.get("type") == "text")
    if res.get("isError"):
        raise IpamError(f"jt-ipam {name}: {text[:300]}")
    try:
        return json.loads(text)
    except ValueError:
        return {"text": text[:20000]}


async def probe(cfg, *, url: str = "", key: str | None = None) -> dict:
    """Test a connection: server name and version, tool count, whether the key is read-only."""
    init = await _rpc(cfg, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                          "clientInfo": {"name": "jt-glogarch", "version": "1"}}, url=url, key=key)
    tl = await _rpc(cfg, "tools/list", {}, url=url, key=key)
    names = [t.get("name", "") for t in tl.get("tools") or [] if isinstance(t, dict)]
    writes = [n for n in names if changes_data(n)]
    info = init.get("serverInfo") or {}
    return {"server": str(info.get("name") or "")[:60], "version": str(info.get("version") or "")[:30],
            "tools": len(names), "readonly": not writes, "write_tools": writes[:10],
            "allowed": sorted(set(names) & ALLOWED)}


# ---- tool list for the chat (10 min) --------------------------------------------------------
_specs: dict[str, tuple[float, list]] = {}


async def tool_specs(cfg) -> list[dict]:
    """The ALLOWED tools jt-ipam offers, with their schemas (cached 10 minutes per URL)."""
    hit = _specs.get(cfg.url)
    if hit and time.monotonic() - hit[0] < 600:
        return hit[1]
    tl = await _rpc(cfg, "tools/list", {})
    out = [t for t in tl.get("tools") or [] if isinstance(t, dict) and t.get("name") in ALLOWED]
    _specs[cfg.url] = (time.monotonic(), out)
    return out


# ---- internal networks ----------------------------------------------------------------------
async def refresh_subnets(settings, db) -> dict:
    """Read jt-ipam's subnets into the cache. A failure, or a list that shrank to almost nothing,
    keeps the previous one (a broken sync must not turn every address external)."""
    cfg = settings.ipam
    now = datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
    status, _ = db.ipam_get("status")
    status = dict(status or {})
    status["tried_at"] = now
    if not (ready(cfg) and cfg.use_internal):
        return {"skipped": True}
    try:
        d = await call(cfg, "list_subnets", {"limit": 200})
        rows = d.get("subnets") if isinstance(d, dict) else None
        if not isinstance(rows, list):
            raise IpamError("jt-ipam list_subnets gave no subnet list")
        keep = []
        for r in rows:
            net = _network(r.get("cidr"))
            if net is None:
                log.debug("jt-ipam subnet without a usable CIDR skipped", cidr=str(r.get("cidr"))[:60])
                continue
            keep.append({"cidr": str(net), **{k: str(r.get(k))[:120] for k in ("description", "section", "customer", "location", "vlan")
                                               if r.get(k) not in (None, "")}})
        old, _ = db.ipam_get("subnets")
        if old and len(old) >= 10 and len(keep) < len(old) * 0.1:
            raise IpamError(f"jt-ipam returned {len(keep)} subnets where {len(old)} were kept; the previous list stays")
        db.ipam_set("subnets", keep)
        status.update(refreshed_at=now, count=len(keep), error="", truncated=bool(d.get("truncated")))
        if d.get("truncated"):
            log.warning("jt-ipam subnet list was cut at 200; the rest is not counted as internal", total=d.get("total"))
    except IpamError as e:
        status["error"] = str(e)[:300]
        log.warning("jt-ipam subnets not refreshed; the previous list stays", error=str(e))
    db.ipam_set("status", status)
    _nets.clear()
    return status


_nets: dict[str, tuple] = {}


def internal_networks(settings, db) -> list | None:
    """jt-ipam's subnets as networks when that use is on, else None (cached per refresh)."""
    cfg = settings.ipam
    if not (ready(cfg) and cfg.use_internal):
        return None
    subs, at = db.ipam_get("subnets")
    want_c = {str(x).strip().lower() for x in (cfg.internal_customers or []) if str(x).strip()}
    want_s = {str(x).strip().lower() for x in (cfg.internal_sections or []) if str(x).strip()}
    key = (at, tuple(sorted(want_c)), tuple(sorted(want_s)))
    hit = _nets.get("v")
    if hit and hit[0] == key:
        return hit[1]
    nets = []
    for s in subs or []:
        if want_c and str(s.get("customer") or "").strip().lower() not in want_c:
            continue
        if want_s and str(s.get("section") or "").strip().lower() not in want_s:
            continue
        try:
            nets.append(ipaddress.ip_network(s["cidr"], strict=False))
        except (KeyError, TypeError, ValueError):
            log.debug("jt-ipam subnet entry skipped", entry=str(s)[:80])
    _nets["v"] = (key, nets)
    return nets


def in_networks(value: str, nets) -> bool:
    if not nets:
        return False
    try:
        ip = ipaddress.ip_address(str(value).strip())
    except ValueError:
        return False
    return any(ip.version == n.version and ip in n for n in nets)


# ---- incident enrichment --------------------------------------------------------------------
DETAIL_FIELDS = ("hostname", "device", "device_kind", "owner", "customer", "description", "subnet",
                 "subnet_description", "switch_port", "state", "effective_status", "mac_vendor", "os_guess")
_detail: dict[str, tuple[float, dict]] = {}
DETAIL_TTL = 3600
_SEV = {"high": 0, "medium": 1, "low": 2}


def summarize(d: dict) -> dict:
    """The few fields of get_ip_detail an incident keeps (strings, cut to 120)."""
    out = {"found": bool(d.get("found"))}
    for k in DETAIL_FIELDS:
        v = d.get(k)
        if v not in (None, "", [], {}):
            out[k] = str(v)[:120]
    return out


async def enrich(settings, findings: list[dict], nets=None) -> int:
    """Put metrics.ipam on findings whose entity is an address: the jt-ipam record, or
    {found: False, internal: True} for an internal address jt-ipam does not know. Highest
    severity first, at most `enrich_max_per_run` addresses; stops at the first connection error.
    Returns the number of jt-ipam calls made."""
    cfg = settings.ipam
    if not (ready(cfg) and cfg.use_enrich):
        return 0
    ips: list[str] = []
    for f in sorted(findings, key=lambda f: _SEV.get(f.get("severity"), 3)):
        ip = _address(f.get("entity"))
        if ip is None:
            continue           # a user name, a host name: nothing to look up
        if ip not in ips:
            ips.append(ip)
    ips = ips[:max(0, min(int(cfg.enrich_max_per_run or 0), 200))]
    now = time.monotonic()
    found: dict[str, dict] = {}
    calls, broken = 0, False
    sem = asyncio.Semaphore(4)

    async def one(ip):
        nonlocal calls, broken
        hit = _detail.get(ip)
        if hit and now - hit[0] < DETAIL_TTL:
            found[ip] = hit[1]
            return
        if broken:
            return
        async with sem:
            try:
                calls += 1
                d = await call(cfg, "get_ip_detail", {"ip": ip})
                summary = summarize(d if isinstance(d, dict) else {})
                if summary.get("found"):
                    # is the host reachable from the internet, and on which ports (NAT + allow rules)
                    calls += 1
                    try:
                        ex = await call(cfg, "check_ip_exposure", {"ip": ip})
                        if isinstance(ex, dict) and ex.get("found", True):
                            summary["exposed"] = bool(ex.get("reachable_from_wan"))
                            ports = [str(p.get("port") if isinstance(p, dict) else p)[:20] for p in (ex.get("open_ports") or [])][:10]
                            if ports:
                                summary["ports"] = ports
                    except IpamError as e:
                        log.info("jt-ipam exposure not read", ip=ip, error=str(e)[:150])
                _detail[ip] = (now, summary)
                found[ip] = summary
            except IpamError as e:
                broken = True
                log.warning("jt-ipam enrichment stopped", error=str(e))

    await asyncio.gather(*(one(ip) for ip in ips))
    if len(_detail) > 5000:
        for k in sorted(_detail, key=lambda k: _detail[k][0])[:2500]:
            _detail.pop(k, None)
    for f in findings:
        ip = str(f.get("entity") or "").strip()
        d = found.get(ip)
        if d is None:
            continue
        if d.get("found"):
            f.setdefault("metrics", {})["ipam"] = d
        elif in_networks(ip, nets) or (_is_private(ip)):
            f.setdefault("metrics", {})["ipam"] = {"found": False, "internal": True}
    return calls


def _is_private(value: str) -> bool:
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return False
    return ip.is_private and not ip.is_loopback


def llm_is_external(llm_cfg) -> bool:
    """Is this LLM server outside the private network (Claude API, a public URL)?"""
    if llm_cfg is None:
        return False
    from glogarch.ai import llm
    if getattr(llm_cfg, "kind", "") == "anthropic":
        return True
    url = getattr(llm_cfg, "url", "") or ""
    return bool(url) and llm.host_is_private(url) is not True   # unresolvable counts as outside


def strip_for_llm(settings, external_llm: bool, obj):
    """What may not leave for an LLM outside the private network is dropped from a dict/list tree: every
    'ipam' key unless allowed, and always the titles of MISP events (shared under sharing rules of their own)."""
    if not external_llm:
        return obj
    if isinstance(obj, dict):
        drop = {"misp_events"} if getattr(settings.ipam, "allow_external_llm", False) else {"misp_events", "ipam"}
        return {k: strip_for_llm(settings, external_llm, v) for k, v in obj.items() if k not in drop}
    if isinstance(obj, list):
        return [strip_for_llm(settings, external_llm, v) for v in obj]
    return obj
