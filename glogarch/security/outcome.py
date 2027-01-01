# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Did the attack get anywhere? (1.66)

A site on the internet is probed all day. A detection says that somebody tried; what an administrator
needs to know is whether anything came of it, and most of the time the records already say so: the web
server answered every request with a redirect or a refusal, the firewall dropped the connection, no
login from that address succeeded, nothing inside contacted it. This reads those records and stores
the answer with the finding as `metrics.outcome`:

  result   stopped   every attempt was refused by the WAF or the firewall
           no_sign   the records that would show a success were looked at and show none
           look      something got an answer or got in: `basis` says what, a person should look
           unknown   the records that would show it are not there
  basis    what the result rests on, see BASIS
  codes    web answers by status code; ok_paths = what was answered 200-299 or 500, most first
  logins   accounts that signed in from the address
  inside   inside hosts that opened a connection to the address
  firewall connections of the address the firewall refused / let through
  shared   the address stands for many people (content delivery network, public DNS server)
  since, until   the time the records were read for, without a gap (1.68): a run reads its own window only,
           and looks at a limited number of findings, so an incident that lasted for days can have an
           outcome for a part of it. `covers()` says whether it is the whole of it
  tried    a later look-up could not read all of it, so it is not asked again: "part" = it lasted longer
           than a look-up reads, or its first records are deleted; "none" = nobody outside to look up

`no_sign` is what the records show, not proof that nothing happened, and every text says so.
It only reads, never changes a severity and never closes anything.

Pure with respect to I/O: `fetch_groups` is the engine's aggregation function. Cost per run: at most
two queries for each of MAX_FINDINGS findings, plus one login query per address field, one that asks
whether logins are recorded at all, and two on the connections, shared by all findings.
"""
from __future__ import annotations

import ipaddress
from datetime import datetime

from glogarch.security.engine import is_external, lucene_quote
from glogarch.security.fieldmap import FieldMap
from glogarch.security.shared_sources import shared_kind
from glogarch.utils.logging import get_logger

log = get_logger("security.outcome")

RESULTS = ("stopped", "no_sign", "look", "unknown")
# worst last: an incident keeps the worst result of its runs
_RANK = {"stopped": 0, "no_sign": 1, "unknown": 2, "look": 3}
BASIS = ("waf_blocked", "refused", "redirected", "no_answer", "answered", "server_error", "login", "no_login",
         "firewall", "no_contact", "contact_back", "reply")
WEB = ("waf_scanner", "ai_service_probe", "decoy_path")
AUTH = ("auth_bruteforce", "auth_spray", "auth_multi_host")
DETECTORS = (*WEB, *AUTH, "auth_success_after_fail", "ids_alert_passed")
MAX_FINDINGS = 12       # per run, the ones without an incident yet first
MAX_ADDRESSES = 60      # looked up together in the logins and the connections
MAX_PER_FINDING = 5
TOP = 5
_SEV = {"high": 3, "medium": 2, "low": 1}

STOPPED = frozenset(("block", "blocked", "deny", "denied", "drop", "dropped", "reject", "rejected", "refused", "discard",
                     "discarded", "prevented", "reset-both", "reset-client", "reset-server", "drop-icmp"))
PASSED = frozenset(("pass", "passed", "allow", "allowed", "accept", "accepted", "permit", "permitted", "close", "start",
                    "end", "client-rst", "server-rst", "timeout", "ip-conn"))
# the sender's port beside the sender's address, by the name of the address field
SPORT_OF = {"source_ip": "source_port", "srcip": "srcport", "src_ip": "src_port"}
DPORT_OF = {"destination_ip": "destination_port", "dstip": "dstport", "dst_ip": "dst_port"}
REPLY_PORTS = ("53", "123")     # DNS and NTP: a packet FROM them to a high port answers a request from inside
EPHEMERAL = 1024


def _ip(v):
    try:
        return ipaddress.ip_address(str(v or "").strip())
    except ValueError:
        return None


def attackers(f: dict, own, nets) -> list[str]:
    """The external addresses a finding is about, most events first; never the site's own."""
    ent = _ip(f.get("entity"))
    if ent is not None:
        rows = [str(ent)]
    else:
        ctx = (f.get("metrics") or {}).get("context") or {}
        rows = [str(v) for k in ("source_ip", "client_ip") for v, _ in ctx.get(k) or []]
    out = []
    for v in rows:
        a = _ip(v)
        if a is None or is_external(str(a), nets) is not True or (own and own.has(a)) or str(a) in out:
            continue
        out.append(str(a))
    return out[:MAX_PER_FINDING]


