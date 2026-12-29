# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Running a look back over the archives (security/retro.py): one at a time, results kept, and what the
automatic one after a list refresh reports as incidents (added 1.53)."""
from __future__ import annotations

import asyncio
import threading
import time
from datetime import datetime

from glogarch.archive.index_builder import exporting, index_of
from glogarch.security import retro as R
from glogarch.security.fieldmap import FieldMap
from glogarch.utils.logging import get_logger

log = get_logger("security.retro")

DETECTOR = "archive_lookback"
MAX_REPORTED = 5000          # (address of this site, listed address) pairs remembered between runs
MAX_HOSTS = 50               # incidents of one run
_lock = threading.Lock()
_current: R.LookBack | None = None


class Busy(RuntimeError):
    pass


class NotReady(ValueError):
    pass


def current() -> R.LookBack | None:
    return _current


def _give_way() -> None:
    """The same disk as archiving, and archiving comes first."""
    if exporting():
        time.sleep(0.25)


def start(settings, db, lb: R.LookBack, wait: bool = False) -> R.LookBack:
    global _current
    server = settings.get_server(settings.security.server or None).name
    if not index_of(settings).exists():
        raise NotReady("The archive index is empty: turn it on first and let it read the archives")
    with _lock:
        if _current is not None and _current.status == "running":
            raise Busy("A look back is already running")
        _current = lb
    lb.server = server
    th = threading.Thread(target=_work, args=(settings, db, lb), name="retro", daemon=True)
    th.start()
    if wait:
        th.join()
    return lb


def start_values(settings, db, text: str, by: str) -> R.LookBack:
    return start(settings, db, R.LookBack("values", R.parse_values(text), by=by))


def start_feeds(settings, db, by: str, wait: bool = False) -> R.LookBack:
    from glogarch.security.threat_intel import matcher_for
    m = matcher_for(settings, db)
    if not m:
        raise NotReady("No threat-intelligence list is enabled and downloaded")
    return start(settings, db, R.LookBack("feeds", R.Wanted(matcher=m), by=by), wait=wait)


def _work(settings, db, lb: R.LookBack) -> None:
    try:
        fm = FieldMap.from_config(settings.security.field_map)
        res = R.run(lb, index_of(settings), db.list_archives_for_search(), src_fields=(fm.net_src, *fm.peer, fm.dns_client),
                    account_fields=(fm.account,), yield_cb=_give_way)
        lb.result = res
        if lb.mode == "feeds" and not res["cancelled"]:
            last = db.last_retro("feeds")
            before = (last or {}).get("result", {}).get("reported", {})
            old = {v["value"] for v in last["result"]["values"]} if last else set()
            for v in res["values"]:
                v["new"] = bool(last) and v["value"] not in old
            res["reported"] = before
            if not lb.by:                       # the automatic one: nobody is looking at the page
                res["reported"], res["incidents"] = asyncio.run(_report(settings, db, lb.server, res, before))
        db.save_retro(lb.mode, lb.by, lb.wanted.asked, res)
        lb.status = "cancelled" if res["cancelled"] else "done"
    except Exception as e:
        log.warning("Look back failed", mode=lb.mode, error=str(e))
        lb.error, lb.status = str(e)[:400] or type(e).__name__, "error"


def hosts_to_report(res: dict, reported: dict[str, str], internal) -> tuple[list[dict], dict[str, str]]:
    """One finding per address of this site that contacted a listed address since it was last reported."""
    hosts: dict[str, dict] = {}
    seen = dict(reported)
    for v in res["values"]:
        for src, n, allowed, last in v["sources"]:
            key = f"{src}|{v['value']}"
            if not internal(src) or last <= seen.get(key, ""):
                continue
            seen[key] = last
            h = hosts.setdefault(src, {"count": 0, "allowed": 0, "listed": [], "last": ""})
            h["count"] += n
            h["allowed"] += allowed
            h["last"] = max(h["last"], last)
            h["listed"].append(v["value"])
    if len(seen) > MAX_REPORTED:
        seen = dict(sorted(seen.items(), key=lambda kv: kv[1])[-MAX_REPORTED:])
    ranked = sorted(hosts.items(), key=lambda kv: (-(kv[1]["allowed"] > 0), -kv[1]["count"], kv[0]))
    return [{"host": h, **d} for h, d in ranked], seen


def _query(fm, host: str, listed: list[str], kinds: dict[str, str]) -> str:
    """The search in Graylog behind one finding."""
    ips = [f'"{x}"' for x in listed if kinds.get(x) == "ip"][:5]
    where = [f"{fm.net_dst}:({' OR '.join(ips)})"] if ips else []
    if any(kinds.get(x) == "domain" for x in listed):
        where.append(f"_exists_:{fm.dns_name}")
    return f'{fm.net_src}:"{host}"' + (f" AND ({' OR '.join(where)})" if len(where) > 1 else "".join(f" AND {w}" for w in where))


async def _report(settings, db, server: str, res: dict, before: dict) -> tuple[dict, int]:
    from glogarch.security.engine import is_external
    from glogarch.security.runner import _ipam_nets, notify_decision
    from glogarch.security.suppress import split_suppressions
    cfg = settings.security
    nets = _ipam_nets(settings, db)
    hosts, seen = hosts_to_report(res, before, lambda v: is_external(v, nets) is False)
    fm = FieldMap.from_config(cfg.field_map)
    kinds = {v["value"]: v["kind"] for v in res["values"]}
    findings = [{"detector": DETECTOR, "entity": h["host"], "entity_field": fm.net_src, "external": False,
                 "severity": "high" if h["allowed"] else "medium",
                 "metrics": {"count": h["count"], "allowed_contacts": h["allowed"], "listed": h["listed"][:5],
                             "listed_total": len(h["listed"]), "last_contact": h["last"]},
                 "query": _query(fm, h["host"], h["listed"], kinds)}
                for h in hosts[:MAX_HOSTS]]
    if len(hosts) > MAX_HOSTS:
        log.warning("More hosts contacted listed addresses than are reported at once", hosts=len(hosts), reported=MAX_HOSTS)
    now = datetime.utcnow()
    findings, hits, _ = split_suppressions(findings, server, db.list_suppressions(), now)
    db.record_suppression_hits(hits, now)
    if not findings:
        return seen, 0
    changes = db.apply_security_findings(server, findings, now, reopen_hours=cfg.reopen_hours,
                                         new_days=cfg.new_days, learning=False)
    tell, sev = [], {}
    for f, ch in zip(findings, changes):
        if notify_decision(ch, cfg.notify_min_severity, now, cfg.renotify_hours):
            tell.append({**f, "id": ch["id"], "change": ch["change"], "severity": ch["severity"], "is_new": ch["change"] == "new"})
            sev[ch["id"]] = ch["severity"]
    if tell:
        try:
            from glogarch.notify.sender import notify_security_incidents
            await notify_security_incidents(tell, server, int(cfg.window_minutes))
            db.mark_security_notified(list(sev), sev, now)
        except Exception as e:          # the incidents are recorded either way
            log.warning("Security notification failed", error=str(e))
    return seen, len(findings)
