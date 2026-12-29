# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Which hosts have high or critical vulnerabilities, from Wazuh's own events (added 1.59).
OFF by default (`security.use_wazuh_vulns`).

Wazuh reports a vulnerability once when it finds it and once when it is solved, so the state of a host
cannot be counted in a window: it is kept here. Each analysis reads the events after the last one
read, oldest first, and applies them in order. What was found before the first read (FIRST_DAYS) is
not known, and the page says from when on it is.

Only High and Critical are kept. A failure never stops the analysis: the next run reads on from the
same place.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from glogarch.utils.logging import get_logger

log = get_logger(__name__)

FIRST_DAYS = 30
OVERLAP_MINUTES = 10          # an event can become visible minutes after its own time
MAX_EVENTS = 10000            # per run; what is left is read by the next one
F_CVE, F_SEVERITY = "data_vulnerability_cve", "data_vulnerability_severity"
F_STATUS, F_PACKAGE = "data_vulnerability_status", "data_vulnerability_package_name"
KEPT = {"critical": "critical", "high": "high"}
GONE = ("solved", "fixed", "obsolete", "resolved")


def _either(words) -> str:
    return "(" + " OR ".join(w for x in words for w in dict.fromkeys((x.capitalize(), x, x.upper()))) + ")"


QUERY = f"_exists_:{F_CVE} AND ({F_SEVERITY}:{_either(KEPT)} OR {F_STATUS}:{_either(GONE)})"


def _iso(dt: datetime) -> str:
    return dt.replace(microsecond=0).isoformat() + "Z"


def _parse(v) -> datetime | None:
    from datetime import timezone
    try:
        t = datetime.fromisoformat(str(v or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return t.astimezone(timezone.utc).replace(tzinfo=None) if t.tzinfo else t


def changes(rows: list[dict], agent_field: str) -> list[dict]:
    """The events as steps to apply, oldest first: {gone, host, ip, cve, package, severity, at}. Pure."""
    out = []
    for r in rows:
        host, cve = str(r.get(agent_field) or "").strip(), str(r.get(F_CVE) or "").strip().upper()
        at = _parse(r.get("timestamp"))
        if not host or not cve or at is None:
            continue
        gone = str(r.get(F_STATUS) or "").strip().lower() in GONE
        sev = KEPT.get(str(r.get(F_SEVERITY) or "").strip().lower())
        if not gone and sev is None:
            continue
        out.append({"gone": gone, "host": host[:255], "ip": str(r.get("agent_ip") or "").strip()[:45], "cve": cve[:40],
                    "package": str(r.get(F_PACKAGE) or "").strip()[:200], "severity": sev or "", "at": at})
    out.sort(key=lambda c: c["at"])
    return out


async def read(db, server: str, fetch_rows, now: datetime, agent_field: str = "agent_name", exclude: str = "") -> int:
    """Read on from the last event, apply, remember how far. Returns the queries sent."""
    from glogarch.security.engine import build_query
    st = db.vuln_state(server) or {}
    cursor = _parse(st.get("cursor"))
    if cursor is None:
        frm = now - timedelta(days=FIRST_DAYS)
    else:
        frm = cursor if st.get("behind") else cursor - timedelta(minutes=OVERLAP_MINUTES)
    fields = ["timestamp", agent_field, "agent_ip", F_CVE, F_SEVERITY, F_STATUS, F_PACKAGE]
    rows, cut, sent = await fetch_rows(build_query(QUERY, "", exclude), fields, frm, now, MAX_EVENTS)
    upto = now
    if cut:
        upto = max((t for t in (_parse(r.get("timestamp")) for r in rows) if t), default=now)
        if upto.replace(microsecond=0) <= frm.replace(microsecond=0):
            # more events in one second than one run reads: go on after it rather than stand still
            upto = frm + timedelta(seconds=1)
            log.warning("More vulnerability events in one second than one run reads", server=server, at=_iso(frm))
    db.apply_vulns(server, changes(rows, agent_field), cursor=_iso(upto), behind=cut,
                   since=st.get("since") or _iso(frm), now=now)
    return sent


class HostVulns:
    """Vulnerabilities by host name or address. Pure."""

    def __init__(self, rows: list[dict], inv=None):
        self._inv = inv
        self._host: dict[str, dict] = {}
        self._short: dict[str, dict | None] = {}
        self._ip: dict[str, dict | None] = {}
        for r in rows:
            h = {"host": r["host"], "critical": int(r["critical"]), "high": int(r["high"])}
            self._host[r["host"].lower()] = h
            s = r["host"].lower().split(".")[0]
            # two hosts behind one short name or address: it says which host for neither
            self._short[s] = h if s not in self._short else None
            if r.get("ip"):
                self._ip[r["ip"]] = h if r["ip"] not in self._ip else None

    def __bool__(self) -> bool:
        return bool(self._host)

    def of(self, entity: str) -> dict | None:
        import ipaddress
        v = str(entity or "").strip().lower()
        if not v:
            return None
        try:
            ipaddress.ip_address(v)
        except ValueError:
            return self._host.get(v) or self._short.get(v.split(".")[0])
        hit = self._ip.get(v)
        if hit is None and self._inv is not None:
            a = self._inv.agent("ip", v)
            hit = self._host.get(a["name"].lower()) if a and a["name"] else None
        return hit


def host_vulns(settings, db, inv=None) -> HostVulns | None:
    """None while the switch is off or nothing was read yet."""
    cfg = settings.security
    if not getattr(cfg, "use_wazuh_vulns", False):
        return None
    try:
        server = settings.get_server(cfg.server or None).name
    except ValueError:
        return None
    if inv is None:
        from glogarch.integrations.ipam_assets import inventory
        inv = inventory(settings, db)
    hv = HostVulns(db.vuln_hosts(server), inv)
    return hv if hv else None
