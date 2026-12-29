# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Behaviour baselines (added 1.52): what an account or an important server usually does.

Counting only, no language model and no training: each analysis run reads one small
aggregation per enabled detection (engine.run_detectors), this module compares it with the
history kept in the local database and then stores it as history. Every finding says what is
different (`metrics`), so a reader can judge it.

* `account_off_hours`: a login at an hour (or on a weekend) the account never used.
* `account_dormant`: a login after DORMANT_DAYS days without one.
* `account_new_host`: a login to a server the account had not used.
* `impossible_travel`: two places too far apart for the time between the logins.
* `new_destination`: an important server (asset list: critical or high) connecting to an
  external network it had not used.
* `service_interactive` (1.58): an account of security.service_accounts logging in at a keyboard
  or over remote desktop. No history: such an account is not meant to do it at all.
* `account_first_admin` (1.58): an account using administrator rights without having used them
  in the last ADMIN_MEMORY_DAYS days.

All are off by default and say nothing until enough history exists: a detection that starts
by reporting everything as new only teaches people to ignore it. What a run sees becomes
history, so a changed habit is reported once, not every day.
"""

from __future__ import annotations

import ipaddress
import math
import re
from datetime import date, datetime, timedelta, timezone

from glogarch.security.engine import build_query, is_external, lucene_quote
from glogarch.utils.logging import get_logger

log = get_logger("security.baseline")

# account_off_hours
HOURS_DAYS = 35              # history looked at
MIN_ACTIVE_DAYS = 10         # days with a login the account needs
MIN_SPAN_DAYS = 14           # between its first and last active day
MAX_WINDOW_MINUTES = 180     # a longer window says too little about the hour
# account_dormant
DORMANT_DAYS = 30
MIN_OBSERVED_DAYS = 20       # of the last DORMANT_DAYS days, days the logins were read
# account_new_host
HOST_LEARN_DAYS = 14
HOST_MEMORY_DAYS = 90
# impossible_travel
GEO_LEARN_DAYS = 7
GEO_MEMORY_DAYS = 30
GEO_NEW_HOURS = 24           # one of the two places must be this new to the account
MIN_KM = 500                 # GeoIP places a network, not a person
MIN_KMH = 1000               # faster than an airliner
# new_destination
DEST_LEARN_DAYS = 7
DEST_MEMORY_DAYS = 30
MAX_DEST_PER_RUN = 100       # more external networks than this in one run: a server that answers
MAX_DEST_KNOWN = 500         # the internet has no list of usual destinations
MAX_SOURCES = 200
SMALL_NET = 16               # addresses of a small network in the asset list are taken one by one

# account_first_admin
ADMIN_LEARN_DAYS = 14
ADMIN_MEMORY_DAYS = 90
ADMIN_GAP_DAYS = 7           # not watched for longer than this: learn again
_BUILT_IN = re.compile(r"(system|local service|network service|anonymous logon|dwm-\d+|umfd-\d+)", re.I)

KIND_LOGIN, KIND_HOST, KIND_GEO, KIND_DEST, KIND_ADMIN = "login", "host", "geo", "dest", "admin"
_IMPORTANT = ("critical", "high")


def network_of(value: str):
    """The network an asset row names; None when it does not read as one."""
    try:
        return ipaddress.ip_network(value)
    except ValueError as e:
        log.debug("Asset network does not parse", value=value, error=str(e))
        return None


def critical_sources(assets: list[dict]) -> list[str]:
    """Addresses the site rated critical or high (small networks address by address)."""
    out: dict[str, None] = {}
    for a in assets:
        if a.get("criticality") not in _IMPORTANT:
            continue
        val = str(a.get("value") or "")
        if a.get("kind") == "ip":
            out[val] = None
        elif a.get("kind") == "cidr":
            net = network_of(val)
            if net is not None and net.num_addresses <= SMALL_NET:
                out.update(dict.fromkeys(str(x) for x in net))
    return list(out)[:MAX_SOURCES]


# --- small pure helpers -----------------------------------------------------------

def _local(now: datetime) -> datetime:
    """Naive UTC -> the server's local time (what "02:30" means to the people here)."""
    return now.replace(tzinfo=timezone.utc).astimezone()


def window_hours(t_from: datetime, now: datetime) -> list[tuple[str, int]]:
    """(local day, local hour) of every clock hour the window touches."""
    out: dict[tuple[str, int], None] = {}
    t = t_from
    while t < now:
        loc = _local(t)
        out[(loc.strftime("%Y-%m-%d"), loc.hour)] = None
        t += timedelta(minutes=5)
    if not out:
        loc = _local(now)
        out[(loc.strftime("%Y-%m-%d"), loc.hour)] = None
    return list(out)