def _any(field: str, values) -> str:
    return f"{field}:({' OR '.join(lucene_quote(str(v)) for v in values)})"


def worse(old: dict | None, new: dict | None) -> dict | None:
    """The outcome an incident keeps when another run looked again: the worst of the two. A quiet
    second hour does not take back that something was answered in the first."""
    if not old:
        return new
    if not new:
        return old
    a, b = _RANK.get(old.get("result"), 2), _RANK.get(new.get("result"), 2)
    if a == b == _RANK["look"]:
        return {**old, **new, "basis": list(dict.fromkeys([*(new.get("basis") or []), *(old.get("basis") or [])]))}
    return new if b >= a else old


def covers(inc: dict) -> bool:
    """The outcome was read for the whole time the incident lasted. One stored before 1.68 does not say."""
    o = (inc.get("metrics") or {}).get("outcome") or {}
    return bool(o.get("since") and o.get("until")) and o["since"] <= str(inc.get("first_seen") or "") \
        and o["until"] >= str(inc.get("last_seen") or "")


def unread(inc: dict) -> bool:
    """Looking it up can still say something: no outcome, or one for a part of the time. Something to look
    at stays that, whatever the rest shows."""
    o = (inc.get("metrics") or {}).get("outcome") or {}
    return inc.get("detector") in DETECTORS and o.get("result") != "look" and not o.get("tried") and not covers(inc)


def merge_run(old: dict | None, new: dict | None) -> dict | None:
    """The outcome after another run saw the incident again. A run that did not look, and time between two
    runs that neither of them read, end what is known without a gap."""
    if not old or not new:
        out = dict(old or new or {})
        if out.get("tried") == "part":
            del out["tried"]
        return out or None
    out = {k: v for k, v in worse(old, new).items() if k not in ("since", "until", "tried")}
    if new.get("since") and new.get("until"):
        joined = old.get("since") and old.get("until") and new["since"] <= old["until"]
        out["since"] = min(old["since"], new["since"]) if joined else new["since"]
        out["until"] = max(old["until"], new["until"]) if joined else new["until"]
        if joined and old.get("tried") == "part":
            out["tried"] = "part"
    return out


def merge_lookup(old: dict | None, new: dict) -> dict:
    """The outcome after a look-up (campaign.check_outcomes): the worse result, and the time this one read."""
    out = {k: v for k, v in (worse(old, new) or {}).items() if k not in ("since", "until", "tried")}
    return {**out, **{k: new[k] for k in ("since", "until", "tried") if new.get(k)}}


def turned(old: dict | None, new: dict | None) -> bool:
    """The attack was answered or let in now, and was not before: worth a notification of its own."""
    return bool(old) and old.get("result") != "look" and bool(new) and new.get("result") == "look"


def by_class(codes: dict[str, int]) -> dict[str, int]:
    out: dict[str, int] = {}
    for c, n in codes.items():
        k = f"{c[0]}xx" if len(c) == 3 and c.isdigit() and c[0] in "12345" else "other"
        out[k] = out.get(k, 0) + n
    return out


def _succeeded(code: str) -> bool:
    """An answer worth looking at: content was sent, or the application itself broke on the request.
    502-504 come from a gateway in front of it and say nothing about the request."""
    return code[:1] == "2" or code == "500"


def judge_web(m: dict, codes: dict[str, int]) -> tuple[str, list[str]]:
    if int(m.get("blocked") or 0) and not int(m.get("passed") or 0):
        return "stopped", ["waf_blocked"]
    codes = {c: n for c, n in codes.items() if len(c) == 3 and c.isdigit()}
    if not codes:
        return "unknown", []
    basis = []
    if any(c[0] == "2" for c in codes):
        basis.append("answered")
    if "500" in codes:
        basis.append("server_error")
    if basis:
        return "look", basis
    if any(c[0] == "4" for c in codes):
        basis.append("refused")
    if any(c[0] in "13" for c in codes):
        basis.append("redirected")
    if any(c[0] == "5" for c in codes):
        basis.append("no_answer")
    return "no_sign", basis


