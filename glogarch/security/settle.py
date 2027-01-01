# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Closing the incidents that are over (added 1.68).

An incident is continued for `reopen_hours`; after that a new sighting opens another one and the old one
is never touched again. Without this they all stay open until somebody closes them one by one, and the
list of what is open stops saying what needs a person.

`plan` names, among ALL open incidents, the ones with a reason to close them, and the reason:

  no_success      an attack whose records were read for its whole time and show nothing came of it
  superseded      the same detection of the same subject is open as a newer incident, at least as severe,
                  that saw every address, account and host of the older one. No quiet days are needed for
                  this one, only that the older incident is not continued any more (reopen_hours)
  usual_network   a login from new addresses, all in networks the account was already using (usual_network.py)
  back_to_normal  an unusual amount of messages: still sending, and no longer unusual for days
  sending_again   a host that had stopped sending: messages from it are being counted again

Everything else stays for a person: what has something to look at, what the AI found to have succeeded,
what a person marked, opened again or put into an investigation, and what no record can speak for. An
incident is not forgotten when it is closed: seen again, it opens a new one, and the risk score keeps it.

A person closes them from the list (with the reasons), or `run_auto` does after each analysis when the
setting is on (OFF by default), in the name "auto"; either can be taken back (db.unsettle_batch).
"""
from __future__ import annotations

from datetime import datetime, timedelta

from glogarch.security import campaign
from glogarch.security.detectors import DETECTORS, rule_title, sev_rank
from glogarch.security.outcome import DETECTORS as WITH_OUTCOME, covers, unread
from glogarch.security.usual_network import network_of, usual_networks
from glogarch.utils.logging import get_logger

log = get_logger("security.settle")

REASONS = ("no_success", "superseded", "usual_network", "back_to_normal", "sending_again")
AUTO = "auto"                   # status_by of the ones closed by themselves
DAYS_MIN, DAYS_MAX = 3, 90
RUN_WITHIN_HOURS = 24           # an analysis that does not run says nothing about what is over
SEEN = ("new_sources", "new_hosts", "new_destinations", "places", "destinations", "listed")     # metrics that name what was seen
LOOKUPS_PER_RUN = 6             # incidents whose outcome one run looks up, each a few searches
_DEF = {d.id: d for d in DETECTORS}


def clamp_days(v) -> int:
    return max(DAYS_MIN, min(int(v), DAYS_MAX))


def seen_in(inc: dict) -> set[tuple[str, str]]:
    """Who and what an incident saw besides its entity: addresses, accounts, hosts. The decoy that two
    visitors touched, or the account that signed in from two places, is the same entity both times."""
    m = inc.get("metrics") or {}
    out = {(k, str(v)) for k in SEEN for v in m.get(k) or []}
    for role, rows in (m.get("context") or {}).items():
        if role in ("source_ip", "user_name", "source", "destination_ip"):
            out |= {(role, str(r[0])) for r in rows or [] if r}
    return out


def _on(cfg, detector: str) -> bool:
    return bool((cfg.detectors.get(detector) or {}).get("enabled", _DEF[detector].default_enabled))


def _analysed(db, now: datetime) -> set[str]:
    """The servers with an analysis that worked lately."""
    from glogarch.core.database import _dt_to_str
    since = _dt_to_str(now - timedelta(hours=RUN_WITHIN_HOURS))
    return {r["server"] for r in db.list_security_runs(limit=500)
            if r["status"] in ("ok", "partial") and str(r.get("finished_at") or "") >= since}


def plan(db, settings, now: datetime | None = None) -> dict:
    """{"close": [{id, reason, last_seen, ...}], "lookup": [incidents whose result decides], "keep":
    {why: how many}, "open": n, "days": n}. Reads the database only."""
    from glogarch.core.database import _dt_to_str
    from glogarch.security.runner import _ipam_nets, parse_db_ts
    cfg, now = settings.security, now or datetime.utcnow()
    days = clamp_days(cfg.settle_days)
    newer_after = _dt_to_str(now - timedelta(hours=float(cfg.reopen_hours)))
    quiet = _dt_to_str(now - max(timedelta(days=days), timedelta(hours=float(cfg.reopen_hours))))
    rows = db.open_security_incidents()
    ids = [r["id"] for r in rows]
    verdicts = db.latest_security_verdicts(ids)
    in_case = {i for i, cs in db.cases_for_incidents(ids).items() if any(c["status"] != "closed" for c in cs)}
    analysed = _analysed(db, now)
    over = campaign.overview(db, settings, nets=_ipam_nets(settings, db), rows=rows)
    no_success = set(campaign.closable_ids(over["attackers"], most=None))
    counted: dict[tuple, set[str]] = {}

    def sending(inc, since: datetime) -> bool:
        k = (inc["server"], inc["entity_field"], since)
        if k not in counted:
            counted[k] = db.sending_since(*k)
        return inc["entity"] in counted[k]

    def places_known(inc, seen: datetime) -> bool:
        src = (inc.get("metrics") or {}).get("new_sources") or []
        # 5 = the most that was stored before 1.68, 20 = since: there may be more of them
        return inc["severity"] != "high" and len(src) not in (0, 5) and len(src) < 20 and all(map(network_of, src)) \
            and bool(usual_networks(db, inc["server"], inc["entity"], src, parse_db_ts(inc["first_seen"]) or seen))

    def held(inc) -> str:
        """Why nobody but a person closes it, whatever became of it."""
        v = verdicts.get(inc["id"]) or {}
        if inc["status"] != "open" or inc.get("status_by") or inc["id"] in in_case:
            return "marked"
        if ((inc.get("metrics") or {}).get("outcome") or {}).get("result") == "look" or v.get("outcome") == "succeeded":
            return "look"
        return "" if inc["server"] in analysed and settings.has_server(inc["server"]) else "stopped"

    close, lookup, keep = {}, [], {}
    left = []                       # still open after the first three reasons, for the last one
    for inc in rows:
        why, iid = held(inc), inc["id"]
        verdict = (verdicts.get(iid) or {}).get("verdict") or ""
        if why:
            keep[why] = keep.get(why, 0) + 1
        elif inc["last_seen"] < quiet:
            seen = parse_db_ts(inc["last_seen"])
            if iid in no_success:
                close[iid] = "no_success"
            elif verdict in ("malicious", "suspicious"):
                pass
            elif inc["detector"] == "account_new_source" and seen and places_known(inc, seen):
                close[iid] = "usual_network"
            elif inc["detector"] == "volume_anomaly" and _on(cfg, "volume_anomaly") \
                    and sending(inc, (now - timedelta(days=1)).replace(minute=0, second=0, microsecond=0)):
                close[iid] = "back_to_normal"
            elif inc["detector"] == "source_silent" and seen and sending(inc, seen + timedelta(hours=1)):
                close[iid] = "sending_again"
        if iid not in close:
            left.append((inc, why))
    # the newest of a subject first: what stays open after it may stand for an older one
    stays: dict[tuple, list[dict]] = {}
    newer: dict[int, int] = {}
    for inc, why in sorted(left, key=lambda x: (x[0]["last_seen"], x[0]["id"]), reverse=True):
        key, m = (inc["server"], inc["detector"], inc["entity"]), inc.get("metrics") or {}
        by = None
        if not why and inc["last_seen"] < newer_after and (verdicts.get(inc["id"]) or {}).get("verdict") != "malicious":
            by = next((n for n in stays.get(key, []) if sev_rank(n["severity"]) >= sev_rank(inc["severity"])
                       and n["first_seen"] > inc["last_seen"]), None)
            # somebody or somewhere else: that one still has to be looked at. An attack whose own records
            # were read to the end was looked at already.
            if by and not (inc["detector"] in WITH_OUTCOME and covers(inc)) and not seen_in(inc) <= seen_in(by):
                by = None
        if (by or inc["last_seen"] < quiet) and not why and unread(inc):
            lookup.append(inc)      # its result decides, so that is read first
        elif by and (inc["detector"] not in WITH_OUTCOME or covers(inc) or (m.get("outcome") or {}).get("tried") == "none"):
            close[inc["id"]], newer[inc["id"]] = "superseded", by["id"]
            continue
        elif not why:
            k = "person" if inc["last_seen"] < quiet else "recent"
            keep[k] = keep.get(k, 0) + 1
        stays.setdefault(key, []).append(inc)
    if lookup:
        keep["unread"] = len(lookup)
    return {"open": len(rows), "days": days, "keep": keep, "lookup": lookup, "close": [
        {"id": r["id"], "reason": close[r["id"]], "newer": newer.get(r["id"]), "last_seen": r["last_seen"],
         "first_seen": r["first_seen"], "server": r["server"], "detector": r["detector"],
         "title": rule_title(r["detector"], r.get("metrics")), "entity": r["entity"], "severity": r["severity"]}
        for r in reversed(rows) if r["id"] in close]}


def settle(db, items: list[dict], username: str, now: datetime | None = None) -> list[int]:
    """Closes items of a plan. One that was seen again or changed by somebody since stays."""
    return db.settle_incidents([(i["id"], i["reason"], i["last_seen"]) for i in items], username,
                               now or datetime.utcnow())


def audit_text(items: list[dict], done: list[int]) -> str:
    was = {i["id"]: i["reason"] for i in items}
    n = {r: sum(1 for i in done if was[i] == r) for r in REASONS}
    return (f"incidents={len(done)} " + " ".join(f"{r}={c}" for r, c in n.items() if c)
            + f" ids={','.join(map(str, done))}")[:900]


async def run_auto(settings, db, now: datetime | None = None) -> int:
    """After an analysis, with the setting on: looks up a few missing results, then closes what is over."""
    if not settings.security.settle_auto:
        return 0
    now = now or datetime.utcnow()
    p = plan(db, settings, now)
    if p["lookup"]:
        todo = p["lookup"]
        k = now.hour % len(todo)    # one that cannot be read must not hold up the others for ever
        r = await campaign.check_outcomes(settings, db, (todo[k:] + todo[:k])[:LOOKUPS_PER_RUN])
        if r["errors"]:
            log.warning("Results of older incidents not all read", errors=r["errors"][:2])
        p = plan(db, settings, now)
    done = settle(db, p["close"], AUTO, now)
    if done:
        db.audit("security_incidents_settled", audit_text(p["close"], done), username="scheduler")
        log.info("Incidents that are over were closed", closed=len(done), open=p["open"] - len(done))
    return len(done)