def hours_text(mask: int) -> str:
    """0b...: "08-18, 21" (each number is a clock hour)."""
    hrs = [h for h in range(24) if mask >> h & 1]
    parts, i = [], 0
    while i < len(hrs):
        j = i
        while j + 1 < len(hrs) and hrs[j + 1] == hrs[j] + 1:
            j += 1
        parts.append(f"{hrs[i]:02d}" if i == j else f"{hrs[i]:02d}-{hrs[j]:02d}")
        i = j + 1
    return ", ".join(parts)


def _day(s: str) -> date:
    return date.fromisoformat(s)


def near(mask: int, hour: int) -> bool:
    """The hour or one next to it is in the mask (23 and 0 are neighbours)."""
    return any(mask >> ((hour + d) % 24) & 1 for d in (-1, 0, 1))


def parse_place(value: str) -> tuple[float, float] | None:
    """Graylog's GeoIP "lat,long"."""
    try:
        lat, lon = (float(x) for x in str(value).split(","))
    except ValueError:
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
        return None                          # 0,0 is what a database without the address says
    return lat, lon


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371.0 * 2 * math.asin(min(1.0, math.sqrt(h)))


def dest_network(value: str) -> str | None:
    """203.0.113.7 -> 203.0.113.0/24 (IPv6: /48): a service changes its address within it."""
    try:
        ip = ipaddress.ip_address(str(value).strip())
    except ValueError:
        return None
    return str(ipaddress.ip_network(f"{ip}/{24 if ip.version == 4 else 48}", strict=False))


def _finding(detector: str, entity: str, field: str, sev: str, metrics: dict, external, query: str) -> dict:
    return {"detector": detector, "entity": entity, "entity_field": field, "severity": sev,
            "metrics": metrics, "external": external, "query": query}


# --- decisions: each reads the history BEFORE this run is recorded --------------------

def off_hours(db, server: str, rows, t_from: datetime, now: datetime, *, fm, min_count: int = 1,
              exclude: str = "") -> list[dict]:
    hours = window_hours(t_from, now)
    today = {d for d, _ in hours}
    hist = db.account_days(server, sorted({k[0] for k, _ in rows}), _local(now) - timedelta(days=HOURS_DAYS))
    seen_weekend = db.account_weekend_days(server, _local(now) - timedelta(days=HOURS_DAYS))
    start, end = _local(t_from), _local(now)
    out = []
    for (acct,), n in rows:
        if n < min_count:
            continue
        days = hist.get(acct) or {}
        past = {d: m for d, m in days.items() if d not in today}
        if len(past) < MIN_ACTIVE_DAYS:
            continue
        if (_day(max(past)) - _day(min(past))).days < MIN_SPAN_DAYS:
            continue
        mask = 0
        for m in days.values():              # today's earlier runs count: reported once
            mask |= m
        m = {"count": n, "off_hours": f"{start:%H:%M}-{end:%H:%M}", "usual_hours": hours_text(mask),
             "active_days": len(past)}
        odd = not any(near(mask, h) for _, h in hours)
        weekend = all(_day(d).weekday() >= 5 for d in today) \
            and not any(_day(d).weekday() >= 5 for d in days) and seen_weekend >= 2
        if weekend:
            m["weekend_logins"] = 0
        if odd or weekend:
            out.append(_finding("account_off_hours", acct, fm.account, "low", m, None,
                                build_query(f"{fm.q_auth_success} AND {fm.account}:{lucene_quote(acct)}", exclude)))
    return out


def dormant(db, server: str, rows, now: datetime, *, fm, min_count: int = 1, exclude: str = "") -> list[dict]:
    if db.account_observed_days(server, _local(now) - timedelta(days=DORMANT_DAYS)) < MIN_OBSERVED_DAYS:
        return []                            # not watched long enough to say nobody logged in
    known, _ = db.baseline_history(server, KIND_LOGIN, sorted({k[0] for k, _ in rows}))
    out = []
    for (acct,), n in rows:
        last = known.get((acct, ""))
        if n < min_count or last is None or last[1] > now - timedelta(days=DORMANT_DAYS):
            continue
        out.append(_finding("account_dormant", acct, fm.account, "medium",
                            {"count": n, "idle_days": (now - last[1]).days,
                             "last_login": _local(last[1]).strftime("%Y-%m-%d %H:%M")}, None,
                            build_query(f"{fm.q_auth_success} AND {fm.account}:{lucene_quote(acct)}", exclude)))
    return out