async def add_outcome(fetch_groups, findings: list[dict], fm: FieldMap, own, nets,
                      time_from: datetime, time_to: datetime, errors: list[str] | None = None,
                      known: set[tuple[str, str]] | None = None, *, known_fields=None, most: int = MAX_FINDINGS) -> int:
    """Adds `metrics.outcome` to up to `most` findings. Runs after `add_context` (an IDS
    alert's sources come from there). A failed query leaves its part out and the result says no more
    than what the others show. Returns the number of queries sent."""
    sent = 0

    async def ask(what, query, fields, limits):
        nonlocal sent
        sent += 1
        try:
            return await fetch_groups(query, fields, time_from, time_to, limits)
        except Exception as e:
            if errors is not None:
                errors.append(f"outcome/{what}: {str(e)[:200]}")
            return None

    known = known or set()
    for f in findings:
        # inside the site: the order of the logins says enough (logins.py), nothing to look up
        if f.get("detector") == "auth_success_after_fail" and (f.get("metrics") or {}).get("login_kind") in ("guessed", "spray"):
            f["metrics"]["outcome"] = {"result": "look", "basis": ["login"]}
    todo = [f for f in findings if f.get("detector") in DETECTORS and f.get("query")]
    todo.sort(key=lambda f: ((f["detector"], f.get("entity")) in known, -_SEV.get(f.get("severity"), 0),
                             -int((f.get("metrics") or {}).get("count") or 0)))
    todo = [(f, a) for f in todo if (a := attackers(f, own, nets))][:most]
    if not todo:
        return 0
    have = None
    if known_fields is not None:
        try:
            have = set(await known_fields())
        except Exception as e:
            log.info("Field list not read", error=str(e)[:200])

    def there(*names):
        return not have or all(n in have for n in names)

    since, until = (x.strftime("%Y-%m-%dT%H:%M:%SZ") for x in (time_from, time_to))
    addrs = list(dict.fromkeys(a for _, l in todo for a in l))[:MAX_ADDRESSES]
    covered = set(addrs)
    # who signed in from these addresses
    logins: dict[str, dict[str, int]] = {}
    asked_logins = False
    for fld in fm.peer:
        if not there(fld):
            continue
        rows = await ask("logins", f"({fm.q_auth_success}) AND {_any(fld, addrs)}", [fld, fm.account], [len(addrs), TOP])
        if rows is None:
            asked_logins = False
            break
        asked_logins = True
        for (peer, acct), n in rows:
            d = logins.setdefault(str(peer), {})
            d[str(acct)] = max(d.get(str(acct), 0), int(n))
    # "nobody signed in from there" can be said only where successful logins are recorded at all
    logins_seen = bool(logins)
    if asked_logins and not logins_seen:
        logins_seen = bool(await ask("logins", fm.q_auth_success, [fm.account], [1]))
    # what the firewall did with them, and what inside contacted them. An IDS alert or a WAF record can
    # carry the same address fields and is not a connection record
    wall: dict[str, dict[str, int]] = {}
    back: dict[str, dict[str, int]] = {}
    asked_back = False
    not_alerts = f"NOT ({fm.q_ids_passed}) AND NOT ({fm.q_web_attack}) AND NOT {fm.category}:(intrusion_detection OR web_attack)"
    if any(f["detector"] == "ids_alert_passed" for f, _ in todo) and there(fm.net_src, fm.net_dst):
        if there("event_action"):
            for (src, act), n in await ask("connections", f"({fm.q_traffic}) AND {_any(fm.net_src, addrs)} AND {not_alerts}",
                                           [fm.net_src, "event_action"], [len(addrs), 8]) or []:
                a = str(act).strip().lower()
                k = "refused" if a in STOPPED else "passed" if a in PASSED else ""
                if k:
                    d = wall.setdefault(str(src), {"refused": 0, "passed": 0})
                    d[k] += int(n)
        rows = await ask("contacts", f"({fm.q_traffic}) AND {_any(fm.net_dst, addrs)} AND {not_alerts}",
                         [fm.net_dst, fm.net_src], [len(addrs), 10])
        asked_back = rows is not None
        for (dst, src), n in rows or []:
            a = _ip(src)
            if a is not None and (is_external(str(a), nets) is False or (own and own.has(a))):
                back.setdefault(str(dst), {})[str(a)] = int(n)

    for f, mine in todo:
        m = f.setdefault("metrics", {})
        det = f["detector"]
        out: dict = {"result": "unknown", "basis": [], "since": since, "until": until}
        checked = all(a in covered for a in mine)
        who = [[f"{acct} ({a})" if len(mine) > 1 else acct, n] for a in mine for acct, n in (logins.get(a) or {}).items()]
        who.sort(key=lambda x: -x[1])
        shared = {k for a in mine if (k := shared_kind(a))} if all(shared_kind(a) for a in mine) else set()
        if shared:
            out["shared"] = sorted(shared)[0]
        no_login = asked_logins and logins_seen and checked and not who
        if det in WEB:
            codes: dict[str, int] = {}
            q = ""
            if not (int(m.get("blocked") or 0) and not int(m.get("passed") or 0)):
                q = f"({f['query']}) AND NOT ({fm.q_waf_blocked}) AND NOT ({fm.q_waf_normal})"
                for (c,), n in await ask("answers", q, [fm.status], [20]) or []:
                    c = str(c).strip().removesuffix(".0")
                    if c.isdigit():
                        codes[c] = codes.get(c, 0) + int(n)
            out["result"], out["basis"] = judge_web(m, codes)
            if codes:
                out["codes"] = sorted(([c, n] for c, n in codes.items()), key=lambda x: (-x[1], x[0]))
                good = [c for c in codes if _succeeded(c)]
                if good:
                    rows = await ask("paths", f"{q} AND {_any(fm.status, good)}", [fm.uri], [TOP]) or []
                    out["ok_paths"] = [[str(u)[:300], int(n)] for (u,), n in rows if str(u) not in ("", "(Empty Value)")]
        elif det == "auth_success_after_fail":
            out["result"], out["basis"] = "look", ["login"]
        elif det in AUTH:
            if no_login:
                out["result"], out["basis"] = "no_sign", ["no_login"]
        else:
            await _ids(ask, f, fm, mine, wall, back, asked_back, no_login, out, there)
        if who:
            out["logins"] = who[:TOP]
            if "login" not in out["basis"]:
                # somebody signs in from there: the attacker, or a person behind the same address
                out["result"] = "look"
                out["basis"] = ["login", *out["basis"]]
        elif no_login and det in WEB and out["result"] == "no_sign":
            out["basis"].append("no_login")
        m["outcome"] = out
    return sent


