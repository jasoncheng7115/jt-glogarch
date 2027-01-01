# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Regular connections to one outside address (added 1.71): a program that calls home.

Malware that waits for orders connects to its server every minute or every ten minutes. Each
connection looks ordinary; the regularity does not. Counting and comparing times only, no model:

1. One aggregation of the run (engine.run_detectors): connections per destination, and how many
   different sources each has.
2. Kept here: external destinations that few inside addresses contact, often enough.
3. Of those, only the networks NEW to the site. Most regular traffic is legitimate (updates,
   monitoring, cloud agents), so without the history every site would be told about all of it.
   Learns for LEARN_DAYS first.
4. For at most MAX_CANDIDATES of them the times of the connections are read and judged.

What is not seen: a program that connects less often than about every ten minutes (too few times in one
run), one that keeps a single connection open, and one whose waiting time is mostly random.
"""
from __future__ import annotations

import zlib
from datetime import datetime, timedelta, timezone
from statistics import median

from glogarch.security.baseline import dest_network
from glogarch.security.engine import build_query, is_external, lucene_quote
from glogarch.utils.logging import get_logger

log = get_logger("security.beacon")

DETECTOR = "beaconing"
KIND = "contact"            # sec_baseline_pairs: (network, "") seen; (network, REPORTED); ("", "") = watched since
REPORTED = "reported"
LEARN_DAYS = 7
GAP_DAYS = 7                # not watched for longer than this: learn again
NEW_DAYS = 3                # a network stays new this long: the first run may see too few times to judge
MEMORY_DAYS = 30            # not contacted for this long: new again

MAX_SOURCES = 3             # more inside addresses than this: a service the site uses
MAX_CONTACTS = 900          # more in one window is a busy program, not one that waits
MIN_CONTACTS = 8            # whatever the setting: below this, chance alone looks regular
MAX_CANDIDATES = 20         # destinations whose times are read in one run
MAX_EVENTS = 2000           # times read per destination

MERGE_MS = 5_000            # several log lines of one connection, or several connections at once
MIN_EVERY_S = 20            # faster is a busy program (a player, a polling page)
MIN_SPAN_S = 3600           # regular for this long (or SPAN_SHARE of a shorter window)
SPAN_SHARE = 0.6
TOLERANCE = 0.3             # an interval within this share of the median is regular
REGULAR_SHARE = 0.8
# the same for two steps together (the start and the end of a connection logged separately give two
# alternating intervals): narrower, because a sum of two random intervals varies less
TOLERANCE_2 = 0.15


def _share(gaps: list[float], tolerance: float) -> tuple[float, float]:
    """(median, share of the gaps within `tolerance` of it)."""
    mid = median(gaps)
    return mid, sum(1 for g in gaps if abs(g - mid) <= tolerance * mid) / len(gaps)


def rhythm(times_ms: list[int], window_s: float, min_contacts: int) -> dict | None:
    """{"every_s", "regular_pct", "contacts"} when the times follow a rhythm, else None."""
    points: list[int] = []
    for t in sorted(times_ms):
        if not points or t - points[-1] > MERGE_MS:
            points.append(t)
    span = (points[-1] - points[0]) / 1000 if points else 0
    if len(points) < min_contacts or span < min(MIN_SPAN_S, SPAN_SHARE * window_s):
        return None
    for step, tol in ((1, TOLERANCE), (2, TOLERANCE_2)):
        if len(points) < min_contacts * step:
            return None
        every, share = _share([(b - a) / 1000 for a, b in zip(points, points[step:])], tol)
        if every >= MIN_EVERY_S * step and share >= REGULAR_SHARE:
            return {"every_s": round(every), "regular_pct": round(share * 100), "contacts": len(points) // step}
    return None


def candidates(rows: list[dict], nets, min_contacts: int) -> dict[str, tuple[int, int]]:
    """{external address: (connections, sources)} a waiting program could have made."""
    out = {}
    for r in rows:
        dst, n = str(r.get("entity") or ""), int(r.get("count") or 0)
        srcs = next((int(v or 0) for k, v in r.items() if k.startswith("card:")), 0)
        if min_contacts <= n <= MAX_CONTACTS and 1 <= srcs <= MAX_SOURCES and is_external(dst, nets):
            out[dst] = (n, srcs)
    return out


def choose(db, server: str, rows: list[dict], found: dict[str, tuple[int, int]], nets, now: datetime,
           listed) -> tuple[list[str], bool]:
    """The destinations whose times are read, and whether some had to wait. Records what the run saw."""
    seen = sorted({n for r in rows if int(r.get("count") or 0) >= MIN_CONTACTS
                   and is_external(str(r.get("entity") or ""), nets)
                   and (n := dest_network(str(r["entity"])))})
    known, _ = db.baseline_history(server, KIND, ["", *seen])
    mark = known.get(("", ""))
    if mark is None or mark[1] < now - timedelta(days=GAP_DAYS):
        db.reset_baseline(server, KIND, "", "", now)
        mark = (now, now)
    memory = now - timedelta(days=MEMORY_DAYS)
    for n in seen:                      # back after a long time: its "since" starts again
        if (n, "") in known and known[(n, "")][1] < memory:
            db.reset_baseline(server, KIND, n, "", now)
            del known[(n, "")]
    db.record_baseline(server, KIND, [("", ""), *((n, "") for n in seen)], now)
    learned = mark[0] <= now - timedelta(days=LEARN_DAYS)

    def rank(dst: str) -> int | None:
        net = dest_network(dst)
        if listed(dst):
            return 0                    # on a threat list: no history needed
        before = known.get((net, REPORTED))
        if before and before[1] >= memory:
            return 1                    # reported before: still going on?
        first = known.get((net, ""))
        return 2 if learned and (first is None or first[0] > now - timedelta(days=NEW_DAYS)) else None
    ranked = {d: k for d in found if (k := rank(d)) is not None}
    # which of the new ones come first changes from run to run, so that none waits for ever
    order = sorted(ranked, key=lambda d: (ranked[d], zlib.crc32(f"{d} {now}".encode())))
    return order[:MAX_CANDIDATES], len(order) > MAX_CANDIDATES


async def find(db, server: str, contacts: dict, fetch_events, t_from: datetime, now: datetime, res, *, fm,
               nets=None, exclude: str = "", matcher=None, important=()) -> list[dict]:
    """`contacts` = RunResult.contacts; `fetch_events` = graylog_fetch.make_events_fetch; `important`: the
    addresses rated critical or high. One finding per inside address; a failed read is noted in `res`."""
    need = max(MIN_CONTACTS, int(contacts["min_count"]))
    listed = matcher.match if matcher else (lambda _v: [])
    found = candidates(contacts["rows"], nets, need)
    picked, more = choose(db, server, contacts["rows"], found, nets, now, listed)
    if more:
        log.info("More regular-contact candidates than one run reads", read=len(picked))
    window_s = (now - t_from).total_seconds()
    t0, t1 = t_from.replace(tzinfo=timezone.utc), now.replace(tzinfo=timezone.utc)

    def query(text: str) -> str:
        return build_query(text, contacts["exclude"], exclude)
    by_src: dict[str, list[tuple[str, dict, int]]] = {}
    for dst in picked:
        try:
            res.queries += 1
            events, cut = await fetch_events(query(f"({fm.q_traffic}) AND {fm.net_dst}:{lucene_quote(dst)}"),
                                             fm.net_src, t0, t1, MAX_EVENTS)
        except Exception as e:          # the other destinations are still judged
            res.errors.append(f"{DETECTOR}: {str(e)[:200]}")
            continue
        times: dict[str, list[int]] = {}
        for ev in events:
            times.setdefault(str(ev.value), []).append(ev.t)
        for src, ts in times.items():
            if is_external(src, nets) is not False:
                continue                # the site's own public address, or a field that holds no address
            r = rhythm(ts, window_s, need)
            if r:
                by_src.setdefault(src, []).append((dst, r, len(ts)))
    out = []
    for src, hits in by_src.items():
        hits.sort(key=lambda h: (not listed(h[0]), -h[1]["regular_pct"], h[0]))
        dsts, bad = [d for d, _, _ in hits], [d for d, _, _ in hits if listed(d)]
        metrics = {"count": sum(n for _, _, n in hits), "every_s": hits[0][1]["every_s"],
                   "regular_pct": hits[0][1]["regular_pct"], "destinations": dsts[:5], **({"listed": bad[:5]} if bad else {})}
        ors = " OR ".join(lucene_quote(d) for d in dsts)
        out.append({"detector": DETECTOR, "entity": src, "entity_field": fm.net_src,
                    "severity": "high" if bad else "medium" if src in important else "low",
                    "metrics": metrics, "external": False,
                    "query": query(f"({fm.q_traffic}) AND {fm.net_src}:{lucene_quote(src)} AND {fm.net_dst}:({ors})")})
    db.record_baseline(server, KIND, sorted({(dest_network(d), REPORTED) for hits in by_src.values() for d, _, _ in hits}), now)
    return out