def new_hosts(db, server: str, rows, now: datetime, *, fm, assets: list[dict], min_count: int = 1,
              exclude: str = "") -> list[dict]:
    from glogarch.security.risk import match_asset
    accts, hosts = sorted({k[0] for k, _ in rows}), sorted({k[1] for k, _ in rows})
    known, first = db.baseline_history(server, KIND_HOST, accts)
    host_first = db.baseline_first_b(server, KIND_HOST, hosts)
    learned, memory = now - timedelta(days=HOST_LEARN_DAYS), now - timedelta(days=HOST_MEMORY_DAYS)
    new: dict[str, list[tuple[str, int]]] = {}
    for (acct, host), n in rows:
        f, hf = first.get(acct), host_first.get(host)
        # a server that is itself new here would be "new" to every account that uses it
        if f is None or f > learned or hf is None or hf > learned:
            continue
        last = known.get((acct, host))
        if last is None or last[1] < memory:
            new.setdefault(acct, []).append((host, n))
    out = []
    for acct, items in new.items():
        total = sum(n for _, n in items)
        if total < min_count:
            continue
        items.sort(key=lambda x: -x[1])
        important = any((match_asset(h, assets) or {}).get("criticality") in _IMPORTANT for h, _ in items)
        ors = " OR ".join(lucene_quote(h) for h, _ in items[:20])
        out.append(_finding("account_new_host", acct, fm.account, "medium" if important else "low",
                            {"count": total, "new_hosts": [h for h, _ in items[:5]],
                             "known_hosts": sum(1 for (a, _), v in known.items() if a == acct and v[1] >= memory)},
                            None, build_query(f"{fm.q_auth_success} AND {fm.account}:{lucene_quote(acct)} "
                                              f"AND {fm.host}:({ors})", exclude)))
    return out


def _place_key(geo: str, cc: str) -> str | None:
    p = parse_place(geo)
    return None if p is None else f"{p[0]:.1f},{p[1]:.1f}|{cc}"


def _place_label(key: str) -> str:
    geo, _, cc = key.partition("|")
    return f"{cc} ({geo})" if cc else geo


def travel(db, server: str, rows, t_from: datetime, now: datetime, *, fm, min_count: int = 1,
           exclude: str = "") -> list[dict]:
    """A lower bound of the speed: the longest time the two logins can be apart is from the
    start of the earlier one's window to now."""
    window = now - t_from
    cur: dict[str, dict[str, tuple[int, set]]] = {}
    for (acct, geo, cc), n in rows:
        key = _place_key(geo, cc)
        if key is None:
            continue
        have = cur.setdefault(acct, {}).get(key) or (0, set())
        cur[acct][key] = (have[0] + n, have[1] | {geo})
    known, first = db.baseline_history(server, KIND_GEO, sorted(cur))
    memory, recent = now - timedelta(days=GEO_MEMORY_DAYS), now - timedelta(hours=GEO_NEW_HOURS)
    past: dict[str, dict[str, tuple]] = {}
    for (acct, key), seen in known.items():
        if seen[1] >= memory:
            past.setdefault(acct, {})[key] = seen
    out = []
    for acct, places in cur.items():
        f = first.get(acct)
        if f is None or f > now - timedelta(days=GEO_LEARN_DAYS):
            continue
        hist, best = past.get(acct) or {}, None
        is_new = {k: k not in hist or hist[k][0] > recent for k in {*places, *hist}}
        for k in places:
            others = [(o, window) for o in places if o > k]
            others += [(o, now - (hist[o][1] - window)) for o in hist if o not in places]
            for o, elapsed in others:
                if not (is_new[k] or is_new[o]):
                    continue                 # two places it always uses: a VPN, two offices
                km = distance_km(parse_place(k.split("|")[0]), parse_place(o.split("|")[0]))
                kmh = km / max(elapsed.total_seconds() / 3600.0, 1 / 60)
                if km >= MIN_KM and kmh >= MIN_KMH and (best is None or kmh > best[0]):
                    best = (kmh, km, k, o)
        if best is None:
            continue
        count = sum(n for n, _ in places.values())
        if count < min_count:
            continue
        geos = sorted({g for k in (best[2], best[3]) if k in places for g in places[k][1]})
        ors = " OR ".join(lucene_quote(g) for g in geos[:20])
        out.append(_finding("impossible_travel", acct, fm.account, "medium",
                            {"count": count, "places": [_place_label(best[3]), _place_label(best[2])],
                             "distance_km": round(best[1]), "speed_kmh": round(best[0])}, None,
                            build_query(f"{fm.q_auth_success} AND {fm.account}:{lucene_quote(acct)} "
                                        f"AND {fm.peer[0]}_geolocation:({ors})", exclude)))
    return out