async def _ids(ask, f, fm, mine, wall, back, asked_back, no_login, out, there) -> None:
    """An IDS alert: was it an answer to a request from inside, was it refused, did inside call back?"""
    sport, dport = SPORT_OF.get(fm.ids_peer), DPORT_OF.get(fm.net_dst)
    reply = False
    if sport and dport and there(sport, dport):
        rows = await ask("ports", f"({f['query']}) AND {_any(fm.ids_peer, mine)}", [sport, dport], [5, 5]) or []
        ports = [(str(a), str(b)) for (a, b), n in rows if str(a).isdigit() and str(b).isdigit()]
        reply = bool(ports) and all(a in REPLY_PORTS and int(b) >= EPHEMERAL for a, b in ports)
    refused = sum((wall.get(a) or {}).get("refused", 0) for a in mine)
    passed = sum((wall.get(a) or {}).get("passed", 0) for a in mine)
    if refused or passed:
        out["firewall"] = {"refused": refused, "passed": passed}
    inside: dict[str, int] = {}
    for a in mine:
        if not shared_kind(a):
            for h, n in (back.get(a) or {}).items():
                inside[h] = inside.get(h, 0) + n
    if reply:
        out["result"], out["basis"] = "no_sign", ["reply"]
        return
    if inside:
        out["inside"] = sorted(([h, n] for h, n in inside.items()), key=lambda x: (-x[1], x[0]))[:TOP]
        out["result"], out["basis"] = "look", ["contact_back"]
        return
    # every address of the alert was refused by the firewall and none let through
    if refused and not passed and all((wall.get(a) or {}).get("refused") for a in mine):
        out["result"], out["basis"] = "stopped", ["firewall"]
        return
    # "nothing inside contacted it" means something only where connections are recorded at all
    if no_login and asked_back and (wall or back):
        out["result"], out["basis"] = "no_sign", ["no_contact", "no_login"]


def text_for_ai(o: dict | None) -> str:
    """One sentence for the model; '' when nothing was found out."""
    return {
        "stopped": "Every attempt was refused by the WAF or the firewall.",
        "no_sign": "The records that would show a success were checked and show none.",
        "look": "Something was answered or let in; metrics.outcome says what.",
        "unknown": "The records that would show whether it succeeded are not available.",
    }.get((o or {}).get("result", ""), "")
