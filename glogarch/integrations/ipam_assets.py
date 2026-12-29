# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""jt-ipam's devices and Wazuh agents beside the asset list (added 1.59). OFF by default
(`ipam.use_assets`).

Read once a day into the jt-ipam cache, never per page view:
  * `list_devices`: what is there, so the asset page can suggest what is not listed yet and the
    blind spot check can name devices that send no logs;
  * `list_wazuh_agents`: which hosts have a Wazuh agent and whether it is connected.

Nothing enters the asset list by itself: jt-ipam has no "how important is it" field, so the
suggested importance comes from the device type alone and an administrator decides.
The agent list says nothing about vulnerabilities; those come from Wazuh's own events in Graylog
(security/vulns.py).
"""
from __future__ import annotations

from datetime import datetime

from glogarch.integrations.ipam import IpamError, _address, call, ready
from glogarch.utils.logging import get_logger

log = get_logger(__name__)

# whole sentences: the page translates them (srv_ipam_* in i18n.js)
SHRUNK = {"devices": "jt-ipam returned {a} devices where {b} were kept; the previous list stays",
          "agents": "jt-ipam returned {a} agents where {b} were kept; the previous list stays"}
NO_LIST = {"devices": "jt-ipam gave no list of devices", "agents": "jt-ipam gave no list of agents"}
LIMIT = 500          # what jt-ipam returns at most for one call
DEVICE_TYPES = ("server", "switch", "router", "firewall", "ap", "storage", "ipmi",
                "patch_panel", "pdu", "ups", "workstation", "other")
# a starting point only: the device type is all jt-ipam knows about importance
SUGGESTED = {"firewall": "critical", "router": "high", "switch": "high", "storage": "high", "ipmi": "high",
             "server": "medium", "other": "medium", "ap": "low", "pdu": "low", "ups": "low", "workstation": "low"}
NOT_A_LOG_SOURCE = ("patch_panel", "pdu")
NOT_IN_USE = ("planned", "stock", "retired")
AGENT_STATES = ("active", "disconnected", "never_connected", "pending")


def _text(v, cap: int = 120) -> str:
    return str(v).strip()[:cap] if v not in (None, "", [], {}) else ""


def _ip(v) -> str:
    """An address, also when it was written with its mask (10.0.0.6/24)."""
    return _address(str(v or "").split("/")[0]) or ""


def _device(d: dict) -> dict | None:
    name = _text(d.get("name"), 200)
    if not name:
        return None
    out = {"name": name, "type": _text(d.get("type"), 30) or "other", "ip": _ip(d.get("primary_ip")),
           "fqdn": _text(d.get("fqdn"), 255)}
    for k in ("lifecycle", "customer", "location", "description"):
        if _text(d.get(k)):
            out[k] = _text(d.get(k))
    return out


def _agent(a: dict) -> dict | None:
    name = _text(a.get("name"), 200)
    ips = list(dict.fromkeys(x for x in (_ip(a.get("ip")), _ip(a.get("register_ip"))) if x))
    # the manager itself is agent 000 with 127.0.0.1: an address that says nothing
    ips = [x for x in ips if not x.startswith("127.") and x != "::1"]
    if not name and not ips:
        return None
    return {"name": name, "ips": ips, "state": _text(a.get("status"), 30).lower(),
            "last": _text(a.get("last_keep_alive") or a.get("last_seen_at"), 40),
            "os": " ".join(x for x in (_text(a.get("os_name"), 60), _text(a.get("os_version"), 40)) if x)}


def _rows(answer, key: str) -> tuple[list[dict], bool, int]:
    rows = answer.get(key) if isinstance(answer, dict) else None
    if not isinstance(rows, list):
        raise IpamError(NO_LIST[key])
    rows = [r for r in rows if isinstance(r, dict)]
    return rows, bool(answer.get("truncated")), int(answer.get("total") or len(rows))


async def _devices(cfg) -> tuple[list[dict], bool, int]:
    rows, cut, total = _rows(await call(cfg, "list_devices", {"limit": LIMIT}), "devices")
    if cut:
        # one question per type gets further than one for everything
        by_id = {str(r.get("id") or r.get("name")): r for r in rows}
        cut = False
        for t in DEVICE_TYPES:
            more, c, _ = _rows(await call(cfg, "list_devices", {"limit": LIMIT, "type": t}), "devices")
            cut = cut or c
            by_id.update({str(r.get("id") or r.get("name")): r for r in more})
        rows = list(by_id.values())
    return [d for d in map(_device, rows) if d], cut, max(total, len(rows))


async def _agents(cfg) -> tuple[list[dict], bool, int]:
    rows, cut, total = _rows(await call(cfg, "list_wazuh_agents", {"limit": LIMIT}), "agents")
    return [a for a in map(_agent, rows) if a], cut, max(total, len(rows))


async def refresh_assets(settings, db) -> dict:
    """Read both lists into the cache. Each list on its own: one that cannot be read keeps the
    previous one and says why (the Wazuh list can need a key with more rights)."""
    cfg = settings.ipam
    if not (ready(cfg) and cfg.use_assets):
        return {"skipped": True}
    status = dict(db.ipam_get("assets_status")[0] or {})
    status["tried_at"] = now = datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
    for what, read in (("devices", _devices), ("agents", _agents)):
        try:
            rows, cut, total = await read(cfg)
            old = db.ipam_get(what)[0] or []
            if len(old) >= 10 and len(rows) < len(old) * 0.1:
                raise IpamError(SHRUNK[what].format(a=len(rows), b=len(old)))
            db.ipam_set(what, rows)
            status[what] = {"count": len(rows), "total": total, "truncated": cut, "refreshed_at": now, "error": ""}
            if cut:
                log.warning("A jt-ipam list was cut", what=what, read=len(rows), total=total)
        except IpamError as e:
            status[what] = {**(status.get(what) or {}), "error": str(e)[:300]}
            log.warning("A jt-ipam list was not refreshed; the previous one stays", what=what, error=str(e))
    db.ipam_set("assets_status", status)
    return status


def _short(name: str) -> str:
    return name.lower().split(".")[0]


class Inventory:
    """What jt-ipam said, ready to be asked about one address or host name. Pure."""

    def __init__(self, devices: list[dict], agents: list[dict], agents_known: bool, agents_cut: bool):
        self.devices, self.agents = devices, agents
        # "no agent" may be said only from a list that was read and is complete
        self.can_say_none = agents_known and bool(agents) and not agents_cut
        self._dev_ip = {d["ip"]: d for d in devices if d.get("ip")}
        self._dev_name: dict[str, dict] = {}
        for d in devices:
            for n in (d["name"], d.get("fqdn") or ""):
                if n:
                    self._dev_name.setdefault(n.lower(), d)
        self._ag_ip: dict[str, dict] = {}
        self._ag_name: dict[str, dict] = {}
        # an active agent wins over an old registration of the same address or name
        for a in sorted(agents, key=lambda a: a["state"] != "active"):
            for ip in a["ips"]:
                self._ag_ip.setdefault(ip, a)
            if a["name"]:
                self._ag_name.setdefault(a["name"].lower(), a)
        self._ag_short: dict[str, dict | None] = {}
        for n, a in self._ag_name.items():
            s = _short(n)
            # two hosts with one short name: it names neither
            self._ag_short[s] = a if self._ag_short.get(s, a) is a else None

    def device(self, kind: str, value: str) -> dict | None:
        return (self._dev_ip if kind == "ip" else self._dev_name).get(str(value or "").lower())

    def agent(self, kind: str, value: str) -> dict | None:
        v = str(value or "").lower()
        if kind not in ("ip", "host") or not v:
            return None
        d = self.device(kind, v)
        if kind == "ip":
            hit = self._ag_ip.get(v)
            if hit is None and d:
                hit = self._ag_name.get(d["name"].lower()) or self._ag_short.get(_short(d["name"]))
            return hit
        hit = self._ag_name.get(v) or self._ag_short.get(_short(v))
        return hit or (self._ag_ip.get(d["ip"]) if d and d.get("ip") else None)

    def describe(self, kind: str, value: str) -> dict:
        """{device: type or "", agent: state | "none" | ""}; "" = nothing can be said."""
        if kind not in ("ip", "host"):
            return {"device": "", "agent": ""}
        d, a = self.device(kind, value), self.agent(kind, value)
        if a:
            st = a["state"] if a["state"] in AGENT_STATES else "unknown"
            return {"device": (d or {}).get("type", ""), "agent": st, "agent_name": a["name"], "agent_last": a["last"]}
        return {"device": (d or {}).get("type", ""), "agent": "none" if self.can_say_none else ""}


def inventory(settings, db) -> Inventory | None:
    """The cached lists, None while the switch is off or nothing was ever read."""
    if not (ready(settings.ipam) and getattr(settings.ipam, "use_assets", False)):
        return None
    status = db.ipam_get("assets_status")[0] or {}
    devices, agents = db.ipam_get("devices")[0], db.ipam_get("agents")[0]
    if devices is None and agents is None:
        return None
    return Inventory(devices or [], agents or [], agents is not None, bool((status.get("agents") or {}).get("truncated")))


def suggestions(inv: Inventory, assets: list[dict]) -> list[dict]:
    """jt-ipam devices in use that the asset list does not name (by address or host name), with an
    importance suggested by their type. A network in the asset list does not count: a device can
    matter more than the network it is in."""
    have = {(a.get("kind"), str(a.get("value") or "").lower()) for a in assets}
    out, seen = [], set()
    for d in inv.devices:
        if d["type"] in NOT_A_LOG_SOURCE or d.get("lifecycle") in NOT_IN_USE:
            continue
        host = (d.get("fqdn") or d["name"]).lower()
        keys = {("ip", d["ip"]), ("host", host), ("host", d["name"].lower())}
        kind, value = ("ip", d["ip"]) if d["ip"] else ("host", host)
        if keys & have or (kind, value) in seen or any(c.isspace() for c in value):
            continue
        seen.add((kind, value))
        out.append({"kind": kind, "value": value, "name": d["name"], "type": d["type"],
                    "criticality": SUGGESTED.get(d["type"], "medium"), "customer": d.get("customer", ""),
                    "agent": inv.describe(kind, value)["agent"]})
    rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    out.sort(key=lambda x: (rank[x["criticality"]], x["type"], x["name"].lower()))
    return out