def dest_rows(rows, nets=None) -> dict[str, dict[str, tuple[int, list]]]:
    """{source: {external network: (events, addresses)}}, without the sources that talk to
    more networks in one run than a list of usual destinations can mean anything for."""
    out: dict[str, dict[str, tuple[int, list]]] = {}
    for (src, dst), n in rows:
        if not is_external(dst, nets):
            continue
        net = dest_network(dst)
        if net is None:
            continue
        c, ips = out.setdefault(src, {}).get(net) or (0, [])
        out[src][net] = (c + n, ips + [dst])
    return {s: v for s, v in out.items() if len(v) <= MAX_DEST_PER_RUN}


def destinations(db, server: str, by_src: dict, now: datetime, *, fm, min_count: int = 1,
                 exclude: str = "") -> list[dict]:
    known, first = db.baseline_history(server, KIND_DEST, sorted(by_src))
    learned, memory = now - timedelta(days=DEST_LEARN_DAYS), now - timedelta(days=DEST_MEMORY_DAYS)
    count_known: dict[str, int] = {}
    for (s, _), v in known.items():
        if v[1] >= memory:
            count_known[s] = count_known.get(s, 0) + 1
    out = []
    for src, dests in by_src.items():
        f = first.get(src)
        if f is None or f > learned or count_known.get(src, 0) > MAX_DEST_KNOWN:
            continue
        new = [(net, n, ips) for net, (n, ips) in dests.items()
               if (known.get((src, net)) or (None, datetime.min))[1] < memory]
        total = sum(n for _, n, _ in new)
        if not new or total < min_count:
            continue
        new.sort(key=lambda x: -x[1])
        ips = [ip for _, _, x in new for ip in x][:20]
        ors = " OR ".join(lucene_quote(ip) for ip in ips)
        out.append(_finding("new_destination", src, fm.net_src, "low",
                            {"count": total, "new_destinations": [net for net, _, _ in new[:5]],
                             "known_destinations": count_known.get(src, 0)}, False,
                            build_query(f"({fm.q_traffic}) AND {fm.net_src}:{lucene_quote(src)} "
                                        f"AND {fm.net_dst}:({ors})", exclude)))
    return out


MAX_SERVICE_ACCOUNTS = 1000


def normalize_accounts(values) -> list[str]:
    """The stored form of security.service_accounts: one name per entry, no repeats (upper and
    lower case are the same). Raises ValueError naming the first bad entry."""
    out: dict[str, str] = {}
    for v in values or []:
        v = str(v).strip()
        if not v:
            continue
        if len(v) > 200 or any(ord(c) < 32 for c in v):
            raise ValueError(f"Not an account name: {v[:80]}")
        if not v.replace("*", "").replace("?", "").strip():
            raise ValueError(f"The name {v[:20]} would match every account")
        out.setdefault(v.casefold(), v)
        if len(out) > MAX_SERVICE_ACCOUNTS:
            raise ValueError(f"At most {MAX_SERVICE_ACCOUNTS} service accounts")
    return list(out.values())


def service_match(patterns: list[str]):
    """account -> is it one of security.service_accounts? `*` stands for any text, upper and lower
    case are the same, and DOMAIN\\name or name@domain also matches by its name part."""
    alts = [re.escape(p.strip()).replace(r"\*", ".*") for p in patterns or [] if p and p.strip()]
    if not alts:
        return lambda a: False
    rx = re.compile("(?:" + "|".join(alts) + ")", re.I)

    def match(acct: str) -> bool:
        bare = acct.rsplit("\\", 1)[-1].split("@", 1)[0]
        return bool(rx.fullmatch(acct) or rx.fullmatch(bare))
    return match


def _by_account(rows) -> dict[str, list[tuple[str, int]]]:
    out: dict[str, list[tuple[str, int]]] = {}
    for (acct, host), n in rows:
        out.setdefault(acct, []).append((host, n))
    return {a: sorted(v, key=lambda x: -x[1]) for a, v in out.items()}


def service_logins(rows, *, fm, assets: list[dict], accounts: list[str], min_count: int = 1,
                   exclude: str = "") -> list[dict]:
    from glogarch.security.risk import match_asset
    is_service, out = service_match(accounts), []
    for acct, items in _by_account(rows).items():
        total = sum(n for _, n in items)
        if total < min_count or not is_service(acct):
            continue
        important = any((match_asset(h, assets) or {}).get("criticality") in _IMPORTANT for h, _ in items)
        out.append(_finding("service_interactive", acct, fm.account, "high" if important else "medium",
                            {"count": total, "login_hosts": [h for h, _ in items[:5]]}, None,
                            build_query(f"({fm.q_interactive}) AND {fm.account}:{lucene_quote(acct)}", exclude)))
    return out


def first_admin(db, server: str, rows, now: datetime, *, fm, min_count: int = 1, exclude: str = "") -> list[dict]:
    """Learning is per site, not per account: an account never seen here before is what this
    detection is for. The row ("", "") says since when and until when the site was watched."""
    by = {a: v for a, v in _by_account(rows).items() if not _BUILT_IN.fullmatch(a)}
    known, _ = db.baseline_history(server, KIND_ADMIN, ["", *sorted(by)])
    mark = known.pop(("", ""), None)
    if mark is None or mark[1] < now - timedelta(days=ADMIN_GAP_DAYS):
        db.reset_baseline(server, KIND_ADMIN, "", "", now)
        return []
    if mark[0] > now - timedelta(days=ADMIN_LEARN_DAYS):
        return []
    last: dict[str, datetime] = {}
    for (a, _), seen in known.items():
        last[a] = max(seen[1], last.get(a, datetime.min))
    out = []
    for acct, items in by.items():
        total, before = sum(n for _, n in items), last.get(acct)
        if total < min_count or before is not None and before >= now - timedelta(days=ADMIN_MEMORY_DAYS):
            continue
        m = {"count": total, "admin_hosts": [h for h, _ in items[:5]]}
        if before is not None:
            m["last_admin"] = _local(before).strftime("%Y-%m-%d %H:%M")
        out.append(_finding("account_first_admin", acct, fm.admin_account, "medium", m, None,
                            build_query(f"({fm.q_admin}) AND {fm.admin_account}:{lucene_quote(acct)}", exclude)))
    return out


# --- one run ----------------------------------------------------------------------

def decide_and_record(db, server: str, groups: dict, t_from: datetime, now: datetime, *, fm,
                      assets: list[dict], nets=None, exclude: str = "", service_accounts=()) -> list[dict]:
    """`groups` = RunResult.groups: {detector: {"rows": [((values), count)], "min_count", "exclude"}}.
    Findings of every baseline detection that ran, then its rows become history."""
    out: list[dict] = []

    def ex(g) -> str:
        return " OR ".join(f"({q})" for q in (g["exclude"], exclude) if q)

    g = groups.get("account_off_hours")
    if g:
        out += off_hours(db, server, g["rows"], t_from, now, fm=fm, min_count=g["min_count"], exclude=ex(g))
    d = groups.get("account_dormant")
    if d:
        out += dormant(db, server, d["rows"], now, fm=fm, min_count=d["min_count"], exclude=ex(d))
    accts = sorted({k[0] for x in (g, d) if x for k, _ in x["rows"]})
    if g or d:
        db.record_account_hours(server, accts, window_hours(t_from, now))
        db.record_baseline(server, KIND_LOGIN, [(a, "") for a in accts], now)
    h = groups.get("account_new_host")
    if h:
        out += new_hosts(db, server, h["rows"], now, fm=fm, assets=assets, min_count=h["min_count"], exclude=ex(h))
        db.record_baseline(server, KIND_HOST, [k for k, _ in h["rows"]], now)
    p = groups.get("impossible_travel")
    if p:
        out += travel(db, server, p["rows"], t_from, now, fm=fm, min_count=p["min_count"], exclude=ex(p))
        keys = {(a, k) for (a, geo, cc), _ in p["rows"] if (k := _place_key(geo, cc))}
        db.record_baseline(server, KIND_GEO, sorted(keys), now)
    n = groups.get("new_destination")
    if n:
        by_src = dest_rows(n["rows"], nets)
        out += destinations(db, server, by_src, now, fm=fm, min_count=n["min_count"], exclude=ex(n))
        db.record_baseline(server, KIND_DEST, [(s, net) for s, v in by_src.items() for net in v], now)
    s = groups.get("service_interactive")
    if s:
        out += service_logins(s["rows"], fm=fm, assets=assets, accounts=list(service_accounts),
                              min_count=s["min_count"], exclude=ex(s))
    a = groups.get("account_first_admin")
    if a:
        out += first_admin(db, server, a["rows"], now, fm=fm, min_count=a["min_count"], exclude=ex(a))
        db.record_baseline(server, KIND_ADMIN, [("", ""), *(k for k, _ in a["rows"])], now)
    return out
